export interface Guardian {
  id: string;
  guardian_id?: string;
  email: string;
  full_name: string;
  phone?: string | null;
  is_active?: boolean;
  created_at?: string;
}

export interface Patient {
  patient_id: string;
  guardian_id?: string | null;
  first_name?: string;
  last_name?: string;
  full_name?: string;
  birth_date?: string | null;
  age_years?: number | null;
  chronological_age_years?: number;
  current_level: number;
  diagnosis_notes?: string | null;
  clinical_diagnosis?: string;
  avatar_id?: string;
  is_active?: boolean;
  diagnostic_completed?: boolean;
  consecutive_deficitary_count: number;
  active_lag_tickets?: string[];
  pending_context_tags?: string[];
  pending_milestones?: string[];
  last_evaluation_date?: string | null;
  created_at?: string;
  updated_at?: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface RegisterRequest {
  email: string;
  password: string;
  full_name: string;
  phone?: string;
}

export interface GuardianUpdateRequest {
  full_name?: string;
  email?: string;
  phone?: string | null;
  current_password?: string;
  new_password?: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  guardian_id?: string;
  full_name?: string;
}

export interface PatientCreateRequest {
  first_name: string;
  last_name?: string;
  birth_date?: string;
  chronological_age_years?: number;
  current_level?: number;
  initial_level?: number;
  clinical_diagnosis?: string;
  diagnosis_notes?: string;
  avatar_id?: string;
}

export interface PatientUpdateRequest {
  first_name?: string;
  last_name?: string;
  birth_date?: string;
  chronological_age_years?: number;
  current_level?: number;
  clinical_diagnosis?: string;
  diagnosis_notes?: string;
  avatar_id?: string;
  is_active?: boolean;
}

export interface TutorNoteRequest {
  session_id?: string;
  tags?: string[];
  context_tags?: string[];
  milestones?: string[];
  note?: string;
  tutor_notes?: string;
}
