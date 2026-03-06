from pathlib import Path

from app.core.config import settings
from app.services.database import get_connection, init_db
from app.services.repositories import GradingRepository


def test_list_pending_tasks_excludes_failed(tmp_path) -> None:
    original_db_path = settings.db_path
    original_reference_dir = settings.reference_dir
    original_submission_dir = settings.submission_dir
    original_runtime_settings_path = settings.runtime_settings_path
    try:
        settings.db_path = tmp_path / "app.db"
        settings.reference_dir = tmp_path / "reference"
        settings.submission_dir = tmp_path / "submissions"
        settings.runtime_settings_path = tmp_path / "runtime_settings.json"
        init_db()

        with get_connection() as connection:
            connection.execute(
                """
                INSERT INTO assignments (
                    title, description, requirements, grading_rubric, full_score,
                    reference_filename, reference_file_path, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "测试作业",
                    "desc",
                    "req",
                    "rubric",
                    100,
                    "answer.py",
                    str(Path(tmp_path) / "answer.py"),
                    "active",
                    "2026-03-06T00:00:00+00:00",
                    "2026-03-06T00:00:00+00:00",
                ),
            )
            assignment_id = connection.execute("SELECT id FROM assignments").fetchone()["id"]
            connection.execute(
                """
                INSERT INTO upload_batches (
                    assignment_id, total_count, success_count, failed_count, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (assignment_id, 2, 0, 0, "completed", "2026-03-06T00:00:00+00:00"),
            )
            batch_id = connection.execute("SELECT id FROM upload_batches").fetchone()["id"]
            for filename, status in (("pending.py", "pending"), ("failed.py", "failed")):
                connection.execute(
                    """
                    INSERT INTO student_submissions (
                        assignment_id, student_no, student_name, filename, file_path,
                        source_code_snapshot, upload_batch_id, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        assignment_id,
                        "",
                        filename.replace(".py", ""),
                        filename,
                        str(Path(tmp_path) / filename),
                        "print('hello')",
                        batch_id,
                        "2026-03-06T00:00:00+00:00",
                    ),
                )
                submission_id = connection.execute("SELECT id FROM student_submissions ORDER BY id DESC LIMIT 1").fetchone()["id"]
                connection.execute(
                    """
                    INSERT INTO grading_tasks (assignment_id, submission_id, status, updated_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (assignment_id, submission_id, status, "2026-03-06T00:00:00+00:00"),
                )

        tasks = GradingRepository().list_pending_tasks(assignment_id)
        assert len(tasks) == 1
        assert tasks[0]["filename"] == "pending.py"
    finally:
        settings.db_path = original_db_path
        settings.reference_dir = original_reference_dir
        settings.submission_dir = original_submission_dir
        settings.runtime_settings_path = original_runtime_settings_path


def test_delete_task_record_removes_item_from_result_list(tmp_path) -> None:
    original_db_path = settings.db_path
    original_reference_dir = settings.reference_dir
    original_submission_dir = settings.submission_dir
    original_runtime_settings_path = settings.runtime_settings_path
    try:
        settings.db_path = tmp_path / "app.db"
        settings.reference_dir = tmp_path / "reference"
        settings.submission_dir = tmp_path / "submissions"
        settings.runtime_settings_path = tmp_path / "runtime_settings.json"
        init_db()

        with get_connection() as connection:
            connection.execute(
                """
                INSERT INTO assignments (
                    title, description, requirements, grading_rubric, full_score,
                    reference_filename, reference_file_path, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "测试作业",
                    "desc",
                    "req",
                    "rubric",
                    100,
                    "answer.py",
                    str(Path(tmp_path) / "answer.py"),
                    "active",
                    "2026-03-06T00:00:00+00:00",
                    "2026-03-06T00:00:00+00:00",
                ),
            )
            assignment_id = connection.execute("SELECT id FROM assignments").fetchone()["id"]
            connection.execute(
                """
                INSERT INTO upload_batches (
                    assignment_id, total_count, success_count, failed_count, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (assignment_id, 1, 1, 0, "completed", "2026-03-06T00:00:00+00:00"),
            )
            batch_id = connection.execute("SELECT id FROM upload_batches").fetchone()["id"]
            connection.execute(
                """
                INSERT INTO student_submissions (
                    assignment_id, student_no, student_name, filename, file_path,
                    source_code_snapshot, upload_batch_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    assignment_id,
                    "001",
                    "张三",
                    "001_张三.py",
                    str(Path(tmp_path) / "001_张三.py"),
                    "print('hello')",
                    batch_id,
                    "2026-03-06T00:00:00+00:00",
                ),
            )
            submission_id = connection.execute("SELECT id FROM student_submissions").fetchone()["id"]
            connection.execute(
                """
                INSERT INTO grading_tasks (
                    assignment_id, submission_id, status, progress_message, updated_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (assignment_id, submission_id, "success", "批阅完成", "2026-03-06T00:00:00+00:00"),
            )
            task_id = connection.execute("SELECT id FROM grading_tasks").fetchone()["id"]
            connection.execute(
                """
                INSERT INTO grading_results (
                    task_id, suggested_score, dimension_scores_json, overall_comment,
                    strengths_json, issues_json, suggestions_json, risk_flags_json,
                    rule_check_json, model_name, raw_response_excerpt, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    90,
                    '{"正确性": 30}',
                    "ok",
                    '[]',
                    '[]',
                    '[]',
                    '[]',
                    '{}',
                    "demo-model",
                    "raw",
                    "2026-03-06T00:00:00+00:00",
                    "2026-03-06T00:00:00+00:00",
                ),
            )

        repo = GradingRepository()
        assert len(repo.list_results(assignment_id)) == 1
        assert repo.delete_task_record(task_id) is True
        assert repo.list_results(assignment_id) == []
    finally:
        settings.db_path = original_db_path
        settings.reference_dir = original_reference_dir
        settings.submission_dir = original_submission_dir
        settings.runtime_settings_path = original_runtime_settings_path
