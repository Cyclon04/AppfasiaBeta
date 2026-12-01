import { Ionicons } from '@expo/vector-icons';
import AsyncStorage from '@react-native-async-storage/async-storage';

export const GAMIFICATION_STORAGE_PREFIX = '@appfasia:gamification:';

export interface GamificationProfile {
  bonusStars: number;
  redeemedItemIds: string[];
  equippedAccessoryId: string | null;
  completedSessionIds: string[];
}

export interface RewardCatalogItem {
  id: string;
  icon: keyof typeof Ionicons.glyphMap;
  title: string;
  badgeLabel: string;
  description: string;
  cost: number;
  accent: 'primary' | 'secondary' | 'warning' | 'success';
}

export const REWARD_CATALOG: RewardCatalogItem[] = [
  {
    id: 'palette_coral',
    icon: 'color-palette',
    title: 'Colores para tu avatar',
    badgeLabel: 'Paleta Coral',
    description: 'Un estilo cálido lleno de color para tus aventuras.',
    cost: 60,
    accent: 'secondary',
  },
  {
    id: 'explorer_hat',
    icon: 'compass',
    title: 'Insignia exploradora',
    badgeLabel: 'Explorador',
    description: 'Equipa a tu compañero para descubrir nuevas palabras.',
    cost: 100,
    accent: 'primary',
  },
  {
    id: 'star_sparkles',
    icon: 'sparkles',
    title: 'Brillo estelar',
    badgeLabel: 'Brillo Estelar',
    description: 'Un efecto luminoso especial para celebrar tus avances.',
    cost: 140,
    accent: 'warning',
  },
  {
    id: 'musical_cape',
    icon: 'musical-notes',
    title: 'Medalla de sonidos',
    badgeLabel: 'Maestro Sonoro',
    description: 'Para quienes practican sílabas, fonemas y oraciones.',
    cost: 180,
    accent: 'success',
  },
];

export const DEFAULT_GAMIFICATION_PROFILE: GamificationProfile = {
  bonusStars: 0,
  redeemedItemIds: [],
  equippedAccessoryId: null,
  completedSessionIds: [],
};

export async function getGamificationProfile(
  patientId: string
): Promise<GamificationProfile> {
  const key = `${GAMIFICATION_STORAGE_PREFIX}${patientId}`;
  try {
    const raw = await AsyncStorage.getItem(key);
    if (!raw) return { ...DEFAULT_GAMIFICATION_PROFILE };
    const parsed = JSON.parse(raw);
    return {
      bonusStars:
        typeof parsed.bonusStars === 'number' && Number.isFinite(parsed.bonusStars)
          ? parsed.bonusStars
          : 0,
      redeemedItemIds: Array.isArray(parsed.redeemedItemIds)
        ? parsed.redeemedItemIds
        : [],
      equippedAccessoryId:
        typeof parsed.equippedAccessoryId === 'string'
          ? parsed.equippedAccessoryId
          : null,
      completedSessionIds: Array.isArray(parsed.completedSessionIds)
        ? parsed.completedSessionIds
        : [],
    };
  } catch {
    return { ...DEFAULT_GAMIFICATION_PROFILE };
  }
}

export async function saveGamificationProfile(
  patientId: string,
  profile: GamificationProfile
): Promise<void> {
  const key = `${GAMIFICATION_STORAGE_PREFIX}${patientId}`;
  try {
    await AsyncStorage.setItem(key, JSON.stringify(profile));
  } catch {
    // Ignore storage error
  }
}

export async function awardSessionStarsOnce(
  patientId: string,
  sessionId: string,
  stars = 60
): Promise<GamificationProfile> {
  const profile = await getGamificationProfile(patientId);
  if (!profile.completedSessionIds.includes(sessionId)) {
    profile.completedSessionIds = [...profile.completedSessionIds, sessionId];
    profile.bonusStars += stars;
    await saveGamificationProfile(patientId, profile);
  }
  return profile;
}

export function computeStarBalance(
  dashboardCoinsEarned: number,
  profile: GamificationProfile
): { totalEarned: number; spent: number; available: number } {
  const safeBackendCoins =
    typeof dashboardCoinsEarned === 'number' && Number.isFinite(dashboardCoinsEarned)
      ? Math.max(0, dashboardCoinsEarned)
      : 0;
  // Combine backend session coins with local session awards without double counting
  const localAwards = Math.max(0, profile.bonusStars);
  const totalEarned = Math.max(safeBackendCoins, localAwards);
  const spent = profile.redeemedItemIds.reduce((acc, itemId) => {
    const item = REWARD_CATALOG.find((r) => r.id === itemId);
    return acc + (item ? item.cost : 0);
  }, 0);
  return {
    totalEarned,
    spent,
    available: Math.max(0, totalEarned - spent),
  };
}

export async function redeemRewardItem(
  patientId: string,
  itemId: string,
  dashboardCoinsEarned: number
): Promise<{
  success: boolean;
  profile: GamificationProfile;
  error?: string;
}> {
  const profile = await getGamificationProfile(patientId);
  const item = REWARD_CATALOG.find((r) => r.id === itemId);
  if (!item) {
    return { success: false, profile, error: 'Premio no encontrado.' };
  }
  if (profile.redeemedItemIds.includes(itemId)) {
    return { success: true, profile };
  }

  const { available } = computeStarBalance(dashboardCoinsEarned, profile);
  if (available < item.cost) {
    return {
      success: false,
      profile,
      error: `Te faltan ${item.cost - available} estrellas para desbloquear este premio.`,
    };
  }

  const updated: GamificationProfile = {
    ...profile,
    redeemedItemIds: [...profile.redeemedItemIds, itemId],
    equippedAccessoryId: itemId,
  };
  await saveGamificationProfile(patientId, updated);
  return { success: true, profile: updated };
}

export async function toggleEquipAccessory(
  patientId: string,
  itemId: string
): Promise<GamificationProfile> {
  const profile = await getGamificationProfile(patientId);
  if (!profile.redeemedItemIds.includes(itemId)) {
    return profile;
  }
  const updated: GamificationProfile = {
    ...profile,
    equippedAccessoryId: profile.equippedAccessoryId === itemId ? null : itemId,
  };
  await saveGamificationProfile(patientId, updated);
  return updated;
}
