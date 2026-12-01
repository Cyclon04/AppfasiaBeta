# Especificación Técnica y Plan de Desarrollo Frontend: Motor de Ejecución Interactivo (IRE / `pulse-client`)

**Proyecto:** Appfasia Beta — Plataforma Inteligente de Apoyo Fonoaudiológico  
**Directorio de Trabajo:** `/Afasia-frontend`  
**Stack Tecnológico Actual:** React Native (Expo Router), TypeScript, Context API, Servicios Modulares de Audio y Motor FSM Propio.  
**Audiencia del Documento:** Desarrolladores Frontend Mobile/Web y Agentes de Ingeniería de Software (Claude Code, Cursor, Codex).

---

## 1. Diagnóstico del Estado Actual del Repositorio (`/Afasia-frontend`)

Tras auditar el árbol de archivos del repositorio actual, se constata que el proyecto cuenta con un andamiaje funcional alineado con la arquitectura de doble plano (IRE en cliente y CRE en backend Python/FastAPI). 

### 1.1 Mapa de Archivos Existentes y Estado de Madurez

| Capa Arquitectónica | Ruta en Repositorio | Archivos Detectados | Estado y Brecha Técnica a Resolver |
| :--- | :--- | :--- | :--- |
| **Enrutamiento (Expo Router)** | `src/app/` | `_layout.tsx`, `index.tsx`, `register.tsx`, `homeKids.tsx`, `homeParentsMode.tsx`, `sessionRunner.tsx`, `sessionSummary.tsx`, `game.tsx`, `chatbot.tsx`, `achievements.tsx`, `rewards.tsx`, `notification.tsx`, `settings.tsx`, `support.tsx`, `backendConsole.tsx` | Estructura completa. Requiere blindar la navegación entre Modo Niño y Modo Padres mediante `ParentalGateModal` y asegurar el bloqueo de salida accidental durante `sessionRunner.tsx`. |
| **Motor del IRE (FSM y Telemetría)** | `src/engine/` | `fsm/SessionFSM.ts`, `fsm/types.ts`, `telemetry/TelemetryBuilder.ts` | Núcleo lógico presente. Debe auditarse para asegurar precisión sub-milisegundo en $\text{TRA}$, reglas de Piso/Techo en modo diagnóstico y serialización offline-first. |
| **Plantillas Clínicas y Minijuegos** | `src/components/activities/` | `ElIdentificador.tsx`, `ElNombrador.tsx`, `ElConstructor.tsx`, `contingency/RescateAvatar.tsx` | Componentes base creados. Requieren pulido de animaciones fluidas (60-120 FPS), gestos Drag & Drop nativos en `ElConstructor` y adición de los minijuegos `CazadorBurbujas` y `MemoramaAuditivo`. |
| **Sistema de Avatar Reactivo** | `src/components/character/` | `Character.tsx`, `FloatingCharacter.tsx` + Sprites en `src/assets/images/` (`Static.png`, `GoodAnswer.png`, `BadAnswer.png`, `Confusion.png`, `Surprise.png`) | Sprites listos. Se debe vincular reactivamente el estado de `SessionFSM` con las expresiones faciales del avatar y sincronizar el TTS. |
| **Subsistema de Audio, VAD y ASR** | `src/services/audio/` | `AudioPlayerService.ts`, `NoiseVADService.ts`, `MockASRService.ts` | Actualmente utiliza `MockASRService.ts`. Se requiere implementar el pipeline real de captura de audio con `expo-av`, medición real de SNR ($> -25\text{ dBFS}$) e inferencia fonética (local vía ONNX o endpoint `/api/v1/audio` del CRE). |
| **Módulo de Padres y Dashboard** | `src/components/dashboard/` y `modals/` | `ClinicalReportCard.tsx`, `MetricsRadarCard.tsx`, `ParentalGateModal.tsx`, `TutorNoteModal.tsx` | Componentes listos. Deben conectarse de extremo a extremo con las 7 métricas clínicas ($\text{IPF}, \text{TRA}, \text{ICR}, \text{LME}, \text{RTL}, \text{ICG}, \text{IAC}$) y enviar etiquetas exógenas e hitos extra-plataforma. |
| **Servicios de Red y Contratos** | `src/services/api/` y `src/types/` | `client.ts`, `authService.ts`, `patientService.ts`, `sessionService.ts`, `dashboardService.ts`, `dictionaryService.ts` + tipos en `src/types/` | Requiere implementar una cola de sincronización diferida (*Outbox Pattern*) y caché local de activos multimedia para soportar operación 100% *offline* durante la sesión. |

