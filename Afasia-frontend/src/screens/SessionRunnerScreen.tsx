import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, useRouter } from 'expo-router';
import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  ActivityIndicator,
  BackHandler,
  Platform,
  Pressable,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  View,
} from 'react-native';

import { ElConstructor } from '../components/activities/ElConstructor';
import { ElIdentificador } from '../components/activities/ElIdentificador';
import { ElNombrador } from '../components/activities/ElNombrador';
import { CazadorBurbujas } from '../components/activities/contingency/CazadorBurbujas';
import { MemoramaAuditivo } from '../components/activities/contingency/MemoramaAuditivo';
import { RescateAvatar } from '../components/activities/contingency/RescateAvatar';
import { CharacterExpression } from '../components/character/Character';
import { FloatingCharacter } from '../components/character/FloatingCharacter';
import { ParentalGateModal } from '../components/modals/ParentalGateModal';
import { AppText } from '../components/ui/AppText';

import { useParentalLock } from '../contexts/ParentalLockContext';
import { usePatient } from '../contexts/PatientContext';
import { SessionFSM } from '../engine/fsm/SessionFSM';
import { FSMContext, SessionState } from '../engine/fsm/types';
import { useTheme } from '../hooks/useTheme';
import { ROUTES } from '../navigation/routes';
import { sessionService } from '../services/api/sessionService';
import { OfflineSyncManager } from '../services/sync/OfflineSyncManager';
import { RADIUS, SPACING } from '../styles/theme';
import { SessionRecipe } from '../types/recipe';

