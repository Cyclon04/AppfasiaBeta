import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import React, { useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  Image,
  Pressable,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  TextInput,
  View,
} from 'react-native';

import { BottomBar } from '../components/layout/BottomBar';
import { AppCard } from '../components/ui/AppCard';
import { AppText } from '../components/ui/AppText';
import { useAuth } from '../contexts/AuthContext';
import { ParentalRouteGuard } from '../contexts/ParentalLockContext';
import { usePatient } from '../contexts/PatientContext';
import { useTheme } from '../hooks/useTheme';
import { ROUTES } from '../navigation/routes';
import { apiClient, getApiBaseUrl, resolveAssetUrl } from '../services/api/client';
import { dictionaryService } from '../services/api/dictionaryService';
import { patientService } from '../services/api/patientService';
import { sessionService } from '../services/api/sessionService';
import { AudioPlayerService } from '../services/audio/AudioPlayerService';
import { FONT_SIZE, RADIUS, SPACING } from '../styles/theme';
import {
  AtomListResponse,
  ClinicalEvaluationOutputSchema,
  RAGMemoryItem,
  ResourceAtomResponse,
  TelemetryStatusResponse,
} from '../types/clinical';
import { SessionRecipe } from '../types/recipe';
import { TelemetryLog } from '../types/telemetry';

type TabType = 'DIAGNOSTIC' | 'RECIPES' | 'TELEMETRY' | 'DICTIONARY' | 'PATIENTS';

