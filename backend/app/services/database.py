from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from app.core.config import ensure_runtime_dirs, settings


def _dict_factory(cursor: sqlite3.Cursor, row: tuple):
    return {column[0]: row[index] for index, column in enumerate(cursor.description)}


def init_db() -> None:
    ensure_runtime_dirs()
    Path(settings.db_path).parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(settings.db_path) as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS assignments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                requirements TEXT NOT NULL,
                grading_rubric TEXT NOT NULL,
                full_score INTEGER NOT NULL,
                reference_filename TEXT NOT NULL,
                reference_file_path TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'draft',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS upload_batches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                assignment_id INTEGER NOT NULL,
                total_count INTEGER NOT NULL,
                success_count INTEGER NOT NULL,
                failed_count INTEGER NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (assignment_id) REFERENCES assignments(id)
            );

            CREATE TABLE IF NOT EXISTS student_submissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                assignment_id INTEGER NOT NULL,
                student_no TEXT NOT NULL DEFAULT '',
                student_name TEXT NOT NULL DEFAULT '',
                filename TEXT NOT NULL,
                file_path TEXT NOT NULL,
                source_code_snapshot TEXT NOT NULL,
                upload_batch_id INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (assignment_id) REFERENCES assignments(id),
                FOREIGN KEY (upload_batch_id) REFERENCES upload_batches(id)
            );

            CREATE TABLE IF NOT EXISTS grading_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                assignment_id INTEGER NOT NULL,
                submission_id INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                progress_message TEXT NOT NULL DEFAULT '',
                retry_count INTEGER NOT NULL DEFAULT 0,
                error_message TEXT NOT NULL DEFAULT '',
                started_at TEXT,
                finished_at TEXT,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (assignment_id) REFERENCES assignments(id),
                FOREIGN KEY (submission_id) REFERENCES student_submissions(id)
            );

            CREATE TABLE IF NOT EXISTS grading_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER NOT NULL UNIQUE,
                suggested_score INTEGER,
                dimension_scores_json TEXT NOT NULL,
                overall_comment TEXT NOT NULL,
                strengths_json TEXT NOT NULL,
                issues_json TEXT NOT NULL,
                suggestions_json TEXT NOT NULL,
                risk_flags_json TEXT NOT NULL,
                rule_check_json TEXT NOT NULL,
                model_name TEXT NOT NULL,
                raw_response_excerpt TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (task_id) REFERENCES grading_tasks(id)
            );
            """
        )
        connection.commit()


@contextmanager
def get_connection():
    connection = sqlite3.connect(settings.db_path, check_same_thread=False)
    connection.row_factory = _dict_factory
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        yield connection
        connection.commit()
    finally:
        connection.close()

