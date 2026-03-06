export interface AssignmentListItem {
  id: number;
  title: string;
  description: string;
  full_score: number;
  status: string;
  created_at: string;
}

export interface AssignmentDetail extends AssignmentListItem {
  requirements: string;
  grading_rubric: string;
  reference_filename: string;
}

export interface ProgressResponse {
  assignment_id: number;
  total_count: number;
  pending_count: number;
  processing_count: number;
  success_count: number;
  failed_count: number;
  status: string;
  latest_message: string;
}

export interface ResultSummary {
  result_id: number;
  task_id: number;
  submission_id: number;
  student_no: string;
  student_name: string;
  filename: string;
  status: string;
  suggested_score: number | null;
  risk_flags: string[];
  error_message: string;
  progress_message: string;
  updated_at: string;
}

export interface ResultDetail extends ResultSummary {
  dimension_scores: Record<string, number>;
  overall_comment: string;
  strengths: string[];
  issues: string[];
  suggestions: string[];
  rule_check: Record<string, unknown>;
  source_code: string;
  model_name: string;
}

export interface LLMStatus {
  provider: string;
  model_name: string;
  ready: boolean;
  using_mock_fallback: boolean;
  message: string;
  base_url: string;
  api_path: string;
  timeout_seconds: number;
  temperature: number;
  extra_headers: Record<string, string>;
  api_key_configured: boolean;
  api_key_masked: string;
}

export interface LLMConfigPayload {
  provider: string;
  base_url: string;
  api_key?: string;
  clear_api_key?: boolean;
  api_path: string;
  model_name: string;
  timeout_seconds: number;
  temperature: number;
  extra_headers: Record<string, string> | string;
}

export interface LLMTestResult {
  success: boolean;
  message: string;
  provider: string;
  model_name: string;
  base_url: string;
  latency_ms: number | null;
  response_excerpt: string;
}
