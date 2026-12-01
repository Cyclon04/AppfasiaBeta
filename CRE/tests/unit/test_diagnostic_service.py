from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
import pytest
from src.models.atom import ResourceAtom
from src.models.patient_state import PatientState
from src.models.telemetry_log import TelemetryLogRecord
from src.schemas.common import SessionMode
from src.services.diagnostic_service import DiagnosticService


@pytest.fixture
def mock_session():
    session = AsyncMock()
    session.add = MagicMock()
    session.add_all = MagicMock()
    session.flush = AsyncMock()
    session.commit = AsyncMock()
    return session


def test_calculate_starting_level():
    # Brown / Bloom & Lahey 2-year developmental brackets on (age - 0.5):
    # N1: 0-<2y, N2: 2-<4y, N3: 4-<6y, N4: 6-<8y, N5: 8-11+y
    assert DiagnosticService.calculate_starting_level(0.0) == 1
    assert DiagnosticService.calculate_starting_level(1.5) == 1
    assert DiagnosticService.calculate_starting_level(2.4) == 1
    assert DiagnosticService.calculate_starting_level(2.6) == 2
    assert DiagnosticService.calculate_starting_level(3.5) == 2
    assert DiagnosticService.calculate_starting_level(4.5) == 3
    assert DiagnosticService.calculate_starting_level(5.5) == 3
    assert DiagnosticService.calculate_starting_level(7.0) == 4
    assert DiagnosticService.calculate_starting_level(9.0) == 5
    assert DiagnosticService.calculate_starting_level(11.0) == 5


@pytest.mark.asyncio
async def test_start_diagnostic_flow(mock_session):
    service = DiagnosticService(mock_session)

    mock_atom = ResourceAtom(
        atom_id="ATOM_DIAG_01",
        target_phoneme="p",
        suggested_level=2,
        semantic_category="animales",
        articulation_difficulty="BAJA",
        template="El_Nombrador",
        hardware="V-M",
        target_metric="IPF",
        config={
            "target_word": "Pato",
            "scaffolding_audio_url": "assets/audio/hints/dice_cuac.mp3",
        },
    )
    service.dict_repo.list_atoms = AsyncMock(return_value=[mock_atom])
    service.patient_repo.create_or_init = AsyncMock()
    service.recipe_repo.save_recipe = AsyncMock()

    recipe = await service.start_diagnostic(patient_id="PAT_DIAG_01", age_years=2.8)

    assert recipe.patient_id == "PAT_DIAG_01"
    assert recipe.mode == SessionMode.DIAGNOSTIC
    assert recipe.assigned_level == 2
    assert recipe.max_duration_sec == 600
    assert recipe.contingency_minigame is None
    assert recipe.diagnostic_rules is not None
    assert recipe.diagnostic_rules.max_interactions == 15
    assert recipe.diagnostic_rules.basal_consecutive_success_required == 3
    assert recipe.diagnostic_rules.ceiling_consecutive_failures_required == 3

    # Scaffolding audio must be stripped in diagnostic mode
    assert "scaffolding_audio_url" not in recipe.activities[0].config


@pytest.mark.asyncio
async def test_evaluate_diagnostic_session_motor_discrepancy(mock_session):
    service = DiagnosticService(mock_session)

    # Telemetry log with high receptive comprehension (ICR 100%) but low articulatory IPF (30%)
    raw_log = {
        "session_id": "SES_DIAG_MOTOR",
        "patient_id": "PAT_MOTOR_01",
        "ambient_snr_avg_dbfs": -30.0,
        "events": [
            {
                "activity_id": "ACT_01",
                "hardware_used": "T-S",
                "attempt": 1,
                "status": "VALID_RESPONSE",
                "tra_sec": 1.2,
                "is_correct": True,
            },
            {
                "activity_id": "ACT_02",
                "hardware_used": "V-M",
                "attempt": 1,
                "status": "VALID_RESPONSE",
                "tra_sec": 2.1,
                "ipf_score": 30.0,
                "raw_transcription_utterance": "asa",
            },
        ],
    }

    telemetry_record = TelemetryLogRecord(
        session_id="SES_DIAG_MOTOR",
        patient_id="PAT_MOTOR_01",
        raw_log=raw_log,
        status="RECEIVED",
    )
    service.telemetry_repo.get_by_session_id = AsyncMock(return_value=telemetry_record)

    patient_state = PatientState(
        patient_id="PAT_MOTOR_01",
        current_level=2,
        consecutive_deficitary_count=0,
        active_lag_tickets=[],
    )
    service.patient_repo.get_by_id = AsyncMock(return_value=patient_state)
    service.patient_repo.update_clinical_state = AsyncMock()
    service.memory_repo.add_memory = AsyncMock()

    evaluation = await service.evaluate_diagnostic_session("SES_DIAG_MOTOR")

    assert evaluation.session_id == "SES_DIAG_MOTOR"
    assert evaluation.patient_id == "PAT_MOTOR_01"
    # Should detect motor discrepancy and emit lag tickets ["p", "t", "k"]
    assert evaluation.clinical_evaluation.lag_tickets_emitted is True
    assert "p" in evaluation.clinical_evaluation.target_lag_phonemes
    assert "t" in evaluation.clinical_evaluation.target_lag_phonemes
    assert "k" in evaluation.clinical_evaluation.target_lag_phonemes
    assert evaluation.clinical_evaluation.assigned_level_effective == 2
    assert "Reporte Inicial de Diagnostico Fonoaudiologico" in evaluation.parent_report_markdown
    assert patient_state.diagnostic_completed is True
    service.memory_repo.add_memory.assert_awaited_once()


def test_calculate_starting_level_with_diagnosis_notes_and_older_age():
    assert DiagnosticService.calculate_starting_level(15.0) == 5
    assert DiagnosticService.calculate_starting_level(6.0, "Afasia expresiva severa") == 2
    assert DiagnosticService.calculate_starting_level(2.0, "Retraso severo del habla") == 1


@pytest.mark.asyncio
async def test_evaluate_diagnostic_not_found(mock_session):
    service = DiagnosticService(mock_session)
    service.telemetry_repo.get_by_session_id = AsyncMock(return_value=None)

    with pytest.raises(ValueError, match="not found"):
        await service.evaluate_diagnostic_session("SES_NON_EXISTENT")
