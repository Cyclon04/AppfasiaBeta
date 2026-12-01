import { ActivityItem, OptionConfig, SessionRecipe } from '../../types/recipe';
import { TelemetryEvent, TerminationReason } from '../../types/telemetry';
import { AudioPlayerService } from '../../services/audio/AudioPlayerService';
import { SpeechTTSService } from '../../services/audio/SpeechTTSService';
import { ASRService } from '../../services/audio/ASRService';
import { NoiseVADService } from '../../services/audio/NoiseVADService';
import { OfflineSyncManager } from '../../services/sync/OfflineSyncManager';
import { sessionService } from '../../services/api/sessionService';
import { AdaptiveDiagnosticEngine } from '../diagnostic/AdaptiveDiagnosticEngine';
import { TelemetryBuilder } from '../telemetry/TelemetryBuilder';
import { FSMContext, FSMListener, SessionState } from './types';

function reduceVisualDistractors(options?: OptionConfig[]): OptionConfig[] | undefined {
  if (!options || options.length <= 2) return options;
  const correctOpt = options.find((o) => o.is_correct);
  const distractorOpt = options.find((o) => !o.is_correct);
  if (!correctOpt || !distractorOpt) return options.slice(0, 2);
  // Preserve original relative order of the kept pair
  return options.filter(
    (o) => o.option_id === correctOpt.option_id || o.option_id === distractorOpt.option_id
  );
}

export class SessionFSM {
  private state: SessionState = 'IDLE';
  private context: FSMContext;
  private listeners: FSMListener[] = [];

  private scaffoldingTimeoutHandle: ReturnType<typeof setTimeout> | null = null;
  private activityTimeoutHandle: ReturnType<typeof setTimeout> | null = null;
  private dosageIntervalHandle: ReturnType<typeof setInterval> | null = null;
  private pendingRetryCurrentActivity = false;
  private isFinishing = false;
  private diagnosticEngine: AdaptiveDiagnosticEngine | null = null;
  private pendingDiagnosticNextActivity: ActivityItem | null = null;

  constructor(
    recipe: SessionRecipe,
    tutorContextTags: string[] = [],
    tutorReportedMilestones: string[] = []
  ) {
    if (recipe.mode === 'DIAGNOSTIC') {
      this.diagnosticEngine = new AdaptiveDiagnosticEngine(recipe);
    }
    const initialActivity = this.diagnosticEngine
      ? this.diagnosticEngine.getInitialActivity()
      : recipe.activities.length > 0
      ? recipe.activities[0]
      : null;
    this.context = {
      recipe,
      currentActivityIndex: 0,
      currentActivity: initialActivity,
      currentAttempt: 1,
      consecutiveErrorsOrTimeouts: 0,
      consecutiveLowIpfAttempts: 0,
      consecutiveVoiceTimeouts: 0,
      consecutiveHighAccuracySuccesses: 0,
      isMicPermanentlyDisabled: false,
      isPositiveStreakCelebration: false,
      isFallbackTsActive: false,
      reducedDistractorsActive: false,
      lastSubmittedCorrect: null,
      activeTsOptions: undefined,

      tutorContextTags: [...tutorContextTags],
      tutorReportedMilestones: [...tutorReportedMilestones],

      basalConsecutiveSuccessCount: 0,
      ceilingConsecutiveFailureCount: 0,
      totalInteractionsCount: 0,
      basalEstablished: false,

      sessionStartTimeUnix: Math.floor(Date.now() / 1000),
      stimulusEndTimeMs: Date.now(),
      traSec: 0,
      scaffoldingUsedThisAttempt: false,
      dosageTimeoutTriggered: false,
      terminationReason: 'COMPLETED_NORMALLY',

      events: [],
      minigamesTriggeredCount: 0,
      ambientSnrReadings: [],
      finalTelemetryLog: null,
    };
  }

  public subscribe(listener: FSMListener): () => void {
    this.listeners.push(listener);
    listener(this.state, this.context);
    return () => {
      this.listeners = this.listeners.filter((l) => l !== listener);
    };
  }

