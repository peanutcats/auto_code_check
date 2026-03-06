from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import PlainTextResponse

from app.core.config import settings
from app.schemas import AssignmentDetail, AssignmentListItem, AssignmentUpdateRequest, BatchStatus, LLMConfigUpdateRequest, LLMStatusResponse, LLMTestResponse, ProgressResponse, ResultDetail, ResultSummary, ResultUpdateRequest, StartGradingResponse, UploadResult
from app.services.database import get_connection
from app.services.grading_service import grading_service
from app.services.llm_provider import LLMConfigurationError, LLMResponseError, get_provider_status, test_provider_connection
from app.services.progress_hub import progress_hub
from app.services.repositories import AssignmentRepository, GradingRepository, SubmissionRepository, parse_student_identity


router = APIRouter(prefix="/api")
assignment_repo = AssignmentRepository()
submission_repo = SubmissionRepository()
grading_repo = GradingRepository()


def _ensure_python_file(upload: UploadFile) -> None:
    if not upload.filename or not upload.filename.endswith(".py"):
        raise HTTPException(status_code=400, detail=f"文件 {upload.filename or '未知'} 不是 Python 文件")


def _check_not_grading(assignment_id: int) -> None:
    if assignment_id in grading_service._running_assignments:
        raise HTTPException(status_code=409, detail="该作业正在批阅中，请等待批阅完成后再操作")


@router.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@router.get("/settings/llm", response_model=LLMStatusResponse)
async def llm_status():
    return get_provider_status()


