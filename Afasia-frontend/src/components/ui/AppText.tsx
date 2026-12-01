import React from 'react';
import {
  StyleSheet,
  Text,
  TextProps,
} from 'react-native';
import { useTheme } from '../../hooks/useTheme';

interface AppTextProps extends TextProps {
  children: React.ReactNode;
  size?: number;
  bold?: boolean;
  color?: string;
}

export const AppText = ({
  children,
  size = 16,
  bold = false,
  color,
  style,
  ...props
}: AppTextProps) => {
  const { colors } = useTheme();
  const resolvedColor = color ?? colors.text;

  return (
    <Text
      {...props}
      style={[
        styles.text,
        {
          fontSize: size,
          fontWeight: bold ? '700' : '400',
          color: resolvedColor,
        },
        style,
      ]}
    >
      {children}
    </Text>
  );
};

const styles = StyleSheet.create({
  text: {
    fontFamily: 'System',
  },
});