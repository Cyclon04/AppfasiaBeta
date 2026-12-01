import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  TextInput,
  View,
} from 'react-native';

import { ChatMessageBubble } from '../components/chat/ChatMessageBubble';
import { BottomBar } from '../components/layout/BottomBar';
import { AppText } from '../components/ui/AppText';
import { useAuth } from '../contexts/AuthContext';
import { ParentalRouteGuard } from '../contexts/ParentalLockContext';
import { usePatient } from '../contexts/PatientContext';
import { useTheme } from '../hooks/useTheme';
import { ROUTES } from '../navigation/routes';
import { chatbotService } from '../services/api/chatbotService';
import { dashboardService } from '../services/api/dashboardService';
import { RADIUS, SPACING } from '../styles/theme';
import { ChatHistoryMessage } from '../types/clinical';
import { PatientDashboardResponse } from '../types/dashboard';

interface ChatMessage {
  id: number;
  role: 'assistant' | 'user';
  text: string;
  isRedFlag?: boolean;
  source?: 'gemini' | 'fallback' | 'offline';
}

const DEFAULT_SUGGESTIONS = [
  '¿Cuál es el resumen clínico actual de mi hijo?',
  '¿Qué sonidos o fonemas estamos reforzando en esta etapa?',
  '¿Cómo aplico la Expansión del Habla en casa?',
  '¿Qué actividades breves podemos hacer hoy según su nivel?',
  '¿Qué hago si se frustra o está cansado antes de practicar?',
];

function buildOfflineFallback(
  question: string,
  childName: string,
  childLevel: number,
  dashboard: PatientDashboardResponse | null,
  activeLagTickets: string[]
): string {
  const normalized = question
    .toLocaleLowerCase('es')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '');

  if (normalized.includes('resumen') || normalized.includes('como va') || normalized.includes('metrica')) {
    if (dashboard?.has_clinical_data) {
      const s = dashboard.clinical_summary;
      return `**Resumen sin conexión de ${childName} (Nivel ${childLevel}):**\n- **Sesiones completadas:** ${
        dashboard.total_sessions_completed ?? 0
      } (racha de ${dashboard.streak_days} días)\n- **Comprensión receptiva (ICR):** ${
        s.icr_avg ?? 0
      }%\n- **Precisión fonológica (IPF):** ${s.ipf_avg ?? 0}%\n- **Longitud media (LME):** ${
        s.lme_avg ?? 0
      } palabras.`;
    }
    return `${childName} se encuentra en el **Nivel ${childLevel}** y aún no registra sesiones evaluadas en este dispositivo.`;
  }

  const lagNote =
    activeLagTickets.length > 0
      ? `Actualmente refuerza los fonemas: **${activeLagTickets.join(', ')}**. `
      : '';
  return `No se pudo conectar con el asistente del CRE en este momento. ${lagNote}Mientras recuperas conexión, aplica la técnica de **Expansión del Habla** con ${childName}: repite con calidez lo que diga añadiendo 1 o 2 palabras funcionales sin corregir con presión.`;
}

