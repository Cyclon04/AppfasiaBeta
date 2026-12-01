import { Ionicons } from '@expo/vector-icons';
import React, { useMemo, useRef, useState } from 'react';
import {
  Animated,
  PanResponder,
  Pressable,
  StyleSheet,
  View,
} from 'react-native';
import { useTheme } from '../../../hooks/useTheme';
import { RADIUS, SPACING } from '../../../styles/theme';
import { FloatingCharacter } from '../../character/FloatingCharacter';
import { AppText } from '../../ui/AppText';

interface RescateAvatarProps {
  config?: Record<string, unknown>;
  onComplete: () => void;
}

interface BridgePlank {
  id: number;
  label: string;
  icon: keyof typeof Ionicons.glyphMap;
}

function DraggablePlank({
  plank,
  onPlace,
  colors,
  styles,
}: {
  plank: BridgePlank;
  onPlace: (id: number) => void;
  colors: ReturnType<typeof useTheme>['colors'];
  styles: ReturnType<typeof makeStyles>;
}) {
  const pan = useRef(new Animated.ValueXY()).current;
  const onPlaceRef = useRef(onPlace);
  onPlaceRef.current = onPlace;

  const panResponder = useMemo(
    () =>
      PanResponder.create({
        onStartShouldSetPanResponder: () => true,
        onMoveShouldSetPanResponder: () => true,
        onPanResponderMove: Animated.event([null, { dx: pan.x, dy: pan.y }], {
          useNativeDriver: false,
        }),
        onPanResponderRelease: (_, gesture) => {
          // Upward drag toward the river bridge OR simple tap places the plank!
          const dist = Math.hypot(gesture.dx, gesture.dy);
          if (dist < 10 || gesture.dy < -25) {
            pan.setValue({ x: 0, y: 0 });
            onPlaceRef.current(plank.id);
          } else {
            Animated.spring(pan, {
              toValue: { x: 0, y: 0 },
              useNativeDriver: false,
            }).start();
          }
        },
      }),
    [pan, plank.id]
  );

  return (
    <Animated.View
      {...panResponder.panHandlers}
      accessibilityRole="button"
      accessibilityLabel={`Pieza de puente ${plank.label}`}
      style={[
        styles.plankChip,
        { transform: [{ translateX: pan.x }, { translateY: pan.y }] },
      ]}
    >
      <Ionicons name={plank.icon} size={22} color={colors.warning} />
      <AppText size={13} bold color={colors.text}>
        {plank.label}
      </AppText>
    </Animated.View>
  );
}

