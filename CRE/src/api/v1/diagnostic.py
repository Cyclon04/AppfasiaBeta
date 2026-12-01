from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.security import get_current_guardian, verify_patient_access
from src.db.session import get_db
from src.models.guardian import Guardian
from src.repositories.telemetry_repository import TelemetryRepository
from src.schemas.clinical_evaluation import ClinicalEvaluationOutputSchema
from src.schemas.diagnostic import DiagnosticStartRequest
from src.schemas.session_recipe import SessionRecipeSchema
from src.services.diagnostic_service import DiagnosticService

router = APIRouter(prefix="/diagnostic", tags=["Diagnostic"])


@router.post(
    "/start",
    response_model=SessionRecipeSchema,
    status_code=status.HTTP_201_CREATED,
    summary="Initialize diagnostic evaluation flow (Basal and Ceiling Pre-Test)",
    description=(
        "Calculates initial baseline level from chronological age minus 0.5 years mapped to "
        "Brown / Bloom & Lahey 2-year developmental brackets (Levels 1-5) and compiles up to 15 un-scaffolded activities."
    ),
)
async def start_diagnostic_session(
    payload: DiagnosticStartRequest,
    db: AsyncSession = Depends(get_db),
    current_guardian: Guardian = Depends(get_current_guardian),
) -> SessionRecipeSchema:
    patient = await verify_patient_access(payload.patient_id, db, current_guardian)
    service = DiagnosticService(db)
    return await service.start_diagnostic(
        patient_id=payload.patient_id,
        age_years=payload.age_years,
        diagnosis_notes=payload.diagnosis_notes or patient.diagnosis_notes,
    )


@router.post(
    "/evaluate/{session_id}",
    response_model=ClinicalEvaluationOutputSchema,
    summary="Evaluate diagnostic telemetry log (Basal and Ceiling Post-Test)",
    description=(
        "Analyzes diagnostic telemetry, resolves receptive vs expressive discrepancies, "
        "assigns real base level to patient and generates initial RAG clinical memory."
    ),
)
async def evaluate_diagnostic_session(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    current_guardian: Guardian = Depends(get_current_guardian),
) -> ClinicalEvaluationOutputSchema:
    telemetry_record = await TelemetryRepository(db).get_by_session_id(session_id)
    if not telemetry_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Telemetry log for session {session_id} not found",
        )
    await verify_patient_access(telemetry_record.patient_id, db, current_guardian)

    service = DiagnosticService(db)
    try:
        return await service.evaluate_diagnostic_session(session_id)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