export default function ChatbotScreen() {
  const { colors } = useTheme();
  const router = useRouter();
  const { selectedPatient } = usePatient();
  const { guardian } = useAuth();
  const styles = useMemo(() => makeStyles(colors), [colors]);
  const scrollRef = useRef<ScrollView>(null);
  const nextId = useRef(1);

  const [input, setInput] = useState('');
  const [isSending, setIsSending] = useState(false);
  const [showSuggestions, setShowSuggestions] = useState(true);
  const [suggestions, setSuggestions] = useState<string[]>(DEFAULT_SUGGESTIONS);
  const [dashboard, setDashboard] = useState<PatientDashboardResponse | null>(null);
  const [redFlagAlertActive, setRedFlagAlertActive] = useState(false);

  const childName = selectedPatient?.first_name || 'tu hijo';
  const childLevel = dashboard?.current_level || selectedPatient?.current_level || 1;
  const guardianFirstName = guardian?.full_name ? guardian.full_name.split(' ')[0] : 'familia';

  const makeWelcomeMessage = (): ChatMessage => ({
    id: 0,
    role: 'assistant',
    text: `Hola ${guardianFirstName}. Soy el asistente de orientación fonoaudiológica de Appfasia. Acompaño el proceso de **${childName}** (Nivel ${childLevel}) usando sus métricas reales y pautas de **Expansión del Habla**. ¿En qué te puedo orientar hoy?`,
  });

  const [messages, setMessages] = useState<ChatMessage[]>([makeWelcomeMessage()]);

  useEffect(() => {
    let mounted = true;
    setRedFlagAlertActive(false);
    setSuggestions(DEFAULT_SUGGESTIONS);
    setShowSuggestions(true);
    setMessages([
      {
        id: nextId.current++,
        role: 'assistant',
        text: `Hola ${guardianFirstName}. Soy el asistente de orientación fonoaudiológica de Appfasia. Acompaño el proceso de **${childName}** (Nivel ${childLevel}) usando sus métricas reales y pautas de **Expansión del Habla**. ¿En qué te puedo orientar hoy?`,
      },
    ]);

    setDashboard(null);
    if (selectedPatient?.patient_id) {
      const pid = selectedPatient.patient_id;
      dashboardService
        .getPatientDashboard(pid)
        .then((res) => {
          if (mounted) setDashboard(res);
        })
        .catch(() => {
          // Offline mode relies on selectedPatient baseline
        });
      chatbotService
        .getHistory(pid)
        .then((rows) => {
          if (!mounted || !Array.isArray(rows) || rows.length === 0) return;
          setMessages((prev) => [
            prev[0],
            ...rows.map((r) => ({
              id: nextId.current++,
              role: r.role,
              text: r.text,
              isRedFlag: r.red_flag_detected,
              source: r.source,
            })),
          ]);
        })
        .catch(() => {
          // Offline mode keeps local welcome message
        });
    }
    return () => {
      mounted = false;
    };
  }, [selectedPatient?.patient_id]);

  useEffect(() => {
    scrollRef.current?.scrollToEnd({ animated: true });
  }, [messages, isSending]);

  const sendQuestion = async (question: string) => {
    const trimmedQuestion = question.trim();
    if (!trimmedQuestion || isSending) return;

    const userMessage: ChatMessage = {
      id: nextId.current++,
      role: 'user',
      text: trimmedQuestion,
    };

    const historyPayload: ChatHistoryMessage[] = messages
      .filter((m) => m.id !== 0)
      .slice(-8)
      .map((m) => ({ role: m.role, text: m.text }));

    setMessages((current) => [...current, userMessage]);
    setInput('');
    setShowSuggestions(false);
    setIsSending(true);

    if (!selectedPatient?.patient_id) {
      setMessages((current) => [
        ...current,
        {
          id: nextId.current++,
          role: 'assistant',
          text: 'Aún no hay un infante seleccionado. Crea o elige un perfil en el Panel Familiar para recibir orientación personalizada basada en sus métricas clínicas.',
          source: 'offline',
        },
      ]);
      setIsSending(false);
      return;
    }

    try {
      const response = await chatbotService.ask({
        patient_id: selectedPatient.patient_id,
        message: trimmedQuestion,
        history: historyPayload,
      });

      if (response.red_flag_detected) {
        setRedFlagAlertActive(true);
      }
      if (Array.isArray(response.suggested_followups) && response.suggested_followups.length > 0) {
        setSuggestions(response.suggested_followups);
      }

      setMessages((current) => [
        ...current,
        {
          id: nextId.current++,
          role: 'assistant',
          text: response.reply,
          isRedFlag: response.red_flag_detected,
          source: response.source,
        },
      ]);
    } catch {
      const lagTickets =
        dashboard?.active_lag_tickets || selectedPatient?.active_lag_tickets || [];
      setMessages((current) => [
        ...current,
        {
          id: nextId.current++,
          role: 'assistant',
          text: buildOfflineFallback(
            trimmedQuestion,
            childName,
            childLevel,
            dashboard,
            lagTickets
          ),
          source: 'offline',
        },
      ]);
    } finally {
      setIsSending(false);
    }
  };

  return (
    <ParentalRouteGuard title="Asistente Fonoaudiológico para Familias" routePath="/chatbot">
      <SafeAreaView style={styles.safeArea}>
        <KeyboardAvoidingView
          style={styles.keyboardView}
          behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        >
          <View style={styles.header}>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Volver al inicio de padres"
              onPress={() => router.replace(ROUTES.PARENTS_HOME)}
              style={styles.backButton}
            >
              <Ionicons name="chevron-back" size={20} color={colors.primaryDark} />
            </Pressable>
            <View style={styles.headerCopy}>
              <AppText size={17} bold color={colors.text}>
                Asistente para Familias
              </AppText>
              <AppText size={12} color={colors.textMuted}>
                IA Contextual CRE · {childName} (Nivel {childLevel})
              </AppText>
            </View>
            <Pressable
              onPress={() => setShowSuggestions((s) => !s)}
              style={styles.topicsToggle}
              accessibilityRole="button"
              accessibilityLabel="Mostrar sugerencias"
            >
              <Ionicons name="sparkles-outline" size={16} color={colors.primaryDark} />
              <AppText size={11} bold color={colors.primaryDark}>
                Temas
              </AppText>
            </Pressable>
            {selectedPatient?.patient_id && messages.length > 1 && (
              <Pressable
                onPress={() => {
                  const pid = selectedPatient.patient_id;
                  void chatbotService.clearHistory(pid).catch(() => undefined);
                  setMessages((prev) => (prev.length > 0 ? [prev[0]] : []));
                  setRedFlagAlertActive(false);
                }}
                style={styles.topicsToggle}
                accessibilityRole="button"
                accessibilityLabel="Limpiar historial"
              >
                <Ionicons name="trash-outline" size={15} color={colors.textMuted} />
              </Pressable>
            )}
          </View>

          {redFlagAlertActive && (
            <View style={styles.redFlagBanner}>
              <Ionicons name="medkit-outline" size={18} color={colors.danger} />
              <AppText size={12} bold color={colors.danger} style={styles.redFlagText}>
                Alerta clínica: se recomienda valoración presencial con pediatra o fonoaudiólogo.
              </AppText>
            </View>
          )}

          <ScrollView
            ref={scrollRef}
            style={styles.scroll}
            contentContainerStyle={styles.messages}
            keyboardShouldPersistTaps="handled"
          >
            {messages.map((message) => (
              <View key={message.id}>
                <ChatMessageBubble
                  role={message.role}
                  text={message.text}
                />
                {message.role === 'assistant' &&
                  (message.source === 'fallback' || message.source === 'offline') && (
                    <AppText
                      size={10}
                      color={colors.textMuted}
                      style={{ marginLeft: 8, marginTop: -4, marginBottom: 4 }}
                    >
                      Modo sin conexión / respuesta clínica local
                    </AppText>
                  )}
              </View>
            ))}

            {isSending && (
              <View style={styles.typingRow}>
                <ActivityIndicator size="small" color={colors.primary} />
                <AppText size={12} color={colors.textMuted}>
                  Analizando perfil clínico de {childName}...
                </AppText>
              </View>
            )}

            {showSuggestions && !isSending && (
              <View style={styles.suggestionsSection}>
                <AppText size={12} bold color={colors.textMuted}>
                  CONSULTAS SUGERIDAS PARA {childName.toUpperCase()}
                </AppText>
                <View style={styles.suggestions}>
                  {suggestions.map((item) => (
                    <Pressable
                      key={item}
                      onPress={() => void sendQuestion(item)}
                      style={({ pressed }) => [
                        styles.suggestion,
                        pressed && styles.suggestionPressed,
                      ]}
                    >
                      <AppText size={13} color={colors.primaryDark}>
                        {item}
                      </AppText>
                    </Pressable>
                  ))}
                </View>
              </View>
            )}
          </ScrollView>

          <View style={styles.disclaimerBar}>
            <Ionicons name="shield-checkmark-outline" size={13} color={colors.textMuted} />
            <AppText size={11} color={colors.textMuted} style={styles.disclaimerText}>
              Orientación educativa familiar; no reemplaza diagnóstico ni terapia presencial.
            </AppText>
          </View>

          <View style={styles.composer}>
            <TextInput
              accessibilityLabel="Escribe tu pregunta"
              value={input}
              onChangeText={setInput}
              onSubmitEditing={() => void sendQuestion(input)}
              editable={!isSending}
              placeholder="Consulta sobre progreso, fonemas o Expansión del Habla..."
              placeholderTextColor={colors.textMuted}
              returnKeyType="send"
              style={styles.input}
            />
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Enviar pregunta"
              disabled={!input.trim() || isSending}
              onPress={() => void sendQuestion(input)}
              style={({ pressed }) => [
                styles.sendButton,
                (!input.trim() || isSending) && styles.sendDisabled,
                pressed && input.trim() && !isSending && styles.sendPressed,
              ]}
            >
              <Ionicons name="arrow-up" size={18} color={colors.textInverse} />
            </Pressable>
          </View>
        </KeyboardAvoidingView>
        <BottomBar mode="parents" activeRoute={ROUTES.CHATBOT} />
      </SafeAreaView>
    </ParentalRouteGuard>
  );
}

