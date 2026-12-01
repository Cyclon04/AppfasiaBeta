// eslint-disable-next-line @typescript-eslint/no-require-imports
const Module = require('module');
const origResolve = Module._resolveFilename;
Module._resolveFilename = function(req: string, ...args: any[]) {
  if (req === 'react-native') req = 'react-native-web';
  return origResolve.call(this, req, ...args);
};

function assert(condition: unknown, message?: string) {
  if (!condition) throw new Error(message || 'Assertion failed');
}
assert.strictEqual = function (a: unknown, b: unknown, message?: string) {
  if (a !== b) throw new Error(message || `Expected ${a} === ${b}`);
};
import {
  MockASRService,
  calculatePositionalPhonemeIpf,
  spanishWordToPhonemes,
} from '../src/services/audio/MockASRService';
import { NoiseVADService } from '../src/services/audio/NoiseVADService';
import { SpeechTTSService } from '../src/services/audio/SpeechTTSService';
import { AdaptiveDiagnosticEngine } from '../src/engine/diagnostic/AdaptiveDiagnosticEngine';
import { ASRService } from '../src/services/audio/ASRService';
import { CHARACTER_EXPRESSIONS, CharacterExpression } from '../src/types/character';
import { OfflineSyncManager } from '../src/services/sync/OfflineSyncManager';
import { TelemetryBuilder } from '../src/engine/telemetry/TelemetryBuilder';
import { SessionFSM } from '../src/engine/fsm/SessionFSM';
import { SessionRecipe } from '../src/types/recipe';

async function testMockASR() {
  console.log('[TEST 1] Verificando MockASRService y alineacion fonetica...');

  // Perfect articulation
  MockASRService.setSimulationMode('PERFECT');
  const res1 = await MockASRService.evaluateSpeech('pato', ['p', 'a', 't', 'o'], 'p', 80.0);
  assert.strictEqual(res1.ipf_score, 100.0, 'IPF perfecto debe ser 100.0');
  assert.strictEqual(res1.is_success, true, 'Debe ser exitoso con 100%');

  // Target omission
  MockASRService.setSimulationMode('OMISSION_TARGET');
  const res2 = await MockASRService.evaluateSpeech('pato', ['p', 'a', 't', 'o'], 'p', 80.0);
  assert.strictEqual(res2.detected_phonemes.includes('p'), false, 'El fonema /p/ debio ser omitido');
  assert.strictEqual(res2.ipf_score, 75.0, 'IPF con 3 de 4 fonemas debe ser 75%');
  assert.strictEqual(res2.is_success, false, '75% debe ser menor al umbral de 80%');

  // Garbled / low articulation
  MockASRService.setSimulationMode('GARBLED');
  const res3 = await MockASRService.evaluateSpeech('pato', ['p', 'a', 't', 'o'], 'p', 80.0);
  assert(res3.ipf_score < 50.0, 'Articulacion distorsionada debe tener IPF < 50%');

  console.log('[OK] MockASRService verificado exitosamente.');
}

async function testNoiseVAD() {
  console.log('[TEST 2] Verificando NoiseVADService y umbral SNR...');
  const result = await NoiseVADService.measureAmbientNoise(100);
  assert(typeof result.avgDbfs === 'number', 'avgDbfs debe ser un numero');
  assert(result.avgDbfs <= -25.0, 'El ruido medido debe estar por debajo de -25 dBFS');
  assert.strictEqual(result.isAcceptable, true, 'Debe indicar que el ambiente es aceptable');
  console.log('[OK] NoiseVADService verificado exitosamente.');
}

async function testTelemetryBuilder() {
  console.log('[TEST 3] Verificando TelemetryBuilder y esquema JSON...');
  const log = TelemetryBuilder.buildLog({
    sessionId: 'SES_TEST_01',
    patientId: 'PAT_TEST_01',
    startTimeUnix: 1700000000,
    endTimeUnix: 1700000720,
    terminationReason: 'COMPLETED_NORMALLY',
    ambientSnrReadings: [-32.5, -34.0],
    events: [
      {
        activity_id: 'ACT_01',
        hardware_used: 'T-S',
        attempt: 1,
        status: 'VALID_RESPONSE',
        tra_sec: 2.15,
        scaffolding_used: false,
        selected_option_id: 'OPT_1',
        is_correct: true,
      },
    ],
    minigamesTriggered: 0,
    tutorContextTags: ['DORMIO_BIEN'],
  });

  assert.strictEqual(log.session_id, 'SES_TEST_01');
  assert.strictEqual(log.patient_id, 'PAT_TEST_01');
  assert.strictEqual(log.termination_reason, 'COMPLETED_NORMALLY');
  assert.strictEqual(log.ambient_snr_avg_dbfs, -33.2);
  assert.strictEqual(log.events.length, 1);
  assert.strictEqual(typeof log.events[0].tra_sec, 'number');
  assert.strictEqual(log.tutor_context_tags?.[0], 'DORMIO_BIEN');

  // Verify incremental draft methods
  await TelemetryBuilder.saveIncrementalDraft('SES_TEST_01', log.events);
  const draft = await TelemetryBuilder.getIncrementalDraft('SES_TEST_01');
  assert(draft !== null && draft.length === 1, 'El borrador incremental debe persistirse');
  await TelemetryBuilder.clearIncrementalDraft('SES_TEST_01');
  const clearedDraft = await TelemetryBuilder.getIncrementalDraft('SES_TEST_01');
  assert.strictEqual(clearedDraft, null, 'El borrador incremental debe haberse limpiado');

  console.log('[OK] TelemetryBuilder verificado exitosamente.');
}

