import { Ionicons } from '@expo/vector-icons';
import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Image,
  Pressable,
  StyleSheet,
  View,
} from 'react-native';
import { useTheme } from '../../../hooks/useTheme';
import { RADIUS, SPACING } from '../../../styles/theme';
import { resolveAssetUrl } from '../../../services/api/client';
import { AudioPlayerService } from '../../../services/audio/AudioPlayerService';
import { SpeechTTSService } from '../../../services/audio/SpeechTTSService';
import { Character } from '../../character/Character';
import { AppText } from '../../ui/AppText';

interface MemoramaAuditivoProps {
  config?: Record<string, unknown>;
  onComplete: () => void;
}

interface RawPairConfig {
  pair_id?: string;
  label?: string;
  sound_hint?: string;
  audio_url?: string;
  image_url?: string;
}

interface MemoCard {
  id: string;
  pairKey: string;
  label: string;
  type: 'SOUND' | 'IMAGE';
  displayIcon: keyof typeof Ionicons.glyphMap;
  soundCue: string;
  audioUrl?: string;
  imageUrl?: string | null;
}

function shuffleDeck<T>(items: T[]): T[] {
  const arr = [...items];
  for (let i = arr.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [arr[i], arr[j]] = [arr[j], arr[i]];
  }
  return arr;
}

