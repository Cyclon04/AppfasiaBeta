import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  Pressable,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  View,
} from 'react-native';

import { ClinicalReportCard } from '../components/dashboard/ClinicalReportCard';
import { KidsModeButton } from '../components/dashboard/KidsModeButton';
import { MetricsRadarCard } from '../components/dashboard/MetricsRadarCard';
import { BottomBar } from '../components/layout/BottomBar';
import { PatientFormModal } from '../components/modals/PatientFormModal';
import { TutorNoteModal } from '../components/modals/TutorNoteModal';
import { AppCard } from '../components/ui/AppCard';
import { AppText } from '../components/ui/AppText';

import { useAuth } from '../contexts/AuthContext';
import { ParentalRouteGuard, useParentalLock } from '../contexts/ParentalLockContext';
import { usePatient } from '../contexts/PatientContext';
import { useResponsive } from '../hooks/useResponsive';
import { useTheme } from '../hooks/useTheme';
import { ROUTES } from '../navigation/routes';
import { dashboardService } from '../services/api/dashboardService';
import { OfflineSyncManager } from '../services/sync/OfflineSyncManager';
import { FONT_SIZE, RADIUS, SPACING } from '../styles/theme';
import { Patient } from '../types/auth';
import { PatientDashboardResponse } from '../types/dashboard';

