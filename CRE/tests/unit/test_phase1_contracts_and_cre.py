"""Phase 1 unit tests for schema/clinical guardrails, SRS due-date gating, and recipe invalidation."""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest

from src.models.patient_state import PatientState
from src.models.session_recipe import SessionRecipeRecord
from src.models.spaced_repetition import SpacedRepetitionItem
from src.schemas.clinical_evaluation import (
    ClinicalEvaluationOutputSchema,
    ClinicalEvaluationSummary,
    ComputedMetrics,
    NextSessionPlanSchema,
)
from src.schemas.common import LevelChange, SessionMode
from src.services.clinical_reasoner import ClinicalReasonerService
from src.services.metrics_aggregator import MetricsAggregator
from src.services.recipe_compiler import SessionRecipeCompiler
from src.services.spaced_repetition_service import SpacedRepetitionService


@pytest.mark.asyncio
async def test_srs_only_promotes_due_items_and_prevents_multi_stage_jump():
    now = datetime.now(timezone.utc)
    due_item = SpacedRepetitionItem(
        patient_id="PAT_SRS",
        atom_id="ATOM_DUE",
        target_phoneme="s",
        interval_stage="24H",
        scheduled_for=now - timedelta(hours=2),
        status="PENDING",
    )
    future_item = SpacedRepetitionItem(
        patient_id="PAT_SRS",
        atom_id="ATOM_FUTURE",
        target_phoneme="s",
        interval_stage="24H",
        scheduled_for=now + timedelta(days=2),
        status="PENDING",
    )

    mock_session = AsyncMock()
    service = SpacedRepetitionService(mock_session)
    service.repo.get_due_items = AsyncMock(return_value=[due_item])
    service.repo.get_pending_items = AsyncMock(return_value=[due_item, future_item])
    service.repo.update_status = AsyncMock()
    service.repo.schedule_atom = AsyncMock(side_effect=lambda **kw: SpacedRepetitionItem(**kw))

    updates = await service.update_spaced_repetition(
        patient_id="PAT_SRS",
        base_time=now,
        events=[
            {
                "activity_id": "ACT_1",
                "atom_id": "ATOM_DUE",
                "hardware_used": "V-M",
                "target_phoneme": "s",
                "status": "VALID_RESPONSE",
                "tra_sec": 2.0,
                "ipf_score": 95.0,
            },
            {
                "activity_id": "ACT_2",
                "atom_id": "ATOM_DUE",
                "hardware_used": "V-M",
                "target_phoneme": "s",
                "status": "VALID_RESPONSE",
                "tra_sec": 2.0,
                "ipf_score": 95.0,
            },
            {
                "activity_id": "ACT_3",
                "atom_id": "ATOM_FUTURE",
                "hardware_used": "V-M",
                "target_phoneme": "s",
                "status": "VALID_RESPONSE",
                "tra_sec": 2.0,
                "ipf_score": 95.0,
            },
        ],
    )

    by_atom = {u["atom_id"]: u for u in updates}
    assert by_atom["ATOM_DUE"]["action"] == "PROMOTED"
    assert service.repo.schedule_atom.await_count == 1
    assert service.repo.schedule_atom.await_args.kwargs["interval_stage"] == "72H"
    assert future_item.interval_stage == "24H"


def test_metrics_aggregator_default_snr_and_deduplication():
    payload = {
        "session_id": "SES_TEST_MET",
        "patient_id": "PAT_MET",
        "mode": "REGULAR_LESSON",
        "assigned_level": 1,
        "total_duration_sec": 120,
        "termination_reason": "COMPLETED_NORMALLY",
        "events": [
            {
                "activity_id": "ACT_1",
                "atom_id": "ATOM_L1_VM_01",
                "template": "El_Nombrador",
                "hardware_used": "V-M",
                "target_phoneme": "p",
                "is_milestone_probe": True,
                "status": "FAILED_ATTEMPT",
                "tra_sec": 2.0,
                "ipf_score": 40.0,
            },
            {
                "activity_id": "ACT_1",
                "atom_id": "ATOM_L1_VM_01",
                "template": "El_Nombrador",
                "hardware_used": "V-M",
                "target_phoneme": "p",
                "is_milestone_probe": True,
                "status": "VALID_RESPONSE",
                "tra_sec": 1.5,
                "ipf_score": 90.0,
            },
        ],
    }
    agg = MetricsAggregator.aggregate(
        payload,
        recipe_activities=[{"activity_id": "ACT_1", "is_milestone_probe": True}],
    )
    assert agg.ambient_snr_avg_dbfs == -35.0
    assert agg.ipf_avg == 90.0
    assert agg.activity_interactions[0]["is_milestone_probe"] is True


