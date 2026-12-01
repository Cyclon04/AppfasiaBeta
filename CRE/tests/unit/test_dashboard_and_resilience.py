import pytest
from src.repositories.session_analytics_repository import SessionAnalyticsRepository


@pytest.mark.asyncio
async def test_session_analytics_repository(real_db_session):
    repo = SessionAnalyticsRepository(real_db_session)

    # First need a patient in the database to satisfy Foreign Key
    from src.repositories.patient_state_repository import PatientStateRepository
    p_repo = PatientStateRepository(real_db_session)
    await p_repo.create_or_init("PAT_DASH_01", current_level=2)

    # Record 2 session summaries
    s1 = await repo.record_session(
        session_id="SES_01",
        patient_id="PAT_DASH_01",
        assigned_level=2,
        ipf_avg=88.5,
        icr=95.0,
        tra_avg=1.45,
        lme=2.8,
        rtl=0.75,
        icg=90.0,
        iac=92.0,
        level_change="MAINTAIN",
    )
    assert s1.id is not None

    s2 = await repo.record_session(
        session_id="SES_02",
        patient_id="PAT_DASH_01",
        assigned_level=2,
        ipf_avg=94.0,
        icr=98.0,
        tra_avg=1.20,
        lme=3.2,
        rtl=0.82,
        icg=95.0,
        iac=96.0,
        level_change="PROMOTE",
    )
    assert s2.id is not None

    # Retrieve history
    history = await repo.get_patient_history("PAT_DASH_01")
    assert len(history) == 2
    assert history[0].session_id == "SES_01"
    assert history[1].session_id == "SES_02"
    assert history[1].level_change == "PROMOTE"


@pytest.mark.asyncio
async def test_patient_dashboard_endpoint(client_with_db):
    # 1. Register guardian & login
    reg_res = await client_with_db.post(
        "/api/v1/auth/register",
        json={
            "email": "tutor.dashboard@appfasia.org",
            "password": "PasswordDash123",
            "full_name": "Papá de Mateo",
        },
    )
    assert reg_res.status_code == 201
    token = reg_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Create Patient
    child_res = await client_with_db.post(
        "/api/v1/patients/",
        json={
            "first_name": "Mateo",
            "last_name": "López",
            "birth_date": "2021-08-10",
            "initial_level": 3,
            "avatar_id": "avatar_astronaut",
        },
        headers=headers,
    )
    assert child_res.status_code == 201
    patient_id = child_res.json()["patient_id"]

    # 3. Query Dashboard
    dash_res = await client_with_db.get(f"/api/v1/patients/{patient_id}/dashboard", headers=headers)
    assert dash_res.status_code == 200
    dash_data = dash_res.json()

    assert dash_data["patient_profile"]["full_name"] == "Mateo López"
    assert dash_data["patient_profile"]["current_level"] == 3
    assert dash_data["patient_profile"]["avatar_id"] == "avatar_astronaut"
    assert len(dash_data["home_recommendations"]) >= 1
    assert "report_markdown" in dash_data["latest_report_markdown"] or len(dash_data["latest_report_markdown"]) > 50


@pytest.mark.asyncio
async def test_telemetry_resilience_fallback(client_with_db):
    # Submit telemetry with valid payload matching TelemetryLogSchema
    payload = {
        "session_id": "SES_RESILIENCE_01",
        "patient_id": "PAT_001",
        "start_time_unix": 1729094400,
        "end_time_unix": 1729095120,
        "termination_reason": "COMPLETED_NORMAL",
        "ambient_snr_avg_dbfs": -32.5,
        "tutor_context_tags": ["MOTIVADO"],
        "tutor_reported_milestones": [],
        "events": [
            {
                "activity_id": "ACT_01",
                "hardware_used": "T-S",
                "attempt": 1,
                "status": "SUCCESS",
                "tra_sec": 1.5,
                "scaffolding_used": False,
                "selected_option_id": "OPT_1",
                "is_correct": True,
            }
        ],
        "minigames_triggered": 0,
    }
    # Even if Celery broker is offline, submit should succeed with 202 ACCEPTED
    res = await client_with_db.post("/api/v1/telemetry/submit", json=payload)
    assert res.status_code == 202
    data = res.json()
    assert data["status"] == "RECEIVED"
    assert data["session_id"] == "SES_RESILIENCE_01"
