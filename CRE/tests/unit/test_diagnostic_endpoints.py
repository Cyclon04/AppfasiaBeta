from unittest.mock import AsyncMock, MagicMock
import pytest
from httpx import AsyncClient
from src.db.session import get_db
from src.main import app
from src.models.telemetry_log import TelemetryLogRecord


@pytest.fixture
def mock_db_session():
    session = AsyncMock()
    session.add = MagicMock()
    session.add_all = MagicMock()
    session.flush = AsyncMock()
    session.commit = AsyncMock()
    session.get.return_value = None

    mock_scalars = MagicMock()
    mock_scalars.all.return_value = []
    mock_scalars.first.return_value = None
    mock_result = MagicMock()
    mock_result.scalars.return_value = mock_scalars
    session.execute.return_value = mock_result

    app.dependency_overrides[get_db] = lambda: session
    yield session
    app.dependency_overrides.pop(get_db, None)


@pytest.mark.asyncio
async def test_start_diagnostic_endpoint(client: AsyncClient, mock_db_session):
    mock_db_session.get.return_value = PatientState(
        patient_id="PAT_DIAG_EP",
        guardian_id="GUARDIAN_AUDIT_01",
        current_level=2,
        consecutive_deficitary_count=0,
        active_lag_tickets=[],
    )
    payload = {
        "patient_id": "PAT_DIAG_EP",
        "age_years": 4.8,
    }
    response = await client.post("/api/v1/diagnostic/start", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["patient_id"] == "PAT_DIAG_EP"
    assert data["mode"] == "DIAGNOSTIC"
    assert data["assigned_level"] == 3
    assert data["max_duration_sec"] == 600
    assert "diagnostic_rules" in data
    assert data["diagnostic_rules"]["max_interactions"] == 15
    assert len(data["activities"]) >= 1


from src.models.patient_state import PatientState


@pytest.mark.asyncio
async def test_evaluate_diagnostic_endpoint_success(client: AsyncClient, mock_db_session):
    raw_log = {
        "session_id": "SES_DIAG_EP_01",
        "patient_id": "PAT_DIAG_EP",
        "ambient_snr_avg_dbfs": -30.0,
        "events": [
            {
                "activity_id": "ACT_01",
                "hardware_used": "V-M",
                "attempt": 1,
                "status": "VALID_RESPONSE",
                "tra_sec": 1.1,
                "ipf_score": 90.0,
                "raw_transcription_utterance": "casa",
            },
            {
                "activity_id": "ACT_02",
                "hardware_used": "T-S",
                "attempt": 1,
                "status": "VALID_RESPONSE",
                "tra_sec": 0.95,
                "is_correct": True,
            },
        ],
    }
    record = TelemetryLogRecord(
        session_id="SES_DIAG_EP_01",
        patient_id="PAT_DIAG_EP",
        raw_log=raw_log,
        status="RECEIVED",
    )

    def mock_get(model, id_val):
        if model == TelemetryLogRecord:
            return record
        if model == PatientState:
            return PatientState(
                patient_id="PAT_DIAG_EP",
                guardian_id="GUARDIAN_AUDIT_01",
                current_level=2,
                consecutive_deficitary_count=0,
                active_lag_tickets=[],
            )
        return None

    mock_db_session.get.side_effect = mock_get

    response = await client.post("/api/v1/diagnostic/evaluate/SES_DIAG_EP_01")
    assert response.status_code == 200
    data = response.json()
    assert data["session_id"] == "SES_DIAG_EP_01"
    assert data["patient_id"] == "PAT_DIAG_EP"
    assert "clinical_evaluation" in data
    assert "parent_report_markdown" in data


@pytest.mark.asyncio
async def test_evaluate_diagnostic_endpoint_not_found(client: AsyncClient, mock_db_session):
    mock_db_session.get.return_value = None

    response = await client.post("/api/v1/diagnostic/evaluate/SES_UNKNOWN")
    assert response.status_code == 404
    data = response.json()
    assert "not found" in data["detail"].lower()