---

## 2. Principios de Ingeniería del Frontend (IRE)

Todo desarrollo sobre `/Afasia-frontend` debe respetar cuatro reglas arquitectónicas inquebrantables:

1. **Cero Llamadas a LLMs en Vivo:** Durante la ejecución de `SessionRunnerScreen.tsx`, el cliente **jamás** consulta un modelo generativo en la nube. Toda la sesión está pre-compilada en el contrato `session_recipe.json`.
2. **Determinismo y Latencia Cero ($< 16\text{ ms}$):** Las interacciones táctiles (`T-S`, `T-A`), el cronómetro de latencia auditiva ($\text{TRA}$) y los cambios de estado del avatar deben ejecutarse en el hilo local sin bloqueos de red.
3. **Tolerancia a Desconexión (*Offline-First Session Execution*):** Antes de iniciar una lección, el IRE descarga y verifica en almacenamiento local todos los audios e imágenes referenciados en la receta. Si el dispositivo pierde conexión a mitad de la sesión, el niño termina su lección sin interrupciones y el `telemetry_log.json` se encola para envío posterior.
4. **Cero Penalización Injusta por Hardware o Entorno:** El silencio prolongado o el ruido ambiental alto nunca degradan el Índice de Precisión Fonológica ($\text{IPF}$) ni el Índice de Comprensión Receptiva ($\text{ICR}$).

---

## 3. Especificación de la Máquina de Estados Finitos (`src/engine/fsm/SessionFSM.ts`)

El archivo `SessionFSM.ts` es el cerebro determinista del IRE. Debe gestionar tanto sesiones regulares (`mode: "REGULAR_LESSON"`) como evaluaciones diagnósticas iniciales (`mode: "DIAGNOSTIC_TEST"`).

### 3.1 Estados Formales de la FSM

* `BOOTSTRAPPING`: Valida el esquema de `session_recipe.json` y precarga activos multimedia en memoria/caché local.
* `NARRATIVE_INTRO`: El avatar en estado `Static` o `Surprise` reproduce o sintetiza `narrative.avatar_intro_tts`. Inicia el cronómetro global de dosificación diaria (`max_duration_sec`).
* `PRE_ACTIVITY_SNR_CHECK`: Exclusivo para actividades con hardware `V-M`. Invoca `NoiseVADService.ts` durante $500\text{ ms}$. Si el nivel de ruido de fondo supera $-25\text{ dBFS}$, muestra alerta amigable con el avatar en estado `Confusion` pidiendo un entorno más silencioso antes de lanzar el estímulo.
* `PRESENTING_STIMULUS`: Bloquea entradas accidentales o mide toques prematuros. Reproduce el estímulo auditivo (`audio_stimulus_url`) y renderiza los activos visuales.
* `AWAITING_RESPONSE`: Se activa en el milisegundo exacto en que finaliza el audio del estímulo ($T_{\text{fin\_estímulo}}$). Abre el canal táctil o el búfer del micrófono.
* `SCAFFOLDING_ACTIVE`: En modo `REGULAR_LESSON`, si transcurren $5.0\text{ s}$ sin respuesta ($\text{TRA} > 5.0\text{ s}$), cambia el avatar a estado `Confusion`, reproduce `scaffolding_audio_url` y marca `scaffolding_used = true`. (Deshabilitado en `DIAGNOSTIC_TEST`).
* `EVALUATING_RESPONSE`:
  * Registra la marca temporal $T_{\text{respuesta}}$ y calcula:
    $$\text{TRA} = T_{\text{respuesta}} - T_{\text{fin\_estímulo}}$$
  * En actividades `T-S` y `T-A`: Verifica deterministamente si la selección u ordenamiento es correcto (actualiza $\text{ICR}$).
  * En actividades `V-M`: Envía el búfer de audio al servicio ASR fonético para obtener `detected_phonemes` y calcular:
    $$\text{IPF} = \left( \frac{F_c}{F_e} \right) \times 100$$
