# **Documento de Contexto y Especificación de Arquitectura Técnica (System Context & Handoff)**

**Proyecto:** Appfasia Beta — Plataforma Inteligente de Apoyo Fonoaudiológico  
**Propósito del Documento:** Proveer el contexto funcional, clínico y arquitectónico completo del sistema para orientar a desarrolladores de software o agentes de Inteligencia Artificial (LLMs de programación/arquitectura) en la implementación técnica del proyecto.  
**Restricción de Estilo de Código:** No utilizar emojis dentro de archivos de código fuente, esquemas JSON, logs ni comentarios técnicos.

## **1\. Visión General y Propósito del Sistema**

**Appfasia Beta** es una plataforma digital (móvil y web) diseñada para apoyar la estimulación temprana y rehabilitación del lenguaje en infantes (0 a 11 años) con trastornos del desarrollo del lenguaje (TDL/disfasia), trastornos articulatorios (dislalia) o afasias infantiles. Asimismo, orienta y capacita a padres o cuidadores mediante reportes traducidos a lenguaje natural y alertas tempranas.

### **Principio Arquitectónico Fundamental**

El sistema **descarta por completo** el uso de modelos probabilísticos clásicos (*Bayesian Knowledge Tracing* \- BKT), sistemas expertos basados en árboles de reglas rígidas y navegación por bases de datos de grafos. Tampoco utiliza LLMs en tiempo real durante la interacción del niño para evitar costos inviables, latencias altas (\> 500 ms) y riesgos de alucinación frente al infante.  
En su lugar, implementa una **Arquitectura Desacoplada en Dos Planos de Cómputo**:

> 1. **Plano de Ejecución (Frontend / Edge): IRE (*Interactive Runtime Engine*) — Nombre en código: pulse-client.**  
> 2. **Plano de Control (Backend / Cloud): CRE (*Clinical Reasoning Engine*) — Nombre en código: cortex-service.**

## **2\. Arquitectura de Doble Plano: pulse-client (IRE) y cortex-service (CRE)**

### **2.1 Plano de Ejecución: IRE (pulse-client)**

Es la aplicación cliente que interactúa en vivo con el infante. Opera bajo un régimen **síncrono, determinista, offline-first y de latencia cero (\< 16 ms / 60-120 FPS)**.  
**Responsabilidades Técnicas del IRE:**

* **Consumo de Recetas:** Al iniciar el día, descarga un archivo de configuración estructurado (session\_recipe.json) generado previamente por el CRE y precarga en caché los activos multimedia (imágenes, audios MP3).  
* **Máquina de Estados Finitos (FSM):** Controla el flujo de las actividades, el cronómetro de sesión, los turnos de habla, la evaluación de toques/arrastres y la lógica de los minijuegos sin consultar al servidor.  
* **ASR Acústico-Fonético Local (Edge AI):** En ejercicios de habla (V-M), ejecuta un modelo acústico ligero afinado para habla infantil (ej. Wav2Vec 2.0 o Whisper compactado con LoRA). **No transcribe texto libre**; realiza *alineación fonética forzada* (*forced alignment*) comparando el audio del niño contra el vector de fonemas esperado en la receta (ej. \["p", "e", "rr", "o"\]).  
* **Detección de Actividad de Voz (VAD) y Control de SNR:** Mide el piso de ruido ambiental antes de cada ejercicio vocal. Si el ruido supera \-25 dBFS, pausa la actividad y solicita silencio o cambio de ubicación para no registrar falsos errores clínicos.  
* **Micro-Adaptabilidad Local (TRI / Reglas de Contingencia):**  
  * Ajusta distractores inmediatos según la Teoría de Respuesta al Ítem (TRI) local.  
  * **Andamiaje (Scaffolding):** Si el niño tarda entre 5 y 10 segundos en responder, reproduce una pista auditiva/visual precargada.  
  * **Timeout:** A los 10 segundos de silencio, marca NULL\_ATTEMPT (no penaliza métricas clínicas). Tras 3 timeouts, cambia de modalidad vocal a táctil.  
  * **Protección contra Frustración Articulatoria:** Si el niño obtiene un IPF \< 50% en 3 intentos consecutivos en un ejercicio de voz (V-M), conmuta inmediatamente la actividad a selección táctil (T-S) para validar si el problema es motor (habla) o receptivo (comprensión).  
  * **Rescate Lúdico:** Tras 2 errores consecutivos o 2 timeouts, pausa la evaluación e inyecta un minijuego colaborativo (is\_minigame \= true) para reducir el estrés y restaurar la motivación.  