async function testFSMRegularLesson() {
  console.log('[TEST 4] Verificando FSM de sesion regular con las 3 plantillas...');

  const recipe: SessionRecipe = {
    session_id: 'SES_FSM_REG_01',
    patient_id: 'PAT_01',
    mode: 'REGULAR_LESSON',
    assigned_level: 2,
    max_duration_sec: 720,
    narrative: {
      theme: 'Exploradores_Granja',
      avatar_intro_tts: 'Hola Mateo!',
      avatar_outro_tts: 'Gran trabajo!',
    },
    activities: [
      {
        activity_id: 'ACT_01',
        template: 'El_Identificador',
        hardware: 'T-S',
        target_metric: 'ICR',
        config: {
          timeout_sec: 10.0,
          options: [
            { option_id: 'OPT_1', image_url: 'vaca.png', is_correct: true },
            { option_id: 'OPT_2', image_url: 'perro.png', is_correct: false },
          ],
        },
      },
      {
        activity_id: 'ACT_02',
        template: 'El_Nombrador',
        hardware: 'V-M',
        target_metric: 'IPF',
        config: {
          timeout_sec: 10.0,
          target_word: 'Pato',
          expected_phonemes: ['p', 'a', 't', 'o'],
          target_phoneme: 'p',
          min_ipf_threshold: 80.0,
          fallback_ts_options: [
            { option_id: 'FB_1', image_url: 'pato.png', is_correct: true },
            { option_id: 'FB_2', image_url: 'gato.png', is_correct: false },
          ],
        },
      },
      {
        activity_id: 'ACT_03',
        template: 'El_Constructor',
        hardware: 'T-A',
        target_metric: 'ICG',
        config: {
          timeout_sec: 15.0,
          draggable_blocks: [
            { block_id: 'B1', text: 'el', correct_position: 1 },
            { block_id: 'B2', text: 'perro', correct_position: 2 },
          ],
        },
      },
    ],
  };

  const fsm = new SessionFSM(recipe);
  const statesVisited: string[] = [];

  fsm.subscribe((state) => {
    statesVisited.push(state);
  });

  await fsm.startSession();
  assert(
    statesVisited.includes('BOOTSTRAPPING') || statesVisited.includes('PRELOADING_ASSETS'),
    'Debe precargar activos / bootstrapping'
  );
  assert(
    statesVisited.includes('PRE_ACTIVITY_SNR_CHECK') || statesVisited.includes('CHECK_SNR'),
    'Debe revisar nivel de ruido ambiental'
  );
  assert(statesVisited.includes('AWAITING_RESPONSE'), 'Debe esperar respuesta');

  // Step 1: Actividad T-S (El_Identificador)
  await fsm.submitOptionSelection('OPT_1');
  let ctx = fsm.getContext();
  assert.strictEqual(ctx.events[0].is_correct, true, 'Respuesta T-S debe ser correcta');

  // Step 2: Actividad V-M (El_Nombrador)
  MockASRService.setSimulationMode('PERFECT');
  await fsm.submitSpeechUtterance();
  ctx = fsm.getContext();
  assert.strictEqual(ctx.events[1].hardware_used, 'V-M', 'Evento 2 debe ser modalidad V-M');
  assert.strictEqual(ctx.events[1].ipf_score, 100.0, 'IPF debe ser 100%');

  // Step 3: Actividad T-A (El_Constructor)
  await fsm.submitBlockOrdering(true);
  ctx = fsm.getContext();
  assert.strictEqual(ctx.events[2].hardware_used, 'T-A', 'Evento 3 debe ser modalidad T-A');
  assert.strictEqual(ctx.isPositiveStreakCelebration, true, '3 aciertos consecutivos deben activar celebracion');

  // Wait for finish
  await new Promise((resolve) => setTimeout(resolve, 100));
  assert(
    statesVisited.includes('SESSION_COMPLETED') || statesVisited.includes('SESSION_FINISHED'),
    'La sesion debe finalizar correctamente'
  );
  assert.strictEqual(ctx.terminationReason, 'COMPLETED_NORMALLY');
  assert.strictEqual(ctx.events.length, 3, 'Deben registrarse 3 eventos de telemetria');

  fsm.destroy();
  console.log('[OK] FSM de sesion regular verificado exitosamente.');
}

async function testFSMFrustrationAndMinigame() {
  console.log('[TEST 5] Verificando guardarrailes clinicos: frustracion y minijuego de rescate...');

  const recipe: SessionRecipe = {
    session_id: 'SES_GUARDRAILS_01',
    patient_id: 'PAT_01',
    mode: 'REGULAR_LESSON',
    assigned_level: 2,
    max_duration_sec: 720,
    narrative: {
      theme: 'Prueba_Guardarrailes',
      avatar_intro_tts: 'Inicio',
      avatar_outro_tts: 'Fin',
    },
    activities: [
      {
        activity_id: 'ACT_FRUST_01',
        template: 'El_Nombrador',
        hardware: 'V-M',
        target_metric: 'IPF',
        config: {
          timeout_sec: 10.0,
          target_word: 'Pato',
          expected_phonemes: ['p', 'a', 't', 'o'],
          target_phoneme: 'p',
          min_ipf_threshold: 80.0,
          fallback_ts_options: [
            { option_id: 'FB_1', image_url: 'pato.png', is_correct: true },
            { option_id: 'FB_2', image_url: 'gato.png', is_correct: false },
          ],
        },
      },
    ],
  };

  const fsm = new SessionFSM(recipe);
  await fsm.startSession();

  // Test Anti-frustration: 3 consecutive low IPF in V-M
  MockASRService.setSimulationMode('GARBLED');
  await fsm.submitSpeechUtterance(); // 1st failure
  await fsm.submitSpeechUtterance(); // 2nd failure -> triggers minigame
  assert.strictEqual(fsm.getState(), 'CONTINGENCY_MINIGAME', '2 fallos deben activar minijuego');

  await fsm.completeContingencyMinigame();

  fsm.destroy();
  console.log('[OK] Guardarrailes clinicos de frustracion y rescate verificados.');
}

