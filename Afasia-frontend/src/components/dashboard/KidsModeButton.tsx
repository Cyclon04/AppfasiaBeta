import { Ionicons } from '@expo/vector-icons';
import React, { useEffect, useRef } from 'react';
import {
  Animated,
  Easing,
  Image,
  Platform,
  Pressable,
  StyleSheet,
  View,
} from 'react-native';

import { CHARACTER_EXPRESSIONS } from '../../types/character';
import { useTheme } from '../../hooks/useTheme';
import { RADIUS, SPACING } from '../../styles/theme';
import { AppText } from '../ui/AppText';

interface KidsModeButtonProps {
  onPress: () => void;
  compact?: boolean;
  fullWidth?: boolean;
  childName?: string;
}

export function KidsModeButton({
  onPress,
  compact = false,
  fullWidth = false,
  childName,
}: KidsModeButtonProps) {
  const { colors } = useTheme();
  const mascotFloat = useRef(new Animated.Value(0)).current;
  const pressScale = useRef(new Animated.Value(1)).current;

  useEffect(() => {
    const floatLoop = Animated.loop(
      Animated.sequence([
        Animated.timing(mascotFloat, {
          toValue: 1,
          duration: 1300,
          easing: Easing.inOut(Easing.sin),
          useNativeDriver: true,
        }),
        Animated.timing(mascotFloat, {
          toValue: 0,
          duration: 1300,
          easing: Easing.inOut(Easing.sin),
          useNativeDriver: true,
        }),
      ])
    );

    floatLoop.start();
    return () => floatLoop.stop();
  }, [mascotFloat]);

  const handlePressIn = () => {
    Animated.spring(pressScale, {
      toValue: 0.96,
      speed: 40,
      bounciness: 4,
      useNativeDriver: true,
    }).start();
  };

  const handlePressOut = () => {
    Animated.spring(pressScale, {
      toValue: 1,
      speed: 20,
      bounciness: 10,
      useNativeDriver: true,
    }).start();
  };

  const handleHoverIn = () => {
    Animated.spring(pressScale, {
      toValue: 1.02,
      speed: 24,
      bounciness: 8,
      useNativeDriver: true,
    }).start();
  };

  const handleHoverOut = () => {
    Animated.spring(pressScale, {
      toValue: 1,
      speed: 24,
      bounciness: 8,
      useNativeDriver: true,
    }).start();
  };

  const mascotTranslateY = mascotFloat.interpolate({
    inputRange: [0, 1],
    outputRange: [1, -2],
  });

  const displayChildName =
    childName && childName.trim().length > 0
      ? childName.trim().split(' ')[0].slice(0, 12)
      : '';
  const subtitle = displayChildName
    ? `Ir con ${displayChildName}`
    : 'Espacio infantil';

  return (
    <Animated.View
      style={[
        styles.wrapper,
        fullWidth && styles.wrapperFullWidth,
        {
          shadowColor: colors.shadowColor,
          transform: [{ scale: pressScale }],
        },
      ]}
    >
      <Pressable
        onPress={onPress}
        onPressIn={handlePressIn}
        onPressOut={handlePressOut}
        onHoverIn={Platform.OS === 'web' ? handleHoverIn : undefined}
        onHoverOut={Platform.OS === 'web' ? handleHoverOut : undefined}
        accessibilityRole="button"
        accessibilityLabel="Iniciar actividad infantil"
        style={[
          styles.button,
          {
            backgroundColor: colors.primary,
            borderColor: colors.primaryDark,
          },
          compact && styles.buttonCompact,
          fullWidth && styles.buttonFullWidth,
          Platform.OS === 'web' && ({ cursor: 'pointer' } as any),
        ]}
      >
        <View
          style={[
            styles.avatarBadge,
            { borderColor: colors.primaryLight },
            compact && styles.avatarBadgeCompact,
          ]}
        >
          <Animated.View style={{ transform: [{ translateY: mascotTranslateY }] }}>
            <Image
              source={CHARACTER_EXPRESSIONS.GoodAnswer}
              resizeMode="contain"
              style={compact ? styles.mascotCompact : styles.mascot}
            />
          </Animated.View>
        </View>

        <View style={[styles.textCol, fullWidth && styles.textColFullWidth]}>
          <AppText
            size={compact ? 14 : 15}
            bold
            color="#FFFFFF"
            numberOfLines={1}
            style={styles.titleText}
          >
            Iniciar actividad
          </AppText>
          <AppText
            size={11}
            color="rgba(255, 255, 255, 0.88)"
            numberOfLines={1}
            style={styles.subText}
          >
            {subtitle}
          </AppText>
        </View>

        <View style={[styles.playPill, compact && styles.playPillCompact]}>
          <Ionicons
            name="play"
            size={compact ? 13 : 14}
            color={colors.primaryDark}
            style={{ marginLeft: 1.5 }}
          />
        </View>
      </Pressable>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  wrapper: {
    borderRadius: RADIUS.pill,
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.2,
    shadowRadius: 8,
    elevation: 5,
  },
  wrapperFullWidth: {
    width: '100%',
  },
  button: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: SPACING.sm,
    paddingVertical: 8,
    paddingLeft: 10,
    paddingRight: 12,
    borderRadius: RADIUS.pill,
    borderWidth: 1.5,
    overflow: 'hidden',
  },
  buttonFullWidth: {
    width: '100%',
    paddingVertical: 10,
    paddingLeft: 12,
    paddingRight: 14,
    gap: SPACING.md,
  },
  buttonCompact: {
    gap: 8,
    paddingVertical: 7,
    paddingLeft: 8,
    paddingRight: 10,
  },
  avatarBadge: {
    width: 36,
    height: 36,
    borderRadius: RADIUS.pill,
    backgroundColor: '#FFFFFF',
    borderWidth: 2,
    alignItems: 'center',
    justifyContent: 'center',
  },
  avatarBadgeCompact: {
    width: 32,
    height: 32,
  },
  mascot: {
    width: 26,
    height: 26,
  },
  mascotCompact: {
    width: 22,
    height: 22,
  },
  textCol: {
    gap: 0,
    paddingRight: 2,
  },
  textColFullWidth: {
    flex: 1,
    gap: 1,
  },
  titleText: {
    lineHeight: 17,
  },
  subText: {
    lineHeight: 13,
  },
  playPill: {
    width: 28,
    height: 28,
    borderRadius: RADIUS.pill,
    backgroundColor: '#FFFFFF',
    alignItems: 'center',
    justifyContent: 'center',
  },
  playPillCompact: {
    width: 24,
    height: 24,
  },
});