* **Control de Dosificación (Normativa AAP):** Cierra automáticamente la sesión al cumplirse el límite diario según la edad (10-12 min para Niveles 1-2; 15-20 min para Nivel 3; 25-30 min para Niveles 4-5).  
* **Adquisición y Empaquetado de Telemetría:** Calcula las métricas primarias en vivo (**IPF, TRA, ICR**) y empaqueta cada evento con marcas de tiempo Unix exactas en un archivo inmutable (telemetry\_log.json), enviándolo al backend al finalizar la sesión.

### **2.2 Plano de Control: CRE (cortex-service)**

Es el servicio backend que actúa como un **"Terapeuta Fonoaudiólogo Virtual"**. Opera bajo un régimen **asíncrono** (mediante colas de trabajos / workers tras finalizar una sesión).  
**Responsabilidades Técnicas del CRE:**

* **Ingesta y Procesamiento NLP:** Recibe el telemetry\_log.json junto con las etiquetas contextuales ingresadas por los padres. Calcula métricas lingüísticas estructurales (**LME** y **RTL**) mediante librerías de procesamiento de lenguaje natural (ej. spaCy).  
* **Razonamiento Clínico Deliberativo (LLM Core):** Utiliza un LLM económico y rápido vía API (ej. Gemini 3.5 Flash Lite / Gemini 3.1 Flash Lite) con *Chain-of-Thought* y validación estricta de salida (Pydantic / JSON Schema) para:  
  * Evaluar las métricas cualitativas (**ICG** e **IAC**).  
  * Contrastar el avance del niño con los hitos evolutivos de Brown, Bloom y Lahey.  
  * Aplicar **Inercia Clínica**: Nunca baja de nivel a un niño por un mal día aislado; exige al menos 3 sesiones consecutivas deficitarias (sin etiquetas de enfermedad/cansancio) para reducir el nivel base.  
  * Emitir **Tickets de Rezago (Lag\_Tickets)**: Si un niño está en un nivel alto (ej. Nivel 4\) pero falla en un concepto básico (ej. colores de Nivel 2), mantiene al niño en Nivel 4 pero inyecta micro-ejercicios de Nivel 2 camuflados en la narrativa de Nivel 4\.  
* **Gestión de Repetición Espaciada:** Programa los fonemas o conceptos dominados (IPF \>= 80%, TRA \<= 4s) en una cola de revisión a las **24 horas, 72 horas, 7 días y 21 días**. Si en una revisión el IPF cae por debajo del 60%, reinicia el ciclo.  
* **Memoria Longitudinal Vectorial (RAG):** Resume cada sesión y actualiza el estado latente del paciente en una base de datos vectorial, permitiendo recuperar el contexto histórico antes de planificar.  
* **Compilación de la Siguiente Receta (session\_recipe.json):** Cruza los objetivos clínicos decididos por el LLM con el Diccionario Maestro en PostgreSQL para armar la siguiente sesión, redactando los guiones personalizados que el avatar dirá mediante TTS.  
* **Módulo de Padres:** Traduce las 7 métricas a reportes comprensibles para el cuidador y procesa las notificaciones de logros fuera de la app (*Milestone Probes*), inyectando pruebas de verificación en la siguiente sesión.

