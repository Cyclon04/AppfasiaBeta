import React, { useMemo, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { useTheme } from '../../hooks/useTheme';
import { RADIUS, SPACING } from '../../styles/theme';
import { ClinicalMetricsSummary, SessionHistoryItem } from '../../types/dashboard';
import { AppCard } from '../ui/AppCard';
import { AppText } from '../ui/AppText';

interface MetricsRadarCardProps {
  metrics: ClinicalMetricsSummary;
  history?: SessionHistoryItem[];
  hasData?: boolean;
}

export function MetricsRadarCard({
  metrics,
  history = [],
  hasData = true,
}: MetricsRadarCardProps) {
  const { colors } = useTheme();
  const styles = useMemo(() => makeStyles(colors), [colors]);
  const [viewMode, setViewMode] = useState<'FAMILY' | 'TECHNICAL'>('FAMILY');

  const metricRows = [
    {
      code: 'IPF',
      techName: 'Precisión Fonológica (Meta >= 80%)',
      familyName: 'Claridad al pronunciar palabras',
      value: hasData && metrics.ipf_avg !== undefined ? `${metrics.ipf_avg}%` : 'Sin datos',
      percent: hasData ? metrics.ipf_avg || 0 : 0,
      color: colors.primary,
    },
    {
      code: 'ICR',
      techName: 'Comprensión Receptiva (Meta >= 85%)',
      familyName: 'Comprensión al escuchar indicaciones',
      value: hasData && metrics.icr_avg !== undefined ? `${metrics.icr_avg}%` : 'Sin datos',
      percent: hasData ? metrics.icr_avg || 0 : 0,
      color: colors.success,
    },
    {
      code: 'TRA',
      techName: 'Tiempo de Reacción Auditiva (Meta <= 4.0s)',
      familyName: 'Agilidad para responder estímulos',
      value:
        hasData && metrics.tra_avg_sec !== undefined ? `${metrics.tra_avg_sec}s` : 'Sin datos',
      percent:
        hasData && metrics.tra_avg_sec
          ? Math.min(100, Math.max(10, 100 - metrics.tra_avg_sec * 10))
          : 0,
      color: colors.info,
    },
    {
      code: 'LME',
      techName: 'Longitud Media de Enunciado (Morfemas)',
      familyName: ' Extensión de sus frases habladas',
      value: hasData && metrics.lme_avg !== undefined ? `${metrics.lme_avg}` : 'Sin datos',
      percent: hasData && metrics.lme_avg ? Math.min(100, metrics.lme_avg * 25) : 0,
      color: colors.warning,
    },
    {
      code: 'RTL',
      techName: 'Relación Type-Token (Diversidad Léxica)',
      familyName: 'Variedad de vocabulario utilizado',
      value: hasData && metrics.rtl_avg !== undefined ? `${metrics.rtl_avg}` : 'Sin datos',
      percent: hasData && metrics.rtl_avg ? Math.min(100, metrics.rtl_avg * 100) : 0,
      color: colors.secondary,
    },
    {
      code: 'ICG',
      techName: 'Índice de Complejidad Gramatical',
      familyName: 'Construcción y orden de oraciones',
      value: hasData && metrics.icg_avg !== undefined ? `${metrics.icg_avg}%` : 'Sin datos',
      percent: hasData ? metrics.icg_avg || 0 : 0,
      color: colors.primaryDark,
    },
    {
      code: 'IAC',
      techName: 'Índice de Adecuación Comunicativa',
      familyName: 'Uso del lenguaje en situaciones reales',
      value: hasData && metrics.iac_avg !== undefined ? `${metrics.iac_avg}%` : 'Sin datos',
      percent: hasData ? metrics.iac_avg || 0 : 0,
      color: colors.badge,
    },
  ];

  const recentPoints = history.slice(-6);

  return (
    <AppCard style={styles.card}>
      <View style={styles.headerRow}>
        <View style={styles.header}>
          <AppText size={16} bold color={colors.text}>
            {viewMode === 'FAMILY'
              ? 'Progreso del Lenguaje en 7 Áreas'
              : 'Las 7 Métricas Clínicas Fonoaudiológicas'}
          </AppText>
          <AppText size={12} color={colors.textMuted}>
            {viewMode === 'FAMILY'
              ? 'Explicación sencilla de las habilidades trabajadas'
              : 'Indicadores cuantitativos del IRE y Terapeuta Virtual'}
          </AppText>
        </View>

        <View style={styles.toggleBox}>
          <Pressable
            onPress={() => setViewMode('FAMILY')}
            style={[styles.toggleBtn, viewMode === 'FAMILY' && styles.toggleBtnActive]}
          >
            <AppText
              size={11}
              bold
              color={viewMode === 'FAMILY' ? colors.textInverse : colors.textMuted}
            >
              Familiar
            </AppText>
          </Pressable>
          <Pressable
            onPress={() => setViewMode('TECHNICAL')}
            style={[styles.toggleBtn, viewMode === 'TECHNICAL' && styles.toggleBtnActive]}
          >
            <AppText
              size={11}
              bold
              color={viewMode === 'TECHNICAL' ? colors.textInverse : colors.textMuted}
            >
              Técnica
            </AppText>
          </Pressable>
        </View>
      </View>

      <View style={styles.metricsList}>
        {metricRows.map((m) => (
          <View key={m.code} style={styles.metricRow}>
            <View style={styles.metricLabelRow}>
              {viewMode === 'TECHNICAL' && (
                <View style={styles.badgeCode}>
                  <AppText size={11} bold color={colors.primaryDark}>
                    {m.code}
                  </AppText>
                </View>
              )}
              <AppText size={13} color={colors.text} style={styles.metricName}>
                {viewMode === 'FAMILY' ? m.familyName.trim() : m.techName}
              </AppText>
              <AppText size={13} bold color={hasData ? colors.text : colors.textMuted}>
                {m.value}
              </AppText>
            </View>

            <View style={styles.track}>
              <View
                style={[
                  styles.bar,
                  {
                    width: `${hasData ? Math.min(100, Math.max(4, m.percent)) : 0}%`,
                    backgroundColor: m.color,
                  },
                ]}
              />
            </View>
          </View>
        ))}
      </View>

      {/* Longitudinal Evolution Sparkline when multiple sessions exist */}
      {recentPoints.length > 0 && (
        <View style={styles.trendSection}>
          <AppText size={12} bold color={colors.primaryDark}>
            Evolución Longitudinal Reciente (IPF Habla / ICR Comprensión)
          </AppText>
          <View style={styles.trendBarsRow}>
            {recentPoints.map((pt, idx) => {
              const ipfVal = Math.min(100, Math.max(6, pt.ipf_score || 0));
              const icrVal = Math.min(100, Math.max(6, pt.icr_score || 0));
              return (
                <View key={pt.session_id || idx} style={styles.trendCol}>
                  <View style={styles.trendPair}>
                    <View
                      style={[
                        styles.trendBar,
                        { height: Math.round(ipfVal * 0.48), backgroundColor: colors.primary },
                      ]}
                    />
                    <View
                      style={[
                        styles.trendBar,
                        { height: Math.round(icrVal * 0.48), backgroundColor: colors.success },
                      ]}
                    />
                  </View>
                  <AppText size={10} color={colors.textMuted}>
                    S{idx + 1}
                  </AppText>
                </View>
              );
            })}
          </View>
        </View>
      )}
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
    headerRow: {
      flexDirection: 'row',
      alignItems: 'flex-start',
      justifyContent: 'space-between',
      gap: SPACING.sm,
      flexWrap: 'wrap',
    },
    header: {
      flex: 1,
      minWidth: 200,
      gap: 2,
    },
    toggleBox: {
      flexDirection: 'row',
      backgroundColor: colors.surfaceAlt,
      borderRadius: RADIUS.pill,
      padding: 2,
      borderWidth: 1,
      borderColor: colors.border,
    },
    toggleBtn: {
      paddingHorizontal: 10,
      paddingVertical: 4,
      borderRadius: RADIUS.pill,
    },
    toggleBtnActive: {
      backgroundColor: colors.primary,
    },
    metricsList: {
      gap: SPACING.md,
    },
    metricRow: {
      gap: SPACING.xs,
    },
    metricLabelRow: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.sm,
    },
    badgeCode: {
      paddingHorizontal: 6,
      paddingVertical: 2,
      borderRadius: RADIUS.sm,
      backgroundColor: colors.primaryLight,
    },
    metricName: {
      flex: 1,
    },
    track: {
      height: 8,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.surfaceAlt,
      overflow: 'hidden',
    },
    bar: {
      height: '100%',
      borderRadius: RADIUS.pill,
    },
    trendSection: {
      marginTop: SPACING.xs,
      paddingTop: SPACING.sm,
      borderTopWidth: 1,
      borderTopColor: colors.borderLight,
      gap: SPACING.sm,
    },
    trendBarsRow: {
      flexDirection: 'row',
      justifyContent: 'space-around',
      alignItems: 'flex-end',
      height: 68,
      paddingHorizontal: SPACING.sm,
    },
    trendCol: {
      alignItems: 'center',
      gap: 4,
    },
    trendPair: {
      flexDirection: 'row',
      alignItems: 'flex-end',
      gap: 3,
      height: 50,
    },
    trendBar: {
      width: 9,
      borderRadius: 4,
      minHeight: 4,
    },
  });
