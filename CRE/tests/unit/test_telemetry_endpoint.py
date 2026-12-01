import json
from unittest.mock import MagicMock, patch
import pytest
from httpx import AsyncClient
from src.core.config import settings
from src.models.patient_state import PatientState
from src.models.telemetry_log import TelemetryLogRecord


@pytest.mark.asyncio
async def test_submit_telemetry_persists_and_dispatches(client: AsyncClient, mock_db_session):
    def mock_get(model, id_val):
        if model == PatientState:
            return PatientState(
                patient_id="PAT_001",
                guardian_id="GUARDIAN_AUDIT_01",
                current_level=2,
            )
        return None

    mock_db_session.get.side_effect = mock_get
    payload = {
        "session_id": "SES_20261016_P001",
        "patient_id": "PAT_001",
        "start_time_unix": 1729094400,
        "end_time_unix": 1729095120,
        "termination_reason": "COMPLETED_NORMALLY",
        "ambient_snr_avg_dbfs": -34.2,
        "events": [
            {
                "activity_id": "ACT_01",
                "hardware_used": "T-S",
                "attempt": 1,
                "status": "VALID_RESPONSE",
                "tra_sec": 1.25,
                "is_correct": True,
                "selected_option_id": "OPT_1",
            }
        ],
        "minigames_triggered": 0,
    }

    with patch("src.workers.tasks.process_telemetry_task.delay") as mock_delay:
        response = await client.post("/api/v1/telemetry/submit", json=payload)
        assert response.status_code == 202
        data = response.json()
        assert data["status"] == "RECEIVED"
        assert data["session_id"] == payload["session_id"]
        assert "message" in data

        # Verify DB save was triggered
        mock_db_session.add.assert_called_once()
        # Verify Celery delay task was invoked
        mock_delay.assert_called_once_with(session_id=payload["session_id"])


@pytest.mark.asyncio
async def test_get_telemetry_status_found(client: AsyncClient, mock_db_session):
    mock_record = TelemetryLogRecord(
        session_id="SES_20261016_P001",
        patient_id="PAT_001",
        raw_log={},
        status="PROCESSED",
    )
    def mock_get_status(model, id_val):
        if model == TelemetryLogRecord:
            return mock_record
        if model == PatientState:
            return PatientState(
                patient_id="PAT_001",
                guardian_id="GUARDIAN_AUDIT_01",
                current_level=2,
            )
        return None

    mock_db_session.get.side_effect = mock_get_status

    response = await client.get("/api/v1/telemetry/status/SES_20261016_P001")
    assert response.status_code == 200
    data = response.json()
    assert data["session_id"] == "SES_20261016_P001"
    assert data["patient_id"] == "PAT_001"
    assert data["status"] == "PROCESSED"


@pytest.mark.asyncio
async def test_get_telemetry_status_not_found(client: AsyncClient, mock_db_session):
    mock_db_session.get.return_value = None

    response = await client.get("/api/v1/telemetry/status/NON_EXISTENT")
    assert response.status_code == 404
    data = response.json()
    assert "not found" in data["detail"].lower()