  public getState(): SessionState {
    return this.state;
  }

  public getContext(): FSMContext {
    return this.context;
  }

  private transition(newState: SessionState): void {
    this.state = newState;
    this.listeners.forEach((l) => l(this.state, this.context));
  }

  private persistDraftState(): void {
    void TelemetryBuilder.saveIncrementalDraft(
      this.context.recipe.session_id,
      this.context.events
    );
    void OfflineSyncManager.saveDraftMetadata({
      sessionId: this.context.recipe.session_id,
      patientId: this.context.recipe.patient_id,
      startTimeUnix: this.context.sessionStartTimeUnix,
      ambientSnrReadings: this.context.ambientSnrReadings,
      minigamesTriggered: this.context.minigamesTriggeredCount,
      tutorContextTags: this.context.tutorContextTags,
      tutorReportedMilestones: this.context.tutorReportedMilestones,
    });
  }

  public async startSession(): Promise<void> {
    OfflineSyncManager.setActiveSessionId(this.context.recipe.session_id);
    this.transition('BOOTSTRAPPING');
    this.startDosageTimer();
    this.persistDraftState();

    await new Promise((resolve) => setTimeout(resolve, 200));

    this.transition('NARRATIVE_INTRO');
    const introTts = this.context.recipe.narrative?.avatar_intro_tts;
    if (introTts) {
      await SpeechTTSService.speak(introTts);
    } else {
      await new Promise((resolve) => setTimeout(resolve, 200));
    }
    await this.performNoiseCheck();
  }

  public async performNoiseCheck(): Promise<void> {
    this.transition('PRE_ACTIVITY_SNR_CHECK');
    const result = await NoiseVADService.measureAmbientNoise(500);
    this.context.ambientSnrReadings.push(result.avgDbfs);

    if (!result.isAcceptable) {
      this.transition('HIGH_NOISE_PAUSE');
    } else {
      await this.presentCurrentStimulus();
    }
  }

  public async retryNoiseCheckAfterQuiet(): Promise<void> {
    await this.performNoiseCheck();
  }

  /**
   * Called when the child taps to replay the stimulus prompt audio so TRA latency
   * is measured accurately from the end of the replayed stimulus and timers do not expire mid-prompt.
   */
  public resetStimulusClock(): void {
    this.context.stimulusEndTimeMs = Date.now();
    if (this.state === 'AWAITING_RESPONSE') {
      this.startActivityTimers();
    }
  }

  /**
   * Pauses silence/scaffolding timers while the child is actively recording a vocal utterance.
   */
  public pauseActivityTimers(): void {
    this.clearActivityTimers();
  }

  /**
   * Resumes response timeout if recording was cancelled without submitting.
   */
  public resumeActivityTimers(): void {
    if (this.state === 'AWAITING_RESPONSE') {
      this.startActivityTimers();
    }
  }

  private refreshActiveTsOptions(): void {
    const activity = this.context.currentActivity;
    if (!activity) return;

    const baseOptions =
      this.context.isFallbackTsActive && activity.config.fallback_ts_options
        ? activity.config.fallback_ts_options
        : activity.config.options;

    this.context.activeTsOptions = this.context.reducedDistractorsActive
      ? reduceVisualDistractors(baseOptions)
      : baseOptions;
  }

