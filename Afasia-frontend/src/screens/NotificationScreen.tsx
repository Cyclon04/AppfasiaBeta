import { Ionicons } from '@expo/vector-icons';
import AsyncStorage from '@react-native-async-storage/async-storage';
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  Pressable,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  View,
} from 'react-native';

import { BottomBar } from '../components/layout/BottomBar';
import { NotificationsHeader } from '../components/layout/NotificationsHeader';
import { AppText } from '../components/ui/AppText';
import { NotificationItem } from '../components/ui/NotificationItem';
import { ParentalRouteGuard } from '../contexts/ParentalLockContext';
import { usePatient } from '../contexts/PatientContext';
import { useTheme } from '../hooks/useTheme';
import { ROUTES } from '../navigation/routes';
import { dashboardService } from '../services/api/dashboardService';
import {
  GuardianNotificationItem,
  notificationService,
} from '../services/api/notificationService';
import { OfflineSyncManager } from '../services/sync/OfflineSyncManager';
import { PatientDashboardResponse } from '../types/dashboard';
import { FONT_SIZE, SPACING } from '../styles/theme';

export const NOTIFICATIONS_MUTED_KEY = '@appfasia:notifications_muted';
const GENERIC_AVATAR = require('../assets/images/avatar_generico.png');

interface AlertRow {
  id: string;
  message: string;
  unread: boolean;
}

