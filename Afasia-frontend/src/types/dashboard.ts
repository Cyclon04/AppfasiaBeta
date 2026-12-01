export interface ClinicalMetricsSummary {
  ipf_avg?: number;
  icr_avg?: number;
  tra_avg_sec?: number;
  lme_avg?: number;
  rtl_avg?: number;
  icg_avg?: number;
  iac_avg?: number;
}

export interface SessionHistoryItem {
  session_id: string;
  date?: string;
  mode?: string;
  assigned_level?: number;
  duration_sec?: number;
  ipf_score?: number;
  icr_score?: number;
  tra_avg?: number;
  lme?: number;
  rtl?: number;
  icg?: number;
  iac?: number;
  level_change?: string;
  termination_reason?: string;
}

export interface PatientDashboardResponse {
  patient_id: string;
  first_name: string;
  current_level: number;
  consecutive_deficitary_count: number;
  streak_days: number;
  total_sessions_completed?: number;
  has_clinical_data?: boolean;
  coins_earned: number;
  active_lag_tickets?: string[];
  pending_context_tags?: string[];
  pending_milestones?: string[];
  daily_dosage_limit_sec?: number;
  daily_dosage_used_sec?: number;
  daily_dosage_remaining_sec?: number;
  clinical_summary: ClinicalMetricsSummary;
  latest_guardian_report?: string;
  session_history: SessionHistoryItem[];
  clinical_alerts?: string[];
  home_recommendations?: string[];
}
