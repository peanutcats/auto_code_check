from __future__ import annotations

import asyncio
import csv
import json
from io import StringIO
from pathlib import Path

from app.services.llm_provider import get_provider
from app.services.progress_hub import progress_hub
from app.services.repositories import AssignmentRepository, GradingRepository
from app.services.rule_checker import run_rule_checks


class GradingService:
    def __init__(self) -> None:
        self.assignment_repo = AssignmentRepository()
        self.grading_repo = GradingRepository()
        self._running_assignments: set[int] = set()

    def _get_provider(self):
        return get_provider()

    def validate_provider(self) -> None:
        self._get_provider().validate_config()

    async def start_assignment_grading(self, assignment_id: int, concurrency: int) -> int:
        self.validate_provider()
        if assignment_id in self._running_assignments:
            return 0
        tasks = self.grading_repo.list_pending_tasks(assignment_id)
        if not tasks:
            return 0
        self._running_assignments.add(assignment_id)
        self.assignment_repo.update_status(assignment_id, "grading")
        asyncio.create_task(self._run_batch(assignment_id, tasks, concurrency))
        return len(tasks)

    async def _run_batch(self, assignment_id: int, tasks: list[dict], concurrency: int) -> None:
        semaphore = asyncio.Semaphore(concurrency)
        assignment = self.assignment_repo.get(assignment_id)
        if not assignment:
            self._running_assignments.discard(assignment_id)
            return

        async def worker(task: dict) -> None:
            async with semaphore:
                await self.grade_single_task(assignment, task)
                await progress_hub.publish(assignment_id, self.grading_repo.progress_summary(assignment_id))

        try:
            await progress_hub.publish(assignment_id, self.grading_repo.progress_summary(assignment_id))
            await asyncio.gather(*(worker(task) for task in tasks))
        finally:
            self._running_assignments.discard(assignment_id)
            summary = self.grading_repo.progress_summary(assignment_id)
            if summary["status"] == "completed":
                self.assignment_repo.update_status(assignment_id, "completed")
            await progress_hub.publish(assignment_id, self.grading_repo.progress_summary(assignment_id))

    async def grade_single_task(self, assignment: dict, task: dict) -> None:
        self.grading_repo.mark_processing(task["id"], f"正在批阅 {task['filename']}")
        await progress_hub.publish(assignment["id"], self.grading_repo.progress_summary(assignment["id"]))
        try:
            reference_code = Path(assignment["reference_file_path"]).read_text(encoding="utf-8")
            student_code = task["source_code_snapshot"]
            rule_check = run_rule_checks(reference_code, student_code, assignment["full_score"])
            grade_payload = {
                "description": assignment["description"],
                "requirements": assignment["requirements"],
                "grading_rubric": assignment["grading_rubric"],
                "full_score": assignment["full_score"],
                "reference_code": reference_code,
                "student_code": student_code,
                "rule_check": rule_check.to_dict(),
            }
            provider = self._get_provider()
            llm_result = await asyncio.to_thread(provider.grade, grade_payload)
            merged_score = round(llm_result.suggested_score * 0.7 + rule_check.heuristic_score * 0.3)
            result_payload = {
                "suggested_score": max(0, min(assignment["full_score"], merged_score)),
                "dimension_scores": llm_result.dimension_scores,
                "overall_comment": llm_result.overall_comment,
                "strengths": llm_result.strengths,
                "issues": llm_result.issues,
                "suggestions": llm_result.suggestions,
                "risk_flags": sorted(set(llm_result.risk_flags + rule_check.risk_flags)),
                "rule_check": rule_check.to_dict(),
                "model_name": llm_result.model_name,
                "raw_response_excerpt": llm_result.raw_response_excerpt,
            }
            self.grading_repo.upsert_result(task["id"], result_payload)
        except Exception as exc:
            self.grading_repo.mark_failed(task["id"], f"批阅失败：{exc}", retry_increment=True)

    def export_results_csv(self, assignment_id: int) -> str:
        results = self.grading_repo.list_results(assignment_id)
        buffer = StringIO()
        buffer.write("\ufeff")
        writer = csv.writer(buffer)
        writer.writerow(["学号", "姓名", "文件名", "状态", "建议得分", "风险标签", "更新时间"])
        for row in results:
            risk_flags = json.loads(row["risk_flags_json"]) if row.get("risk_flags_json") else []
            writer.writerow([
                row["student_no"],
                row["student_name"],
                row["filename"],
                row["status"],
                row["suggested_score"],
                "、".join(risk_flags),
                row["updated_at"],
            ])
        return buffer.getvalue()


grading_service = GradingService()
