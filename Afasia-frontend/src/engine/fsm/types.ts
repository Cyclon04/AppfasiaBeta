import { ClinicalEvaluationOutputSchema } from '../../types/clinical';
import { ActivityItem, OptionConfig, SessionRecipe } from '../../types/recipe';
import { TelemetryEvent, TelemetryLog, TerminationReason } from '../../types/telemetry';

export type SessionState =
  | 'IDLE'
  | 'BOOTSTRAPPING'
  | 'NARRATIVE_INTRO'
  | 'PRE_ACTIVITY_SNR_CHECK'
  | 'HIGH_NOISE_PAUSE'
  | 'PRESENTING_STIMULUS'
  | 'AWAITING_RESPONSE'
  | 'SCAFFOLDING_ACTIVE'
  | 'EVALUATING_RESPONSE'
  | 'FEEDBACK_AND_ROUTING'
  | 'MODALITY_FALLBACK_TS'
  | 'CONTINGENCY_MINIGAME'
  | 'NARRATIVE_OUTRO'
  | 'COMPILING_TELEMETRY'
  | 'SYNCING_BACKEND'
  | 'SESSION_COMPLETED'
  // Legacy compatibility aliases
  | 'PRELOADING_ASSETS'
  | 'AVATAR_INTRO'
  | 'CHECK_SNR'
  | 'SCAFFOLDING_HINT'
  | 'PROVIDING_FEEDBACK'
  | 'AVATAR_OUTRO'
  | 'SESSION_FINISHED';

export interface FSMContext {
  recipe: SessionRecipe;
  currentActivityIndex: number;
  currentActivity: ActivityItem | null;
  currentAttempt: number;
  consecutiveErrorsOrTimeouts: number;
  consecutiveLowIpfAttempts: number;
  consecutiveVoiceTimeouts: number;
  consecutiveHighAccuracySuccesses: number;
  isMicPermanentlyDisabled: boolean;
  isPositiveStreakCelebration: boolean;
  isFallbackTsActive: boolean;
  reducedDistractorsActive: boolean;
  lastSubmittedCorrect: boolean | null;
  activeTsOptions?: OptionConfig[];

  // Tutor pre-session context
  tutorContextTags: string[];
  tutorReportedMilestones: string[];

  // Diagnostic mode counters
  basalConsecutiveSuccessCount: number;
  ceilingConsecutiveFailureCount: number;
  totalInteractionsCount: number;
  basalEstablished: boolean;

  // Timers & metrics
  sessionStartTimeUnix: number;
  stimulusEndTimeMs: number;
  traSec: number;
  scaffoldingUsedThisAttempt: boolean;
  dosageTimeoutTriggered: boolean;
  terminationReason: TerminationReason;

  // Telemetry buffer
  events: TelemetryEvent[];
  minigamesTriggeredCount: number;
  ambientSnrReadings: number[];
  finalTelemetryLog: TelemetryLog | null;
  diagnosticEvaluation?: ClinicalEvaluationOutputSchema | null;
}

export type FSMListener = (state: SessionState, context: FSMContext) => void;
