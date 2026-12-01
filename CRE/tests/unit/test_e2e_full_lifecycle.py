from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from httpx import AsyncClient
from src.models.atom import ResourceAtom
from src.models.patient_state import PatientState
from src.models.telemetry_log import TelemetryLogRecord
from src.schemas.common import LevelChange, SessionMode
from src.services.clinical_reasoner import ClinicalReasonerService
from src.services.diagnostic_service import DiagnosticService
from src.services.embedding_service import EmbeddingService
from src.services.metrics_aggregator import MetricsAggregator
from src.services.nlp_engine import NLPEngine
from src.services.recipe_compiler import SessionRecipeCompiler
from src.services.spaced_repetition_service import SpacedRepetitionService
from src.workers.tasks import async_process_telemetry


@pytest.mark.asyncio
async def test_complete_e2e_clinical_lifecycle():
    """
    End-to-End Clinical Lifecycle Verification across Sprints 1 to 5:
    1. Basal & Ceiling Diagnostic Pre-Test initialization (Starting Level from Age)
    2. Diagnostic Telemetry Ingestion & Articulatory/Receptive Discrepancy Resolution
    3. Clinical Memory Vectorization & RAG Embeddings (768-dim)
    4. Dynamic Daily Recipe Compilation (AAP Dosage, SRS Due Items, Lag Remediation)
    5. Spaced Repetition Progression (Leitner 24H -> 72H and Reset on Regression)
    6. Clinical Inertia Deliberation (3-day deficit rule & illness tag immunity)
    """

    # --- STEP 1: INITIAL DIAGNOSTIC EVALUATION (SPRINT 5) ---
    patient_id = "PAT_LUCAS_E2E"
    age_years = 5.0

    # Brown / Bloom & Lahey brackets on (age - 0.5) = 4.5y -> Level 3 (4-6 years)
    starting_level = DiagnosticService.calculate_starting_level(age_years)
    assert starting_level == 3

    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.flush = AsyncMock()
    mock_session.commit = AsyncMock()

    # Seed an atom for Level 3
    level_3_atom = ResourceAtom(
        atom_id="ATOM_L3_01",
        target_phoneme="s",
        suggested_level=3,
        semantic_category="animales",
        articulation_difficulty="MEDIA",
        template="El_Nombrador",
        hardware="V-M",
        target_metric="IPF",
        config={
            "target_word": "Sapo",
            "expected_phonemes": ["s", "a", "p", "o"],
            "target_phoneme": "s",
            "min_ipf_threshold": 85.0,
            "scaffolding_audio_url": "assets/audio/hints/empieza_con_sa.mp3",
        },
    )

    diag_service = DiagnosticService(mock_session)
    diag_service.dict_repo.list_atoms = AsyncMock(return_value=[level_3_atom])
    diag_service.patient_repo.create_or_init = AsyncMock()
    diag_service.recipe_repo.save_recipe = AsyncMock()

    # Pre-Test Recipe Generation
    diag_recipe = await diag_service.start_diagnostic(patient_id=patient_id, age_years=age_years)

    assert diag_recipe.patient_id == patient_id
    assert diag_recipe.mode == SessionMode.DIAGNOSTIC
    assert diag_recipe.assigned_level == 3
    assert diag_recipe.max_duration_sec == 600
    assert diag_recipe.contingency_minigame is None
    assert diag_recipe.diagnostic_rules is not None
    assert diag_recipe.diagnostic_rules.max_interactions == 15
    assert diag_recipe.diagnostic_rules.basal_consecutive_success_required == 3
    assert diag_recipe.diagnostic_rules.ceiling_consecutive_failures_required == 3
    # Scaffolding audio must be stripped
    assert "scaffolding_audio_url" not in diag_recipe.activities[0].config

    # --- STEP 2: DIAGNOSTIC TELEMETRY & DISCREPANCY RESOLUTION (SPRINT 3 & 5) ---
    diag_telemetry = {
        "session_id": diag_recipe.session_id,
        "patient_id": patient_id,
        "ambient_snr_avg_dbfs": -31.5,
        "events": [
            {
                "activity_id": "DIAG_01",
                "hardware_used": "T-S",
                "attempt": 1,
                "status": "VALID_RESPONSE",
                "tra_sec": 1.4,
                "is_correct": True,
            },
            {
                "activity_id": "DIAG_02",
                "hardware_used": "V-M",
                "attempt": 1,
                "status": "VALID_RESPONSE",
                "tra_sec": 2.8,
                "ipf_score": 35.0,
                "raw_transcription_utterance": "apo",
            },
        ],
    }

    diag_record = TelemetryLogRecord(
        session_id=diag_recipe.session_id,
        patient_id=patient_id,
        raw_log=diag_telemetry,
        status="RECEIVED",
    )
    diag_service.telemetry_repo.get_by_session_id = AsyncMock(return_value=diag_record)

    patient_state = PatientState(
        patient_id=patient_id,
        current_level=3,
        consecutive_deficitary_count=0,
        active_lag_tickets=[],
    )
    diag_service.patient_repo.get_by_id = AsyncMock(return_value=patient_state)
    diag_service.patient_repo.update_clinical_state = AsyncMock()
    diag_service.memory_repo.add_memory = AsyncMock()

    diag_eval = await diag_service.evaluate_diagnostic_session(diag_recipe.session_id)

    # Validate Motor Discrepancy Resolution
    assert diag_eval.clinical_evaluation.lag_tickets_emitted is True
    assert set(diag_eval.clinical_evaluation.target_lag_phonemes) == {"p", "t", "k"}
    assert diag_eval.clinical_evaluation.assigned_level_effective == 3
    assert "Reporte Inicial de Diagnostico Fonoaudiologico" in diag_eval.parent_report_markdown

    # --- STEP 3: RAG EMBEDDINGS & SPATIAL SEARCH (SPRINT 4) ---
    embedding_service = EmbeddingService()
    embedding = embedding_service.generate_embedding(diag_eval.rag_summary_text)
    assert len(embedding) == 768
    norm = sum(x * x for x in embedding) ** 0.5
    assert pytest.approx(norm, rel=1e-3) == 1.0

    # --- STEP 4: DYNAMIC REGULAR RECIPE COMPILATION (SPRINT 5) ---
    compiler = SessionRecipeCompiler(mock_session)
    # Patient now has active lag tickets
    patient_state.active_lag_tickets = ["p", "t", "k"]
    compiler.patient_repo.get_by_id = AsyncMock(return_value=patient_state)
    compiler.srs_repo.get_due_items = AsyncMock(return_value=[])

    remedial_atom = ResourceAtom(
        atom_id="ATOM_REM_P",
        target_phoneme="p",
        suggested_level=1,
        semantic_category="familia",
        articulation_difficulty="BAJA",
        template="El_Nombrador",
        hardware="V-M",
        target_metric="IPF",
        config={"target_word": "Papa"},
    )
    compiler.dict_repo.list_atoms = AsyncMock(return_value=[remedial_atom])
    compiler.recipe_repo.save_recipe = AsyncMock()

    regular_recipe = await compiler.compile_recipe(patient_id=patient_id)

    assert regular_recipe.patient_id == patient_id
    assert regular_recipe.assigned_level == 3
    # AAP Dosage duration for Level 3: 1080 seconds (18 min)
    assert regular_recipe.max_duration_sec == 1080
    assert regular_recipe.narrative.theme == "Aventura_Espacial"
    assert regular_recipe.contingency_minigame is not None
    assert regular_recipe.contingency_minigame.trigger_rule == "2_CONSECUTIVE_ERRORS_OR_TIMEOUTS"
    # Remediation activity must be present
    has_lag_remediation = any(act.is_lag_ticket_remediation for act in regular_recipe.activities)
    assert has_lag_remediation is True

    # --- STEP 5: REGULAR SESSION EXECUTION, NLP & CELERY LIFECYCLE (SPRINT 3 & 4) ---
    regular_telemetry = {
        "session_id": regular_recipe.session_id,
        "patient_id": patient_id,
        "ambient_snr_avg_dbfs": -30.0,
        "tutor_context_tags": ["DORMIO_BIEN"],
        "events": [
            {
                "activity_id": "ACT_01",
                "hardware_used": "V-M",
                "attempt": 1,
                "status": "VALID_RESPONSE",
                "tra_sec": 2.1,
                "ipf_score": 95.0,
                "raw_transcription_utterance": "la luna brilla",
            },
            {
                "activity_id": "ACT_02",
                "hardware_used": "T-S",
                "attempt": 1,
                "status": "VALID_RESPONSE",
                "tra_sec": 1.5,
                "is_correct": True,
            },
        ],
        "minigames_triggered": 0,
    }

    # NLP Engine Metrics
    nlp_engine = NLPEngine()
    nlp_res = nlp_engine.analyze_speech(["la luna brilla"])
    assert nlp_res["lme"] == 3.0
    assert nlp_res["rtl"] == 1.0

    # Async Celery Task execution
    reg_record = TelemetryLogRecord(
        session_id=regular_recipe.session_id,
        patient_id=patient_id,
        raw_log=regular_telemetry,
        status="RECEIVED",
    )

    def mock_get_multi(model, pk):
        if getattr(model, "__tablename__", "") == "telemetry_logs":
            return reg_record
        if getattr(model, "__tablename__", "") == "patients_state":
            return patient_state
        return None

    mock_session.get.side_effect = mock_get_multi
    mock_scalars = MagicMock()
    mock_scalars.all.return_value = []
    mock_scalars.first.return_value = None
    mock_result = MagicMock()
    mock_result.scalars.return_value = mock_scalars
    mock_session.execute.return_value = mock_result

    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_session
    mock_cm.__aexit__.return_value = None

    with patch("src.workers.tasks.AsyncSessionLocal", return_value=mock_cm):
        task_output = await async_process_telemetry(regular_recipe.session_id)
        assert task_output["session_id"] == regular_recipe.session_id
        assert task_output["clinical_evaluation"]["level_change"] in ("MAINTAIN", "PROMOTE")
        assert task_output["computed_metrics"]["lme"] == 3.0

    # --- STEP 6: LEITNER SPACED REPETITION PROGRESSION & REGRESSION (SPRINT 4) ---
    srs_service = SpacedRepetitionService(mock_session)
    srs_service.repo.get_due_items = AsyncMock(return_value=[])
    srs_service.repo.schedule_atom = AsyncMock()
    srs_service.repo.update_status = AsyncMock()

    base_time = datetime(2026, 10, 20, 10, 0, tzinfo=timezone.utc)
    # 1. Enqueue brand new mastered phoneme -> 24H
    mastery_events = [
        {
            "activity_id": "ATOM_L3_01",
            "hardware_used": "V-M",
            "expected_phonemes": ["s", "a", "p", "o"],
            "ipf_score": 95.0,
            "tra_sec": 2.5,
        }
    ]
    updates_new = await srs_service.update_spaced_repetition(patient_id, mastery_events, base_time)
    assert len(updates_new) == 1
    assert updates_new[0]["action"] == "ENQUEUED_24H"
    assert updates_new[0]["phoneme"] == "s"

    # 2. Progression: Item already due at 24H progresses to 72H
    from src.models.spaced_repetition import SpacedRepetitionItem
    due_24h_item = SpacedRepetitionItem(
        item_id=1,
        patient_id=patient_id,
        atom_id="ATOM_L3_01",
        target_phoneme="s",
        interval_stage="24H",
        scheduled_for=base_time,
        status="PENDING",
    )
    srs_service.repo.get_due_items = AsyncMock(return_value=[due_24h_item])
    updates_prog = await srs_service.update_spaced_repetition(patient_id, mastery_events, base_time)
    assert len(updates_prog) == 1
    assert updates_prog[0]["action"] == "PROMOTED"
    assert updates_prog[0]["new_stage"] == "72H"

    # 3. Regression: Item fails review (IPF < 60%) -> Resets to 24H
    regression_events = [
        {
            "activity_id": "ATOM_L3_01",
            "hardware_used": "V-M",
            "expected_phonemes": ["s", "a", "p", "o"],
            "ipf_score": 40.0,
            "tra_sec": 4.5,
        }
    ]
    updates_reg = await srs_service.update_spaced_repetition(patient_id, regression_events, base_time)
    assert len(updates_reg) == 1
    assert updates_reg[0]["action"] == "RESET_TO_24H"

    # --- STEP 7: CLINICAL INERTIA INVARIANT (SPRINT 4) ---
    reasoner = ClinicalReasonerService()

    # 1 bad day: no demote
    res_1 = reasoner.evaluate_session(
        session_id="SES_BAD_01",
        patient_id=patient_id,
        current_level=3,
        consecutive_deficitary_count=0,
        active_lag_tickets=[],
        tutor_tags=["DORMIO_BIEN"],
        aggregated_metrics={"ipf_avg": 30.0, "icr": 35.0, "tra_avg": 5.5},
        nlp_metrics={"lme": 1.5, "rtl": 0.5, "utterances": ["apo"]},
        historical_memories=[],
    )
    assert res_1.clinical_evaluation.level_change == LevelChange.MAINTAIN
    assert res_1.clinical_evaluation.assigned_level_effective == 3
    assert res_1.clinical_evaluation.consecutive_deficitary_sessions == 1

    # Illness tag: ignores deficit
    res_illness = reasoner.evaluate_session(
        session_id="SES_ILL_01",
        patient_id=patient_id,
        current_level=3,
        consecutive_deficitary_count=2,
        active_lag_tickets=[],
        tutor_tags=["ENFERMO", "FIEBRE"],
        aggregated_metrics={"ipf_avg": 25.0, "icr": 30.0, "tra_avg": 6.0},
        nlp_metrics={"lme": 1.0, "rtl": 0.5, "utterances": []},
        historical_memories=[],
    )
    assert res_illness.clinical_evaluation.level_change == LevelChange.MAINTAIN
    # Deficit counter must remain at 2
    assert res_illness.clinical_evaluation.consecutive_deficitary_sessions == 2

    # 3 consecutive bad days without illness: DEMOTE
    res_3 = reasoner.evaluate_session(
        session_id="SES_BAD_03",
        patient_id=patient_id,
        current_level=3,
        consecutive_deficitary_count=2,
        active_lag_tickets=[],
        tutor_tags=["DORMIO_BIEN"],
        aggregated_metrics={"ipf_avg": 20.0, "icr": 25.0, "tra_avg": 6.5},
        nlp_metrics={"lme": 1.0, "rtl": 0.5, "utterances": []},
        historical_memories=[],
    )
    assert res_3.clinical_evaluation.level_change == LevelChange.DEMOTE
    assert res_3.clinical_evaluation.assigned_level_effective == 2
    # Upon demote, deficit counter resets to 0 in the new level
    assert res_3.clinical_evaluation.consecutive_deficitary_sessions == 0


