import { useRouter } from 'expo-router';
import { useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  Image,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';

import { FloatingCharacter } from '../components/character/FloatingCharacter';
import { AppCard } from '../components/ui/AppCard';
import { AppText } from '../components/ui/AppText';

import { useAuth } from '../contexts/AuthContext';
import { useParentalLock } from '../contexts/ParentalLockContext';
import { useResponsive } from '../hooks/useResponsive';
import { useTheme } from '../hooks/useTheme';
import { ROUTES } from '../navigation/routes';
import { FONT_SIZE, RADIUS, SPACING } from '../styles/theme';

export default function LoginScreen() {
  const { isMobile, isDesktop, height } = useResponsive();
  const isCompactLandscape = !isMobile && !isDesktop && height < 600;
  const isHorizontalLayout = isDesktop || isCompactLandscape;
  const { colors } = useTheme();
  const router = useRouter();
  const { login, isAuthenticated, isLoading } = useAuth();
  const { unlockParentalZone } = useParentalLock();

  const styles = useMemo(() => makeStyles(colors), [colors]);

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (isAuthenticated) {
      unlockParentalZone();
      router.replace(ROUTES.PARENTS_HOME);
    }
  }, [isAuthenticated, router, unlockParentalZone]);

  const handleLogin = async () => {
    if (!email.trim() || !password.trim()) {
      setErrorMessage('Ingresa correo y contraseña.');
      return;
    }
    setErrorMessage(null);
    setIsSubmitting(true);
    try {
      await login({
        email: email.trim().toLowerCase(),
        password: password.trim(),
      });
      unlockParentalZone();
      router.replace(ROUTES.PARENTS_HOME);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Credenciales inválidas.';
      setErrorMessage(msg);
    } finally {
      setIsSubmitting(false);
    }
  };

  if (isLoading) {
    return (
      <SafeAreaView style={styles.safeArea}>
        <View style={styles.loadingContainer}>
          <ActivityIndicator size="large" color={colors.primary} />
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.safeArea}>
      <ScrollView
        contentContainerStyle={styles.container}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
      >
        <View
          style={[
            styles.content,
            isHorizontalLayout && styles.contentHorizontal,
            isDesktop ? styles.contentDesktop : isCompactLandscape && styles.contentCompact,
          ]}
        >
          <FloatingCharacter
            source={require('../assets/images/Static.png')}
            size={isMobile ? 180 : 220}
            duration={4200}
            floatDistance={7}
            scaleRange={1.015}
          />

          <AppCard style={[styles.card, isDesktop && styles.cardDesktop]}>
            <View style={styles.welcomeMark}>
              <Image
                source={require('../assets/images/avatar_generico.png')}
                style={styles.avatar}
                resizeMode="cover"
              />
            </View>
            <AppText
              size={isMobile ? 18 : 22}
              color={colors.text}
              style={styles.title}
            >
              ¡Qué gusto verte!
            </AppText>
            <AppText size={FONT_SIZE.sm} color={colors.textMuted} style={styles.subtitle}>
              Inicia sesión para continuar aprendiendo
            </AppText>

            {errorMessage && (
              <View style={styles.errorBox}>
                <AppText size={13} bold color={colors.danger} style={styles.errorText}>
                  {errorMessage}
                </AppText>
              </View>
            )}

            <TextInput
              style={styles.input}
              placeholder="Correo electrónico"
              placeholderTextColor={colors.textMuted}
              accessibilityLabel="Correo electrónico"
              value={email}
              onChangeText={setEmail}
              keyboardType="email-address"
              autoCapitalize="none"
            />

            <TextInput
              style={styles.input}
              placeholder="Contraseña"
              placeholderTextColor={colors.textMuted}
              accessibilityLabel="Contraseña"
              value={password}
              onChangeText={setPassword}
              secureTextEntry
            />

            <TouchableOpacity
              style={[styles.button, (isSubmitting || isLoading) && styles.buttonDisabled]}
              onPress={handleLogin}
              activeOpacity={0.8}
              accessibilityRole="button"
              accessibilityLabel="Entrar"
              disabled={isSubmitting || isLoading}
            >
              {isSubmitting || isLoading ? (
                <ActivityIndicator color={colors.textInverse} />
              ) : (
                <AppText size={FONT_SIZE.md} bold color={colors.textInverse}>
                  Entrar
                </AppText>
              )}
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.registerButton}
              onPress={() => router.push(ROUTES.REGISTER)}
            >
              <AppText size={13} color={colors.primaryDark} style={styles.registerText}>
                ¿No tienes cuenta? Regístrate como tutor
              </AppText>
            </TouchableOpacity>
          </AppCard>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const makeStyles = (colors: ReturnType<typeof useTheme>['colors']) =>
  StyleSheet.create({
    safeArea: {
      flex: 1,
      backgroundColor: colors.background,
    },
    loadingContainer: {
      flex: 1,
      justifyContent: 'center',
      alignItems: 'center',
    },
    container: {
      flexGrow: 1,
      backgroundColor: colors.background,
    },
    content: {
      flex: 1,
      justifyContent: 'center',
      alignItems: 'center',
      paddingHorizontal: SPACING.lg,
      gap: SPACING.lg,
      paddingVertical: SPACING.xl,
    },
    contentDesktop: {
      width: '70%',
      alignSelf: 'center',
    },
    contentCompact: {
      width: '92%',
      alignSelf: 'center',
    },
    contentHorizontal: {
      flexDirection: 'row',
      justifyContent: 'center',
      gap: SPACING.lg,
    },
    card: {
      width: '100%',
      maxWidth: 400,
      gap: SPACING.sm,
      backgroundColor: colors.surface,
      borderColor: colors.border,
      alignItems: 'stretch',
      padding: SPACING.lg,
    },
    cardDesktop: {
      width: 420,
      maxWidth: 460,
    },
    welcomeMark: {
      width: 64,
      height: 64,
      alignSelf: 'center',
      marginBottom: SPACING.xs,
      padding: 4,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.primaryLight,
    },
    avatar: {
      width: '100%',
      height: '100%',
      borderRadius: RADIUS.pill,
    },
    title: {
      textAlign: 'center',
      fontWeight: '800',
      marginBottom: 0,
    },
    subtitle: {
      textAlign: 'center',
      lineHeight: 21,
      marginBottom: SPACING.xs,
    },
    errorBox: {
      backgroundColor: colors.secondaryLight,
      padding: SPACING.sm,
      borderRadius: RADIUS.sm,
      borderWidth: 1,
      borderColor: colors.danger,
    },
    errorText: {
      textAlign: 'center',
    },
    input: {
      width: '100%',
      height: 52,
      borderWidth: 1.5,
      borderColor: colors.border,
      borderRadius: RADIUS.md,
      paddingHorizontal: SPACING.md,
      fontSize: FONT_SIZE.md,
      color: colors.text,
      backgroundColor: colors.surfaceAlt,
    },
    button: {
      width: '100%',
      height: 52,
      borderRadius: RADIUS.md,
      backgroundColor: colors.primary,
      justifyContent: 'center',
      alignItems: 'center',
      borderWidth: 1,
      borderColor: colors.primaryDark,
      shadowColor: colors.primaryDark,
      shadowOffset: { width: 0, height: 3 },
      shadowOpacity: 0.16,
      shadowRadius: 4,
      elevation: 2,
      marginTop: 10,
    },
    buttonDisabled: {
      opacity: 0.6,
    },
    registerButton: {
      marginTop: 8,
      paddingVertical: SPACING.xs,
      alignItems: 'center',
    },
    registerText: {
      textAlign: 'center',
      textDecorationLine: 'underline',
    },
  });