async function testFSMDiagnosticBasalCeiling() {
  console.log('[TEST 6] Verificando Modo Diagnostico (Reglas de Piso y Techo)...');

  // Test Basal confirmation (3 consecutive fast successes <= 4s)
  const diagRecipe: SessionRecipe = {
    session_id: 'SES_DIAG_01',
    patient_id: 'PAT_DIAG_01',
    mode: 'DIAGNOSTIC',
    assigned_level: 2,
    max_duration_sec: 600,
    narrative: {
      theme: 'Diagnostico_Inicial',
      avatar_intro_tts: 'Evaluacion',
      avatar_outro_tts: 'Fin',
    },
    activities: Array.from({ length: 10 }).map((_, i) => ({
      activity_id: `DIAG_${i + 1}`,
      template: 'El_Identificador',
      hardware: 'T-S',
      target_metric: 'ICR',
      config: {
        timeout_sec: 6.0,
        options: [{ option_id: 'O1', image_url: 'img.png', is_correct: true }],
      },
    })),
  };

  const fsm = new SessionFSM(diagRecipe);
  await fsm.startSession();

  // 3 consecutive successes with TRA <= 4.0s
  await fsm.submitOptionSelection('O1');
  await fsm.submitOptionSelection('O1');
  await fsm.submitOptionSelection('O1');

  let ctx = fsm.getContext();
  assert.strictEqual(ctx.basalEstablished, true, '3 aciertos consecutivos deben establecer basal');

  fsm.destroy();

  // Test Ceiling cutoff: 3 consecutive failures at floor level cut the diagnostic test
  const diagCeilingRecipe: SessionRecipe = {
    session_id: 'SES_DIAG_02',
    patient_id: 'PAT_DIAG_02',
    mode: 'DIAGNOSTIC',
    assigned_level: 1,
    max_duration_sec: 600,
    narrative: { theme: 'Diag_Techo', avatar_intro_tts: 'Hola', avatar_outro_tts: 'Chao' },
    activities: Array.from({ length: 10 }).map((_, i) => ({
      activity_id: `DIAG_FAIL_${i + 1}`,
      template: 'El_Identificador',
      hardware: 'T-S',
      target_metric: 'ICR',
      config: {
        timeout_sec: 6.0,
        options: [
          { option_id: 'CORRECT', image_url: 'correct.png', is_correct: true },
          { option_id: 'WRONG', image_url: 'wrong.png', is_correct: false },
        ],
      },
    })),
  };

  const fsmCeiling = new SessionFSM(diagCeilingRecipe);
  await fsmCeiling.startSession();

  // 3 consecutive failures
  await fsmCeiling.submitOptionSelection('WRONG');
  await fsmCeiling.submitOptionSelection('WRONG');
  await fsmCeiling.submitOptionSelection('WRONG');

  await new Promise((resolve) => setTimeout(resolve, 100));
  const ceilingCtx = fsmCeiling.getContext();
  assert.strictEqual(
    ceilingCtx.terminationReason,
    'CEILING_REACHED',
    '3 fallos consecutivos en diagnostico deben abortar en CEILING_REACHED'
  );

  fsmCeiling.destroy();
  console.log('[OK] Modo Diagnostico con Reglas de Piso y Techo verificado exitosamente.');
}

async function testFSMMicDisablingAfterTimeouts() {
  console.log('[TEST 7] Verificando proteccion de hardware: 3 timeouts en V-M desactivan microfono...');

  const recipe: SessionRecipe = {
    session_id: 'SES_MIC_TIMEOUT_01',
    patient_id: 'PAT_01',
    mode: 'REGULAR_LESSON',
    assigned_level: 1,
    max_duration_sec: 600,
    narrative: { theme: 'Prueba_Mic', avatar_intro_tts: 'Hola', avatar_outro_tts: 'Chao' },
    activities: [
      {
        activity_id: 'ACT_VM_01',
        template: 'El_Nombrador',
        hardware: 'V-M',
        target_metric: 'IPF',
        config: {
          timeout_sec: 1.0,
          target_word: 'Voz',
          fallback_ts_options: [{ option_id: 'FB_1', image_url: 'fb1.png', is_correct: true }],
        },
      },
    ],
  };

  const fsm = new SessionFSM(recipe);
  await fsm.startSession();

  // 3 consecutive timeouts in V-M
  await fsm.handleTimeout();
  await fsm.handleTimeout();
  await fsm.handleTimeout();

  const ctx = fsm.getContext();
  assert.strictEqual(ctx.isMicPermanentlyDisabled, true, '3 timeouts seguidos en V-M deben desactivar mic');
  assert.strictEqual(ctx.isFallbackTsActive, true, 'Debe activar fallback T-S');

  fsm.destroy();
  console.log('[OK] Proteccion de microfono tras 3 timeouts verificada exitosamente.');
}

async function testSpeechTTSAndASRService() {
  console.log('[TEST 8] Verificando SpeechTTSService y ASRService modular...');

  // Test SpeechTTSService
  let speechDone = false;
  await SpeechTTSService.speak('Hola amiguito, bienvenido a la sesion', {
    onDone: () => {
      speechDone = true;
    },
  });
  assert.strictEqual(speechDone, true, 'SpeechTTSService debe invocar callback onDone');

  // Test ASRService with Mock Strategy
  ASRService.setMode('DETERMINISTIC_MOCK');
  ASRService.setSimulationMode('PERFECT');

  const evalRes = await ASRService.evaluateSpeech({
    sessionId: 'SES_TEST_ASR',
    patientId: 'PAT_01',
    activityId: 'ACT_01',
    targetWord: 'casa',
    expectedPhonemes: ['k', 'a', 's', 'a'],
    targetPhoneme: 'k',
    minIpfThreshold: 80.0,
  });

  assert.strictEqual(evalRes.is_success, true, 'ASRService debe evaluar exitosamente con modo PERFECT');
  assert.strictEqual(evalRes.ipf_score, 100.0, 'IPF debe ser 100.0');

  // Test ASRService with Frustration
  ASRService.setSimulationMode('GARBLED');
  const evalFrust = await ASRService.evaluateSpeech({
    sessionId: 'SES_TEST_ASR',
    patientId: 'PAT_01',
    activityId: 'ACT_01',
    targetWord: 'casa',
    expectedPhonemes: ['k', 'a', 's', 'a'],
    targetPhoneme: 'k',
    minIpfThreshold: 80.0,
  });
  assert(evalFrust.ipf_score < 50.0, 'ASRService con GARBLED debe devolver IPF < 50');

  console.log('[OK] SpeechTTSService y ASRService verificados exitosamente.');
}

