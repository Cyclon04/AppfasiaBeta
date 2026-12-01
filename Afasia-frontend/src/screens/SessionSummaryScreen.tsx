import { Ionicons } from '@expo/vector-icons';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { useLocalSearchParams, useRouter } from 'expo-router';
import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Pressable,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  View,
} from 'react-native';

import { FloatingCharacter } from '../components/character/FloatingCharacter';
import { ClinicalReportCard } from '../components/dashboard/ClinicalReportCard';
import { ParentalGateModal } from '../components/modals/ParentalGateModal';
import { AppCard } from '../components/ui/AppCard';
import { AppText } from '../components/ui/AppText';
import { useParentalLock } from '../contexts/ParentalLockContext';
import { usePatient } from '../contexts/PatientContext';
import { useTheme } from '../hooks/useTheme';
import { ROUTES } from '../navigation/routes';
import { sessionService } from '../services/api/sessionService';
import { FONT_SIZE, RADIUS, SPACING } from '../styles/theme';
import { ClinicalEvaluationOutputSchema } from '../types/clinical';

import {
  GAMIFICATION_STORAGE_PREFIX,
  GamificationProfile,
  awardSessionStarsOnce,
} from '../services/gamification/GamificationStore';

export {
  GAMIFICATION_STORAGE_PREFIX,
  GamificationProfile,
  awardSessionStarsOnce,
};

