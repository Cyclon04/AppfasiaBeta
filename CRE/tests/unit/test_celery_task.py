from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from src.models.patient_state import PatientState
from src.models.telemetry_log import TelemetryLogRecord
from src.workers.tasks import async_process_telemetry


@pytest.mark.asyncio
async def test_async_process_telemetry_success():
    mock_raw_log = {
        "session_id": "SES_TASK_001",
        "patient_id": "PAT_001",
        "ambient_snr_avg_dbfs": -30.0,
        "events": [
            {
                "activity_id": "ACT_01",
                "hardware_used": "V-M",
                "status": "VALID_RESPONSE",
                "tra_sec": 3.0,
                "ipf_score": 90.0,
                "raw_transcription_utterance": "el pato amarillo",
            },
            {
                "activity_id": "ACT_02",
                "hardware_used": "T-S",
                "attempt": 1,
                "status": "VALID_RESPONSE",
                "tra_sec": 2.0,
                "is_correct": True,
            },
        ],
    }

    mock_record = TelemetryLogRecord(
        session_id="SES_TASK_001",
        patient_id="PAT_001",
        raw_log=mock_raw_log,
        status="RECEIVED",
    )

    mock_patient = PatientState(
        patient_id="PAT_001",
        current_level=2,
        consecutive_deficitary_count=0,
        active_lag_tickets=[],
    )

    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.add_all = MagicMock()

    def mock_get(model, pk):
        if getattr(model, "__tablename__", "") == "telemetry_logs":
            return mock_record
        if getattr(model, "__tablename__", "") == "patients_state":
            return mock_patient
        return None

    mock_session.get.side_effect = mock_get

    mock_scalars = MagicMock()
    mock_scalars.all.return_value = []
    mock_scalars.first.return_value = None
    mock_result = MagicMock()
    mock_result.scalars.return_value = mock_scalars
    mock_session.execute.return_value = mock_result

    # Mock AsyncSessionLocal context manager
    mock_session_cm = AsyncMock()
    mock_session_cm.__aenter__.return_value = mock_session
    mock_session_cm.__aexit__.return_value = None

    with patch("src.workers.tasks.AsyncSessionLocal", return_value=mock_session_cm):
        result = await async_process_telemetry("SES_TASK_001")

        assert result["session_id"] == "SES_TASK_001"
        assert result["patient_id"] == "PAT_001"
        assert "computed_metrics" in result
        assert "clinical_evaluation" in result
        assert "parent_report_markdown" in result
        assert "rag_summary_text" in result

        metrics = result["computed_metrics"]
        assert metrics["lme"] == 3.0  # "el pato amarillo" has 3 words
        assert metrics["rtl"] == 1.0


@pytest.mark.asyncio
async def test_async_process_telemetry_not_found_raises():
    mock_session = AsyncMock()
    mock_session.get.return_value = None

    mock_session_cm = AsyncMock()
    mock_session_cm.__aenter__.return_value = mock_session
    mock_session_cm.__aexit__.return_value = None

    with patch("src.workers.tasks.AsyncSessionLocal", return_value=mock_session_cm):
        with pytest.raises(ValueError, match="does not exist"):
            await async_process_telemetry("NON_EXISTENT_SESSION")


def test_celery_task_routes_to_telemetry_processing_queue():
    from src.workers.celery_app import celery_app
    from src.workers.tasks import process_telemetry_task

    assert process_telemetry_task.name == "process_telemetry_task"
    assert getattr(process_telemetry_task, "queue", None) == "telemetry_processing"
    route = celery_app.amqp.router.route({}, process_telemetry_task.name)
    assert route["queue"].name == "telemetry_processing"
