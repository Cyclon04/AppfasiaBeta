import { Ionicons } from '@expo/vector-icons';
import * as LocalAuthentication from 'expo-local-authentication';
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Modal,
  Platform,
  Pressable,
  StyleSheet,
  TextInput,
  View,
} from 'react-native';
import { useAuth } from '../../contexts/AuthContext';
import { useParentalLock } from '../../contexts/ParentalLockContext';
import { useTheme } from '../../hooks/useTheme';
import { authService } from '../../services/api/authService';
import { FONT_SIZE, RADIUS, SPACING } from '../../styles/theme';
import { AppText } from '../ui/AppText';

export interface ParentalGateModalProps {
  visible: boolean;
  onSuccess: () => void;
  onCancel: () => void;
  title?: string;
  description?: string;
}

export function ParentalGateModal({
  visible,
  onSuccess,
  onCancel,
  title = 'Zona para Padres',
  description = 'Control parental activo. Identifícate como tutor para continuar.',
}: ParentalGateModalProps) {
  const { colors } = useTheme();
  const { guardian } = useAuth();
  const { unlockParentalZone } = useParentalLock();
  const styles = useMemo(() => makeStyles(colors), [colors]);

  const [isBiometricSupported, setIsBiometricSupported] = useState(false);
  const [biometricType, setBiometricType] = useState<string>('Biometría');
  const [isBiometricPrompting, setIsBiometricPrompting] = useState(false);
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [isVerifying, setIsVerifying] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const isVerifyingRef = useRef(false);

  const checkBiometrics = useCallback(async (): Promise<boolean> => {
    if (Platform.OS === 'web') return false;
    try {
      const hasHardware = await LocalAuthentication.hasHardwareAsync();
      const isEnrolled = await LocalAuthentication.isEnrolledAsync();
      if (hasHardware && isEnrolled) {
        setIsBiometricSupported(true);
        const types = await LocalAuthentication.supportedAuthenticationTypesAsync();
        if (types.includes(LocalAuthentication.AuthenticationType.FACIAL_RECOGNITION)) {
          setBiometricType('Face ID');
        } else if (types.includes(LocalAuthentication.AuthenticationType.FINGERPRINT)) {
          setBiometricType('Huella dactilar');
        } else {
          setBiometricType('Biometría');
        }
        return true;
      }
      setIsBiometricSupported(false);
      return false;
    } catch {
      setIsBiometricSupported(false);
      return false;
    }
  }, []);

  const triggerBiometricAuth = useCallback(async () => {
    if (Platform.OS === 'web') return;
    setIsBiometricPrompting(true);
    setErrorMessage(null);
    try {
      const result = await LocalAuthentication.authenticateAsync({
        promptMessage: 'Identifícate como tutor para acceder al Modo Padres',
        cancelLabel: 'Usar contraseña',
        fallbackLabel: 'Usar contraseña',
        disableDeviceFallback: false,
      });

      if (result.success) {
        unlockParentalZone();
        onSuccess();
      } else if (
        result.error &&
        result.error !== 'user_cancel' &&
        result.error !== 'app_cancel' &&
        result.error !== 'system_cancel'
      ) {
        setErrorMessage('Autenticación biométrica no completada. Ingresa tu contraseña.');
      }
    } catch {
      setErrorMessage('Error al verificar biometría. Por favor usa tu contraseña.');
    } finally {
      setIsBiometricPrompting(false);
    }
  }, [unlockParentalZone, onSuccess]);

  useEffect(() => {
    if (visible) {
      setPassword('');
      setShowPassword(false);
      setErrorMessage(null);
      setIsVerifying(false);
      if (Platform.OS !== 'web') {
        void checkBiometrics().then((supported) => {
          if (supported) {
            void triggerBiometricAuth();
          }
        });
      }
    }
  }, [visible, checkBiometrics, triggerBiometricAuth]);

  const handleVerifyPassword = async () => {
    if (isVerifyingRef.current) return;
    if (!password.trim()) {
      setErrorMessage('Ingresa la contraseña de tu cuenta de tutor.');
      return;
    }

    setErrorMessage(null);
    setIsVerifying(true);
    isVerifyingRef.current = true;

    try {
      const verified = await authService.verifyPassword(password.trim(), guardian?.email);
      if (verified) {
        setPassword('');
        unlockParentalZone();
        onSuccess();
      } else {
        setErrorMessage('Contraseña incorrecta. Por favor verifica tus credenciales.');
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Error al verificar contraseña.';
      setErrorMessage(msg);
    } finally {
      setIsVerifying(false);
      isVerifyingRef.current = false;
    }
  };

  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onCancel}>
      <View style={styles.backdrop}>
        <View style={styles.card}>
          <View style={styles.iconCircle}>
            <Ionicons name="shield-checkmark" size={26} color={colors.primary} />
          </View>

          <AppText size={18} bold color={colors.text} style={styles.title}>
            {title}
          </AppText>
          <AppText size={13} color={colors.textMuted} style={styles.subtitle}>
            {description}
          </AppText>

          {guardian && (
            <View style={styles.guardianBadge}>
              <Ionicons name="person-circle-outline" size={16} color={colors.primaryDark} />
              <AppText size={12} bold color={colors.primaryDark} numberOfLines={1}>
                {guardian.full_name || guardian.email}
              </AppText>
            </View>
          )}

          {isBiometricSupported && (
            <Pressable
              style={({ pressed }) => [
                styles.biometricBtn,
                pressed && styles.pressed,
                isBiometricPrompting && styles.btnDisabled,
              ]}
              onPress={triggerBiometricAuth}
              disabled={isBiometricPrompting || isVerifying}
              accessibilityRole="button"
              accessibilityLabel={`Autenticar con ${biometricType}`}
            >
              <Ionicons
                name={biometricType === 'Face ID' ? 'scan-outline' : 'finger-print-outline'}
                size={22}
                color={colors.primaryDark}
              />
              <AppText size={14} bold color={colors.primaryDark}>
                {isBiometricPrompting ? 'Verificando...' : `Acceder con ${biometricType}`}
              </AppText>
            </Pressable>
          )}

          {isBiometricSupported && (
            <View style={styles.separatorRow}>
              <View style={styles.separatorLine} />
              <AppText size={11} color={colors.textMuted} style={styles.separatorText}>
                o usa tu contraseña
              </AppText>
              <View style={styles.separatorLine} />
            </View>
          )}

          <View style={styles.inputWrapper}>
            <TextInput
              style={[styles.input, errorMessage ? styles.inputError : null]}
              placeholder="Contraseña de tutor"
              placeholderTextColor={colors.textMuted}
              secureTextEntry={!showPassword}
              value={password}
              onChangeText={(text) => {
                setPassword(text);
                if (errorMessage) setErrorMessage(null);
              }}
              onSubmitEditing={handleVerifyPassword}
              autoCapitalize="none"
              autoCorrect={false}
              autoFocus={Platform.OS === 'web' || !isBiometricSupported}
            />
            <Pressable
              style={styles.eyeBtn}
              onPress={() => setShowPassword((prev) => !prev)}
              accessibilityRole="button"
              accessibilityLabel={showPassword ? 'Ocultar contraseña' : 'Ver contraseña'}
            >
              <Ionicons
                name={showPassword ? 'eye-off-outline' : 'eye-outline'}
                size={20}
                color={colors.textMuted}
              />
            </Pressable>
          </View>

          {errorMessage && (
            <View style={styles.errorBox}>
              <Ionicons name="alert-circle-outline" size={16} color={colors.danger} />
              <AppText size={12} bold color={colors.danger} style={styles.errorText}>
                {errorMessage}
              </AppText>
            </View>
          )}

          <View style={styles.buttonRow}>
            <Pressable
              style={[styles.btn, styles.cancelBtn]}
              onPress={() => {
                setPassword('');
                setErrorMessage(null);
                onCancel();
              }}
              disabled={isVerifying}
              accessibilityRole="button"
              accessibilityLabel="Cancelar salida"
            >
              <AppText size={14} bold color={colors.textMuted}>
                Cancelar
              </AppText>
            </Pressable>
            <Pressable
              style={[
                styles.btn,
                styles.confirmBtn,
                (!password.trim() || isVerifying) && styles.btnDisabled,
              ]}
              onPress={handleVerifyPassword}
              disabled={!password.trim() || isVerifying}
              accessibilityRole="button"
              accessibilityLabel="Desbloquear y salir"
            >
              {isVerifying ? (
                <ActivityIndicator size="small" color={colors.textInverse} />
              ) : (
                <AppText size={14} bold color={colors.textInverse}>
                  Desbloquear
                </AppText>
              )}
            </Pressable>
          </View>
        </View>
      </View>
    </Modal>
  );
}