@pytest.mark.asyncio
async def test_live_fastapi_endpoints_across_all_sprints(client: AsyncClient):
    """
    Validates REST API routes exposed across Sprints 1 to 5.
    """
    # 1. Health check
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

    # 2. Start diagnostic session
    resp_diag = await client.post("/api/v1/diagnostic/start", json={"patient_id": "PAT_001", "age_years": 7.0})
    assert resp_diag.status_code == 201
    data_diag = resp_diag.json()
    assert data_diag["mode"] == "DIAGNOSTIC"
    assert data_diag["assigned_level"] == 4
    assert data_diag["max_duration_sec"] == 600

    # 3. Regular session recipe compilation
    resp_recipe = await client.get("/api/v1/sessions/recipe/PAT_001")
    assert resp_recipe.status_code == 200
    data_recipe = resp_recipe.json()
    assert data_recipe["patient_id"] == "PAT_001"
    assert data_recipe["mode"] == "REGULAR_LESSON"
    assert len(data_recipe["activities"]) >= 1

    # 4. Telemetry submission
    telemetry_payload = {
        "session_id": "SES_TEST_LIVE_01",
        "patient_id": "PAT_001",
        "start_time_unix": 1792198000,
        "end_time_unix": 1792198650,
        "termination_reason": "COMPLETED_NORMALLY",
        "ambient_snr_avg_dbfs": -30.0,
        "tutor_context_tags": ["DORMIO_BIEN"],
        "events": [
            {
                "activity_id": "ACT_01",
                "hardware_used": "V-M",
                "attempt": 1,
                "status": "VALID_RESPONSE",
                "tra_sec": 2.0,
                "ipf_score": 90.0,
            }
        ],
    }
    resp_tel = await client.post("/api/v1/telemetry/submit", json=telemetry_payload)
    assert resp_tel.status_code == 202
    assert resp_tel.json()["status"] == "RECEIVED"

    # 5. Latest report
    resp_rep = await client.get("/api/v1/patients/PAT_001/report/latest")
    assert resp_rep.status_code == 200
    assert "report_markdown" in resp_rep.json()
    assert len(resp_rep.json()["report_markdown"]) > 50