## **3\. Modelo de Dominio Clínico**

### **3.1 Niveles de Competencia (Basados en Brown, Bloom y Lahey)**

* **Nivel 1: Descubrimiento Lingüístico (0 a 2 años):** Atención conjunta, imitación vocal, onomatopeyas, vocabulario inicial (50-100 palabras).  
* **Nivel 2: Estructuración Telegráfica y Expansión (2 a 4 años):** Frases de 2 a 4 palabras, verbos simples en presente, plurales, órdenes de 2 pasos.  
* **Nivel 3: Consolidación Sintáctica y Fonológica (4 a 6 años):** Oraciones compuestas, tiempos pasados/futuros, articulación de sinfones (consonantes trabadas), secuencias narrativas.  
* **Nivel 4: Competencia Metalingüística Inicial (6 a 8 años):** Lectoescritura, conciencia fonológica avanzada, comprensión lectora e instrucciones de 3-4 pasos.  
* **Nivel 5: Razonamiento Pragmático y Abstracto (8 a 11 años):** Lenguaje figurado, inferencias, gramática compleja, argumentación.

### **3.2 Tipos de Hardware e Interacción**

* V-M (**Voz/Micrófono**): Habla evaluada por el ASR fonético local.  
* T-A (**Táctil/Arrastre**): Drag & Drop para categorización u ordenamiento sintáctico.  
* T-S (**Táctil/Selección**): Tap simple para discriminación auditiva o visual.

### **3.3 Plantillas Modulares Base**

> 1. El\_Nombrador (V-M): Denominación por confrontación visual.  
> 2. El\_Identificador (T-S): Discriminación auditiva/semántica entre opciones.  
> 3. El\_Constructor (T-A): Ordenamiento de bloques morfosintácticos o agrupación por categorías.  
> 4. Minijuegos (is\_minigame \= true): *Rescate del Avatar* (T-A), *Cazador de Burbujas Fonéticas* (V-M), *Memorama Auditivo* (T-S).

## **4\. Las 7 Métricas Clínicas del Sistema**

| Sigla | Nombre | Fórmula / Lógica | Plano que la Calcula |
| :---- | :---- | :---- | :---- |
| **IPF** | Índice de Precisión Fonológica | $(Fonemascorrectos/Fonemasesperados)\times 100$ | **IRE** (ASR Local) |
| **TRA** | Tasa de Respuesta Auditiva | $Timestam{p}_{respuesta}-Timestam{p}_{fin\_estímulo}$ (segundos) | **IRE** (Reloj Local) |
| **ICR** | Índice de Comprensión Receptiva | $(Aciertosen1erintentoenT-SyT-A/Totalreceptivos)\times 100$ | **IRE** (FSM Local) |
| **LME** | Longitud Media del Enunciado | $Totaldemorfemasopalabras/Totaldeenunciadosemitidos$ | **CRE** (Worker NLP) |
| **RTL** | Riqueza / Diversidad Léxica (TTR) | $Lemasúnicos(Types)/Totaldepalabras(Tokens)$ (Escala 0.0 a 1.0) | **CRE** (Worker NLP) |
| **ICG** | Índice de Corrección Gramatical | $(Oracionesconsintaxis/concordanciaválida/Totaloraciones)\times 100$ | **CRE** (LLM Eval) |
| **IAC** | Índice de Adecuación Comunicativa | Coherencia pragmática entre la pregunta del avatar y la respuesta (\$0\\% \- 100\\%\$) | **CRE** (LLM Eval) |

## **5\. Flujo de Evaluación Diagnóstica Inicial (Modo Diagnóstico)**

Cuando ingresa un niño nuevo sin historial, se reutilizan el CRE y el IRE bajo el algoritmo clínico de **Piso y Techo (*Basal and Ceiling*)**:

