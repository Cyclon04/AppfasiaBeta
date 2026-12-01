import {
  ClinicalMetricsSummary,
  PatientDashboardResponse,
  SessionHistoryItem,
} from '../../types/dashboard';
import { OfflineSyncManager } from '../sync/OfflineSyncManager';
import { apiClient } from './client';

const round1 = (val: unknown): number => {
  const num = typeof val === 'number' && Number.isFinite(val) ? val : 0;
  return Math.round(num * 10) / 10;
};

const round2 = (val: unknown): number => {
  const num = typeof val === 'number' && Number.isFinite(val) ? val : 0;
  return Math.round(num * 100) / 100;
};

export const dashboardService = {
  async getPatientDashboard(patientId: string): Promise<PatientDashboardResponse> {
    // Attempt flushing any pending offline telemetry/notes before fetching dashboard
    try {
      await OfflineSyncManager.flushAllPending();
    } catch {
      // Ignore sync errors
    }

    const response = await apiClient.get<Record<string, any>>(
      `/api/v1/patients/${patientId}/dashboard`
    );
    const raw = response.data || {};
    const profile = raw.patient_profile || {};

    const history: Record<string, any>[] = Array.isArray(raw.metrics_history)
      ? raw.metrics_history
      : [];
    const latest = history.length > 0 ? history[history.length - 1] : null;

    const clinical_summary: ClinicalMetricsSummary = {
      ipf_avg: latest ? round1(latest.ipf_avg ?? latest.ipf_score) : 0.0,
      icr_avg: latest ? round1(latest.icr ?? latest.icr_score) : 0.0,
      tra_avg_sec: latest ? round1(latest.tra_avg ?? latest.tra_avg_sec) : 0.0,
      lme_avg: latest ? round2(latest.lme ?? latest.lme_score) : 0.0,
      rtl_avg: latest ? round2(latest.rtl ?? latest.rtl_score) : 0.0,
      icg_avg: latest ? round1(latest.icg ?? latest.icg_score) : 0.0,
      iac_avg: latest ? round1(latest.iac ?? latest.iac_score) : 0.0,
    };

    const session_history: SessionHistoryItem[] = history.map((m: Record<string, any>) => {
      const dateRaw = m.session_date || m.recorded_at;
      return {
        session_id: String(m.session_id || ''),
        date: dateRaw ? new Date(dateRaw).toLocaleDateString() : 'Reciente',
        mode: m.session_mode || 'REGULAR_LESSON',
        assigned_level: typeof m.assigned_level === 'number' ? m.assigned_level : undefined,
        duration_sec: typeof m.duration_sec === 'number' ? m.duration_sec : undefined,
        ipf_score: round1(m.ipf_avg ?? m.ipf_score),
        icr_score: round1(m.icr ?? m.icr_score),
        tra_avg: round1(m.tra_avg ?? m.tra_avg_sec),
        lme: round2(m.lme ?? m.lme_score),
        rtl: round2(m.rtl ?? m.rtl_score),
        icg: round1(m.icg ?? m.icg_score),
        iac: round1(m.iac ?? m.iac_score),
        level_change: m.level_change || 'MAINTAIN',
        termination_reason: m.termination_reason || 'COMPLETED_NORMALLY',
      };
    });

    const currentLevel = profile.current_level || 1;
    const totalSessions =
      typeof raw.total_sessions_completed === 'number'
        ? raw.total_sessions_completed
        : history.length;

    const dosageLimit =
      typeof raw.daily_dosage_limit_sec === 'number'
        ? raw.daily_dosage_limit_sec
        : OfflineSyncManager.getDailyDosageLimitForLevel(currentLevel);

    const localDosageUsed = await OfflineSyncManager.getDailyDosageUsedSeconds(patientId);
    const backendDosageUsed =
      typeof raw.daily_dosage_used_sec === 'number' ? raw.daily_dosage_used_sec : 0;
    const effectiveDosageUsed = Math.max(backendDosageUsed, localDosageUsed);
    const effectiveDosageRemaining = Math.max(0, dosageLimit - effectiveDosageUsed);

    return {
      patient_id: profile.patient_id || patientId,
      first_name: profile.first_name || 'Paciente',
      current_level: currentLevel,
      consecutive_deficitary_count:
        raw.consecutive_deficitary_count ?? profile.consecutive_deficitary_count ?? 0,
      streak_days: typeof raw.streak_days === 'number' ? raw.streak_days : 0,
      total_sessions_completed: totalSessions,
      has_clinical_data: history.length > 0,
      coins_earned: totalSessions * 30,
      active_lag_tickets: Array.isArray(raw.active_lag_tickets)
        ? raw.active_lag_tickets
        : Array.isArray(profile.active_lag_tickets)
        ? profile.active_lag_tickets
        : [],
      pending_context_tags: Array.isArray(raw.pending_context_tags)
        ? raw.pending_context_tags
        : Array.isArray(profile.pending_context_tags)
        ? profile.pending_context_tags
        : [],
      pending_milestones: Array.isArray(raw.pending_milestones)
        ? raw.pending_milestones
        : Array.isArray(profile.pending_milestones)
        ? profile.pending_milestones
        : [],
      daily_dosage_limit_sec: dosageLimit,
      daily_dosage_used_sec: effectiveDosageUsed,
      daily_dosage_remaining_sec: effectiveDosageRemaining,
      clinical_summary,
      latest_guardian_report: raw.latest_report_markdown || undefined,
      session_history,
      clinical_alerts: Array.isArray(raw.clinical_alerts) ? raw.clinical_alerts : [],
      home_recommendations: Array.isArray(raw.home_recommendations)
        ? raw.home_recommendations
        : [],
    };
  },
};