* `FEEDBACK_AND_ROUTING`:
  * **Acierto:** Avatar pasa a `GoodAnswer`, reproduce feedback positivo y avanza al siguiente ítem. Si acumula 3 aciertos consecutivos con $\text{IPF} \ge 80\%$ y $\text{TRA} \le 4.0\text{ s}$, lanza celebración o minijuego de refuerzo positivo.
  * **Timeout ($10.0\text{ s}$ sin respuesta):** Registra evento con estatus `NULL_ATTEMPT`. Si acumula 3 timeouts consecutivos en `V-M`, desactiva el micrófono por el resto de la sesión y fuerza el modo táctil.
  * **Bloqueo Articulatorio en `V-M`:** Si el usuario acumula 3 intentos consecutivos con $\text{IPF} < 50\%$ en el mismo ejercicio `V-M`, transiciona al estado `MODALITY_FALLBACK_TS`.
  * **Fallo Consecutivo (Fatiga):** Si acumula 2 errores evaluativos o 2 timeouts consecutivos (en modo regular), transiciona a `CONTINGENCY_MINIGAME`.
* `MODALITY_FALLBACK_TS`: Renderiza el mismo concepto léxico utilizando `fallback_ts_options` en modo selección táctil (`T-S`) con avatar en estado empático, permitiendo aislar si el fallo fue motor-articulatorio o de comprensión auditiva.
* `CONTINGENCY_MINIGAME`: Pausa los contadores de error, monta el componente de rescate (`RescateAvatar.tsx` u homólogo con `is_minigame = true`) y al completarse retorna al flujo principal con contadores de frustración limpios.
* `NARRATIVE_OUTRO`: Se dispara al agotar la lista de actividades, al cumplirse la regla de Techo en modo diagnóstico o al alcanzarse el límite de tiempo diario (`max_duration_sec`). El avatar despide al niño (`avatar_outro_tts`).
* `SESSION_COMPLETED`: Invoca `TelemetryBuilder.ts`, congela el objeto `telemetry_log.json`, lo guarda en almacenamiento persistente local y navega a `SessionSummaryScreen.tsx`.

### 3.2 Reglas Especiales en Modo Diagnóstico (`mode: "DIAGNOSTIC_TEST"`)
Cuando `SessionFSM.ts` recibe una receta diagnóstica:
1. Suprime `SCAFFOLDING_ACTIVE` y `CONTINGENCY_MINIGAME`.
2. **Regla del Piso (Basal):** Si los primeros 3 ejercicios resultan exitosos con $\text{TRA} \le 4.0\text{ s}$, marca `basal_established = true` en la telemetría.
3. **Regla del Techo (Ceiling):** Al registrar 3 fallos o `NULL_ATTEMPT` consecutivos, o al llegar al límite estricto de 15 interacciones, aborta la cola restante y salta inmediatamente a `NARRATIVE_OUTRO` con `termination_reason = "DIAGNOSTIC_CEILING_REACHED"`.

---

## 4. Especificación de Pantallas y Componentes UI

### 4.1 Modo Niño (Entorno Lúdico Libre de Distracciones)

