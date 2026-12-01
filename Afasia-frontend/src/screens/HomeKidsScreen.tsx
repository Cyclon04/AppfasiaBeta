import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect, useRouter } from 'expo-router';
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  BackHandler,
  Pressable,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  View,
} from 'react-native';

import { FloatingCharacter } from '../components/character/FloatingCharacter';
import { BottomBar } from '../components/layout/BottomBar';
import { ParentalGateModal } from '../components/modals/ParentalGateModal';
import { AppText } from '../components/ui/AppText';

import { useParentalLock } from '../contexts/ParentalLockContext';
import { usePatient } from '../contexts/PatientContext';
import { useResponsive } from '../hooks/useResponsive';
import { useTheme } from '../hooks/useTheme';
import { ROUTES } from '../navigation/routes';
import { dashboardService } from '../services/api/dashboardService';
import { SpeechTTSService } from '../services/audio/SpeechTTSService';
import {
  DEFAULT_GAMIFICATION_PROFILE,
  GamificationProfile,
  REWARD_CATALOG,
  computeStarBalance,
  getGamificationProfile,
} from '../services/gamification/GamificationStore';
import { OfflineSyncManager } from '../services/sync/OfflineSyncManager';
import { FONT_SIZE, RADIUS, SPACING } from '../styles/theme';