export default function SessionSummaryScreen() {
  const { colors } = useTheme();
  const router = useRouter();
  const { isParentalUnlocked } = useParentalLock();
  const { loadPatients, selectedPatient } = usePatient();
  const params = useLocalSearchParams<{
    sessionId?: string;
    mode?: string;
    patientId?: string;
  }>();

  const styles = useMemo(() => makeStyles(colors), [colors]);
  const [showGate, setShowGate] = useState(false);
  const [gateTarget, setGateTarget] = useState<string | null>(null);
  const [evalLoading, setEvalLoading] = useState(false);
  const [syncStatus, setSyncStatus] = useState<string>('PROCESSED');
  const [evaluation, setEvaluation] = useState<ClinicalEvaluationOutputSchema | null>(null);
  const fetchedSessionRef = useRef<string | null>(null);

  const isDiagnostic = params.mode === 'DIAGNOSTIC';

  useEffect(() => {
    const sessionId = params.sessionId;
    const patientId = params.patientId || 'PAT_001';
    if (!sessionId || fetchedSessionRef.current === sessionId) return;
    fetchedSessionRef.current = sessionId;

    let isMounted = true;

    const pollAndLoadEvaluation = async () => {
      await awardSessionStarsOnce(patientId, sessionId, isDiagnostic ? 40 : 60);

      setEvalLoading(true);
      try {
        // Poll telemetry processing status while async Celery + Gemini CRE pipeline finishes
        for (let attempt = 0; attempt < 20; attempt++) {
          if (!isMounted) return;
          try {
            const st = await sessionService.getTelemetryStatus(sessionId);
            if (isMounted) setSyncStatus(st.status);
            if (st.status === 'PROCESSED' || st.status === 'FAILED') {
              break;
            }
          } catch {
            break;
          }
          await new Promise((r) => setTimeout(r, 1000));
        }

        const data = await sessionService.getEvaluation(sessionId);
        if (isMounted) {
          setEvaluation(data);
          void loadPatients();
        }
      } catch {
        // Offline or queued in outbox
        if (isMounted) setSyncStatus('QUEUED_OFFLINE');
      } finally {
        if (isMounted) setEvalLoading(false);
      }
    };

    void pollAndLoadEvaluation();

    return () => {
      isMounted = false;
    };
  }, [params.sessionId, params.patientId, isDiagnostic, loadPatients]);

  const handleOpenParentReport = () => {
    setGateTarget(ROUTES.PARENTS_HOME);
    setShowGate(true);
  };

  const handleOpenBackendConsole = () => {
    setGateTarget(ROUTES.BACKEND_CONSOLE);
    setShowGate(true);
  };

  const handleGateSuccess = () => {
    const target = gateTarget || ROUTES.PARENTS_HOME;
    setShowGate(false);
    setGateTarget(null);
    router.push(target as never);
  };

  return (
    <SafeAreaView style={styles.safeArea}>
      <ScrollView
        contentContainerStyle={styles.content}
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.avatarStage}>
          <FloatingCharacter
            expression="GoodAnswer"
            size={145}
            floatDistance={10}
            isInteractive={true}
          />
        </View>

        <View style={styles.headerBox}>
          <AppText size={FONT_SIZE.xxl} bold color={colors.primaryDark} style={styles.title}>
            {isDiagnostic ? '¡Evaluación Completada!' : '¡Excelente trabajo!'}
          </AppText>
          <AppText size={15} color={colors.textMuted} style={styles.subtitle}>
            {isDiagnostic
              ? 'El examen diagnóstico fonoaudiológico ha finalizado con éxito.'
              : 'Completaste tu sesión del día con mucha dedicación.'}
          </AppText>
        </View>

        {evalLoading && (
          <View style={styles.pollingRow}>
            <ActivityIndicator size="small" color={colors.primary} />
            <AppText size={12} color={colors.textMuted}>
              Sincronizando evaluación clínica con el CRE...
            </AppText>
          </View>
        )}

        {/* Diagnostic Post-Test Results Card (Parent-Gated) */}
        {isDiagnostic && isParentalUnlocked && (
          <AppCard style={styles.diagnosticCard}>
            <View style={styles.diagHeader}>
              <View>
                <AppText size={11} bold color={colors.textMuted}>
                  CALIBRACIÓN DIAGNÓSTICA CRE
                </AppText>
                <AppText size={18} bold color={colors.primaryDark}>
                  Nivel Asignado: Nivel{' '}
                  {evaluation?.clinical_evaluation?.assigned_level_effective ?? 'Calibrado'}
                </AppText>
              </View>
              <View style={styles.levelBadge}>
                <AppText size={12} bold color={colors.textInverse}>
                  NIVEL {evaluation?.clinical_evaluation?.assigned_level_effective ?? '1'}
                </AppText>
              </View>
            </View>

            {evaluation && (
              <>
                <View style={styles.metricsGrid}>
                  <View style={styles.metricBox}>
                    <AppText size={10} color={colors.textMuted}>
                      LME (SINTAXIS)
                    </AppText>
                    <AppText size={16} bold color={colors.text}>
                      {evaluation.computed_metrics.lme}
                    </AppText>
                  </View>
                  <View style={styles.metricBox}>
                    <AppText size={10} color={colors.textMuted}>
                      RTL (VOCABULARIO)
                    </AppText>
                    <AppText size={16} bold color={colors.text}>
                      {evaluation.computed_metrics.rtl}
                    </AppText>
                  </View>
                  <View style={styles.metricBox}>
                    <AppText size={10} color={colors.textMuted}>
                      ICG (GRAMÁTICA)
                    </AppText>
                    <AppText size={16} bold color={colors.text}>
                      {evaluation.computed_metrics.icg}%
                    </AppText>
                  </View>
                  <View style={styles.metricBox}>
                    <AppText size={10} color={colors.textMuted}>
                      IAC (ADECUACIÓN)
                    </AppText>
                    <AppText size={16} bold color={colors.text}>
                      {evaluation.computed_metrics.iac}%
                    </AppText>
                  </View>
                </View>

                {evaluation.clinical_evaluation.lag_tickets_emitted && (
                  <View style={styles.lagTicketNotice}>
                    <AppText size={12} bold color={colors.warning}>
                      Rezago motor detectado: Fonemas{' '}
                      {evaluation.clinical_evaluation.target_lag_phonemes.join(', ')}
                    </AppText>
                    <AppText size={11} color={colors.textMuted}>
                      Se inyectarán micro-ejercicios remediales espaciados en las siguientes
                      sesiones.
                    </AppText>
                  </View>
                )}

                {evaluation.rag_summary_text && (
                  <View style={styles.ragSummaryBox}>
                    <AppText size={11} bold color={colors.primaryDark}>
                      Memoria RAG Persistida:
                    </AppText>
                    <AppText size={12} color={colors.text} style={styles.ragText}>
                      {evaluation.rag_summary_text}
                    </AppText>
                  </View>
                )}
              </>
            )}
          </AppCard>
        )}

        {isDiagnostic && isParentalUnlocked && evaluation?.parent_report_markdown && (
          <ClinicalReportCard
            reportMarkdown={evaluation.parent_report_markdown}
            patientName={selectedPatient?.first_name}
            hasSessions
          />
        )}

        {/* Regular Lesson Rewards Card */}
        {!isDiagnostic && (
          <AppCard style={styles.rewardsCard}>
            <View style={styles.rewardItem}>
              <Ionicons name="star" size={26} color={colors.warning} />
              <View>
                <AppText size={18} bold color={colors.text}>
                  +60 Estrellas
                </AppText>
                <AppText size={12} color={colors.textMuted}>
                  Guardadas en tu cofre de recompensas
                </AppText>
              </View>
            </View>

            <View style={styles.divider} />

            <View style={styles.rewardItem}>
              <Ionicons name="checkmark-circle" size={26} color={colors.success} />
              <View>
                <AppText size={18} bold color={colors.text}>
                  {evaluation
                    ? `Nivel ${evaluation.clinical_evaluation.assigned_level_effective} activo`
                    : 'Racha activa'}
                </AppText>
                <AppText size={12} color={colors.textMuted}>
                  {syncStatus === 'QUEUED_OFFLINE'
                    ? 'Guardada localmente (se sincronizará al conectar)'
                    : 'Sesión guardada y sincronizada con el CRE'}
                </AppText>
              </View>
            </View>
          </AppCard>
        )}

        <View style={styles.telemetryNotice}>
          <AppText size={13} color={colors.textMuted} style={styles.noticeText}>
            Tu progreso alimenta la memoria longitudinal del Cerebro Fonoaudiológico (CRE) para
            adaptar tu próxima aventura.
          </AppText>
        </View>

        <View style={styles.actions}>
          <Pressable
            style={[styles.button, styles.primaryButton]}
            onPress={() => router.replace(ROUTES.HOME)}
          >
            <AppText size={16} bold color={colors.textInverse}>
              Volver al inicio
            </AppText>
          </Pressable>

          <Pressable
            style={[styles.button, styles.secondaryButton]}
            onPress={handleOpenParentReport}
          >
            <AppText size={14} bold color={colors.primaryDark}>
              Ver reporte de familias
            </AppText>
          </Pressable>
        </View>
      </ScrollView>

      <ParentalGateModal
        visible={showGate}
        onSuccess={handleGateSuccess}
        onCancel={() => setShowGate(false)}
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
    content: {
      flexGrow: 1,
      alignItems: 'center',
      justifyContent: 'center',
      padding: SPACING.xl,
      gap: SPACING.lg,
    },
    avatarStage: {
      width: 150,
      height: 150,
      alignItems: 'center',
      justifyContent: 'center',
    },
    headerBox: {
      alignItems: 'center',
      gap: SPACING.xs,
    },
    title: {
      textAlign: 'center',
    },
    subtitle: {
      textAlign: 'center',
      maxWidth: 320,
    },
    pollingRow: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 8,
    },
    diagnosticCard: {
      width: '100%',
      maxWidth: 440,
      padding: SPACING.lg,
      gap: SPACING.md,
      backgroundColor: colors.surface,
      borderWidth: 1.5,
      borderColor: colors.primary,
    },
    diagHeader: {
      flexDirection: 'row',
      justifyContent: 'space-between',
      alignItems: 'center',
    },
    levelBadge: {
      backgroundColor: colors.primary,
      paddingHorizontal: SPACING.sm,
      paddingVertical: 4,
      borderRadius: RADIUS.pill,
    },
    metricsGrid: {
      flexDirection: 'row',
      flexWrap: 'wrap',
      gap: SPACING.sm,
      justifyContent: 'space-between',
    },
    metricBox: {
      width: '47%',
      backgroundColor: colors.surfaceAlt,
      padding: SPACING.sm,
      borderRadius: RADIUS.sm,
      borderWidth: 1,
      borderColor: colors.borderLight,
      alignItems: 'center',
    },
    lagTicketNotice: {
      backgroundColor: colors.warningLight,
      padding: SPACING.sm,
      borderRadius: RADIUS.sm,
      gap: 2,
    },
    ragSummaryBox: {
      backgroundColor: colors.surfaceAlt,
      padding: SPACING.sm,
      borderRadius: RADIUS.sm,
      borderLeftWidth: 3,
      borderLeftColor: colors.primary,
      gap: 2,
    },
    ragText: {
      lineHeight: 18,
    },
    rewardsCard: {
      width: '100%',
      maxWidth: 380,
      padding: SPACING.lg,
      gap: SPACING.md,
      backgroundColor: colors.surface,
    },
    rewardItem: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.md,
    },
    divider: {
      height: 1,
      backgroundColor: colors.borderLight,
    },
    telemetryNotice: {
      maxWidth: 340,
    },
    noticeText: {
      textAlign: 'center',
    },
    actions: {
      width: '100%',
      maxWidth: 380,
      gap: SPACING.sm,
      marginTop: SPACING.md,
    },
    button: {
      height: 48,
      borderRadius: RADIUS.md,
      justifyContent: 'center',
      alignItems: 'center',
    },
    primaryButton: {
      backgroundColor: colors.primary,
    },
    secondaryButton: {
      backgroundColor: colors.surfaceAlt,
      borderWidth: 1.5,
      borderColor: colors.border,
    },
    consoleButton: {
      backgroundColor: 'transparent',
    },
  });