@router.put("/settings/llm", response_model=LLMStatusResponse)
async def update_llm_status(body: LLMConfigUpdateRequest):
    try:
        settings.apply_llm_settings(body.model_dump(exclude_none=True), persist=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return get_provider_status()


@router.post("/settings/llm/test", response_model=LLMTestResponse)
async def test_llm_status(body: LLMConfigUpdateRequest):
    payload = body.model_dump(exclude_none=True)
    try:
        return test_provider_connection(payload)
    except (ValueError, LLMConfigurationError, LLMResponseError) as exc:
        try:
            resolved = settings.resolve_llm_settings(payload)
            provider = resolved["llm_provider"]
            model_name = resolved["llm_model"]
            base_url = resolved["llm_base_url"]
        except ValueError:
            provider = str(payload.get("provider", "unknown"))
            model_name = str(payload.get("model_name", ""))
            base_url = str(payload.get("base_url", ""))
        return LLMTestResponse(
            success=False,
            message=str(exc),
            provider=provider,
            model_name=model_name,
            base_url=base_url,
            latency_ms=None,
            response_excerpt="",
        )


@router.post("/assignments", response_model=dict)
async def create_assignment(
    title: str = Form(...),
    description: str = Form(...),
    requirements: str = Form(...),
    grading_rubric: str = Form(...),
    full_score: int = Form(...),
    reference_file: UploadFile = File(...),
):
    _ensure_python_file(reference_file)
    content = await reference_file.read()
    if len(content) > settings.max_upload_size:
        raise HTTPException(status_code=400, detail="标准答案文件过大")
    safe_title = "_".join(title.split()) or "assignment"
    safe_reference_name = reference_file.filename.replace("..", "_").replace("/", "_")
    target_path = settings.reference_dir / f"{safe_title}_{safe_reference_name}"
    target_path.write_bytes(content)
    assignment_id = assignment_repo.create(
        {
            "title": title,
            "description": description,
            "requirements": requirements,
            "grading_rubric": grading_rubric,
            "full_score": full_score,
            "reference_filename": reference_file.filename,
            "reference_file_path": str(target_path),
        }
    )
    return {"assignment_id": assignment_id}


@router.post("/assignments/{assignment_id}/activate")
async def activate_assignment(assignment_id: int) -> dict:
    assignment = assignment_repo.get(assignment_id)
    if not assignment:
        raise HTTPException(status_code=404, detail="作业不存在")
    assignment_repo.activate(assignment_id)
    return {"message": "作业已启用"}


@router.get("/assignments", response_model=list[AssignmentListItem])
async def list_assignments():
    return assignment_repo.list()


@router.get("/assignments/{assignment_id}", response_model=AssignmentDetail)
async def get_assignment(assignment_id: int):
    assignment = assignment_repo.get(assignment_id)
    if not assignment:
        raise HTTPException(status_code=404, detail="作业不存在")
    return assignment


@router.post("/assignments/{assignment_id}/submissions/upload", response_model=UploadResult)
async def upload_submissions(assignment_id: int, files: list[UploadFile] = File(...)):
    assignment = assignment_repo.get(assignment_id)
    if not assignment:
        raise HTTPException(status_code=404, detail="作业不存在")
    if assignment["status"] not in ("active", "grading", "completed"):
        raise HTTPException(status_code=400, detail="作业尚未启用，请先激活作业后再上传学生代码")
    batch_id = submission_repo.create_batch(assignment_id, len(files), 0, 0, "processing")
    items: list[dict] = []
    success_count = 0
    failed_count = 0
    for upload in files:
        try:
            _ensure_python_file(upload)
            content = await upload.read()
            if not content.strip():
                raise ValueError("文件为空")
            if len(content) > settings.max_upload_size:
                raise ValueError("文件过大")
            text = content.decode("utf-8")
            student_no, student_name = parse_student_identity(upload.filename)
            safe_filename = upload.filename.replace("..", "_").replace("/", "_")
            target_path = settings.submission_dir / f"{assignment_id}_{safe_filename}"
            target_path.write_text(text, encoding="utf-8")
            submission_repo.create_submission(
                {
                    "assignment_id": assignment_id,
                    "student_no": student_no,
                    "student_name": student_name,
                    "filename": upload.filename,
                    "file_path": str(target_path),
                    "source_code_snapshot": text,
                    "upload_batch_id": batch_id,
                }
            )
            success_count += 1
            items.append({"filename": upload.filename, "status": "success", "student_name": student_name})
        except Exception as exc:
            failed_count += 1
            items.append({"filename": upload.filename, "status": "failed", "reason": str(exc)})
    submission_repo.update_batch(batch_id, success_count, failed_count, "completed")
    return UploadResult(
        batch_id=batch_id,
        total_count=len(files),
        success_count=success_count,
        failed_count=failed_count,
        items=items,
    )


@router.get("/upload-batches/{batch_id}", response_model=BatchStatus)
async def get_batch(batch_id: int):
    batch = submission_repo.get_batch(batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="批次不存在")
    return {
        "batch_id": batch["id"],
        "assignment_id": batch["assignment_id"],
        "total_count": batch["total_count"],
        "success_count": batch["success_count"],
        "failed_count": batch["failed_count"],
        "status": batch["status"],
        "created_at": batch["created_at"],
    }


@router.post("/assignments/{assignment_id}/grading/start", response_model=StartGradingResponse)
async def start_grading(assignment_id: int):
    assignment = assignment_repo.get(assignment_id)
    if not assignment:
        raise HTTPException(status_code=404, detail="作业不存在")
    try:
        started_count = await grading_service.start_assignment_grading(assignment_id, settings.grading_concurrency)
    except LLMConfigurationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return StartGradingResponse(assignment_id=assignment_id, started_count=started_count, status="started")


@router.get("/assignments/{assignment_id}/grading/progress", response_model=ProgressResponse)
async def get_progress(assignment_id: int):
    assignment = assignment_repo.get(assignment_id)
    if not assignment:
        raise HTTPException(status_code=404, detail="作业不存在")
    return grading_repo.progress_summary(assignment_id)


@router.get("/assignments/{assignment_id}/results", response_model=list[ResultSummary])
async def list_results(assignment_id: int):
    rows = grading_repo.list_results(assignment_id)
    results = []
    for row in rows:
        results.append(
            {
                "result_id": row.get("result_id") or 0,
                "task_id": row["task_id"],
                "submission_id": row["submission_id"],
                "student_no": row["student_no"],
                "student_name": row["student_name"],
                "filename": row["filename"],
                "status": row["status"],
                "suggested_score": row["suggested_score"],
                "risk_flags": json.loads(row["risk_flags_json"]) if row.get("risk_flags_json") else [],
                "error_message": row.get("error_message") or "",
                "progress_message": row.get("progress_message") or "",
                "updated_at": row["updated_at"],
            }
        )
    return results


@router.get("/results/{result_id}", response_model=ResultDetail)
async def get_result_detail(result_id: int):
    row = grading_repo.get_result_detail(result_id)
    if not row:
        raise HTTPException(status_code=404, detail="结果不存在")
    return {
        "result_id": row["result_id"],
        "task_id": row["task_id"],
        "submission_id": row["submission_id"],
        "student_no": row["student_no"],
        "student_name": row["student_name"],
        "filename": row["filename"],
        "status": row["status"],
        "suggested_score": row["suggested_score"],
        "dimension_scores": json.loads(row["dimension_scores_json"]),
        "overall_comment": row["overall_comment"],
        "strengths": json.loads(row["strengths_json"]),
        "issues": json.loads(row["issues_json"]),
        "suggestions": json.loads(row["suggestions_json"]),
        "risk_flags": json.loads(row["risk_flags_json"]),
        "rule_check": json.loads(row["rule_check_json"]),
        "source_code": row["source_code_snapshot"],
        "model_name": row["model_name"],
        "updated_at": row["updated_at"],
    }


@router.post("/grading-tasks/{task_id}/retry")
async def retry_task(task_id: int):
    task = grading_repo.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    _check_not_grading(task["assignment_id"])
    grading_repo.mark_pending(task_id)
    try:
        started_count = await grading_service.start_assignment_grading(task["assignment_id"], settings.grading_concurrency)
    except LLMConfigurationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"message": "已加入重试队列", "started_count": started_count}


