from datetime import datetime, timezone
from unittest.mock import MagicMock
import pytest
from httpx import AsyncClient
from src.models.clinical_evaluation import ClinicalEvaluationRecord
from src.models.clinical_memory import PatientClinicalMemory
from src.models.patient_state import PatientState


@pytest.mark.asyncio
async def test_get_session_evaluation_found(client: AsyncClient, mock_db_session):
    mock_db_session.get.return_value = PatientState(
        patient_id="PAT_001",
        guardian_id="GUARDIAN_AUDIT_01",
        current_level=2,
    )
    eval_payload = {
        "session_id": "SES_TEST_EVAL",
        "patient_id": "PAT_001",
        "computed_metrics": {
            "lme": 2.5,
            "rtl": 0.8,
            "icg": 85.0,
            "iac": 90.0,
        },
        "clinical_evaluation": {
            "level_change": "MAINTAIN",
            "assigned_level_effective": 2,
            "consecutive_deficitary_sessions": 0,
            "lag_tickets_emitted": False,
            "target_lag_phonemes": [],
        },
        "parent_report_markdown": "# Reporte Mateo",
        "rag_summary_text": "Resumen sesion",
    }

    mock_record = ClinicalEvaluationRecord(
        session_id="SES_TEST_EVAL",
        patient_id="PAT_001",
        evaluation_output=eval_payload,
        created_at=datetime.now(timezone.utc),
    )

    mock_scalars = MagicMock()
    mock_scalars.first.return_value = mock_record
    mock_result = MagicMock()
    mock_result.scalars.return_value = mock_scalars
    mock_db_session.execute.return_value = mock_result

    response = await client.get("/api/v1/sessions/SES_TEST_EVAL/evaluation")
    assert response.status_code == 200
    data = response.json()
    assert data["session_id"] == "SES_TEST_EVAL"
    assert data["computed_metrics"]["lme"] == 2.5
    assert data["clinical_evaluation"]["level_change"] == "MAINTAIN"


@pytest.mark.asyncio
async def test_get_session_evaluation_not_found(client: AsyncClient, mock_db_session):
    mock_scalars = MagicMock()
    mock_scalars.first.return_value = None
    mock_result = MagicMock()
    mock_result.scalars.return_value = mock_scalars
    mock_db_session.execute.return_value = mock_result

    response = await client.get("/api/v1/sessions/SES_NON_EXISTENT/evaluation")
    assert response.status_code == 404
    data = response.json()
    assert "not found" in data["detail"].lower()


@pytest.mark.asyncio
async def test_get_patient_memories(client: AsyncClient, mock_db_session):
    mock_db_session.get.return_value = PatientState(
        patient_id="PAT_001",
        guardian_id="GUARDIAN_AUDIT_01",
        current_level=2,
    )
    mock_memory = PatientClinicalMemory(
        memory_id=1,
        patient_id="PAT_001",
        session_id="SES_001",
        rag_summary="Sesion superada con exito",
        embedding=[0.1] * 768,
        created_at=datetime.now(timezone.utc),
    )

    mock_scalars = MagicMock()
    mock_scalars.all.return_value = [mock_memory]
    mock_result = MagicMock()
    mock_result.scalars.return_value = mock_scalars
    mock_db_session.execute.return_value = mock_result

    response = await client.get("/api/v1/patients/PAT_001/memories")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["session_id"] == "SES_001"
    assert "Sesion superada" in data[0]["rag_summary"]
