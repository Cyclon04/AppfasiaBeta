# AppFasia Beta — Clinical Reasoning Engine (CRE / `cortex-service`)

Servicio backend y plano de control fonoaudiológico para **AppFasia Beta**. Gestiona autenticación de tutores, perfiles pediátricos, compilación adaptativa de recetas terapéuticas y diagnósticas, evaluación fonética de audio, ingesta de telemetría inmutable, procesamiento morfosintáctico en español, memoria vectorial RAG y deliberación clínica con *guardrails* deterministas.

---

## 1. Stack Tecnológico y Resiliencia

- **API REST:** FastAPI + Pydantic v2 (Python 3.12+)
- **Persistencia Híbrida:** SQLAlchemy 2.0 Async sobre **PostgreSQL 17 + `pgvector`** (y compatibilidad transparente con `sqlite+aiosqlite` para desarrollo local y pruebas automatizadas)
- **Migraciones:** Alembic (`0001_initial_cre_schema`, `0002_auth_dictionary_and_srs`, `0003_analytics_and_pending_context`)
- **Workers Asíncronos:** Celery + Redis 7 con *fast-fail* (`0.5s`) y fallback automático en segundo plano (`asyncio` / `BackgroundTasks`) cuando Redis no está disponible
- **NLP Estructural:** spaCy (`es_core_news_md`) para cálculo de $LME$ y $RTL$, con analizador morfológico de respaldo sin dependencias externas
- **Razonamiento Clínico & RAG:** Google GenAI (`gemini-3.1-flash-lite-preview` -> `gemini-2.5-flash`) + embeddings de 768 dimensiones (`gemini-embedding-001`), respaldados por motor clínico determinista y vectorizador léxico-conceptual fonoaudiológico offline

---

## 2. Puesta en Marcha

### Opción A: Entorno Virtual Local

```bash
cd CRE
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Generar recursos multimedia (25 PNG + 29 MP3 en CRE/assets/)
python3 scripts/generate_stimulus_assets.py

# 2. Crear tablas / aplicar columnas nuevas y sembrar 28 átomos + cuenta demo
python3 -m src.cli.seed_db

# 3. Iniciar servidor FastAPI
uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload
```

Documentación interactiva OpenAPI disponible en `http://localhost:8000/docs`.

### Opción B: Docker Compose (solo plano backend)

```bash
cd CRE
docker compose up -d --build
docker compose logs -f cortex-service
```

---

## 3. Catálogo Completo de Endpoints REST (`/api/v1`)