> 1. **Pre-Test (cortex-service):** Recibe la edad cronológica (${E}_{c}$). Compila un paquete diagnóstico cuyo punto de inicio es $\max\limits_{}(1,Nivel({E}_{c})-0.5)$ para dar confianza inicial.  
> 2. **Ejecución Autónoma (pulse-client en Modo Diagnóstico):**  
   * Desactiva todas las pistas de andamiaje y minijuegos.  
   * **Regla del Piso (Basal):** 3 aciertos consecutivos con $TRA\leq 4.0s$ validan automáticamente todos los niveles inferiores.  
   * **Regla del Techo (Ceiling):** 3 fallos o timeouts consecutivos cortan inmediatamente el examen.  
   * **Límite duro:** Máximo 15 interacciones totales.  
> 3. **Post-Test (cortex-service):** El LLM analiza el log diagnóstico, resuelve discrepancias (ej. alta comprensión ICR pero nulo habla IPF), asigna el Nivel Base Real, crea el expediente vectorial, emite el reporte inicial para los padres y compila la primera session\_recipe.json.

## **6\. Arquitectura de Persistencia (PostgreSQL Unificado)**

Para optimizar costos de infraestructura y mantenimiento, toda la persistencia se centraliza en un único clúster **PostgreSQL** aprovechando sus capacidades multimodelo:

> 1. **Tablas Relacionales (SQL Estándar):** Diccionario Maestro de "Átomos" (resources\_dictionary). Indexado por target\_phoneme, suggested\_level, semantic\_category y articulation\_difficulty.  
> 2. **Almacenamiento Documental (JSONB):** Tablas de sesiones y logs inmutables (session\_recipes, telemetry\_logs), indexadas con GIN para consultas rápidas.  
> 3. **Almacenamiento Vectorial (pgvector):** Tabla patient\_clinical\_memory que almacena los embeddings de los resúmenes clínicos de cada sesión para consultas RAG por similitud de coseno.

## **7\. Especificación de Contratos de Interfaz (JSON Schemas)**

### **7.1 Contrato de Entrada al Cliente: session\_recipe.json (De CRE a IRE)**

JSON  
{  
  "session\_id": "SES\_20261016\_P001",  
  "patient\_id": "PAT\_001",  
  "mode": "REGULAR\_LESSON",  
  "assigned\_level": 2,  
  "max\_duration\_sec": 720,  
  "narrative": {  
    "theme": "Exploradores\_Granja",  
    "avatar\_intro\_tts": "Hola Mateo. Hoy ayudaremos a los animales de la granja a encontrar su comida.",  
    "avatar\_outro\_tts": "Hiciste un gran trabajo hoy en la granja. Es hora de descansar."  
  },  
  "activities": \[  
    {  
      "activity\_id": "ACT\_01",  
      "template": "El\_Identificador",  
      "hardware": "T-S",  
      "target\_metric": "ICR",  
      "is\_lag\_ticket\_remediation": false,  
      "config": {  
        "timeout\_sec": 5.0,  
        "audio\_stimulus\_url": "assets/audio/prompts/busca\_vaca.mp3",  
        "scaffolding\_audio\_url": "assets/audio/hints/hace\_muuu.mp3",  
        "options": \[  
          {"option\_id": "OPT\_1", "image\_url": "assets/img/vaca.png", "is\_correct": true},  
          {"option\_id": "OPT\_2", "image\_url": "assets/img/perro.png", "is\_correct": false}  
        \]  
      }  
    },  
    {  
      "activity\_id": "ACT\_02",  
      "template": "El\_Nombrador",  
      "hardware": "V-M",  
      "target\_metric": "IPF",  
      "is\_lag\_ticket\_remediation": false,  
      "config": {  
        "timeout\_sec": 8.0,  
        "display\_image\_url": "assets/img/pato.png",  
        "target\_word": "Pato",  
        "expected\_phonemes": \["p", "a", "t", "o"\],  
        "target\_phoneme": "p",  
        "min\_ipf\_threshold": 80.0,  
        "scaffolding\_audio\_url": "assets/audio/hints/empieza\_con\_pa.mp3",  
        "fallback\_ts\_options": \[  
          {"option\_id": "FB\_1", "image\_url": "assets/img/pato.png", "is\_correct": true},  
          {"option\_id": "FB\_2", "image\_url": "assets/img/gato.png", "is\_correct": false}  
        \]  
      }  
    }  
  \],  
  "contingency\_minigame": {  
    "template": "Rescate\_del\_Avatar",  
    "hardware": "T-A",  
    "trigger\_rule": "2\_CONSECUTIVE\_ERRORS\_OR\_TIMEOUTS",  
    "config": {  
      "category": "animales",  
      "items\_count": 3  
    }  
  }  
}

