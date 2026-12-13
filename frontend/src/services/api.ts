import type {
  DashboardStats,
  DatasetExample,
  DatasetItem,
  DemoSession,
  DemoStatus,
  DocumentChunk,
  DocumentItem,
  ExperimentComparison,
  ExperimentItem,
  ExperimentResult,
  HealthResponse,
  HealthResult,
  ImportResult,
  Project,
  QueryResponse,
  TokenResponse,
  TraceDetail,
  TraceItem,
  User,
  Workspace,
} from '../types/api'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'

export class ApiError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

interface RequestOptions {
  method?: string
  body?: unknown
  token?: string | null
  signal?: AbortSignal
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = {}
  if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json'
  }
  if (options.token) {
    headers.Authorization = `Bearer ${options.token}`
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: options.method ?? 'GET',
    headers,
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    signal: options.signal,
  })

  if (response.status === 204) {
    return undefined as T
  }

  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const detail =
      data && typeof data.detail === 'string' ? data.detail : 'Request failed'
    throw new ApiError(detail, response.status)
  }
  return data as T
}

export async function getHealth(signal?: AbortSignal): Promise<HealthResult> {
  const response = await fetch(`${API_BASE_URL}/health`, { signal })
  const body = (await response.json()) as HealthResponse
  return { ok: response.ok, httpStatus: response.status, body }
}

export function registerUser(payload: {
  email: string
  password: string
  full_name?: string
}): Promise<User> {
  return request<User>('/auth/register', { method: 'POST', body: payload })
}

export function loginUser(payload: {
  email: string
  password: string
}): Promise<TokenResponse> {
  return request<TokenResponse>('/auth/login', { method: 'POST', body: payload })
}

export function fetchMe(token: string): Promise<User> {
  return request<User>('/auth/me', { token })
}

export function getDemoStatus(signal?: AbortSignal): Promise<DemoStatus> {
  return request<DemoStatus>('/demo', { signal })
}

export function startDemoSession(): Promise<DemoSession> {
  return request<DemoSession>('/demo/session', { method: 'POST' })
}

export function listWorkspaces(token: string): Promise<Workspace[]> {
  return request<Workspace[]>('/workspaces', { token })
}

export function createWorkspace(token: string, name: string): Promise<Workspace> {
  return request<Workspace>('/workspaces', {
    method: 'POST',
    token,
    body: { name },
  })
}

export function listProjects(
  token: string,
  workspaceId?: string,
): Promise<Project[]> {
  const query = workspaceId
    ? `?workspace_id=${encodeURIComponent(workspaceId)}`
    : ''
  return request<Project[]>(`/projects${query}`, { token })
}

export function createProject(
  token: string,
  payload: { workspace_id: string; name: string; description?: string },
): Promise<Project> {
  return request<Project>('/projects', {
    method: 'POST',
    token,
    body: payload,
  })
}

export function deleteProject(token: string, projectId: string): Promise<void> {
  return request<void>(`/projects/${projectId}`, { method: 'DELETE', token })
}

export function listDocuments(
  token: string,
  projectId: string,
): Promise<DocumentItem[]> {
  return request<DocumentItem[]>(`/projects/${projectId}/documents`, { token })
}

export async function uploadDocument(
  token: string,
  projectId: string,
  file: File,
): Promise<DocumentItem> {
  const form = new FormData()
  form.append('file', file)

  const response = await fetch(
    `${API_BASE_URL}/projects/${projectId}/documents`,
    {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
      body: form,
    },
  )

  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const detail =
      data && typeof data.detail === 'string' ? data.detail : 'Upload failed'
    throw new ApiError(detail, response.status)
  }
  return data as DocumentItem
}

export function deleteDocument(
  token: string,
  documentId: string,
): Promise<void> {
  return request<void>(`/documents/${documentId}`, { method: 'DELETE', token })
}

export function listDocumentChunks(
  token: string,
  documentId: string,
): Promise<DocumentChunk[]> {
  return request<DocumentChunk[]>(`/documents/${documentId}/chunks`, { token })
}

export function queryProject(
  token: string,
  projectId: string,
  payload: { question: string; top_k?: number },
): Promise<QueryResponse> {
  return request<QueryResponse>(`/projects/${projectId}/query`, {
    method: 'POST',
    token,
    body: payload,
  })
}