  private async presentCurrentStimulus(): Promise<void> {
    const activity = this.context.currentActivity;
    if (!activity) {
      await this.finishSession('COMPLETED_NORMALLY');
      return;
    }

    // Enforce persistent T-S fallback if microphone was disabled for the session
    if (
      this.context.isMicPermanentlyDisabled &&
      activity.hardware === 'V-M' &&
      activity.config.fallback_ts_options
    ) {
      this.context.isFallbackTsActive = true;
    }

    this.transition('PRESENTING_STIMULUS');
    this.clearActivityTimers();
    this.context.scaffoldingUsedThisAttempt = false;
    this.context.lastSubmittedCorrect = null;
    this.refreshActiveTsOptions();

    const stimulusUrl =
      activity.config.audio_stimulus_url || activity.config.instruction_audio_url;

    if (stimulusUrl) {
      let played = false;
      try {
        await AudioPlayerService.playUrl(stimulusUrl, () => {
          played = true;
          this.beginAwaitingResponse();
        });
      } catch {
        played = false;
      }
      if (!played && activity.config.prompt_text && this.state === 'PRESENTING_STIMULUS') {
        await SpeechTTSService.speak(activity.config.prompt_text);
        if (this.state === 'PRESENTING_STIMULUS') {
          this.beginAwaitingResponse();
        }
      }
    } else if (activity.config.prompt_text) {
      await SpeechTTSService.speak(activity.config.prompt_text);
      this.beginAwaitingResponse();
    } else {
      await new Promise((resolve) => setTimeout(resolve, 200));
      this.beginAwaitingResponse();
    }
  }

  private beginAwaitingResponse(): void {
    this.context.stimulusEndTimeMs = Date.now();
    this.transition('AWAITING_RESPONSE');
    this.startActivityTimers();
  }

  private scheduleSilenceTimeout(durationSec: number): void {
    if (this.activityTimeoutHandle) {
      clearTimeout(this.activityTimeoutHandle);
    }
    this.activityTimeoutHandle = setTimeout(() => {
      if (this.state === 'AWAITING_RESPONSE') {
        void this.handleTimeout();
      }
    }, Math.max(1.0, durationSec) * 1000);
  }

  private startActivityTimers(): void {
    this.clearActivityTimers();

    const isDiagnostic = this.context.recipe.mode === 'DIAGNOSTIC';
    const activity = this.context.currentActivity;
    const timeoutSec = activity?.config.timeout_sec || 10.0;

    // 1. Scaffolding hint timer: trigger at 5.0 seconds in regular mode (only if timeout > 5s)
    if (
      !isDiagnostic &&
      !this.context.scaffoldingUsedThisAttempt &&
      (activity?.config.scaffolding_audio_url || activity?.config.scaffolding_text) &&
      timeoutSec > 5.0
    ) {
      this.scaffoldingTimeoutHandle = setTimeout(async () => {
        if (this.state === 'AWAITING_RESPONSE') {
          // Pause silence timeout while scaffolding hint is playing
          if (this.activityTimeoutHandle) {
            clearTimeout(this.activityTimeoutHandle);
            this.activityTimeoutHandle = null;
          }
          this.context.scaffoldingUsedThisAttempt = true;
          this.context.reducedDistractorsActive = true;
          this.refreshActiveTsOptions();
          this.transition('SCAFFOLDING_ACTIVE');
          if (activity.config.scaffolding_audio_url) {
            await AudioPlayerService.playUrl(activity.config.scaffolding_audio_url);
          } else if (activity.config.scaffolding_text) {
            await SpeechTTSService.speak(activity.config.scaffolding_text);
          }
          if ((this.state as SessionState) === 'SCAFFOLDING_ACTIVE') {
            this.context.stimulusEndTimeMs = Date.now();
            this.transition('AWAITING_RESPONSE');
            this.scheduleSilenceTimeout(Math.max(5.0, timeoutSec - 4.0));
          }
        }
      }, 5000);
    }

    // 2. Max silence timeout timer
    this.scheduleSilenceTimeout(timeoutSec);
  }

  private clearActivityTimers(): void {
    if (this.scaffoldingTimeoutHandle) {
      clearTimeout(this.scaffoldingTimeoutHandle);
      this.scaffoldingTimeoutHandle = null;
    }
    if (this.activityTimeoutHandle) {
      clearTimeout(this.activityTimeoutHandle);
      this.activityTimeoutHandle = null;
    }
  }

