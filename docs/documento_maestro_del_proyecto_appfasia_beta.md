# Documento Maestro del Proyecto: Plataforma Inteligente de Apoyo Fonoaudiológico "Appfasia Beta"

**Versión:** 2.0 (Arquitectura Desacoplada CRE / IRE)  
**Dominio:** Salud Digital, Fonoaudiología Pediátrica e Inteligencia Artificial Aplicada  
**Stack Tecnológico:** Python (FastAPI, Celery, Pydantic, Gemini API, spaCy), PostgreSQL (`pgvector`, `JSONB`), React Native / Expo (TypeScript, FSM, Edge ASR/VAD).

---

## 1. Resumen Ejecutivo y Planteamiento del Problema

Los trastornos del lenguaje infantil representan una barrera crítica para el desarrollo cognitivo, académico y psicosocial. Entre las patologías de mayor impacto destacan el **Trastorno del Desarrollo del Lenguaje (TDL / Disfasia)** —alteración primaria en la adquisición lingüística sin causa neurológica evidente— y las **afasias infantiles** derivadas de daño cerebral adquirido.

Las familias enfrentan tres obstáculos estructurales:
1. **Falta de detección temprana:** Desconocimiento de los hitos evolutivos del lenguaje, lo que retrasa el diagnóstico oportuno.
2. **Brecha de accesibilidad:** Los servicios logopédicos especializados son costosos, escasos y de difícil acceso geográfico o económico.
3. **Ausencia de continuidad terapéutica en el hogar:** Los cuidadores carecen de herramientas estructuradas y orientación clínica para estimular el lenguaje diariamente sin generar frustración en el menor.

**Appfasia Beta** resuelve esta problemática mediante una plataforma web y móvil que funciona como un **asistente fonoaudiológico adaptativo**, combinando estimulación lúdica para el infante con analítica clínica traducida y orientación práctica para padres y cuidadores.

---

## 2. Objetivos del Proyecto

### 2.1 Objetivo General
Desarrollar una plataforma digital multiplataforma (web y móvil) fundamentada en una arquitectura de Inteligencia Artificial de doble plano desacoplado —un **Motor de Razonamiento Clínico (CRE)** asíncrono y un **Motor de Ejecución Interactivo (IRE)** en tiempo real— para apoyar la evaluación, estimulación adaptativa del lenguaje infantil y orientación basada en evidencia para padres y cuidadores.

### 2.2 Objetivos Específicos
* **Arquitectura Desacoplada y Costo-Eficiente:** Separar el razonamiento deliberativo (nube asíncrona) de la ejecución interactiva (dispositivo cliente) para garantizar respuesta táctil de latencia cero ($< 16\text{ ms}$) y operación *offline-first* durante las sesiones.
* **Reconocimiento Acústico-Fonético en el Borde (Edge AI):** Implementar un sistema de procesamiento de voz enfocado en alineación fonética segmental para evaluar la precisión articulatoria infantil sin depender de transcripciones textuales propensas a alucinaciones.
* **Evaluación Multidimensional Integral:** Modelar las habilidades comunicativas del infante a través de 7 métricas fonoaudiológicas cuantitativas y cualitativas que abarcan Forma, Contenido, Uso y Procesamiento Neurocognitivo.
* **Calibración Diagnóstica Dinámica:** Desarrollar un algoritmo de evaluación inicial basado en el principio psicométrico de *Piso y Techo (Basal & Ceiling)* para determinar el nivel base real del usuario respecto a su edad cronológica.
* **Contención Emocional y Regulación de Fatiga:** Implementar detección de bloqueos articulatorios, control de ruido ambiental y minijuegos de rescate en tiempo real para evitar el estrés cognitivo.
* **Empoderamiento y Orientación Parental:** Proveer un panel analítico en lenguaje natural, un chatbot contextualizado con guardarrailes clínicos y mecanismos de retroalimentación exógena (notas de contexto e hitos logrados en casa).

---

## 3. Evolución Arquitectónica: Del Modelo Simbólico/BKT al Doble Plano Desacoplado

En su concepción inicial, el sistema contemplaba un motor híbrido basado en Redes Bayesianas (*Bayesian Knowledge Tracing* - BKT), navegación por bases de datos de grafos y llamadas continuas a modelos generativos. Para alcanzar viabilidad técnica, rigor clínico, privacidad infantil (COPPA/GDPR) y sostenibilidad financiera, la arquitectura evolucionó hacia un **modelo distribuido de dos planos**:

