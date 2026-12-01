import json
from unittest.mock import MagicMock
from fastapi import HTTPException
import pytest
from src.schemas.clinical_evaluation import ClinicalEvaluationOutputSchema
from src.schemas.common import LevelChange
from src.services.clinical_reasoner import ClinicalReasonerService


@pytest.fixture
def reasoner():
    return ClinicalReasonerService()


def test_clinical_reasoner_unconfigured_raises_503():
    svc = ClinicalReasonerService()
    svc.client = None
    with pytest.raises(HTTPException) as exc:
        svc.evaluate_session(
            session_id="SES_UNCONFIGURED",
            patient_id="PAT_001",
            current_level=2,
            consecutive_deficitary_count=0,
            active_lag_tickets=[],
            tutor_tags=[],
            aggregated_metrics={},
            nlp_metrics={},
            historical_memories=[],
        )
    assert exc.value.status_code == 503


def test_clinical_inertia_single_bad_day_no_demote(reasoner):
    # Session with low performance (IPF 40%, ICR 45%), but 0 previous deficits
    result = reasoner.evaluate_session(
        session_id="SES_BAD_01",
        patient_id="PAT_001",
        current_level=2,
        consecutive_deficitary_count=0,
        active_lag_tickets=[],
        tutor_tags=["DORMIO_BIEN"],
        aggregated_metrics={"ipf_avg": 40.0, "icr": 45.0, "tra_avg": 4.5},
        nlp_metrics={"lme": 1.5, "rtl": 0.5, "utterances": ["pato"]},
        historical_memories=[],
    )

    assert isinstance(result, ClinicalEvaluationOutputSchema)
    # Clinical Inertia: Must MAINTAIN, cannot demote on 1st bad day
    assert result.clinical_evaluation.level_change == LevelChange.MAINTAIN
    assert result.clinical_evaluation.assigned_level_effective == 2
    assert result.clinical_evaluation.consecutive_deficitary_sessions == 1


def test_clinical_inertia_three_bad_days_triggers_demote(reasoner):
    # Session with low performance, after 2 already registered deficits (total 3)
    result = reasoner.evaluate_session(
        session_id="SES_BAD_03",
        patient_id="PAT_001",
        current_level=3,
        consecutive_deficitary_count=2,
        active_lag_tickets=[],
        tutor_tags=[],
        aggregated_metrics={"ipf_avg": 45.0, "icr": 50.0, "tra_avg": 5.0},
        nlp_metrics={"lme": 2.0, "rtl": 0.5, "utterances": ["casa"]},
        historical_memories=[],
    )

    # 3 consecutive deficits without justification -> DEMOTE to Level 2
    assert result.clinical_evaluation.level_change == LevelChange.DEMOTE
    assert result.clinical_evaluation.assigned_level_effective == 2


def test_clinical_inertia_illness_ignores_deficit(reasoner):
    # Session with low performance, but parent tagged ENFERMO
    result = reasoner.evaluate_session(
        session_id="SES_SICK",
        patient_id="PAT_001",
        current_level=2,
        consecutive_deficitary_count=1,
        active_lag_tickets=[],
        tutor_tags=["ENFERMO", "FIEBRE"],
        aggregated_metrics={"ipf_avg": 35.0, "icr": 40.0, "tra_avg": 6.0},
        nlp_metrics={"lme": 1.2, "rtl": 0.4, "utterances": ["no"]},
        historical_memories=[],
    )

    # Must NOT increment deficit count because of ENFERMO tag
    assert result.clinical_evaluation.level_change == LevelChange.MAINTAIN
    assert result.clinical_evaluation.assigned_level_effective == 2
    assert result.clinical_evaluation.consecutive_deficitary_sessions == 1


def test_clinical_promotion_on_mastery(reasoner):
    # Session with outstanding metrics
    result = reasoner.evaluate_session(
        session_id="SES_EXCELLENT",
        patient_id="PAT_001",
        current_level=2,
        consecutive_deficitary_count=0,
        active_lag_tickets=[],
        tutor_tags=["DORMIO_BIEN"],
        aggregated_metrics={"ipf_avg": 92.0, "icr": 95.0, "tra_avg": 2.2},
        nlp_metrics={"lme": 3.8, "rtl": 0.85, "utterances": ["el perro corre rapido"]},
        historical_memories=[],
    )

    assert result.clinical_evaluation.level_change == LevelChange.PROMOTE
    assert result.clinical_evaluation.assigned_level_effective == 3
    assert result.clinical_evaluation.consecutive_deficitary_sessions == 0


def test_lag_tickets_emission_in_advanced_level(reasoner):
    # Patient in Level 3 with struggles in basic phonemes
    result = reasoner.evaluate_session(
        session_id="SES_LAG",
        patient_id="PAT_001",
        current_level=3,
        consecutive_deficitary_count=0,
        active_lag_tickets=[],
        tutor_tags=[],
        aggregated_metrics={"ipf_avg": 55.0, "icr": 80.0, "tra_avg": 3.5},
        nlp_metrics={"lme": 2.5, "rtl": 0.7, "utterances": ["el pato"]},
        historical_memories=[],
    )

    assert result.clinical_evaluation.lag_tickets_emitted is True
    assert len(result.clinical_evaluation.target_lag_phonemes) > 0
    # Maintains Level 3 while injecting remediation
    assert result.clinical_evaluation.level_change == LevelChange.MAINTAIN
    assert result.clinical_evaluation.assigned_level_effective == 3