  private startDosageTimer(): void {
    const maxDurationSec = this.context.recipe.max_duration_sec;
    this.dosageIntervalHandle = setInterval(() => {
      const elapsed = Math.floor(Date.now() / 1000) - this.context.sessionStartTimeUnix;
      if (elapsed >= maxDurationSec && !this.isFinishing) {
        this.context.dosageTimeoutTriggered = true;
        void this.finishSession('DOSAGE_TIMEOUT');
      }
    }, 2000);
  }

  private clearAllTimers(): void {
    this.clearActivityTimers();
    if (this.dosageIntervalHandle) {
      clearInterval(this.dosageIntervalHandle);
      this.dosageIntervalHandle = null;
    }
  }

  public async handleTimeout(): Promise<void> {
    this.clearActivityTimers();
    const activity = this.context.currentActivity;
    if (!activity || this.isFinishing) return;

    const tra = (Date.now() - this.context.stimulusEndTimeMs) / 1000;
    this.context.traSec = Math.max(0.1, Math.round(tra * 100) / 100);
    this.context.totalInteractionsCount++;
    this.context.consecutiveHighAccuracySuccesses = 0;
    this.context.isPositiveStreakCelebration = false;
    this.context.lastSubmittedCorrect = false;

    const hardwareUsed =
      this.context.isFallbackTsActive ||
      (this.context.isMicPermanentlyDisabled && activity.hardware === 'V-M')
        ? 'T-S'
        : activity.hardware;

    if (hardwareUsed === 'V-M' && this.context.recipe.mode !== 'DIAGNOSTIC') {
      this.context.consecutiveVoiceTimeouts++;
      if (this.context.consecutiveVoiceTimeouts >= 3) {
        this.context.isMicPermanentlyDisabled = true;
        this.context.isFallbackTsActive = true;
      }
    }

    const event: TelemetryEvent = {
      activity_id: activity.activity_id,
      atom_id: activity.atom_id,
      target_phoneme: activity.config.target_phoneme,
      hardware_used: hardwareUsed,
      attempt: this.context.currentAttempt,
      status: 'NULL_ATTEMPT',
      tra_sec: this.context.traSec,
      scaffolding_used: this.context.scaffoldingUsedThisAttempt,
      is_correct: false,
    };
    this.context.events.push(event);
    this.persistDraftState();

    // Note: postEvaluationCheck(false) handles incrementing consecutiveErrorsOrTimeouts / ceilingConsecutiveFailureCount ONCE
    await this.postEvaluationCheck(false);
  }

  public async submitOptionSelection(optionId: string): Promise<void> {
    this.clearActivityTimers();
    const activity = this.context.currentActivity;
    if (!activity || this.isFinishing) return;

    this.transition('EVALUATING_RESPONSE');
    const tra = Math.max(0.1, (Date.now() - this.context.stimulusEndTimeMs) / 1000);
    const traSec = Math.round(tra * 100) / 100;
    this.context.traSec = traSec;
    this.context.totalInteractionsCount++;

    const options = this.context.activeTsOptions || activity.config.options || [];
    const chosen = options.find((o) => o.option_id === optionId);
    const isCorrect = chosen?.is_correct ?? false;
    this.context.lastSubmittedCorrect = isCorrect;

    if (isCorrect && traSec <= 4.0) {
      this.context.consecutiveHighAccuracySuccesses++;
    } else {
      this.context.consecutiveHighAccuracySuccesses = 0;
    }
    this.context.isPositiveStreakCelebration =
      this.context.consecutiveHighAccuracySuccesses >= 3;

    const event: TelemetryEvent = {
      activity_id: activity.activity_id,
      atom_id: activity.atom_id,
      target_phoneme: activity.config.target_phoneme,
      hardware_used: 'T-S',
      attempt: this.context.currentAttempt,
      status: 'VALID_RESPONSE',
      tra_sec: traSec,
      scaffolding_used: this.context.scaffoldingUsedThisAttempt,
      selected_option_id: optionId,
      is_correct: isCorrect,
    };
    this.context.events.push(event);
    this.persistDraftState();

    this.transition('FEEDBACK_AND_ROUTING');
    await new Promise((resolve) => setTimeout(resolve, 650));

    await this.postEvaluationCheck(isCorrect);
  }