export default function NotificationsScreen() {
  const { colors } = useTheme();
  const { selectedPatient } = usePatient();
  const styles = useMemo(() => makeStyles(colors), [colors]);

  const [isMuted, setIsMuted] = useState(false);
  const [loading, setLoading] = useState(false);
  const [dashboard, setDashboard] = useState<PatientDashboardResponse | null>(null);
  const [persistedAlerts, setPersistedAlerts] = useState<GuardianNotificationItem[]>([]);
  const [pendingSyncCount, setPendingSyncCount] = useState(0);

  const loadNotifications = useCallback(async () => {
    setLoading(true);
    setDashboard(null);
    setPersistedAlerts([]);
    try {
      const [mutedRaw, pendingTelemetry, pendingNotes] = await Promise.all([
        AsyncStorage.getItem(NOTIFICATIONS_MUTED_KEY),
        OfflineSyncManager.getPendingOutbox(),
        OfflineSyncManager.getPendingTutorNotes(),
      ]);
      setIsMuted(mutedRaw === 'true');
      const pid = selectedPatient?.patient_id;
      const patientTelemetryCount = pid
        ? pendingTelemetry.filter((t) => t.patient_id === pid).length
        : 0;
      const patientNotesCount = pid
        ? pendingNotes.filter((n) => n.patientId === pid).length
        : 0;
      setPendingSyncCount(patientTelemetryCount + patientNotesCount);

      if (pid) {
        const [dashRes, notifRes] = await Promise.allSettled([
          dashboardService.getPatientDashboard(pid),
          notificationService.list(pid),
        ]);
        if (dashRes.status === 'fulfilled') {
          setDashboard(dashRes.value);
        }
        if (notifRes.status === 'fulfilled') {
          setPersistedAlerts(notifRes.value.items || []);
        }
      }
    } catch {
      // Offline mode keeps local queue indicators visible
    } finally {
      setLoading(false);
    }
  }, [selectedPatient?.patient_id]);

  useEffect(() => {
    void loadNotifications();
  }, [loadNotifications]);

  const handleToggleMute = async (nextMuted: boolean) => {
    setIsMuted(nextMuted);
    try {
      await AsyncStorage.setItem(
        NOTIFICATIONS_MUTED_KEY,
        nextMuted ? 'true' : 'false'
      );
    } catch {
      // Ignore storage error
    }
  };

  const { activeAlerts, pastActivity } = useMemo(() => {
    const active: AlertRow[] = [];
    const past: AlertRow[] = [];
    const childName = selectedPatient?.first_name || 'Tu paciente';

    if (pendingSyncCount > 0) {
      active.push({
        id: 'offline-sync',
        message: `Hay ${pendingSyncCount} registro(s) guardados sin conexión pendientes de sincronizar con el servidor clínico.`,
        unread: true,
      });
    }

    if (!selectedPatient) {
      active.push({
        id: 'no-patient',
        message: 'Aún no hay un paciente registrado. Crea un perfil pediátrico desde el Panel Familiar.',
        unread: true,
      });
      return { activeAlerts: active, pastActivity: past };
    }

    if (persistedAlerts.length > 0) {
      persistedAlerts.forEach((n) => {
        active.push({
          id: n.notification_id,
          message: `${n.title}: ${n.message}`,
          unread: !n.is_read,
        });
      });
    } else if (dashboard) {
      (dashboard.clinical_alerts || []).forEach((alertText, idx) => {
        active.push({
          id: `clinical-alert-${idx}`,
          message: alertText,
          unread: true,
        });
      });

      if (dashboard.active_lag_tickets && dashboard.active_lag_tickets.length > 0) {
        active.push({
          id: 'lag-tickets',
          message: `${childName} tiene refuerzo articulatorio focalizado activo en fonema(s): ${dashboard.active_lag_tickets.join(', ')}.`,
          unread: true,
        });
      }

      if (dashboard.pending_milestones && dashboard.pending_milestones.length > 0) {
        active.push({
          id: 'pending-milestones',
          message: `Hitos observados en casa listos para sondearse en la próxima sesión: ${dashboard.pending_milestones.join(', ')}.`,
          unread: true,
        });
      }

      if ((dashboard.daily_dosage_remaining_sec ?? 900) <= 0) {
        active.push({
          id: 'dosage-complete',
          message: `${childName} completó su dosificación diaria saludable recomendada por la AAP.`,
          unread: false,
        });
      } else if ((dashboard.total_sessions_completed || 0) === 0) {
        active.push({
          id: 'first-session-invite',
          message: `${childName} (Nivel ${dashboard.current_level}) está listo para iniciar su evaluación diagnóstica o primera sesión.`,
          unread: true,
        });
      }

      (dashboard.session_history || [])
        .slice(-5)
        .reverse()
        .forEach((s) => {
          past.push({
            id: `hist-${s.session_id}`,
            message: `${childName} completó sesión (${s.date || 'Reciente'}) • Claridad vocal IPF ${s.ipf_score ?? 0}% • Comprensión ICR ${s.icr_score ?? 0}%.`,
            unread: false,
          });
        });
    } else {
      active.push({
        id: 'patient-ready',
        message: `Perfil activo: ${childName} (Nivel ${selectedPatient.current_level}). Conecta con el servidor CRE para actualizar alertas clínicas.`,
        unread: false,
      });
    }

    return { activeAlerts: active, pastActivity: past };
  }, [selectedPatient, dashboard, pendingSyncCount]);

  const unreadCount = isMuted
    ? 0
    : activeAlerts.filter((item) => item.unread).length;

  return (
    <ParentalRouteGuard title="Avisos Clínicos para Familias">
      <SafeAreaView style={styles.safeArea}>
        <ScrollView
          contentContainerStyle={styles.content}
          showsVerticalScrollIndicator={false}
        >
          <NotificationsHeader
            total={unreadCount}
            muted={isMuted}
            onBellPress={handleToggleMute}
          />
          {selectedPatient?.patient_id && persistedAlerts.some((a) => !a.is_read) && (
            <Pressable
              onPress={async () => {
                const pid = selectedPatient.patient_id;
                setPersistedAlerts((prev) => prev.map((a) => ({ ...a, is_read: true })));
                await notificationService.markAllRead(pid).catch(() => undefined);
              }}
              style={{ alignSelf: 'flex-end', marginBottom: SPACING.xs }}
            >
              <AppText size={FONT_SIZE.xs} bold color={colors.primaryDark}>
                Marcar todo como leído
              </AppText>
            </Pressable>
          )}

          {loading ? (
            <View style={styles.loadingWrap}>
              <ActivityIndicator size="small" color={colors.primary} />
              <AppText size={FONT_SIZE.sm} color={colors.textMuted}>
                Actualizando avisos clínicos...
              </AppText>
            </View>
          ) : activeAlerts.length === 0 ? (
            <View style={styles.notificationGroup}>
              <NotificationItem
                avatar={GENERIC_AVATAR}
                message="Todo al día. No hay alertas clínicas pendientes en este momento."
                unread={false}
              />
            </View>
          ) : (
            <View style={styles.notificationGroup}>
              {activeAlerts.map((item, index) => (
                <View key={item.id}>
                  <NotificationItem
                    avatar={GENERIC_AVATAR}
                    message={item.message}
                    unread={!isMuted && item.unread}
                  />
                  {index < activeAlerts.length - 1 && (
                    <View style={styles.rowDivider} />
                  )}
                </View>
              ))}
            </View>
          )}

          <AppText
            size={FONT_SIZE.lg}
            bold
            color={colors.text}
            style={styles.sectionTitle}
          >
            Historial reciente de sesiones
          </AppText>

          <View style={styles.notificationGroup}>
            {pastActivity.length === 0 ? (
              <NotificationItem
                avatar={GENERIC_AVATAR}
                message="Aún no se registran sesiones finalizadas para este paciente."
                unread={false}
              />
            ) : (
              pastActivity.map((item, index) => (
                <View key={item.id}>
                  <NotificationItem
                    avatar={GENERIC_AVATAR}
                    message={item.message}
                    unread={false}
                  />
                  {index < pastActivity.length - 1 && (
                    <View style={styles.rowDivider} />
                  )}
                </View>
              ))
            )}
          </View>
        </ScrollView>
        <BottomBar mode="parents" activeRoute={ROUTES.NOTIFICATIONS} />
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
      paddingHorizontal: SPACING.lg,
      paddingTop: SPACING.xl,
      paddingBottom: SPACING.xxl,
      maxWidth: 760,
      width: '100%',
      alignSelf: 'center',
    },
    loadingWrap: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.sm,
      paddingVertical: SPACING.md,
    },
    sectionTitle: {
      marginTop: SPACING.xxl,
      marginBottom: SPACING.lg,
    },
    notificationGroup: {
      paddingHorizontal: SPACING.xs,
      paddingVertical: SPACING.xs,
      borderRadius: 24,
      borderWidth: 1,
      borderColor: colors.border,
      backgroundColor: colors.surface,
      shadowColor: colors.shadowColor,
      shadowOffset: { width: 0, height: 4 },
      shadowOpacity: 0.05,
      shadowRadius: 10,
      elevation: 2,
    },
    rowDivider: {
      height: 1,
      backgroundColor: colors.borderLight,
      marginHorizontal: SPACING.sm,
    },
  });
