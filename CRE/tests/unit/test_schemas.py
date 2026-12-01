import pytest
from pydantic import ValidationError
from src.schemas.clinical_evaluation import (
    ClinicalEvaluationOutputSchema,
    ClinicalEvaluationSummary,
    ComputedMetrics,
)
from src.schemas.common import LevelChange, SessionMode
from src.schemas.session_recipe import SessionRecipeSchema
from src.schemas.telemetry_log import TelemetryLogSchema

VALID_REGULAR_RECIPE = {
    "session_id": "SES_20261016_P001",
    "patient_id": "PAT_001",
    "mode": "REGULAR_LESSON",
    "assigned_level": 2,
    "max_duration_sec": 720,
    "activities": [
        {
            "activity_id": "ACT_01",
            "atom_id": "atom_pelota",
            "suggested_level": 2,
            "template": "El_Identificador",
            "hardware": "T-S",
            "target_metric": "ICR",
            "config": {
                "timeout_sec": 10.0,
                "prompt_text": "Toca la pelota",
                "target_word": "Pelota",
                "options": [
                    {"option_id": "OPT_1", "text_label": "Pelota", "is_correct": True},
                    {"option_id": "OPT_2", "text_label": "Zapato", "is_correct": False},
                ],
            },
        },
        {
            "activity_id": "ACT_02",
            "atom_id": "atom_pato",
            "suggested_level": 2,
            "template": "El_Nombrador",
            "hardware": "V-M",
            "target_metric": "IPF",
            "config": {
                "timeout_sec": 15.0,
                "prompt_text": "Di pato",
                "target_word": "Pato",
                "expected_phonemes": ["p", "a", "t", "o"],
            },
        },
        {
            "activity_id": "ACT_03",
            "atom_id": "atom_perro",
            "suggested_level": 2,
            "template": "El_Constructor",
            "hardware": "T-A",
            "target_metric": "ICG",
            "config": {
                "timeout_sec": 20.0,
                "prompt_text": "Ordena la frase",
                "draggable_blocks": [
                    {"block_id": "B1", "text": "el", "correct_position": 1},
                    {"block_id": "B2", "text": "perro", "correct_position": 2},
                ],
            },
        },
    ],
    "contingency_minigame": {
        "template": "Rescate_del_Avatar",
        "hardware": "T-S",
        "trigger_rule": "TWO_CONSECUTIVE_FAILURES",
        "config": {"duration_sec": 30},
    },
}

VALID_DIAGNOSTIC_RECIPE = {
    "session_id": "SES_DIAG_20261016_P002",
    "patient_id": "PAT_002",
    "mode": "DIAGNOSTIC",
    "assigned_level": 2,
    "max_duration_sec": 900,
    "diagnostic_rules": {
        "basal_consecutive_success_required": 3,
        "ceiling_consecutive_failures_required": 3,
        "max_interactions": 15,
    },
    "activities": [
        {
            "activity_id": "ACT_01",
            "suggested_level": 2,
            "template": "El_Identificador",
            "hardware": "T-S",
            "target_metric": "ICR",
            "config": {
                "timeout_sec": 10.0,
                "prompt_text": "Toca la pelota",
                "target_word": "Pelota",
            },
        },
        {
            "activity_id": "ACT_02",
            "suggested_level": 2,
            "template": "El_Nombrador",
            "hardware": "V-M",
            "target_metric": "IPF",
            "config": {
                "timeout_sec": 15.0,
                "prompt_text": "Di pato",
                "target_word": "Pato",
            },
        },
    ],
}