export default function HomeKidsScreen() {
  const { colors } = useTheme();
  const { isMobile, height } = useResponsive();
  const router = useRouter();
  const { selectedPatient } = usePatient();
  const { lockParentalZone } = useParentalLock();

  const [showParentalGate, setShowParentalGate] = useState(false);
  const [characterGreeted, setCharacterGreeted] = useState(false);
  const [streakDays, setStreakDays] = useState(0);
  const [backendCoins, setBackendCoins] = useState(0);
  const [gamification, setGamification] = useState<GamificationProfile>(
    DEFAULT_GAMIFICATION_PROFILE
  );
  const [dosageLimitSec, setDosageLimitSec] = useState(900);
  const [dosageRemainingSec, setDosageRemainingSec] = useState(900);

  // Lock adult routes on every focus and block hardware back into parent screens
  useFocusEffect(
    useCallback(() => {
      lockParentalZone();
      const sub = BackHandler.addEventListener('hardwareBackPress', () => true);
      return () => sub.remove();
    }, [lockParentalZone])
  );

  const patientId = selectedPatient?.patient_id || '';
  const levelNum = selectedPatient?.current_level || 1;

  const refreshKidsProgress = useCallback(async () => {
    setStreakDays(0);
    setBackendCoins(0);
    if (!patientId) {
      setGamification(DEFAULT_GAMIFICATION_PROFILE);
      const defaultLimit = OfflineSyncManager.getDailyDosageLimitForLevel(1);
      setDosageLimitSec(defaultLimit);
      setDosageRemainingSec(defaultLimit);
      return;
    }

    const localLimit = OfflineSyncManager.getDailyDosageLimitForLevel(levelNum);
    const [profile, localUsed] = await Promise.all([
      getGamificationProfile(patientId),
      OfflineSyncManager.getDailyDosageUsedSeconds(patientId),
    ]);
    setGamification(profile);
    setDosageLimitSec(localLimit);
    setDosageRemainingSec(Math.max(0, localLimit - localUsed));

    try {
      const dash = await dashboardService.getPatientDashboard(patientId);
      setStreakDays(dash.streak_days || 0);
      setBackendCoins(dash.coins_earned || 0);
      if (typeof dash.daily_dosage_limit_sec === 'number') {
        setDosageLimitSec(dash.daily_dosage_limit_sec);
      }
      if (typeof dash.daily_dosage_remaining_sec === 'number') {
        setDosageRemainingSec(dash.daily_dosage_remaining_sec);
      }
    } catch {
      // Offline mode: local dosage and local gamification remain active
    }
  }, [patientId, levelNum]);

  useEffect(() => {
    void refreshKidsProgress();
  }, [refreshKidsProgress]);

  const isCompact = height < 650;
  const characterSize = isCompact ? (isMobile ? 150 : 180) : isMobile ? 190 : 240;

  const childName = selectedPatient?.first_name || 'Amiguito';
  const childLevel = selectedPatient?.current_level
    ? `Nivel ${selectedPatient.current_level}`
    : 'Nivel 1';

  const { available: availableStars } = useMemo(
    () => computeStarBalance(backendCoins, gamification),
    [backendCoins, gamification]
  );

  const equippedItem = useMemo(
    () =>
      REWARD_CATALOG.find((item) => item.id === gamification.equippedAccessoryId) ||
      null,
    [gamification.equippedAccessoryId]
  );

  const isDosageExhausted = dosageRemainingSec <= 0;
  const remainingMinutes = Math.max(1, Math.ceil(dosageRemainingSec / 60));

  const styles = useMemo(
    () => makeStyles(colors, characterSize),
    [colors, characterSize]
  );

  const handleCharacterTap = () => {
    setCharacterGreeted(true);
    if (isDosageExhausted) {
      SpeechTTSService.speak(
        `¡Hola ${childName}! Hoy jugamos muchísimo. Ahora voy a descansar un poquito y mañana seguimos explorando.`
      );
    } else {
      SpeechTTSService.speak(
        `¡Hola ${childName}! ¡Estoy muy feliz de verte! ¡Vamos a jugar!`
      );
    }
  };

  const handleStartMission = () => {
    if (!selectedPatient) {
      setShowParentalGate(true);
      return;
    }
    if (isDosageExhausted) {
      SpeechTTSService.speak(
        'Nuestro amigo ya descansó por hoy. ¡Mira tus premios y nos vemos mañana!'
      );
      return;
    }
    router.push({
      pathname: ROUTES.SESSION_RUNNER,
      params: {
        patientId: selectedPatient.patient_id,
        ...(!selectedPatient.diagnostic_completed ? { mode: 'DIAGNOSTIC' } : {}),
      },
    });
  };

  return (
    <SafeAreaView style={styles.safeArea}>
      {/* Kids Top Bar */}
      <View style={styles.topNav}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Modo Padres"
          style={({ pressed }) => [
            styles.parentalBtn,
            pressed && styles.pressed,
          ]}
          onPress={() => setShowParentalGate(true)}
        >
          <Ionicons name="lock-closed" size={13} color={colors.textMuted} />
          <AppText size={12} bold color={colors.textMuted}>
            Familias
          </AppText>
        </Pressable>

        <View style={styles.statsCluster}>
          <View style={styles.statPill}>
            <Ionicons name="flame" size={16} color={colors.danger} />
            <AppText size={FONT_SIZE.sm} bold color={colors.text}>
              {streakDays} {streakDays === 1 ? 'día' : 'días'}
            </AppText>
          </View>

          <View style={styles.statPill}>
            <Ionicons name="star" size={16} color={colors.warning} />
            <AppText size={FONT_SIZE.sm} bold color={colors.text}>
              {availableStars}
            </AppText>
          </View>
        </View>
      </View>

      <ScrollView
        style={styles.scroll}
        contentContainerStyle={styles.content}
        showsVerticalScrollIndicator={false}
      >
        {/* Header Greeting */}
        <View style={styles.greetingHeader}>
          <AppText size={FONT_SIZE.xxl} bold color={colors.primaryDark}>
            ¡Hola, {childName}!
          </AppText>
          <AppText size={FONT_SIZE.sm} color={colors.textMuted}>
            {isDosageExhausted
              ? `${childLevel} • Tiempo saludable completado hoy`
              : `${childLevel} • ${remainingMinutes} min disponibles hoy`}
          </AppText>
        </View>

        {equippedItem && (
          <View style={styles.equippedPill}>
            <Ionicons name={equippedItem.icon} size={15} color={colors.primaryDark} />
            <AppText size={12} bold color={colors.primaryDark}>
              Equipado: {equippedItem.badgeLabel}
            </AppText>
          </View>
        )}

        {/* Interactive Avatar Stage */}
        <Pressable
          onPress={handleCharacterTap}
          style={styles.characterStage}
          accessibilityRole="button"
          accessibilityLabel="Tocar personaje para saludar"
        >
          <View
            style={[
              styles.sunnyBackdrop,
              isDosageExhausted && { backgroundColor: colors.warningLight },
            ]}
          />
          <FloatingCharacter
            expression={
              isDosageExhausted
                ? 'Static'
                : characterGreeted
                ? 'GoodAnswer'
                : 'Static'
            }
            size={characterSize}
            duration={isDosageExhausted ? 5200 : 3800}
            floatDistance={isDosageExhausted ? 4 : 8}
            scaleRange={1.02}
            isInteractive={false}
          />

          <View
            style={[
              styles.speechBubble,
              isDosageExhausted && { borderColor: colors.warning },
            ]}
          >
            <AppText size={14} bold color={colors.text} style={styles.bubbleText}>
              {!selectedPatient
                ? 'Pide a un adulto abrir Familias para crear tu perfil.'
                : isDosageExhausted
                ? 'Nuestro amigo tiene sueño por hoy. ¡Descansa y nos vemos mañana!'
                : characterGreeted
                ? '¡Yuju! ¡Vamos a aprender y ganar estrellas!'
                : '¡Tócame para saludarnos!'}
            </AppText>
          </View>
        </Pressable>

        {/* Primary Giant Play Button or AAP Dosage Rest Card */}
        {isDosageExhausted ? (
          <View style={styles.restCard}>
            <View style={styles.restIconBox}>
              <Ionicons name="moon" size={26} color={colors.warning} />
            </View>
            <View style={styles.playTextContainer}>
              <AppText size={FONT_SIZE.lg} bold color={colors.text}>
                ¡Misión diaria cumplida!
              </AppText>
              <AppText size={13} color={colors.textMuted}>
                Completaste tus {Math.round(dosageLimitSec / 60)} minutos recomendados de hoy. ¡Explora tus premios o descansa la voz!
              </AppText>
            </View>
          </View>
        ) : (
          <Pressable
            onPress={handleStartMission}
            style={({ pressed }) => [
              styles.playButtonCard,
              pressed && styles.playButtonPressed,
            ]}
            accessibilityRole="button"
            accessibilityLabel="Jugar Misión de Hoy"
          >
            <View style={styles.playButtonGlow} />
            <View style={styles.playIconContainer}>
              <Ionicons
                name={selectedPatient ? 'play' : 'person-add'}
                size={28}
                color={colors.textInverse}
                style={selectedPatient ? { marginLeft: 3 } : undefined}
              />
            </View>
            <View style={styles.playTextContainer}>
              <AppText size={FONT_SIZE.xl} bold color={colors.textInverse}>
                {selectedPatient ? '¡Jugar Misión de Hoy!' : 'Configurar Perfil'}
              </AppText>
              <AppText size={13} bold color={colors.textInverse} style={{ opacity: 0.9 }}>
                {selectedPatient
                  ? 'Descubre nuevas palabras y sonidos'
                  : 'Pide ayuda a un adulto para comenzar'}
              </AppText>
            </View>
          </Pressable>
        )}

        {/* Quick Kids Cards: Rewards & Achievements */}
        <View style={styles.cardsRow}>
          <Pressable
            style={({ pressed }) => [
              styles.kidCard,
              styles.rewardsCard,
              pressed && styles.pressed,
            ]}
            onPress={() => router.push(ROUTES.REWARDS)}
            accessibilityRole="button"
            accessibilityLabel="Ir a Tienda de Premios"
          >
            <View style={styles.kidCardIconBox}>
              <Ionicons name="gift" size={24} color={colors.secondaryDark} />
            </View>
            <View style={styles.kidCardText}>
              <AppText size={FONT_SIZE.md} bold color={colors.secondaryDark}>
                Premios
              </AppText>
              <AppText size={11} color={colors.textMuted}>
                {gamification.redeemedItemIds.length} desbloqueados
              </AppText>
            </View>
          </Pressable>

          <Pressable
            style={({ pressed }) => [
              styles.kidCard,
              styles.trophiesCard,
              pressed && styles.pressed,
            ]}
            onPress={() => router.push(ROUTES.ACHIEVEMENTS)}
            accessibilityRole="button"
            accessibilityLabel="Ir a Mis Logros"
          >
            <View style={styles.kidCardIconBox}>
              <Ionicons name="trophy" size={24} color={colors.warning} />
            </View>
            <View style={styles.kidCardText}>
              <AppText size={FONT_SIZE.md} bold color={colors.warning}>
                Logros
              </AppText>
              <AppText size={11} color={colors.textMuted}>
                Tus medallas
              </AppText>
            </View>
          </Pressable>
        </View>
      </ScrollView>

      <ParentalGateModal
        visible={showParentalGate}
        title="Zona de Familias y Terapeutas"
        onSuccess={() => {
          setShowParentalGate(false);
          router.replace(ROUTES.PARENTS_HOME);
        }}
        onCancel={() => setShowParentalGate(false)}
      />

      <BottomBar mode="kids" activeRoute={ROUTES.HOME} />
    </SafeAreaView>
  );
}