@router.delete("/grading-tasks/{task_id}")
async def delete_task_record(task_id: int):
    task = grading_repo.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    _check_not_grading(task["assignment_id"])
    deleted = grading_repo.delete_task_record(task_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="任务不存在")
    return {"message": "批阅记录已删除", "task_id": task_id}


@router.get("/assignments/{assignment_id}/results/export")
async def export_results(assignment_id: int):
    csv_text = grading_service.export_results_csv(assignment_id)
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=assignment_{assignment_id}_results.csv"},
    )


# ========== Edit / Delete endpoints ==========


@router.put("/assignments/{assignment_id}")
async def update_assignment(assignment_id: int, body: AssignmentUpdateRequest):
    assignment = assignment_repo.get(assignment_id)
    if not assignment:
        raise HTTPException(status_code=404, detail="作业不存在")
    _check_not_grading(assignment_id)
    assignment_repo.update(assignment_id, body.model_dump())
    return {"message": "作业已更新"}


@router.delete("/assignments/{assignment_id}")
async def delete_assignment(assignment_id: int):
    assignment = assignment_repo.get(assignment_id)
    if not assignment:
        raise HTTPException(status_code=404, detail="作业不存在")
    _check_not_grading(assignment_id)
    # Collect disk files to remove
    files_to_remove: list[Path] = []
    if assignment.get("reference_file_path"):
        files_to_remove.append(Path(assignment["reference_file_path"]))
    with get_connection() as conn:
        submissions = conn.execute(
            "SELECT file_path FROM student_submissions WHERE assignment_id=?", (assignment_id,)
        ).fetchall()
    for sub in submissions:
        if sub.get("file_path"):
            files_to_remove.append(Path(sub["file_path"]))
    # Cascade delete in DB
    assignment_repo.delete(assignment_id)
    # Clean up disk files (best-effort)
    for f in files_to_remove:
        try:
            f.unlink(missing_ok=True)
        except OSError:
            pass
    return {"message": "作业已删除"}


@router.put("/results/{result_id}")
async def update_result(result_id: int, body: ResultUpdateRequest):
    row = grading_repo.get_result_detail(result_id)
    if not row:
        raise HTTPException(status_code=404, detail="结果不存在")
    _check_not_grading(row["assignment_id"])
    grading_repo.update_result(result_id, body.model_dump())
    return {"message": "成绩已更新"}


@router.delete("/results/{result_id}")
async def delete_result(result_id: int):
    row = grading_repo.get_result_detail(result_id)
    if not row:
        raise HTTPException(status_code=404, detail="结果不存在")
    _check_not_grading(row["assignment_id"])
    task_id = grading_repo.delete_result(result_id)
    return {"message": "结果已删除", "task_id": task_id}


progress_router = APIRouter()


@progress_router.websocket("/ws/assignments/{assignment_id}/progress")
async def progress_socket(websocket: WebSocket, assignment_id: int):
    await progress_hub.connect(assignment_id, websocket)
    try:
        await websocket.send_json(grading_repo.progress_summary(assignment_id))
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        await progress_hub.disconnect(assignment_id, websocket)
