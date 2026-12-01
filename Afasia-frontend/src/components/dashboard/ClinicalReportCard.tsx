import { Ionicons } from '@expo/vector-icons';
import React, { useMemo } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { useTheme } from '../../hooks/useTheme';
import { RADIUS, SPACING } from '../../styles/theme';
import { AppCard } from '../ui/AppCard';
import { AppText } from '../ui/AppText';

interface ClinicalReportCardProps {
  reportMarkdown?: string;
  patientName?: string;
  hasSessions?: boolean;
}

function renderInlineBold(
  line: string,
  textColor: string,
  boldColor: string
): React.ReactNode {
  const parts = line.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((segment, idx) => {
    if (segment.startsWith('**') && segment.endsWith('**') && segment.length > 4) {
      return (
        <Text key={idx} style={{ fontWeight: '700', color: boldColor }}>
          {segment.slice(2, -2)}
        </Text>
      );
    }
    return (
      <Text key={idx} style={{ color: textColor }}>
        {segment}
      </Text>
    );
  });
}

export function ClinicalReportCard({
  reportMarkdown,
  patientName = 'Tu hijo',
  hasSessions = true,
}: ClinicalReportCardProps) {
  const { colors } = useTheme();
  const styles = useMemo(() => makeStyles(colors), [colors]);

  const fallbackText = hasSessions
    ? `### Resumen de Sesión\n**${patientName}** ha completado sus actividades con entusiasmo. Su comprensión se mantiene estable y continúa afianzando su pronunciación.\n- Motívalo nombrando objetos cotidianos durante el juego libre.\n- Celebra cada intento comunicativo sin corregir de forma punitiva.`
    : `### Sin sesiones evaluadas aún\n**${patientName}** todavía no registra actividades procesadas.\n- Realiza la **Evaluación inicial** para adaptar las actividades a su nivel.\n- O acompaña su primera aventura en **Iniciar actividad**.`;

  const markdownLines = useMemo(() => {
    const raw = (reportMarkdown || fallbackText)
      .trim()
      .replace(/Paciente:\s*PAT_[A-Za-z0-9_-]+/gi, `Paciente: ${patientName}`)
      .replace(/\bPAT_[A-Za-z0-9_-]+\b/g, patientName);
    return raw.split(/\r?\n/);
  }, [reportMarkdown, fallbackText, patientName]);

  return (
    <AppCard style={styles.card}>
      <View style={styles.header}>
        <View style={styles.iconCircle}>
          <Ionicons name="clipboard-outline" size={20} color={colors.primaryDark} />
        </View>
        <View style={styles.headerCopy}>
          <AppText size={16} bold color={colors.text}>
            Resumen de progreso
          </AppText>
          <AppText size={12} color={colors.textMuted}>
            Acompañamiento personalizado para {patientName}
          </AppText>
        </View>
      </View>

      <View style={styles.contentBox}>
        {markdownLines.map((rawLine, index) => {
          const line = rawLine.trim();
          if (!line) {
            return <View key={index} style={{ height: 4 }} />;
          }
          if (line === '---' || line === '***') {
            return <View key={index} style={styles.hr} />;
          }
          if (line.startsWith('### ')) {
            return (
              <AppText key={index} size={14} bold color={colors.primaryDark} style={styles.h3}>
                {line.substring(4).replace(/\*\*/g, '')}
              </AppText>
            );
          }
          if (line.startsWith('## ')) {
            return (
              <AppText key={index} size={15} bold color={colors.primaryDark} style={styles.h2}>
                {line.substring(3).replace(/\*\*/g, '')}
              </AppText>
            );
          }
          if (line.startsWith('# ')) {
            return (
              <AppText key={index} size={16} bold color={colors.text} style={styles.h1}>
                {line.substring(2).replace(/\*\*/g, '')}
              </AppText>
            );
          }
          if (line.startsWith('- ') || line.startsWith('* ')) {
            return (
              <View key={index} style={styles.bulletRow}>
                <AppText size={14} bold color={colors.primaryDark}>
                  •
                </AppText>
                <Text style={styles.bodyText}>
                  {renderInlineBold(line.substring(2), colors.text, colors.primaryDark)}
                </Text>
              </View>
            );
          }
          const numberedMatch = line.match(/^(\d+)\.\s+(.*)$/);
          if (numberedMatch) {
            return (
              <View key={index} style={styles.bulletRow}>
                <AppText size={13} bold color={colors.primaryDark}>
                  {numberedMatch[1]}.
                </AppText>
                <Text style={styles.bodyText}>
                  {renderInlineBold(numberedMatch[2], colors.text, colors.primaryDark)}
                </Text>
              </View>
            );
          }

          return (
            <Text key={index} style={styles.bodyText}>
              {renderInlineBold(line, colors.text, colors.primaryDark)}
            </Text>
          );
        })}
      </View>

      <View style={styles.footer}>
        <AppText size={11} color={colors.textMuted}>
          Este informe traduce las 7 métricas clínicas del lenguaje y sugiere estimulación natural
          en el hogar.
        </AppText>
      </View>
    </AppCard>
  );
}

const makeStyles = (colors: ReturnType<typeof useTheme>['colors']) =>
  StyleSheet.create({
    card: {
      width: '100%',
      backgroundColor: colors.surface,
      borderRadius: RADIUS.lg,
      padding: SPACING.lg,
      gap: SPACING.md,
      borderWidth: 1,
      borderColor: colors.borderLight,
    },
    header: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.md,
    },
    iconCircle: {
      width: 40,
      height: 40,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.primaryLight,
      justifyContent: 'center',
      alignItems: 'center',
    },
    headerCopy: {
      flex: 1,
      gap: 2,
    },
    contentBox: {
      padding: SPACING.md,
      borderRadius: RADIUS.md,
      backgroundColor: colors.surfaceAlt,
      borderLeftWidth: 4,
      borderLeftColor: colors.primary,
      gap: 4,
    },
    h1: {
      marginBottom: 2,
    },
    h2: {
      marginTop: 4,
    },
    h3: {
      marginTop: 4,
    },
    hr: {
      height: 1,
      backgroundColor: colors.borderLight,
      marginVertical: 6,
    },
    bulletRow: {
      flexDirection: 'row',
      alignItems: 'flex-start',
      gap: 6,
      paddingLeft: 2,
    },
    bodyText: {
      flex: 1,
      fontSize: 13.5,
      lineHeight: 20,
      color: colors.text,
    },
    footer: {
      borderTopWidth: 1,
      borderTopColor: colors.borderLight,
      paddingTop: SPACING.xs,
    },
  });