### **7.2 Contrato de Salida del Cliente: telemetry\_log.json (De IRE a CRE)**

JSON  
{  
  "session\_id": "SES\_20261016\_P001",  
  "patient\_id": "PAT\_001",  
  "start\_time\_unix": 1792198000,  
  "end\_time\_unix": 1792198650,  
  "termination\_reason": "COMPLETED\_NORMALLY",  
  "ambient\_snr\_avg\_dbfs": \-34.2,  
  "tutor\_context\_tags": \["DORMIO\_BIEN"\],  
  "tutor\_reported\_milestones": \[\],  
  "events": \[  
    {  
      "activity\_id": "ACT\_01",  
      "hardware\_used": "T-S",  
      "attempt": 1,  
      "status": "VALID\_RESPONSE",  
      "tra\_sec": 2.15,  
      "scaffolding\_used": false,  
      "selected\_option\_id": "OPT\_1",  
      "is\_correct": true  
    },  
    {  
      "activity\_id": "ACT\_02",  
      "hardware\_used": "V-M",  
      "attempt": 1,  
      "status": "VALID\_RESPONSE",  
      "tra\_sec": 3.80,  
      "scaffolding\_used": false,  
      "expected\_phonemes": \["p", "a", "t", "o"\],  
      "detected\_phonemes": \["p", "a", "t", "o"\],  
      "ipf\_score": 100.0,  
      "raw\_transcription\_utterance": "el pato amarillo"  
    }  
  \],  
  "minigames\_triggered": 0  
}

## **8\. Stack Tecnológico Recomendado para Implementación**

* **IRE (pulse-client):**  
  * **Framework UI & Juego:** Flutter (con motor Flame para minijuegos 2D) o React Native (con React Native Skia / Reanimated).  
  * **Gestión de Estados (FSM):** XState o máquina de estados declarativa equivalente en Dart/TypeScript.  
  * **ASR Fonético Local:** ONNX Runtime Mobile / Sherpa-ONNX corriendo un modelo acústico cuantizado (int8) basado en Wav2Vec2-XLSR-53 fine-tuneado para fonemas del español.  
  * **Persistencia Local:** SQLite / Drift (Flutter) o WatermelonDB (React Native).  
* **CRE (cortex-service):**  
  * **API & Backend:** Python (FastAPI) por su integración nativa con ecosistemas de IA y NLP.  
  * **Cola de Tareas Asíncronas:** Celery \+ Redis (o BullMQ).  
  * **Procesamiento NLP:** spaCy (es\_core\_news\_md) para lematización, conteo de morfemas (LME) y cálculo de Type-Token Ratio (RTL).  
  * **Orquestación LLM:** Instructor / PydanticAI sobre Gemini 3.5 Flash Lite o Gemini 3.1 Flash Litepara garantizar respuestas adheridas al esquema JSON sin fallos de parseo.  
  * **Base de Datos:** PostgreSQL 16+ con extensiones pgvector y soporte nativo JSONB.

## **Sección 9: Anexo Técnico y Contratos Complementarios (Appfasia Beta)**

### **9.1 Definición Tecnológica Oficial (Stack Cerrado)**