const makeStyles = (colors: ReturnType<typeof useTheme>['colors']) =>
  StyleSheet.create({
    backdrop: {
      flex: 1,
      backgroundColor: 'rgba(0, 0, 0, 0.6)',
      justifyContent: 'center',
      alignItems: 'center',
      padding: SPACING.lg,
    },
    card: {
      width: '100%',
      maxWidth: 390,
      backgroundColor: colors.surface,
      borderRadius: RADIUS.lg,
      padding: SPACING.xl,
      alignItems: 'center',
      gap: SPACING.sm,
      shadowColor: colors.shadowColor,
      shadowOffset: { width: 0, height: 6 },
      shadowOpacity: 0.16,
      shadowRadius: 12,
      elevation: 6,
    },
    iconCircle: {
      width: 52,
      height: 52,
      borderRadius: 26,
      backgroundColor: colors.primaryLight,
      justifyContent: 'center',
      alignItems: 'center',
      marginBottom: 2,
    },
    title: {
      textAlign: 'center',
    },
    subtitle: {
      textAlign: 'center',
      lineHeight: 18,
      paddingHorizontal: SPACING.sm,
    },
    guardianBadge: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 6,
      paddingHorizontal: SPACING.md,
      paddingVertical: 5,
      backgroundColor: colors.primaryLight,
      borderRadius: RADIUS.pill,
      maxWidth: '90%',
      marginVertical: 4,
    },
    biometricBtn: {
      width: '100%',
      height: 48,
      borderRadius: RADIUS.md,
      borderWidth: 1.5,
      borderColor: colors.primary,
      backgroundColor: colors.primaryLight,
      flexDirection: 'row',
      justifyContent: 'center',
      alignItems: 'center',
      gap: SPACING.sm,
      marginTop: 4,
    },
    separatorRow: {
      flexDirection: 'row',
      alignItems: 'center',
      width: '100%',
      marginVertical: 4,
      gap: SPACING.sm,
    },
    separatorLine: {
      flex: 1,
      height: 1,
      backgroundColor: colors.borderLight,
    },
    separatorText: {
      textTransform: 'uppercase',
      fontSize: 10,
    },
    inputWrapper: {
      width: '100%',
      position: 'relative',
      justifyContent: 'center',
      marginTop: 2,
    },
    input: {
      width: '100%',
      height: 48,
      borderWidth: 1.5,
      borderColor: colors.border,
      borderRadius: RADIUS.md,
      paddingHorizontal: SPACING.md,
      paddingRight: 44,
      fontSize: FONT_SIZE.md,
      color: colors.text,
      backgroundColor: colors.surfaceAlt,
    },
    inputError: {
      borderColor: colors.danger,
      backgroundColor: colors.secondaryLight,
    },
    eyeBtn: {
      position: 'absolute',
      right: 12,
      height: 48,
      justifyContent: 'center',
      alignItems: 'center',
    },
    errorBox: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 6,
      width: '100%',
      backgroundColor: colors.secondaryLight,
      paddingHorizontal: SPACING.sm,
      paddingVertical: 6,
      borderRadius: RADIUS.sm,
      borderWidth: 1,
      borderColor: colors.danger,
    },
    errorText: {
      flex: 1,
      fontSize: 11,
      lineHeight: 15,
    },
    buttonRow: {
      flexDirection: 'row',
      gap: SPACING.sm,
      width: '100%',
      marginTop: SPACING.sm,
    },
    btn: {
      flex: 1,
      height: 46,
      borderRadius: RADIUS.md,
      justifyContent: 'center',
      alignItems: 'center',
    },
    cancelBtn: {
      backgroundColor: colors.surfaceAlt,
      borderWidth: 1,
      borderColor: colors.border,
    },
    confirmBtn: {
      backgroundColor: colors.primary,
    },
    btnDisabled: {
      opacity: 0.55,
    },
    pressed: {
      opacity: 0.8,
      transform: [{ scale: 0.98 }],
    },
  });
