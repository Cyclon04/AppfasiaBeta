from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.security import (
    get_current_guardian,
    verify_patient_access,
    verify_patient_ownership,
)
from src.db.session import get_db
from src.models.clinical_evaluation import ClinicalEvaluationRecord
from src.models.guardian import Guardian
from src.models.patient_state import PatientState
from src.repositories.clinical_memory_repository import ClinicalMemoryRepository
from src.repositories.patient_state_repository import PatientStateRepository
from src.repositories.session_analytics_repository import SessionAnalyticsRepository
from src.repositories.telemetry_repository import TelemetryRepository
from src.schemas.dashboard import DashboardResponse, MetricsPoint
from src.schemas.patient_state import (
    PatientCreateRequest,
    PatientInitRequest,
    PatientProfileResponse,
    PatientStateResponse,
    PatientUpdateRequest,
    TutorContextNoteRequest,
)
from src.services.recipe_compiler import SessionRecipeCompiler

router = APIRouter(prefix="/patients", tags=["Patients"])

LEVEL_TITLES = {
    1: "Descubrimiento Linguistico (0-2 anos)",
    2: "Estructuracion Telegrafica y Expansion (2-4 anos)",
    3: "Consolidacion Sintactica y Fonologica (4-6 anos)",
    4: "Competencia Metalinguistica Inicial (6-8 anos)",
    5: "Razonamiento Pragmatico y Abstracto (8-11 anos)",
}


def _build_initial_parent_report(patient: Optional[PatientState], fallback_id: str) -> str:
    if isinstance(patient, PatientState):
        parts = [patient.first_name, patient.last_name]
        display_name = " ".join([p for p in parts if p]) or patient.patient_id
        pid = patient.patient_id
        level = patient.current_level
        notes = patient.diagnosis_notes or "Evaluacion inicial en curso."
    else:
        display_name = fallback_id
        pid = fallback_id
        level = 2
        notes = "Perfil inicial listo para comenzar sesiones terapeuticas."

    level_desc = LEVEL_TITLES.get(level, LEVEL_TITLES[2])
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    return f"""# Reporte de Progreso Fonoaudiologico

**Paciente:** {display_name} ({pid})  
**Fecha:** {today_str}  
**Nivel Asignado:** Nivel {level} ({level_desc})

---

### Estado Clinico Inicial

El perfil terapeutico de {display_name} se encuentra activo en el **Nivel {level}**. Aun no se registran sesiones evaluadas por el motor deliberativo; al finalizar la primera sesion o prueba diagnostica, este panel mostrara las 7 metricas fonoaudiologicas longitudinales y el analisis individualizado.

**Observaciones registradas:** {notes}

### Recomendaciones para el Hogar

1. Iniciar la sesion en un espacio tranquilo, bien iluminado y sin ruido de fondo (television o musica apagada).
2. Acompanar con actitud ludica sin responder por el menor, permitiendo que explore su propio ritmo comunicativo.
"""


@router.post(
    "/",
    response_model=PatientProfileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new Patient profile associated with current Guardian",
    description="Registers an infant/child under the authenticated guardian with demographic and baseline clinical data.",
)
async def create_patient_profile(
    payload: PatientCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_guardian: Guardian = Depends(get_current_guardian),
) -> PatientProfileResponse:
    repo = PatientStateRepository(db)
    patient_id = f"PAT_{uuid.uuid4().hex[:8].upper()}"

    patient = await repo.create_patient(
        patient_id=patient_id,
        first_name=payload.first_name.strip(),
        last_name=payload.last_name.strip(),
        guardian_id=current_guardian.guardian_id,
        birth_date=payload.birth_date,
        diagnosis_notes=payload.diagnosis_notes.strip() if payload.diagnosis_notes else None,
        current_level=payload.initial_level,
        avatar_id=payload.avatar_id,
    )
    return PatientProfileResponse.model_validate(patient)


@router.get(
    "/",
    response_model=List[PatientProfileResponse],
    summary="List all patients managed by current Guardian",
    description="Returns all active children profiles associated with the logged in parent/guardian account.",
)
async def list_guardian_patients(
    db: AsyncSession = Depends(get_db),
    current_guardian: Guardian = Depends(get_current_guardian),
) -> List[PatientProfileResponse]:
    repo = PatientStateRepository(db)
    patients = await repo.list_by_guardian(current_guardian.guardian_id)
    return [PatientProfileResponse.model_validate(p) for p in patients]


@router.get(
    "/{patient_id}",
    response_model=PatientProfileResponse,
    summary="Get full demographic and clinical profile of patient",
)
async def get_patient_profile(
    patient_id: str,
    db: AsyncSession = Depends(get_db),
    current_guardian: Guardian = Depends(get_current_guardian),
) -> PatientProfileResponse:
    patient = await verify_patient_access(patient_id, db, current_guardian)
    return PatientProfileResponse.model_validate(patient)


