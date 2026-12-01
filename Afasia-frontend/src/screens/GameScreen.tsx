import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import React, { useEffect, useMemo, useState } from 'react';
import {
  Pressable,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  View,
} from 'react-native';

import { FloatingCharacter } from '../components/character/FloatingCharacter';
import { AnswerOptionCard } from '../components/game/AnswerOptionCard';
import { BottomBar } from '../components/layout/BottomBar';
import { AppCard } from '../components/ui/AppCard';
import { AppText } from '../components/ui/AppText';
import { usePatient } from '../contexts/PatientContext';
import { useTheme } from '../hooks/useTheme';
import { ROUTES } from '../navigation/routes';
import { SpeechTTSService } from '../services/audio/SpeechTTSService';
import { sessionService } from '../services/api/sessionService';
import { OfflineSyncManager } from '../services/sync/OfflineSyncManager';
import { ActivityItem } from '../types/recipe';
import { FONT_SIZE, RADIUS, SPACING } from '../styles/theme';

interface GamePrompt {
  prompt: string;
  spokenClue: string;
  options: string[];
  correct: string;
}

export default function GameScreen() {
  const { colors } = useTheme();
  const router = useRouter();
  const { selectedPatient } = usePatient();
  const styles = useMemo(() => makeStyles(colors), [colors]);

  const level = Math.min(5, Math.max(1, selectedPatient?.current_level || 1));
  const [dynamicActivities, setDynamicActivities] = useState<ActivityItem[]>([]);
  const [roundIdx, setRoundIdx] = useState(0);
  const [selectedAnswer, setSelectedAnswer] = useState<string | null>(null);
  const [warmupScore, setWarmupScore] = useState(0);
  const [dosageRemainingSec, setDosageRemainingSec] = useState(900);

  useEffect(() => {
    let isMounted = true;
    setDynamicActivities([]);
    setRoundIdx(0);
    setSelectedAnswer(null);
    setWarmupScore(0);

    const loadSessionRecipe = async () => {
      const pid = selectedPatient?.patient_id;
      if (!pid) return;
      try {
        const recipe = await sessionService.getRecipe(pid, 'REGULAR_LESSON');
        if (isMounted && recipe?.activities && recipe.activities.length > 0) {
          setDynamicActivities(recipe.activities);
        }
      } catch (err) {
        console.warn('[GameScreen] Remote recipe fetch failed, checking offline cache:', err);
        const cached = await OfflineSyncManager.getCachedRecipe(pid, 'REGULAR_LESSON');
        if (isMounted && cached?.activities && cached.activities.length > 0) {
          setDynamicActivities(cached.activities);
        }
      }
    };
    void loadSessionRecipe();
    return () => {
      isMounted = false;
    };
  }, [selectedPatient?.patient_id]);

  const prompts: GamePrompt[] = useMemo(() => {
    if (dynamicActivities.length === 0) {
      return [
        {
          prompt: 'Escucha y selecciona la imagen correcta:',
          spokenClue: 'Toca la pelota.',
          options: ['Pelota', 'Zapato', 'Vaca', 'Auto'],
          correct: 'Pelota',
        },
      ];
    }
    return dynamicActivities.map((act) => {
      const target =
        act.config?.target_word ||
        'Pelota';
      const fallbackOptions =
        act.config?.options?.map((o) => o.text_label || o.text || o.option_id) ||
        act.config?.fallback_ts_options?.map((o) => o.text_label || o.text || o.option_id) ||
        [];
      const opts =
        fallbackOptions.length >= 2
          ? fallbackOptions
          : [target, 'Zapato', 'Vaca', 'Auto'];
      return {
        prompt: act.config?.prompt_text || `Observa y selecciona: ${target}`,
        spokenClue: act.config?.prompt_text || `Toca ${target}`,
        options: opts,
        correct: target,
      };
    });
  }, [dynamicActivities]);

  useEffect(() => {
    const checkDosage = async () => {
      const pid = selectedPatient?.patient_id || 'PAT_LOCAL_001';
      const limit = OfflineSyncManager.getDailyDosageLimitForLevel(level);
      const used = await OfflineSyncManager.getDailyDosageUsedSeconds(pid);
      setDosageRemainingSec(Math.max(0, limit - used));
    };
    void checkDosage();
  }, [selectedPatient?.patient_id, level]);

  const currentRound = prompts[roundIdx % prompts.length];
  const isCorrect = selectedAnswer === currentRound.correct;
  const isDosageExhausted = dosageRemainingSec <= 0;

  const handleSelectOption = (option: string) => {
    if (selectedAnswer !== null) return;
    setSelectedAnswer(option);
    if (option === currentRound.correct) {
      setWarmupScore((s) => s + 1);
      SpeechTTSService.speak(`¡Muy bien! ${option}.`);
    } else {
      SpeechTTSService.speak(`Buen intento. Observemos juntos: ${currentRound.correct}.`);
    }
  };

  const handleNextWarmup = () => {
    setSelectedAnswer(null);
    setRoundIdx((idx) => (idx + 1) % prompts.length);
  };

  const handleLaunchFullSession = () => {
    if (isDosageExhausted) {
      SpeechTTSService.speak(
        'Por hoy completaste tu tiempo diario recomendado. ¡Nos vemos mañana!'
      );
      return;
    }
    router.push({
      pathname: ROUTES.SESSION_RUNNER,
      params: {
        patientId: selectedPatient?.patient_id || 'PAT_LOCAL_001',
        mode: 'REGULAR_LESSON',
      },
    });
  };

  return (
    <SafeAreaView style={styles.safeArea}>
      <View style={styles.header}>
        <Pressable
          onPress={() => router.replace(ROUTES.HOME)}
          accessibilityRole="button"
          accessibilityLabel="Volver al inicio"
        >
          <Ionicons name="chevron-back" size={26} color={colors.primaryDark} />
        </Pressable>
        <View style={styles.headerText}>
          <AppText size={18} bold color={colors.text}>
            Zona de Aventuras
          </AppText>
          <AppText size={13} color={colors.textMuted}>
            Nivel {level} • {selectedPatient?.first_name || 'Explorador'}
          </AppText>
        </View>
        <View style={styles.starBadge}>
          <Ionicons name="star" size={15} color={colors.warning} />
          <AppText size={14} bold color={colors.warning}>
            {warmupScore}
          </AppText>
        </View>
      </View>

      <ScrollView
        contentContainerStyle={styles.content}
        showsVerticalScrollIndicator={false}
      >
        {/* Main Clinical Session Launcher Card */}
        <AppCard style={styles.missionBanner}>
          <View style={styles.missionInfo}>
            <AppText size={FONT_SIZE.lg} bold color={colors.primaryDark}>
              {isDosageExhausted
                ? 'Tiempo diario completado'
                : 'Misión Terapéutica Adaptativa'}
            </AppText>
            <AppText size={13} color={colors.textMuted}>
              {isDosageExhausted
                ? 'Ya cumpliste tu meta saludable de hoy. Descansa tu voz hasta mañana.'
                : `Actividades interactivas de voz, escucha y construcción (${Math.max(
                    1,
                    Math.ceil(dosageRemainingSec / 60)
                  )} min disponibles hoy).`}
            </AppText>
          </View>
          <Pressable
            onPress={handleLaunchFullSession}
            disabled={isDosageExhausted}
            style={({ pressed }) => [
              styles.launchBtn,
              isDosageExhausted && styles.launchBtnDisabled,
              pressed && !isDosageExhausted && styles.pressed,
            ]}
            accessibilityRole="button"
            accessibilityLabel="Iniciar sesión terapéutica"
          >
            <Ionicons
              name={isDosageExhausted ? 'moon' : 'rocket'}
              size={18}
              color={colors.textInverse}
            />
            <AppText size={14} bold color={colors.textInverse}>
              {isDosageExhausted ? 'Descansando' : 'Iniciar Misión'}
            </AppText>
          </Pressable>
        </AppCard>

        {/* Interactive Warmup Card */}
        <View style={styles.questionCard}>
          <View style={styles.questionTopRow}>
            <AppText size={12} bold color={colors.primaryDark} style={styles.eyebrow}>
              CALENTAMIENTO RÁPIDO ({roundIdx + 1} DE {prompts.length})
            </AppText>
            <Pressable
              onPress={() => SpeechTTSService.speak(currentRound.spokenClue)}
              style={styles.listenPill}
              accessibilityRole="button"
              accessibilityLabel="Escuchar pregunta"
            >
              <Ionicons name="volume-high" size={16} color={colors.primaryDark} />
              <AppText size={12} bold color={colors.primaryDark}>
                Escuchar
              </AppText>
            </Pressable>
          </View>
          <AppText size={19} bold color={colors.text} style={styles.question}>
            {currentRound.prompt}
          </AppText>
        </View>

        <View style={styles.imageStage}>
          <FloatingCharacter
            expression={
              selectedAnswer
                ? isCorrect
                  ? 'GoodAnswer'
                  : 'Surprise'
                : 'Static'
            }
            size={130}
            floatDistance={7}
            isInteractive={true}
          />
        </View>

        <View style={styles.answers}>
          {[0, 1].map((row) => (
            <View key={row} style={styles.answerRow}>
              {currentRound.options.slice(row * 2, row * 2 + 2).map((answer) => (
                <AnswerOptionCard
                  key={answer}
                  label={answer}
                  selected={selectedAnswer === answer}
                  correct={answer === currentRound.correct}
                  answered={selectedAnswer !== null}
                  onPress={() => handleSelectOption(answer)}
                />
              ))}
            </View>
          ))}
        </View>

        {selectedAnswer && (
          <View
            accessibilityLiveRegion="polite"
            style={[
              styles.feedback,
              isCorrect ? styles.correctFeedback : styles.tryAgainFeedback,
            ]}
          >
            <AppText size={15} bold color={colors.text}>
              {isCorrect
                ? `¡Excelente elección! ${currentRound.correct} es correcto.`
                : `¡Buen intento! La respuesta esperada era ${currentRound.correct}.`}
            </AppText>
            <Pressable onPress={handleNextWarmup} style={styles.nextBtn}>
              <AppText size={13} bold color={colors.primaryDark}>
                Siguiente calentamiento
              </AppText>
              <Ionicons name="arrow-forward" size={15} color={colors.primaryDark} />
            </Pressable>
          </View>
        )}
      </ScrollView>

      <BottomBar mode="kids" activeRoute={ROUTES.GAME} />
    </SafeAreaView>
  );
}