  public async submitSpeechUtterance(
    recordedAudioUri?: string,
    voiceOnsetTimestampMs?: number,
    utteranceHint?: string
  ): Promise<void> {
    this.clearActivityTimers();
    const activity = this.context.currentActivity;
    if (!activity || this.isFinishing) return;

    this.transition('EVALUATING_RESPONSE');
    const referenceTimestamp = voiceOnsetTimestampMs || Date.now();
    const tra = Math.max(0.1, (referenceTimestamp - this.context.stimulusEndTimeMs) / 1000);
    const traSec = Math.round(tra * 100) / 100;
    this.context.traSec = traSec;
    this.context.totalInteractionsCount++;
    this.context.consecutiveVoiceTimeouts = 0;

    const asrResult = await ASRService.evaluateSpeech({
      audioUri: recordedAudioUri,
      utteranceHint,
      sessionId: this.context.recipe.session_id,
      patientId: this.context.recipe.patient_id,
      activityId: activity.activity_id,
      targetWord: activity.config.target_word || '',
      expectedPhonemes: activity.config.expected_phonemes || [],
      targetPhoneme: activity.config.target_phoneme,
      minIpfThreshold: activity.config.min_ipf_threshold || 80.0,
    });

    const isCorrect = asrResult.is_success;
    this.context.lastSubmittedCorrect = isCorrect;

    // Frustration counter: consecutive V-M attempts with IPF < 50%
    if (asrResult.ipf_score < 50.0) {
      this.context.consecutiveLowIpfAttempts++;
    } else {
      this.context.consecutiveLowIpfAttempts = 0;
    }

    if (isCorrect && asrResult.ipf_score >= 80.0 && traSec <= 4.0) {
      this.context.consecutiveHighAccuracySuccesses++;
    } else {
      this.context.consecutiveHighAccuracySuccesses = 0;
    }
    this.context.isPositiveStreakCelebration =
      this.context.consecutiveHighAccuracySuccesses >= 3;

    const event: TelemetryEvent = {
      activity_id: activity.activity_id,
      atom_id: activity.atom_id,
      target_phoneme: activity.config.target_phoneme,
      hardware_used: 'V-M',
      attempt: this.context.currentAttempt,
      status: 'VALID_RESPONSE',
      tra_sec: traSec,
      scaffolding_used: this.context.scaffoldingUsedThisAttempt,
      expected_phonemes: asrResult.expected_phonemes,
      detected_phonemes: asrResult.detected_phonemes,
      ipf_score: asrResult.ipf_score,
      raw_transcription_utterance: asrResult.raw_transcription_utterance,
      is_correct: isCorrect,
    };
    this.context.events.push(event);
    this.persistDraftState();

    this.transition('FEEDBACK_AND_ROUTING');
    await new Promise((resolve) => setTimeout(resolve, 650));

    // Frustration guardrail: 3 consecutive attempts with IPF < 50% switches current activity to T-S fallback
    if (this.context.consecutiveLowIpfAttempts >= 3 && activity.config.fallback_ts_options) {
      this.context.isFallbackTsActive = true;
      this.context.reducedDistractorsActive = true;
      this.refreshActiveTsOptions();
      this.context.consecutiveLowIpfAttempts = 0;
      this.context.consecutiveErrorsOrTimeouts = 0;
      this.pendingRetryCurrentActivity = false;
      this.transition('MODALITY_FALLBACK_TS');
      await new Promise((resolve) => setTimeout(resolve, 400));
      await this.presentCurrentStimulus();
      return;
    }

    await this.postEvaluationCheck(isCorrect);
  }

