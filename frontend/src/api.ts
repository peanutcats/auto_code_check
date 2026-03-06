import type { AssignmentDetail, AssignmentListItem, LLMConfigPayload, LLMStatus, LLMTestResult, ProgressResponse, ResultDetail, ResultSummary } from './types';

const envApiBase = import.meta.env.VITE_API_BASE?.trim();
const API_BASE = envApiBase
  ? envApiBase.replace(/\/$/, '')
  : typeof window !== 'undefined'
    ? window.location.origin
    : 'http://127.0.0.1:8000';

function getWsBase(): string {
  if (envApiBase) {
    return API_BASE.replace('http://', 'ws://').replace('https://', 'wss://');
  }
  if (typeof window !== 'undefined') {
    return `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}`;
  }
  return 'ws://127.0.0.1:8000';
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${url}`, init);
  if (!response.ok) {
    const text = await response.text();
    let errorMessage = text || '请求失败';
    try {
      const parsed = JSON.parse(text) as { detail?: string };
      errorMessage = parsed.detail || errorMessage;
    } catch {
      // 保持原始文本错误信息
    }
    throw new Error(errorMessage);
  }
  const contentType = response.headers.get('content-type') ?? '';
  if (contentType.includes('application/json')) {
    return response.json() as Promise<T>;
  }
  return response.text() as unknown as T;
}

export const api = {
  createAssignment(formData: FormData) {
    return request<{ assignment_id: number }>('/api/assignments', {
      method: 'POST',
      body: formData
    });
  },
  activateAssignment(id: number) {
    return request<{ message: string }>(`/api/assignments/${id}/activate`, { method: 'POST' });
  },
  listAssignments() {
    return request<AssignmentListItem[]>('/api/assignments');
  },
  getAssignment(id: number) {
    return request<AssignmentDetail>(`/api/assignments/${id}`);
  },
  getLLMStatus() {
    return request<LLMStatus>('/api/settings/llm');
  },
  updateLLMSettings(data: LLMConfigPayload) {
    return request<LLMStatus>('/api/settings/llm', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data)
    });
  },
  testLLMSettings(data: LLMConfigPayload) {
    return request<LLMTestResult>('/api/settings/llm/test', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data)
    });
  },
  uploadSubmissions(id: number, formData: FormData) {
    return request<{ batch_id: number; success_count: number; failed_count: number }>(`/api/assignments/${id}/submissions/upload`, {
      method: 'POST',
      body: formData
    });
  },
  startGrading(id: number) {
    return request<{ started_count: number }>(`/api/assignments/${id}/grading/start`, {
      method: 'POST'
    });
  },
  getProgress(id: number) {
    return request<ProgressResponse>(`/api/assignments/${id}/grading/progress`);
  },
  listResults(id: number) {
    return request<ResultSummary[]>(`/api/assignments/${id}/results`);
  },
  getResult(id: number) {
    return request<ResultDetail>(`/api/results/${id}`);
  },
  retryTask(taskId: number) {
    return request<{ message: string }>(`/api/grading-tasks/${taskId}/retry`, { method: 'POST' });
  },
  deleteTaskRecord(taskId: number) {
    return request<{ message: string; task_id: number }>(`/api/grading-tasks/${taskId}`, {
      method: 'DELETE'
    });
  },
  updateAssignment(id: number, data: Record<string, unknown>) {
    return request<{ message: string }>(`/api/assignments/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data)
    });
  },
  deleteAssignment(id: number) {
    return request<{ message: string }>(`/api/assignments/${id}`, { method: 'DELETE' });
  },
  updateResult(id: number, data: Record<string, unknown>) {
    return request<{ message: string }>(`/api/results/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data)
    });
  },
  deleteResult(id: number) {
    return request<{ message: string; task_id: number }>(`/api/results/${id}`, { method: 'DELETE' });
  },
  exportResults(id: number) {
    return `${API_BASE}/api/assignments/${id}/results/export`;
  },
  progressSocket(id: number) {
    return new WebSocket(`${getWsBase()}/ws/assignments/${id}/progress`);
  }
};