export default function BackendConsoleScreen() {
  const { colors } = useTheme();
  const router = useRouter();
  const { guardian } = useAuth();
  const { patients, selectedPatient, selectPatient, loadPatients } = usePatient();
  const styles = useMemo(() => makeStyles(colors), [colors]);

  const [activeTab, setActiveTab] = useState<TabType>('DIAGNOSTIC');
  const [apiBaseUrl, setApiBaseUrlState] = useState<string>('http://localhost:8000');
  const [serverStatus, setServerStatus] = useState<'CHECKING' | 'ONLINE' | 'OFFLINE'>('CHECKING');

  // Tab 1: Diagnostic State
  const [diagAge, setDiagAge] = useState('3.5');
  const [diagLoading, setDiagLoading] = useState(false);
  const [diagRecipe, setDiagRecipe] = useState<SessionRecipe | null>(null);
  const [diagEvaluation, setDiagEvaluation] = useState<ClinicalEvaluationOutputSchema | null>(null);

  // Tab 2: Recipe State
  const [recipeLevel, setRecipeLevel] = useState<number>(selectedPatient?.current_level || 1);
  const [recipeMode, setRecipeMode] = useState<'REGULAR_LESSON' | 'DIAGNOSTIC'>('REGULAR_LESSON');
  const [recipeLoading, setRecipeLoading] = useState(false);
  const [compiledRecipe, setCompiledRecipe] = useState<SessionRecipe | null>(null);

  // Tab 3: Telemetry & Celery & Reasoner State
  const [telemetrySessionId, setTelemetrySessionId] = useState('');
  const [telemetryLoading, setTelemetryLoading] = useState(false);
  const [telemetryStatus, setTelemetryStatus] = useState<TelemetryStatusResponse | null>(null);
  const [clinicalEvaluation, setClinicalEvaluation] = useState<ClinicalEvaluationOutputSchema | null>(null);

  useEffect(() => {
    setDiagRecipe(null);
    setDiagEvaluation(null);
    setCompiledRecipe(null);
    setTelemetrySessionId('');
    setTelemetryStatus(null);
    setClinicalEvaluation(null);
    setRecipeLevel(selectedPatient?.current_level || 1);
  }, [selectedPatient?.patient_id, selectedPatient?.current_level]);

  // Tab 4: Dictionary State
  const [dictLevel, setDictLevel] = useState<string>('');
  const [dictHardware, setDictHardware] = useState<string>('');
  const [dictTemplate, setDictTemplate] = useState<string>('');
  const [dictCategory, setDictCategory] = useState<string>('');
  const [dictLoading, setDictLoading] = useState(false);
  const [dictAtoms, setDictAtoms] = useState<AtomListResponse | null>(null);
  const [selectedAtom, setSelectedAtom] = useState<ResourceAtomResponse | null>(null);

  // Tab 5: Patients, Notes & RAG State
  const [newFirstName, setNewFirstName] = useState('');
  const [newLastName, setNewLastName] = useState('');
  const [newBirthDate, setNewBirthDate] = useState('2021-04-10');
  const [newInitialLevel, setNewInitialLevel] = useState('1');
  const [patientLoading, setPatientLoading] = useState(false);

  const [tutorTag, setTutorTag] = useState<string>('CANSADO');
  const [tutorNoteText, setTutorNoteText] = useState<string>('El nino durmio siesta corta y presenta fatiga.');
  const [tutorNoteStatus, setTutorNoteStatus] = useState<string | null>(null);

  const [memories, setMemories] = useState<RAGMemoryItem[]>([]);
  const [memoriesLoading, setMemoriesLoading] = useState(false);

  // Check backend health on mount
  useEffect(() => {
    let isMounted = true;
    const checkHealth = async () => {
      try {
        const url = await getApiBaseUrl();
        setApiBaseUrlState(url);
        const res = await apiClient.get('/health');
        if (isMounted) {
          if (res.data?.status === 'ok' || res.status === 200) {
            setServerStatus('ONLINE');
          } else {
            setServerStatus('OFFLINE');
          }
        }
      } catch {
        if (isMounted) setServerStatus('OFFLINE');
      }
    };
    checkHealth();
    return () => {
      isMounted = false;
    };
  }, []);

  // Calculate clinical Brown/Bloom/Lahey 2-year bracket preview for diagnostic starting level
  const computedStartingLevel = useMemo(() => {
    const parsed = parseFloat(diagAge);
    if (isNaN(parsed) || parsed <= 0) return 1;
    const effectiveAge = Math.max(0, parsed - 0.5);
    if (effectiveAge < 2.0) return 1;
    if (effectiveAge < 4.0) return 2;
    if (effectiveAge < 6.0) return 3;
    if (effectiveAge < 8.0) return 4;
    return 5;
  }, [diagAge]);

  // Load dictionary atoms on tab switch
  useEffect(() => {
    if (activeTab === 'DICTIONARY' && !dictAtoms) {
      handleSearchDictionary();
    } else if (activeTab === 'PATIENTS') {
      handleLoadMemories();
    }
  }, [activeTab]);

  // Handler: Diagnostic Start
  const handleStartDiagnostic = async () => {
    if (!selectedPatient) {
      Alert.alert('Error', 'Selecciona un paciente activo primero.');
      return;
    }
    setDiagLoading(true);
    setDiagRecipe(null);
    setDiagEvaluation(null);
    try {
      const age = parseFloat(diagAge) || 3.0;
      const recipe = await sessionService.startDiagnostic(selectedPatient.patient_id, age);
      setDiagRecipe(recipe);
    } catch (err: any) {
      Alert.alert('Error en Diagnostico', err?.message || 'Fallo de comunicacion con el CRE.');
    } finally {
      setDiagLoading(false);
    }
  };

  // Handler: Launch Diagnostic in IRE Runner
  const handleLaunchDiagnosticInRunner = () => {
    if (!selectedPatient) return;
    router.push({
      pathname: ROUTES.SESSION_RUNNER,
      params: {
        mode: 'DIAGNOSTIC',
        patientId: selectedPatient.patient_id,
        ageYears: diagAge,
      },
    });
  };

  // Handler: Evaluate Diagnostic Post-Test Session
  const handleEvaluateDiagnosticSession = async () => {
    if (!selectedPatient || !diagRecipe) {
      Alert.alert('Evaluacion Post-Test', 'Primero compile una receta diagnostica o ejecute la sesion en IRE.');
      return;
    }
    setDiagLoading(true);
    try {
      const evalResult = await sessionService.evaluateDiagnostic(diagRecipe.session_id);
      setDiagEvaluation(evalResult);
      await loadPatients();
    } catch (err: any) {
      Alert.alert('Error en Evaluacion', err?.message || 'No se pudo evaluar la sesion diagnostica.');
    } finally {
      setDiagLoading(false);
    }
  };

  // Handler: Compile Session Recipe
  const handleCompileRecipe = async () => {
    if (!selectedPatient) return;
    setRecipeLoading(true);
    setCompiledRecipe(null);
    try {
      const res = await sessionService.getRecipe(selectedPatient.patient_id, recipeMode);
      setCompiledRecipe(res);
    } catch (err: any) {
      Alert.alert('Error al compilar receta', err?.message || 'Fallo del compilador CRE.');
    } finally {
      setRecipeLoading(false);
    }
  };

  // Handler: Launch Regular Recipe in IRE Runner
  const handleLaunchRecipeInRunner = () => {
    if (!selectedPatient) return;
    router.push({
      pathname: ROUTES.SESSION_RUNNER,
      params: {
        mode: recipeMode,
        patientId: selectedPatient.patient_id,
      },
    });
  };

  // Handler: Fetch Real Evaluation
  const handleFetchEvaluation = async () => {
    if (!telemetrySessionId.trim()) {
      Alert.alert('Consulta de Evaluacion', 'Ingrese un identificador de sesion.');
      return;
    }
    setTelemetryLoading(true);
    try {
      const evalRes = await sessionService.getEvaluation(telemetrySessionId.trim());
      setClinicalEvaluation(evalRes);
    } catch (err: any) {
      Alert.alert('Evaluacion no disponible', err?.message || 'La deliberacion clinica no ha sido completada.');
    } finally {
      setTelemetryLoading(false);
    }
  };

  // Handler: Poll Telemetry Status manually
  const handleCheckStatus = async () => {
    if (!telemetrySessionId) return;
    try {
      const statusRes = await sessionService.getTelemetryStatus(telemetrySessionId);
      setTelemetryStatus(statusRes);
      try {
        const evalRes = await sessionService.getEvaluation(telemetrySessionId);
        setClinicalEvaluation(evalRes);
      } catch {
        // Still processing or not completed yet
      }
    } catch (err: any) {
      Alert.alert('Consulta de Estado', err?.message || 'No se encontro registro para esa sesion.');
    }
  };

  // Handler: Dictionary Search
  const handleSearchDictionary = async () => {
    setDictLoading(true);
    try {
      const res = await dictionaryService.listAtoms({
        suggested_level: dictLevel ? parseInt(dictLevel, 10) : undefined,
        hardware: dictHardware || undefined,
        template: dictTemplate || undefined,
        semantic_category: dictCategory || undefined,
        limit: 50,
      });
      setDictAtoms(res);
    } catch (err: any) {
      Alert.alert('Error en Diccionario', err?.message || 'No se pudo consultar el diccionario maestro.');
    } finally {
      setDictLoading(false);
    }
  };

  // Handler: Play Stimulus Audio
  const handlePlayAtomAudio = (url?: string) => {
    if (!url) {
      Alert.alert('Sin Audio', 'Este estimulo no tiene audio configurado.');
      return;
    }
    const resolved = resolveAssetUrl(url);
    if (resolved) {
      AudioPlayerService.playUrl(resolved);
    }
  };

  // Handler: Create Patient
  const handleCreatePatient = async () => {
    if (!newFirstName.trim()) {
      Alert.alert('Datos Incompletos', 'Ingresa el nombre del nino.');
      return;
    }
    setPatientLoading(true);
    try {
      await patientService.createPatient({
        first_name: newFirstName.trim(),
        last_name: newLastName.trim() || 'Demo',
        birth_date: newBirthDate || undefined,
        chronological_age_years: 3.5,
        current_level: parseInt(newInitialLevel, 10) || 1,
      });
      setNewFirstName('');
      setNewLastName('');
      await loadPatients();
      Alert.alert('Paciente Creado', 'Se ha registrado el paciente en PostgreSQL.');
    } catch (err: any) {
      Alert.alert('Error al Crear', err?.message || 'No se pudo crear el paciente.');
    } finally {
      setPatientLoading(false);
    }
  };

  // Handler: Submit Tutor Context Note
  const handleSubmitTutorNote = async () => {
    if (!selectedPatient) return;
    try {
      const res = await patientService.postTutorNote(selectedPatient.patient_id, {
        tags: [tutorTag],
        note: tutorNoteText,
      });
      setTutorNoteStatus(res.message);
      await loadPatients();
    } catch (err: any) {
      Alert.alert('Error al registrar nota', err?.message || 'Fallo al guardar.');
    }
  };

  // Handler: Load RAG Memories
  const handleLoadMemories = async () => {
    if (!selectedPatient) return;
    setMemoriesLoading(true);
    try {
      const data = await patientService.getMemories(selectedPatient.patient_id, 10);
      setMemories(data);
    } catch (err: any) {
      console.warn('Could not load memories:', err);
    } finally {
      setMemoriesLoading(false);
    }
  };

  return (
    <ParentalRouteGuard title="Consola Técnica CRE Backend">
    <SafeAreaView style={styles.safeArea}>
      {/* Top Header Bar */}
      <View style={styles.header}>
        <Pressable
          accessibilityRole="button"
          onPress={() => router.back()}
          style={styles.backButton}
        >
          <AppText size={18} bold color={colors.primaryDark}>
            ‹
          </AppText>
        </Pressable>

        <View style={styles.headerTitleBox}>
          <AppText size={FONT_SIZE.md} bold color={colors.text}>
            Consola de Pruebas CRE Backend
          </AppText>
          <View style={styles.serverStatusRow}>
            <View
              style={[
                styles.statusDot,
                {
                  backgroundColor:
                    serverStatus === 'ONLINE'
                      ? colors.primaryDark
                      : serverStatus === 'CHECKING'
                      ? colors.warning
                      : colors.danger,
                },
              ]}
            />
            <AppText size={11} color={colors.textMuted}>
              {serverStatus} ({apiBaseUrl})
            </AppText>
          </View>
        </View>

        <Pressable
          style={styles.parentsLink}
          onPress={() => router.push(ROUTES.PARENTS_HOME)}
        >
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 3 }}>
            <AppText size={11} bold color={colors.primary}>
              Panel Padres
            </AppText>
            <Ionicons name="arrow-forward" size={12} color={colors.primary} />
          </View>
        </Pressable>
      </View>

      {/* Patient Selector Strip */}
      <View style={styles.patientStrip}>
        <AppText size={11} bold color={colors.textMuted} style={{ marginRight: 4 }}>
          PACIENTE ACTIVO:
        </AppText>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }}>
          {patients.map((p) => {
            const isSelected = p.patient_id === selectedPatient?.patient_id;
            return (
              <Pressable
                key={p.patient_id}
                style={[styles.patientPill, isSelected && styles.patientPillActive]}
                onPress={() => selectPatient(p.patient_id)}
              >
                <AppText
                  size={12}
                  bold={isSelected}
                  color={isSelected ? colors.textInverse : colors.text}
                >
                  {p.first_name || p.patient_id} (Niv. {p.current_level})
                </AppText>
              </Pressable>
            );
          })}
        </ScrollView>
      </View>

      {/* Tabs Bar */}
      <View style={styles.tabsContainer}>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.tabsRow}>
          {[
            { id: 'DIAGNOSTIC', label: '1. Examen Diagnostico' },
            { id: 'RECIPES', label: '2. Recetas & Sesiones' },
            { id: 'TELEMETRY', label: '3. Telemetria & LLM' },
            { id: 'DICTIONARY', label: '4. Diccionario Maestro' },
            { id: 'PATIENTS', label: '5. Pacientes & RAG' },
          ].map((tab) => {
            const isActive = activeTab === tab.id;
            return (
              <Pressable
                key={tab.id}
                style={[styles.tabButton, isActive && styles.tabButtonActive]}
                onPress={() => setActiveTab(tab.id as TabType)}
              >
                <AppText
                  size={12}
                  bold={isActive}
                  color={isActive ? colors.primaryDark : colors.textMuted}
                >
                  {tab.label}
                </AppText>
              </Pressable>
            );
          })}
        </ScrollView>
      </View>

      {/* Main Tab Content */}
      <ScrollView contentContainerStyle={styles.content} showsVerticalScrollIndicator={false}>
        {/* ========================================================================= */}
        {/* TAB 1: EXAMEN DIAGNOSTICO (PISO Y TECHO) */}
        {/* ========================================================================= */}
        {activeTab === 'DIAGNOSTIC' && (
          <View style={styles.sectionContainer}>
            <AppCard style={styles.card}>
              <View style={styles.cardHeader}>
                <AppText size={16} bold color={colors.primaryDark}>
                  Pre-Test: Compilacion Diagnostica (Protocolo Piso y Techo)
                </AppText>
                <AppText size={12} color={colors.textMuted}>
                  Genera una receta no andamiada (max 15 items, sin ayudas acusticas, sin minijuegos)
                </AppText>
              </View>

              <View style={styles.inputRow}>
                <View style={styles.inputField}>
                  <AppText size={12} bold color={colors.text}>
                    Edad Cronologica (Anos):
                  </AppText>
                  <TextInput
                    style={styles.textInput}
                    value={diagAge}
                    onChangeText={setDiagAge}
                    keyboardType="numeric"
                    placeholder="3.5"
                    placeholderTextColor={colors.textMuted}
                  />
                </View>

                <View style={styles.formulaBox}>
                  <AppText size={11} color={colors.textMuted}>
                    Tramos clinicos Brown/Bloom/Lahey: edad_efectiva = max(0, edad - 0.5)
                  </AppText>
                  <AppText size={14} bold color={colors.primaryDark}>
                    Nivel Inicial Calculado: Nivel {computedStartingLevel}
                  </AppText>
                </View>
              </View>

              <View style={styles.actionsRow}>
                <Pressable
                  style={[styles.btn, styles.btnPrimary]}
                  onPress={handleStartDiagnostic}
                  disabled={diagLoading}
                >
                  {diagLoading ? (
                    <ActivityIndicator size="small" color={colors.textInverse} />
                  ) : (
                    <AppText size={13} bold color={colors.textInverse}>
                      Compilar Receta Diagnostica
                    </AppText>
                  )}
                </Pressable>

                <Pressable
                  style={[styles.btn, styles.btnSecondary]}
                  onPress={handleLaunchDiagnosticInRunner}
                >
                  <View style={{ flexDirection: 'row', alignItems: 'center', gap: 4 }}>
                    <AppText size={13} bold color={colors.primaryDark}>
                      Lanzar en IRE Runner
                    </AppText>
                    <Ionicons name="arrow-forward" size={14} color={colors.primaryDark} />
                  </View>
                </Pressable>

                {diagRecipe && (
                  <Pressable
                    style={[styles.btn, styles.btnPrimary]}
                    onPress={handleEvaluateDiagnosticSession}
                    disabled={diagLoading}
                  >
                    <AppText size={13} bold color={colors.textInverse}>
                      {diagLoading ? 'Evaluando...' : 'Evaluar Post-Test'}
                    </AppText>
                  </Pressable>
                )}
              </View>
            </AppCard>

            {/* Live Diagnostic Evaluation Result */}
            {diagEvaluation && (
              <AppCard style={[styles.card, { borderColor: colors.primary, borderWidth: 1.5 }]}>
                <AppText size={16} bold color={colors.primaryDark}>
                  Resultado Post-Test Evaluado por CRE
                </AppText>

                <View style={styles.diagResultGrid}>
                  <View style={styles.diagResultItem}>
                    <AppText size={11} color={colors.textMuted}>Nivel Asignado Efectivo</AppText>
                    <AppText size={20} bold color={colors.primaryDark}>
                      Nivel {diagEvaluation.clinical_evaluation.assigned_level_effective}
                    </AppText>
                  </View>
                  <View style={styles.diagResultItem}>
                    <AppText size={11} color={colors.textMuted}>Tickets de Rezago</AppText>
                    <AppText size={14} bold color={diagEvaluation.clinical_evaluation.lag_tickets_emitted ? colors.warning : colors.primaryDark}>
                      {diagEvaluation.clinical_evaluation.lag_tickets_emitted
                        ? `Activos: [${diagEvaluation.clinical_evaluation.target_lag_phonemes.join(', ')}]`
                        : 'Ninguno'}
                    </AppText>
                  </View>
                  <View style={styles.diagResultItem}>
                    <AppText size={11} color={colors.textMuted}>Metricas LME / RTL</AppText>
                    <AppText size={14} bold color={colors.text}>
                      {diagEvaluation.computed_metrics.lme} / {diagEvaluation.computed_metrics.rtl}
                    </AppText>
                  </View>
                  <View style={styles.diagResultItem}>
                    <AppText size={11} color={colors.textMuted}>ICG / IAC</AppText>
                    <AppText size={14} bold color={colors.text}>
                      {diagEvaluation.computed_metrics.icg}% / {diagEvaluation.computed_metrics.iac}%
                    </AppText>
                  </View>
                </View>

                <View style={styles.codeBox}>
                  <AppText size={11} bold color={colors.textMuted}>Memoria RAG Persistida en Vector DB:</AppText>
                  <AppText size={11} color={colors.text} style={styles.codeText}>
                    {diagEvaluation.rag_summary_text}
                  </AppText>
                </View>
              </AppCard>
            )}

            {/* Diagnostic Recipe Inspector */}
            {diagRecipe && (
              <AppCard style={styles.card}>
                <AppText size={14} bold color={colors.text}>
                  Receta Diagnostica Generada ({diagRecipe.session_id})
                </AppText>
                <AppText size={12} color={colors.textMuted}>
                  {diagRecipe.activities.length} actividades no andamiadas preparadas
                </AppText>

                <View style={styles.codeBox}>
                  <AppText size={11} color={colors.text} style={styles.codeText}>
                    {JSON.stringify(diagRecipe, null, 2)}
                  </AppText>
                </View>
              </AppCard>
            )}
          </View>
        )}

        {/* ========================================================================= */}
        {/* TAB 2: RECETAS Y SESIONES */}
        {/* ========================================================================= */}
        {activeTab === 'RECIPES' && (
          <View style={styles.sectionContainer}>
            <AppCard style={styles.card}>
              <AppText size={16} bold color={colors.primaryDark}>
                Compilador de Recetas Diarias (/api/v1/sessions/recipe/{'{patient_id}'})
              </AppText>
              <AppText size={12} color={colors.textMuted}>
                Ensambla actividades segun nivel, espaciado temporal y limite de dosificacion AAP.
              </AppText>

              <View style={styles.modeSelectorRow}>
                {(['REGULAR_LESSON', 'DIAGNOSTIC'] as const).map((m) => (
                  <Pressable
                    key={m}
                    style={[styles.modePill, recipeMode === m && styles.modePillActive]}
                    onPress={() => setRecipeMode(m)}
                  >
                    <AppText
                      size={12}
                      bold={recipeMode === m}
                      color={recipeMode === m ? colors.textInverse : colors.text}
                    >
                      {m}
                    </AppText>
                  </Pressable>
                ))}
              </View>

              <View style={styles.actionsRow}>
                <Pressable
                  style={[styles.btn, styles.btnPrimary]}
                  onPress={handleCompileRecipe}
                  disabled={recipeLoading}
                >
                  {recipeLoading ? (
                    <ActivityIndicator size="small" color={colors.textInverse} />
                  ) : (
                    <AppText size={13} bold color={colors.textInverse}>
                      Compilar Receta Dinamica
                    </AppText>
                  )}
                </Pressable>

                <Pressable
                  style={[styles.btn, styles.btnSecondary]}
                  onPress={handleLaunchRecipeInRunner}
                >
                  <View style={{ flexDirection: 'row', alignItems: 'center', gap: 4 }}>
                    <AppText size={13} bold color={colors.primaryDark}>
                      Ejecutar en Session Runner
                    </AppText>
                    <Ionicons name="arrow-forward" size={14} color={colors.primaryDark} />
                  </View>
                </Pressable>
              </View>
            </AppCard>

            {compiledRecipe && (
              <AppCard style={styles.card}>
                <AppText size={15} bold color={colors.text}>
                  Receta Compilada: {compiledRecipe.session_id}
                </AppText>
                <AppText size={12} color={colors.textMuted}>
                  Nivel Asignado: {compiledRecipe.assigned_level} | Max Duracion: {compiledRecipe.max_duration_sec}s
                </AppText>

                <View style={styles.activityList}>
                  {compiledRecipe.activities.map((act, idx) => (
                    <View key={act.activity_id} style={styles.activityItem}>
                      <View style={styles.activityHeader}>
                        <AppText size={13} bold color={colors.primaryDark}>
                          {idx + 1}. {act.template} ({act.hardware})
                        </AppText>
                        <View style={styles.metricBadge}>
                          <AppText size={10} bold color={colors.textInverse}>
                            {act.target_metric}
                          </AppText>
                        </View>
                      </View>
                      <AppText size={11} color={colors.textMuted}>
                        Palabra: {act.config.target_word || 'N/A'} | Timeout: {act.config.timeout_sec}s | Remedial: {act.is_lag_ticket_remediation ? 'SI' : 'NO'}
                      </AppText>
                    </View>
                  ))}
                </View>

                <View style={styles.codeBox}>
                  <AppText size={11} color={colors.text} style={styles.codeText}>
                    {JSON.stringify(compiledRecipe, null, 2)}
                  </AppText>
                </View>
              </AppCard>
            )}
          </View>
        )}

        {/* ========================================================================= */}
        {/* TAB 3: TELEMETRIA, CELERY Y DELIBERACION LLM */}
        {/* ========================================================================= */}
        {activeTab === 'TELEMETRY' && (
          <View style={styles.sectionContainer}>
            <AppCard style={styles.card}>
              <AppText size={16} bold color={colors.primaryDark}>
                Auditoria de Telemetria y Estado Clinico
              </AppText>
              <AppText size={12} color={colors.textMuted}>
                Consulte el estado asincrono de sesiones registradas en el broker Celery y la base de datos PostgreSQL.
              </AppText>

              <View style={{ marginVertical: SPACING.sm }}>
                <AppText size={11} bold color={colors.text}>ID de Sesion Clinica:</AppText>
                <TextInput
                  style={styles.textInput}
                  value={telemetrySessionId}
                  onChangeText={setTelemetrySessionId}
                  placeholder="Ej: SES_20261102_CF6E"
                  placeholderTextColor={colors.textMuted}
                />
              </View>

              <View style={styles.actionsRow}>
                <Pressable
                  style={[styles.btn, styles.btnPrimary]}
                  onPress={handleCheckStatus}
                  disabled={telemetryLoading}
                >
                  {telemetryLoading ? (
                    <ActivityIndicator size="small" color={colors.textInverse} />
                  ) : (
                    <AppText size={13} bold color={colors.textInverse}>
                      Consultar Estado (/telemetry/status)
                    </AppText>
                  )}
                </Pressable>

                <Pressable
                  style={[styles.btn, styles.btnSecondary]}
                  onPress={handleFetchEvaluation}
                  disabled={telemetryLoading}
                >
                  <AppText size={13} bold color={colors.primaryDark}>
                    Cargar Deliberacion Clinica
                  </AppText>
                </Pressable>
              </View>
            </AppCard>

            {telemetryStatus && (
              <AppCard style={styles.card}>
                <View style={styles.cardHeader}>
                  <AppText size={15} bold color={colors.text}>
                    Estado en Broker Celery / DB
                  </AppText>
                  <View
                    style={[
                      styles.statusPill,
                      {
                        backgroundColor:
                          telemetryStatus.status === 'PROCESSED'
                            ? colors.primaryLight
                            : colors.warningLight,
                      },
                    ]}
                  >
                    <AppText size={12} bold color={colors.primaryDark}>
                      {telemetryStatus.status}
                    </AppText>
                  </View>
                </View>
                <AppText size={12} color={colors.textMuted}>
                  Sesion: {telemetryStatus.session_id} | Paciente: {telemetryStatus.patient_id}
                </AppText>
              </AppCard>
            )}

            {clinicalEvaluation && (
              <AppCard style={[styles.card, { borderColor: colors.primary, borderWidth: 1.5 }]}>
                <AppText size={16} bold color={colors.primaryDark}>
                  Deliberacion Clinica Gemini LLM (/sessions/{'{id}'}/evaluation)
                </AppText>

                <View style={styles.diagResultGrid}>
                  <View style={styles.diagResultItem}>
                    <AppText size={11} color={colors.textMuted}>Decision de Nivel</AppText>
                    <AppText size={18} bold color={colors.primaryDark}>
                      {clinicalEvaluation.clinical_evaluation.level_change} (Niv {clinicalEvaluation.clinical_evaluation.assigned_level_effective})
                    </AppText>
                  </View>
                  <View style={styles.diagResultItem}>
                    <AppText size={11} color={colors.textMuted}>Sesiones Deficitarias</AppText>
                    <AppText size={18} bold color={colors.text}>
                      {clinicalEvaluation.clinical_evaluation.consecutive_deficitary_sessions}
                    </AppText>
                  </View>
                </View>

                <View style={styles.codeBox}>
                  <AppText size={12} bold color={colors.text}>Reporte Padres Generado:</AppText>
                  <AppText size={11} color={colors.text} style={styles.codeText}>
                    {clinicalEvaluation.parent_report_markdown}
                  </AppText>
                </View>
              </AppCard>
            )}
          </View>
        )}

        {/* ========================================================================= */}
        {/* TAB 4: DICCIONARIO MAESTRO DE ESTIMULOS */}
        {/* ========================================================================= */}
        {activeTab === 'DICTIONARY' && (
          <View style={styles.sectionContainer}>
            <AppCard style={styles.card}>
              <AppText size={16} bold color={colors.primaryDark}>
                Explorador de Atomos Fonoaudiologicos (/dictionary/atoms)
              </AppText>
              <AppText size={12} color={colors.textMuted}>
                Filtra y prueba los 28 estimulos linguisticos sembrados en PostgreSQL.
              </AppText>

              <View style={styles.filterGrid}>
                <View style={styles.filterBox}>
                  <AppText size={11} bold color={colors.text}>Nivel (1 a 5):</AppText>
                  <TextInput
                    style={styles.textInputSm}
                    value={dictLevel}
                    onChangeText={setDictLevel}
                    placeholder="Todos"
                    placeholderTextColor={colors.textMuted}
                    keyboardType="numeric"
                  />
                </View>

                <View style={styles.filterBox}>
                  <AppText size={11} bold color={colors.text}>Hardware:</AppText>
                  <TextInput
                    style={styles.textInputSm}
                    value={dictHardware}
                    onChangeText={setDictHardware}
                    placeholder="T-S, V-M..."
                    placeholderTextColor={colors.textMuted}
                  />
                </View>

                <View style={styles.filterBox}>
                  <AppText size={11} bold color={colors.text}>Plantilla:</AppText>
                  <TextInput
                    style={styles.textInputSm}
                    value={dictTemplate}
                    onChangeText={setDictTemplate}
                    placeholder="Nombrador..."
                    placeholderTextColor={colors.textMuted}
                  />
                </View>

                <View style={styles.filterBox}>
                  <AppText size={11} bold color={colors.text}>Categoria:</AppText>
                  <TextInput
                    style={styles.textInputSm}
                    value={dictCategory}
                    onChangeText={setDictCategory}
                    placeholder="animales..."
                    placeholderTextColor={colors.textMuted}
                  />
                </View>
              </View>

              <Pressable
                style={[styles.btn, styles.btnPrimary, { marginTop: SPACING.xs }]}
                onPress={handleSearchDictionary}
                disabled={dictLoading}
              >
                {dictLoading ? (
                  <ActivityIndicator size="small" color={colors.textInverse} />
                ) : (
                  <AppText size={13} bold color={colors.textInverse}>
                    Buscar Atomos en el Diccionario
                  </AppText>
                )}
              </Pressable>
            </AppCard>

            {dictAtoms && (
              <View style={styles.atomsGrid}>
                <AppText size={14} bold color={colors.text}>
                  Se encontraron {dictAtoms.total} atomos fonoaudiologicos:
                </AppText>

                {dictAtoms.items.map((atom) => {
                  const imageUrl =
                    (atom.config.display_image_url as string) ||
                    (atom.config.options as any[])?.[0]?.image_url;
                  const audioUrl =
                    (atom.config.audio_stimulus_url as string) ||
                    (atom.config.instruction_audio_url as string);

                  return (
                    <AppCard key={atom.atom_id} style={styles.atomCard}>
                      <View style={styles.atomTop}>
                        <View style={styles.atomBadge}>
                          <AppText size={10} bold color={colors.textInverse}>
                            NIVEL {atom.suggested_level}
                          </AppText>
                        </View>
                        <AppText size={13} bold color={colors.primaryDark}>
                          {atom.atom_id}
                        </AppText>
                        <View style={styles.hwBadge}>
                          <AppText size={10} bold color={colors.primaryDark}>
                            {atom.hardware}
                          </AppText>
                        </View>
                      </View>

                      <AppText size={12} bold color={colors.text}>
                        {atom.template} ({atom.target_metric})
                      </AppText>
                      <AppText size={11} color={colors.textMuted}>
                        Categoria: {atom.semantic_category} | Fonema: {atom.target_phoneme || 'N/A'}
                      </AppText>

                      <View style={styles.atomActions}>
                        {audioUrl && (
                          <Pressable
                            style={styles.audioBtn}
                            onPress={() => handlePlayAtomAudio(audioUrl)}
                          >
                            <AppText size={11} bold color={colors.primaryDark}>
                              Reproducir Audio
                            </AppText>
                          </Pressable>
                        )}

                        <Pressable
                          style={styles.detailBtn}
                          onPress={() => setSelectedAtom(atom)}
                        >
                          <AppText size={11} color={colors.textMuted}>
                            Ver JSON
                          </AppText>
                        </Pressable>
                      </View>
                    </AppCard>
                  );
                })}
              </View>
            )}

            {selectedAtom && (
              <AppCard style={styles.card}>
                <View style={styles.cardHeader}>
                  <AppText size={14} bold color={colors.text}>
                    Detalle JSON: {selectedAtom.atom_id}
                  </AppText>
                  <Pressable onPress={() => setSelectedAtom(null)}>
                    <Ionicons name="close" size={16} color={colors.danger} />
                  </Pressable>
                </View>
                <View style={styles.codeBox}>
                  <AppText size={11} color={colors.text} style={styles.codeText}>
                    {JSON.stringify(selectedAtom, null, 2)}
                  </AppText>
                </View>
              </AppCard>
            )}
          </View>
        )}

        {/* ========================================================================= */}
        {/* TAB 5: GESTION DE PACIENTES, NOTAS DE TUTOR Y MEMORIA RAG */}
        {/* ========================================================================= */}
        {activeTab === 'PATIENTS' && (
          <View style={styles.sectionContainer}>
            {/* Create Patient Card */}
            <AppCard style={styles.card}>
              <AppText size={16} bold color={colors.primaryDark}>
                Registrar Nuevo Paciente (/api/v1/patients/)
              </AppText>
              <AppText size={12} color={colors.textMuted}>
                Crea un perfil de nino asociado al tutor autenticado ({guardian?.email}).
              </AppText>

              <View style={styles.inputGrid}>
                <View style={styles.inputField}>
                  <AppText size={11} bold color={colors.text}>Nombre:</AppText>
                  <TextInput
                    style={styles.textInput}
                    value={newFirstName}
                    onChangeText={setNewFirstName}
                    placeholder="Ej. Mateo"
                    placeholderTextColor={colors.textMuted}
                  />
                </View>

                <View style={styles.inputField}>
                  <AppText size={11} bold color={colors.text}>Apellido:</AppText>
                  <TextInput
                    style={styles.textInput}
                    value={newLastName}
                    onChangeText={setNewLastName}
                    placeholder="Ej. Gomez"
                    placeholderTextColor={colors.textMuted}
                  />
                </View>

                <View style={styles.inputField}>
                  <AppText size={11} bold color={colors.text}>Nivel Inicial (1 a 5):</AppText>
                  <TextInput
                    style={styles.textInput}
                    value={newInitialLevel}
                    onChangeText={setNewInitialLevel}
                    keyboardType="numeric"
                  />
                </View>
              </View>

              <Pressable
                style={[styles.btn, styles.btnPrimary, { marginTop: SPACING.xs }]}
                onPress={handleCreatePatient}
                disabled={patientLoading}
              >
                {patientLoading ? (
                  <ActivityIndicator size="small" color={colors.textInverse} />
                ) : (
                  <AppText size={13} bold color={colors.textInverse}>
                    Crear Paciente en PostgreSQL
                  </AppText>
                )}
              </Pressable>
            </AppCard>

            {/* Tutor Context Note Card */}
            <AppCard style={styles.card}>
              <AppText size={16} bold color={colors.primaryDark}>
                Enviar Nota de Contexto Tutor (/patients/{'{id}'}/tutor-note)
              </AppText>
              <AppText size={12} color={colors.textMuted}>
                Aplica inercia clinica para evitar penalizaciones si el nino esta cansado o enfermo.
              </AppText>

              <View style={styles.tagsRow}>
                {['CANSADO', 'FIEBRE', 'DESMOTIVADO', 'MEDICADO', 'VIAJE'].map((tag) => (
                  <Pressable
                    key={tag}
                    style={[styles.tagPill, tutorTag === tag && styles.tagPillActive]}
                    onPress={() => setTutorTag(tag)}
                  >
                    <AppText
                      size={11}
                      bold={tutorTag === tag}
                      color={tutorTag === tag ? colors.textInverse : colors.text}
                    >
                      {tag}
                    </AppText>
                  </Pressable>
                ))}
              </View>

              <TextInput
                style={[styles.textInput, { height: 60, textAlignVertical: 'top' }]}
                value={tutorNoteText}
                onChangeText={setTutorNoteText}
                multiline
                placeholder="Detalle de observacion del tutor..."
                placeholderTextColor={colors.textMuted}
              />

              <Pressable
                style={[styles.btn, styles.btnSecondary]}
                onPress={handleSubmitTutorNote}
              >
                <AppText size={13} bold color={colors.primaryDark}>
                  Guardar Nota de Contexto
                </AppText>
              </Pressable>

              {tutorNoteStatus && (
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 4, marginTop: 4 }}>
                  <Ionicons name="checkmark-circle" size={14} color={colors.primary} />
                  <AppText size={12} bold color={colors.primary}>
                    {tutorNoteStatus}
                  </AppText>
                </View>
              )}
            </AppCard>

            {/* RAG Clinical Memories Card */}
            <AppCard style={styles.card}>
              <View style={styles.cardHeader}>
                <AppText size={16} bold color={colors.primaryDark}>
                  Memorias Clinicas RAG (/patients/{'{id}'}/memories)
                </AppText>
                <Pressable onPress={handleLoadMemories}>
                  <AppText size={12} bold color={colors.primary}>Refrescar</AppText>
                </Pressable>
              </View>
              <AppText size={12} color={colors.textMuted}>
                Embeddings vectoriales de sesiones pasadas recuperados para contextualizar al LLM.
              </AppText>

              {memoriesLoading ? (
                <ActivityIndicator size="small" color={colors.primary} />
              ) : memories.length === 0 ? (
                <AppText size={13} color={colors.textMuted}>
                  No hay memorias RAG aun para este paciente. Ejecuta una evaluacion primero.
                </AppText>
              ) : (
                <View style={styles.memoriesList}>
                  {memories.map((m) => (
                    <View key={m.memory_id} style={styles.memoryItem}>
                      <View style={styles.memoryHeader}>
                        <AppText size={11} bold color={colors.primaryDark}>
                          Memoria #{m.memory_id} ({m.session_id})
                        </AppText>
                        <AppText size={10} color={colors.textMuted}>
                          {m.created_at ? new Date(m.created_at).toLocaleDateString() : ''}
                        </AppText>
                      </View>
                      <AppText size={12} color={colors.text} style={styles.memoryText}>
                        {m.rag_summary}
                      </AppText>
                    </View>
                  ))}
                </View>
              )}
            </AppCard>
          </View>
        )}
      </ScrollView>
      <BottomBar mode="parents" activeRoute={ROUTES.BACKEND_CONSOLE} />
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
    header: {
      flexDirection: 'row',
      alignItems: 'center',
      paddingHorizontal: SPACING.md,
      paddingVertical: SPACING.sm,
      backgroundColor: colors.surface,
      borderBottomWidth: 1,
      borderBottomColor: colors.borderLight,
      gap: SPACING.sm,
    },
    backButton: {
      width: 36,
      height: 36,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.surfaceAlt,
      alignItems: 'center',
      justifyContent: 'center',
    },
    headerTitleBox: {
      flex: 1,
      gap: 2,
    },
    serverStatusRow: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: 6,
    },
    statusDot: {
      width: 8,
      height: 8,
      borderRadius: 4,
    },
    parentsLink: {
      paddingHorizontal: SPACING.sm,
      paddingVertical: 6,
      backgroundColor: colors.primaryLight,
      borderRadius: RADIUS.pill,
    },
    patientStrip: {
      flexDirection: 'row',
      alignItems: 'center',
      paddingHorizontal: SPACING.md,
      paddingVertical: 8,
      backgroundColor: colors.surfaceAlt,
      borderBottomWidth: 1,
      borderBottomColor: colors.borderLight,
    },
    patientPill: {
      paddingHorizontal: SPACING.md,
      paddingVertical: 4,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.surface,
      borderWidth: 1,
      borderColor: colors.border,
    },
    patientPillActive: {
      backgroundColor: colors.primary,
      borderColor: colors.primaryDark,
    },
    tabsContainer: {
      backgroundColor: colors.surface,
      borderBottomWidth: 1,
      borderBottomColor: colors.borderLight,
    },
    tabsRow: {
      paddingHorizontal: SPACING.sm,
      gap: 4,
      paddingVertical: 6,
    },
    tabButton: {
      paddingHorizontal: SPACING.md,
      paddingVertical: 8,
      borderRadius: RADIUS.pill,
      backgroundColor: 'transparent',
    },
    tabButtonActive: {
      backgroundColor: colors.primaryLight,
    },
    content: {
      padding: SPACING.md,
      gap: SPACING.md,
      paddingBottom: SPACING.xxl,
      maxWidth: 820,
      width: '100%',
      alignSelf: 'center',
    },
    sectionContainer: {
      gap: SPACING.md,
    },
    card: {
      backgroundColor: colors.surface,
      borderRadius: RADIUS.md,
      padding: SPACING.md,
      gap: SPACING.sm,
      borderWidth: 1,
      borderColor: colors.borderLight,
    },
    cardHeader: {
      flexDirection: 'row',
      justifyContent: 'space-between',
      alignItems: 'center',
      gap: SPACING.xs,
    },
    inputRow: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.md,
      flexWrap: 'wrap',
    },
    inputField: {
      flex: 1,
      minWidth: 160,
      gap: 4,
    },
    textInput: {
      height: 42,
      backgroundColor: colors.surfaceAlt,
      borderRadius: RADIUS.sm,
      borderWidth: 1,
      borderColor: colors.border,
      paddingHorizontal: SPACING.sm,
      fontSize: 14,
      color: colors.text,
    },
    textInputSm: {
      height: 36,
      backgroundColor: colors.surfaceAlt,
      borderRadius: RADIUS.sm,
      borderWidth: 1,
      borderColor: colors.border,
      paddingHorizontal: SPACING.xs,
      fontSize: 12,
      color: colors.text,
    },
    formulaBox: {
      padding: SPACING.sm,
      borderRadius: RADIUS.sm,
      backgroundColor: colors.surfaceAlt,
      borderLeftWidth: 3,
      borderLeftColor: colors.primary,
      gap: 2,
    },
    actionsRow: {
      flexDirection: 'row',
      gap: SPACING.sm,
      flexWrap: 'wrap',
      marginTop: SPACING.xs,
    },
    btn: {
      flex: 1,
      minWidth: 160,
      height: 44,
      borderRadius: RADIUS.sm,
      alignItems: 'center',
      justifyContent: 'center',
      paddingHorizontal: SPACING.md,
    },
    btnPrimary: {
      backgroundColor: colors.primary,
    },
    btnSecondary: {
      backgroundColor: colors.surfaceAlt,
      borderWidth: 1.5,
      borderColor: colors.border,
    },
    simBtnRow: {
      flexDirection: 'row',
      gap: SPACING.sm,
      flexWrap: 'wrap',
      marginTop: SPACING.xs,
    },
    simBtn: {
      flex: 1,
      minWidth: 180,
      padding: SPACING.sm,
      borderRadius: RADIUS.sm,
      backgroundColor: colors.surfaceAlt,
      borderWidth: 1.5,
      gap: 2,
    },
    diagResultGrid: {
      flexDirection: 'row',
      flexWrap: 'wrap',
      gap: SPACING.sm,
      justifyContent: 'space-between',
      marginTop: SPACING.xs,
    },
    diagResultItem: {
      width: '48%',
      backgroundColor: colors.surfaceAlt,
      padding: SPACING.sm,
      borderRadius: RADIUS.sm,
      gap: 2,
    },
    codeBox: {
      backgroundColor: colors.surfaceAlt,
      padding: SPACING.sm,
      borderRadius: RADIUS.sm,
      borderWidth: 1,
      borderColor: colors.borderLight,
      maxHeight: 240,
    },
    codeText: {
      fontFamily: 'monospace',
      lineHeight: 16,
    },
    modeSelectorRow: {
      flexDirection: 'row',
      gap: SPACING.xs,
    },
    modePill: {
      paddingHorizontal: SPACING.md,
      paddingVertical: 6,
      borderRadius: RADIUS.pill,
      backgroundColor: colors.surfaceAlt,
      borderWidth: 1,
      borderColor: colors.border,
    },
    modePillActive: {
      backgroundColor: colors.primary,
      borderColor: colors.primaryDark,
    },
    activityList: {
      gap: SPACING.xs,
      marginTop: SPACING.xs,
    },
    activityItem: {
      backgroundColor: colors.surfaceAlt,
      padding: SPACING.sm,
      borderRadius: RADIUS.sm,
      gap: 2,
    },
    activityHeader: {
      flexDirection: 'row',
      justifyContent: 'space-between',
      alignItems: 'center',
    },
    metricBadge: {
      backgroundColor: colors.primary,
      paddingHorizontal: 6,
      paddingVertical: 2,
      borderRadius: 4,
    },
    statusPill: {
      paddingHorizontal: SPACING.sm,
      paddingVertical: 4,
      borderRadius: RADIUS.pill,
    },
    filterGrid: {
      flexDirection: 'row',
      flexWrap: 'wrap',
      gap: SPACING.sm,
    },
    filterBox: {
      width: '48%',
      gap: 2,
    },
    atomsGrid: {
      gap: SPACING.sm,
    },
    atomCard: {
      backgroundColor: colors.surface,
      padding: SPACING.sm,
      borderRadius: RADIUS.sm,
      borderWidth: 1,
      borderColor: colors.borderLight,
      gap: 4,
    },
    atomTop: {
      flexDirection: 'row',
      alignItems: 'center',
      gap: SPACING.xs,
    },
    atomBadge: {
      backgroundColor: colors.primary,
      paddingHorizontal: 6,
      paddingVertical: 2,
      borderRadius: 4,
    },
    hwBadge: {
      backgroundColor: colors.primaryLight,
      paddingHorizontal: 6,
      paddingVertical: 2,
      borderRadius: 4,
    },
    atomActions: {
      flexDirection: 'row',
      gap: SPACING.sm,
      marginTop: 4,
    },
    audioBtn: {
      paddingHorizontal: SPACING.sm,
      paddingVertical: 4,
      backgroundColor: colors.primaryLight,
      borderRadius: RADIUS.pill,
    },
    detailBtn: {
      paddingHorizontal: SPACING.sm,
      paddingVertical: 4,
    },
    inputGrid: {
      flexDirection: 'row',
      flexWrap: 'wrap',
      gap: SPACING.sm,
    },
    tagsRow: {
      flexDirection: 'row',
      flexWrap: 'wrap',
      gap: SPACING.xs,
    },
    tagPill: {
      paddingHorizontal: SPACING.md,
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
    memoriesList: {
      gap: SPACING.xs,
      marginTop: SPACING.xs,
    },
    memoryItem: {
      backgroundColor: colors.surfaceAlt,
      padding: SPACING.sm,
      borderRadius: RADIUS.sm,
      borderLeftWidth: 3,
      borderLeftColor: colors.primary,
      gap: 2,
    },
    memoryHeader: {
      flexDirection: 'row',
      justifyContent: 'space-between',
    },
    memoryText: {
      lineHeight: 18,
    },
  });
