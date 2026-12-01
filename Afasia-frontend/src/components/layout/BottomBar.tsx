import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { useEffect, useMemo, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import { usePatient } from '../../contexts/PatientContext';
import { useTheme } from '../../hooks/useTheme';
import { ROUTES } from '../../navigation/routes';
import { notificationService } from '../../services/api/notificationService';
import { FONT_SIZE, RADIUS, SPACING } from '../../styles/theme';
import { AppText } from '../ui/AppText';

interface Props {
  onNavigate?: (route: string) => void;
  activeRoute?: string;
  mode?: 'kids' | 'parents';
}

interface BottomItem {
  iconName: keyof typeof Ionicons.glyphMap;
  route: string;
  label: string;
  colorKey: 'primary' | 'secondary' | 'warning' | 'success' | 'info';
}

const KIDS_ITEMS: BottomItem[] = [
  {
    iconName: 'home',
    route: ROUTES.HOME,
    label: 'Inicio',
    colorKey: 'primary',
  },
  {
    iconName: 'game-controller',
    route: ROUTES.GAME,
    label: 'Jugar',
    colorKey: 'success',
  },
  {
    iconName: 'trophy',
    route: ROUTES.ACHIEVEMENTS,
    label: 'Logros',
    colorKey: 'warning',
  },
  {
    iconName: 'gift',
    route: ROUTES.REWARDS,
    label: 'Premios',
    colorKey: 'secondary',
  },
];

const PARENTS_ITEMS: BottomItem[] = [
  {
    iconName: 'home',
    route: ROUTES.PARENTS_HOME,
    label: 'Inicio',
    colorKey: 'primary',
  },
  {
    iconName: 'chatbubble-ellipses',
    route: ROUTES.CHATBOT,
    label: 'Chatbot',
    colorKey: 'info',
  },
  {
    iconName: 'notifications',
    route: ROUTES.NOTIFICATIONS,
    label: 'Avisos',
    colorKey: 'primary',
  },
  {
    iconName: 'person',
    route: ROUTES.PROFILE,
    label: 'Perfil',
    colorKey: 'secondary',
  },
];

export const BottomBar = ({
  onNavigate,
  activeRoute,
  mode = 'kids',
}: Props) => {
  const { colors } = useTheme();
  const router = useRouter();
  const { selectedPatient } = usePatient();
  const styles = useMemo(() => makeStyles(colors), [colors]);
  const [unreadNotifications, setUnreadNotifications] = useState(0);

  useEffect(() => {
    let mounted = true;
    if (mode !== 'parents' || !selectedPatient?.patient_id) {
      setUnreadNotifications(0);
      return;
    }
    notificationService
      .list(selectedPatient.patient_id)
      .then((res) => {
        if (mounted) setUnreadNotifications(res.unread_count || 0);
      })
      .catch(() => {
        if (mounted) setUnreadNotifications(0);
      });
    return () => {
      mounted = false;
    };
  }, [mode, selectedPatient?.patient_id, activeRoute]);

  const items = mode === 'parents' ? PARENTS_ITEMS : KIDS_ITEMS;

  const handlePress = (route: string) => {
    if (onNavigate) return onNavigate(route);
    router.push(route as never);
  };

  return (
    <View style={styles.container}>
      {items.map((item) => {
        const isActive = activeRoute === item.route;
        const accent = colors[item.colorKey];
        const accentSoft = accent + '30';
        const accentFaint = accent + '15';

        return (
          <Pressable
            key={item.route}
            onPress={() => handlePress(item.route)}
            style={({ pressed }) => [
              styles.iconButton,
              pressed && styles.iconButtonPressed,
            ]}
            accessibilityRole="button"
            accessibilityLabel={item.label}
            android_ripple={{
              color: accentSoft,
              borderless: true,
              radius: 28,
            }}
          >
            <View
              style={[
                styles.iconCircle,
                {
                  backgroundColor: isActive ? accentSoft : accentFaint,
                  borderColor: isActive ? accent : 'transparent',
                },
              ]}
            >
              <Ionicons
                name={item.iconName}
                size={22}
                color={isActive ? accent : colors.text}
              />
              {item.route === ROUTES.NOTIFICATIONS && unreadNotifications > 0 && (
                <View
                  style={{
                    position: 'absolute',
                    top: -2,
                    right: -2,
                    minWidth: 16,
                    height: 16,
                    borderRadius: 8,
                    backgroundColor: colors.danger,
                    alignItems: 'center',
                    justifyContent: 'center',
                    paddingHorizontal: 3,
                  }}
                >
                  <AppText size={9} bold color={colors.textInverse}>
                    {unreadNotifications > 9 ? '9+' : String(unreadNotifications)}
                  </AppText>
                </View>
              )}
            </View>

            {isActive && (
              <View
                style={[styles.activeDot, { backgroundColor: accent }]}
              />
            )}
            <AppText
              size={FONT_SIZE.xs}
              bold={isActive}
              color={isActive ? colors.primaryDark : colors.textMuted}
              style={styles.label}
            >
              {item.label}
            </AppText>
          </Pressable>
        );
      })}
    </View>
  );
};

const makeStyles = (colors: ReturnType<typeof useTheme>['colors']) =>
  StyleSheet.create({
    container: {
      flexDirection: 'row',
      justifyContent: 'space-around',
      alignItems: 'center',
      paddingTop: SPACING.sm,
      paddingBottom: SPACING.md,
      paddingHorizontal: SPACING.lg,
      borderTopWidth: 1,
      borderTopColor: colors.borderLight,
      backgroundColor: colors.surface,
    },

    iconButton: {
      alignItems: 'center',
      justifyContent: 'center',
      minWidth: 62,
      paddingVertical: 4,
      borderRadius: RADIUS.pill,
    },
    iconButtonPressed: {
      transform: [{ scale: 0.92 }],
    },

    iconCircle: {
      width: 40,
      height: 40,
      borderRadius: RADIUS.pill,
      justifyContent: 'center',
      alignItems: 'center',
      borderWidth: 1.5,
    },

    icon: {
      width: 22,
      height: 22,
    },

    activeDot: {
      position: 'absolute',
      top: 1,
      right: 2,
      width: 7,
      height: 7,
      borderRadius: 4,
      borderWidth: 1,
      borderColor: colors.surface,
    },

    label: {
      marginTop: 3,
    },
  });