async function testCharacterAndMetering() {
  console.log('[TEST 9] Verificando expresiones del Avatar y Metering en tiempo real...');

  // Verify all 5 clinical expressions are defined
  const expressions: CharacterExpression[] = ['Static', 'GoodAnswer', 'BadAnswer', 'Confusion', 'Surprise'];
  for (const exp of expressions) {
    assert(CHARACTER_EXPRESSIONS[exp] !== undefined, `Expresion ${exp} debe tener asset asociado`);
  }

  // Verify Metering listener registration
  let receivedDbfs = false;
  const unsubscribe = NoiseVADService.subscribeMetering((dbfs) => {
    if (typeof dbfs === 'number') {
      receivedDbfs = true;
    }
  });

  // Start temporary simulated recording to emit metering
  const rec = await NoiseVADService.startRecording();
  await new Promise((r) => setTimeout(r, 150));
  const stopRes = await NoiseVADService.stopRecording();

  unsubscribe();
  assert(receivedDbfs, 'El listener de metering debe haber recibido al menos un sample de dBFS');
  assert(typeof stopRes.durationMs === 'number', 'stopRecording debe retornar duracion en ms');

  console.log('[OK] Expresiones del Avatar y Metering verificados exitosamente.');
}

async function testElConstructorDualMode() {
  console.log('[TEST 10] Verificando ElConstructor modo dual (Categorización y Sintáctico)...');

  const recipe: SessionRecipe = {
    session_id: 'SES_TEST_CONSTRUCTOR',
    patient_id: 'PAT_01',
    mode: 'REGULAR_LESSON',
    assigned_level: 1,
    max_duration_sec: 600,
    narrative: { theme: 'Granja', avatar_intro_tts: 'Hola', avatar_outro_tts: 'Adios' },
    activities: [
      {
        activity_id: 'ACT_SEM_01',
        template: 'El_Constructor',
        hardware: 'T-A',
        target_metric: 'ICG',
        config: {
          timeout_sec: 10.0,
          categories: [
            { category_id: 'CAT_GRANJA', name: 'Granja', icon: 'paw' },
            { category_id: 'CAT_SELVA', name: 'Selva', icon: 'leaf' },
          ],
          categorizable_items: [
            { item_id: 'I1', text: 'Vaca', target_category_id: 'CAT_GRANJA' },
            { item_id: 'I2', text: 'León', target_category_id: 'CAT_SELVA' },
          ],
        },
      },
    ],
  };

  const fsm = new SessionFSM(recipe);
  await fsm.startSession();

  assert.strictEqual(fsm.getState(), 'AWAITING_RESPONSE', 'Debe estar en AWAITING_RESPONSE');
  const act = fsm.getContext().currentActivity;
  assert(act?.config.categories && act.config.categories.length === 2, 'Debe contener 2 categorias');
  assert(act?.config.categorizable_items?.length === 2, 'Debe contener 2 items categorizables');

  // Submit correct classification
  await fsm.submitBlockOrdering(true);

  const ctx = fsm.getContext();
  assert.strictEqual(ctx.events.length, 1, 'Debe registrar 1 evento de telemetria');
  assert.strictEqual(ctx.events[0].hardware_used, 'T-A', 'Hardware debe ser T-A');
  assert.strictEqual(ctx.events[0].is_correct, true, 'Debe ser correcto');

  fsm.destroy();
  console.log('[OK] ElConstructor modo dual verificado exitosamente.');
}

async function testContingencyMinigamesOrchestration() {
  console.log('[TEST 11] Verificando orquestación de Minijuegos de Contingencia...');

  const recipe: SessionRecipe = {
    session_id: 'SES_TEST_MINIGAME',
    patient_id: 'PAT_01',
    mode: 'REGULAR_LESSON',
    assigned_level: 2,
    max_duration_sec: 600,
    contingency_minigame: {
      template: 'Cazador_Burbujas',
      hardware: 'V-M',
      trigger_rule: 'IPF_FRUSTRATION_OR_ENERGY_POP',
      config: { bubbles_required: 3 },
    },
    narrative: { theme: 'Burbujas', avatar_intro_tts: 'Hola', avatar_outro_tts: 'Adios' },
    activities: [
      {
        activity_id: 'ACT_VM_FRUST',
        template: 'El_Nombrador',
        hardware: 'V-M',
        target_metric: 'IPF',
        config: {
          timeout_sec: 10.0,
          target_word: 'Rana',
          expected_phonemes: ['r', 'a', 'n', 'a'],
          target_phoneme: 'r',
        },
      },
      {
        activity_id: 'ACT_TS_NEXT',
        template: 'El_Identificador',
        hardware: 'T-S',
        target_metric: 'ICR',
        config: {
          timeout_sec: 10.0,
          target_word: 'Gato',
          options: [{ option_id: 'OPT_1', image_url: 'img.png', is_correct: true }],
        },
      },
    ],
  };

  const fsm = new SessionFSM(recipe);
  await fsm.startSession();

  // Trigger minigame explicitly
  fsm.triggerContingencyMinigame();
  assert.strictEqual(fsm.getState(), 'CONTINGENCY_MINIGAME', 'FSM debe estar en CONTINGENCY_MINIGAME');
  assert.strictEqual(fsm.getContext().minigamesTriggeredCount, 1, 'Debe haber sumado 1 minijuego');

  // Complete minigame
  await fsm.completeContingencyMinigame();
  assert.strictEqual(fsm.getState(), 'AWAITING_RESPONSE', 'Tras minijuego debe volver a AWAITING_RESPONSE');

  fsm.destroy();
  console.log('[OK] Orquestación de Minijuegos de Contingencia verificada exitosamente.');
}

