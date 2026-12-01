export interface ComputedMetrics {
  lme: number;
  rtl: number;
  icg: number;
  iac: number;
}

export type LevelChangeType = 'PROMOTE' | 'DEMOTE' | 'MAINTAIN';

export interface ClinicalEvaluationSummary {
  level_change: LevelChangeType;
  assigned_level_effective: number;
  consecutive_deficitary_sessions: number;
  lag_tickets_emitted: boolean;
  target_lag_phonemes: string[];
}

export interface ClinicalEvaluationOutputSchema {
  clinical_reasoning_cot?: string | null;
  session_id: string;
  patient_id: string;
  computed_metrics: ComputedMetrics;
  clinical_evaluation: ClinicalEvaluationSummary;
  parent_report_markdown: string;
  rag_summary_text: string;
  next_session_plan?: Record<string, unknown> | null;
}

export interface ChatHistoryMessage {
  role: 'user' | 'assistant';
  text: string;
}

export interface ChatbotAskRequest {
  patient_id: string;
  message: string;
  history: ChatHistoryMessage[];
}

export interface ChatbotAskResponse {
  patient_id: string;
  reply: string;
  model_used: string;
  source: 'gemini' | 'fallback';
  red_flag_detected: boolean;
  suggested_followups: string[];
}

export interface ResourceAtomResponse {
  atom_id: string;
  target_phoneme?: string | null;
  suggested_level: number;
  semantic_category: string;
  articulation_difficulty: string;
  template: string;
  hardware: string;
  target_metric: string;
  config: Record<string, unknown>;
  created_at?: string;
}

export interface AtomListResponse {
  total: number;
  items: ResourceAtomResponse[];
}

export interface RAGMemoryItem {
  memory_id: number;
  session_id: string;
  rag_summary: string;
  created_at?: string | null;
}

export interface TelemetryStatusResponse {
  session_id: string;
  patient_id: string;
  status: 'RECEIVED' | 'PROCESSING' | 'PROCESSED' | 'FAILED';
  created_at?: string;
  updated_at?: string;
}
