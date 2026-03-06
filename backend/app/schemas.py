from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class APIModel(BaseModel):
    model_config = ConfigDict(protected_namespaces=())


class AssignmentListItem(APIModel):
    id: int
    title: str
    description: str
    full_score: int
    status: str
    created_at: datetime


class AssignmentDetail(AssignmentListItem):
    requirements: str
    grading_rubric: str
    reference_filename: str


class UploadResult(APIModel):
    batch_id: int
    total_count: int
    success_count: int
    failed_count: int
    items: list[dict[str, Any]]


class BatchStatus(APIModel):
    batch_id: int
    assignment_id: int
    total_count: int
    success_count: int
    failed_count: int
    status: str
    created_at: datetime


class ProgressResponse(APIModel):
    assignment_id: int
    total_count: int
    pending_count: int
    processing_count: int
    success_count: int
    failed_count: int
    status: str
    latest_message: str = ""


class ResultSummary(APIModel):
    result_id: int
    task_id: int
    submission_id: int
    student_no: str
    student_name: str
    filename: str
    status: str
    suggested_score: int | None
    risk_flags: list[str] = Field(default_factory=list)
    error_message: str = ""
    progress_message: str = ""
    updated_at: datetime


class ResultDetail(APIModel):
    result_id: int
    task_id: int
    submission_id: int
    student_no: str
    student_name: str
    filename: str
    status: str
    suggested_score: int | None
    dimension_scores: dict[str, int]
    overall_comment: str
    strengths: list[str]
    issues: list[str]
    suggestions: list[str]
    risk_flags: list[str]
    rule_check: dict[str, Any]
    source_code: str
    model_name: str
    updated_at: datetime


class StartGradingResponse(APIModel):
    assignment_id: int
    started_count: int
    status: str


class LLMStatusResponse(APIModel):
    provider: str
    model_name: str
    ready: bool
    using_mock_fallback: bool
    message: str
    base_url: str = ""
    api_path: str = "/chat/completions"
    timeout_seconds: float = 30
    temperature: float = 0.2
    extra_headers: dict[str, str] = Field(default_factory=dict)
    api_key_configured: bool = False
    api_key_masked: str = ""


class LLMConfigUpdateRequest(APIModel):
    provider: str = "mock"
    base_url: str = ""
    api_key: str | None = None
    clear_api_key: bool = False
    api_path: str = "/chat/completions"
    model_name: str = ""
    timeout_seconds: float = 30
    temperature: float = 0.2
    extra_headers: dict[str, str] | str = Field(default_factory=dict)


class LLMTestResponse(APIModel):
    success: bool
    message: str
    provider: str
    model_name: str
    base_url: str = ""
    latency_ms: int | None = None
    response_excerpt: str = ""


class AssignmentUpdateRequest(APIModel):
    title: str
    description: str
    requirements: str
    grading_rubric: str
    full_score: int


class ResultUpdateRequest(APIModel):
    suggested_score: int
    dimension_scores: dict[str, int]
    overall_comment: str