async function testOfflineSyncManager() {
  console.log('[TEST 12] Verificando OfflineSyncManager (Prefetch de assets y Outbox)...');

  const recipe: SessionRecipe = {
    session_id: 'SES_OFFLINE_TEST',
    patient_id: 'PAT_01',
    mode: 'REGULAR_LESSON',
    assigned_level: 1,
    max_duration_sec: 600,
    narrative: { theme: 'Granja', avatar_intro_tts: 'Hola', avatar_outro_tts: 'Adios' },
    activities: [
      {
        activity_id: 'ACT_PREFETCH_01',
        template: 'El_Identificador',
        hardware: 'T-S',
        target_metric: 'ICR',
        config: {
          timeout_sec: 10.0,
          display_image_url: 'assets/img/pato.png',
          audio_stimulus_url: 'assets/audio/pato.mp3',
          options: [
            { option_id: 'OPT_1', image_url: 'assets/img/pato.png', is_correct: true },
          ],
        },
      },
    ],
  };

  // Test Prefetching
  const prefetched = await OfflineSyncManager.prefetchSessionAssets(recipe);
  assert(prefetched.activities[0].config.display_image_url !== undefined, 'Display image URL debe existir');
  assert(prefetched.activities[0].config.audio_stimulus_url !== undefined, 'Audio stimulus URL debe existir');

  // Test Outbox Queue
  await OfflineSyncManager.clearOutbox();
  const initialQueue = await OfflineSyncManager.getPendingOutbox();
  assert.strictEqual(initialQueue.length, 0, 'La cola inicial debe estar vacia');

  const dummyLog = TelemetryBuilder.buildLog({
    sessionId: 'SES_OUTBOX_TEST_01',
    patientId: 'PAT_01',
    startTimeUnix: 1700000000,
    endTimeUnix: 1700000500,
    terminationReason: 'COMPLETED_NORMALLY',
    ambientSnrReadings: [-32.0],
    events: [
      {
        activity_id: 'ACT_01',
        hardware_used: 'T-S',
        attempt: 1,
        status: 'VALID_RESPONSE',
        tra_sec: 1.4,
        scaffolding_used: false,
        is_correct: true,
      },
    ],
    minigamesTriggered: 0,
  });

  await OfflineSyncManager.saveToOutbox(dummyLog);
  const queueAfterSave = await OfflineSyncManager.getPendingOutbox();
  assert.strictEqual(queueAfterSave.length, 1, 'Debe haber 1 log en la cola de outbox');
  assert.strictEqual(queueAfterSave[0].session_id, 'SES_OUTBOX_TEST_01', 'El session_id debe coincidir');

  // Test sync
  const syncRes = await OfflineSyncManager.syncPendingOutbox();
  assert(typeof syncRes.syncedCount === 'number', 'syncedCount debe ser un numero');

  await OfflineSyncManager.clearOutbox();
  console.log('[OK] OfflineSyncManager verificado exitosamente.');
}

async function testPydanticContractConformity() {
  console.log('[TEST 13] Verificando conformidad estricta con contrato Pydantic del CRE (/CRE/src/schemas/telemetry_log.py)...');

  // Generate full session log
  const sessionLog = TelemetryBuilder.buildLog({
    sessionId: 'SES_PYDANTIC_CONTRACT_01',
    patientId: 'PAT_CLINICAL_99',
    startTimeUnix: 1700000000,
    endTimeUnix: 1700000720,
    terminationReason: 'COMPLETED_NORMALLY',
    ambientSnrReadings: [-34.2, -32.5],
    events: [
      {
        activity_id: 'ACT_TS_01',
        hardware_used: 'T-S',
        attempt: 1,
        status: 'VALID_RESPONSE',
        tra_sec: 2.34,
        scaffolding_used: false,
        selected_option_id: 'OPT_VACA',
        is_correct: true,
      },
      {
        activity_id: 'ACT_VM_01',
        hardware_used: 'V-M',
        attempt: 1,
        status: 'VALID_RESPONSE',
        tra_sec: 1.85,
        scaffolding_used: true,
        expected_phonemes: ['p', 'a', 't', 'o'],
        detected_phonemes: ['p', 'a', 't', 'o'],
        ipf_score: 100.0,
        raw_transcription_utterance: 'pato',
        is_correct: true,
      },
      {
        activity_id: 'ACT_TA_01',
        hardware_used: 'T-A',
        attempt: 1,
        status: 'VALID_RESPONSE',
        tra_sec: 4.12,
        scaffolding_used: false,
        is_correct: true,
      },
    ],
    minigamesTriggered: 0,
  });

  // Root validation
  assert(typeof sessionLog.session_id === 'string' && sessionLog.session_id.length > 0, 'session_id requerido');
  assert(typeof sessionLog.patient_id === 'string' && sessionLog.patient_id.length > 0, 'patient_id requerido');
  assert(Number.isInteger(sessionLog.start_time_unix) && sessionLog.start_time_unix > 0, 'start_time_unix entero > 0');
  assert(Number.isInteger(sessionLog.end_time_unix) && sessionLog.end_time_unix >= sessionLog.start_time_unix, 'end_time_unix >= start');
  assert(sessionLog.end_time_unix - sessionLog.start_time_unix >= 0, 'duracion en segundos >= 0');
  assert(['COMPLETED_NORMALLY', 'DOSAGE_TIMEOUT', 'CEILING_REACHED', 'BASAL_CONFIRMED', 'ABORTED_BY_USER'].includes(sessionLog.termination_reason), 'termination_reason debe ser valido');
  assert(typeof sessionLog.ambient_snr_avg_dbfs === 'number' && sessionLog.ambient_snr_avg_dbfs <= 0.0, 'ambient_snr_avg_dbfs float <= 0.0');
  assert(Number.isInteger(sessionLog.minigames_triggered) && sessionLog.minigames_triggered >= 0, 'minigames_triggered >= 0');

  // Event items validation
  assert(sessionLog.events.length === 3, 'Debe haber 3 eventos');
  for (const ev of sessionLog.events) {
    assert(typeof ev.activity_id === 'string' && ev.activity_id.length > 0, 'activity_id requerido');
    assert(['T-S', 'V-M', 'T-A'].includes(ev.hardware_used), 'hardware_used valido');
    assert(Number.isInteger(ev.attempt) && ev.attempt >= 1, 'attempt entero >= 1');
    assert(['VALID_RESPONSE', 'NULL_ATTEMPT', 'TIMEOUT', 'NOISY_ENVIRONMENT'].includes(ev.status), 'status valido');
    assert(typeof ev.tra_sec === 'number' && ev.tra_sec >= 0.0, 'tra_sec debe ser float >= 0.0 segun Pydantic');
    assert(typeof ev.scaffolding_used === 'boolean', 'scaffolding_used booleano');
    assert(typeof ev.is_correct === 'boolean', 'is_correct booleano');

    if (ev.hardware_used === 'V-M') {
      assert(typeof ev.ipf_score === 'number' && ev.ipf_score >= 0.0 && ev.ipf_score <= 100.0, 'ipf_score en [0, 100]');
      assert(Array.isArray(ev.expected_phonemes), 'expected_phonemes lista');
      assert(Array.isArray(ev.detected_phonemes), 'detected_phonemes lista');
    }
  }

  console.log('[OK] Conformidad con esquema Pydantic de CRE validada exitosamente.');
}

