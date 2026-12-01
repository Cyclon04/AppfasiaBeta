import { Ionicons } from '@expo/vector-icons';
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
import { Patient, PatientCreateRequest, PatientUpdateRequest } from '../../types/auth';
import { AppText } from '../ui/AppText';

interface PatientFormModalProps {
  visible: boolean;
  editingPatient?: Patient | null;
  onClose: () => void;
  onCreate: (data: PatientCreateRequest) => Promise<Patient>;
  onUpdate: (patientId: string, data: PatientUpdateRequest) => Promise<Patient>;
}

export function suggestClinicalStartingLevel(ageYears: number): number {
  if (ageYears < 3.0) return 1;
  if (ageYears < 5.0) return 2;
  if (ageYears < 7.0) return 3;
  if (ageYears < 9.0) return 4;
  return 5;
}

export function PatientFormModal({
  visible,
  editingPatient,
  onClose,
  onCreate,
  onUpdate,
}: PatientFormModalProps) {
  const { colors } = useTheme();
  const styles = useMemo(() => makeStyles(colors), [colors]);

  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [birthDate, setBirthDate] = useState('');
  const [calculatedAge, setCalculatedAge] = useState<number | null>(null);
  const [initialLevel, setInitialLevel] = useState<number>(1);
  const [avatarId, setAvatarId] = useState('avatar_explorer');
  const [diagnosisNotes, setDiagnosisNotes] = useState('');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  const isEditMode = Boolean(editingPatient);

  const computeAgeAndLevel = (dateStr: string) => {
    const clean = dateStr.trim();
    if (/^\d{4}-\d{2}-\d{2}$/.test(clean)) {
      const dt = new Date(clean);
      if (!Number.isNaN(dt.getTime())) {
        const ageYears = (Date.now() - dt.getTime()) / (365.25 * 86400 * 1000);
        if (ageYears >= 0 && ageYears <= 18) {
          const roundedAge = Math.floor(ageYears);
          setCalculatedAge(roundedAge);
          const lvl = suggestClinicalStartingLevel(ageYears);
          setInitialLevel(lvl);
          return;
        }
      }
    }
    setCalculatedAge(null);
  };

  useEffect(() => {
    if (!visible) return;
    setErrorMsg(null);
    if (editingPatient) {
      setFirstName(editingPatient.first_name || '');
      setLastName(editingPatient.last_name || '');
      setBirthDate(editingPatient.birth_date || '');
      setInitialLevel(editingPatient.current_level || 1);
      setAvatarId(editingPatient.avatar_id || 'avatar_explorer');
      setDiagnosisNotes(
        editingPatient.diagnosis_notes || editingPatient.clinical_diagnosis || ''
      );
      if (editingPatient.birth_date) {
        computeAgeAndLevel(editingPatient.birth_date);
      } else {
        setCalculatedAge(editingPatient.age_years || null);
      }
    } else {
      setFirstName('');
      setLastName('');
      setBirthDate('2022-06-15');
      setAvatarId('avatar_explorer');
      setDiagnosisNotes('');
      computeAgeAndLevel('2022-06-15');
    }
  }, [visible, editingPatient]);

  const handleBirthDateChange = (val: string) => {
    setBirthDate(val);
    computeAgeAndLevel(val);
  };

  const handleSave = async () => {
    setErrorMsg(null);
    if (!firstName.trim()) {
      setErrorMsg('Por favor ingresa el nombre del infante.');
      return;
    }

    const cleanDate = birthDate.trim();
    if (cleanDate) {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(cleanDate)) {
        setErrorMsg('La fecha de nacimiento debe tener formato AAAA-MM-DD (ej. 2022-06-15).');
        return;
      }
      const parsed = new Date(cleanDate);
      const ageYears = (Date.now() - parsed.getTime()) / (365.25 * 86400 * 1000);
      if (Number.isNaN(parsed.getTime()) || ageYears < 0 || ageYears > 18) {
        setErrorMsg('La fecha de nacimiento debe corresponder a un paciente pediátrico (0 a 18 años).');
        return;
      }
    }

    setIsSaving(true);
    try {
      if (isEditMode && editingPatient) {
        await onUpdate(editingPatient.patient_id, {
          first_name: firstName.trim(),
          last_name: (lastName || 'Paciente').trim(),
          birth_date: cleanDate || undefined,
          avatar_id: avatarId,
          diagnosis_notes: diagnosisNotes.trim() || undefined,
        });
      } else {
        await onCreate({
          first_name: firstName.trim(),
          last_name: (lastName || 'Paciente').trim(),
          birth_date: cleanDate || undefined,
          initial_level: initialLevel,
          avatar_id: avatarId,
          diagnosis_notes: diagnosisNotes.trim() || undefined,
        });
      }
      onClose();
    } catch (err: any) {
      setErrorMsg(err?.message || 'No se pudo guardar el perfil del infante.');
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
              {isEditMode ? 'Editar Perfil del Infante' : 'Agregar Infante'}
            </AppText>

            <View style={styles.field}>
              <AppText size={12} bold color={colors.primaryDark}>
                Nombre *
              </AppText>
              <TextInput
                style={styles.input}
                placeholder="Ej. Mateo"
                placeholderTextColor={colors.textMuted}
                value={firstName}
                onChangeText={setFirstName}
              />
            </View>

            <View style={styles.field}>
              <AppText size={12} bold color={colors.primaryDark}>
                Apellido
              </AppText>
              <TextInput
                style={styles.input}
                placeholder="Ej. Gómez"
                placeholderTextColor={colors.textMuted}
                value={lastName}
                onChangeText={setLastName}
              />
            </View>

            <View style={styles.field}>
              <AppText size={12} bold color={colors.primaryDark}>
                Fecha de Nacimiento (AAAA-MM-DD)
              </AppText>
              <TextInput
                style={styles.input}
                placeholder="2022-06-15"
                placeholderTextColor={colors.textMuted}
                value={birthDate}
                onChangeText={handleBirthDateChange}
              />
            </View>

            {!isEditMode && (
              <View style={styles.field}>
                <AppText size={12} bold color={colors.primaryDark}>
                  Nivel Clínico Asignado
                </AppText>
                <View style={styles.levelAutoCard}>
                  <View style={styles.levelBadge}>
                    <AppText size={16} bold color={colors.textInverse}>
                      Nivel {initialLevel}
                    </AppText>
                  </View>
                  <View style={styles.levelInfoText}>
                    <AppText size={13} bold color={colors.text}>
                      {calculatedAge !== null
                        ? `Asignado automáticamente (${calculatedAge} años)`
                        : 'Calculado según fecha de nacimiento'}
                    </AppText>
                    <AppText size={11} color={colors.textMuted}>
                      Se ajusta de forma adaptativa según el progreso y evaluación.
                    </AppText>
                  </View>
                </View>
              </View>
            )}

            <View style={styles.field}>
              <AppText size={12} bold color={colors.primaryDark}>
                Notas Fonoaudiológicas Previas (Opcional)
              </AppText>
              <TextInput
                style={[styles.input, styles.multilineInput]}
                placeholder="Ej. Dislalia leve en fonemas vibrantes, buena comprensión receptiva."
                placeholderTextColor={colors.textMuted}
                multiline
                numberOfLines={3}
                value={diagnosisNotes}
                onChangeText={setDiagnosisNotes}
              />
            </View>

            {errorMsg && (
              <AppText size={12} bold color={colors.warning} style={styles.errorText}>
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
                    {isEditMode ? 'Guardar Cambios' : 'Crear Perfil'}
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
      gap: 4,
    },
    input: {
      width: '100%',
      height: 44,
      borderWidth: 1.5,
      borderColor: colors.border,
      borderRadius: RADIUS.md,
      paddingHorizontal: SPACING.sm,
      fontSize: 14,
      color: colors.text,
      backgroundColor: colors.surfaceAlt,
    },
    multilineInput: {
      height: 76,
      paddingTop: SPACING.sm,
      textAlignVertical: 'top',
    },
    levelAutoCard: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.sm,
      padding: SPACING.sm,
      borderRadius: RADIUS.md,
      backgroundColor: colors.surfaceAlt,
      borderWidth: 1,
      borderColor: colors.border,
    },
    levelBadge: {
      paddingHorizontal: SPACING.md,
      paddingVertical: 6,
      borderRadius: RADIUS.md,
      backgroundColor: colors.primary,
      alignItems: 'center',
      justifyContent: 'center',
    },
    levelInfoText: {
      flex: 1,
      gap: 2,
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
    saveBtn: {
      backgroundColor: colors.primary,
    },
  });