  public async submitBlockOrdering(
    isCorrect: boolean,
    arrangedSequence?: string[]
  ): Promise<void> {
    this.clearActivityTimers();
    const activity = this.context.currentActivity;
    if (!activity || this.isFinishing) return;

    this.transition('EVALUATING_RESPONSE');
    const tra = Math.max(0.1, (Date.now() - this.context.stimulusEndTimeMs) / 1000);
    const traSec = Math.round(tra * 100) / 100;
    this.context.traSec = traSec;
    this.context.totalInteractionsCount++;
    this.context.lastSubmittedCorrect = isCorrect;

    if (isCorrect && traSec <= 4.0) {
      this.context.consecutiveHighAccuracySuccesses++;
    } else {
      this.context.consecutiveHighAccuracySuccesses = 0;
    }
    this.context.isPositiveStreakCelebration =
      this.context.consecutiveHighAccuracySuccesses >= 3;

    const event: TelemetryEvent = {
      activity_id: activity.activity_id,
      atom_id: activity.atom_id,
      target_phoneme: activity.config.target_phoneme,
      hardware_used: 'T-A',
      attempt: this.context.currentAttempt,
      status: 'VALID_RESPONSE',
      tra_sec: traSec,
      scaffolding_used: this.context.scaffoldingUsedThisAttempt,
      is_correct: isCorrect,
      arranged_sequence: arrangedSequence,
    };
    this.context.events.push(event);
    this.persistDraftState();

    this.transition('FEEDBACK_AND_ROUTING');
    await new Promise((resolve) => setTimeout(resolve, 650));

    await this.postEvaluationCheck(isCorrect);
  }

  private async postEvaluationCheck(isCorrect: boolean): Promise<void> {
    const isDiagnostic = this.context.recipe.mode === 'DIAGNOSTIC';
    const activity = this.context.currentActivity;

    if (isDiagnostic) {
      if (this.diagnosticEngine) {
        const step = this.diagnosticEngine.recordResponse(isCorrect, this.context.traSec);
        this.context.basalConsecutiveSuccessCount = step.basalConsecutiveSuccessCount;
        this.context.ceilingConsecutiveFailureCount = step.ceilingConsecutiveFailureCount;
        this.context.basalEstablished = step.basalEstablished;
        this.context.totalInteractionsCount = step.totalInteractionsCount;

        if (step.finished) {
          await this.finishSession(step.terminationReason ?? 'COMPLETED_NORMALLY');
          return;
        }
        this.pendingDiagnosticNextActivity = step.nextActivity;
      } else {
        const rules = this.context.recipe.diagnostic_rules;
        const basalRequired = rules?.basal_consecutive_success_required ?? 3;
        const ceilingRequired = rules?.ceiling_consecutive_failures_required ?? 3;
        const maxInteractions = rules?.max_interactions ?? 15;

        if (isCorrect) {
          this.context.ceilingConsecutiveFailureCount = 0;
          if (this.context.traSec <= 4.0) {
            this.context.basalConsecutiveSuccessCount++;
          } else {
            this.context.basalConsecutiveSuccessCount = 0;
          }
        } else {
          this.context.ceilingConsecutiveFailureCount++;
          this.context.basalConsecutiveSuccessCount = 0;
        }

        if (this.context.basalConsecutiveSuccessCount >= basalRequired) {
          this.context.basalEstablished = true;
        }

        if (this.context.ceilingConsecutiveFailureCount >= ceilingRequired) {
          await this.finishSession('CEILING_REACHED');
          return;
        }

        if (this.context.totalInteractionsCount >= maxInteractions) {
          await this.finishSession(
            this.context.basalEstablished ? 'BASAL_CONFIRMED' : 'COMPLETED_NORMALLY'
          );
          return;
        }
      }
    } else {
      // Regular Lesson clinical routing
      if (isCorrect) {
        this.context.consecutiveErrorsOrTimeouts = 0;
        this.context.consecutiveLowIpfAttempts = 0;
        this.pendingRetryCurrentActivity = false;
      } else {
        this.context.consecutiveErrorsOrTimeouts++;

        // Multi-attempt V-M clinical scaffolding & frustration protection (up to 3 attempts on same stimulus)
        const canRetryVoiceActivity =
          activity !== null &&
          activity.hardware === 'V-M' &&
          !this.context.isFallbackTsActive &&
          !this.context.isMicPermanentlyDisabled &&
          this.context.currentAttempt < 3;

        if (canRetryVoiceActivity && activity) {
          this.context.currentAttempt++;
          this.context.reducedDistractorsActive = true;

          if (this.context.consecutiveErrorsOrTimeouts >= 2) {
            this.context.minigamesTriggeredCount++;
            this.context.consecutiveErrorsOrTimeouts = 0;
            this.pendingRetryCurrentActivity = true;
            this.transition('CONTINGENCY_MINIGAME');
            return;
          }

          if (
            (activity.config.scaffolding_audio_url || activity.config.scaffolding_text) &&
            !this.context.scaffoldingUsedThisAttempt
          ) {
            this.transition('SCAFFOLDING_ACTIVE');
            if (activity.config.scaffolding_audio_url) {
              await AudioPlayerService.playUrl(activity.config.scaffolding_audio_url);
            } else if (activity.config.scaffolding_text) {
              await SpeechTTSService.speak(activity.config.scaffolding_text);
            }
          }

          await this.presentCurrentStimulus();
          return;
        }

        // If microphone was just disabled on 3rd V-M timeout and T-S fallback options exist, offer T-S immediately
        if (
          activity &&
          activity.hardware === 'V-M' &&
          this.context.isMicPermanentlyDisabled &&
          this.context.consecutiveVoiceTimeouts === 3 &&
          activity.config.fallback_ts_options &&
          this.context.currentActivityIndex < this.context.recipe.activities.length - 1
        ) {
          this.context.isFallbackTsActive = true;
          this.context.reducedDistractorsActive = true;
          this.refreshActiveTsOptions();
        }
      }

      // Contingency minigame trigger: 2 consecutive errors or timeouts
      if (this.context.consecutiveErrorsOrTimeouts >= 2) {
        this.context.minigamesTriggeredCount++;
        this.context.consecutiveErrorsOrTimeouts = 0;
        this.pendingRetryCurrentActivity = false;
        this.transition('CONTINGENCY_MINIGAME');
        return;
      }
    }

    await this.advanceActivity();
  }

