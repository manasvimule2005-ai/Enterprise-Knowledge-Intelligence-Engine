export interface Citation {
  chunk_id: string;
  document_id: string;
  filename?: string;
  chunk_index: number;
  page_number?: number;
  text: string;
  heading: string;
  score: number;
}

export interface TraceStep {
  step: string;
  detail: string;
  timestamp_ms: number;
}

export interface AskResponse {
  answer: string;
  citations: Citation[];
  trace: TraceStep[];
  grounded: boolean;
  abstained: boolean;
  faithfulness: number;
  latency_ms: number;
  token_estimate: number;
  intent: string;
  cached?: boolean;
  conversation_id?: string;
  follow_up_questions?: string[];
}

export interface ConversationSummary {
  id: string;
  title: string;
  message_count: number;
  created_at: string;
  updated_at: string;
}

export interface ConversationMessage {
  id: string;
  sender: 'user' | 'agent';
  text: string;
  citations: Citation[];
  trace: TraceStep[];
  grounded: boolean;
  abstained: boolean;
  faithfulness: number;
  latency_ms: number;
  intent: string;
  follow_up_questions: string[];
  created_at: string;
}

export interface ConversationDetail {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  messages: ConversationMessage[];
}

export interface DocumentItem {
  id: string;
  filename: string;
  title: string;
  department: string;
  confidentiality: string;
  file_type: string;
  file_size: number;
  chunk_count: number;
  pii_types_redacted: string[];
  entities?: { text: string; label: string }[];
  summary: string;
  is_superseded: boolean;
  superseded_by?: string | null;
  processing_status?: string;
  created_at: string;
}

export interface DocumentDetail extends DocumentItem {
  content: string;
  chunks: {
    id: string;
    chunk_index: number;
    page_number?: number;
    heading_context: string;
    text: string;
  }[];
}

export interface GraphData {
  nodes: {
    id: string;
    label: string;
    type: 'document' | 'entity';
    department?: string;
    confidentiality?: string;
    is_superseded?: boolean;
    entity_label?: string;
  }[];
  edges: {
    source: string;
    target: string;
    relation: 'MENTIONS' | 'SUPERSEDES';
  }[];
}

export interface AuditEntry {
  id: string;
  user_id: string | null;
  query: string;
  answer: string;
  grounded: boolean;
  abstained: boolean;
  faithfulness_score: number;
  latency_ms: number;
  created_at: string;
}

const API_BASE = '';

export async function loginApi(email: string, password: string) {
  const res = await fetch(`${API_BASE}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) throw new Error('Invalid credentials');
  return res.json();
}

export async function askApi(query: string, token: string): Promise<AskResponse> {
  const res = await fetch(`${API_BASE}/ask`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ query }),
  });
  if (!res.ok) throw new Error('Query failed');
  return res.json();
}

export async function askStreamApi(
  query: string,
  token: string,
  callbacks: {
    onStep?: (step: TraceStep) => void;
    onToken?: (token: string) => void;
    onDone?: (meta: Partial<AskResponse>) => void;
  },
  conversationId?: string
): Promise<void> {
  const res = await fetch(`${API_BASE}/ask/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ query, conversation_id: conversationId || null }),
  });
  if (!res.ok || !res.body) throw new Error('Streaming query failed');

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split('\n\n');
    buffer = parts.pop() || '';
    for (const part of parts) {
      const line = part.trim();
      if (!line.startsWith('data:')) continue;
      const jsonStr = line.slice(5).trim();
      if (!jsonStr) continue;
      const event = JSON.parse(jsonStr);
      if (event.type === 'step' && callbacks.onStep) {
        callbacks.onStep({
          step: event.step,
          detail: event.detail || (event.chunks !== undefined ? `Retrieved ${event.chunks} chunks` : ''),
          timestamp_ms: 0,
        });
      } else if (event.type === 'token' && callbacks.onToken) {
        callbacks.onToken(event.token);
      } else if (event.type === 'done' && callbacks.onDone) {
        callbacks.onDone(event);
      }
    }
  }
}

export async function getHealthApi(): Promise<{ status: string; uptime_s: number; version: string }> {
  const res = await fetch(`${API_BASE}/health`);
  if (!res.ok) throw new Error('Health check failed');
  return res.json();
}

