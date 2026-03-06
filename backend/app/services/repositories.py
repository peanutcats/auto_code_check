from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.services.database import get_connection


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_student_identity(filename: str) -> tuple[str, str]:
    matched = re.match(r"(?P<student_no>\d+)[_-](?P<student_name>[^.]+)\.py$", filename)
    if not matched:
        stem = Path(filename).stem
        return "", stem
    return matched.group("student_no"), matched.group("student_name")


class AssignmentRepository:
    def create(self, payload: dict[str, Any]) -> int:
        with get_connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO assignments (
                    title, description, requirements, grading_rubric,
                    full_score, reference_filename, reference_file_path, status,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'draft', ?, ?)
                """,
                (
                    payload["title"],
                    payload["description"],
                    payload["requirements"],
                    payload["grading_rubric"],
                    payload["full_score"],
                    payload["reference_filename"],
                    payload["reference_file_path"],
                    now_iso(),
                    now_iso(),
                ),
            )
            return int(cursor.lastrowid)

    def activate(self, assignment_id: int) -> None:
        with get_connection() as connection:
            connection.execute(
                "UPDATE assignments SET status='active', updated_at=? WHERE id=?",
                (now_iso(), assignment_id),
            )

    def update_status(self, assignment_id: int, status: str) -> None:
        with get_connection() as connection:
            connection.execute(
                "UPDATE assignments SET status=?, updated_at=? WHERE id=?",
                (status, now_iso(), assignment_id),
            )

    def get(self, assignment_id: int) -> dict[str, Any] | None:
        with get_connection() as connection:
            return connection.execute("SELECT * FROM assignments WHERE id=?", (assignment_id,)).fetchone()

    def update(self, assignment_id: int, payload: dict[str, Any]) -> None:
        with get_connection() as connection:
            connection.execute(
                """
                UPDATE assignments
                SET title=?, description=?, requirements=?, grading_rubric=?, full_score=?, updated_at=?
                WHERE id=?
                """,
                (
                    payload["title"],
                    payload["description"],
                    payload["requirements"],
                    payload["grading_rubric"],
                    payload["full_score"],
                    now_iso(),
                    assignment_id,
                ),
            )

    def delete(self, assignment_id: int) -> None:
        with get_connection() as connection:
            connection.execute(
                "DELETE FROM grading_results WHERE task_id IN (SELECT id FROM grading_tasks WHERE assignment_id=?)",
                (assignment_id,),
            )
            connection.execute("DELETE FROM grading_tasks WHERE assignment_id=?", (assignment_id,))
            connection.execute("DELETE FROM student_submissions WHERE assignment_id=?", (assignment_id,))
            connection.execute("DELETE FROM upload_batches WHERE assignment_id=?", (assignment_id,))
            connection.execute("DELETE FROM assignments WHERE id=?", (assignment_id,))

    def list(self) -> list[dict[str, Any]]:
        with get_connection() as connection:
            return connection.execute(
                "SELECT id, title, description, full_score, status, created_at FROM assignments ORDER BY id DESC"
            ).fetchall()


class SubmissionRepository:
    def create_batch(self, assignment_id: int, total_count: int, success_count: int, failed_count: int, status: str) -> int:
        with get_connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO upload_batches (assignment_id, total_count, success_count, failed_count, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (assignment_id, total_count, success_count, failed_count, status, now_iso()),
            )
            return int(cursor.lastrowid)

    def update_batch(self, batch_id: int, success_count: int, failed_count: int, status: str) -> None:
        with get_connection() as connection:
            connection.execute(
                "UPDATE upload_batches SET success_count=?, failed_count=?, status=? WHERE id=?",
                (success_count, failed_count, status, batch_id),
            )

    def get_batch(self, batch_id: int) -> dict[str, Any] | None:
        with get_connection() as connection:
            return connection.execute("SELECT * FROM upload_batches WHERE id=?", (batch_id,)).fetchone()

    def create_submission(self, payload: dict[str, Any]) -> int:
        with get_connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO student_submissions (
                    assignment_id, student_no, student_name, filename,
                    file_path, source_code_snapshot, upload_batch_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload["assignment_id"],
                    payload["student_no"],
                    payload["student_name"],
                    payload["filename"],
                    payload["file_path"],
                    payload["source_code_snapshot"],
                    payload["upload_batch_id"],
                    now_iso(),
                ),
            )
            submission_id = int(cursor.lastrowid)
            connection.execute(
                "INSERT INTO grading_tasks (assignment_id, submission_id, updated_at) VALUES (?, ?, ?)",
                (payload["assignment_id"], submission_id, now_iso()),
            )
            return submission_id

    def list_submissions(self, assignment_id: int) -> list[dict[str, Any]]:
        with get_connection() as connection:
            return connection.execute(
                "SELECT * FROM student_submissions WHERE assignment_id=? ORDER BY id DESC",
                (assignment_id,),
            ).fetchall()


class GradingRepository:
    def list_pending_tasks(self, assignment_id: int) -> list[dict[str, Any]]:
        with get_connection() as connection:
            return connection.execute(
                """
                SELECT gt.*, ss.filename, ss.file_path, ss.source_code_snapshot, ss.student_no, ss.student_name
                FROM grading_tasks gt
                JOIN student_submissions ss ON ss.id = gt.submission_id
                WHERE gt.assignment_id=? AND gt.status='pending'
                ORDER BY gt.id ASC
                """,
                (assignment_id,),
            ).fetchall()

    def get_task(self, task_id: int) -> dict[str, Any] | None:
        with get_connection() as connection:
            return connection.execute(
                """
                SELECT gt.*, ss.filename, ss.file_path, ss.source_code_snapshot, ss.student_no, ss.student_name, ss.id AS submission_id
                FROM grading_tasks gt
                JOIN student_submissions ss ON ss.id = gt.submission_id
                WHERE gt.id=?
                """,
                (task_id,),
            ).fetchone()

    def mark_processing(self, task_id: int, message: str) -> None:
        with get_connection() as connection:
            connection.execute(
                """
                UPDATE grading_tasks
                SET status='processing', progress_message=?, error_message='', started_at=?, updated_at=?
                WHERE id=?
                """,
                (message, now_iso(), now_iso(), task_id),
            )

    def mark_failed(self, task_id: int, error_message: str, retry_increment: bool = False) -> None:
        with get_connection() as connection:
            if retry_increment:
                connection.execute(
                    """
                    UPDATE grading_tasks
                    SET status='failed', error_message=?, retry_count=retry_count+1, finished_at=?, updated_at=?
                    WHERE id=?
                    """,
                    (error_message, now_iso(), now_iso(), task_id),
                )
            else:
                connection.execute(
                    """
                    UPDATE grading_tasks
                    SET status='failed', error_message=?, finished_at=?, updated_at=?
                    WHERE id=?
                    """,
                    (error_message, now_iso(), now_iso(), task_id),
                )

    def mark_pending(self, task_id: int) -> None:
        with get_connection() as connection:
            connection.execute(
                """
                UPDATE grading_tasks
                SET status='pending', progress_message='等待重试', error_message='', updated_at=?
                WHERE id=?
                """,
                (now_iso(), task_id),
            )

    def upsert_result(self, task_id: int, payload: dict[str, Any]) -> None:
        with get_connection() as connection:
            existing = connection.execute("SELECT id FROM grading_results WHERE task_id=?", (task_id,)).fetchone()
            serialized = (
                payload["suggested_score"],
                json.dumps(payload["dimension_scores"], ensure_ascii=False),
                payload["overall_comment"],
                json.dumps(payload["strengths"], ensure_ascii=False),
                json.dumps(payload["issues"], ensure_ascii=False),
                json.dumps(payload["suggestions"], ensure_ascii=False),
                json.dumps(payload["risk_flags"], ensure_ascii=False),
                json.dumps(payload["rule_check"], ensure_ascii=False),
                payload["model_name"],
                payload["raw_response_excerpt"],
                now_iso(),
            )
            if existing:
                connection.execute(
                    """
                    UPDATE grading_results
                    SET suggested_score=?, dimension_scores_json=?, overall_comment=?, strengths_json=?,
                        issues_json=?, suggestions_json=?, risk_flags_json=?, rule_check_json=?,
                        model_name=?, raw_response_excerpt=?, updated_at=?
                    WHERE task_id=?
                    """,
                    serialized + (task_id,),
                )
            else:
                connection.execute(
                    """
                    INSERT INTO grading_results (
                        task_id, suggested_score, dimension_scores_json, overall_comment,
                        strengths_json, issues_json, suggestions_json, risk_flags_json,
                        rule_check_json, model_name, raw_response_excerpt, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (task_id,) + serialized + (now_iso(),),
                )
            connection.execute(
                """
                UPDATE grading_tasks
                SET status='success', progress_message='批阅完成', error_message='', finished_at=?, updated_at=?
                WHERE id=?
                """,
                (now_iso(), now_iso(), task_id),
            )

    def progress_summary(self, assignment_id: int) -> dict[str, Any]:
        with get_connection() as connection:
            total_count = connection.execute(
                "SELECT COUNT(*) AS total FROM grading_tasks WHERE assignment_id=?",
                (assignment_id,),
            ).fetchone()["total"]
            rows = connection.execute(
                "SELECT status, COUNT(*) AS count FROM grading_tasks WHERE assignment_id=? GROUP BY status",
                (assignment_id,),
            ).fetchall()
            counts = {row["status"]: row["count"] for row in rows}
            latest = connection.execute(
                "SELECT progress_message FROM grading_tasks WHERE assignment_id=? ORDER BY updated_at DESC LIMIT 1",
                (assignment_id,),
            ).fetchone()
            status = "idle"
            if counts.get("processing"):
                status = "grading"
            elif total_count and counts.get("success", 0) + counts.get("failed", 0) == total_count:
                status = "completed"
            elif total_count:
                status = "ready"
            return {
                "assignment_id": assignment_id,
                "total_count": total_count,
                "pending_count": counts.get("pending", 0),
                "processing_count": counts.get("processing", 0),
                "success_count": counts.get("success", 0),
                "failed_count": counts.get("failed", 0),
                "status": status,
                "latest_message": latest["progress_message"] if latest else "",
            }

    def update_result(self, result_id: int, payload: dict[str, Any]) -> None:
        with get_connection() as connection:
            connection.execute(
                """
                UPDATE grading_results
                SET suggested_score=?, dimension_scores_json=?, overall_comment=?, updated_at=?
                WHERE id=?
                """,
                (
                    payload["suggested_score"],
                    json.dumps(payload["dimension_scores"], ensure_ascii=False),
                    payload["overall_comment"],
                    now_iso(),
                    result_id,
                ),
            )

    def delete_result(self, result_id: int) -> int | None:
        """重置批阅结果：删除评分内容，并将任务置回 pending。"""
        with get_connection() as connection:
            row = connection.execute("SELECT task_id FROM grading_results WHERE id=?", (result_id,)).fetchone()
            if not row:
                return None
            task_id = row["task_id"]
            connection.execute("DELETE FROM grading_results WHERE id=?", (result_id,))
            connection.execute(
                """
                UPDATE grading_tasks
                SET status='pending', progress_message='结果已删除，等待重新批阅', error_message='', finished_at=NULL, updated_at=?
                WHERE id=?
                """,
                (now_iso(), task_id),
            )
            return task_id

    def delete_task_record(self, task_id: int) -> bool:
        with get_connection() as connection:
            row = connection.execute(
                "SELECT id FROM grading_tasks WHERE id=?",
                (task_id,),
            ).fetchone()
            if not row:
                return False
            connection.execute("DELETE FROM grading_results WHERE task_id=?", (task_id,))
            connection.execute("DELETE FROM grading_tasks WHERE id=?", (task_id,))
            return True

    def list_results(self, assignment_id: int) -> list[dict[str, Any]]:
        with get_connection() as connection:
            return connection.execute(
                """
                SELECT
                    gr.id AS result_id,
                    gt.id AS task_id,
                    ss.id AS submission_id,
                    ss.student_no,
                    ss.student_name,
                    ss.filename,
                    gt.status,
                    gr.suggested_score,
                    gr.risk_flags_json,
                    gt.error_message,
                    gt.progress_message,
                    COALESCE(gr.updated_at, gt.updated_at) AS updated_at
                FROM grading_tasks gt
                JOIN student_submissions ss ON ss.id = gt.submission_id
                LEFT JOIN grading_results gr ON gr.task_id = gt.id
                WHERE gt.assignment_id=?
                ORDER BY ss.id DESC
                """,
                (assignment_id,),
            ).fetchall()

    def get_result_detail(self, result_id: int) -> dict[str, Any] | None:
        with get_connection() as connection:
            return connection.execute(
                """
                SELECT
                    gr.id AS result_id,
                    gt.id AS task_id,
                    gt.assignment_id,
                    ss.id AS submission_id,
                    ss.student_no,
                    ss.student_name,
                    ss.filename,
                    ss.source_code_snapshot,
                    gt.status,
                    gr.suggested_score,
                    gr.dimension_scores_json,
                    gr.overall_comment,
                    gr.strengths_json,
                    gr.issues_json,
                    gr.suggestions_json,
                    gr.risk_flags_json,
                    gr.rule_check_json,
                    gr.model_name,
                    gr.updated_at
                FROM grading_results gr
                JOIN grading_tasks gt ON gt.id = gr.task_id
                JOIN student_submissions ss ON ss.id = gt.submission_id
                WHERE gr.id=?
                """,
                (result_id,),
            ).fetchone()
