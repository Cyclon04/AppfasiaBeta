# AppFasia Beta — Plataforma Inteligente de Apoyo Fonoaudiológico

AppFasia es una plataforma clínica pediátrica para la estimulación temprana y rehabilitación del lenguaje en infantes con trastornos fonoaudiológicos (TDL/disfasia, dislalia, afasia infantil), diseñada bajo una **Arquitectura Desacoplada en Dos Planos de Cómputo**:

1. **Plano de Ejecución (Frontend / Edge): IRE (`pulse-client`)**
   - Aplicación multiplataforma en **React Native / Expo** (Web, iOS, Android).
   - Máquina de Estados Finitos (**FSM**) determinista de latencia cero con soporte **Offline-First** (caché local de recetas, borradores incrementales ante cierre inesperado y cola persistente Outbox de telemetría y notas de tutor).
   - Plantillas clínicas interactivas (`El_Identificador`, `El_Nombrador`, `El_Constructor` con Drag & Drop real + alternativa táctil) y 3 minijuegos de rescate emocional (`Cazador_Burbujas_Foneticas`, `Rescate_Avatar`, `Memorama_Auditivo`).
   - Evaluación acústica modular (`DETERMINISTIC_MOCK`, `ON_DEVICE_ONNX` con G2P en español y alineación posicional Levenshtein, y `HYBRID_BACKEND` vía `/api/v1/audio/evaluate`), medición de ruido ambiental **VAD/SNR** (umbral `-25 dBFS`), bucle clínico vocal de 3 intentos con conmutación a modalidad táctil (`MODALITY_FALLBACK_TS`) y reducción dinámica de distractores (TRI).
   - **Dosificación Diaria Saludable AAP** (15 min/día para Niveles 1–2; 25 min/día para Niveles 3–5) y **Control Parental (Parental Gate)** con operaciones aritméticas escritas en palabras protegiendo todas las rutas de adultos.

2. **Plano de Control (Backend / Cloud): CRE (`cortex-service`)**
   - API REST asíncrona en **FastAPI** (Python 3.12+) con autenticación JWT y validación estricta de propiedad Tutor-Paciente (`Guardian` -> `PatientState`).
   - Persistencia relacional, JSONB y vectorial en **PostgreSQL 17 + `pgvector`** (con soporte de pruebas/desarrollo en SQLite asíncrono).
   - Procesamiento asíncrono con **Celery + Redis 7** y degradación elegante (*fast-fail* y ejecución en segundo plano local cuando el broker no está disponible).
   - Motor de NLP morfosintáctico con **spaCy** (`es_core_news_md`) para cálculo de $LME$ (Longitud Media de Enunciado) y $RTL$ (Riqueza Léxica Type-Token Ratio), junto a las métricas $IPF$, $ICR$, $TRA$, $ICG$ e $IAC$.
   - Razonamiento clínico deliberativo con **Google Gemini** (cadena de failover multi-modelo + *guardrails* deterministas de seguridad clínica: promoción 2/3, regresión 3/3 con inercia clínica por contexto familiar, discrepancia motora con emisión de `Lag_Tickets` y sondeo de hitos reportados en casa `is_milestone_probe`).
   - Sistema de Repetición Espaciada (**SRS Leitner**: 24 h, 72 h, 7 d, 21 d) y Algoritmo Diagnóstico Adaptativo de **Piso y Techo** (*Basal & Ceiling*).

---

## Estructura del Repositorio

```text
Appfasia/
├── Afasia-frontend/        # Plano de Ejecución: IRE (pulse-client Expo / React Native)
│   ├── src/                # Pantallas, actividades, FSM, audio/VAD/ASR, contextos y sync
│   ├── scripts/            # Suite automatizada de verificación del motor IRE (18 tests)
│   ├── Dockerfile          # Contenedor multi-stage Node 20 (Expo Web) + Nginx
│   ├── nginx.conf          # Servidor Nginx para SPA + proxy reverso /api, /assets, /uploads
│   └── .env.example        # Plantilla de variables públicas del cliente Expo
├── CRE/                    # Plano de Control: cortex-service (FastAPI + Celery)
│   ├── src/                # Modelos ORM, esquemas Pydantic, servicios clínicos, workers y API v1
│   ├── assets/             # Estímulos fonoaudiológicos (25 PNG + 29 MP3 servidos en /assets)
│   ├── migrations/         # Migraciones Alembic 0001..0003 (PostgreSQL + pgvector)
│   ├── scripts/            # seed_data.sql (28 átomos), generador de estímulos y verificador E2E
│   ├── tests/              # Suite pytest unitaria y de integración (94 tests)
│   ├── Dockerfile          # Contenedor Python 3.12 + spaCy + migración/semilla automática
│   └── .env.example        # Plantilla de variables del servicio CRE
├── docs/                   # Especificaciones clínicas y técnicas (Handoff + Propuesta IRE)
├── docker-compose.yml      # Orquestador maestro de los 5 servicios (Postgres, Redis, CRE, Worker, Web)
├── start_docker.sh         # Script de arranque automático compatible con Podman y Docker
├── stop_docker.sh          # Script de parada limpia de contenedores
└── .env.example            # Plantilla global de variables de entorno
```

