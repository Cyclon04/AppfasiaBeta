import { HardwareType } from './recipe';

export type EventStatus =
  | 'VALID_RESPONSE'
  | 'NULL_ATTEMPT'
  | 'TIMEOUT'
  | 'NOISY_ENVIRONMENT';

export type TerminationReason =
  | 'COMPLETED_NORMALLY'
  | 'TIMEOUT'
  | 'ABORTED_BY_USER'
  | 'MAX_DURATION_EXCEEDED'
  | 'DOSAGE_TIMEOUT'
  | 'CEILING_REACHED'
  | 'DIAGNOSTIC_CEILING_REACHED'
  | 'BASAL_CONFIRMED';

export interface TelemetryEvent {
  activity_id: string;
  atom_id?: string;
  hardware_used: HardwareType;
  attempt: number;
  status: EventStatus;
  tra_sec: number;
  scaffolding_used: boolean;
  is_minigame?: boolean;
  selected_option_id?: string;
  is_correct?: boolean;
  target_phoneme?: string;
  expected_phonemes?: string[];
  detected_phonemes?: string[];
  ipf_score?: number;
  raw_transcription_utterance?: string;
  arranged_sequence?: string[];
}

export interface TelemetryLog {
  session_id: string;
  patient_id: string;
  start_time_unix: number;
  end_time_unix: number;
  termination_reason: TerminationReason;
  ambient_snr_avg_dbfs: number;
  basal_established?: boolean;
  tutor_context_tags?: string[];
  tutor_reported_milestones?: string[];
  events: TelemetryEvent[];
  minigames_triggered: number;
}

export interface TelemetrySubmitResponse {
  message: string;
  session_id: string;
  status: string;
}

export interface AudioUploadResponse {
  message?: string;
  status?: string;
  session_id: string;
  patient_id?: string;
  activity_id: string;
  filename?: string;
  content_type?: string;
  storage_uri?: string;
  audio_url?: string;
  file_path?: string;
  size_bytes?: number;
}

export interface AudioEvaluationResponse {
  status?: string;
  target_word?: string;
  expected_phonemes: string[];
  detected_phonemes: string[];
  ipf_score: number;
  is_success?: boolean;
  is_null_attempt?: boolean;
  raw_transcription?: string;
  raw_transcription_utterance?: string;
  evaluation_source?: string;
  engine?: string;
  storage_uri?: string | null;
  file_path?: string | null;
}