const makeStyles = (colors: ReturnType<typeof useTheme>['colors']) =>
  StyleSheet.create({
    safeArea: {
      flex: 1,
      backgroundColor: colors.background,
    },
    keyboardView: {
      flex: 1,
    },
    header: {
      minHeight: 68,
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.sm,
      paddingHorizontal: SPACING.md,
      backgroundColor: colors.surface,
      borderBottomWidth: 1,
      borderBottomColor: colors.borderLight,
    },
    backButton: {
      width: 38,
      height: 38,
      borderRadius: RADIUS.pill,
      alignItems: 'center',
      justifyContent: 'center',
      backgroundColor: colors.primaryLight,
    },
    headerCopy: {
      flex: 1,
      gap: 2,
    },
    topicsToggle: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 4,
      paddingHorizontal: SPACING.sm,
      paddingVertical: 6,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.primaryLight,
    },
    redFlagBanner: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.xs,
      paddingHorizontal: SPACING.md,
      paddingVertical: SPACING.xs,
      backgroundColor: colors.surface,
      borderBottomWidth: 1,
      borderBottomColor: colors.danger,
    },
    redFlagText: {
      flex: 1,
    },
    scroll: {
      flex: 1,
    },
    messages: {
      flexGrow: 1,
      padding: SPACING.md,
      paddingBottom: SPACING.lg,
    },
    typingRow: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.xs,
      paddingVertical: SPACING.xs,
      paddingHorizontal: SPACING.sm,
    },
    suggestionsSection: {
      gap: SPACING.sm,
      marginTop: SPACING.sm,
    },
    suggestions: {
      gap: SPACING.xs,
    },
    suggestion: {
      paddingHorizontal: SPACING.md,
      paddingVertical: SPACING.sm,
      borderRadius: RADIUS.md,
      borderWidth: 1,
      borderColor: colors.border,
      backgroundColor: colors.surface,
    },
    suggestionPressed: {
      backgroundColor: colors.primaryLight,
    },
    disclaimerBar: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 6,
      paddingHorizontal: SPACING.md,
      paddingBottom: 4,
    },
    disclaimerText: {
      flex: 1,
    },
    composer: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.sm,
      padding: SPACING.sm,
      marginHorizontal: SPACING.md,
      marginBottom: SPACING.sm,
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.surface,
    },
    input: {
      flex: 1,
      minHeight: 42,
      paddingHorizontal: SPACING.sm,
      color: colors.text,
      fontSize: 15,
    },
    sendButton: {
      width: 40,
      height: 40,
      borderRadius: RADIUS.pill,
      alignItems: 'center',
      justifyContent: 'center',
      backgroundColor: colors.primary,
    },
    sendDisabled: {
      opacity: 0.45,
    },
    sendPressed: {
      transform: [{ scale: 0.92 }],
    },
  });
