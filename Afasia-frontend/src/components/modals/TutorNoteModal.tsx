import { Ionicons } from '@expo/vector-icons';
import React, { useMemo, useState } from 'react';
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
import { patientService } from '../../services/api/patientService';
import { RADIUS, SPACING } from '../../styles/theme';
import { AppText } from '../ui/AppText';

interface TutorNoteModalProps {
  visible: boolean;
  patientId: string;
  onClose: () => void;
  onSuccess: () => void;
}

interface ContextTagItem {
  id: string;
  label: string;
  icon: keyof typeof Ionicons.glyphMap;
}

const AVAILABLE_CONTEXT_TAGS: ContextTagItem[] = [
  { id: 'DORMIO_BIEN', label: 'Durmió bien', icon: 'moon-outline' },
  { id: 'MOTIVADO', label: 'Motivado / Alegre', icon: 'sunny-outline' },
  { id: 'CANSANCIO', label: 'Cansancio / Sueño', icon: 'bed-outline' },
  { id: 'MAL_SUENO', label: 'Mal sueño anoche', icon: 'cloudy-night-outline' },
  { id: 'FIEBRE_LEVE', label: 'Fiebre leve', icon: 'thermometer-outline' },
  { id: 'ENFERMO', label: 'Enfermo / Resfriado', icon: 'medkit-outline' },
  { id: 'MALESTAR_FISICO', label: 'Malestar físico', icon: 'bandage-outline' },
  { id: 'ENTORNO_RUIDOSO', label: 'Entorno ruidoso', icon: 'volume-medium-outline' },
];

const AVAILABLE_MILESTONES: ContextTagItem[] = [
  { id: 'Pronunció perro y fonema rr', label: 'Pronunció la letra R / RR', icon: 'mic-outline' },
  { id: 'Armó frases de 4 palabras', label: 'Armó frases de 4 palabras', icon: 'chatbubble-outline' },
  { id: 'Pidió agua con palabras', label: 'Pidió agua con palabras', icon: 'water-outline' },
  { id: 'Nombró animales de granja', label: 'Nombró animales solo', icon: 'paw-outline' },
  { id: 'Pronunció sopa y fonema s', label: 'Pronunció el sonido /s/', icon: 'sparkles-outline' },
];