export function MemoramaAuditivo({ config, onComplete }: MemoramaAuditivoProps) {
  const { colors } = useTheme();
  const styles = useMemo(() => makeStyles(colors), [colors]);
  const timersRef = useRef<ReturnType<typeof setTimeout>[]>([]);

  useEffect(() => {
    return () => {
      timersRef.current.forEach((t) => clearTimeout(t));
      timersRef.current = [];
    };
  }, []);

  const { cards, totalPairs } = useMemo(() => {
    const defaultPairs: RawPairConfig[] = [
      {
        pair_id: 'vaca',
        label: 'Vaca',
        sound_hint: '¡Muuuu! ¿Qué animal hace Muuuu?',
        audio_url: 'assets/audio/hints/hace_muuu.mp3',
        image_url: 'assets/img/vaca.png',
      },
      {
        pair_id: 'gato',
        label: 'Gato',
        sound_hint: '¡Miau miau! Escucha al gatito.',
        audio_url: 'assets/audio/hints/hace_miau.mp3',
        image_url: 'assets/img/gato.png',
      },
    ];

    const configuredPairs = Array.isArray(config?.pairs)
      ? (config?.pairs as RawPairConfig[])
      : defaultPairs;
    const activePairs = configuredPairs.length >= 2 ? configuredPairs.slice(0, 3) : defaultPairs;

    const built: MemoCard[] = [];
    activePairs.forEach((p, idx) => {
      const key = p.pair_id || `pair_${idx}`;
      const label = p.label || `Sonido ${idx + 1}`;
      built.push({
        id: `${key}_SND`,
        pairKey: key,
        label,
        type: 'SOUND',
        displayIcon: 'volume-high',
        soundCue: p.sound_hint || label,
        audioUrl: p.audio_url,
      });
      built.push({
        id: `${key}_IMG`,
        pairKey: key,
        label,
        type: 'IMAGE',
        displayIcon: 'paw',
        soundCue: `¡${label}!`,
        imageUrl: resolveAssetUrl(p.image_url),
      });
    });

    return {
      cards: shuffleDeck(built),
      totalPairs: activePairs.length,
    };
  }, [config]);

  const [flippedIds, setFlippedIds] = useState<string[]>([]);
  const [matchedKeys, setMatchedKeys] = useState<string[]>([]);
  const [selectedFirst, setSelectedFirst] = useState<MemoCard | null>(null);
  const [isEvaluating, setIsEvaluating] = useState(false);

  const playCardCue = async (card: MemoCard) => {
    if (card.audioUrl) {
      const sound = await AudioPlayerService.playUrl(card.audioUrl);
      if (sound) return;
    }
    void SpeechTTSService.speak(card.soundCue);
  };

  const handleCardPress = async (card: MemoCard) => {
    if (
      isEvaluating ||
      matchedKeys.includes(card.pairKey) ||
      flippedIds.includes(card.id)
    ) {
      return;
    }

    void playCardCue(card);
    setFlippedIds((prev) => [...prev, card.id]);

    if (!selectedFirst) {
      setSelectedFirst(card);
      return;
    }

    setIsEvaluating(true);
    if (selectedFirst.pairKey === card.pairKey && selectedFirst.id !== card.id) {
      const nextMatched = [...matchedKeys, card.pairKey];
      setMatchedKeys(nextMatched);
      setSelectedFirst(null);
      setIsEvaluating(false);

      if (nextMatched.length >= totalPairs) {
        const t = setTimeout(() => onComplete(), 800);
        timersRef.current.push(t);
      }
    } else {
      const firstId = selectedFirst.id;
      const t = setTimeout(() => {
        setFlippedIds((prev) => prev.filter((id) => id !== firstId && id !== card.id));
        setSelectedFirst(null);
        setIsEvaluating(false);
      }, 950);
      timersRef.current.push(t);
    }
  };

  const allMatched = matchedKeys.length >= totalPairs;

  return (
    <View style={styles.container}>
      <View style={styles.card}>
        <AppText size={13} bold color={colors.secondaryDark} style={styles.eyebrow}>
          MINIJUEGO DE DESCOMPRESIÓN AUDITIVA
        </AppText>
        <AppText size={20} bold color={colors.text} style={styles.title}>
          ¡Memorama de Sonidos!
        </AppText>
        <AppText size={13} color={colors.textMuted} style={styles.subtitle}>
          Une cada sonido con su dibujo ({matchedKeys.length} de {totalPairs} pares)
        </AppText>
      </View>

      <View style={styles.grid}>
        {cards.map((card) => {
          const isFlipped = flippedIds.includes(card.id) || matchedKeys.includes(card.pairKey);
          const isMatched = matchedKeys.includes(card.pairKey);

          return (
            <Pressable
              key={card.id}
              disabled={isMatched || isEvaluating}
              onPress={() => handleCardPress(card)}
              style={({ pressed }) => [
                styles.memoCard,
                isFlipped ? styles.cardFlipped : styles.cardBack,
                isMatched && styles.cardMatched,
                pressed && !isMatched && styles.pressed,
              ]}
              accessibilityRole="button"
              accessibilityLabel={`Tarjeta ${card.label}`}
            >
              {isFlipped ? (
                card.type === 'IMAGE' && card.imageUrl ? (
                  <View style={styles.flippedContent}>
                    <Image
                      source={{ uri: card.imageUrl }}
                      style={styles.cardImage}
                      resizeMode="contain"
                    />
                    <AppText size={12} bold color={colors.text}>
                      {card.label}
                    </AppText>
                  </View>
                ) : (
                  <View style={styles.flippedContent}>
                    <Ionicons name={card.displayIcon} size={34} color={colors.primaryDark} />
                    <AppText size={11} bold color={colors.primaryDark}>
                      Sonido
                    </AppText>
                  </View>
                )
              ) : (
                <Ionicons name="musical-notes" size={30} color={colors.textMuted} />
              )}
            </Pressable>
          );
        })}
      </View>

      <View style={styles.companionBox}>
        <Character
          expression={allMatched ? 'GoodAnswer' : 'Static'}
          size={96}
          isInteractive={false}
        />
        <AppText size={13} bold color={colors.primaryDark} style={styles.companionText}>
          {allMatched ? '¡Excelente oído!' : 'Toca una tarjeta para escuchar su pista'}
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
    grid: {
      width: '100%',
      flexDirection: 'row',
      flexWrap: 'wrap',
      gap: SPACING.md,
      justifyContent: 'center',
      paddingVertical: SPACING.sm,
    },
    memoCard: {
      width: 108,
      height: 112,
      borderRadius: RADIUS.lg,
      justifyContent: 'center',
      alignItems: 'center',
      borderWidth: 2,
      shadowColor: colors.shadowColor,
      shadowOffset: { width: 0, height: 3 },
      shadowOpacity: 0.12,
      shadowRadius: 5,
      elevation: 3,
      padding: 6,
    },
    cardBack: {
      backgroundColor: colors.surfaceAlt,
      borderColor: colors.border,
    },
    cardFlipped: {
      backgroundColor: colors.primaryLight,
      borderColor: colors.primary,
    },
    cardMatched: {
      backgroundColor: colors.successLight,
      borderColor: colors.success,
    },
    flippedContent: {
      alignItems: 'center',
      justifyContent: 'center',
      gap: 4,
    },
    cardImage: {
      width: 58,
      height: 58,
    },
    pressed: {
      transform: [{ scale: 0.94 }],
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