#### A. `HomeKidsScreen` (`src/app/homeKids.tsx`)
* **Objetivo:** Punto de entrada amigable para el infante sin texto denso.
* **Elementos UI:**
  * Renderizado central del componente `Character.tsx` (Avatar interactivo que saluda al tocarlo).
  * Botón primario de gran tamaño con iconografía clara ("Jugar Misión de Hoy") que verifica si la dosificación diaria aún permite sesiones o si ya se cumplió la meta del día.
  * Acceso visual a `RewardsScreen` (tienda/colección de accesorios del avatar) y `AchievementsScreen` (trofeos visuales).
  * Botón discreto en esquina superior para cambiar a Modo Padres, protegido obligatoriamente por `ParentalGateModal.tsx`.

#### B. `SessionRunnerScreen` (`src/app/sessionRunner.tsx`)
* **Objetivo:** Contenedor en tiempo real que suscribe la interfaz a los estados de `SessionFSM.ts`.
* **Requerimientos Técnicos:**
  * Deshabilitar el gesto de retroceso nativo de Android/iOS (`BackHandler`) durante la sesión; para salir prematuramente se requiere mantener presionado un botón de pausa o superar el `ParentalGateModal`.
  * Barra de progreso visual superior basada en hitos lúdicos (estrellas o pasos hacia una meta), nunca porcentajes numéricos ni relojes regresivos estresantes.
  * Orquestador dinámico de plantillas que monta `ElIdentificador`, `ElNombrador`, `ElConstructor` o `RescateAvatar` según el estado activo de la FSM.

#### C. Plantillas de Actividades Clínicas (`src/components/activities/`)
1. **`ElIdentificador.tsx` (Hardware: `T-S`, Métrica: $\text{ICR}$ y $\text{TRA}$):**
   * Muestra de 2 a 4 tarjetas (`AnswerOptionCard.tsx`) con imágenes de alto contraste.
   * Botón para repetir el estímulo auditivo (si se presiona antes de responder, reinicia o ajusta el marcador de referencia según regla clínica).
   * Animación de rebote suave en selección correcta (`GoodAnswer.png`) y atenuación no punitiva del distractor en selección incorrecta (`BadAnswer.png`).
2. **`ElNombrador.tsx` (Hardware: `V-M`, Métrica: $\text{IPF}$ y $\text{TRA}$):**
   * Muestra la imagen objetivo (`display_image_url`) y al avatar escuchando.
   * Indicador visual de micrófono activo con ondas reactivas al volumen de la voz del niño (alimentado por el metering de `NoiseVADService.ts`).
   * Si la FSM transiciona a `MODALITY_FALLBACK_TS` tras 3 intentos con $\text{IPF} < 50\%$, transforma suavemente la vista en una selección de 2 tarjetas (`fallback_ts_options`) sin cambiar de pantalla.
3. **`ElConstructor.tsx` (Hardware: `T-A`, Métrica: $\text{ICR}$, $\text{LME}$ e $\text{ICG}$):**
   * Soporta dos sub-modos según el nivel:
     * **Categorización Semántica (Niveles 1-2):** Arrastrar objetos hacia contenedores temáticos (ej. animales a la granja, ropa al armario).
     * **Ordenamiento Sintáctico (Niveles 3-5):** Arrastrar bloques con pictogramas/palabras hacia ranuras secuenciales (Sujeto + Verbo + Objeto) para construir la oración.
   * Debe utilizar `react-native-gesture-handler` y `react-native-reanimated` en el hilo de UI para garantizar arrastres a 60/120 FPS con *snap-to-slot* magnético.