export default function SessionRunnerScreen() {
  const { colors } = useTheme();
  const router = useRouter();
  const { selectedPatient } = usePatient();
  const { unlockParentalZone } = useParentalLock();
  const searchParams = useLocalSearchParams<{
    mode?: string;
    ageYears?: string;
    patientId?: string;
  }>();

  const styles = useMemo(() => makeStyles(colors), [colors]);

  const fsmRef = useRef<SessionFSM | null>(null);
  const isManualExitRef = useRef(false);
  const [fsmState, setFsmState] = useState<SessionState>('BOOTSTRAPPING');
  const [fsmCtx, setFsmCtx] = useState<FSMContext | null>(null);
  const [isLoadingRecipe, setIsLoadingRecipe] = useState(true);
  const [showExitGate, setShowExitGate] = useState(false);

  const isDiagnosticMode = searchParams.mode === 'DIAGNOSTIC';

  useEffect(() => {
    let isMounted = true;

    const init = async () => {
      const patientId =
        searchParams.patientId || selectedPatient?.patient_id || 'PAT_001';
      let recipe: SessionRecipe;

      try {
        if (isDiagnosticMode) {
          const age = searchParams.ageYears
            ? parseFloat(searchParams.ageYears)
            : selectedPatient?.age_years ||
              selectedPatient?.chronological_age_years ||
              3.5;
          recipe = await sessionService.startDiagnostic(patientId, age);
        } else {
          recipe = await sessionService.getRecipe(patientId, 'REGULAR_LESSON');
        }
      } catch (err) {
        console.warn('Backend recipe fetch failed, falling back to offline recipe:', err);
        recipe = {
          session_id: `SES_OFFLINE_${Date.now()}`,
          patient_id: patientId,
          mode: isDiagnosticMode ? 'DIAGNOSTIC' : 'REGULAR_LESSON',
          assigned_level: selectedPatient?.current_level || 1,
          max_duration_sec: 720,
          narrative: {
            theme: isDiagnosticMode ? 'Evaluacion_Diagnostica' : 'Aventura_en_la_Granja',
            avatar_intro_tts: isDiagnosticMode
              ? '¡Hola! Vamos a descubrir cuánto sabes.'
              : '¡Hola! Vamos a jugar juntos hoy.',
            avatar_outro_tts: '¡Gran trabajo! Lo hiciste increíble.',
          },
          activities: [
            {
              activity_id: 'ACT_01',
              atom_id: 'ATOM_L1_02',
              template: 'El_Identificador',
              hardware: 'T-S',
              target_metric: 'ICR',
              config: {
                timeout_sec: 10.0,
                target_word: 'Vaca',
                options: [
                  {
                    option_id: 'OPT_1',
                    image_url: 'assets/img/vaca.png',
                    text_label: 'Vaca',
                    is_correct: true,
                  },
                  {
                    option_id: 'OPT_2',
                    image_url: 'assets/img/perro.png',
                    text_label: 'Perro',
                    is_correct: false,
                  },
                ],
              },
            },
            {
              activity_id: 'ACT_02',
              atom_id: 'ATOM_L1_03',
              template: 'El_Nombrador',
              hardware: 'V-M',
              target_metric: 'IPF',
              config: {
                timeout_sec: 10.0,
                display_image_url: 'assets/img/pato.png',
                target_word: 'Pato',
                expected_phonemes: ['p', 'a', 't', 'o'],
                target_phoneme: 'p',
                min_ipf_threshold: 80.0,
                fallback_ts_options: [
                  {
                    option_id: 'FB_1',
                    image_url: 'assets/img/pato.png',
                    text_label: 'Pato',
                    is_correct: true,
                  },
                  {
                    option_id: 'FB_2',
                    image_url: 'assets/img/gato.png',
                    text_label: 'Gato',
                    is_correct: false,
                  },
                ],
              },
            },
            {
              activity_id: 'ACT_03',
              atom_id: 'ATOM_L2_04',
              template: 'El_Constructor',
              hardware: 'T-A',
              target_metric: 'ICG',
              config: {
                timeout_sec: 15.0,
                draggable_blocks: [
                  { block_id: 'B1', text: 'el', correct_position: 1 },
                  { block_id: 'B2', text: 'perro', correct_position: 2 },
                  { block_id: 'B3', text: 'corre', correct_position: 3 },
                ],
              },
            },
          ],
        };
      }

      if (!isMounted) return;

      // Recover any orphan drafts from prior crashes and flush outbox in background
      OfflineSyncManager.recoverOrphanDrafts(recipe.session_id)
        .then(() => OfflineSyncManager.flushAllPending())
        .catch(() => {});

      const preparedRecipe = await OfflineSyncManager.prefetchSessionAssets(recipe);

      if (!isMounted) return;

      const tutorTags = selectedPatient?.pending_context_tags || [];
      const tutorMilestones = selectedPatient?.pending_milestones || [];
      const fsm = new SessionFSM(preparedRecipe, tutorTags, tutorMilestones);
      fsmRef.current = fsm;

      fsm.subscribe((state, ctx) => {
        if (!isMounted) return;
        setFsmState(state);
        setFsmCtx({ ...ctx });

        if (
          (state === 'SESSION_COMPLETED' || state === 'SESSION_FINISHED') &&
          !isManualExitRef.current
        ) {
          router.replace({
            pathname: ROUTES.SESSION_SUMMARY,
            params: {
              sessionId: preparedRecipe.session_id,
              mode: preparedRecipe.mode,
              patientId: preparedRecipe.patient_id,
            },
          });
        }
      });

      setIsLoadingRecipe(false);
      void fsm.startSession();
    };

    void init();

    return () => {
      isMounted = false;
      fsmRef.current?.destroy();
    };
  }, [
    selectedPatient?.patient_id,
    searchParams.mode,
    searchParams.ageYears,
    searchParams.patientId,
    isDiagnosticMode,
    router,
  ]);

  const handleExitPrompt = () => {
    fsmRef.current?.pauseActivityTimers();
    setShowExitGate(true);
  };

  const handleCancelExit = () => {
    setShowExitGate(false);
    fsmRef.current?.resetStimulusClock();
  };

  useEffect(() => {
    const onBackPress = () => {
      handleExitPrompt();
      return true;
    };

    const subscription = BackHandler.addEventListener('hardwareBackPress', onBackPress);

    if (Platform.OS === 'web' && typeof window !== 'undefined') {
      window.history.pushState(null, '', window.location.href);
      const onPopState = () => {
        window.history.pushState(null, '', window.location.href);
        handleExitPrompt();
      };
      window.addEventListener('popstate', onPopState);
      return () => {
        subscription.remove();
        window.removeEventListener('popstate', onPopState);
      };
    }

    return () => subscription.remove();
  }, []);

  const handleConfirmExit = () => {
    isManualExitRef.current = true;
    setShowExitGate(false);
    unlockParentalZone();
    const fsm = fsmRef.current;
    if (fsm) {
      fsm.destroy();
      void fsm.abortSession().catch(() => {});
    }
    router.replace(ROUTES.PARENTS_HOME);
  };

  const avatarExpression = useMemo((): CharacterExpression => {
    if (fsmState === 'CONTINGENCY_MINIGAME' || fsmCtx?.isPositiveStreakCelebration) {
      return 'Surprise';
    }
    if (
      fsmState === 'SCAFFOLDING_ACTIVE' ||
      fsmState === 'SCAFFOLDING_HINT' ||
      fsmState === 'HIGH_NOISE_PAUSE' ||
      fsmState === 'MODALITY_FALLBACK_TS'
    ) {
      return 'Confusion';
    }
    if (fsmState === 'FEEDBACK_AND_ROUTING' || fsmState === 'PROVIDING_FEEDBACK') {
      const lastEvent = fsmCtx?.events[fsmCtx.events.length - 1];
      return lastEvent?.is_correct ? 'GoodAnswer' : 'BadAnswer';
    }
    return 'Static';
  }, [fsmState, fsmCtx]);

  if (isLoadingRecipe || !fsmCtx || !fsmCtx.currentActivity) {
    return (
      <SafeAreaView style={styles.safeArea}>
        <View style={styles.centerLoading}>
          <ActivityIndicator size="large" color={colors.primary} />
          <AppText size={16} color={colors.textMuted}>
            {isDiagnosticMode
              ? 'Calibrando evaluación adaptativa de piso y techo...'
              : 'Preparando tu aventura terapéutica...'}
          </AppText>
        </View>
        <ParentalGateModal
          visible={showExitGate}
          title="Pausar o Salir de la Sesión"
          description="Solo un adulto puede detener la sesión antes de finalizar."
          onSuccess={handleConfirmExit}
          onCancel={handleCancelExit}
        />
      </SafeAreaView>
    );
  }

  const currentIdx = fsmCtx.currentActivityIndex + 1;
  const totalActivities = fsmCtx.recipe.activities.length;
  const isInputDisabled =
    fsmState !== 'AWAITING_RESPONSE' &&
    fsmState !== 'SCAFFOLDING_ACTIVE' &&
    fsmState !== 'SCAFFOLDING_HINT';

  const basalRequired =
    fsmCtx.recipe.diagnostic_rules?.basal_consecutive_success_required ?? 3;
  const ceilingRequired =
    fsmCtx.recipe.diagnostic_rules?.ceiling_consecutive_failures_required ?? 3;
  const maxInteractions = fsmCtx.recipe.diagnostic_rules?.max_interactions ?? 15;

  const activityInstanceKey = `${fsmCtx.currentActivity.activity_id}_${fsmCtx.currentAttempt}_${fsmCtx.isFallbackTsActive}_${fsmCtx.reducedDistractorsActive}`;

  return (
    <SafeAreaView style={styles.safeArea}>
      {/* Session Header */}
      <View style={styles.header}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Salir"
          onPress={handleExitPrompt}
          style={styles.closeBtn}
        >
          <Ionicons name="close" size={22} color={colors.primaryDark} />
        </Pressable>

        <View style={styles.headerTitleBox}>
          <AppText size={16} bold color={colors.text}>
            {fsmCtx.recipe.narrative?.theme
              ? fsmCtx.recipe.narrative.theme.replace(/_/g, ' ')
              : 'Evaluación Diagnóstica'}
          </AppText>
          <AppText size={12} color={colors.textMuted}>
            {isDiagnosticMode
              ? `Ítem ${currentIdx} de ${totalActivities}`
              : `Reto ${currentIdx} de ${totalActivities}`}
          </AppText>
        </View>

        <View style={styles.badgeBox}>
          {isDiagnosticMode ? (
            <AppText size={13} bold color={colors.primaryDark}>
              DIAGNÓSTICO
            </AppText>
          ) : (
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 3 }}>
              <Ionicons name="star" size={13} color={colors.warning} />
              <AppText size={13} bold color={colors.warning}>
                {currentIdx * 20}
              </AppText>
            </View>
          )}
        </View>
      </View>

      {/* Diagnostic HUD Banner */}
      {isDiagnosticMode && (
        <View style={styles.diagnosticBanner}>
          <View style={styles.diagRow}>
            <View style={styles.diagStat}>
              <AppText size={10} bold color={colors.textMuted}>
                PISO (BASAL)
              </AppText>
              <AppText size={14} bold color={colors.primaryDark}>
                {fsmCtx.basalConsecutiveSuccessCount} / {basalRequired}
              </AppText>
            </View>

            <View style={styles.diagDivider} />

            <View style={styles.diagStat}>
              <AppText size={10} bold color={colors.textMuted}>
                TECHO (FALLOS)
              </AppText>
              <AppText size={14} bold color={colors.warning}>
                {fsmCtx.ceilingConsecutiveFailureCount} / {ceilingRequired}
              </AppText>
            </View>

            <View style={styles.diagDivider} />

            <View style={styles.diagStat}>
              <AppText size={10} bold color={colors.textMuted}>
                INTERACCIONES
              </AppText>
              <AppText size={14} bold color={colors.text}>
                {fsmCtx.totalInteractionsCount} / {maxInteractions}
              </AppText>
            </View>

            <View style={styles.diagDivider} />

            <View style={styles.diagStat}>
              <AppText size={10} bold color={colors.textMuted}>
                OBJETIVO
              </AppText>
              <AppText size={13} bold color={colors.primary}>
                {fsmCtx.currentActivity.target_metric} ({fsmCtx.currentActivity.hardware})
              </AppText>
            </View>
          </View>
        </View>
      )}

      <ScrollView
        contentContainerStyle={styles.content}
        showsVerticalScrollIndicator={false}
      >
        {fsmState === 'HIGH_NOISE_PAUSE' && (
          <View style={styles.noiseWarningCard}>
            <AppText size={16} bold color={colors.warning}>
              ¡Hay mucho ruido en el ambiente!
            </AppText>
            <AppText size={13} color={colors.text} style={styles.noiseText}>
              Para que el juego escuche bien tu voz, busca un lugar tranquilo y pulsa continuar.
            </AppText>
            <Pressable
              style={styles.retryNoiseBtn}
              onPress={() => fsmRef.current?.retryNoiseCheckAfterQuiet()}
            >
              <AppText size={14} bold color={colors.textInverse}>
                Continuar
              </AppText>
            </Pressable>
          </View>
        )}

        {fsmState !== 'CONTINGENCY_MINIGAME' && (
          <View style={styles.mascotStage}>
            <FloatingCharacter
              expression={avatarExpression}
              size={130}
              floatDistance={8}
              isInteractive={true}
            />
          </View>
        )}

        {fsmState === 'CONTINGENCY_MINIGAME' ? (
          (() => {
            const minigameCfg = fsmCtx.recipe.contingency_minigame?.config;
            const minigameTemplate =
              fsmCtx.recipe.contingency_minigame?.template ||
              (fsmCtx.currentActivity.hardware === 'V-M'
                ? 'Cazador_Burbujas_Foneticas'
                : fsmCtx.currentActivity.hardware === 'T-S'
                ? 'Memorama_Auditivo'
                : 'Rescate_del_Avatar');

            if (minigameTemplate.startsWith('Cazador_Burbujas')) {
              return (
                <CazadorBurbujas
                  key={`mini_bubbles_${fsmCtx.minigamesTriggeredCount}`}
                  config={minigameCfg}
                  onComplete={() => fsmRef.current?.completeContingencyMinigame()}
                />
              );
            }
            if (minigameTemplate === 'Memorama_Auditivo') {
              return (
                <MemoramaAuditivo
                  key={`mini_memo_${fsmCtx.minigamesTriggeredCount}`}
                  config={minigameCfg}
                  onComplete={() => fsmRef.current?.completeContingencyMinigame()}
                />
              );
            }
            return (
              <RescateAvatar
                key={`mini_rescue_${fsmCtx.minigamesTriggeredCount}`}
                config={minigameCfg}
                onComplete={() => fsmRef.current?.completeContingencyMinigame()}
              />
            );
          })()
        ) : fsmCtx.currentActivity.template === 'El_Nombrador' ? (
          <ElNombrador
            key={activityInstanceKey}
            activity={fsmCtx.currentActivity}
            attemptNumber={fsmCtx.currentAttempt}
            isFallbackActive={fsmCtx.isFallbackTsActive}
            fallbackOptions={fsmCtx.activeTsOptions}
            disabled={isInputDisabled}
            onReplayStimulus={() => fsmRef.current?.resetStimulusClock()}
            onRecordingStart={() => fsmRef.current?.pauseActivityTimers()}
            onSubmitSpeech={(audioUri, voiceOnsetMs, utteranceHint) =>
              fsmRef.current?.submitSpeechUtterance(audioUri, voiceOnsetMs, utteranceHint)
            }
            onSelectFallbackOption={(optId) =>
              fsmRef.current?.submitOptionSelection(optId)
            }
          />
        ) : fsmCtx.currentActivity.template === 'El_Constructor' ? (
          <ElConstructor
            key={activityInstanceKey}
            activity={fsmCtx.currentActivity}
            disabled={isInputDisabled}
            onReplayStimulus={() => fsmRef.current?.resetStimulusClock()}
            onSubmitBlocks={(isCorrect, arrangedSeq) =>
              fsmRef.current?.submitBlockOrdering(isCorrect, arrangedSeq)
            }
          />
        ) : (
          <ElIdentificador
            key={activityInstanceKey}
            activity={fsmCtx.currentActivity}
            options={fsmCtx.activeTsOptions || fsmCtx.currentActivity.config.options || []}
            disabled={isInputDisabled}
            onReplayStimulus={() => fsmRef.current?.resetStimulusClock()}
            onSelectOption={(optId) => fsmRef.current?.submitOptionSelection(optId)}
          />
        )}
      </ScrollView>

      <ParentalGateModal
        visible={showExitGate}
        title="Salir de la sesión"
        onSuccess={handleConfirmExit}
        onCancel={handleCancelExit}
      />
    </SafeAreaView>
  );
}