export function listDatasets(
  token: string,
  projectId: string,
): Promise<DatasetItem[]> {
  return request<DatasetItem[]>(`/projects/${projectId}/datasets`, { token })
}

export function createDataset(
  token: string,
  projectId: string,
  payload: { name: string; description?: string },
): Promise<DatasetItem> {
  return request<DatasetItem>(`/projects/${projectId}/datasets`, {
    method: 'POST',
    token,
    body: payload,
  })
}

export function deleteDataset(token: string, datasetId: string): Promise<void> {
  return request<void>(`/datasets/${datasetId}`, { method: 'DELETE', token })
}

export function listDatasetExamples(
  token: string,
  datasetId: string,
): Promise<DatasetExample[]> {
  return request<DatasetExample[]>(`/datasets/${datasetId}/examples`, { token })
}

export function createDatasetExample(
  token: string,
  datasetId: string,
  payload: {
    question: string
    expected_answer: string
    reference_context?: string
    metadata?: Record<string, unknown>
  },
): Promise<DatasetExample> {
  return request<DatasetExample>(`/datasets/${datasetId}/examples`, {
    method: 'POST',
    token,
    body: payload,
  })
}

export function deleteDatasetExample(
  token: string,
  exampleId: string,
): Promise<void> {
  return request<void>(`/dataset-examples/${exampleId}`, {
    method: 'DELETE',
    token,
  })
}

export async function importDatasetCsv(
  token: string,
  datasetId: string,
  file: File,
): Promise<ImportResult> {
  const form = new FormData()
  form.append('file', file)

  const response = await fetch(`${API_BASE_URL}/datasets/${datasetId}/import`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
    body: form,
  })

  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const detail =
      data && typeof data.detail === 'string' ? data.detail : 'Import failed'
    throw new ApiError(detail, response.status)
  }
  return data as ImportResult
}

export function listExperiments(
  token: string,
  projectId: string,
): Promise<ExperimentItem[]> {
  return request<ExperimentItem[]>(`/projects/${projectId}/experiments`, { token })
}

export function createExperiment(
  token: string,
  projectId: string,
  payload: {
    dataset_id: string
    name?: string
    retrieval_top_k?: number
    metrics?: string[]
    enable_llm_judge?: boolean
  },
): Promise<ExperimentItem> {
  return request<ExperimentItem>(`/projects/${projectId}/experiments`, {
    method: 'POST',
    token,
    body: payload,
  })
}

export function getExperiment(
  token: string,
  experimentId: string,
): Promise<ExperimentItem> {
  return request<ExperimentItem>(`/experiments/${experimentId}`, { token })
}

export function listExperimentResults(
  token: string,
  experimentId: string,
): Promise<ExperimentResult[]> {
  return request<ExperimentResult[]>(`/experiments/${experimentId}/results`, {
    token,
  })
}

export function compareExperiments(
  token: string,
  baseExperimentId: string,
  candidateExperimentId: string,
): Promise<ExperimentComparison> {
  const query = new URLSearchParams({
    base_experiment_id: baseExperimentId,
    candidate_experiment_id: candidateExperimentId,
  })
  return request<ExperimentComparison>(`/experiments/compare?${query.toString()}`, {
    token,
  })
}

export function listProjectTraces(
  token: string,
  projectId: string,
  options: { experimentId?: string; kind?: string; limit?: number } = {},
): Promise<TraceItem[]> {
  const query = new URLSearchParams()
  if (options.experimentId) query.set('experiment_id', options.experimentId)
  if (options.kind) query.set('kind', options.kind)
  if (options.limit) query.set('limit', String(options.limit))
  const suffix = query.size > 0 ? `?${query.toString()}` : ''
  return request<TraceItem[]>(`/projects/${projectId}/traces${suffix}`, { token })
}

export function getTrace(token: string, traceId: string): Promise<TraceDetail> {
  return request<TraceDetail>(`/traces/${traceId}`, { token })
}

export function getDashboardStats(token: string): Promise<DashboardStats> {
  return request<DashboardStats>('/dashboard/stats', { token })
}