### 3.1 Plano de Ejecución: IRE (*Interactive Runtime Engine* — Código: `pulse-client`)
Reside en el dispositivo cliente (React Native / Expo). Opera bajo un régimen **síncrono, determinista y libre de llamadas a LLMs en vivo**.
* **Máquina de Estados Finitos (`SessionFSM.ts`):** Orquesta el flujo de la sesión, cronómetros, turnos, andamiaje auditivo y transiciones de pantalla a 60–120 FPS.
* **Subsistema Acústico Local (`NoiseVADService.ts` y `ASRService.ts`):** Mide el piso de ruido ambiental (SNR $> -25\text{ dBFS}$), captura el instante exacto de inicio de voz (VAD) y ejecuta alineación fonemática local para calcular la precisión articulatoria.
* **Tolerancia a Desconexión:** Descarga la receta diaria (`session_recipe.json`), precarga los activos multimedia en caché local y almacena la telemetría (`telemetry_log.json`) en una cola *Outbox* para sincronización diferida.

### 3.2 Plano de Control: CRE (*Clinical Reasoning Engine* — Código: `cortex-service`)
Reside en el backend (Python / FastAPI / Celery). Opera bajo un régimen **asíncrono** entre sesiones, emulando el criterio deliberativo de un terapeuta fonoaudiólogo.
* **Pipeline de Ingesta y PLN:** Procesa la telemetría cruda mediante workers asíncronos y librerías de procesamiento de lenguaje natural (`spaCy`) para extraer métricas estructurales y léxicas.
* **Razonamiento Clínico Deliberativo:** Emplea Modelos de Lenguaje Grande (Gemini Flash / Flash Lite) con *Chain-of-Thought* clínico y validación estricta de esquemas (`Pydantic`) para diagnosticar avances, detectar disociaciones receptivo-expresivas y actualizar la memoria longitudinal del paciente.
* **Compilador Curricular (`recipe_compiler.py`):** Cruza las directivas clínicas del LLM con un catálogo cerrado de recursos en PostgreSQL, ensamblando la siguiente lección sin inventar rutas ni contenido no validado.

---

## 4. Puntos Clave del Modelo Clínico y Pedagógico

### 4.1 Niveles Ontogenéticos de Competencia
Basados en las etapas de adquisición del lenguaje de Roger Brown y el modelo taxonómico de Bloom y Lahey:
1. **Nivel 1 — Descubrimiento Lingüístico (0 a 2 años):** Atención conjunta, imitación vocal, onomatopeyas y vocabulario inicial (50–100 palabras).
2. **Nivel 2 — Estructuración Telegráfica y Expansión (2 a 4 años):** Combinación de 2 a 4 palabras, verbos en presente, plurales regulares y seguimiento de órdenes de dos pasos.
3. **Nivel 3 — Consolidación Sintáctica y Fonológica (4 a 6 años):** Oraciones compuestas, tiempos pasados/futuros, articulación de sinfones (consonantes trabadas) y narración secuencial.
4. **Nivel 4 — Competencia Metalingüística Inicial (6 a 8 años):** Lectoescritura, conciencia fonológica avanzada, comprensión lectora e instrucciones complejas de 3–4 pasos.
5. **Nivel 5 — Razonamiento Pragmático y Abstracto (8 a 11 años):** Lenguaje figurado, inferencias, gramática compleja y argumentación discursiva.

### 4.2 Plantillas Modulares y Modalidades de Hardware
* **Modalidades de Interacción:** Voz/Micrófono (`V-M`), Táctil/Arrastre (`T-A`) y Táctil/Selección (`T-S`).
* **Plantillas Base:**
  * `El_Nombrador` (`V-M`): Denominación por confrontación visual.
  * `El_Identificador` (`T-S`): Discriminación auditiva y semántica.
  * `El_Constructor` (`T-A`): Categorización semántica y ordenamiento morfosintáctico de bloques.
* **Minijuegos de Contingencia (`is_minigame = true`):** *Rescate del Avatar* (`T-A`), *Cazador de Burbujas Fonéticas* (`V-M`) y *Memorama Auditivo* (`T-S`).

---

## 5. Marco de las 7 Métricas Clínicas Integrales

Para representar la totalidad de las habilidades comunicativas del infante, el sistema distribuye la captura e inferencia de 7 métricas entre ambos planos:

| Métrica | Nombre Completo | Dimensión (Bloom & Lahey) | Fórmula / Lógica | Motor Responsable |
| :--- | :--- | :--- | :--- | :--- |
| **IPF** | Índice de Precisión Fonológica | Forma (Fonología) | $\left(\frac{\text{Fonemas correctos}}{\text{Fonemas esperados}}\right) \times 100$ | **IRE** (ASR Local) |
| **TRA** | Tasa de Respuesta Auditiva | Procesamiento Neurocognitivo | $T_{\text{respuesta}} - T_{\text{fin\_estímulo}}$ (segundos) | **IRE** (Reloj de Sistema) |
| **ICR** | Índice de Comprensión Receptiva | Contenido (Receptivo) | $\left(\frac{\text{Aciertos en 1er intento T-S/T-A}}{\text{Total receptivos}}\right) \times 100$ | **IRE** (FSM Determinista) |
| **LME** | Longitud Media del Enunciado | Forma (Morfosintaxis) | $\frac{\sum M_i}{N_{\text{enunciados}}}$ | **CRE** (Worker NLP) |
| **ICG** | Índice de Corrección Gramatical | Forma (Sintaxis Formal) | $\left(\frac{\text{Oraciones sintácticamente válidas}}{\text{Total oraciones}}\right) \times 100$ | **CRE** (LLM Eval) |
| **RTL** | Riqueza y Diversidad Léxica (TTR) | Contenido (Expresivo) | $\frac{V_{\text{lemas únicos}}}{N_{\text{palabras totales}}} \in [0.0, 1.0]$ | **CRE** (Worker NLP) |
| **IAC** | Índice de Adecuación Comunicativa | Uso (Pragmática) | Pertinencia semántica consigna-respuesta ($0\% - 100\%$) | **CRE** (LLM Eval) |