> 3. **Plano de Ejecución (pulse-client / IRE):** Desarrollado en React Native (integrando Skia y Reanimated para el renderizado gráfico y animaciones, junto a WatermelonDB para garantizar persistencia local en régimen offline-first). Se requiere verificar de forma estricta la compatibilidad de módulos nativos sobre el sistema Android.  
> 4. **Plano de Control (cortex-service / CRE):** Construido sobre FastAPI (Python), sustentado por una instancia de PostgreSQL 18+ (aprovechando la extensión pgvector y el soporte nativo para esquemas JSONB).  
> 5. **Sistema de Colas Asíncronas:** Arquitectura basada en Celery junto a Redis para ejecutar el procesamiento en segundo plano del historial de telemetría una vez concluida la sesión.  
> 6. **Estrategia de Modelos LLM Core (CRE):**  
   * **Motor Principal de Desarrollo y Producción Ligera:** Gemini 3.5 Flash Lite o Gemini 3.8 Flash Lite (configurando conmutación automática hacia Gemini 3.1 Flash Lite en escenarios de agotamiento de cuota).  
   * **Motor de Razonamiento Clínico Riguroso (Modo Diagnóstico y Casos Complejos):** Familia de modelos Flash estándar (empleando Gemini 3.8 Flash como eje principal con alternancia hacia 3.7 / 3.6 / 2.5 Flash para sostener hasta 100 peticiones diarias en análisis clínicos intensivos).  
> 7. **Notación Fonética Local (Sherpa-ONNX):** Representación ortográfica simplificada de la lengua española (ej. \["p", "e", "rr", "o"\]) para guiar la alineación de fonemas en tareas vocalizadas.

### **9.2 Contrato de Salida del CRE: clinical\_evaluation\_output.json**

Al completar el análisis del archivo telemetry\_log.json mediante el worker asíncrono, el LLM del CRE emite un dictamen estructurado para actualizar el estado del paciente y nutrir el panel familiar:

JSON  
{  
  "session\_id": "SES\_20261016\_P001",  
  "patient\_id": "PAT\_001",  
  "computed\_metrics": {  
    "lme": 2.45,  
    "rtl": 0.72,  
    "icg": 85.0,  
    "iac": 90.0  
  },  
  "clinical\_evaluation": {  
    "level\_change": "MAINTAIN",  
    "assigned\_level\_effective": 2,  
    "consecutive\_deficitary\_sessions": 0,  
    "lag\_tickets\_emitted": false,  
    "target\_lag\_phonemes": \[\]  
  },  
  "parent\_report\_markdown": "Mateo completó su sesión de exploradores con excelente atención. Su comprensión receptiva se mantiene sólida y su longitud media de enunciados muestra un progreso constante en frases de dos elementos.",  
  "rag\_summary\_text": "Sesión 1 del Nivel 2 superada sin incidencias. IPF promedio de 92% en fonema /p/. ICR de 100% en primer intento."  
}

### **9.3 Esquema DDL de PostgreSQL (Tablas Operativas del CRE)**

SQL  
\-- Estado Longitudinal del Paciente (Control de Inercia Clínica y Niveles)  
CREATE TABLE patients\_state (  
    patient\_id VARCHAR(64) PRIMARY KEY,  
    current\_level INT NOT NULL,  
    consecutive\_deficitary\_count INT DEFAULT 0,  
    last\_evaluation\_date TIMESTAMP WITH TIME ZONE,  
    active\_lag\_tickets JSONB DEFAULT '\[\]'::jsonb,  
    updated\_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT\_TIMESTAMP  
);