const makeStyles = (
  colors: ReturnType<typeof useTheme>['colors'],
  characterSize: number
) =>
  StyleSheet.create({
    safeArea: {
      flex: 1,
      backgroundColor: colors.background,
    },
    topNav: {
      flexDirection: 'row',
      alignItems: 'center',
      justifyContent: 'space-between',
      paddingHorizontal: SPACING.lg,
      paddingVertical: SPACING.sm,
    },
    parentalBtn: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 5,
      paddingHorizontal: SPACING.md,
      paddingVertical: 6,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.surfaceAlt,
      borderWidth: 1,
      borderColor: colors.border,
    },
    statsCluster: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.sm,
    },
    statPill: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 4,
      paddingHorizontal: SPACING.md,
      paddingVertical: 6,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.borderLight,
      shadowColor: colors.shadowColor,
      shadowOffset: { width: 0, height: 1 },
      shadowOpacity: 0.05,
      shadowRadius: 3,
      elevation: 1,
    },
    scroll: {
      flex: 1,
    },
    content: {
      flexGrow: 1,
      alignItems: 'center',
      paddingHorizontal: SPACING.lg,
      paddingVertical: SPACING.md,
      gap: SPACING.lg,
      maxWidth: 540,
      width: '100%',
      alignSelf: 'center',
    },
    greetingHeader: {
      alignItems: 'center',
      gap: 4,
    },
    equippedPill: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 6,
      paddingHorizontal: SPACING.md,
      paddingVertical: 5,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.primaryLight,
      borderWidth: 1,
      borderColor: colors.primary,
    },
    characterStage: {
      alignItems: 'center',
      justifyContent: 'center',
      width: '100%',
      marginVertical: SPACING.xs,
    },
    sunnyBackdrop: {
      position: 'absolute',
      width: characterSize + 24,
      height: characterSize + 24,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.primaryLight,
      opacity: 0.75,
    },
    speechBubble: {
      marginTop: SPACING.sm,
      paddingHorizontal: SPACING.lg,
      paddingVertical: SPACING.sm,
      backgroundColor: colors.surface,
      borderRadius: RADIUS.lg,
      borderWidth: 1.5,
      borderColor: colors.primary,
      shadowColor: colors.shadowColor,
      shadowOffset: { width: 0, height: 3 },
      shadowOpacity: 0.08,
      shadowRadius: 6,
      elevation: 2,
      maxWidth: '95%',
    },
    bubbleText: {
      textAlign: 'center',
    },
    playButtonCard: {
      width: '100%',
      flexDirection: 'row',
      alignItems: 'center',
      paddingHorizontal: SPACING.xl,
      paddingVertical: SPACING.lg,
      borderRadius: RADIUS.xl,
      backgroundColor: colors.primary,
      borderWidth: 2,
      borderColor: colors.primaryDark,
      shadowColor: colors.primaryDark,
      shadowOffset: { width: 0, height: 6 },
      shadowOpacity: 0.3,
      shadowRadius: 10,
      elevation: 5,
      gap: SPACING.md,
      overflow: 'hidden',
    },
    restCard: {
      width: '100%',
      flexDirection: 'row',
      alignItems: 'center',
      paddingHorizontal: SPACING.lg,
      paddingVertical: SPACING.lg,
      borderRadius: RADIUS.xl,
      backgroundColor: colors.surface,
      borderWidth: 2,
      borderColor: colors.warning,
      gap: SPACING.md,
    },
    restIconBox: {
      width: 52,
      height: 52,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.warningLight,
      alignItems: 'center',
      justifyContent: 'center',
    },
    playButtonGlow: {
      position: 'absolute',
      right: -20,
      top: -20,
      width: 120,
      height: 120,
      borderRadius: RADIUS.pill,
      backgroundColor: 'rgba(255, 255, 255, 0.15)',
    },
    playButtonPressed: {
      transform: [{ scale: 0.97 }],
      opacity: 0.95,
    },
    playIconContainer: {
      width: 56,
      height: 56,
      borderRadius: RADIUS.pill,
      backgroundColor: 'rgba(255, 255, 255, 0.22)',
      alignItems: 'center',
      justifyContent: 'center',
    },
    playTextContainer: {
      flex: 1,
      gap: 3,
    },
    cardsRow: {
      flexDirection: 'row',
      width: '100%',
      gap: SPACING.md,
    },
    kidCard: {
      flex: 1,
      flexDirection: 'row',
      alignItems: 'center',
      padding: SPACING.md,
      borderRadius: RADIUS.lg,
      backgroundColor: colors.surface,
      borderWidth: 1.5,
      borderColor: colors.borderLight,
      shadowColor: colors.shadowColor,
      shadowOffset: { width: 0, height: 2 },
      shadowOpacity: 0.06,
      shadowRadius: 4,
      elevation: 2,
      gap: SPACING.sm,
    },
    rewardsCard: {
      borderColor: colors.secondaryLight,
      backgroundColor: colors.surface,
    },
    trophiesCard: {
      borderColor: colors.warningLight,
      backgroundColor: colors.surface,
    },
    kidCardIconBox: {
      width: 44,
      height: 44,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.surfaceAlt,
      alignItems: 'center',
      justifyContent: 'center',
    },
    kidCardText: {
      flex: 1,
      gap: 2,
    },
    pressed: {
      transform: [{ scale: 0.96 }],
      opacity: 0.9,
    },
  });
