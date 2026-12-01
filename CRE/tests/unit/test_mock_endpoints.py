import json
import pytest
from httpx import AsyncClient
from src.core.config import settings
from src.models.patient_state import PatientState


@pytest.mark.asyncio
async def test_get_session_recipe_regular(client: AsyncClient):
    response = await client.get("/api/v1/sessions/recipe/PAT_001")
    assert response.status_code == 200
    data = response.json()
    assert data["patient_id"] == "PAT_001"
    assert data["mode"] == "REGULAR_LESSON"
    assert data["assigned_level"] == 2
    assert "activities" in data
    assert len(data["activities"]) > 0
    assert data["contingency_minigame"] is not None


@pytest.mark.asyncio
async def test_get_session_recipe_diagnostic(client: AsyncClient, real_db_session):
    real_db_session.add(
        PatientState(
            patient_id="PAT_002",
            guardian_id="GUARDIAN_AUDIT_01",
            current_level=2,
        )
    )
    await real_db_session.commit()
    response = await client.get("/api/v1/sessions/recipe/PAT_002?mode=DIAGNOSTIC")
    assert response.status_code == 200
    data = response.json()
    assert data["patient_id"] == "PAT_002"
    assert data["mode"] == "DIAGNOSTIC"
    assert "diagnostic_rules" in data
    assert data["diagnostic_rules"]["max_interactions"] == 15


@pytest.mark.asyncio
async def test_submit_telemetry_valid(client: AsyncClient):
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

    response = await client.post("/api/v1/telemetry/submit", json=payload)
    assert response.status_code == 202
    data = response.json()
    assert data["status"] == "RECEIVED"
    assert data["session_id"] == payload["session_id"]
    assert "message" in data


@pytest.mark.asyncio
async def test_submit_telemetry_invalid_payload(client: AsyncClient):
    invalid_payload = {
        "session_id": "SES_CORRUPTED",
        "patient_id": "PAT_001",
        # Missing required fields
    }
    response = await client.post("/api/v1/telemetry/submit", json=invalid_payload)
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_get_latest_parent_report(client: AsyncClient):
    response = await client.get("/api/v1/patients/PAT_001/report/latest")
    assert response.status_code == 200
    data = response.json()
    assert data["patient_id"] == "PAT_001"
    assert "# Reporte de Progreso Fonoaudiologico" in data["report_markdown"]
    assert "timestamp" in data


@pytest.mark.asyncio
async def test_endpoint_with_mock_header(client: AsyncClient, real_db_session):
    real_db_session.add(
        PatientState(
            patient_id="PAT_CUSTOM_999",
            guardian_id="GUARDIAN_AUDIT_01",
            current_level=2,
        )
    )
    await real_db_session.commit()
    headers = {"X-Patient-Id": "PAT_CUSTOM_999"}
    response = await client.get("/api/v1/sessions/recipe/PAT_CUSTOM_999", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["patient_id"] == "PAT_CUSTOM_999"