async function testPositionalLevenshteinAndSpanishG2P() {
  console.log('[TEST 14] Verificando G2P en espanol y alineacion posicional Levenshtein IPF...');

  const perroPhonemes = spanishWordToPhonemes('Perro');
  assert.strictEqual(perroPhonemes.join('-'), 'p-e-rr-o', 'Perro debe mapearse a p-e-rr-o');

  const quesoPhonemes = spanishWordToPhonemes('Queso');
  assert.strictEqual(quesoPhonemes.join('-'), 'k-e-s-o', 'Queso debe mapearse a k-e-s-o');

  // Repeated syllable omission: ['m','a'] vs ['m','a','m','a'] must be 50.0% (NOT 100%)
  const mamaHalf = calculatePositionalPhonemeIpf(['m', 'a', 'm', 'a'], ['m', 'a']);
  assert.strictEqual(mamaHalf, 50.0, 'Decir "ma" para "mama" debe otorgar 50.0% IPF');

  // Single repeated vowel: ['a','a','a','a'] vs ['p','a','t','o'] -> 3 substitutions out of 4 = 25.0%
  const patoVowelOnly = calculatePositionalPhonemeIpf(['p', 'a', 't', 'o'], ['a', 'a', 'a', 'a']);
  assert.strictEqual(patoVowelOnly, 25.0, 'Solo vocales repetidas para "pato" debe otorgar 25.0% IPF');

  console.log('[OK] G2P y alineacion posicional Levenshtein verificados exitosamente.');
}

async function testFSMMultiAttemptVMLoopAndFallback() {
  console.log('[TEST 15] Verificando bucle clinico V-M de 3 intentos y conmutacion MODALITY_FALLBACK_TS...');

  const recipe: SessionRecipe = {
    session_id: 'SES_VM_RETRY_01',
    patient_id: 'PAT_01',
    mode: 'REGULAR_LESSON',
    assigned_level: 2,
    max_duration_sec: 600,
    narrative: { theme: 'Voces', avatar_intro_tts: 'Hola', avatar_outro_tts: 'Bien' },
    activities: [
      {
        activity_id: 'ACT_VM_RETRY',
        template: 'El_Nombrador',
        hardware: 'V-M',
        target_metric: 'IPF',
        config: {
          timeout_sec: 10.0,
          target_word: 'Perro',
          expected_phonemes: ['p', 'e', 'rr', 'o'],
          target_phoneme: 'rr',
          min_ipf_threshold: 80.0,
          fallback_ts_options: [
            { option_id: 'FB_PERRO', image_url: 'perro.png', is_correct: true },
            { option_id: 'FB_GATO', image_url: 'gato.png', is_correct: false },
            { option_id: 'FB_VACA', image_url: 'vaca.png', is_correct: false },
          ],
        },
      },
    ],
  };

  ASRService.setMode('DETERMINISTIC_MOCK');
  ASRService.setSimulationMode('GARBLED');

  const fsm = new SessionFSM(recipe);
  const visitedStates: string[] = [];
  fsm.subscribe((st) => visitedStates.push(st));
  await fsm.startSession();

  // Attempt 1 fails -> stays on ACT_VM_RETRY with attempt 2
  await fsm.submitSpeechUtterance();
  assert.strictEqual(fsm.getContext().currentActivity?.activity_id, 'ACT_VM_RETRY');
  assert.strictEqual(fsm.getContext().currentAttempt, 2, 'Tras primer fallo V-M debe pasar al intento 2');

  // Attempt 2 fails -> 2 consecutive errors trigger CONTINGENCY_MINIGAME
  await fsm.submitSpeechUtterance();
  assert.strictEqual(fsm.getState(), 'CONTINGENCY_MINIGAME', '2do fallo V-M debe activar minijuego');
  await fsm.completeContingencyMinigame();
  assert.strictEqual(fsm.getContext().currentAttempt, 3, 'Tras minijuego debe retomar intento 3');

  // Attempt 3 fails -> 3 consecutive low IPF visits MODALITY_FALLBACK_TS and awaits touch response
  await fsm.submitSpeechUtterance();
  assert(visitedStates.includes('MODALITY_FALLBACK_TS'), '3er fallo V-M debe visitar MODALITY_FALLBACK_TS');
  assert.strictEqual(fsm.getState(), 'AWAITING_RESPONSE', 'Tras fallback debe esperar respuesta tactil');
  assert.strictEqual(fsm.getContext().isFallbackTsActive, true, 'isFallbackTsActive debe estar activo');
  assert.strictEqual(fsm.getContext().reducedDistractorsActive, true, 'TRI debe reducir distractores visuales');

  // Child resolves via touch fallback
  await fsm.submitOptionSelection('FB_PERRO');
  await new Promise((r) => setTimeout(r, 80));
  assert.strictEqual(fsm.getContext().terminationReason, 'COMPLETED_NORMALLY');

  fsm.destroy();
  console.log('[OK] Bucle V-M de 3 intentos y fallback tactil verificados exitosamente.');
}