const makeStyles = (colors: ReturnType<typeof useTheme>['colors']) =>
  StyleSheet.create({
    safeArea: {
      flex: 1,
      backgroundColor: colors.background,
    },
    header: {
      minHeight: 64,
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.md,
      paddingHorizontal: SPACING.lg,
      backgroundColor: colors.surface,
      borderBottomWidth: 1,
      borderBottomColor: colors.borderLight,
    },
    headerText: {
      flex: 1,
      gap: 2,
    },
    starBadge: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 4,
      paddingHorizontal: SPACING.sm,
      paddingVertical: 4,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.warningLight,
    },
    content: {
      flexGrow: 1,
      alignItems: 'center',
      gap: SPACING.md,
      padding: SPACING.lg,
      maxWidth: 560,
      width: '100%',
      alignSelf: 'center',
    },
    missionBanner: {
      width: '100%',
      padding: SPACING.lg,
      borderRadius: RADIUS.lg,
      backgroundColor: colors.surface,
      borderWidth: 1.5,
      borderColor: colors.primary,
      gap: SPACING.md,
    },
    missionInfo: {
      gap: 4,
    },
    launchBtn: {
      flexDirection: 'row',
      alignItems: 'center',
      justifyContent: 'center',
      gap: SPACING.xs,
      height: 46,
      borderRadius: RADIUS.md,
      backgroundColor: colors.primary,
    },
    launchBtnDisabled: {
      backgroundColor: colors.gray,
    },
    questionCard: {
      width: '100%',
      padding: SPACING.lg,
      alignItems: 'center',
      gap: SPACING.sm,
      borderRadius: RADIUS.lg,
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.borderLight,
    },
    questionTopRow: {
      width: '100%',
      flexDirection: 'row',
      alignItems: 'center',
      justifyContent: 'space-between',
      gap: SPACING.sm,
    },
    listenPill: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 4,
      paddingHorizontal: SPACING.sm,
      paddingVertical: 5,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.primaryLight,
    },
    eyebrow: {
      letterSpacing: 0.6,
    },
    question: {
      textAlign: 'center',
    },
    imageStage: {
      width: 150,
      height: 145,
      alignItems: 'center',
      justifyContent: 'center',
    },
    answers: {
      width: '100%',
      gap: SPACING.sm,
    },
    answerRow: {
      flexDirection: 'row',
      gap: SPACING.sm,
    },
    feedback: {
      width: '100%',
      padding: SPACING.md,
      borderRadius: RADIUS.md,
      gap: SPACING.sm,
    },
    correctFeedback: {
      backgroundColor: colors.successLight,
    },
    tryAgainFeedback: {
      backgroundColor: colors.warningLight,
    },
    nextBtn: {
      alignSelf: 'flex-end',
      flexDirection: 'row',
      alignItems: 'center',
      gap: 4,
      paddingHorizontal: SPACING.md,
      paddingVertical: 6,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.surface,
    },
    pressed: {
      transform: [{ scale: 0.97 }],
      opacity: 0.92,
    },
  });
