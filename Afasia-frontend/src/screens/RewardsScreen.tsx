import { Ionicons } from '@expo/vector-icons';
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { FeatureScreen } from '../components/layout/FeatureScreen';
import { AppCard } from '../components/ui/AppCard';
import { AppText } from '../components/ui/AppText';
import { usePatient } from '../contexts/PatientContext';
import { useTheme } from '../hooks/useTheme';
import { ROUTES } from '../navigation/routes';
import { dashboardService } from '../services/api/dashboardService';
import { SpeechTTSService } from '../services/audio/SpeechTTSService';
import {
  DEFAULT_GAMIFICATION_PROFILE,
  GamificationProfile,
  REWARD_CATALOG,
  RewardCatalogItem,
  computeStarBalance,
  getGamificationProfile,
  redeemRewardItem,
  toggleEquipAccessory,
} from '../services/gamification/GamificationStore';
import { FONT_SIZE, RADIUS, SPACING } from '../styles/theme';

export default function RewardsScreen() {
  const { colors } = useTheme();
  const { selectedPatient } = usePatient();
  const styles = useMemo(() => makeStyles(colors), [colors]);

  const patientId = selectedPatient?.patient_id || 'PAT_LOCAL_001';
  const [backendCoins, setBackendCoins] = useState(0);
  const [profile, setProfile] = useState<GamificationProfile>(
    DEFAULT_GAMIFICATION_PROFILE
  );
  const [feedbackMsg, setFeedbackMsg] = useState<string | null>(null);

  const loadRewardsState = useCallback(async () => {
    setBackendCoins(0);
    setFeedbackMsg(null);
    if (!selectedPatient?.patient_id) {
      setProfile(DEFAULT_GAMIFICATION_PROFILE);
      return;
    }
    const localProfile = await getGamificationProfile(selectedPatient.patient_id);
    setProfile(localProfile);
    try {
      const dash = await dashboardService.getPatientDashboard(
        selectedPatient.patient_id
      );
      setBackendCoins(dash.coins_earned || 0);
    } catch {
      // Offline fallback keeps local stars active
    }
  }, [selectedPatient?.patient_id]);

  useEffect(() => {
    void loadRewardsState();
  }, [loadRewardsState]);

  const { available: availableStars, totalEarned } = useMemo(
    () => computeStarBalance(backendCoins, profile),
    [backendCoins, profile]
  );

  const handleItemAction = async (item: RewardCatalogItem) => {
    const isUnlocked = profile.redeemedItemIds.includes(item.id);
    if (isUnlocked) {
      const updated = await toggleEquipAccessory(patientId, item.id);
      setProfile(updated);
      const equippedNow = updated.equippedAccessoryId === item.id;
      setFeedbackMsg(
        equippedNow
          ? `¡Equipaste ${item.title} en tu compañero!`
          : `Guardaste ${item.title} en tu mochila.`
      );
      return;
    }

    const result = await redeemRewardItem(patientId, item.id, backendCoins);
    setProfile(result.profile);
    if (result.success) {
      setFeedbackMsg(`¡Felicidades! Desbloqueaste y equipaste: ${item.title}.`);
      SpeechTTSService.speak(`¡Qué genial! Desbloqueaste ${item.title}.`);
    } else if (result.error) {
      setFeedbackMsg(result.error);
    }
  };

  return (
    <FeatureScreen
      title="Tienda de premios"
      subtitle="Canjea tus estrellas por accesorios para tu compañero."
      activeRoute={ROUTES.REWARDS}
    >
      <AppCard style={styles.balance}>
        <AppText size={FONT_SIZE.lg} bold color={colors.text}>
          Tus estrellas disponibles
        </AppText>
        <View style={styles.balanceValue}>
          <Ionicons name="star" size={30} color={colors.warning} />
          <AppText size={FONT_SIZE.xxl} bold color={colors.primaryDark}>
            {availableStars}
          </AppText>
        </View>
        <AppText size={FONT_SIZE.xs} color={colors.textMuted}>
          Total ganado: {totalEarned} estrellas • Completando misiones ganas +60 estrellas
        </AppText>
      </AppCard>

      {feedbackMsg && (
        <View style={styles.feedbackBanner}>
          <Ionicons name="sparkles" size={18} color={colors.primaryDark} />
          <AppText size={FONT_SIZE.sm} bold color={colors.text} style={{ flex: 1 }}>
            {feedbackMsg}
          </AppText>
        </View>
      )}

      <View style={styles.list}>
        {REWARD_CATALOG.map((item) => {
          const isUnlocked = profile.redeemedItemIds.includes(item.id);
          const isEquipped = profile.equippedAccessoryId === item.id;
          const canAfford = availableStars >= item.cost;
          const accentColor = colors[item.accent];
          const accentBg = {
            primary: colors.primaryLight,
            secondary: colors.secondaryLight,
            warning: colors.warningLight,
            success: colors.successLight,
          }[item.accent];

          return (
            <AppCard
              key={item.id}
              style={[
                styles.rewardCard,
                isEquipped && { borderColor: colors.primary, borderWidth: 2 },
              ]}
            >
              <View style={[styles.iconWrap, { backgroundColor: accentBg }]}>
                <Ionicons name={item.icon} size={26} color={accentColor} />
              </View>

              <View style={styles.copy}>
                <AppText size={FONT_SIZE.md} bold color={colors.text}>
                  {item.title}
                </AppText>
                <AppText size={FONT_SIZE.sm} color={colors.textMuted}>
                  {item.description}
                </AppText>
                <View style={styles.costRow}>
                  <Ionicons
                    name={isUnlocked ? 'checkmark-circle' : 'star'}
                    size={14}
                    color={isUnlocked ? colors.success : colors.warning}
                  />
                  <AppText
                    size={FONT_SIZE.xs}
                    bold
                    color={isUnlocked ? colors.success : accentColor}
                  >
                    {isUnlocked ? 'Desbloqueado' : `${item.cost} estrellas`}
                  </AppText>
                </View>
              </View>

              <Pressable
                onPress={() => handleItemAction(item)}
                style={({ pressed }) => [
                  styles.actionBtn,
                  isEquipped
                    ? styles.equippedBtn
                    : isUnlocked
                    ? styles.equipBtn
                    : canAfford
                    ? styles.redeemBtn
                    : styles.lockedBtn,
                  pressed && styles.pressed,
                ]}
                accessibilityRole="button"
                accessibilityLabel={`${isUnlocked ? 'Equipar' : 'Canjear'} ${item.title}`}
              >
                <AppText
                  size={12}
                  bold
                  color={
                    isEquipped || (!isUnlocked && canAfford)
                      ? colors.textInverse
                      : colors.primaryDark
                  }
                >
                  {isEquipped ? 'Equipado' : isUnlocked ? 'Equipar' : 'Canjear'}
                </AppText>
              </Pressable>
            </AppCard>
          );
        })}
      </View>
    </FeatureScreen>
  );
}

