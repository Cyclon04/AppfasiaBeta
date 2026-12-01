import { Ionicons } from '@expo/vector-icons';
import { ReactNode, useMemo } from 'react';
import { Pressable, SafeAreaView, ScrollView, StyleSheet, View } from 'react-native';
import { useTheme } from '../../hooks/useTheme';
import { FONT_SIZE, RADIUS, SPACING } from '../../styles/theme';
import { AppText } from '../ui/AppText';
import { BottomBar } from './BottomBar';

interface Props {
  title: string;
  subtitle: string;
  activeRoute: string;
  mode?: 'kids' | 'parents';
  children: ReactNode;
  onBack?: () => void;
}

export function FeatureScreen({
  title,
  subtitle,
  activeRoute,
  mode = 'kids',
  children,
  onBack,
}: Props) {
  const { colors } = useTheme();
  const styles = useMemo(() => makeStyles(colors), [colors]);

  return (
    <SafeAreaView style={styles.safeArea}>
      <ScrollView
        contentContainerStyle={styles.content}
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.heading}>
          {onBack && (
            <View style={styles.backRow}>
              <Pressable
                onPress={onBack}
                style={styles.backBtn}
                accessibilityRole="button"
                accessibilityLabel="Volver atrás"
              >
                <Ionicons name="arrow-back" size={20} color={colors.primaryDark} />
                <AppText size={FONT_SIZE.sm} bold color={colors.primaryDark}>
                  Volver
                </AppText>
              </Pressable>
            </View>
          )}
          <AppText size={FONT_SIZE.xxl} bold color={colors.primaryDark}>
            {title}
          </AppText>
          <AppText size={FONT_SIZE.md} color={colors.textMuted} style={styles.subtitle}>
            {subtitle}
          </AppText>
        </View>
        <View style={styles.body}>{children}</View>
      </ScrollView>
      <BottomBar mode={mode} activeRoute={activeRoute} />
    </SafeAreaView>
  );
}

const makeStyles = (colors: ReturnType<typeof useTheme>['colors']) =>
  StyleSheet.create({
    safeArea: {
      flex: 1,
      backgroundColor: colors.background,
    },
    content: {
      flexGrow: 1,
      alignItems: 'center',
      paddingHorizontal: SPACING.lg,
      paddingTop: SPACING.xl,
      paddingBottom: SPACING.xl,
      gap: SPACING.xl,
    },
    heading: {
      width: '100%',
      maxWidth: 680,
      alignItems: 'center',
      gap: SPACING.xs,
    },
    backRow: {
      width: '100%',
      flexDirection: 'row',
      justifyContent: 'flex-start',
      marginBottom: SPACING.xs,
    },
    backBtn: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 6,
      paddingVertical: 6,
      paddingHorizontal: 12,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.surfaceAlt,
      borderWidth: 1,
      borderColor: colors.borderLight,
    },
    subtitle: {
      textAlign: 'center',
      lineHeight: 23,
    },
    body: {
      width: '100%',
      maxWidth: 680,
      gap: SPACING.md,
    },
  });