export function RescateAvatar({ config, onComplete }: RescateAvatarProps) {
  const { colors } = useTheme();
  const styles = useMemo(() => makeStyles(colors), [colors]);

  const totalPlanks = useMemo(() => {
    const raw = Number(config?.items_count ?? 3);
    return Number.isFinite(raw) && raw >= 2 ? Math.min(5, Math.round(raw)) : 3;
  }, [config]);

  const allPlanks: BridgePlank[] = useMemo(() => {
    const icons: (keyof typeof Ionicons.glyphMap)[] = [
      'star',
      'leaf',
      'sunny',
      'heart',
      'sparkles',
    ];
    return Array.from({ length: totalPlanks }).map((_, idx) => ({
      id: idx + 1,
      label: `Paso ${idx + 1}`,
      icon: icons[idx % icons.length],
    }));
  }, [totalPlanks]);

  const [placedIds, setPlacedIds] = useState<number[]>([]);
  const completedRef = useRef(false);

  const handlePlacePlank = (id: number) => {
    setPlacedIds((prev) => {
      if (prev.includes(id)) return prev;
      const next = [...prev, id];
      if (next.length >= totalPlanks && !completedRef.current) {
        completedRef.current = true;
        setTimeout(() => onComplete(), 750);
      }
      return next;
    });
  };

  const remainingPlanks = allPlanks.filter((p) => !placedIds.includes(p.id));
  const isBridgeComplete = placedIds.length >= totalPlanks;

  return (
    <View style={styles.container}>
      <View style={styles.card}>
        <AppText size={13} bold color={colors.secondaryDark} style={styles.eyebrow}>
          RESCATE DEL AVATAR
        </AppText>
        <AppText size={20} bold color={colors.text} style={styles.title}>
          ¡Construye el puente mágico!
        </AppText>
        <AppText size={13} color={colors.textMuted} style={styles.subtitle}>
          Arrastra o toca las piezas hacia el puente para que tu amigo cruce ({placedIds.length} de{' '}
          {totalPlanks})
        </AppText>
      </View>

      <View style={styles.avatarStage}>
        <FloatingCharacter
          expression={isBridgeComplete ? 'GoodAnswer' : 'Surprise'}
          size={125}
          floatDistance={8}
          isInteractive={true}
        />
      </View>

      {/* River & Bridge Slots */}
      <View style={styles.riverTrack}>
        {allPlanks.map((plank, idx) => {
          const isFilled = idx < placedIds.length;
          return (
            <Pressable
              key={plank.id}
              disabled={isFilled || remainingPlanks.length === 0}
              onPress={() => remainingPlanks[0] && handlePlacePlank(remainingPlanks[0].id)}
              style={[styles.bridgeSlot, isFilled && styles.bridgeSlotFilled]}
            >
              {isFilled ? (
                <Ionicons name="checkmark-circle" size={26} color={colors.success} />
              ) : (
                <AppText size={12} color={colors.textMuted}>
                  {idx + 1}
                </AppText>
              )}
            </Pressable>
          );
        })}
      </View>

      {/* Draggable Planks Pool */}
      <View style={styles.planksPool}>
        {remainingPlanks.map((plank) => (
          <DraggablePlank
            key={plank.id}
            plank={plank}
            onPlace={handlePlacePlank}
            colors={colors}
            styles={styles}
          />
        ))}
      </View>
    </View>
  );
}

const makeStyles = (colors: ReturnType<typeof useTheme>['colors']) =>
  StyleSheet.create({
    container: {
      width: '100%',
      maxWidth: 520,
      alignItems: 'center',
      gap: SPACING.md,
    },
    card: {
      width: '100%',
      padding: SPACING.md,
      borderRadius: RADIUS.lg,
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.borderLight,
      alignItems: 'center',
      gap: 4,
    },
    eyebrow: {
      letterSpacing: 1,
    },
    title: {
      textAlign: 'center',
    },
    subtitle: {
      textAlign: 'center',
    },
    avatarStage: {
      width: 150,
      height: 140,
      alignItems: 'center',
      justifyContent: 'center',
    },
    riverTrack: {
      width: '100%',
      flexDirection: 'row',
      justifyContent: 'center',
      alignItems: 'center',
      gap: SPACING.sm,
      padding: SPACING.md,
      borderRadius: RADIUS.lg,
      backgroundColor: colors.primaryLight,
      borderWidth: 1.5,
      borderColor: colors.primary,
    },
    bridgeSlot: {
      flex: 1,
      height: 54,
      borderRadius: RADIUS.md,
      borderWidth: 2,
      borderStyle: 'dashed',
      borderColor: colors.primaryDark,
      backgroundColor: colors.surface,
      alignItems: 'center',
      justifyContent: 'center',
    },
    bridgeSlotFilled: {
      borderStyle: 'solid',
      borderColor: colors.success,
      backgroundColor: colors.successLight,
    },
    planksPool: {
      flexDirection: 'row',
      flexWrap: 'wrap',
      gap: SPACING.md,
      justifyContent: 'center',
      minHeight: 58,
    },
    plankChip: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 6,
      paddingHorizontal: SPACING.md,
      paddingVertical: SPACING.sm,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.warningLight,
      borderWidth: 2,
      borderColor: colors.warning,
      shadowColor: colors.shadowColor,
      shadowOffset: { width: 0, height: 2 },
      shadowOpacity: 0.14,
      shadowRadius: 4,
      elevation: 3,
    },
  });
