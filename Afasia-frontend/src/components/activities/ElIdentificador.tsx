import { Ionicons } from '@expo/vector-icons';
import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Animated,
  Image,
  Pressable,
  StyleSheet,
  View,
} from 'react-native';
import { useTheme } from '../../hooks/useTheme';
import { RADIUS, SPACING } from '../../styles/theme';
import { ActivityItem, OptionConfig } from '../../types/recipe';
import { resolveAssetUrl } from '../../services/api/client';
import { AudioPlayerService } from '../../services/audio/AudioPlayerService';
import { SpeechTTSService } from '../../services/audio/SpeechTTSService';
import { AppText } from '../ui/AppText';

interface ElIdentificadorProps {
  activity: ActivityItem;
  options: OptionConfig[];
  disabled: boolean;
  onSelectOption: (optionId: string) => void;
  onReplayStimulus?: () => void;
}

const inferLabel = (opt?: OptionConfig): string => {
  if (!opt) return '';
  if (opt.text_label) return opt.text_label;
  if (opt.text) return opt.text;
  if (opt.image_url) {
    const filename = opt.image_url.split('/').pop()?.split('.')[0] || '';
    if (filename) {
      return filename.charAt(0).toUpperCase() + filename.slice(1).replace(/_/g, ' ');
    }
  }
  return opt.option_id;
};