  public triggerContingencyMinigame(): void {
    this.context.minigamesTriggeredCount++;
    this.context.consecutiveErrorsOrTimeouts = 0;
    this.pendingRetryCurrentActivity = false;
    this.transition('CONTINGENCY_MINIGAME');
  }

  public async completeContingencyMinigame(): Promise<void> {
    if (
      this.pendingRetryCurrentActivity &&
      this.context.currentActivity &&
      this.context.currentActivityIndex < this.context.recipe.activities.length
    ) {
      this.pendingRetryCurrentActivity = false;
      await this.presentCurrentStimulus();
      return;
    }
    this.pendingRetryCurrentActivity = false;
    await this.advanceActivity();
  }

  private async advanceActivity(): Promise<void> {
    this.context.currentActivityIndex++;
    this.context.currentAttempt = 1;
    this.context.consecutiveLowIpfAttempts = 0;
    this.context.reducedDistractorsActive = false;
    this.pendingRetryCurrentActivity = false;
    // Preserve T-S fallback across the rest of the session if microphone was permanently disabled
    this.context.isFallbackTsActive =
      this.context.recipe.mode !== 'DIAGNOSTIC' && this.context.isMicPermanentlyDisabled;

    if (this.context.recipe.mode === 'DIAGNOSTIC' && this.pendingDiagnosticNextActivity) {
      this.context.currentActivity = this.pendingDiagnosticNextActivity;
      this.pendingDiagnosticNextActivity = null;
      const activity = this.context.currentActivity;
      if (activity.hardware === 'V-M') {
        await this.performNoiseCheck();
      } else {
        await this.presentCurrentStimulus();
      }
      return;
    }

    if (this.context.currentActivityIndex < this.context.recipe.activities.length) {
      this.context.currentActivity =
        this.context.recipe.activities[this.context.currentActivityIndex];
      const activity = this.context.currentActivity;
      if (
        activity.hardware === 'V-M' &&
        !this.context.isFallbackTsActive &&
        !this.context.isMicPermanentlyDisabled
      ) {
        await this.performNoiseCheck();
      } else {
        await this.presentCurrentStimulus();
      }
    } else {
      const isDiagnostic = this.context.recipe.mode === 'DIAGNOSTIC';
      await this.finishSession(
        isDiagnostic && this.context.basalEstablished
          ? 'BASAL_CONFIRMED'
          : 'COMPLETED_NORMALLY'
      );
    }
  }