---

## 6. Mecanismos Inteligentes de Adaptación y Resiliencia

1. **Algoritmo Diagnóstico de Piso y Techo (*Basal & Ceiling*):**
   * Inicia en $\max(1, \text{Nivel}(E_c) - 0.5)$ sin ayudas ni minijuegos.
   * **Piso:** 3 aciertos consecutivos con $\text{TRA} \le 4.0\text{ s}$ validan los niveles previos.
   * **Techo:** 3 fallos o timeouts consecutivos (o máximo 15 ítems) finalizan la prueba, fijando el límite real y creando la memoria vectorial base (*RAG Génesis*).
2. **Guardarrailes de Frustración en Tiempo Real (IRE):**
   * **Andamiaje Progresivo:** Pista auditiva/visual automática si $\text{TRA} > 5.0\text{ s}$.
   * **Protocolo de Silencio:** A los $10.0\text{ s}$ registra `NULL_ATTEMPT` sin penalizar métricas; tras 3 silencios conmuta de voz a táctil.
   * **Conmutación de Modalidad:** Si $\text{IPF} < 50\%$ en 3 intentos seguidos en `V-M`, cambia el ejercicio a `T-S` para diferenciar dislalia motora de falta de comprensión.
   * **Rescate Lúdico:** Tras 2 errores o timeouts consecutivos, lanza un minijuego colaborativo para restaurar la motivación.
3. **Inercia Clínica y Tickets de Rezago (CRE):**
   * **Inercia Clínica:** Prohíbe bajar de nivel por un mal día aislado; exige al menos 3 sesiones deficitarias consecutivas sin factores externos adversos.
   * **Tickets de Rezago (`Lag_Tickets`):** Si un niño domina niveles altos pero falla en un requisito básico, mantiene su nivel principal e inyecta micro-ejercicios de nivel inferior camuflados en su temática avanzada.
   * **Repetición Espaciada:** Programa repasos de hitos dominados a las $24\text{ h}$, $72\text{ h}$, $7\text{ días}$ y $21\text{ días}$.
4. **Dosificación Pediátrica (AAP):** Cierre automático de sesión según edad ($10\text{–}12\text{ min}$ en Niveles 1–2; $15\text{–}20\text{ min}$ en Nivel 3; $25\text{–}30\text{ min}$ en Niveles 4–5).

---

## 7. Módulos de Usuario e Implementación Técnica

### 7.1 Modo Niño (`pulse-client` / Frontend)
* Interfaz lúdica libre de texto denso protagonizada por un **avatar reactivo** con expresiones dinámicas (`Static`, `GoodAnswer`, `BadAnswer`, `Confusion`, `Surprise`) y síntesis de voz adaptada.
* Sistema de gamificación con recompensas visuales, logros y acceso al Modo Padres blindado por un filtro matemático (`ParentalGateModal`).

### 7.2 Modo Padres / Cuidadores
* **Dashboard Clínico:** Visualización clara de las 7 métricas y reportes narrativos generados por el CRE tras cada sesión.
* **Condicionamiento de Contexto:** Etiquetado de factores exógenos (`CANSANCIO`, `FIEBRE`, `ENTORNO_RUIDOSO`) que atenúan penalizaciones en el CRE, y reporte de logros en casa (*Milestone Probes*) para verificar saltos de hito.
* **Chatbot Asistente con IA:** Agente conversacional alimentado dinámicamente con el expediente del menor, entrenado para enseñar la técnica logopédica de *Expansión del Habla* (Owens) bajo estrictos guardarrailes de seguridad (prohibición de diagnóstico médico y derivación temprana ante banderas rojas).

### 7.3 Persistencia Multimodelo en PostgreSQL
Toda la capa de datos se consolida en un clúster **PostgreSQL**:
* **Relacional (SQL):** Diccionario maestro de recursos atómicos (lexemas, fonemas diana, audios e imágenes).
* **Documental (`JSONB`):** Almacenamiento inmutable de `session_recipes` y `telemetry_logs`.
* **Vectorial (`pgvector`):** Almacenamiento de embeddings de resúmenes clínicos para recuperación longitudinal vía RAG en el CRE.