export default function HomeParentsMode() {
  const { colors } = useTheme();
  const { lockParentalZone } = useParentalLock();
  const { isMobile } = useResponsive();
  const router = useRouter();
  const { guardian } = useAuth();
  const {
    patients,
    selectedPatient,
    selectPatient,
    createPatient,
    updatePatient,
    loadPatients,
  } = usePatient();
  const styles = useMemo(() => makeStyles(colors), [colors]);

  const [dashboardData, setDashboardData] = useState<PatientDashboardResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [showTutorNoteModal, setShowTutorNoteModal] = useState<boolean>(false);
  const [showPatientModal, setShowPatientModal] = useState<boolean>(false);
  const [editingPatient, setEditingPatient] = useState<Patient | null>(null);

  const loadDashboard = useCallback(async () => {
    if (!selectedPatient?.patient_id) {
      setDashboardData(null);
      setIsLoading(false);
      return;
    }
    setIsLoading(true);
    try {
      const data = await dashboardService.getPatientDashboard(selectedPatient.patient_id);
      setDashboardData(data);
    } catch {
      const limitSec = OfflineSyncManager.getDailyDosageLimitForLevel(
        selectedPatient.current_level || 1
      );
      const usedSec = await OfflineSyncManager.getDailyDosageUsedSeconds(
        selectedPatient.patient_id
      );
      setDashboardData({
        patient_id: selectedPatient.patient_id,
        first_name: selectedPatient.first_name || 'Paciente',
        current_level: selectedPatient.current_level || 1,
        consecutive_deficitary_count: selectedPatient.consecutive_deficitary_count || 0,
        streak_days: 0,
        total_sessions_completed: 0,
        has_clinical_data: false,
        coins_earned: 0,
        active_lag_tickets: selectedPatient.active_lag_tickets || [],
        pending_context_tags: selectedPatient.pending_context_tags || [],
        pending_milestones: selectedPatient.pending_milestones || [],
        daily_dosage_limit_sec: limitSec,
        daily_dosage_used_sec: usedSec,
        daily_dosage_remaining_sec: Math.max(0, limitSec - usedSec),
        clinical_summary: {
          ipf_avg: 0,
          icr_avg: 0,
          tra_avg_sec: 0,
          lme_avg: 0,
          rtl_avg: 0,
          icg_avg: 0,
          iac_avg: 0,
        },
        session_history: [],
      });
    } finally {
      setIsLoading(false);
    }
  }, [selectedPatient]);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  const handleReturnToKidsMode = () => {
    lockParentalZone();
    router.replace(ROUTES.HOME);
  };

  const handleStartDiagnostic = () => {
    if (!selectedPatient) return;
    lockParentalZone();
    const age =
      selectedPatient.age_years || selectedPatient.chronological_age_years || 3.5;
    router.push({
      pathname: ROUTES.SESSION_RUNNER,
      params: {
        mode: 'DIAGNOSTIC',
        patientId: selectedPatient.patient_id,
        ageYears: String(age),
      },
    });
  };

  const openCreatePatient = () => {
    setEditingPatient(null);
    setShowPatientModal(true);
  };

  const openEditPatient = () => {
    if (!selectedPatient) return;
    setEditingPatient(selectedPatient);
    setShowPatientModal(true);
  };

  const dosageLimitMin = Math.round(
    (dashboardData?.daily_dosage_limit_sec || 600) / 60
  );
  const dosageUsedMin = Math.round(
    (dashboardData?.daily_dosage_used_sec || 0) / 60
  );
  const dosagePercent = Math.min(
    100,
    Math.round(
      ((dashboardData?.daily_dosage_used_sec || 0) /
        Math.max(1, dashboardData?.daily_dosage_limit_sec || 600)) *
        100
    )
  );

  const activeLagTickets =
    dashboardData?.active_lag_tickets || selectedPatient?.active_lag_tickets || [];
  const pendingTags =
    dashboardData?.pending_context_tags || selectedPatient?.pending_context_tags || [];
  const pendingMilestones =
    dashboardData?.pending_milestones || selectedPatient?.pending_milestones || [];

  return (
    <ParentalRouteGuard title="Área para Familias" routePath="/homeParentsMode">
      <SafeAreaView style={styles.safeArea}>
        <ScrollView
          contentContainerStyle={styles.content}
          showsVerticalScrollIndicator={false}
        >
          {/* Tutor Header */}
          <View style={styles.header}>
            <View style={styles.headerTitleBox}>
              <AppText size={FONT_SIZE.lg} bold color={colors.primaryDark}>
                Resumen Familiar
              </AppText>
              <AppText size={13} color={colors.textMuted}>
                {guardian
                  ? `Tutor: ${guardian.full_name}`
                  : 'Progreso y acompañamiento en casa'}
              </AppText>
            </View>

            <View style={styles.headerRight}>
              <Pressable
                style={styles.iconActionBtn}
                onPress={() => router.push(ROUTES.SUPPORT)}
                accessibilityLabel="Guías para padres"
              >
                <Ionicons name="book-outline" size={20} color={colors.primaryDark} />
              </Pressable>
            </View>
          </View>

          {/* Children Switcher + Add Child Pill */}
          <View style={styles.childrenSwitcher}>
            <AppText size={12} bold color={colors.textMuted}>
              PERFILES ({patients.length})
            </AppText>

            <View style={styles.childrenRow}>
              {patients.map((p) => {
                const isActive = p.patient_id === selectedPatient?.patient_id;
                return (
                  <Pressable
                    key={p.patient_id}
                    onPress={() => selectPatient(p.patient_id)}
                    style={[styles.childPill, isActive && styles.childPillActive]}
                  >
                    <AppText
                      size={13}
                      bold={isActive}
                      color={isActive ? colors.textInverse : colors.text}
                    >
                      {p.first_name || p.patient_id}
                    </AppText>
                  </Pressable>
                );
              })}

              <Pressable
                onPress={openCreatePatient}
                style={styles.addChildBtn}
                accessibilityRole="button"
                accessibilityLabel="Agregar perfil"
              >
                <Ionicons name="add" size={15} color={colors.primaryDark} />
                <AppText size={13} bold color={colors.primaryDark}>
                  Agregar
                </AppText>
              </Pressable>
            </View>
          </View>

          {/* Empty State if Guardian has 0 children yet */}
          {!selectedPatient ? (
            <AppCard style={styles.emptyCard}>
              <Ionicons name="person-add-outline" size={40} color={colors.primary} />
              <AppText size={17} bold color={colors.text} style={{ textAlign: 'center' }}>
                Bienvenido a Appfasia
              </AppText>
              <AppText
                size={13}
                color={colors.textMuted}
                style={{ textAlign: 'center', lineHeight: 20 }}
              >
                Registra el perfil de tu hijo o hija para adaptar las actividades a su edad y comenzar a jugar.
              </AppText>
              <Pressable style={styles.primaryCtaBtn} onPress={openCreatePatient}>
                <AppText size={14} bold color={colors.textInverse}>
                  + Crear primer perfil
                </AppText>
              </Pressable>
            </AppCard>
          ) : (
            <>
              {/* Active Child Status Hero */}
              <AppCard style={styles.heroCard}>
                <View style={styles.heroRow}>
                  <View style={styles.levelBadge}>
                    <AppText size={18} bold color={colors.primaryDark}>
                      Nivel {dashboardData?.current_level || selectedPatient.current_level || 1}
                    </AppText>
                  </View>
                  <View style={styles.heroText}>
                    <View style={styles.nameEditRow}>
                      <AppText size={17} bold color={colors.text}>
                        {selectedPatient.first_name} {selectedPatient.last_name || ''}
                      </AppText>
                      <Pressable
                        onPress={openEditPatient}
                        style={styles.editInlineBtn}
                        accessibilityLabel="Editar perfil del paciente"
                      >
                        <Ionicons name="create-outline" size={16} color={colors.primaryDark} />
                      </Pressable>
                    </View>
                    <View style={styles.metaPillsRow}>
                      {selectedPatient.age_years ? (
                        <View style={[styles.metaPill, styles.metaPillNeutral]}>
                          <Ionicons
                            name="calendar-outline"
                            size={12}
                            color={colors.textMuted}
                          />
                          <AppText size={12} bold color={colors.textMuted}>
                            {selectedPatient.age_years} años
                          </AppText>
                        </View>
                      ) : null}

                      <View style={[styles.metaPill, styles.metaPillStreak]}>
                        <Ionicons name="flame" size={12} color={colors.warning} />
                        <AppText size={12} bold color={colors.text}>
                          {dashboardData?.streak_days || 0}{' '}
                          {(dashboardData?.streak_days || 0) === 1 ? 'día' : 'días'}
                        </AppText>
                      </View>

                      <View style={[styles.metaPill, styles.metaPillSessions]}>
                        <Ionicons
                          name="checkmark-circle"
                          size={12}
                          color={colors.success}
                        />
                        <AppText size={12} bold color={colors.text}>
                          {dashboardData?.total_sessions_completed || 0}{' '}
                          {(dashboardData?.total_sessions_completed || 0) === 1
                            ? 'sesión'
                            : 'sesiones'}
                        </AppText>
                      </View>
                    </View>
                  </View>
                </View>

                {/* Daily Screen-Time Bar */}
                <View style={styles.dosageBox}>
                  <View style={styles.dosageLabelRow}>
                    <AppText size={12} bold color={colors.text}>
                      Tiempo de juego hoy
                    </AppText>
                    <AppText size={12} bold color={colors.primaryDark}>
                      {dosageUsedMin} / {dosageLimitMin} min hoy
                    </AppText>
                  </View>
                  <View style={styles.dosageTrack}>
                    <View
                      style={[
                        styles.dosageFill,
                        {
                          width: `${dosagePercent}%`,
                          backgroundColor:
                            dosagePercent >= 100 ? colors.warning : colors.success,
                        },
                      ]}
                    />
                  </View>
                </View>

                {/* Active Lag Tickets & Pending Probes */}
                {(activeLagTickets.length > 0 ||
                  pendingTags.length > 0 ||
                  pendingMilestones.length > 0) && (
                  <View style={styles.clinicalBadgesRow}>
                    {activeLagTickets.map((ph, idx) => (
                      <View key={`lag_${idx}`} style={styles.lagChip}>
                        <Ionicons name="mic-outline" size={12} color={colors.warning} />
                        <AppText size={11} bold color={colors.warning}>
                          Practicando sonido /{String(ph)}/
                        </AppText>
                      </View>
                    ))}
                    {pendingMilestones.map((ms, idx) => (
                      <View key={`ms_${idx}`} style={styles.probeChip}>
                        <Ionicons name="sparkles-outline" size={12} color={colors.success} />
                        <AppText size={11} bold color={colors.success}>
                          Meta: {String(ms)}
                        </AppText>
                      </View>
                    ))}
                  </View>
                )}

                <View style={styles.actionsBar}>
                  <Pressable
                    style={[styles.actionBtn, styles.tutorNoteBtn]}
                    onPress={() => setShowTutorNoteModal(true)}
                  >
                    <Ionicons
                      name="add-circle-outline"
                      size={16}
                      color={colors.primaryDark}
                    />
                    <AppText size={13} bold color={colors.primaryDark}>
                      Notas del día
                    </AppText>
                  </Pressable>

                  {!(
                    Boolean(dashboardData?.has_clinical_data) ||
                    (dashboardData?.total_sessions_completed || 0) > 0
                  ) && (
                    <Pressable
                      style={[styles.actionBtn, styles.diagnosticBtn]}
                      onPress={handleStartDiagnostic}
                    >
                      <Ionicons
                        name="compass-outline"
                        size={16}
                        color={colors.primaryDark}
                      />
                      <AppText size={13} bold color={colors.primaryDark}>
                        Evaluación inicial
                      </AppText>
                    </Pressable>
                  )}
                </View>
              </AppCard>

              {isLoading ? (
                <ActivityIndicator color={colors.primary} size="large" />
              ) : (
                <>
                  <ClinicalReportCard
                    reportMarkdown={dashboardData?.latest_guardian_report}
                    patientName={selectedPatient.first_name || 'Tu hijo'}
                    hasSessions={Boolean(dashboardData?.has_clinical_data)}
                  />

                  {dashboardData?.clinical_alerts &&
                    dashboardData.clinical_alerts.length > 0 && (
                      <AppCard style={styles.alertCard}>
                        <AppText size={15} bold color={colors.warning}>
                          Notas importantes
                        </AppText>
                        {dashboardData.clinical_alerts.map((alert, idx) => (
                          <View key={idx} style={styles.alertItem}>
                            <AppText size={13} color={colors.text}>
                              • {alert}
                            </AppText>
                          </View>
                        ))}
                      </AppCard>
                    )}

                  {dashboardData?.home_recommendations &&
                    dashboardData.home_recommendations.length > 0 && (
                      <AppCard style={styles.recsCard}>
                        <AppText size={16} bold color={colors.text}>
                          Consejos para practicar en casa
                        </AppText>
                        <AppText size={12} color={colors.textMuted}>
                          Ideas sencillas para acompañar el Nivel{' '}
                          {dashboardData.current_level}
                        </AppText>
                        <View style={styles.recsList}>
                          {dashboardData.home_recommendations.map((rec, idx) => (
                            <View key={idx} style={styles.recItem}>
                              <View style={styles.recNumber}>
                                <AppText size={12} bold color={colors.primaryDark}>
                                  {idx + 1}
                                </AppText>
                              </View>
                              <AppText size={13} color={colors.text} style={styles.recText}>
                                {rec}
                              </AppText>
                            </View>
                          ))}
                        </View>
                      </AppCard>
                    )}

                  {dashboardData?.clinical_summary && (
                    <MetricsRadarCard
                      metrics={dashboardData.clinical_summary}
                      history={dashboardData.session_history}
                      hasData={Boolean(dashboardData.has_clinical_data)}
                    />
                  )}

                  {dashboardData?.session_history &&
                    dashboardData.session_history.length > 0 && (
                      <AppCard style={styles.historyCard}>
                        <AppText size={16} bold color={colors.text}>
                          Historial de actividades
                        </AppText>
                        <View style={styles.historyList}>
                          {dashboardData.session_history
                            .slice()
                            .reverse()
                            .map((s, idx) => (
                              <View key={s.session_id || idx} style={styles.historyItem}>
                                <View style={styles.historyDot} />
                                <View style={styles.historyDetails}>
                                  <AppText size={13} bold color={colors.text}>
                                    Actividad {s.date || 'Reciente'}
                                    {s.assigned_level ? ` · Nivel ${s.assigned_level}` : ''}
                                  </AppText>
                                  <AppText size={12} color={colors.textMuted}>
                                    Pronunciación: {s.ipf_score !== undefined ? `${s.ipf_score}%` : 'N/D'} |
                                    Comprensión: {s.icr_score !== undefined ? `${s.icr_score}%` : 'N/D'}
                                  </AppText>
                                </View>
                              </View>
                            ))}
                        </View>
                      </AppCard>
                    )}
                </>
              )}
            </>
          )}
        </ScrollView>

        {selectedPatient && (
          <TutorNoteModal
            visible={showTutorNoteModal}
            patientId={selectedPatient.patient_id}
            onClose={() => setShowTutorNoteModal(false)}
            onSuccess={() => {
              void loadPatients();
              void loadDashboard();
            }}
          />
        )}

        <PatientFormModal
          visible={showPatientModal}
          editingPatient={editingPatient}
          onClose={() => setShowPatientModal(false)}
          onCreate={async (data) => {
            const created = await createPatient(data);
            return created;
          }}
          onUpdate={async (id, data) => {
            const updated = await updatePatient(id, data);
            return updated;
          }}
        />

        <View pointerEvents="box-none" style={styles.floatingCtaContainer}>
          <KidsModeButton
            onPress={handleReturnToKidsMode}
            compact={isMobile}
            childName={selectedPatient?.first_name}
          />
        </View>

        <BottomBar mode="parents" activeRoute={ROUTES.PARENTS_HOME} />
      </SafeAreaView>
    </ParentalRouteGuard>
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
      padding: SPACING.lg,
      paddingBottom: 108,
      gap: SPACING.md,
      maxWidth: 720,
      width: '100%',
      alignSelf: 'center',
    },
    floatingCtaContainer: {
      position: 'absolute',
      bottom: 102,
      right: SPACING.lg,
      zIndex: 20,
    },
    header: {
      flexDirection: 'row',
      flexWrap: 'wrap',
      alignItems: 'center',
      justifyContent: 'space-between',
      paddingBottom: SPACING.xs,
      gap: SPACING.sm,
    },
    headerTitleBox: {
      flex: 1,
      minWidth: 180,
      gap: 2,
    },
    headerRight: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.sm,
      marginLeft: 'auto',
    },
    iconActionBtn: {
      width: 40,
      height: 40,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.surfaceAlt,
      borderWidth: 1,
      borderColor: colors.border,
      alignItems: 'center',
      justifyContent: 'center',
    },
    childrenSwitcher: {
      gap: SPACING.xs,
    },
    addChildBtn: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 4,
      paddingHorizontal: SPACING.md,
      paddingVertical: 7,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.surface,
      borderWidth: 1.5,
      borderStyle: 'dashed',
      borderColor: colors.primary,
    },
    childrenRow: {
      flexDirection: 'row',
      flexWrap: 'wrap',
      alignItems: 'center',
      gap: SPACING.xs,
    },
    childPill: {
      paddingHorizontal: SPACING.md,
      paddingVertical: 7,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.surfaceAlt,
      borderWidth: 1,
      borderColor: colors.border,
    },
    childPillActive: {
      backgroundColor: colors.primary,
      borderColor: colors.primaryDark,
    },
    emptyCard: {
      backgroundColor: colors.surface,
      borderRadius: RADIUS.lg,
      padding: SPACING.xl,
      alignItems: 'center',
      gap: SPACING.md,
      borderWidth: 1,
      borderColor: colors.borderLight,
    },
    primaryCtaBtn: {
      paddingHorizontal: SPACING.lg,
      paddingVertical: SPACING.sm,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.primary,
    },
    heroCard: {
      backgroundColor: colors.surface,
      borderRadius: RADIUS.lg,
      padding: SPACING.lg,
      gap: SPACING.md,
      borderWidth: 1,
      borderColor: colors.borderLight,
    },
    heroRow: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.md,
    },
    levelBadge: {
      paddingHorizontal: SPACING.md,
      paddingVertical: SPACING.sm,
      borderRadius: RADIUS.md,
      backgroundColor: colors.primaryLight,
    },
    heroText: {
      flex: 1,
      gap: 2,
    },
    nameEditRow: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 6,
    },
    editInlineBtn: {
      padding: 4,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.surfaceAlt,
    },
    metaPillsRow: {
      flexDirection: 'row',
      flexWrap: 'wrap',
      gap: 6,
      marginTop: 4,
    },
    metaPill: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 4,
      paddingHorizontal: 9,
      paddingVertical: 4,
      borderRadius: RADIUS.pill,
      borderWidth: 1,
    },
    metaPillNeutral: {
      backgroundColor: colors.surfaceAlt,
      borderColor: colors.borderLight,
    },
    metaPillStreak: {
      backgroundColor: colors.warningLight,
      borderColor: 'transparent',
    },
    metaPillSessions: {
      backgroundColor: colors.successLight,
      borderColor: 'transparent',
    },
    dosageBox: {
      gap: 5,
      padding: SPACING.sm,
      borderRadius: RADIUS.md,
      backgroundColor: colors.surfaceAlt,
    },
    dosageLabelRow: {
      flexDirection: 'row',
      justifyContent: 'space-between',
      alignItems: 'center',
    },
    dosageTrack: {
      height: 8,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.borderLight,
      overflow: 'hidden',
    },
    dosageFill: {
      height: '100%',
      borderRadius: RADIUS.pill,
    },
    clinicalBadgesRow: {
      flexDirection: 'row',
      flexWrap: 'wrap',
      gap: 6,
    },
    lagChip: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 4,
      paddingHorizontal: 8,
      paddingVertical: 3,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.warningLight,
    },
    probeChip: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 4,
      paddingHorizontal: 8,
      paddingVertical: 3,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.successLight,
    },
    actionsBar: {
      flexDirection: 'row',
      gap: SPACING.sm,
      flexWrap: 'wrap',
    },
    actionBtn: {
      flex: 1,
      minWidth: 135,
      flexDirection: 'row',
      gap: 6,
      paddingVertical: 10,
      paddingHorizontal: SPACING.md,
      borderRadius: RADIUS.md,
      alignItems: 'center',
      justifyContent: 'center',
      borderWidth: 1,
    },
    tutorNoteBtn: {
      borderColor: colors.border,
      backgroundColor: colors.primaryLight,
    },
    diagnosticBtn: {
      borderColor: colors.border,
      backgroundColor: colors.surfaceAlt,
    },
    historyCard: {
      backgroundColor: colors.surface,
      borderRadius: RADIUS.lg,
      padding: SPACING.lg,
      gap: SPACING.md,
      borderWidth: 1,
      borderColor: colors.borderLight,
    },
    historyList: {
      gap: SPACING.sm,
    },
    historyItem: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.sm,
      paddingVertical: 4,
    },
    historyDot: {
      width: 8,
      height: 8,
      borderRadius: 4,
      backgroundColor: colors.primary,
    },
    historyDetails: {
      flex: 1,
      gap: 2,
    },
    alertCard: {
      backgroundColor: colors.surface,
      borderRadius: RADIUS.lg,
      padding: SPACING.md,
      gap: SPACING.xs,
      borderLeftWidth: 4,
      borderLeftColor: colors.warning,
      borderWidth: 1,
      borderColor: colors.borderLight,
    },
    alertItem: {
      paddingVertical: 2,
    },
    recsCard: {
      backgroundColor: colors.surface,
      borderRadius: RADIUS.lg,
      padding: SPACING.lg,
      gap: SPACING.sm,
      borderWidth: 1,
      borderColor: colors.borderLight,
    },
    recsList: {
      gap: SPACING.sm,
      marginTop: SPACING.xs,
    },
    recItem: {
      flexDirection: 'row',
      alignItems: 'flex-start',
      gap: SPACING.sm,
    },
    recNumber: {
      width: 22,
      height: 22,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.primaryLight,
      alignItems: 'center',
      justifyContent: 'center',
      marginTop: 1,
    },
    recText: {
      flex: 1,
      lineHeight: 20,
    },
  });
