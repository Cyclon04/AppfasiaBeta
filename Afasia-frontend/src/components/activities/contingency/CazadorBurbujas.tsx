import { Ionicons } from '@expo/vector-icons';
import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Animated,
  Easing,
  Pressable,
  StyleSheet,
  View,
} from 'react-native';
import { useTheme } from '../../../hooks/useTheme';
import { RADIUS, SPACING } from '../../../styles/theme';
import { NoiseVADService } from '../../../services/audio/NoiseVADService';
import { Character } from '../../character/Character';
import { AppText } from '../../ui/AppText';

interface CazadorBurbujasProps {
  config?: Record<string, unknown>;
  onComplete: () => void;
}

interface BubbleData {
  id: number;
  syllable: string;
  color: string;
  size: number;
}

export function CazadorBurbujas({ config, onComplete }: CazadorBurbujasProps) {
  const { colors } = useTheme();
  const styles = useMemo(() => makeStyles(colors), [colors]);

  const requiredCount = useMemo(() => {
    const raw = Number(config?.bubbles_count ?? config?.bubbles_required ?? 4);
    return Number.isFinite(raw) && raw >= 2 ? Math.min(6, Math.round(raw)) : 4;
  }, [config]);

  const targetPhonemes = useMemo(() => {
    if (Array.isArray(config?.target_phonemes) && config.target_phonemes.length > 0) {
      return config.target_phonemes.map(String);
    }
    return ['p', 't', 'k', 'm'];
  }, [config]);

  const [poppedIds, setPoppedIds] = useState<number[]>([]);
  const completedRef = useRef(false);

  const bubbles: BubbleData[] = useMemo(() => {
    const palette = [
      colors.primaryLight,
      colors.warningLight,
      colors.secondaryLight,
      colors.successLight,
    ];
    const sizes = [76, 86, 80, 74, 82, 78];
    return Array.from({ length: requiredCount }).map((_, idx) => {
      const ph = targetPhonemes[idx % targetPhonemes.length];
      return {
        id: idx + 1,
        syllable: `/${ph}a/`,
        color: palette[idx % palette.length],
        size: sizes[idx % sizes.length],
      };
    });
  }, [colors, requiredCount, targetPhonemes]);

  const floatAnim = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(floatAnim, {
          toValue: 1,
          duration: 1600,
          easing: Easing.inOut(Easing.sin),
          useNativeDriver: true,
        }),
        Animated.timing(floatAnim, {
          toValue: 0,
          duration: 1600,
          easing: Easing.inOut(Easing.sin),
          useNativeDriver: true,
        }),
      ])
    );
    loop.start();
    return () => loop.stop();
  }, [floatAnim]);

  const triggerCompleteOnce = useRef(() => {
    if (completedRef.current) return;
    completedRef.current = true;
    setTimeout(() => onComplete(), 700);
  });
  triggerCompleteOnce.current = () => {
    if (completedRef.current) return;
    completedRef.current = true;
    setTimeout(() => onComplete(), 700);
  };

  // Start live NoiseVADService recording on mount so voice energy dBFS metering pops bubbles!
  useEffect(() => {
    let lastVoiceTriggerTime = 0;
    let active = true;

    void NoiseVADService.startRecording();

    const unsubscribe = NoiseVADService.subscribeMetering((dbfs) => {
      if (!active) return;
      const now = Date.now();
      if (dbfs >= -22.0 && now - lastVoiceTriggerTime > 650) {
        lastVoiceTriggerTime = now;
        setPoppedIds((prev) => {
          const nextTarget = bubbles.find((b) => !prev.includes(b.id));
          if (!nextTarget) return prev;

          const updated = [...prev, nextTarget.id];
          if (updated.length >= requiredCount) {
            triggerCompleteOnce.current();
          }
          return updated;
        });
      }
    });

    return () => {
      active = false;
      unsubscribe();
      void NoiseVADService.stopRecording();
    };
  }, [bubbles, requiredCount]);

  const handlePop = (id: number) => {
    setPoppedIds((prev) => {
      if (prev.includes(id)) return prev;
      const updated = [...prev, id];
      if (updated.length >= requiredCount) {
        triggerCompleteOnce.current();
      }
      return updated;
    });
  };

  const translateY = floatAnim.interpolate({
    inputRange: [0, 1],
    outputRange: [0, -14],
  });

  const poppedCount = poppedIds.length;

  return (
    <View style={styles.container}>
      <View style={styles.card}>
        <AppText size={13} bold color={colors.primaryDark} style={styles.eyebrow}>
          MINIJUEGO DE DESCOMPRESIÓN VOCAL
        </AppText>
        <AppText size={20} bold color={colors.text} style={styles.title}>
          ¡Cazador de Burbujas Fonéticas!
        </AppText>
        <AppText size={13} color={colors.textMuted} style={styles.subtitle}>
          ¡Di el sonido en voz alta o tócalas para explotarlas! ({poppedCount} de {requiredCount})
        </AppText>
      </View>

      <View style={styles.stage}>
        {bubbles.map((bubble, index) => {
          const isPopped = poppedIds.includes(bubble.id);

          return (
            <Animated.View
              key={bubble.id}
              style={[
                styles.bubbleWrapper,
                {
                  transform: [
                    {
                      translateY:
                        index % 2 === 0 ? translateY : Animated.multiply(translateY, -1),
                    },
                  ],
                },
              ]}
            >
              <Pressable
                disabled={isPopped}
                onPress={() => handlePop(bubble.id)}
                style={({ pressed }) => [
                  styles.bubble,
                  {
                    width: bubble.size,
                    height: bubble.size,
                    backgroundColor: bubble.color,
                  },
                  isPopped && styles.bubblePopped,
                  pressed && styles.pressed,
                ]}
                accessibilityRole="button"
                accessibilityLabel={`Burbuja ${bubble.syllable}`}
              >
                {isPopped ? (
                  <Ionicons name="sparkles" size={24} color={colors.warning} />
                ) : (
                  <AppText size={18} bold color={colors.primaryDark}>
                    {bubble.syllable}
                  </AppText>
                )}
              </Pressable>
            </Animated.View>
          );
        })}
      </View>

      <View style={styles.companionBox}>
        <Character
          expression={poppedCount >= requiredCount ? 'Surprise' : 'GoodAnswer'}
          size={105}
          isInteractive={false}
        />
        <AppText size={13} bold color={colors.primaryDark} style={styles.companionText}>
          {poppedCount >= requiredCount
            ? '¡Increíble energía vocal!'
            : '¡Haz sonar tu voz y mira cómo explotan!'}
        </AppText>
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
    stage: {
      width: '100%',
      minHeight: 180,
      flexDirection: 'row',
      flexWrap: 'wrap',
      justifyContent: 'space-around',
      alignItems: 'center',
      paddingVertical: SPACING.md,
    },
    bubbleWrapper: {
      margin: SPACING.xs,
    },
    bubble: {
      borderRadius: RADIUS.pill,
      borderWidth: 3,
      borderColor: colors.white,
      justifyContent: 'center',
      alignItems: 'center',
      shadowColor: colors.shadowColor,
      shadowOffset: { width: 0, height: 4 },
      shadowOpacity: 0.18,
      shadowRadius: 8,
      elevation: 4,
    },
    bubblePopped: {
      backgroundColor: colors.surfaceAlt,
      borderColor: colors.borderLight,
      opacity: 0.4,
      transform: [{ scale: 0.85 }],
    },
    pressed: {
      transform: [{ scale: 0.9 }],
    },
    companionBox: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.sm,
      padding: SPACING.sm,
      backgroundColor: colors.surface,
      borderRadius: RADIUS.lg,
      borderWidth: 1,
      borderColor: colors.borderLight,
      maxWidth: '100%',
    },
    companionText: {
      flexShrink: 1,
    },
  });
