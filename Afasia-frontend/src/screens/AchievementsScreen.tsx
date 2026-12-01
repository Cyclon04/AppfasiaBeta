import { Ionicons } from '@expo/vector-icons';
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { FeatureScreen } from '../components/layout/FeatureScreen';
import { AppCard } from '../components/ui/AppCard';
import { AppText } from '../components/ui/AppText';
import { FeatureCard } from '../components/ui/FeatureCard';
import { usePatient } from '../contexts/PatientContext';
import { useTheme } from '../hooks/useTheme';
import { ROUTES } from '../navigation/routes';
import { dashboardService } from '../services/api/dashboardService';
import {
  DEFAULT_GAMIFICATION_PROFILE,
  GamificationProfile,
  getGamificationProfile,
} from '../services/gamification/GamificationStore';
import { FONT_SIZE, RADIUS, SPACING } from '../styles/theme';

export default function AchievementsScreen() {
  const { colors } = useTheme();
  const { selectedPatient } = usePatient();
  const styles = useMemo(() => makeStyles(colors), [colors]);

  const patientId = selectedPatient?.patient_id || 'PAT_LOCAL_001';
  const currentLevel = selectedPatient?.current_level || 1;

  const [totalSessions, setTotalSessions] = useState(0);
  const [streakDays, setStreakDays] = useState(0);
  const [ipfAvg, setIpfAvg] = useState(0);
  const [icrAvg, setIcrAvg] = useState(0);
  const [gamification, setGamification] = useState<GamificationProfile>(
    DEFAULT_GAMIFICATION_PROFILE
  );

  const loadAchievementMetrics = useCallback(async () => {
    setTotalSessions(0);
    setStreakDays(0);
    setIpfAvg(0);
    setIcrAvg(0);

    if (!selectedPatient?.patient_id) {
      setGamification(DEFAULT_GAMIFICATION_PROFILE);
      return;
    }

    const profile = await getGamificationProfile(selectedPatient.patient_id);
    setGamification(profile);

    try {
      const dash = await dashboardService.getPatientDashboard(
        selectedPatient.patient_id
      );
      setTotalSessions(
        Math.max(
          dash.total_sessions_completed || 0,
          profile.completedSessionIds.length
        )
      );
      setStreakDays(dash.streak_days || 0);
      setIpfAvg(dash.clinical_summary.ipf_avg || 0);
      setIcrAvg(dash.clinical_summary.icr_avg || 0);
      return;
    } catch {
      // Offline fallback uses local completed sessions
    }
    setTotalSessions(profile.completedSessionIds.length);
  }, [selectedPatient?.patient_id]);

  useEffect(() => {
    void loadAchievementMetrics();
  }, [loadAchievementMetrics]);

  const achievements = useMemo(() => {
    const redeemedCount = gamification.redeemedItemIds.length;
    return [
      {
        icon: 'ribbon',
        title: 'Primera gran aventura',
        description: 'Completa tu primera misión terapéutica.',
        unlocked: totalSessions >= 1,
        detail:
          totalSessions >= 1
            ? '¡Desbloqueado!'
            : `${totalSessions} de 1 misión completada`,
        accent: 'warning' as const,
      },
      {
        icon: 'flame',
        title: 'Racha constante',
        description: 'Practica 3 días seguidos con tu compañero.',
        unlocked: streakDays >= 3,
        detail:
          streakDays >= 3
            ? `¡Desbloqueado (${streakDays} días)!`
            : `${Math.min(streakDays, 3)} de 3 días`,
        accent: 'secondary' as const,
      },
      {
        icon: 'mic',
        title: 'Voz valiente',
        description: 'Alcanza claridad vocal o comprensión destacada en sesión.',
        unlocked: ipfAvg >= 70 || icrAvg >= 80 || totalSessions >= 3,
        detail:
          ipfAvg >= 70 || icrAvg >= 80 || totalSessions >= 3
            ? '¡Desbloqueado!'
            : `${Math.min(totalSessions, 3)} de 3 sesiones expresivas`,
        accent: 'primary' as const,
      },
      {
        icon: 'trending-up',
        title: 'Explorador de niveles',
        description: 'Avanza al Nivel 2 o superior en tu escalera lingüística.',
        unlocked: currentLevel >= 2,
        detail:
          currentLevel >= 2
            ? `¡Nivel ${currentLevel} alcanzado!`
            : `Nivel actual: ${currentLevel} de 2`,
        accent: 'success' as const,
      },
      {
        icon: 'gift',
        title: 'Coleccionista estelar',
        description: 'Canjea tu primer accesorio en la tienda de premios.',
        unlocked: redeemedCount >= 1,
        detail:
          redeemedCount >= 1
            ? `¡${redeemedCount} premio(s) en tu colección!`
            : '0 de 1 premio canjeado',
        accent: 'secondary' as const,
      },
    ];
  }, [totalSessions, streakDays, ipfAvg, icrAvg, currentLevel, gamification.redeemedItemIds.length]);

  const unlockedCount = achievements.filter((a) => a.unlocked).length;

  return (
    <FeatureScreen
      title="Mis logros"
      subtitle="Cada paso que das merece celebrarse."
      activeRoute={ROUTES.ACHIEVEMENTS}
    >
      <AppCard style={styles.summary}>
        <View style={styles.trophyBadge}>
          <Ionicons name="trophy" size={28} color={colors.primaryDark} />
          <AppText size={FONT_SIZE.xxl} bold color={colors.primaryDark}>
            {unlockedCount}
          </AppText>
        </View>
        <View style={styles.summaryCopy}>
          <AppText size={FONT_SIZE.md} bold color={colors.text}>
            {unlockedCount === 1
              ? '1 insignia conseguida'
              : `${unlockedCount} insignias conseguidas`}
          </AppText>
          <AppText size={FONT_SIZE.sm} color={colors.textMuted}>
            De {achievements.length} medallas posibles • Nivel {currentLevel}
          </AppText>
        </View>
      </AppCard>

      <View style={styles.list}>
        {achievements.map((achievement) => (
          <View
            key={achievement.title}
            style={!achievement.unlocked ? styles.lockedOpacity : undefined}
          >
            <FeatureCard
              icon={achievement.unlocked ? achievement.icon : 'lock-closed-outline'}
              title={achievement.title}
              description={achievement.description}
              detail={achievement.detail}
              accent={achievement.accent}
            />
          </View>
        ))}
      </View>
    </FeatureScreen>
  );
}

const makeStyles = (colors: ReturnType<typeof useTheme>['colors']) =>
  StyleSheet.create({
    summary: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.md,
      backgroundColor: colors.primaryLight,
      borderColor: colors.primary,
      borderRadius: RADIUS.lg,
      padding: SPACING.lg,
    },
    trophyBadge: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.xs,
    },
    summaryCopy: {
      flex: 1,
      gap: 4,
    },
    list: {
      gap: SPACING.sm,
    },
    lockedOpacity: {
      opacity: 0.78,
    },
  });
