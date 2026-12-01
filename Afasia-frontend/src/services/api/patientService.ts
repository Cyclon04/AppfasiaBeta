import {
  Patient,
  PatientCreateRequest,
  PatientUpdateRequest,
} from '../../types/auth';
import { RAGMemoryItem } from '../../types/clinical';
import { OfflineSyncManager } from '../sync/OfflineSyncManager';
import { apiClient } from './client';

export interface TutorNotePayload {
  tags: string[];
  milestones?: string[];
  note?: string;
}

export interface TutorNoteResponse {
  status: string;
  patient_id: string;
  recorded_tags: string[];
  recorded_milestones?: string[];
  message: string;
}

export interface LatestReportResponse {
  patient_id: string;
  report_markdown: string;
  timestamp: string;
}

const normalizePatient = (raw: Patient): Patient => {
  const computedAge =
    typeof raw.age_years === 'number'
      ? raw.age_years
      : typeof raw.chronological_age_years === 'number'
      ? raw.chronological_age_years
      : raw.birth_date
      ? Math.max(
          0.5,
          Math.round(
            ((Date.now() - new Date(raw.birth_date).getTime()) / (365.25 * 86400 * 1000)) * 10
          ) / 10
        )
      : undefined;

  return {
    ...raw,
    age_years: computedAge ?? null,
    chronological_age_years: computedAge,
    diagnosis_notes: raw.diagnosis_notes ?? raw.clinical_diagnosis ?? null,
    clinical_diagnosis: raw.clinical_diagnosis ?? raw.diagnosis_notes ?? undefined,
    active_lag_tickets: Array.isArray(raw.active_lag_tickets) ? raw.active_lag_tickets : [],
    pending_context_tags: Array.isArray(raw.pending_context_tags) ? raw.pending_context_tags : [],
    pending_milestones: Array.isArray(raw.pending_milestones) ? raw.pending_milestones : [],
  };
};

const deriveBirthDateFromAge = (ageYears?: number): string | null => {
  if (typeof ageYears !== 'number' || !Number.isFinite(ageYears) || ageYears <= 0) {
    return null;
  }
  const approxMs = Date.now() - ageYears * 365.25 * 86400 * 1000;
  const dt = new Date(approxMs);
  return dt.toISOString().split('T')[0];
};

export const patientService = {
  async getPatients(): Promise<Patient[]> {
    const response = await apiClient.get<Patient[]>('/api/v1/patients/');
    return (response.data || []).map(normalizePatient);
  },

  async getPatient(patientId: string): Promise<Patient> {
    const response = await apiClient.get<Patient>(`/api/v1/patients/${patientId}`);
    return normalizePatient(response.data);
  },

  async createPatient(data: PatientCreateRequest): Promise<Patient> {
    const birthDate = data.birth_date || deriveBirthDateFromAge(data.chronological_age_years);
    const payload = {
      first_name: data.first_name.trim(),
      last_name: (data.last_name || 'Paciente').trim(),
      birth_date: birthDate,
      diagnosis_notes: data.diagnosis_notes ?? data.clinical_diagnosis ?? null,
      initial_level: data.initial_level ?? data.current_level ?? 1,
      avatar_id: data.avatar_id || 'avatar_explorer',
    };
    const response = await apiClient.post<Patient>('/api/v1/patients/', payload);
    return normalizePatient(response.data);
  },

  async updatePatient(patientId: string, data: PatientUpdateRequest): Promise<Patient> {
    const payload: Record<string, unknown> = {};
    if (data.first_name !== undefined) payload.first_name = data.first_name.trim();
    if (data.last_name !== undefined) payload.last_name = data.last_name.trim();
    if (data.birth_date !== undefined) payload.birth_date = data.birth_date || null;
    if (data.diagnosis_notes !== undefined || data.clinical_diagnosis !== undefined) {
      payload.diagnosis_notes = data.diagnosis_notes ?? data.clinical_diagnosis ?? null;
    }
    if (data.avatar_id !== undefined) payload.avatar_id = data.avatar_id;
    if (data.is_active !== undefined) payload.is_active = data.is_active;

    const response = await apiClient.put<Patient>(`/api/v1/patients/${patientId}`, payload);
    return normalizePatient(response.data);
  },

  async postTutorNote(
    patientId: string,
    data: TutorNotePayload
  ): Promise<TutorNoteResponse> {
    const cleanTags = Array.isArray(data.tags) ? data.tags : [];
    const cleanMilestones = Array.isArray(data.milestones)
      ? data.milestones.map((m) => m.trim()).filter(Boolean)
      : [];
    const cleanNote = (data.note || '').trim();

    try {
      const response = await apiClient.post<TutorNoteResponse>(
        `/api/v1/patients/${patientId}/tutor-note`,
        {
          tags: cleanTags,
          milestones: cleanMilestones,
          note: cleanNote,
        }
      );
      return response.data;
    } catch {
      await OfflineSyncManager.queueTutorNote({
        patientId,
        tags: cleanTags,
        milestones: cleanMilestones,
        note: cleanNote,
      });
      return {
        status: 'queued_offline',
        patient_id: patientId,
        recorded_tags: cleanTags,
        recorded_milestones: cleanMilestones,
        message: 'Nota guardada localmente. Se sincronizará al recuperar la conexión.',
      };
    }
  },

  async getMemories(patientId: string, limit: number = 5): Promise<RAGMemoryItem[]> {
    const response = await apiClient.get<RAGMemoryItem[]>(
      `/api/v1/patients/${patientId}/memories`,
      {
        params: { limit },
      }
    );
    return response.data;
  },

  async getLatestReport(patientId: string): Promise<LatestReportResponse> {
    const response = await apiClient.get<LatestReportResponse>(
      `/api/v1/patients/${patientId}/report/latest`
    );
    return response.data;
  },
};