#### D. Minijuegos de Contingencia (`src/components/activities/contingency/`)
* **`RescateAvatar.tsx` (`T-A`):** El avatar necesita cruzar un obstáculo; el niño arrastra bloques simples para construir un puente.
* **`CazadorBurbujas.tsx` (`V-M` - Por implementar):** Burbujas flotantes que explotan en cuanto el niño emite cualquier vocalización o sílaba que supere el umbral de energía en el micrófono (refuerzo de fonación sin exigencia articulatoria estricta).
* **`MemoramaAuditivo.tsx` (`T-S` - Por implementar):** Tablero de pares(4 a 6 cartas) que empareja un sonido con su imagen correspondiente.

---

### 4.2 Modo Padres / Cuidadores (Entorno Clínico y Analítico)

#### A. `ParentalGateModal.tsx` (`src/components/modals/ParentalGateModal.tsx`)
* Filtro de seguridad obligatorio para acceder a `HomeParentsMode.tsx` o `BackendConsoleScreen.tsx`.
* Presenta una operación aritmética escrita en texto (ej. *"¿Cuánto es siete por tres menos dos?"*) o un patrón de pulsación prolongada que un niño pequeño no pueda resolver por azar.

#### B. `HomeParentsMode` (`src/app/homeParentsMode.tsx`)
* **Visualización de las 7 Métricas (`MetricsRadarCard.tsx`):**
  * Renderiza el perfil multidimensional del niño agrupado en lenguaje comprensible para los padres, con opción de desplegar el detalle técnico:
    * **Habla y Articulación:** $\text{IPF}$ (%).
    * **Comprensión Auditiva:** $\text{ICR}$ (%).
    * **Velocidad de Respuesta:** $\text{TRA}$ (segundos promedio).
    * **Estructuración de Frases:** $\text{LME}$ (palabras por enunciado) e $\text{ICG}$ (% de corrección gramatical).
    * **Vocabulario Activo:** $\text{RTL}$ (diversidad léxica).
    * **Intención Comunicativa:** $\text{IAC}$ (% de adecuación pragmática).
* **Reportes Narrativos y Alertas (`ClinicalReportCard.tsx`):**
  * Muestra el resumen redactado asíncronamente por el CRE tras la última sesión y destaca cualquier alerta temprana o recomendación de consulta logopédica presencial.
* **Registro de Contexto y Avances en Casa (`TutorNoteModal.tsx`):**
  * **Etiquetas Exógenas (`tutor_context_tags`):** Chips seleccionables (`CANSANCIO`, `MALESTAR_FISICO`, `MAL_SUENO`, `ENTORNO_RUIDOSO`, `DORMIO_BIEN`) que se adjuntan al `telemetry_log.json` o se envían vía `patientService.ts` para modular la Inercia Clínica del CRE.
  * **Sondas de Hitos (`tutor_reported_milestones`):** Formulario breve donde el padre reporta avances observados en la vida real (ej. *"Pronunció la letra R claramente"*, *"Dijo una oración de 4 palabras"*), disparando un *Milestone Probe* en la siguiente receta.

---

## 5. Subsistema de Audio, VAD y ASR Fonético (`src/services/audio/`)

Actualmente el repositorio cuenta con `AudioPlayerService.ts`, `NoiseVADService.ts` y `MockASRService.ts`. Para llevar el frontend a nivel de producción se debe implementar la siguiente arquitectura bajo una interfaz común `IPhoneticASRService`:

### 5.1 Medición de Ruido y Detección de Voz (`NoiseVADService.ts`)
* Utilizar la API de grabación de `expo-av` (`Audio.Recording`) con la opción `isMeteringEnabled: true`.
* Muestrear `status.metering` (en $\text{dBFS}$) cada $100\text{ ms}$:
  * **Calibración Ambiental (Pre-check):** Promediar $500\text{ ms}$ antes del estímulo. Si $\text{SNR}_{\text{floor}} > -25\text{ dBFS}$, bloquear el inicio del ejercicio vocal.
  * **Detección de Inicio de Habla (VAD para $\text{TRA}$):** En cuanto el usuario supera el umbral de energía de voz ($\text{metering} > -18\text{ dBFS}$ sostenido por $150\text{ ms}$), registrar inmediatamente ese instante como $T_{\text{respuesta}}$ para el cálculo exacto del $\text{TRA}$, sin esperar a que termine de hablar ni a que concluya el procesamiento del ASR.