def test_clinical_guardrails_block_premature_promote():
    eval_out = ClinicalEvaluationOutputSchema(
        session_id="SES_G1",
        patient_id="PAT_GUARD",
        computed_metrics=ComputedMetrics(
            lme=2.0,
            rtl=0.5,
            icg=85.0,
            iac=85.0,
        ),
        clinical_evaluation=ClinicalEvaluationSummary(
            level_change=LevelChange.PROMOTE,
            assigned_level_effective=2,
            consecutive_deficitary_sessions=0,
            lag_tickets_emitted=False,
            target_lag_phonemes=[],
        ),
        next_session_plan=NextSessionPlanSchema(
            clinical_focus_summary="Refuerzo nivel 2",
        ),
        rag_summary_text="Sesion de prueba.",
        parent_report_markdown="Reporte de prueba.",
    )
    guarded = ClinicalReasonerService._apply_clinical_guardrails(
        evaluation=eval_out,
        session_id="SES_G1",
        patient_id="PAT_GUARD",
        current_level=1,
        consecutive_deficitary_count=1,
        tutor_tags=[],
        aggregated_metrics={"ipf_avg": 72.0, "icr": 80.0},
    )
    assert guarded.clinical_evaluation.level_change == LevelChange.MAINTAIN
    assert guarded.clinical_evaluation.assigned_level_effective == 1
    assert guarded.clinical_evaluation.consecutive_deficitary_sessions == 1


def test_milestone_keyword_phoneme_map_alignment():
    assert SessionRecipeCompiler._infer_phoneme_from_text("Dijo sopa ayer") == "s"
    assert SessionRecipeCompiler._infer_phoneme_from_text("Refuerzo fonema s") == "s"
    assert SessionRecipeCompiler._infer_phoneme_from_text("Visitamos la granja") == "gr"


@pytest.mark.asyncio
async def test_get_or_compile_invalidates_stale_precompiled_recipe():
    now = datetime.now(timezone.utc)
    patient = PatientState(
        patient_id="PAT_CACHE",
        current_level=1,
        active_lag_tickets=["rr"],
    )
    stale_recipe_record = SessionRecipeRecord(
        session_id="SES_OLD",
        patient_id="PAT_CACHE",
        mode="REGULAR_LESSON",
        recipe={
            "session_id": "SES_OLD",
            "patient_id": "PAT_CACHE",
            "mode": "REGULAR_LESSON",
            "assigned_level": 1,
            "max_duration_sec": 300,
            "activities": [{"atom_id": "ATOM_OTHER", "target_phoneme": "p"}],
            "narrative": {
                "theme": "Bosque",
                "avatar_intro_tts": "Hola",
                "avatar_outro_tts": "Adios",
            },
            "contingency_minigame": {
                "template": "Memorama_Auditivo",
                "hardware": "T-S",
                "trigger_rule": "2_CONSECUTIVE_ERRORS_OR_TIMEOUTS",
                "config": {},
            },
        },
    )
    due_item = SpacedRepetitionItem(
        patient_id="PAT_CACHE",
        atom_id="ATOM_DUE_1",
        target_phoneme="s",
        interval_stage="24H",
        scheduled_for=now - timedelta(hours=1),
        status="PENDING",
    )

    mock_session = AsyncMock()
    compiler = SessionRecipeCompiler(mock_session)
    compiler.patient_repo.get_by_id = AsyncMock(return_value=patient)
    compiler.recipe_repo.get_latest_regular_by_patient = AsyncMock(return_value=stale_recipe_record)
    compiler.telemetry_repo.get_by_session_id = AsyncMock(return_value=None)
    compiler.srs_repo.get_due_items = AsyncMock(return_value=[due_item])
    recompiled_recipe = AsyncMock()
    recompiled_recipe.session_id = "SES_NEW"
    compiler.compile_recipe = AsyncMock(return_value=recompiled_recipe)

    result = await compiler.get_or_compile_next_recipe("PAT_CACHE", mode=SessionMode.REGULAR_LESSON, reference_time=now)
    assert result.session_id == "SES_NEW"
    compiler.compile_recipe.assert_awaited_once()