---

## 1. Configuración de Variables de Entorno

Copia `.env.example` a `.env` en la raíz del proyecto (y opcionalmente en `CRE/.env` o `Afasia-frontend/.env` para ejecución local sin contenedores):

```bash
cp .env.example .env
```

| Variable | Descripción | Valor por Defecto |
| :--- | :--- | :--- |
| `ENVIRONMENT` | Entorno de ejecución (`development`, `staging`, `production`) | `development` |
| `DEBUG` | Modo de depuración detallado de FastAPI | `true` |
| `POSTGRES_USER` | Usuario de PostgreSQL | `appfasia_user` |
| `POSTGRES_PASSWORD` | Contraseña de PostgreSQL | `appfasia_password` |
| `POSTGRES_DB` | Base de datos relacional/vectorial | `appfasia_cre` |
| `POSTGRES_PORT` | Puerto expuesto de PostgreSQL en el host | `5434` |
| `REDIS_PORT` | Puerto expuesto del broker Redis en el host | `6379` |
| `SECRET_KEY` | Clave secreta para firma JWT (obligatoria y segura en `production`) | `dev-secret-key-change-in-production-appfasia-cre` |
| `BACKEND_PORT` | Puerto HTTP del API REST CRE | `8000` |
| `GEMINI_API_KEY` | Clave API de Google AI Studio para Gemini (opcional; activa fallback determinista si está vacía) | `tu-gemini-api-key-aqui` |
| `GEMINI_FLASH_LITE_MODEL` | Modelo primario rápido para deliberación clínica | `gemini-3.1-flash-lite-preview` |
| `GEMINI_FLASH_MODEL` | Modelo secundario de respaldo clínico | `gemini-2.5-flash` |
| `GEMINI_EMBEDDING_MODEL` | Modelo de embeddings clínicos de 768 dimensiones | `gemini-embedding-001` |
| `FRONTEND_PORT` | Puerto HTTP de la aplicación web IRE | `8081` |
| `EXPO_PUBLIC_API_URL` | URL base del backend consumida por el cliente IRE | `http://localhost:8000` |
| `EXPO_PUBLIC_ASR_MODE` | Estrategia ASR del cliente (`HYBRID_BACKEND`, `ON_DEVICE_ONNX`, `DETERMINISTIC_MOCK`) | `HYBRID_BACKEND` |

---

## 2. Despliegue con Docker o Podman Compose (Recomendado)

El proyecto soporta tanto **Docker Compose** como **Podman Compose** (rootless). Al iniciar, el contenedor `cortex-service` aplica automáticamente `alembic upgrade head`, siembra los 28 átomos maestros (`python -m src.cli.seed_db`) y sirve los recursos multimedia estáticos.

### Iniciar los 5 servicios (PostgreSQL + pgvector, Redis, CRE API, Celery Worker y Frontend Web):

```bash
./start_docker.sh
```

O manualmente:

```bash
docker compose up -d --build
# o con Podman:
podman compose up -d --build
```

### Puntos de Acceso:
- **Frontend IRE (`pulse-client`):** http://localhost:8081
- **Backend CRE (`cortex-service`):** http://localhost:8000
- **Documentación OpenAPI / Swagger:** http://localhost:8000/docs
- **PostgreSQL 17 + `pgvector`:** `localhost:5434` (interno `5432`)
- **Redis 7:** `localhost:6379`

### Detener los servicios:

```bash
./stop_docker.sh
```

---

## 3. Ejecución Local Sin Contenedores (Modo Bare-Metal)

### Paso 1: Preparar e iniciar Backend CRE (`cortex-service`)

```bash
cd CRE
source .venv/bin/activate

# (Opcional) Regenerar activos visuales PNG y acústicos MP3 deterministas
python3 scripts/generate_stimulus_assets.py

# Inicializar esquema y sembrar los 28 átomos fonoaudiológicos + usuario demo
python3 -m src.cli.seed_db

# Iniciar API FastAPI
uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload
```

*(Opcional — si tienes Redis activo localmente, puedes levantar también el worker dedicado de Celery en otra terminal)*:

```bash
cd CRE
source .venv/bin/activate
celery -A src.workers.celery_app worker --loglevel=info
```

> **Cuenta Demo Sembrada:** `tutor.demo@appfasia.org` / `Password123!`

### Paso 2: Iniciar Frontend IRE (`pulse-client`)

```bash
cd Afasia-frontend
npx expo start --web --port 8081
```

---

## 4. Verificación y Pruebas Automatizadas

### Backend CRE — Suite Unitaria y de Integración (`94` pruebas):

```bash
cd CRE
PYTHONPATH=. .venv/bin/pytest tests -v
```

### Backend CRE — Verificación Integral End-to-End de Contratos API:

```bash
cd CRE
PYTHONPATH=. .venv/bin/python3 scripts/verify_full_system.py
```

### Frontend IRE — Verificación Estática TypeScript y Suite del Motor Clínico (`18` pruebas):

```bash
cd Afasia-frontend
npx tsc -p tsconfig.json --noEmit
npm run test:ire
```