\-- Cola de Repetición Espaciada  
CREATE TABLE spaced\_repetition\_queue (  
    item\_id SERIAL PRIMARY KEY,  
    patient\_id VARCHAR(64) REFERENCES patients\_state(patient\_id),  
    atom\_id VARCHAR(64) NOT NULL,  
    target\_phoneme VARCHAR(16),  
    interval\_stage VARCHAR(16) NOT NULL, \-- '24H', '72H', '7D', '21D'  
    scheduled\_for TIMESTAMP WITH TIME ZONE NOT NULL,  
    status VARCHAR(16) DEFAULT 'PENDING', \-- 'PENDING', 'COMPLETED', 'RESET'  
    created\_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT\_TIMESTAMP  
);

\-- Memoria Longitudinal Vectorial (RAG)  
CREATE TABLE patient\_clinical\_memory (  
    memory\_id SERIAL PRIMARY KEY,  
    patient\_id VARCHAR(64) REFERENCES patients\_state(patient\_id),  
    session\_id VARCHAR(64) NOT NULL,  
    rag\_summary TEXT NOT NULL,  
    embedding VECTOR(768), \-- Dimensión estándar para embeddings de Gemini  
    created\_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT\_TIMESTAMP  
);

### **9.4 Variantes de Configuración de Actividades (El\_Constructor y MODO\_DIAGNOSTICO)**

#### **A. Estructura de config para El\_Constructor (T-A, Drag & Drop)**

JSON  
{  
  "activity\_id": "ACT\_03",  
  "template": "El\_Constructor",  
  "hardware": "T-A",  
  "target\_metric": "ICG",  
  "is\_lag\_ticket\_remediation": false,  
  "config": {  
    "timeout\_sec": 15.0,  
    "instruction\_audio\_url": "assets/audio/prompts/ordena\_frase.mp3",  
    "draggable\_blocks": \[  
      {"block\_id": "BLK\_1", "text": "el", "correct\_position": 1},  
      {"block\_id": "BLK\_2", "text": "perro", "correct\_position": 2},  
      {"block\_id": "BLK\_3", "text": "corre", "correct\_position": 3}  
    \]  
  }  
}

#### **B. Estructura de session\_recipe.json en Modo Diagnóstico (Algoritmo de Piso y Techo)**

Bajo el ajuste "mode": "DIAGNOSTIC", el archivo de receta inicial limita la experiencia a un bloque cerrado de un máximo de 15 actividades sin andamiaje, con la finalidad de establecer con precisión el piso y techo de rendimiento del menor:

JSON  
{  
  "session\_id": "SES\_DIAG\_P001",  
  "patient\_id": "PAT\_001",  
  "mode": "DIAGNOSTIC",  
  "assigned\_level": 2,  
  "max\_duration\_sec": 600,  
  "diagnostic\_rules": {  
    "basal\_consecutive\_success\_required": 3,  
    "ceiling\_consecutive\_failures\_required": 3,  
    "max\_interactions": 15  
  },  
  "activities": \[  
    {  
      "activity\_id": "DIAG\_01",  
      "template": "El\_Nombrador",  
      "hardware": "V-M",  
      "target\_metric": "IPF",  
      "config": {  
        "timeout\_sec": 6.0,  
        "target\_word": "Casa",  
        "expected\_phonemes": \["k", "a", "s", "a"\],  
        "target\_phoneme": "k"  
      }  
    }  
  \]  
}

### **9.5 Directrices de Desarrollo e Integración Mock (Sprints 1 y 2\)**

> * **Mock del ASR Local:** Durante los sprints iniciales de desarrollo en React Native (iOS/Android), el motor Sherpa-ONNX se sustituirá por un componente MockASRService encargada de simular puntuaciones fijas de ipf\_score y tra\_sec. Esto facilitará la construcción y evaluación de la Máquina de Estados Finitos (FSM) evitando la sobrecarga de procesar modelos acústicos en entornos emulados.  
> * **Semilla de Datos:** Se suministrará un archivo seed\_data.sql provisto de un mínimo de 20 entradas en la tabla resources\_dictionary con el fin de validar el filtrado por niveles y las consultas SQL del CRE desde la fase inicial de pruebas con pytest y FastAPI.