### 5.2 Alineación Fonética e Inferencia de $\text{IPF}$ (`ASRService.ts`)
Se implementará un patrón *Strategy* configurable por variables de entorno (`EXPO_PUBLIC_ASR_MODE`):
1. **Modo `HYBRID_BACKEND_ASR` (Inmediato utilizando el endpoint ya existente en `/CRE/src/api/v1/audio.py`):**
   * Graba el clip de voz del niño en formato WAV/PCM ($16\text{ kHz}$, mono, duración de $1.5\text{ s}$ a $4.0\text{ s}$) y lo evalúa contra el servicio acústico local/contenedorizado del proyecto, devolviendo `detected_phonemes`, `ipf_score` y `raw_transcription_utterance`.
2. **Modo `ON_DEVICE_ONNX` (Edge AI Puro):**
   * Ejecución en el dispositivo mediante `onnxruntime-react-native` o `sherpa-onnx` cargando el modelo cuantizado (`int8`) de reconocimiento fonético en español, realizando alineación forzada contra `expected_phonemes` en $< 150\text{ ms}$ sin usar red.
3. **Modo `DETERMINISTIC_MOCK` (`MockASRService.ts`):**
   * Conservado exclusivamente para pruebas automatizadas E2E (`scripts/verify_frontend_ire.ts`) y desarrollo de UI en simuladores sin micrófono físico.

---

## 6. Gestión de Datos, Caché Offline y Sincronización (`src/services/api/`)

Para garantizar que el IRE cumpla con la tolerancia total a desconexión durante las sesiones infantiles, se debe estructurar un servicio `OfflineSyncManager.ts`:

```
[Inicio de App con Red]
       │
       ├──> 1. Descarga `session_recipe.json` desde `/api/v1/sessions/next/{patient_id}`
       ├──> 2. AssetPrefetcher descarga imágenes y MP3 a `FileSystem.cacheDirectory`
       └──> 3. Reescribe las URLs de la receta a rutas locales `file:///...`
       │
[Ejecución de Sesión en SessionRunnerScreen (100% Local)]
       │
       ├──> 4. `TelemetryBuilder.ts` acumula eventos en memoria y hace flush a `AsyncStorage` tras cada ejercicio
       │
[Fin de Sesión]
       │
       └──> 5. Encola `telemetry_log.json` en `OUTBOX_QUEUE`
               ├── ¿Hay red? ──> POST `/api/v1/telemetry` ──> Limpia Outbox
               └── ¿Sin red? ──> Reintenta automáticamente al recuperar conexión