async function testFSMSingleIncrementTimeout() {
  console.log('[TEST 16] Verificando incremento simple de timeout (sin doble conteo)...');

  const recipe: SessionRecipe = {
    session_id: 'SES_SINGLE_TIMEOUT',
    patient_id: 'PAT_01',
    mode: 'REGULAR_LESSON',
    assigned_level: 1,
    max_duration_sec: 600,
    narrative: { theme: 'Tiempos', avatar_intro_tts: 'Hola', avatar_outro_tts: 'Adios' },
    activities: [
      {
        activity_id: 'ACT_T1',
        template: 'El_Identificador',
        hardware: 'T-S',
        target_metric: 'ICR',
        config: {
          timeout_sec: 5.0,
          options: [{ option_id: 'O1', image_url: 'a.png', is_correct: true }],
        },
      },
      {
        activity_id: 'ACT_T2',
        template: 'El_Identificador',
        hardware: 'T-S',
        target_metric: 'ICR',
        config: {
          timeout_sec: 5.0,
          options: [{ option_id: 'O2', image_url: 'b.png', is_correct: true }],
        },
      },
      {
        activity_id: 'ACT_T3',
        template: 'El_Identificador',
        hardware: 'T-S',
        target_metric: 'ICR',
        config: {
          timeout_sec: 5.0,
          options: [{ option_id: 'O3', image_url: 'c.png', is_correct: true }],
        },
      },
    ],
  };

  const fsm = new SessionFSM(recipe);
  await fsm.startSession();

  await fsm.handleTimeout();
  assert.strictEqual(
    fsm.getContext().consecutiveErrorsOrTimeouts,
    1,
    'Un solo timeout debe incrementar consecutiveErrorsOrTimeouts exactamente a 1'
  );
  assert.strictEqual(
    fsm.getState(),
    'AWAITING_RESPONSE',
    'Un solo timeout NO debe disparar minijuego prematuramente'
  );

  await fsm.handleTimeout();
  assert.strictEqual(
    fsm.getState(),
    'CONTINGENCY_MINIGAME',
    'El segundo timeout consecutivo si debe disparar CONTINGENCY_MINIGAME'
  );

  fsm.destroy();
  console.log('[OK] Incremento simple de timeout verificado exitosamente.');
}

async function testFSMPersistentMicDisableAcrossActivities() {
  console.log('[TEST 17] Verificando persistencia de fallback T-S en siguientes items V-M tras deshabilitar mic...');

  const recipe: SessionRecipe = {
    session_id: 'SES_PERSIST_MIC_OFF',
    patient_id: 'PAT_01',
    mode: 'REGULAR_LESSON',
    assigned_level: 1,
    max_duration_sec: 600,
    narrative: { theme: 'MicPersist', avatar_intro_tts: 'Hola', avatar_outro_tts: 'Fin' },
    activities: [
      {
        activity_id: 'ACT_VM_A',
        template: 'El_Nombrador',
        hardware: 'V-M',
        target_metric: 'IPF',
        config: {
          timeout_sec: 2.0,
          target_word: 'Pan',
          fallback_ts_options: [{ option_id: 'FB_A', image_url: 'pan.png', is_correct: true }],
        },
      },
      {
        activity_id: 'ACT_VM_B',
        template: 'El_Nombrador',
        hardware: 'V-M',
        target_metric: 'IPF',
        config: {
          timeout_sec: 2.0,
          target_word: 'Sol',
          fallback_ts_options: [{ option_id: 'FB_B', image_url: 'sol.png', is_correct: true }],
        },
      },
    ],
  };

  const fsm = new SessionFSM(recipe);
  await fsm.startSession();

  // 1st timeout
  await fsm.handleTimeout();
  // 2nd timeout -> triggers minigame
  await fsm.handleTimeout();
  if (fsm.getState() === 'CONTINGENCY_MINIGAME') {
    await fsm.completeContingencyMinigame();
  }
  // 3rd timeout -> permanently disables mic and activates T-S fallback
  await fsm.handleTimeout();
  assert.strictEqual(fsm.getContext().isMicPermanentlyDisabled, true);
  assert.strictEqual(fsm.getContext().isFallbackTsActive, true);

  // Resolve ACT_VM_A via fallback option -> advances to ACT_VM_B
  await fsm.submitOptionSelection('FB_A');
  const nextCtx = fsm.getContext();
  assert.strictEqual(nextCtx.currentActivity?.activity_id, 'ACT_VM_B');
  assert.strictEqual(
    nextCtx.isFallbackTsActive,
    true,
    'ACT_VM_B debe mantener isFallbackTsActive=true cuando el microfono quedo deshabilitado'
  );

  fsm.destroy();
  console.log('[OK] Persistencia de fallback T-S en actividades posteriores verificada exitosamente.');
}

