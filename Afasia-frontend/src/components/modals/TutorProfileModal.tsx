import React, { useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  TextInput,
  View,
} from 'react-native';

import { useTheme } from '../../hooks/useTheme';
import { RADIUS, SPACING } from '../../styles/theme';
import { Guardian, GuardianUpdateRequest } from '../../types/auth';
import { AppText } from '../ui/AppText';

interface TutorProfileModalProps {
  visible: boolean;
  guardian: Guardian | null;
  onClose: () => void;
  onSave: (data: GuardianUpdateRequest) => Promise<Guardian>;
}

export function TutorProfileModal({
  visible,
  guardian,
  onClose,
  onSave,
}: TutorProfileModalProps) {
  const { colors } = useTheme();
  const styles = useMemo(() => makeStyles(colors), [colors]);

  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    if (!visible) return;
    setErrorMsg(null);
    setFullName(guardian?.full_name || '');
    setEmail(guardian?.email || '');
    setPhone(guardian?.phone || '');
    setCurrentPassword('');
    setNewPassword('');
  }, [visible, guardian]);

  const handleSave = async () => {
    setErrorMsg(null);
    const cleanName = fullName.trim();
    const cleanEmail = email.trim().toLowerCase();

    if (cleanName.length < 2) {
      setErrorMsg('Por favor ingresa tu nombre completo (mínimo 2 caracteres).');
      return;
    }
    if (!cleanEmail || !cleanEmail.includes('@')) {
      setErrorMsg('Por favor ingresa un correo electrónico válido.');
      return;
    }

    if (newPassword.trim()) {
      if (newPassword.trim().length < 6) {
        setErrorMsg('La nueva contraseña debe tener al menos 6 caracteres.');
        return;
      }
      if (!currentPassword.trim()) {
        setErrorMsg('Ingresa tu contraseña actual para confirmar el cambio.');
        return;
      }
    }

    const payload: GuardianUpdateRequest = {
      full_name: cleanName,
      email: cleanEmail,
      phone: phone.trim(),
    };
    if (newPassword.trim()) {
      payload.current_password = currentPassword.trim();
      payload.new_password = newPassword.trim();
    }

    setIsSaving(true);
    try {
      await onSave(payload);
      onClose();
    } catch (err: any) {
      const detail =
        err?.response?.data?.detail ||
        err?.message ||
        'No se pudieron guardar los cambios del perfil.';
      setErrorMsg(String(detail));
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <View style={styles.backdrop}>
        <View style={styles.card}>
          <ScrollView
            showsVerticalScrollIndicator={false}
            contentContainerStyle={styles.scrollContent}
          >
            <AppText size={18} bold color={colors.text} style={styles.title}>
              Perfil del Padre / Tutor
            </AppText>

            <View style={styles.field}>
              <AppText size={12} bold color={colors.primaryDark}>
                Nombre completo *
              </AppText>
              <TextInput
                style={styles.input}
                placeholder="Ej. Carlos Gómez"
                placeholderTextColor={colors.textMuted}
                value={fullName}
                onChangeText={setFullName}
              />
            </View>

            <View style={styles.field}>
              <AppText size={12} bold color={colors.primaryDark}>
                Correo electrónico *
              </AppText>
              <TextInput
                style={styles.input}
                placeholder="correo@ejemplo.com"
                placeholderTextColor={colors.textMuted}
                keyboardType="email-address"
                autoCapitalize="none"
                value={email}
                onChangeText={setEmail}
              />
            </View>

            <View style={styles.field}>
              <AppText size={12} bold color={colors.primaryDark}>
                Teléfono (Opcional)
              </AppText>
              <TextInput
                style={styles.input}
                placeholder="Ej. +52 55 1234 5678"
                placeholderTextColor={colors.textMuted}
                keyboardType="phone-pad"
                value={phone}
                onChangeText={setPhone}
              />
            </View>

            <View style={styles.sectionDivider} />

            <AppText size={13} bold color={colors.text}>
              Cambiar contraseña (Opcional)
            </AppText>

            <View style={styles.field}>
              <AppText size={12} bold color={colors.primaryDark}>
                Contraseña actual
              </AppText>
              <TextInput
                style={styles.input}
                placeholder="Tu contraseña actual"
                placeholderTextColor={colors.textMuted}
                secureTextEntry
                value={currentPassword}
                onChangeText={setCurrentPassword}
              />
            </View>

            <View style={styles.field}>
              <AppText size={12} bold color={colors.primaryDark}>
                Nueva contraseña
              </AppText>
              <TextInput
                style={styles.input}
                placeholder="Mínimo 6 caracteres"
                placeholderTextColor={colors.textMuted}
                secureTextEntry
                value={newPassword}
                onChangeText={setNewPassword}
              />
            </View>

            {errorMsg && (
              <AppText size={12} bold color={colors.danger} style={styles.errorText}>
                {errorMsg}
              </AppText>
            )}

            <View style={styles.buttonRow}>
              <Pressable
                disabled={isSaving}
                style={[styles.btn, styles.cancelBtn]}
                onPress={onClose}
              >
                <AppText size={14} bold color={colors.textMuted}>
                  Cancelar
                </AppText>
              </Pressable>
              <Pressable
                disabled={isSaving}
                style={[styles.btn, styles.saveBtn]}
                onPress={handleSave}
              >
                {isSaving ? (
                  <ActivityIndicator color={colors.textInverse} size="small" />
                ) : (
                  <AppText size={14} bold color={colors.textInverse}>
                    Guardar cambios
                  </AppText>
                )}
              </Pressable>
            </View>
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
}

const makeStyles = (colors: ReturnType<typeof useTheme>['colors']) =>
  StyleSheet.create({
    backdrop: {
      flex: 1,
      backgroundColor: 'rgba(0, 0, 0, 0.55)',
      justifyContent: 'center',
      alignItems: 'center',
      padding: SPACING.md,
    },
    card: {
      width: '100%',
      maxWidth: 460,
      maxHeight: '90%',
      backgroundColor: colors.surface,
      borderRadius: RADIUS.lg,
      padding: SPACING.lg,
    },
    scrollContent: {
      gap: SPACING.md,
    },
    title: {
      textAlign: 'center',
    },
    field: {
      gap: 6,
    },
    input: {
      width: '100%',
      height: 44,
      borderWidth: 1.5,
      borderColor: colors.border,
      borderRadius: RADIUS.md,
      paddingHorizontal: SPACING.md,
      color: colors.text,
      backgroundColor: colors.surfaceAlt,
      fontSize: 14,
    },
    sectionDivider: {
      height: 1,
      backgroundColor: colors.borderLight,
      marginVertical: 2,
    },
    errorText: {
      textAlign: 'center',
    },
    buttonRow: {
      flexDirection: 'row',
      gap: SPACING.sm,
      marginTop: SPACING.xs,
    },
    btn: {
      flex: 1,
      height: 44,
      borderRadius: RADIUS.md,
      alignItems: 'center',
      justifyContent: 'center',
    },
    cancelBtn: {
      backgroundColor: colors.surfaceAlt,
      borderWidth: 1,
      borderColor: colors.border,
    },
    saveBtn: {
      backgroundColor: colors.primary,
    },
  });
