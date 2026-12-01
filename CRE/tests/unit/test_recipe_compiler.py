from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
import pytest
from src.models.atom import ResourceAtom
from src.models.patient_state import PatientState
from src.models.spaced_repetition import SpacedRepetitionItem
from src.schemas.common import SessionMode
from src.services.recipe_compiler import SessionRecipeCompiler


@pytest.fixture
def mock_session():
    session = AsyncMock()
    session.add = MagicMock()
    session.add_all = MagicMock()
    session.flush = AsyncMock()
    session.commit = AsyncMock()
    return session


@pytest.mark.asyncio
async def test_compiler_dosage_durations():
    # Test AAP dosage durations mapped to levels
    durations = SessionRecipeCompiler.DOSAGE_DURATIONS
    assert durations[1] == 720
    assert durations[2] == 720
    assert durations[3] == 1080
    assert durations[4] == 1500
    assert durations[5] == 1500


@pytest.mark.asyncio
async def test_compile_recipe_basic_flow(mock_session):
    compiler = SessionRecipeCompiler(mock_session)

    # Mock patient state level 2
    mock_patient = PatientState(
        patient_id="PAT_TEST_COMP",
        current_level=2,
        consecutive_deficitary_count=0,
        active_lag_tickets=[],
    )
    compiler.patient_repo.get_by_id = AsyncMock(return_value=mock_patient)
    compiler.srs_repo.get_due_items = AsyncMock(return_value=[])

    mock_atom = ResourceAtom(
        atom_id="ATOM_L2_01",
        target_phoneme="k",
        suggested_level=2,
        semantic_category="hogar",
        articulation_difficulty="MEDIA",
        template="El_Nombrador",
        hardware="V-M",
        target_metric="IPF",
        config={"target_word": "Casa"},
    )
    compiler.dict_repo.list_atoms = AsyncMock(return_value=[mock_atom])
    compiler.recipe_repo.save_recipe = AsyncMock()

    recipe = await compiler.compile_recipe(patient_id="PAT_TEST_COMP")

    assert recipe.patient_id == "PAT_TEST_COMP"
    assert recipe.assigned_level == 2
    assert recipe.max_duration_sec == 720
    assert recipe.mode == SessionMode.REGULAR_LESSON
    assert len(recipe.activities) >= 1
    assert recipe.narrative is not None
    assert recipe.narrative.theme == "Exploradores_Granja"
    assert recipe.contingency_minigame is not None
    compiler.recipe_repo.save_recipe.assert_awaited_once()


@pytest.mark.asyncio
async def test_compile_recipe_with_srs_and_lag_tickets(mock_session):
    compiler = SessionRecipeCompiler(mock_session)

    mock_patient = PatientState(
        patient_id="PAT_TEST_SRS",
        current_level=3,
        consecutive_deficitary_count=0,
        active_lag_tickets=["s"],
    )
    compiler.patient_repo.get_by_id = AsyncMock(return_value=mock_patient)

    # 1 SRS item due
    srs_item = SpacedRepetitionItem(
        item_id=1,
        patient_id="PAT_TEST_SRS",
        atom_id="ATOM_REV_01",
        target_phoneme="m",
        interval_stage="24H",
        scheduled_for=datetime.now(timezone.utc),
        status="PENDING",
    )
    compiler.srs_repo.get_due_items = AsyncMock(return_value=[srs_item])

    srs_atom = ResourceAtom(
        atom_id="ATOM_REV_01",
        target_phoneme="m",
        suggested_level=1,
        semantic_category="familia",
        articulation_difficulty="BAJA",
        template="El_Nombrador",
        hardware="V-M",
        target_metric="IPF",
        config={"target_word": "Mama"},
    )
    compiler.dict_repo.get_by_id = AsyncMock(return_value=srs_atom)

    # Remedial atom for lag ticket 's'
    lag_atom = ResourceAtom(
        atom_id="ATOM_REM_01",
        target_phoneme="s",
        suggested_level=2,
        semantic_category="animales",
        articulation_difficulty="MEDIA",
        template="El_Nombrador",
        hardware="V-M",
        target_metric="IPF",
        config={"target_word": "Sapo"},
    )
    compiler.dict_repo.list_atoms = AsyncMock(return_value=[lag_atom])
    compiler.recipe_repo.save_recipe = AsyncMock()

    recipe = await compiler.compile_recipe(patient_id="PAT_TEST_SRS")

    assert recipe.assigned_level == 3
    assert recipe.max_duration_sec == 1080
    assert recipe.narrative.theme == "Aventura_Espacial"

    # Verify lag remediation flag
    has_lag_remediation = any(act.is_lag_ticket_remediation for act in recipe.activities)
    assert has_lag_remediation is True