export function TutorNoteModal({
  visible,
  patientId,
  onClose,
  onSuccess,
}: TutorNoteModalProps) {
  const { colors } = useTheme();
  const styles = useMemo(() => makeStyles(colors), [colors]);

  const [selectedTags, setSelectedTags] = useState<string[]>(['DORMIO_BIEN']);
  const [selectedMilestones, setSelectedMilestones] = useState<string[]>([]);
  const [customMilestone, setCustomMilestone] = useState('');
  const [notes, setNotes] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const toggleContextTag = (tagId: string) => {
    setSelectedTags((prev) =>
      prev.includes(tagId) ? prev.filter((t) => t !== tagId) : [...prev, tagId]
    );
  };

  const toggleMilestone = (milestoneText: string) => {
    setSelectedMilestones((prev) =>
      prev.includes(milestoneText)
        ? prev.filter((m) => m !== milestoneText)
        : [...prev, milestoneText]
    );
  };

  const handleSubmit = async () => {
    setIsSubmitting(true);
    try {
      const milestonesToSubmit = [...selectedMilestones];
      if (customMilestone.trim().length > 0) {
        milestonesToSubmit.push(customMilestone.trim());
      }

      await patientService.postTutorNote(patientId, {
        tags: selectedTags,
        milestones: milestonesToSubmit,
        note: notes.trim() || undefined,
      });

      setSelectedTags([]);
      setSelectedMilestones([]);
      setCustomMilestone('');
      setNotes('');
      onSuccess();
      onClose();
    } catch (err) {
      console.warn('Error posting tutor note:', err);
      onClose();
    } finally {
      setIsSubmitting(false);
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
              Diario Clínico y Sondas de Hitos
            </AppText>
            <AppText size={12} color={colors.textMuted} style={styles.subtitle}>
              Informa el estado físico del niño (protegiendo su nivel con Inercia Clínica si está
              enfermo o cansado) y registra nuevos logros para que el CRE los valide con sondas
              en la siguiente sesión.
            </AppText>

            <View style={styles.section}>
              <AppText size={13} bold color={colors.primaryDark}>
                1. Condición física y contexto hoy:
              </AppText>
              <View style={styles.tagsContainer}>
                {AVAILABLE_CONTEXT_TAGS.map((tag) => {
                  const active = selectedTags.includes(tag.id);
                  return (
                    <Pressable
                      key={tag.id}
                      onPress={() => toggleContextTag(tag.id)}
                      style={[styles.tagPill, active && styles.tagPillActive]}
                      accessibilityRole="checkbox"
                      accessibilityState={{ checked: active }}
                    >
                      <View style={styles.pillRow}>
                        <Ionicons
                          name={tag.icon}
                          size={14}
                          color={active ? colors.textInverse : colors.primaryDark}
                        />
                        <AppText
                          size={12}
                          bold={active}
                          color={active ? colors.textInverse : colors.text}
                        >
                          {tag.label}
                        </AppText>
                      </View>
                    </Pressable>
                  );
                })}
              </View>
            </View>

            <View style={styles.section}>
              <AppText size={13} bold color={colors.primaryDark}>
                2. Hitos observados en casa (Sondas para próxima sesión):
              </AppText>
              <View style={styles.tagsContainer}>
                {AVAILABLE_MILESTONES.map((milestone) => {
                  const active = selectedMilestones.includes(milestone.id);
                  return (
                    <Pressable
                      key={milestone.id}
                      onPress={() => toggleMilestone(milestone.id)}
                      style={[styles.milestonePill, active && styles.milestonePillActive]}
                      accessibilityRole="checkbox"
                      accessibilityState={{ checked: active }}
                    >
                      <View style={styles.pillRow}>
                        <Ionicons
                          name={milestone.icon}
                          size={14}
                          color={active ? colors.textInverse : colors.success}
                        />
                        <AppText
                          size={12}
                          bold={active}
                          color={active ? colors.textInverse : colors.text}
                        >
                          {milestone.label}
                        </AppText>
                      </View>
                    </Pressable>
                  );
                })}
              </View>
              <TextInput
                style={styles.singleInput}
                placeholder="Otro hito específico (ej. Hoy dijo 'coche' claro)"
                placeholderTextColor={colors.textMuted}
                value={customMilestone}
                onChangeText={setCustomMilestone}
              />
            </View>

            <View style={styles.section}>
              <AppText size={13} bold color={colors.primaryDark}>
                3. Observaciones adicionales para el terapeuta virtual:
              </AppText>
              <TextInput
                style={styles.input}
                placeholder="Escribe aquí cualquier detalle relevante sobre su descanso o ánimo..."
                placeholderTextColor={colors.textMuted}
                multiline
                numberOfLines={3}
                value={notes}
                onChangeText={setNotes}
              />
            </View>

            <View style={styles.buttonRow}>
              <Pressable
                disabled={isSubmitting}
                style={[styles.btn, styles.cancelBtn]}
                onPress={onClose}
              >
                <AppText size={14} bold color={colors.textMuted}>
                  Cancelar
                </AppText>
              </Pressable>
              <Pressable
                disabled={isSubmitting}
                style={[styles.btn, styles.submitBtn]}
                onPress={handleSubmit}
              >
                {isSubmitting ? (
                  <ActivityIndicator color={colors.textInverse} size="small" />
                ) : (
                  <AppText size={14} bold color={colors.textInverse}>
                    Guardar Diario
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
      maxWidth: 480,
      maxHeight: '90%',
      backgroundColor: colors.surface,
      borderRadius: RADIUS.lg,
      padding: SPACING.lg,
      shadowColor: colors.shadowColor,
      shadowOffset: { width: 0, height: 6 },
      shadowOpacity: 0.15,
      shadowRadius: 10,
      elevation: 5,
    },
    scrollContent: {
      gap: SPACING.md,
    },
    title: {
      textAlign: 'center',
    },
    subtitle: {
      textAlign: 'center',
      lineHeight: 18,
    },
    section: {
      gap: SPACING.xs,
    },
    tagsContainer: {
      flexDirection: 'row',
      flexWrap: 'wrap',
      gap: SPACING.xs,
    },
    pillRow: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 5,
    },
    tagPill: {
      paddingHorizontal: SPACING.sm,
      paddingVertical: 6,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.surfaceAlt,
      borderWidth: 1,
      borderColor: colors.border,
    },
    tagPillActive: {
      backgroundColor: colors.primary,
      borderColor: colors.primaryDark,
    },
    milestonePill: {
      paddingHorizontal: SPACING.sm,
      paddingVertical: 6,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.surfaceAlt,
      borderWidth: 1,
      borderColor: colors.border,
    },
    milestonePillActive: {
      backgroundColor: colors.success,
      borderColor: colors.success,
    },
    singleInput: {
      width: '100%',
      height: 42,
      borderWidth: 1.5,
      borderColor: colors.border,
      borderRadius: RADIUS.md,
      paddingHorizontal: SPACING.sm,
      fontSize: 13,
      color: colors.text,
      backgroundColor: colors.surfaceAlt,
      marginTop: 4,
    },
    input: {
      width: '100%',
      minHeight: 70,
      borderWidth: 1.5,
      borderColor: colors.border,
      borderRadius: RADIUS.md,
      padding: SPACING.sm,
      textAlignVertical: 'top',
      fontSize: 13,
      color: colors.text,
      backgroundColor: colors.surfaceAlt,
    },
    buttonRow: {
      flexDirection: 'row',
      gap: SPACING.sm,
      width: '100%',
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
    submitBtn: {
      backgroundColor: colors.primary,
    },
  });
