import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import React, { useMemo, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { FeatureScreen } from '../components/layout/FeatureScreen';
import { AppCard } from '../components/ui/AppCard';
import { AppText } from '../components/ui/AppText';
import { ParentalRouteGuard } from '../contexts/ParentalLockContext';
import { useTheme } from '../hooks/useTheme';
import { ROUTES } from '../navigation/routes';
import { FONT_SIZE, RADIUS, SPACING } from '../styles/theme';

interface GuideTopic {
  id: string;
  icon: keyof typeof Ionicons.glyphMap;
  title: string;
  summary: string;
  details: string[];
  accent: 'primary' | 'secondary' | 'warning' | 'success';
}

const GUIDE_TOPICS: GuideTopic[] = [
  {
    id: 'voice-snr',
    icon: 'mic',
    title: 'Actividades de voz y ambiente acústico',
    summary: 'Cómo preparar el espacio para ejercicios vocales.',
    details: [
      'Busca una habitación tranquila sin televisión o música de fondo.',
      'La aplicación mide el ruido ambiental antes de activar el micrófono. Si hay ruido elevado, adapta la actividad a selección táctil automáticamente para evitar frustración.',
      'Anima al niño a hablar a su ritmo natural, sin exigir perfección articulatoria.',
    ],
    accent: 'primary',
  },
  {
    id: 'aap-dosage',
    icon: 'time',
    title: 'Dosificación diaria saludable',
    summary: 'Por qué las sesiones duran entre 15 y 25 minutos al día.',
    details: [
      'Siguiendo lineamientos pediátricos de la American Academy of Pediatrics (AAP), Niveles 1 y 2 tienen un tope de 15 minutos diarios, y Niveles 3 a 5 de 25 minutos.',
      'Al completar el tiempo diario, el personaje entra en descanso hasta el día siguiente para proteger la higiene visual y consolidar el aprendizaje.',
    ],
    accent: 'success',
  },
  {
    id: 'lag-tickets',
    icon: 'construct',
    title: 'Refuerzos articulatorios y notas de contexto',
    summary: 'Cómo interpreta el motor clínico el cansancio y los fonemas en práctica.',
    details: [
      'Si tu hijo tuvo fiebre, durmió poco o está desmotivado, regístralo en "Reportar Contexto / Hito" antes de jugar. El sistema activará inercia clínica para no bajar su nivel.',
      'Cuando un niño comprende muy bien pero aún está desarrollando un sonido específico (como /rr/ o /s/), el sistema avanza su nivel comprensivo y mantiene micro-prácticas del fonema.',
    ],
    accent: 'warning',
  },
  {
    id: 'specialist-care',
    icon: 'medkit',
    title: 'Acompañamiento profesional fonoaudiológico',
    summary: 'Cuándo compartir el panel clínico con su especialista.',
    details: [
      'AppFasia es una herramienta terapéutica complementaria de práctica en el hogar y no sustituye la valoración presencial de un fonoaudiólogo o terapeuta del lenguaje.',
      'Puedes cambiar el radar de métricas a "Vista Técnica" en el Panel Familiar para mostrar IPF, ICR, TRA, LME, RTL, ICG e IAC directamente a su especialista.',
    ],
    accent: 'secondary',
  },
];

export default function SupportScreen() {
  const router = useRouter();
  const { colors } = useTheme();
  const styles = useMemo(() => makeStyles(colors), [colors]);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const handleBack = () => {
    if (router.canGoBack()) {
      router.back();
    } else {
      router.replace(ROUTES.PARENTS_HOME);
    }
  };

  return (
    <ParentalRouteGuard title="Guía Fonoaudiológica y Soporte">
      <FeatureScreen
        title="Guía para Familias"
        subtitle="Orientación práctica para acompañar las sesiones terapéuticas en casa."
        activeRoute={ROUTES.SUPPORT}
        mode="parents"
        onBack={handleBack}
      >
        <AppCard style={styles.welcome}>
          <Ionicons name="heart" size={26} color={colors.primaryDark} />
          <View style={styles.welcomeCopy}>
            <AppText size={FONT_SIZE.md} bold color={colors.text}>
              Acompañamiento respetuoso y sin presiones
            </AppText>
            <AppText size={FONT_SIZE.sm} color={colors.textMuted}>
              Toca cada tarjeta para desplegar recomendaciones clínicas detalladas.
            </AppText>
          </View>
        </AppCard>

        <View style={styles.list}>
          {GUIDE_TOPICS.map((topic) => {
            const isExpanded = expandedId === topic.id;
            const accentColor = colors[topic.accent];
            const accentBg = {
              primary: colors.primaryLight,
              secondary: colors.secondaryLight,
              warning: colors.warningLight,
              success: colors.successLight,
            }[topic.accent];

            return (
              <Pressable
                key={topic.id}
                onPress={() =>
                  setExpandedId((curr) => (curr === topic.id ? null : topic.id))
                }
                accessibilityRole="button"
                accessibilityLabel={topic.title}
              >
                <AppCard style={styles.topicCard}>
                  <View style={styles.topicHeader}>
                    <View style={[styles.iconWrap, { backgroundColor: accentBg }]}>
                      <Ionicons name={topic.icon} size={24} color={accentColor} />
                    </View>
                    <View style={styles.topicTitleWrap}>
                      <AppText size={FONT_SIZE.md} bold color={colors.text}>
                        {topic.title}
                      </AppText>
                      <AppText size={FONT_SIZE.sm} color={colors.textMuted}>
                        {topic.summary}
                      </AppText>
                    </View>
                    <Ionicons
                      name={isExpanded ? 'chevron-up' : 'chevron-down'}
                      size={20}
                      color={colors.textMuted}
                    />
                  </View>

                  {isExpanded && (
                    <View style={styles.detailsBox}>
                      {topic.details.map((bullet, idx) => (
                        <View key={idx} style={styles.bulletRow}>
                          <Ionicons
                            name="checkmark-circle-outline"
                            size={16}
                            color={accentColor}
                            style={{ marginTop: 2 }}
                          />
                          <AppText size={FONT_SIZE.sm} color={colors.text} style={styles.bulletText}>
                            {bullet}
                          </AppText>
                        </View>
                      ))}
                    </View>
                  )}
                </AppCard>
              </Pressable>
            );
          })}
        </View>
      </FeatureScreen>
    </ParentalRouteGuard>
  );
}

const makeStyles = (colors: ReturnType<typeof useTheme>['colors']) =>
  StyleSheet.create({
    welcome: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.md,
      borderRadius: RADIUS.lg,
      backgroundColor: colors.primaryLight,
      borderColor: colors.primary,
      padding: SPACING.lg,
    },
    welcomeCopy: {
      flex: 1,
      gap: 4,
    },
    list: {
      gap: SPACING.sm,
    },
    topicCard: {
      borderRadius: RADIUS.lg,
      padding: SPACING.md,
      gap: SPACING.md,
    },
    topicHeader: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.md,
    },
    iconWrap: {
      width: 48,
      height: 48,
      borderRadius: 16,
      alignItems: 'center',
      justifyContent: 'center',
    },
    topicTitleWrap: {
      flex: 1,
      gap: 3,
    },
    detailsBox: {
      paddingTop: SPACING.sm,
      borderTopWidth: 1,
      borderTopColor: colors.borderLight,
      gap: SPACING.sm,
    },
    bulletRow: {
      flexDirection: 'row',
      alignItems: 'flex-start',
      gap: SPACING.sm,
    },
    bulletText: {
      flex: 1,
      lineHeight: 21,
    },
  });
