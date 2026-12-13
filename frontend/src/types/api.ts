export interface HealthChecks {
  database: string
  pgvector: boolean
}

export interface HealthResponse {
  status: string
  app: string
  environment: string
  version: string
  checks: HealthChecks
}

export interface HealthResult {
  ok: boolean
  httpStatus: number
  body: HealthResponse
}

export interface User {
  id: string
  email: string
  full_name: string | null
  is_active: boolean
  is_demo: boolean
  created_at: string
}

export interface TokenResponse {
  access_token: string
  token_type: string
}

export interface DemoStatus {
  enabled: boolean
  seeded: boolean
  read_only: boolean
  registration_enabled: boolean
  demo_email: string | null
  message: string
}

export interface DemoSession {
  access_token: string
  token_type: string
  expires_in: number
  demo: boolean
  read_only: boolean
}

export interface Workspace {
  id: string
  name: string
  owner_id: string
  created_at: string
  updated_at: string
}

export interface Project {
  id: string
  workspace_id: string
  name: string
  description: string | null
  created_at: string
  updated_at: string
}

export interface DocumentItem {
  id: string
  project_id: string
  filename: string
  content_type: string
  size_bytes: number
  status: string
  error: string | null
  chunk_count: number
  created_at: string
  updated_at: string
}

export interface DocumentChunk {
  id: string
  document_id: string
  chunk_index: number
  content: string
  char_count: number
  created_at: string
}

export interface RetrievedChunk {
  chunk_id: string
  document_id: string
  filename: string
  chunk_index: number
  content: string
  score: number
}

export interface QueryResponse {
  question: string
  answer: string
  provider: string
  model: string
  usage: Record<string, number> | null
  retrieval_ms: number
  generation_ms: number
  latency_ms: number
  chunks: RetrievedChunk[]
  trace_id: string | null
}

export interface DatasetItem {
  id: string
  project_id: string
  name: string
  description: string | null
  example_count: number
  created_at: string
  updated_at: string
}

export interface DatasetExample {
  id: string
  dataset_id: string
  question: string
  expected_answer: string
  reference_context: string | null
  metadata: Record<string, unknown>
  created_at: string
  updated_at: string
}

export interface ImportRowError {
  row: number
  error: string
}

export interface ImportResult {
  total_rows: number
  imported: number
  skipped_duplicates: number
  invalid_row_count: number
  invalid_rows: ImportRowError[]
}

export interface ExperimentConfig {
  snapshot_version: number
  dataset: {
    id: string
    name: string
    description: string | null
    example_count: number
  }
  retrieval: {
    top_k: number
    max_context_chars: number
    embedding_provider: string
    embedding_model: string
    embedding_dimension: number
  }
  llm: {
    provider: string
    model: string
    temperature: number
  }
  evaluation: {
    metrics: string[]
    enable_llm_judge: boolean
    metric_versions: Record<string, string>
  }
}

export interface AggregateMetric {
  mean: number
  min: number
  max: number
  count: number
}

export interface ExperimentAggregateMetrics {
  metrics: Record<string, AggregateMetric>
  duration_ms?: number
}

export interface ExperimentItem {
  id: string
  project_id: string
  dataset_id: string
  job_id: string | null
  name: string | null
  status: string
  config: ExperimentConfig
  aggregate_metrics: ExperimentAggregateMetrics | null
  example_count: number
  succeeded_count: number
  failed_count: number
  error: string | null
  started_at: string | null
  finished_at: string | null
  created_at: string
  updated_at: string
}

export interface ExperimentMetricResult {
  name: string
  score: number
  method: string
  version: string
  evaluator_model: string | null
  details: Record<string, unknown>
  error: string | null
}

export interface ExperimentResult {
  id: string
  experiment_id: string
  dataset_example_id: string | null
  position: number
  status: string
  question: string
  expected_answer: string
  reference_context: string | null
  metadata: Record<string, unknown>
  answer: string | null
  provider: string | null
  model: string | null
  usage: Record<string, number> | null
  retrieval_ms: number | null
  generation_ms: number | null
  latency_ms: number | null
  retrieved_chunks: RetrievedChunk[]
  metrics: Record<string, ExperimentMetricResult>
  error: string | null
  created_at: string
  updated_at: string
}

export interface MetricDelta {
  name: string
  base_mean: number | null
  candidate_mean: number | null
  delta: number | null
}

export interface ConfigDifference {
  path: string
  base: unknown
  candidate: unknown
}

export interface ComparisonResultView {
  id: string
  position: number
  status: string
  question: string
  answer: string | null
  metrics: Record<string, ExperimentMetricResult>
  error: string | null
}

export interface ExampleComparisonView {
  key: string
  question: string
  reference_context: string | null
  base_result: ComparisonResultView | null
  candidate_result: ComparisonResultView | null
  base_metrics: Record<string, number>
  candidate_metrics: Record<string, number>
}

export interface ExperimentComparison {
  base_id: string
  candidate_id: string
  base_name: string | null
  candidate_name: string | null
  base_status: string
  candidate_status: string
  same_dataset: boolean
  metric_deltas: MetricDelta[]
  base_latency_ms: number | null
  candidate_latency_ms: number | null
  latency_delta_ms: number | null
  base_example_count: number
  candidate_example_count: number
  base_failed_count: number
  candidate_failed_count: number
  config_differences: ConfigDifference[]
  examples: ExampleComparisonView[]
}

export interface TraceEventItem {
  id: string
  trace_id: string
  sequence: number
  name: string
  status: string
  duration_ms: number | null
  detail: Record<string, unknown>
  created_at: string
  updated_at: string
}

export interface TraceItem {
  id: string
  project_id: string
  experiment_id: string | null
  experiment_result_id: string | null
  kind: string
  status: string
  question: string
  answer: string | null
  provider: string | null
  model: string | null
  usage: Record<string, number> | null
  retrieval_ms: number | null
  generation_ms: number | null
  latency_ms: number | null
  retry_count: number
  retrieved_chunks: RetrievedChunk[]
  error: string | null
  created_at: string
  updated_at: string
}

export interface TraceDetail extends TraceItem {
  events: TraceEventItem[]
}

export interface DashboardStats {
  workspace_count: number
  project_count: number
  document_count: number
  indexed_document_count: number
  experiment_count: number
  succeeded_experiment_count: number
  failed_experiment_count: number
  running_experiment_count: number
  queued_experiment_count: number
}