const makeStyles = (colors: ReturnType<typeof useTheme>['colors']) =>
  StyleSheet.create({
    safeArea: {
      flex: 1,
      backgroundColor: colors.background,
    },
    centerLoading: {
      flex: 1,
      justifyContent: 'center',
      alignItems: 'center',
      gap: SPACING.md,
    },
    header: {
      minHeight: 64,
      flexDirection: 'row',
      alignItems: 'center',
      paddingHorizontal: SPACING.md,
      backgroundColor: colors.surface,
      borderBottomWidth: 1,
      borderBottomColor: colors.borderLight,
      gap: SPACING.sm,
    },
    closeBtn: {
      width: 38,
      height: 38,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.surfaceAlt,
      alignItems: 'center',
      justifyContent: 'center',
    },
    headerTitleBox: {
      flex: 1,
      gap: 2,
    },
    badgeBox: {
      paddingHorizontal: SPACING.sm,
      paddingVertical: 4,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.warningLight,
    },
    diagnosticBanner: {
      backgroundColor: colors.surfaceAlt,
      borderBottomWidth: 1,
      borderBottomColor: colors.border,
      paddingVertical: SPACING.xs,
      paddingHorizontal: SPACING.md,
    },
    diagRow: {
      flexDirection: 'row',
      alignItems: 'center',
      justifyContent: 'space-around',
    },
    diagStat: {
      alignItems: 'center',
      gap: 2,
    },
    diagDivider: {
      width: 1,
      height: 24,
      backgroundColor: colors.border,
    },
    content: {
      flexGrow: 1,
      alignItems: 'center',
      padding: SPACING.lg,
      gap: SPACING.md,
    },
    mascotStage: {
      width: 140,
      height: 140,
      alignItems: 'center',
      justifyContent: 'center',
    },
    noiseWarningCard: {
      width: '100%',
      maxWidth: 520,
      padding: SPACING.md,
      borderRadius: RADIUS.md,
      backgroundColor: colors.warningLight,
      borderWidth: 1,
      borderColor: colors.warning,
      alignItems: 'center',
      gap: SPACING.xs,
    },
    noiseText: {
      textAlign: 'center',
    },
    retryNoiseBtn: {
      marginTop: SPACING.xs,
      paddingHorizontal: SPACING.lg,
      paddingVertical: SPACING.sm,
      backgroundColor: colors.primary,
      borderRadius: RADIUS.pill,
    },
  });