@router.put(
    "/{patient_id}",
    response_model=PatientProfileResponse,
    summary="Update patient demographic details or clinical notes",
)
async def update_patient_profile(
    patient_id: str,
    payload: PatientUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_guardian: Guardian = Depends(get_current_guardian),
) -> PatientProfileResponse:
    repo = PatientStateRepository(db)
    await verify_patient_access(patient_id, db, current_guardian)

    clear_birth_date = "birth_date" in payload.model_fields_set and payload.birth_date is None
    clear_notes = (
        "diagnosis_notes" in payload.model_fields_set
        and (payload.diagnosis_notes is None or payload.diagnosis_notes.strip() == "")
    )
    updated = await repo.update_patient(
        patient_id=patient_id,
        first_name=payload.first_name.strip() if payload.first_name else None,
        last_name=payload.last_name.strip() if payload.last_name else None,
        birth_date=payload.birth_date,
        diagnosis_notes=payload.diagnosis_notes.strip() if payload.diagnosis_notes else None,
        avatar_id=payload.avatar_id,
        is_active=payload.is_active,
        clear_birth_date=clear_birth_date,
        clear_diagnosis_notes=clear_notes,
    )
    return PatientProfileResponse.model_validate(updated)


@router.post(
    "/{patient_id}/tutor-note",
    summary="Record daily context tag, milestone probe, or observation note from tutor",
    description=(
        "Persists exogenous context tags (e.g. CANSANCIO, FIEBRE_LEVE) for Clinical Inertia "
        "and parent-reported milestones (Milestone Probes) to be injected in the next session recipe."
    ),
)
async def submit_tutor_note(
    patient_id: str,
    payload: TutorContextNoteRequest,
    db: AsyncSession = Depends(get_db),
    current_guardian: Guardian = Depends(get_current_guardian),
):
    repo = PatientStateRepository(db)
    patient = await repo.get_by_id(patient_id)
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient {patient_id} not found",
        )
    verify_patient_ownership(patient, current_guardian)

    await repo.append_pending_context(
        patient_id=patient_id,
        tags=payload.tags,
        milestones=payload.milestones,
    )

    if payload.note and payload.note.strip():
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
        formatted_entry = f"[{timestamp}] Nota: {payload.note.strip()}"
        current_notes = patient.diagnosis_notes or ""
        new_notes = f"{current_notes}\n{formatted_entry}".strip()
        await repo.update_patient(patient_id=patient_id, diagnosis_notes=new_notes)

    return {
        "status": "success",
        "patient_id": patient_id,
        "recorded_tags": payload.tags,
        "recorded_milestones": payload.milestones,
        "message": "Context tags and milestones recorded for next session compilation and deliberation",
    }


@router.get(
    "/{patient_id}/dashboard",
    response_model=DashboardResponse,
    summary="Consolidated Dashboard for Parents and Clinicians",
    description=(
        "Returns patient clinical state, longitudinal time-series metrics trends for graphs, "
        "active lag tickets, consecutive deficit warnings, AAP daily dosage status, and latest parent report."
    ),
)
async def get_patient_dashboard(
    patient_id: str,
    db: AsyncSession = Depends(get_db),
    current_guardian: Guardian = Depends(get_current_guardian),
) -> DashboardResponse:
    repo = PatientStateRepository(db)
    patient = await repo.get_by_id(patient_id)
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient {patient_id} not found",
        )
    verify_patient_ownership(patient, current_guardian)

    # 1. Fetch longitudinal analytics history (most recent 30 in chronological order) & exact totals
    analytics_repo = SessionAnalyticsRepository(db)
    history_records = await analytics_repo.get_patient_history(patient_id, limit=30)
    metrics_history = [MetricsPoint.model_validate(r) for r in history_records]
    total_sessions = await analytics_repo.count_patient_sessions(patient_id)
    streak_days = await analytics_repo.calculate_streak_days(patient_id)

    # 2. Daily AAP dosage usage
    daily_limit = SessionRecipeCompiler.DOSAGE_DURATIONS.get(patient.current_level, 720)
    daily_used = await TelemetryRepository(db).get_daily_accumulated_seconds(patient_id)
    daily_remaining = max(0, daily_limit - daily_used)

    # 3. Fetch latest evaluation report or personalized initial report
    stmt = (
        select(ClinicalEvaluationRecord)
        .where(ClinicalEvaluationRecord.patient_id == patient_id)
        .order_by(ClinicalEvaluationRecord.created_at.desc())
        .limit(1)
    )
    result = await db.execute(stmt)
    latest_eval = result.scalars().first()

    if latest_eval and "parent_report_markdown" in latest_eval.evaluation_output:
        report_markdown = latest_eval.evaluation_output["parent_report_markdown"]
    else:
        report_markdown = _build_initial_parent_report(patient, patient_id)

    # 4. Clinical Alerts
    alerts: List[str] = []
    if patient.consecutive_deficitary_count >= 2:
        alerts.append(
            "Alerta: Se registraron 2 sesiones consecutivas con rendimiento deficitario. Proxima sesion bajo observacion clinica."
        )
    if patient.active_lag_tickets:
        alerts.append(
            f"Refuerzo activo: Se han inyectado micro-ejercicios remediales para fonemas/conceptos: {patient.active_lag_tickets}"
        )
    if daily_remaining == 0:
        alerts.append(
            "Dosificacion AAP completada por hoy. Se recomienda descanso auditivo y visual hasta manana."
        )

    # 5. Actionable Home Recommendations
    level_recs = {
        1: [
            "Jugar a imitar sonidos de animales exagerando la articulacion de labios.",
            "Cantar canciones cortas con gestos corporales y contacto visual.",
        ],
        2: [
            "Estimular frases de 2 a 3 palabras pidiendole que nombre objetos deseados.",
            "Jugar a Simon Dice con ordenes sencillas de dos pasos.",
        ],
        3: [
            "Contar cuentos cortos y pedirle que describa que sucedio al final.",
            "Reforzar el uso correcto de plurales y pronombres en juegos cotidianos.",
        ],
        4: [
            "Jugar a las rimas y a identificar con que sonido empiezan las palabras.",
            "Darle instrucciones de 3 pasos relacionadas con tareas del hogar.",
        ],
        5: [
            "Plantearle adivinanzas y preguntas de causa-efecto ('¿Por que crees que...?').",
            "Debatir sobre sus personajes favoritos fomentando la argumentacion.",
        ],
    }
    recommendations = level_recs.get(patient.current_level, level_recs[2])

    return DashboardResponse(
        patient_profile=PatientProfileResponse.model_validate(patient),
        total_sessions_completed=max(total_sessions, len(metrics_history)),
        streak_days=streak_days,
        consecutive_deficitary_count=patient.consecutive_deficitary_count,
        active_lag_tickets=[str(t) for t in (patient.active_lag_tickets or [])],
        pending_context_tags=[str(t) for t in (patient.pending_context_tags or [])],
        pending_milestones=[str(m) for m in (patient.pending_milestones or [])],
        daily_dosage_limit_sec=daily_limit,
        daily_dosage_used_sec=daily_used,
        daily_dosage_remaining_sec=daily_remaining,
        metrics_history=metrics_history,
        latest_report_markdown=report_markdown,
        clinical_alerts=alerts,
        home_recommendations=recommendations,
    )