@pytest.mark.asyncio
async def test_compile_recipe_from_llm_next_session_plan(mock_session):
    from src.schemas.clinical_evaluation import NextSessionPlanSchema, PrescribedActivityBlueprint

    compiler = SessionRecipeCompiler(mock_session)
    mock_patient = PatientState(
        patient_id="PAT_LLM_PLAN",
        first_name="Lucas",
        current_level=3,
        consecutive_deficitary_count=0,
        active_lag_tickets=[],
    )
    compiler.patient_repo.get_by_id = AsyncMock(return_value=mock_patient)
    compiler.srs_repo.get_due_items = AsyncMock(return_value=[])
    compiler.dict_repo.list_atoms = AsyncMock(return_value=[])
    compiler.dict_repo.get_by_id = AsyncMock(return_value=None)
    compiler.recipe_repo.save_recipe = AsyncMock()

    llm_plan = NextSessionPlanSchema(
        clinical_focus_summary="Reforzar fonema /s/ y estructuracion de oraciones de 4 palabras.",
        narrative_theme="Viaje_Al_Bosque",
        narrative_intro_tts="Hola Lucas, hoy exploraremos el bosque de los sonidos.",
        narrative_outro_tts="Excelente mision en el bosque, Lucas.",
        prescribed_activities=[
            PrescribedActivityBlueprint(
                template="El_Nombrador",
                target_metric="IPF",
                target_phoneme="s",
                is_lag_remediation=True,
                target_word="Sapo",
                distractor_words=["Pato", "Gato"],
                custom_scaffolding_hint="Empieza con el sonido sss de sapo",
            ),
            PrescribedActivityBlueprint(
                template="El_Identificador",
                target_metric="ICR",
                target_phoneme="l",
                target_word="Luna",
                distractor_words=["Sol", "Casa"],
                custom_prompt_text="Busca donde esta la Luna",
            ),
            PrescribedActivityBlueprint(
                template="El_Constructor",
                target_metric="ICG",
                target_phoneme="sintaxis",
                sentence_words=["el", "sapo", "salta", "alto"],
                custom_prompt_text="Ordena la oracion: el sapo salta alto",
            ),
            PrescribedActivityBlueprint(
                template="El_Constructor",
                target_metric="ICR",
                target_phoneme="categorizacion",
                category_pair=["animales", "alimentos"],
            ),
            PrescribedActivityBlueprint(
                template="El_Identificador",
                target_metric="IAC",
                target_phoneme="pragmatica",
                pragmatic_question="Por que Lucas usa paraguas hoy?",
                pragmatic_correct_answer="Porque esta lloviendo",
                pragmatic_distractors=["Porque tiene sueno", "Porque es de noche"],
            ),
        ],
    )

    recipe = await compiler.compile_recipe(
        patient_id="PAT_LLM_PLAN",
        llm_plan=llm_plan,
    )

    assert len(recipe.activities) == 5
    templates = [a.template for a in recipe.activities]
    assert "El_Nombrador" in templates
    assert "El_Identificador" in templates
    assert "El_Constructor" in templates
    assert recipe.activities[0].is_lag_ticket_remediation is True
    assert recipe.activities[0].config["target_word"] == "Sapo"
    assert recipe.activities[0].config["display_image_url"] == "assets/img/sapo.png"
    assert len(recipe.activities[0].config["fallback_ts_options"]) >= 2
    assert len(recipe.activities[2].config["draggable_blocks"]) == 4
    assert len(recipe.activities[3].config["categories"]) == 2
    assert recipe.activities[4].target_metric == "IAC"
    assert recipe.narrative.theme == "Viaje_Al_Bosque"
    assert "Lucas" in recipe.narrative.avatar_intro_tts
    assert "bosque" in recipe.narrative.avatar_outro_tts
    # Custom prompt on El_Identificador should NOT attach mismatched static busca_*.mp3
    assert "audio_stimulus_url" not in recipe.activities[1].config
    compiler.recipe_repo.save_recipe.assert_awaited_once()