async function testFSMNullNarrativeAndCustomDiagnosticRules() {
  console.log('[TEST 18] Verificando receta diagnostica con narrative: null y reglas dinamicas...');

  const diagNullNarrative: SessionRecipe = {
    session_id: 'SES_DIAG_NULL_NARR',
    patient_id: 'PAT_DIAG_99',
    mode: 'DIAGNOSTIC',
    assigned_level: 3,
    max_duration_sec: 600,
    narrative: null,
    diagnostic_rules: {
      basal_consecutive_success_required: 2,
      ceiling_consecutive_failures_required: 2,
      max_interactions: 10,
    },
    activities: [
      {
        activity_id: 'D1',
        template: 'El_Identificador',
        hardware: 'T-S',
        target_metric: 'ICR',
        config: {
          timeout_sec: 6.0,
          options: [
            { option_id: 'OK', image_url: 'ok.png', is_correct: true },
            { option_id: 'NO', image_url: 'no.png', is_correct: false },
          ],
        },
      },
      {
        activity_id: 'D2',
        template: 'El_Identificador',
        hardware: 'T-S',
        target_metric: 'ICR',
        config: {
          timeout_sec: 6.0,
          options: [
            { option_id: 'OK', image_url: 'ok.png', is_correct: true },
            { option_id: 'NO', image_url: 'no.png', is_correct: false },
          ],
        },
      },
      {
        activity_id: 'D3',
        template: 'El_Identificador',
        hardware: 'T-S',
        target_metric: 'ICR',
        config: {
          timeout_sec: 6.0,
          options: [
            { option_id: 'OK', image_url: 'ok.png', is_correct: true },
            { option_id: 'NO', image_url: 'no.png', is_correct: false },
          ],
        },
      },
    ],
  };

  const fsm = new SessionFSM(diagNullNarrative);
  await fsm.startSession();
  assert.strictEqual(fsm.getState(), 'AWAITING_RESPONSE', 'Debe iniciar sin fallar con narrative: null');

  await fsm.submitOptionSelection('OK');
  await fsm.submitOptionSelection('OK');
  assert.strictEqual(
    fsm.getContext().basalEstablished,
    true,
    '2 aciertos rapidos deben establecer piso segun diagnostic_rules personalizadas'
  );
  fsm.destroy();

  const fsmCeiling = new SessionFSM({ ...diagNullNarrative, assigned_level: 1 });
  await fsmCeiling.startSession();
  await fsmCeiling.submitOptionSelection('NO');
  await fsmCeiling.submitOptionSelection('NO');
  await new Promise((r) => setTimeout(r, 80));
  assert.strictEqual(
    fsmCeiling.getContext().terminationReason,
    'CEILING_REACHED',
    '2 fallos deben cortar en CEILING_REACHED segun diagnostic_rules personalizadas'
  );
  fsmCeiling.destroy();

  console.log('[OK] Receta diagnostica con narrative: null y reglas dinamicas verificada exitosamente.');
}

async function testAdaptiveDiagnosticEngineUpAndDown() {
  console.log('[TEST 19] Verificando AdaptiveDiagnosticEngine local (subida, bajada y TRA > 4s)...');

  const recipe: SessionRecipe = {
    session_id: 'SES_DIAG_ADAPTIVE',
    patient_id: 'PAT_ADAPT',
    mode: 'DIAGNOSTIC',
    assigned_level: 2,
    max_duration_sec: 600,
    diagnostic_rules: {
      basal_consecutive_success_required: 3,
      ceiling_consecutive_failures_required: 3,
      max_interactions: 15,
    },
    activities: [
      {
        activity_id: 'D_FALLBACK',
        template: 'El_Identificador',
        hardware: 'T-S',
        target_metric: 'ICR',
        config: { timeout_sec: 6.0, options: [] },
      },
    ],
  };

  const engineUp = new AdaptiveDiagnosticEngine(recipe);
  assert.strictEqual(engineUp.getInitialActivity()?.suggested_level ?? 2, 2);
  // Slow correct (TRA 5.2s) must NOT trigger ceiling failure
  let step = engineUp.recordResponse(true, 5.2);
  assert.strictEqual(step.ceilingConsecutiveFailureCount, 0);
  assert.strictEqual(step.basalConsecutiveSuccessCount, 0);

  // 3 fast hits (TRA <= 4.0s) confirm Basal and step UP to Level 3
  engineUp.recordResponse(true, 1.5);
  engineUp.recordResponse(true, 2.0);
  step = engineUp.recordResponse(true, 2.5);
  assert.strictEqual(step.basalEstablished, true);
  assert.strictEqual(step.currentLevel, 3);
  assert.strictEqual(step.nextActivity?.suggested_level, 3);

  // 2 misses before Basal step DOWN from Level 2 to Level 1
  const engineDown = new AdaptiveDiagnosticEngine(recipe);
  engineDown.getInitialActivity();
  engineDown.recordResponse(false, 2.0);
  step = engineDown.recordResponse(false, 2.0);
  assert.strictEqual(step.finished, false);
  assert.strictEqual(step.currentLevel, 1);
  assert.strictEqual(step.nextActivity?.suggested_level, 1);

  console.log('[OK] AdaptiveDiagnosticEngine verificado exitosamente.');
}

async function runAll() {
  console.log('====================================================');
  console.log('EJECUTANDO SUITE COMPLETA DE VERIFICACION IRE FRONTEND');
  console.log('====================================================\n');

  try {
    await testMockASR();
    await testNoiseVAD();
    await testTelemetryBuilder();
    await testFSMRegularLesson();
    await testFSMFrustrationAndMinigame();
    await testFSMDiagnosticBasalCeiling();
    await testFSMMicDisablingAfterTimeouts();
    await testSpeechTTSAndASRService();
    await testCharacterAndMetering();
    await testElConstructorDualMode();
    await testContingencyMinigamesOrchestration();
    await testOfflineSyncManager();
    await testPydanticContractConformity();
    await testPositionalLevenshteinAndSpanishG2P();
    await testFSMMultiAttemptVMLoopAndFallback();
    await testFSMSingleIncrementTimeout();
    await testFSMPersistentMicDisableAcrossActivities();
    await testFSMNullNarrativeAndCustomDiagnosticRules();
    await testAdaptiveDiagnosticEngineUpAndDown();

    console.log('\n====================================================');
    console.log('TODAS LAS 19 PRUEBAS DEL IRE FRONTEND PASARON EXITOSAMENTE!');
    console.log('====================================================');
  } catch (err) {
    console.error('\n[ERROR EN PRUEBAS]', err);
    process.exit(1);
  }
}

runAll();