export async function getKnowledgeGraphApi(token: string): Promise<GraphData> {
  const res = await fetch(`${API_BASE}/documents/graph`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error('Failed to fetch knowledge graph');
  return res.json();
}

export async function getDocumentsApi(token: string): Promise<DocumentItem[]> {
  const res = await fetch(`${API_BASE}/documents`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error('Failed to fetch documents');
  return res.json();
}

export async function getDocumentDetailApi(id: string, token: string): Promise<DocumentDetail> {
  const res = await fetch(`${API_BASE}/documents/${id}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error('Failed to fetch document content');
  return res.json();
}

export async function uploadDocumentApi(
  file: File,
  department: string,
  confidentiality: string,
  token: string
) {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('department', department);
  formData.append('confidentiality', confidentiality);

  const res = await fetch(`${API_BASE}/documents`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Upload failed' }));
    throw new Error(err.detail || 'Upload failed');
  }
  return res.json();
}

export async function deleteDocumentApi(id: string, token: string) {
  const res = await fetch(`${API_BASE}/documents/${id}`, {
    method: 'DELETE',
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error('Delete failed');
}

export async function reprocessDocumentApi(id: string, token: string) {
  const res = await fetch(`${API_BASE}/documents/${id}/reprocess`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Reprocess failed' }));
    throw new Error(err.detail || 'Reprocess failed');
  }
  return res.json();
}

export async function getAuditLogsApi(token: string): Promise<AuditEntry[]> {
  const res = await fetch(`${API_BASE}/admin/audit`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error('Failed to fetch audit log');
  return res.json();
}

export async function getKnowledgeGapsApi(token: string) {
  const res = await fetch(`${API_BASE}/admin/gaps`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error('Failed to fetch knowledge gaps');
  return res.json();
}

export async function getContradictionsApi(token: string) {
  const res = await fetch(`${API_BASE}/admin/contradictions`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error('Failed to fetch contradictions');
  return res.json();
}

export interface EvalAblationMetrics {
  'p@1': number;
  'p@5': number;
  'r@1': number;
  'r@5': number;
  'r@10': number;
  mrr: number;
  'ndcg@5': number;
  latency_ms: number;
}

export interface EvalRagMetrics {
  answer_relevance: number;
  expected_match_rate: number;
  faithfulness: number;
  grounded_rate: number;
  abstention_precision: number;
  abstention_recall: number;
  avg_latency_ms: number;
  p95_latency_ms: number;
  total_prompt_tokens: number;
  total_completion_tokens: number;
  total_tokens: number;
  estimated_cost_usd: number;
  cloud_reference_cost_usd: number;
  llm_provider: string;
  embed_model: string;
}

export interface EvalQuestionResult {
  id: string;
  question: string;
  role: string;
  department: string;
  category: string;
  expected_doc: string;
  precision_at_5: number;
  recall_at_5: number;
  faithfulness: number;
  answer_relevance: number;
  abstained: boolean;
  latency_ms: number;
  tokens: number;
  passed: boolean;
}

export interface EvalRunResult {
  id?: string;
  run_label?: string;
  created_at?: string;
  dataset_size?: number;
  llm_provider?: string;
  embed_model?: string;
  ablation?: Record<string, EvalAblationMetrics>;
  rag_metrics?: EvalRagMetrics;
  security?: {
    access_control_tests: number;
    leaks_detected: number;
    leakage_rate: number;
  };
  per_question?: EvalQuestionResult[];
  duration_seconds?: number;
  markdown_report?: string;
  content?: string;
  exists: boolean;
}

export async function getLatestEvalApi(): Promise<EvalRunResult> {
  const res = await fetch(`${API_BASE}/eval/latest`);
  if (!res.ok) throw new Error('Failed to fetch eval results');
  return res.json();
}

export async function getEvalHistoryApi(token: string): Promise<EvalRunResult[]> {
  const res = await fetch(`${API_BASE}/eval/history`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error('Failed to fetch eval history');
  return res.json();
}

export async function getEvalRunApi(runId: string, token: string): Promise<EvalRunResult> {
  const res = await fetch(`${API_BASE}/eval/runs/${runId}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error('Failed to fetch eval run');
  return res.json();
}

export async function runEvalApi(token: string): Promise<EvalRunResult> {
  const res = await fetch(`${API_BASE}/eval/run`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error('Failed to trigger eval run');
  return res.json();
}

export async function submitFeedbackApi(
  query: string,
  answer: string,
  rating: number,
  token: string,
  comment: string = ''
) {
  const res = await fetch(`${API_BASE}/feedback`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ query, answer, rating, comment }),
  });
  if (!res.ok) throw new Error('Failed to submit feedback');
  return res.json();
}

export async function getConversationsApi(token: string): Promise<ConversationSummary[]> {
  const res = await fetch(`${API_BASE}/conversations`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error('Failed to load conversations');
  return res.json();
}

export async function createConversationApi(
  token: string,
  title: string = 'New Conversation'
): Promise<ConversationSummary> {
  const res = await fetch(`${API_BASE}/conversations`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ title }),
  });
  if (!res.ok) throw new Error('Failed to create conversation');
  return res.json();
}

export async function getConversationDetailApi(
  id: string,
  token: string
): Promise<ConversationDetail> {
  const res = await fetch(`${API_BASE}/conversations/${id}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error('Failed to load conversation');
  return res.json();
}

export async function deleteConversationApi(id: string, token: string): Promise<void> {
  const res = await fetch(`${API_BASE}/conversations/${id}`, {
    method: 'DELETE',
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error('Failed to delete conversation');
}
