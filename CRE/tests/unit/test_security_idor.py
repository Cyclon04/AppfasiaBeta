import io
import pytest
from httpx import AsyncClient
from src.core.config import Settings
from src.models.clinical_evaluation import ClinicalEvaluationRecord
from src.models.patient_state import PatientState
from src.models.telemetry_log import TelemetryLogRecord


@pytest.mark.asyncio
async def test_idor_blocked_across_all_patient_and_session_endpoints(
    client: AsyncClient, real_db_session
):
    other_patient = PatientState(
        patient_id="PAT_OTHER_TENANT",
        guardian_id="GUARDIAN_OTHER",
        current_level=2,
    )
    unowned_patient = PatientState(
        patient_id="PAT_UNOWNED_LEGACY",
        guardian_id=None,
        current_level=2,
    )
    real_db_session.add(other_patient)
    real_db_session.add(unowned_patient)
    real_db_session.add(
        TelemetryLogRecord(
            session_id="SES_OTHER_01",
            patient_id="PAT_OTHER_TENANT",
            raw_log={"events": []},
            status="RECEIVED",
        )
    )
    real_db_session.add(
        ClinicalEvaluationRecord(
            session_id="SES_OTHER_01",
            patient_id="PAT_OTHER_TENANT",
            evaluation_output={
                "session_id": "SES_OTHER_01",
                "patient_id": "PAT_OTHER_TENANT",
                "computed_metrics": {"lme": 2.0, "rtl": 0.5, "icg": 80.0, "iac": 80.0},
                "clinical_evaluation": {
                    "level_change": "MAINTAIN",
                    "assigned_level_effective": 2,
                    "consecutive_deficitary_sessions": 0,
                    "lag_tickets_emitted": False,
                    "target_lag_phonemes": [],
                },
                "parent_report_markdown": "# Reporte",
                "rag_summary_text": "Resumen",
            },
        )
    )
    await real_db_session.commit()

    # Cross-tenant endpoints must all return 403
    for pid in ("PAT_OTHER_TENANT", "PAT_UNOWNED_LEGACY"):
        assert (await client.get(f"/api/v1/sessions/recipe/{pid}")).status_code == 403
        assert (await client.get(f"/api/v1/sessions/next/{pid}")).status_code == 403
        assert (await client.get(f"/api/v1/patients/{pid}/state")).status_code == 403
        assert (await client.get(f"/api/v1/patients/{pid}/memories")).status_code == 403
        assert (await client.get(f"/api/v1/patients/{pid}/report/latest")).status_code == 403
        assert (
            await client.post("/api/v1/patients/init", json={"patient_id": pid, "initial_level": 2})
        ).status_code == 403
        assert (
            await client.post("/api/v1/diagnostic/start", json={"patient_id": pid, "age_years": 4.0})
        ).status_code == 403
        assert (
            await client.post(
                "/api/v1/telemetry/submit",
                json={
                    "session_id": f"SES_INJECT_{pid}",
                    "patient_id": pid,
                    "start_time_unix": 1729094400,
                    "end_time_unix": 1729094500,
                    "termination_reason": "COMPLETED_NORMALLY",
                    "ambient_snr_avg_dbfs": -32.0,
                    "events": [
                        {
                            "activity_id": "ACT_1",
                            "hardware_used": "T-S",
                            "attempt": 1,
                            "status": "VALID_RESPONSE",
                            "tra_sec": 1.2,
                            "is_correct": True,
                        }
                    ],
                },
            )
        ).status_code == 403

        fake_wav = b"RIFF" + b"\x00" * 100
        assert (
            await client.post(
                "/api/v1/telemetry/audio/upload",
                data={"session_id": "SES_X", "patient_id": pid, "activity_id": "ACT_1"},
                files={"audio_file": ("a.wav", io.BytesIO(fake_wav), "audio/wav")},
            )
        ).status_code == 403
        assert (
            await client.post(
                "/api/v1/audio/evaluate",
                data={"target_word": "Pato", "patient_id": pid},
                files={"audio_file": ("a.wav", io.BytesIO(fake_wav), "audio/wav")},
            )
        ).status_code == 403

    assert (await client.get("/api/v1/sessions/SES_OTHER_01/evaluation")).status_code == 403
    assert (await client.get("/api/v1/telemetry/status/SES_OTHER_01")).status_code == 403
    assert (await client.post("/api/v1/diagnostic/evaluate/SES_OTHER_01")).status_code == 403


@pytest.mark.asyncio
async def test_uploads_static_mount_removed_and_recordings_require_auth(
    unauth_client: AsyncClient, client: AsyncClient
):
    # Static /uploads mount must not serve recordings publicly
    assert (await unauth_client.get("/uploads/audio/PAT_001/anything.wav")).status_code == 404
    # Authenticated recordings endpoint must reject unauthenticated callers
    assert (
        await unauth_client.get("/api/v1/audio/recordings/PAT_001/anything.wav")
    ).status_code == 401
    # Path traversal / invalid extension rejected
    assert (
        await client.get("/api/v1/audio/recordings/PAT_001/secret.txt")
    ).status_code == 400


def test_production_forbids_default_secret_key():
    with pytest.raises(ValueError, match="Default SECRET_KEY is forbidden"):
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="dev-secret-key-change-in-production-appfasia-cre",
        )