VALID_TELEMETRY_LOG = {
    "session_id": "SES_20261016_P001",
    "patient_id": "PAT_001",
    "start_time_unix": 1729094400,
    "end_time_unix": 1729095120,
    "termination_reason": "COMPLETED_NORMALLY",
    "ambient_snr_avg_dbfs": -34.2,
    "tutor_context_tags": ["DORMIO_BIEN"],
    "tutor_reported_milestones": [],
    "events": [
        {
            "activity_id": "ACT_01",
            "hardware_used": "T-S",
            "attempt": 1,
            "status": "VALID_RESPONSE",
            "tra_sec": 1.25,
            "is_correct": True,
            "selected_option_id": "OPT_1",
            "scaffolding_used": False,
        },
        {
            "activity_id": "ACT_02",
            "hardware_used": "V-M",
            "attempt": 1,
            "status": "VALID_RESPONSE",
            "tra_sec": 2.10,
            "is_correct": True,
            "ipf_score": 100.0,
            "expected_phonemes": ["p", "a", "t", "o"],
            "detected_phonemes": ["p", "a", "t", "o"],
            "raw_transcription_utterance": "el pato amarillo",
            "scaffolding_used": False,
        },
        {
            "activity_id": "ACT_03",
            "hardware_used": "T-A",
            "attempt": 1,
            "status": "VALID_RESPONSE",
            "tra_sec": 3.40,
            "is_correct": True,
            "scaffolding_used": False,
        },
    ],
    "minigames_triggered": 0,
}


def test_session_recipe_regular_schema_validation():
    recipe = SessionRecipeSchema(**VALID_REGULAR_RECIPE)
    assert recipe.session_id == "SES_20261016_P001"
    assert recipe.patient_id == "PAT_001"
    assert recipe.mode == SessionMode.REGULAR_LESSON
    assert recipe.assigned_level == 2
    assert recipe.max_duration_sec == 720
    assert len(recipe.activities) == 3
    assert recipe.contingency_minigame is not None
    assert recipe.contingency_minigame.template == "Rescate_del_Avatar"


def test_session_recipe_diagnostic_schema_validation():
    recipe = SessionRecipeSchema(**VALID_DIAGNOSTIC_RECIPE)
    assert recipe.mode == SessionMode.DIAGNOSTIC
    assert recipe.diagnostic_rules is not None
    assert recipe.diagnostic_rules.basal_consecutive_success_required == 3
    assert recipe.diagnostic_rules.ceiling_consecutive_failures_required == 3
    assert recipe.diagnostic_rules.max_interactions == 15
    assert len(recipe.activities) == 2


def test_telemetry_log_schema_validation():
    telemetry = TelemetryLogSchema(**VALID_TELEMETRY_LOG)
    assert telemetry.session_id == "SES_20261016_P001"
    assert telemetry.patient_id == "PAT_001"
    assert telemetry.termination_reason == "COMPLETED_NORMALLY"
    assert telemetry.ambient_snr_avg_dbfs == -34.2
    assert "DORMIO_BIEN" in telemetry.tutor_context_tags
    assert len(telemetry.events) == 3

    # Check V-M event
    vm_event = telemetry.events[1]
    assert vm_event.hardware_used == "V-M"
    assert vm_event.ipf_score == 100.0
    assert vm_event.expected_phonemes == ["p", "a", "t", "o"]
    assert vm_event.raw_transcription_utterance == "el pato amarillo"


def test_clinical_evaluation_output_schema_validation():
    eval_data = {
        "session_id": "SES_20261016_P001",
        "patient_id": "PAT_001",
        "computed_metrics": {
            "lme": 2.45,
            "rtl": 0.72,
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
        "parent_report_markdown": "Mateo completo su sesion con excelente atencion.",
        "rag_summary_text": "Sesion 1 del Nivel 2 superada sin incidencias. IPF 92%.",
    }

    eval_output = ClinicalEvaluationOutputSchema(**eval_data)
    assert eval_output.session_id == "SES_20261016_P001"
    assert eval_output.computed_metrics.lme == 2.45
    assert eval_output.computed_metrics.rtl == 0.72
    assert eval_output.clinical_evaluation.level_change == LevelChange.MAINTAIN


def test_invalid_recipe_raises_validation_error():
    invalid_data = {
        "session_id": "SES_INVALID",
        "patient_id": "PAT_001",
        "assigned_level": 99,  # invalid level, must be 1 to 5
        "max_duration_sec": -10,  # must be positive
        "activities": [],  # must have at least 1 activity
    }
    with pytest.raises(ValidationError):
        SessionRecipeSchema(**invalid_data)


def test_invalid_telemetry_raises_validation_error():
    invalid_data = {
        "session_id": "SES_INVALID",
        "patient_id": "PAT_001",
        "events": [],  # empty events
    }
    with pytest.raises(ValidationError):
        TelemetryLogSchema(**invalid_data)