```

---

## 7. Plan de Trabajo y Roadmap de Implementación (Para Desarrolladores / Agentes IA)

A continuación se definen las tareas secuenciales listas para ser ejecutadas sobre el repositorio `/Afasia-frontend`:

### Fase 1: Blindaje del Motor IRE y Telemetría (`src/engine/`)
* **Tarea 1.1:** Auditar `src/engine/fsm/SessionFSM.ts` y `src/engine/fsm/types.ts` para asegurar que cubran todos los estados formales, incluyendo `PRE_ACTIVITY_SNR_CHECK`, `MODALITY_FALLBACK_TS` (tras 3 fallos con $\text{IPF} < 50\%$) y las reglas de corte de `DIAGNOSTIC_TEST` (Piso: 3 aciertos con $\text{TRA} \le 4.0\text{ s}$; Techo: 3 errores/timeouts o 15 ítems máx).
* **Tarea 1.2:** Actualizar `src/engine/telemetry/TelemetryBuilder.ts` para que persista un borrador incremental en almacenamiento local tras cada actividad, evitando pérdida de telemetría si la app se cierra inesperadamente, y valide el contrato exacto esperado por `/CRE/src/schemas/telemetry_log.py`.

### Fase 2: Subsistema de Audio Real y Sincronización del Avatar (`src/services/audio/` y `src/components/character/`)
* **Tarea 2.1:** Implementar la captura de audio con metering real en `src/services/audio/NoiseVADService.ts` usando `expo-av`, separando el disparo del timestamp de inicio de voz ($T_{\text{respuesta}}$ para $\text{TRA}$) del fin de grabación.
* **Tarea 2.2:** Conectar `ElNombrador.tsx` y `SessionRunnerScreen.tsx` con el endpoint `/api/v1/audio` (y preparar el adaptador ONNX local), manteniendo `MockASRService.ts` como fallback controlado por variable de entorno.
* **Tarea 2.3:** Enlazar reactivamente `src/components/character/Character.tsx` a los eventos de la FSM para alternar automáticamente entre `Static.png`, `GoodAnswer.png`, `BadAnswer.png`, `Confusion.png` (en latencia $> 5\text{ s}$ o ruido alto) y `Surprise.png` (en récords o minijuegos), integrando `expo-speech` para los textos dinámicos `avatar_intro_tts` y `avatar_outro_tts`.

### Fase 3: Interactividad de Plantillas y Minijuegos (`src/components/activities/`)
* **Tarea 3.1:** Mejorar `ElConstructor.tsx` implementando soporte dual (Categorización Semántica para Niveles 1-2 y Ordenamiento Sintáctico de bloques para Niveles 3-5) con feedback visual inmediato.
* **Tarea 3.2:** Crear los dos minijuegos de contingencia restantes en `src/components/activities/contingency/`:
  * `CazadorBurbujas.tsx` (activado por picos de energía vocal en el micrófono).
  * `MemoramaAuditivo.tsx` (emparejamiento de tarjetas sonoras y visuales).

### Fase 4: Módulo de Padres, Offline Sync y Verificación E2E
* **Tarea 4.1:** Crear `src/services/sync/OfflineSyncManager.ts` para pre-cachear los activos multimedia de la receta y gestionar la cola de envío diferido (`Outbox`) de `telemetry_log.json`.
* **Tarea 4.2:** Conectar `HomeParentsMode.tsx`, `MetricsRadarCard.tsx`, `ClinicalReportCard.tsx` y `TutorNoteModal.tsx` con los endpoints reales del CRE (`/api/v1/patients`, `/api/v1/sessions`, `/api/v1/diagnostic`), asegurando que `ParentalGateModal.tsx` proteja todas las rutas de padres.
* **Tarea 4.3:** Ampliar el script `scripts/verify_frontend_ire.ts` para ejecutar pruebas automatizadas de los 4 escenarios críticos:
  1. Sesión regular completada con éxito.
  2. Conmutación automática de `V-M` a `T-S` tras 3 intentos con $\text{IPF} < 50\%$.
  3. Activación de minijuego de rescate tras 2 timeouts consecutivos.
  4. Ejecución de Evaluación Diagnóstica Inicial cortando exactamente en el Techo (3 fallos consecutivos).

---

## 8. Criterios de Aceptación (Definition of Done)

1. **Verificación de Tipos y Tests:** El comando `npx tsc --noEmit` y el script `npx tsx scripts/verify_frontend_ire.ts` deben ejecutarse con 0 errores.
2. **Compatibilidad Estricta de Contratos:** Todo `telemetry_log.json` emitido por `TelemetryBuilder.ts` debe pasar la validación Pydantic de `/CRE/src/schemas/telemetry_log.py` con código HTTP `200/201`.
3. **Rendimiento de UI:** Las transiciones de estado en `SessionRunnerScreen.tsx` no deben bloquear el hilo principal ni realizar peticiones HTTP intermedias entre actividades.