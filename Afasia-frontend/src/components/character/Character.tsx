import React, { useRef } from 'react';
import {
  Animated,
  ImageSourcePropType,
  Pressable,
  StyleProp,
  StyleSheet,
  ViewStyle,
} from 'react-native';
import { CharacterExpression, CHARACTER_EXPRESSIONS } from '../../types/character';

export { CharacterExpression, CHARACTER_EXPRESSIONS };

export interface CharacterProps {
  /** Source de imagen manual si se desea sobreescribir la expresión */
  source?: ImageSourcePropType;
  /** Expresión reactiva clínica */
  expression?: CharacterExpression;
  /** Tamaño cuadrado del avatar en dp (por defecto 220) */
  size?: number;
  /** Permite responder a toques del niño con rebote elástico */
  isInteractive?: boolean;
  /** Callback al pulsar sobre el avatar */
  onPress?: () => void;
  /** Estilos adicionales del contenedor */
  style?: StyleProp<ViewStyle>;
}

export const Character = ({
  source,
  expression = 'Static',
  size = 220,
  isInteractive = true,
  onPress,
  style,
}: CharacterProps) => {
  const scaleAnim = useRef(new Animated.Value(1)).current;

  const imageSource = source || CHARACTER_EXPRESSIONS[expression] || CHARACTER_EXPRESSIONS.Static;

  const handlePress = () => {
    if (!isInteractive) return;

    // Elastic bounce feedback for engaging children
    Animated.sequence([
      Animated.timing(scaleAnim, {
        toValue: 0.9,
        duration: 100,
        useNativeDriver: true,
      }),
      Animated.spring(scaleAnim, {
        toValue: 1.1,
        friction: 3,
        tension: 140,
        useNativeDriver: true,
      }),
      Animated.spring(scaleAnim, {
        toValue: 1,
        friction: 4,
        tension: 100,
        useNativeDriver: true,
      }),
    ]).start();

    onPress?.();
  };

  const content = (
    <Animated.Image
      source={imageSource}
      resizeMode="contain"
      accessibilityRole="image"
      accessibilityLabel={`Avatar con expresión ${expression}`}
      style={[
        styles.character,
        {
          width: size,
          height: size,
          transform: [{ scale: scaleAnim }],
        },
      ]}
    />
  );

  if (!isInteractive && !onPress) {
    return <Animated.View style={[styles.container, style]}>{content}</Animated.View>;
  }

  return (
    <Pressable
      onPress={handlePress}
      accessibilityRole="button"
      accessibilityLabel="Tocar al compañero de aventuras"
      style={({ pressed }) => [
        styles.container,
        pressed && styles.pressed,
        style,
      ]}
    >
      {content}
    </Pressable>
  );
};

const styles = StyleSheet.create({
  container: {
    alignItems: 'center',
    justifyContent: 'center',
  },
  character: {
    alignSelf: 'center',
  },
  pressed: {
    opacity: 0.95,
  },
});