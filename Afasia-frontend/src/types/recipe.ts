export type SessionMode = 'REGULAR_LESSON' | 'DIAGNOSTIC';

export type ActivityTemplate = 'El_Identificador' | 'El_Nombrador' | 'El_Constructor';

export type HardwareType = 'T-S' | 'V-M' | 'T-A';

export type TargetMetric = 'ICR' | 'IPF' | 'ICG' | 'IAC' | 'LME' | 'RTL' | 'TRA';

export interface OptionConfig {
  option_id: string;
  image_url?: string;
  is_correct: boolean;
  text_label?: string;
  text?: string;
}

export interface DraggableBlockConfig {
  block_id: string;
  text: string;
  correct_position: number;
}

export interface SemanticCategoryBin {
  category_id: string;
  name?: string;
  label?: string;
  icon?: string;
  image_url?: string;
}

export interface CategorizableItem {
  item_id: string;
  text: string;
  image_url?: string;
  target_category_id?: string;
  correct_category_id?: string;
}

export interface ActivityConfig {
  timeout_sec: number;
  prompt_text?: string;
  audio_stimulus_url?: string;
  scaffolding_audio_url?: string;
  scaffolding_text?: string;
  instruction_audio_url?: string;
  display_image_url?: string;
  target_word?: string;
  expected_phonemes?: string[];
  target_phoneme?: string;
  min_ipf_threshold?: number;
  options?: OptionConfig[];
  fallback_ts_options?: OptionConfig[];
  draggable_blocks?: DraggableBlockConfig[];
  categories?: SemanticCategoryBin[];
  categorizable_items?: CategorizableItem[];
}

export interface ActivityItem {
  activity_id: string;
  atom_id?: string;
  suggested_level?: number;
  template: ActivityTemplate;
  hardware: HardwareType;
  target_metric: TargetMetric;
  is_lag_ticket_remediation?: boolean;
  is_milestone_probe?: boolean;
  config: ActivityConfig;
}

export interface NarrativeConfig {
  theme: string;
  avatar_intro_tts: string;
  avatar_outro_tts: string;
}

export interface ContingencyMinigame {
  template: string;
  hardware: HardwareType;
  trigger_rule: string;
  config: Record<string, unknown>;
}

export interface DiagnosticRules {
  basal_consecutive_success_required: number;
  ceiling_consecutive_failures_required: number;
  max_interactions: number;
}

export interface SessionRecipe {
  session_id: string;
  patient_id: string;
  mode: SessionMode;
  assigned_level: number;
  max_duration_sec: number;
  daily_dosage_limit_sec?: number;
  daily_dosage_used_sec?: number;
  daily_dosage_remaining_sec?: number;
  narrative?: NarrativeConfig | null;
  activities: ActivityItem[];
  diagnostic_bank?: Record<number, ActivityItem[]> | null;
  contingency_minigame?: ContingencyMinigame | null;
  diagnostic_rules?: DiagnosticRules | null;
}