  public async abortSession(): Promise<void> {
    if (this.isFinishing || this.state === 'SESSION_COMPLETED') {
      return;
    }
    await this.finishSession('ABORTED_BY_USER', { skipOutroTts: true });
  }

  public async finishSession(
    reason: TerminationReason,
    options?: { skipOutroTts?: boolean }
  ): Promise<void> {
    if (this.isFinishing) return;
    this.isFinishing = true;

    this.clearAllTimers();
    this.context.terminationReason = reason;

    if (!options?.skipOutroTts) {
      this.transition('NARRATIVE_OUTRO');
      const outroTts = this.context.recipe.narrative?.avatar_outro_tts;
      if (outroTts) {
        await SpeechTTSService.speak(outroTts);
      } else {
        await new Promise((resolve) => setTimeout(resolve, 400));
      }
    }

    this.transition('COMPILING_TELEMETRY');
    const endTimeUnix = Math.max(
      this.context.sessionStartTimeUnix,
      Math.floor(Date.now() / 1000)
    );
    const durationSec = Math.max(0, endTimeUnix - this.context.sessionStartTimeUnix);
    await OfflineSyncManager.recordDailyDosageSeconds(
      this.context.recipe.patient_id,
      durationSec
    );

    const log = TelemetryBuilder.buildLog({
      sessionId: this.context.recipe.session_id,
      patientId: this.context.recipe.patient_id,
      startTimeUnix: this.context.sessionStartTimeUnix,
      endTimeUnix,
      terminationReason: this.context.terminationReason,
      ambientSnrReadings: this.context.ambientSnrReadings,
      events: this.context.events,
      minigamesTriggered: this.context.minigamesTriggeredCount,
      basalEstablished:
        this.context.recipe.mode === 'DIAGNOSTIC' ? this.context.basalEstablished : undefined,
      tutorContextTags: this.context.tutorContextTags,
      tutorReportedMilestones: this.context.tutorReportedMilestones,
    });
    this.context.finalTelemetryLog = log;

    await TelemetryBuilder.clearIncrementalDraft(this.context.recipe.session_id);
    OfflineSyncManager.setActiveSessionId(null);

    this.transition('SYNCING_BACKEND');
    try {
      await OfflineSyncManager.syncPendingTutorNotes();
      await OfflineSyncManager.syncPendingOutbox();
      const res = await sessionService.submitTelemetry(log);
      if (!res || !res.session_id) {
        await OfflineSyncManager.saveToOutbox(log);
      } else if (this.context.recipe.mode === 'DIAGNOSTIC') {
        try {
          const evalRes = await sessionService.evaluateDiagnostic(
            this.context.recipe.session_id
          );
          this.context.diagnosticEvaluation = evalRes;
        } catch (evalErr) {
          console.warn('Diagnostic post-test evaluation error:', evalErr);
        }
      }
    } catch {
      await OfflineSyncManager.saveToOutbox(log);
    }

    this.transition('SESSION_COMPLETED');
  }

  public destroy(): void {
    OfflineSyncManager.setActiveSessionId(null);
    this.clearAllTimers();
    void AudioPlayerService.stop();
    void SpeechTTSService.stop();
  }
}