# Backwards compatibility endpoints
@router.post(
    "/init",
    response_model=PatientStateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Initialize or register a new patient state in PostgreSQL (Legacy)",
)
async def initialize_patient(
    payload: PatientInitRequest,
    db: AsyncSession = Depends(get_db),
    current_guardian: Guardian = Depends(get_current_guardian),
) -> PatientStateResponse:
    repo = PatientStateRepository(db)
    existing = await repo.get_by_id(payload.patient_id)
    if existing:
        verify_patient_ownership(existing, current_guardian)
        return PatientStateResponse.model_validate(existing)
    patient = await repo.create_or_init(
        patient_id=payload.patient_id,
        current_level=payload.initial_level,
        guardian_id=current_guardian.guardian_id,
    )
    return PatientStateResponse.model_validate(patient)


@router.get(
    "/{patient_id}/state",
    response_model=PatientStateResponse,
    summary="Get longitudinal clinical state of patient (Legacy)",
)
async def get_patient_state(
    patient_id: str,
    db: AsyncSession = Depends(get_db),
    current_guardian: Guardian = Depends(get_current_guardian),
) -> PatientStateResponse:
    patient = await verify_patient_access(patient_id, db, current_guardian)
    return PatientStateResponse.model_validate(patient)


@router.get(
    "/{patient_id}/memories",
    summary="Get recent longitudinal RAG clinical memories for the patient",
)
async def get_patient_memories(
    patient_id: str,
    limit: int = Query(default=5, ge=1, le=20),
    db: AsyncSession = Depends(get_db),
    current_guardian: Guardian = Depends(get_current_guardian),
) -> List[Dict[str, Any]]:
    await verify_patient_access(patient_id, db, current_guardian)
    repo = ClinicalMemoryRepository(db)
    memories = await repo.get_recent_memories(patient_id=patient_id, limit=limit)
    return [
        {
            "memory_id": m.memory_id,
            "session_id": m.session_id,
            "rag_summary": m.rag_summary,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        }
        for m in memories
    ]


@router.get(
    "/{patient_id}/report/latest",
    summary="Obtain latest parental report in Markdown format",
)
async def get_latest_parent_report(
    patient_id: str,
    db: AsyncSession = Depends(get_db),
    current_guardian: Guardian = Depends(get_current_guardian),
):
    patient = await verify_patient_access(patient_id, db, current_guardian)
    stmt = (
        select(ClinicalEvaluationRecord)
        .where(ClinicalEvaluationRecord.patient_id == patient_id)
        .order_by(ClinicalEvaluationRecord.created_at.desc())
        .limit(1)
    )
    result = await db.execute(stmt)
    latest_eval = result.scalars().first()

    if latest_eval and "parent_report_markdown" in latest_eval.evaluation_output:
        report_content = latest_eval.evaluation_output["parent_report_markdown"]
    else:
        report_content = _build_initial_parent_report(patient, patient_id)

    return {
        "patient_id": patient_id,
        "report_markdown": report_content,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