const makeStyles = (colors: ReturnType<typeof useTheme>['colors']) =>
  StyleSheet.create({
    balance: {
      alignItems: 'center',
      gap: SPACING.xs,
      borderRadius: RADIUS.lg,
      backgroundColor: colors.surface,
      padding: SPACING.lg,
    },
    balanceValue: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.sm,
    },
    feedbackBanner: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.sm,
      padding: SPACING.md,
      borderRadius: RADIUS.md,
      backgroundColor: colors.primaryLight,
      borderWidth: 1,
      borderColor: colors.primary,
    },
    list: {
      gap: SPACING.sm,
    },
    rewardCard: {
      flexDirection: 'row',
      alignItems: 'center',
      borderRadius: RADIUS.lg,
      padding: SPACING.md,
      gap: SPACING.md,
    },
    iconWrap: {
      width: 52,
      height: 52,
      borderRadius: 18,
      alignItems: 'center',
      justifyContent: 'center',
    },
    copy: {
      flex: 1,
      gap: 3,
    },
    costRow: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 4,
      marginTop: 2,
    },
    actionBtn: {
      paddingHorizontal: SPACING.md,
      paddingVertical: 10,
      borderRadius: RADIUS.pill,
      minWidth: 84,
      alignItems: 'center',
      justifyContent: 'center',
    },
    redeemBtn: {
      backgroundColor: colors.primary,
    },
    equipBtn: {
      backgroundColor: colors.primaryLight,
      borderWidth: 1,
      borderColor: colors.primary,
    },
    equippedBtn: {
      backgroundColor: colors.success,
    },
    lockedBtn: {
      backgroundColor: colors.surfaceAlt,
      borderWidth: 1,
      borderColor: colors.border,
    },
    pressed: {
      transform: [{ scale: 0.95 }],
      opacity: 0.9,
    },
  });