| Categoría | Método | Endpoint | Descripción |
| :--- | :--- | :--- | :--- |
| **Infraestructura** | `GET` | `/health` | Estado de salud del servicio CRE |
| **Estáticos** | `GET` | `/assets/{type}/{file}` | Imágenes PNG y audios MP3 del diccionario de estímulos |
| **Estáticos** | `GET` | `/uploads/{patient_id}/{file}` | Audios clínicos subidos durante sesiones vocales |
| **Autenticación** | `POST` | `/api/v1/auth/register` | Registro de tutor (`Guardian`) y emisión de JWT |
| **Autenticación** | `POST` | `/api/v1/auth/login` | Inicio de sesión de tutor y emisión de JWT |
| **Autenticación** | `GET` | `/api/v1/auth/me` | Perfil del tutor autenticado |
| **Pacientes** | `GET` | `/api/v1/patients` | Lista de pacientes asociados al tutor autenticado |
| **Pacientes** | `POST` | `/api/v1/patients` | Creación de paciente con nivel inicial sugerido por edad |
| **Pacientes** | `PATCH` | `/api/v1/patients/{patient_id}` | Actualización de datos demográficos y edad cronológica |
| **Pacientes** | `GET` | `/api/v1/patients/{patient_id}/state` | Estado clínico longitudinal, `Lag_Tickets` y contexto pendiente |
| **Pacientes** | `POST` | `/api/v1/patients/{patient_id}/tutor-note` | Registro de etiquetas de contexto (`CANSADO`, `FIEBRE`, etc.) e hitos en casa (`milestones`) |
| **Pacientes** | `GET` | `/api/v1/patients/{patient_id}/dashboard` | Panel familiar: 7 métricas longitudinales, dosificación diaria AAP, alertas y reporte Markdown |
| **Pacientes** | `GET` | `/api/v1/patients/{patient_id}/memories` | Historial de memorias clínicas vectoriales RAG |
| **Pacientes** | `GET` | `/api/v1/patients/{patient_id}/report/latest` | Último reporte cualitativo en Markdown para tutores |
| **Diagnóstico** | `POST` | `/api/v1/diagnostic/start` | Pre-Test: compila receta diagnóstica no andamiada (protocolo Piso y Techo, tramos Brown/Bloom/Lahey) |
| **Diagnóstico** | `POST` | `/api/v1/diagnostic/evaluate` | Post-Test: delibera nivel efectivo inicial, discrepancia motora y persiste primera memoria RAG |
| **Sesiones** | `GET` | `/api/v1/sessions/recipe/{patient_id}` | Compila receta terapéutica (`REGULAR_LESSON` o `DIAGNOSTIC`) integrando SRS Leitner, `Lag_Tickets`, `is_milestone_probe` y tope diario AAP |
| **Sesiones** | `GET` | `/api/v1/sessions/{session_id}/evaluation` | Resultado estructurado de la deliberación clínica de una sesión |
| **Telemetría** | `POST` | `/api/v1/telemetry/submit` | Ingesta idempotente de `telemetry_log.json` (HTTP 202 Accepted) y despacho a Celery / fallback |
| **Telemetría** | `GET` | `/api/v1/telemetry/{session_id}/status` | Estado de procesamiento (`PENDING`, `PROCESSING`, `PROCESSED`, `FAILED`) |
| **Audio Clínico** | `POST` | `/api/v1/audio/upload` | Carga segura multipart de vocalizaciones infantiles (WAV/MP3/M4A/WEBM/OGG) |
| **Audio Clínico** | `POST` | `/api/v1/audio/evaluate` | Evaluación acústica y alineación fonética Levenshtein ($IPF$) para modo `HYBRID_BACKEND` |
| **Diccionario** | `GET` | `/api/v1/dictionary/atoms` | Consulta filtrada de los 28 átomos maestros por nivel (`1..5`), hardware (`T-S`, `V-M`, `T-A`), plantilla y categoría |

---

## 4. Reglas Clínicas Implementadas

- **7 Métricas Clínicas:** $IPF$ (Índice de Precisión Fonética), $ICR$ (Índice de Comprensión Receptiva), $TRA$ (Tiempo de Respuesta Acústico/Táctil), $LME$ (Longitud Media de Enunciado), $RTL$ (Relación Tipo-Lema), $ICG$ (Índice de Complejidad Gramatical) e $IAC$ (Índice de Adecuación Contextual).
- **Dosificación Diaria AAP:** Niveles 1–2 limitados a `900 s` (15 min/día) y Niveles 3–5 a `1500 s` (25 min/día); si el paciente agota su cuota diaria, el compilador retorna HTTP `429` con mensaje pediátrico amigable.
- **Guardrails de Nivel e Inercia Clínica:**
  - **Promoción:** requiere desempeño sobresaliente sostenido ($IPF \ge 85\%$ e $ICR \ge 90\%$ con alcance histórico 2/3).
  - **Discrepancia Motora:** si la comprensión es alta ($ICR \ge 85\%$) pero la articulación es baja ($IPF < 60\%$), evita frenar el avance cognitivo y emite `Lag_Tickets` sobre los fonemas rezagados.
  - **Inercia Clínica:** etiquetas adversas del tutor (`FIEBRE`, `CANSADO`, `FALTA_SUENO`, `DESMOTIVADO`, `MEDICADO`, `MALESTAR`) bloquean cualquier regresión de nivel en esa sesión.
  - **Sondeo de Hitos (`is_milestone_probe`):** hitos espontáneos reportados en casa insertan un estímulo de validación del nivel superior (`current_level + 1`) en la siguiente receta.

---

## 5. Verificación y Pruebas

```bash
# Suite completa de 94 tests unitarios y de integración
PYTHONPATH=. .venv/bin/pytest tests -v

# Script integral End-to-End de validación de todos los flujos clínicos
PYTHONPATH=. .venv/bin/python3 scripts/verify_full_system.py
```
