// src/components/character/FloatingCharacter.tsx
import React, { useEffect, useRef } from 'react';
import {
  Animated,
  Easing,
  ImageSourcePropType,
  Pressable,
  StyleProp,
  StyleSheet,
  ViewStyle,
} from 'react-native';
import { CharacterExpression, CHARACTER_EXPRESSIONS } from './Character';

interface Props {
  /** Source de imagen manual si se desea sobreescribir la expresión */
  source?: ImageSourcePropType;
  /** Expresión clínica del avatar */
  expression?: CharacterExpression;
  /** Tamaño cuadrado del avatar */
  size: number;
  /** Duración de un ciclo completo (subir + bajar) en ms */
  duration?: number;
  /** Cuántos píxeles sube/baja */
  floatDistance?: number;
  /** Cuánto crece/decrece (1 = sin cambio, 1.05 = 5% más grande) */
  scaleRange?: number;
  /** Permite reaccionar a toques del niño */
  isInteractive?: boolean;
  /** Callback al tocar */
  onPress?: () => void;
  style?: StyleProp<ViewStyle>;
}

export function FloatingCharacter({
  source,
  expression = 'Static',
  size,
  duration = 3000,
  floatDistance = 15,
  scaleRange = 1.05,
  isInteractive = true,
  onPress,
  style,
}: Props) {
  // Valor animado de 0 a 1 (ida y vuelta flotación)
  const progress = useRef(new Animated.Value(0)).current;
  // Valor animado de rebote al pulsar
  const tapScale = useRef(new Animated.Value(1)).current;

  useEffect(() => {
    const animation = Animated.loop(
      Animated.sequence([
        Animated.timing(progress, {
          toValue: 1,
          duration: duration / 2,
          easing: Easing.inOut(Easing.sin),
          useNativeDriver: true,
        }),
        Animated.timing(progress, {
          toValue: 0,
          duration: duration / 2,
          easing: Easing.inOut(Easing.sin),
          useNativeDriver: true,
        }),
      ])
    );

    animation.start();

    return () => animation.stop();
  }, [progress, duration]);

  // Interpolaciones de flotación
  const translateY = progress.interpolate({
    inputRange: [0, 1],
    outputRange: [0, -floatDistance],
  });

  const floatScale = progress.interpolate({
    inputRange: [0, 1],
    outputRange: [1, scaleRange],
  });

  const imageSource = source || CHARACTER_EXPRESSIONS[expression] || CHARACTER_EXPRESSIONS.Static;

  const handlePress = () => {
    if (!isInteractive) return;

    Animated.sequence([
      Animated.timing(tapScale, {
        toValue: 0.92,
        duration: 90,
        useNativeDriver: true,
      }),
      Animated.spring(tapScale, {
        toValue: 1.12,
        friction: 3,
        tension: 130,
        useNativeDriver: true,
      }),
      Animated.spring(tapScale, {
        toValue: 1,
        friction: 4,
        tension: 90,
        useNativeDriver: true,
      }),
    ]).start();

    onPress?.();
  };

  const imageElement = (
    <Animated.Image
      source={imageSource}
      accessibilityRole="image"
      accessibilityLabel={`Avatar flotante con expresión ${expression}`}
      style={[
        styles.image,
        {
          width: size,
          height: size,
          transform: [
            { translateY },
            { scale: Animated.multiply(floatScale, tapScale) },
          ],
        },
      ]}
      resizeMode="contain"
    />
  );

  if (!isInteractive && !onPress) {
    return <Animated.View style={[styles.container, style]}>{imageElement}</Animated.View>;
  }

  return (
    <Pressable
      onPress={handlePress}
      accessibilityRole="button"
      accessibilityLabel="Tocar compañero de aventuras"
      style={({ pressed }) => [styles.container, pressed && styles.pressed, style]}
    >
      {imageElement}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  container: {
    alignItems: 'center',
    justifyContent: 'center',
  },
  image: {
    shadowColor: '#30434A',
    shadowOffset: { width: 0, height: 6 },
    shadowOpacity: 0.09,
    shadowRadius: 10,
    elevation: 2,
  },
  pressed: {
    opacity: 0.95,
  },
});