export function ElIdentificador({
  activity,
  options,
  disabled,
  onSelectOption,
  onReplayStimulus,
}: ElIdentificadorProps) {
  const { colors } = useTheme();
  const styles = useMemo(() => makeStyles(colors), [colors]);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const speakerPulse = useRef(new Animated.Value(1)).current;

  const cardAnimations = useRef<
    Record<string, { scale: Animated.Value; opacity: Animated.Value }>
  >({}).current;

  options.forEach((opt) => {
    if (!cardAnimations[opt.option_id]) {
      cardAnimations[opt.option_id] = {
        scale: new Animated.Value(1),
        opacity: new Animated.Value(1),
      };
    }
  });

  // Reset local selection and card animations whenever activity or option set changes
  useEffect(() => {
    setSelectedId(null);
    Object.values(cardAnimations).forEach((anim) => {
      anim.scale.setValue(1);
      anim.opacity.setValue(1);
    });
  }, [activity.activity_id, options.length, cardAnimations]);

  const hasVisualImages = useMemo(
    () => options.some((o) => Boolean(o.image_url)),
    [options]
  );
  const correctOption = useMemo(() => options.find((o) => o.is_correct), [options]);

  // Never leak the answer text on text-only pragmatic comprehension items
  const promptHeadline = useMemo(() => {
    if (activity.config.prompt_text) {
      return activity.config.prompt_text;
    }
    if (activity.config.target_word) {
      return `¿Dónde está: ${activity.config.target_word}?`;
    }
    if (hasVisualImages && correctOption) {
      return `¿Dónde está: ${inferLabel(correctOption)}?`;
    }
    return 'Escucha con atención y elige la respuesta';
  }, [activity.config.prompt_text, activity.config.target_word, hasVisualImages, correctOption]);

  const handlePress = (option: OptionConfig) => {
    if (disabled || selectedId !== null) return;
    setSelectedId(option.option_id);

    const currentAnim = cardAnimations[option.option_id];
    if (currentAnim) {
      Animated.sequence([
        Animated.timing(currentAnim.scale, {
          toValue: 0.95,
          duration: 90,
          useNativeDriver: true,
        }),
        Animated.spring(currentAnim.scale, {
          toValue: 1.05,
          friction: 4,
          tension: 120,
          useNativeDriver: true,
        }),
      ]).start();
    }

    // Gentle non-punitive fade on unselected distractors
    options.forEach((opt) => {
      if (opt.option_id !== option.option_id && !opt.is_correct) {
        const otherAnim = cardAnimations[opt.option_id];
        if (otherAnim) {
          Animated.timing(otherAnim.opacity, {
            toValue: 0.45,
            duration: 300,
            useNativeDriver: true,
          }).start();
        }
      }
    });

    onSelectOption(option.option_id);
  };

  const handleReplayAudio = async () => {
    onReplayStimulus?.();

    Animated.sequence([
      Animated.timing(speakerPulse, {
        toValue: 1.2,
        duration: 120,
        useNativeDriver: true,
      }),
      Animated.spring(speakerPulse, {
        toValue: 1.0,
        friction: 3,
        tension: 100,
        useNativeDriver: true,
      }),
    ]).start();

    const audioUrl = activity.config.audio_stimulus_url || activity.config.instruction_audio_url;
    if (audioUrl) {
      const sound = await AudioPlayerService.playUrl(audioUrl);
      if (sound) return;
    }

    const fallbackSpeech =
      activity.config.prompt_text ||
      (activity.config.target_word ? `¿Dónde está ${activity.config.target_word}?` : promptHeadline);
    await SpeechTTSService.speak(fallbackSpeech);
  };

  return (
    <View style={styles.container}>
      {/* Prompt Card */}
      <View style={styles.promptCard}>
        <View style={styles.promptHeader}>
          <AppText size={12} bold color={colors.primaryDark} style={styles.eyebrow}>
            ESCUCHA Y SELECCIONA
          </AppText>
          <Pressable
            style={styles.speakerBtn}
            onPress={handleReplayAudio}
            accessibilityRole="button"
            accessibilityLabel="Volver a escuchar la indicación"
          >
            <Animated.View style={{ transform: [{ scale: speakerPulse }] }}>
              <Ionicons name="volume-high" size={20} color={colors.primaryDark} />
            </Animated.View>
          </Pressable>
        </View>

        <AppText size={22} bold color={colors.text} style={styles.promptText}>
          {promptHeadline}
        </AppText>
        <AppText size={13} color={colors.textMuted}>
          Toca la tarjeta que corresponde
        </AppText>
      </View>

      {/* Options Grid */}
      <View style={styles.optionsGrid}>
        {options.map((opt) => {
          const isSelected = selectedId === opt.option_id;
          const isAnswered = selectedId !== null;
          const showGentleCorrectionHint = isAnswered && !isSelected && opt.is_correct;
          const label = inferLabel(opt);
          const resolvedImgUrl = resolveAssetUrl(opt.image_url);
          const anim = cardAnimations[opt.option_id] || {
            scale: new Animated.Value(1),
            opacity: new Animated.Value(1),
          };

          return (
            <Animated.View
              key={opt.option_id}
              style={[
                hasVisualImages ? styles.cardWrapper : styles.cardWrapperWide,
                {
                  transform: [{ scale: anim.scale }],
                  opacity: anim.opacity,
                },
              ]}
            >
              <Pressable
                disabled={disabled || isAnswered}
                onPress={() => handlePress(opt)}
                style={({ pressed }) => [
                  styles.optionCard,
                  !hasVisualImages && styles.optionCardTextOnly,
                  isSelected && (opt.is_correct ? styles.correctCard : styles.gentleRetryCard),
                  showGentleCorrectionHint && styles.gentleHintCorrectCard,
                  pressed && !isAnswered && styles.pressed,
                ]}
                accessibilityRole="button"
                accessibilityLabel={label}
              >
                {resolvedImgUrl ? (
                  <View style={styles.imageBox}>
                    <Image
                      source={{ uri: resolvedImgUrl }}
                      style={styles.optionImage}
                      resizeMode="contain"
                    />
                  </View>
                ) : null}

                <AppText size={16} bold color={colors.text} style={styles.optionLabel}>
                  {label}
                </AppText>
              </Pressable>
            </Animated.View>
          );
        })}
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
    promptCard: {
      width: '100%',
      padding: SPACING.md,
      alignItems: 'center',
      borderRadius: RADIUS.lg,
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.borderLight,
      gap: 4,
    },
    promptHeader: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.sm,
    },
    speakerBtn: {
      padding: 6,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.primaryLight,
    },
    eyebrow: {
      letterSpacing: 1,
    },
    promptText: {
      textAlign: 'center',
    },
    optionsGrid: {
      flexDirection: 'row',
      flexWrap: 'wrap',
      gap: SPACING.md,
      justifyContent: 'center',
      width: '100%',
    },
    cardWrapper: {
      width: '46%',
    },
    cardWrapperWide: {
      width: '100%',
    },
    optionCard: {
      width: '100%',
      minHeight: 146,
      padding: SPACING.md,
      justifyContent: 'center',
      alignItems: 'center',
      backgroundColor: colors.surface,
      borderRadius: RADIUS.lg,
      borderWidth: 2,
      borderColor: colors.border,
      shadowColor: colors.shadowColor,
      shadowOffset: { width: 0, height: 2 },
      shadowOpacity: 0.08,
      shadowRadius: 6,
      elevation: 2,
      gap: SPACING.xs,
    },
    optionCardTextOnly: {
      minHeight: 74,
      paddingVertical: SPACING.md,
      paddingHorizontal: SPACING.lg,
    },
    correctCard: {
      borderColor: colors.success,
      backgroundColor: colors.successLight,
    },
    // Non-punitive warm amber highlight instead of red error styling
    gentleRetryCard: {
      borderColor: colors.warning,
      backgroundColor: colors.warningLight,
    },
    gentleHintCorrectCard: {
      borderColor: colors.primary,
      backgroundColor: colors.primaryLight,
    },
    pressed: {
      transform: [{ scale: 0.96 }],
    },
    imageBox: {
      width: 86,
      height: 86,
      justifyContent: 'center',
      alignItems: 'center',
    },
    optionImage: {
      width: 80,
      height: 80,
    },
    optionLabel: {
      textAlign: 'center',
    },
  });