@pytest.mark.asyncio
async def test_diagnostic_and_daily_session_precompile_next_recipe_e2e(real_db_session):
    """
    Verifies coherency of the full closed loop against a real async SQLAlchemy session:
    1) Diagnostic evaluation generates next_session_plan & pre-compiles first regular recipe.
    2) get_or_compile_next_recipe serves that pre-compiled recipe (unconsumed).
    3) After daily session telemetry is processed, CRE generates a NEW next_session_plan
       and pre-compiles a fresh regular recipe persisted with dynamic ATOM_LLM_* atoms.
    4) get_or_compile_next_recipe serves the newly planned session.
    """
    from src.models.telemetry_log import TelemetryLogRecord
    from src.services.diagnostic_service import DiagnosticService
    from src.services.recipe_compiler import SessionRecipeCompiler
    from src.workers.tasks import async_process_telemetry

    patient_id = "PAT_001"
    diag_svc = DiagnosticService(real_db_session)
    diag_recipe = await diag_svc.start_diagnostic(patient_id=patient_id, age_years=4.5)

    real_db_session.add(
        TelemetryLogRecord(
            session_id=diag_recipe.session_id,
            patient_id=patient_id,
            raw_log={
                "session_id": diag_recipe.session_id,
                "patient_id": patient_id,
                "termination_reason": "COMPLETED_NORMALLY",
                "ambient_snr_avg_dbfs": -32.0,
                "events": [
                    {
                        "activity_id": "DIAG_01",
                        "hardware_used": "T-S",
                        "attempt": 1,
                        "status": "VALID_RESPONSE",
                        "tra_sec": 1.3,
                        "is_correct": True,
                    },
                    {
                        "activity_id": "DIAG_02",
                        "hardware_used": "V-M",
                        "attempt": 1,
                        "status": "VALID_RESPONSE",
                        "tra_sec": 2.2,
                        "ipf_score": 40.0,
                        "raw_transcription_utterance": "ato",
                    },
                ],
            },
            status="RECEIVED",
        )
    )
    await real_db_session.commit()

    # Step 1: Post-diagnostic evaluation must emit next_session_plan & pre-compile recipe #1
    diag_eval = await diag_svc.evaluate_diagnostic_session(diag_recipe.session_id)
    assert diag_eval.next_session_plan is not None
    assert len(diag_eval.next_session_plan.prescribed_activities) >= 4

    compiler = SessionRecipeCompiler(real_db_session)
    recipe_1 = await compiler.get_or_compile_next_recipe(patient_id=patient_id)
    assert recipe_1.mode == SessionMode.REGULAR_LESSON
    assert len(recipe_1.activities) >= 4
    # Dynamic atoms or dictionary atoms should all be materialized cleanly
    assert any(a.atom_id.startswith("ATOM_LLM_") or a.atom_id.startswith("ATOM_L") for a in recipe_1.activities)

    # Repeated calls while unconsumed return the exact same pre-compiled session_id
    recipe_1_again = await compiler.get_or_compile_next_recipe(patient_id=patient_id)
    assert recipe_1_again.session_id == recipe_1.session_id

    # Step 2: Simulate completing recipe_1 and running post-session CRE pipeline
    real_db_session.add(
        TelemetryLogRecord(
            session_id=recipe_1.session_id,
            patient_id=patient_id,
            raw_log={
                "session_id": recipe_1.session_id,
                "patient_id": patient_id,
                "start_time_unix": 1792200000,
                "end_time_unix": 1792200300,
                "termination_reason": "COMPLETED_NORMALLY",
                "ambient_snr_avg_dbfs": -33.0,
                "events": [
                    {
                        "activity_id": recipe_1.activities[0].activity_id,
                        "atom_id": recipe_1.activities[0].atom_id,
                        "hardware_used": recipe_1.activities[0].hardware,
                        "attempt": 1,
                        "status": "VALID_RESPONSE",
                        "tra_sec": 1.8,
                        "is_correct": True,
                        "ipf_score": 88.0 if recipe_1.activities[0].hardware == "V-M" else None,
                    }
                ],
            },
            status="RECEIVED",
        )
    )
    await real_db_session.commit()

    eval_dict = await async_process_telemetry(recipe_1.session_id)
    assert eval_dict.get("next_session_plan") is not None
    assert len(eval_dict["next_session_plan"]["prescribed_activities"]) >= 4

    # Step 3: Next fetch must serve the newly prescribed session (different session_id)
    recipe_2 = await compiler.get_or_compile_next_recipe(patient_id=patient_id)
    assert recipe_2.session_id != recipe_1.session_id
    assert len(recipe_2.activities) >= 4
