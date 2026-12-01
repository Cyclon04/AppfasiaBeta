import { Ionicons } from '@expo/vector-icons';
import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Animated,
  Easing,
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
import { NoiseVADService } from '../../services/audio/NoiseVADService';
import { SpeechTTSService } from '../../services/audio/SpeechTTSService';
import { AppText } from '../ui/AppText';

interface ElNombradorProps {
  activity: ActivityItem;
  attemptNumber?: number;
  isFallbackActive: boolean;
  fallbackOptions?: OptionConfig[];
  disabled: boolean;
  onSubmitSpeech: (
    recordedAudioUri?: string,
    voiceOnsetTimestampMs?: number,
    utteranceHint?: string
  ) => void;
  onSelectFallbackOption: (optionId: string) => void;
  onReplayStimulus?: () => void;
  onRecordingStart?: () => void;
}

export function ElNombrador({
  activity,
  attemptNumber = 1,
  isFallbackActive,
  fallbackOptions,
  disabled,
  onSubmitSpeech,
  onSelectFallbackOption,
  onReplayStimulus,
  onRecordingStart,
}: ElNombradorProps) {
  const { colors } = useTheme();
  const styles = useMemo(() => makeStyles(colors), [colors]);

  const [isRecording, setIsRecording] = useState(false);
  const [hasVoiceOnset, setHasVoiceOnset] = useState(false);

  const meterScale = useRef(new Animated.Value(0.2)).current;
  const pulseRing = useRef(new Animated.Value(1)).current;
  const recordingTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const isSubmittingRef = useRef(false);

  // Reset state whenever activity or attempt changes
  useEffect(() => {
    setIsRecording(false);
    setHasVoiceOnset(false);
    isSubmittingRef.current = false;
    if (recordingTimerRef.current) {
      clearTimeout(recordingTimerRef.current);
      recordingTimerRef.current = null;
    }
  }, [activity.activity_id, attemptNumber, isFallbackActive]);

  useEffect(() => {
    let loopAnim: Animated.CompositeAnimation | null = null;
    if (isRecording) {
      loopAnim = Animated.loop(
        Animated.sequence([
          Animated.timing(pulseRing, {
            toValue: 1.25,
            duration: 600,
            easing: Easing.out(Easing.ease),
            useNativeDriver: true,
          }),
          Animated.timing(pulseRing, {
            toValue: 1.0,
            duration: 600,
            easing: Easing.in(Easing.ease),
            useNativeDriver: true,
          }),
        ])
      );
      loopAnim.start();
    } else {
      pulseRing.setValue(1);
    }

    return () => {
      loopAnim?.stop();
    };
  }, [isRecording, pulseRing]);

  useEffect(() => {
    if (!isRecording) return;

    const unsubscribe = NoiseVADService.subscribeMetering((dbfs) => {
      const clamped = Math.max(-50, Math.min(-10, dbfs));
      const normalized = (clamped - -50) / 40;
      const targetHeight = Math.max(0.2, normalized);

      if (dbfs >= NoiseVADService.VOICE_ONSET_THRESHOLD_DBFS) {
        setHasVoiceOnset(true);
      }

      Animated.timing(meterScale, {
        toValue: targetHeight,
        duration: 80,
        easing: Easing.linear,
        useNativeDriver: false,
      }).start();
    });

    return () => {
      unsubscribe();
    };
  }, [isRecording, meterScale]);

  const stopAndSubmit = async () => {
    if (isSubmittingRef.current) return;
    isSubmittingRef.current = true;

    if (recordingTimerRef.current) {
      clearTimeout(recordingTimerRef.current);
      recordingTimerRef.current = null;
    }

    setIsRecording(false);
    const result = await NoiseVADService.stopRecording();
    onSubmitSpeech(
      result.uri || undefined,
      result.voiceOnsetTimestampMs || undefined,
      result.transcriptHint || undefined
    );
  };

  const handleMicPress = async () => {
    if (disabled) return;

    if (isRecording) {
      await stopAndSubmit();
      return;
    }

    isSubmittingRef.current = false;
    setHasVoiceOnset(false);
    setIsRecording(true);
    onRecordingStart?.();

    await NoiseVADService.startRecording(() => {
      setHasVoiceOnset(true);
    });

    recordingTimerRef.current = setTimeout(async () => {
      await stopAndSubmit();
    }, 3400);
  };

  const handleReplayModelAudio = async () => {
    if (isRecording) return;
    onReplayStimulus?.();
    // 1. If there is a direct audio stimulus (e.g. model word pronunciation), prioritize it
    if (activity.config.audio_stimulus_url) {
      const sound = await AudioPlayerService.playUrl(activity.config.audio_stimulus_url);
      if (sound) return;
    }
    // 2. If no stimulus audio, speak the target word model
    if (activity.config.target_word) {
      await SpeechTTSService.speak(activity.config.target_word);
      return;
    }
    // 3. Fallback to scaffolding audio if neither is available
    if (activity.config.scaffolding_audio_url) {
      await AudioPlayerService.playUrl(activity.config.scaffolding_audio_url);
    }
  };

  useEffect(() => {
    return () => {
      if (recordingTimerRef.current) {
        clearTimeout(recordingTimerRef.current);
      }
      if (isRecording) {
        void NoiseVADService.stopRecording();
      }
    };
  }, [isRecording]);

  const imageUrl = resolveAssetUrl(activity.config.display_image_url);
  const barHeights = [0.6, 0.9, 1.3, 0.9, 0.6];

  return (
    <View style={styles.container}>
      {/* Target Word Prompt Header */}
      <View style={styles.promptCard}>
        <View style={styles.promptHeader}>
          <AppText size={13} bold color={colors.primaryDark} style={styles.eyebrow}>
            {isFallbackActive
              ? 'ELIGE LA IMAGEN CORRECTA'
              : attemptNumber > 1
              ? `INTENTO ${attemptNumber} DE 3 — DI EN VOZ ALTA`
              : 'DI EN VOZ ALTA'}
          </AppText>
          <Pressable
            style={styles.speakerBtn}
            onPress={handleReplayModelAudio}
            accessibilityRole="button"
            accessibilityLabel="Escuchar pronunciación modelo"
          >
            <Ionicons name="volume-high" size={19} color={colors.primaryDark} />
          </Pressable>
        </View>

        <AppText size={24} bold color={colors.text} style={styles.targetWord}>
          {activity.config.target_word || '¿Cómo se llama?'}
        </AppText>
        {activity.config.target_phoneme && !isFallbackActive && (
          <AppText size={13} color={colors.textMuted}>
            Sonido objetivo: /{activity.config.target_phoneme}/
          </AppText>
        )}
      </View>

      {/* Target Image Stage */}
      {imageUrl && (
        <View style={styles.imageStage}>
          <View style={styles.imageBackdrop} />
          <Image
            source={{ uri: imageUrl }}
            style={styles.image}
            resizeMode="contain"
            accessibilityLabel={activity.config.target_word || 'Imagen objetivo'}
          />
        </View>
      )}

      {/* Fallback T-S options if anti-frustration guardrail was triggered */}
      {isFallbackActive && fallbackOptions && fallbackOptions.length > 0 ? (
        <View style={styles.fallbackContainer}>
          <AppText size={14} color={colors.textMuted} style={styles.fallbackTitle}>
            ¡Vamos a señalarlo juntos! Toca la tarjeta de {activity.config.target_word || 'la imagen'}:
          </AppText>
          <View style={styles.fallbackRow}>
            {fallbackOptions.map((opt) => {
              const label = opt.text_label || opt.text || '';
              const optImageUrl = resolveAssetUrl(opt.image_url);
              return (
                <Pressable
                  key={opt.option_id}
                  disabled={disabled}
                  onPress={() => onSelectFallbackOption(opt.option_id)}
                  style={({ pressed }) => [styles.fallbackCard, pressed && styles.pressed]}
                  accessibilityRole="button"
                  accessibilityLabel={label || opt.option_id}
                >
                  {optImageUrl ? (
                    <Image
                      source={{ uri: optImageUrl }}
                      style={styles.fallbackImage}
                      resizeMode="contain"
                    />
                  ) : null}
                  {label ? (
                    <AppText size={14} bold color={colors.text}>
                      {label}
                    </AppText>
                  ) : null}
                </Pressable>
              );
            })}
          </View>
        </View>
      ) : (
        <View style={styles.micStage}>
          {isRecording && (
            <View style={styles.waveformContainer}>
              {barHeights.map((factor, idx) => (
                <Animated.View
                  key={idx}
                  style={[
                    styles.waveformBar,
                    {
                      backgroundColor: hasVoiceOnset ? colors.warning : colors.primary,
                      height: meterScale.interpolate({
                        inputRange: [0, 1],
                        outputRange: [6, 48 * factor],
                      }),
                    },
                  ]}
                />
              ))}
            </View>
          )}

          <View style={styles.micButtonWrapper}>
            {isRecording && (
              <Animated.View
                style={[
                  styles.pulseRing,
                  {
                    borderColor: hasVoiceOnset ? colors.warning : colors.primary,
                    transform: [{ scale: pulseRing }],
                  },
                ]}
              />
            )}

            <Pressable
              disabled={disabled}
              onPress={handleMicPress}
              style={({ pressed }) => [
                styles.micButton,
                isRecording && (hasVoiceOnset ? styles.micActiveVoice : styles.micRecording),
                pressed && styles.pressed,
              ]}
              accessibilityRole="button"
              accessibilityLabel={isRecording ? 'Detener y enviar voz' : 'Hablar y responder'}
            >
              <Image
                source={require('../../assets/images/microfono-circular.png')}
                style={[styles.micIcon, { tintColor: colors.white }]}
                resizeMode="contain"
              />
            </Pressable>
          </View>

          <AppText
            size={14}
            bold
            color={
              hasVoiceOnset
                ? colors.warning
                : isRecording
                ? colors.primaryDark
                : colors.textMuted
            }
          >
            {hasVoiceOnset
              ? '¡Te estoy escuchando! Toca para enviar'
              : isRecording
              ? 'Di la palabra ahora...'
              : 'Toca el micrófono y dilo'}
          </AppText>
        </View>
      )}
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
    targetWord: {
      textAlign: 'center',
    },
    imageStage: {
      width: 170,
      height: 170,
      alignItems: 'center',
      justifyContent: 'center',
    },
    imageBackdrop: {
      position: 'absolute',
      width: 150,
      height: 150,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.primaryLight,
      opacity: 0.8,
    },
    image: {
      width: 130,
      height: 130,
    },
    micStage: {
      alignItems: 'center',
      gap: SPACING.sm,
      minHeight: 140,
      justifyContent: 'center',
    },
    waveformContainer: {
      flexDirection: 'row',
      alignItems: 'center',
      justifyContent: 'center',
      gap: 6,
      height: 52,
    },
    waveformBar: {
      width: 8,
      borderRadius: RADIUS.pill,
      minHeight: 6,
    },
    micButtonWrapper: {
      width: 84,
      height: 84,
      alignItems: 'center',
      justifyContent: 'center',
    },
    pulseRing: {
      position: 'absolute',
      width: 84,
      height: 84,
      borderRadius: RADIUS.pill,
      borderWidth: 3,
      opacity: 0.6,
    },
    micButton: {
      width: 76,
      height: 76,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.primary,
      justifyContent: 'center',
      alignItems: 'center',
      borderWidth: 3,
      borderColor: colors.primaryDark,
      shadowColor: colors.shadowColor,
      shadowOffset: { width: 0, height: 4 },
      shadowOpacity: 0.18,
      shadowRadius: 8,
      elevation: 4,
    },
    micRecording: {
      backgroundColor: colors.primaryDark,
      borderColor: colors.primary,
    },
    micActiveVoice: {
      backgroundColor: colors.warning,
      borderColor: colors.warning,
    },
    micIcon: {
      width: 34,
      height: 34,
    },
    pressed: {
      transform: [{ scale: 0.94 }],
    },
    fallbackContainer: {
      width: '100%',
      alignItems: 'center',
      gap: SPACING.sm,
    },
    fallbackTitle: {
      textAlign: 'center',
    },
    fallbackRow: {
      flexDirection: 'row',
      flexWrap: 'wrap',
      gap: SPACING.md,
      justifyContent: 'center',
      width: '100%',
    },
    fallbackCard: {
      width: 130,
      minHeight: 108,
      padding: SPACING.sm,
      backgroundColor: colors.surface,
      borderRadius: RADIUS.md,
      borderWidth: 2,
      borderColor: colors.primary,
      alignItems: 'center',
      justifyContent: 'center',
      gap: SPACING.xs,
    },
    fallbackImage: {
      width: 58,
      height: 58,
    },
  });
