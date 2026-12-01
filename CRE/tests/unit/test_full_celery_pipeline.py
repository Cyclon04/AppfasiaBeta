from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from src.models.patient_state import PatientState
from src.models.telemetry_log import TelemetryLogRecord
from src.workers.tasks import async_process_telemetry


@pytest.mark.asyncio
async def test_async_process_telemetry_full_clinical_lifecycle():
    raw_log = {
        "session_id": "SES_FULL_CYCLE",
        "patient_id": "PAT_001",
        "start_time_unix": 1792198000,
        "end_time_unix": 1792198650,
        "termination_reason": "COMPLETED_NORMALLY",
        "ambient_snr_avg_dbfs": -32.0,
        "tutor_context_tags": ["DORMIO_BIEN"],
        "events": [
            {
                "activity_id": "ACT_01",
                "hardware_used": "V-M",
                "attempt": 1,
                "status": "VALID_RESPONSE",
                "tra_sec": 3.0,
                "ipf_score": 95.0,
                "expected_phonemes": ["p", "a", "t", "o"],
                "raw_transcription_utterance": "el pato amarillo",
            },
            {
                "activity_id": "ACT_02",
                "hardware_used": "T-S",
                "attempt": 1,
                "status": "VALID_RESPONSE",
                "tra_sec": 2.5,
                "is_correct": True,
            },
        ],
        "minigames_triggered": 0,
    }

    mock_telemetry_record = TelemetryLogRecord(
        session_id="SES_FULL_CYCLE",
        patient_id="PAT_001",
        raw_log=raw_log,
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

    # Configure session.get to return telemetry record or patient state
    def mock_get(model, pk):
        if getattr(model, "__tablename__", "") == "telemetry_logs":
            return mock_telemetry_record
        if getattr(model, "__tablename__", "") == "patients_state":
            return mock_patient
        return None

    mock_session.get.side_effect = mock_get

    # Configure session.execute to return empty list of memories and due items
    mock_scalars = MagicMock()
    mock_scalars.all.return_value = []
    mock_scalars.first.return_value = None
    mock_result = MagicMock()
    mock_result.scalars.return_value = mock_scalars
    mock_session.execute.return_value = mock_result

    mock_session_cm = AsyncMock()
    mock_session_cm.__aenter__.return_value = mock_session
    mock_session_cm.__aexit__.return_value = None

    with patch("src.workers.tasks.AsyncSessionLocal", return_value=mock_session_cm):
        result = await async_process_telemetry("SES_FULL_CYCLE")

        assert result["session_id"] == "SES_FULL_CYCLE"
        assert result["patient_id"] == "PAT_001"
        assert "computed_metrics" in result
        assert "clinical_evaluation" in result
        assert "parent_report_markdown" in result
        assert "rag_summary_text" in result

        metrics = result["computed_metrics"]
        assert metrics["lme"] == 3.0
        assert metrics["rtl"] == 1.0
        assert metrics["icg"] >= 50.0
        assert metrics["iac"] >= 50.0

        # Assert session.add was called for ClinicalEvaluationRecord and PatientClinicalMemory
        assert mock_session.add.call_count >= 1
        # Assert commit was called
        assert mock_session.commit.call_count >= 2
