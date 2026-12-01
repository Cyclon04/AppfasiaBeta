from datetime import datetime, timezone
import io
import json
import math
from unittest.mock import MagicMock
import pytest
from src.api.v1.audio import calculate_positional_phoneme_ipf, spanish_word_to_phonemes
from src.models.atom import ResourceAtom
from src.schemas.clinical_evaluation import (
    ClinicalEvaluationOutputSchema,
    ClinicalEvaluationSummary,
    ComputedMetrics,
)
from src.schemas.common import LevelChange
from src.services.clinical_reasoner import ClinicalReasonerService
from src.services.embedding_service import EmbeddingService
from src.services.metrics_aggregator import MetricsAggregator
from src.services.recipe_compiler import SessionRecipeCompiler
from src.services.spaced_repetition_service import SpacedRepetitionService
from src.workers.celery_app import _derive_result_backend_url


def test_guardrails_restore_effective_level_and_preserve_spacy_metrics():
    """
    Regression test: When LLM outputs DEMOTE + assigned_level_effective < current_level on
    a 1st bad day or with exogenous tags, _apply_clinical_guardrails MUST restore BOTH
    level_change = MAINTAIN and assigned_level_effective = current_level, and keep spaCy LME/RTL.
    """
    llm_hallucinated = ClinicalEvaluationOutputSchema(
        session_id="WRONG_SES",
        patient_id="WRONG_PAT",
        computed_metrics=ComputedMetrics(lme=9.9, rtl=0.99, icg=70.0, iac=75.0),
        clinical_evaluation=ClinicalEvaluationSummary(
            level_change=LevelChange.DEMOTE,
            assigned_level_effective=1,
            consecutive_deficitary_sessions=3,
            lag_tickets_emitted=False,
            target_lag_phonemes=[],
        ),
        parent_report_markdown="# Reporte de Progreso Fonoaudiologico\nContenido",
        rag_summary_text="Resumen",
    )

    guarded = ClinicalReasonerService._apply_clinical_guardrails(
        evaluation=llm_hallucinated,
        session_id="SES_REAL_01",
        patient_id="PAT_REAL_01",
        current_level=3,
        consecutive_deficitary_count=1,
        tutor_tags=["CANSANCIO", "MAL_SUENO"],
        aggregated_metrics={"is_noisy_environment": False},
        nlp_metrics={"lme": 2.5, "rtl": 0.67},
    )

    assert guarded.session_id == "SES_REAL_01"
    assert guarded.patient_id == "PAT_REAL_01"
    assert guarded.computed_metrics.lme == 2.5
    assert guarded.computed_metrics.rtl == 0.67
    assert guarded.clinical_evaluation.level_change == LevelChange.MAINTAIN
    assert guarded.clinical_evaluation.assigned_level_effective == 3
    assert guarded.clinical_evaluation.consecutive_deficitary_sessions == 1


def test_zero_percent_ipf_is_recognized_as_deficitary():
    reasoner = ClinicalReasonerService()
    res = reasoner.evaluate_session(
        session_id="SES_ZERO_01",
        patient_id="PAT_001",
        current_level=3,
        consecutive_deficitary_count=2,
        active_lag_tickets=[],
        tutor_tags=[],
        aggregated_metrics={
            "ipf_avg": 0.0,
            "icr": 85.0,
            "tra_avg": 3.5,
            "total_voice_events": 2,
            "total_receptive_events": 2,
            "failed_phonemes": ["rr"],
        },
        nlp_metrics={"lme": 1.0, "rtl": 1.0, "utterances": ["peo"]},
        historical_memories=[],
    )
    assert res.clinical_evaluation.level_change == LevelChange.DEMOTE
    assert res.clinical_evaluation.assigned_level_effective == 2
    assert res.clinical_evaluation.lag_tickets_emitted is True
    assert res.clinical_evaluation.target_lag_phonemes == ["rr"]


def test_metrics_aggregator_zero_penalty_timeouts_and_unique_receptive_icr():
    telemetry = {
        "session_id": "SES_AGG_01",
        "patient_id": "PAT_001",
        "ambient_snr_avg_dbfs": -32.0,
        "events": [
            # Activity 1: T-S failed on attempt 1, succeeded on attempt 2 -> 1 unique activity, 0 first-attempt success
            {"activity_id": "ACT_01", "hardware_used": "T-S", "attempt": 1, "status": "VALID_RESPONSE", "tra_sec": 2.0, "is_correct": False},
            {"activity_id": "ACT_01", "hardware_used": "T-S", "attempt": 2, "status": "VALID_RESPONSE", "tra_sec": 1.8, "is_correct": True},
            # Activity 2: T-S succeeded on attempt 1 -> 1 unique activity, 1 first-attempt success
            {"activity_id": "ACT_02", "hardware_used": "T-S", "attempt": 1, "status": "VALID_RESPONSE", "tra_sec": 1.5, "is_correct": True},
            # Activity 3: TIMEOUT must NOT penalize ICR or IPF
            {"activity_id": "ACT_03", "hardware_used": "T-S", "attempt": 1, "status": "TIMEOUT", "tra_sec": 6.0},
            {"activity_id": "ACT_04", "hardware_used": "V-M", "attempt": 1, "status": "NULL_ATTEMPT", "tra_sec": 8.0, "ipf_score": 0.0},
            # Minigame event must be excluded from clinical metrics
            {"activity_id": "MINI_01", "hardware_used": "T-A", "attempt": 1, "status": "VALID_RESPONSE", "tra_sec": 1.0, "is_correct": True, "is_minigame": True},
        ],
    }
    agg = MetricsAggregator.aggregate(telemetry)
    assert agg.total_receptive_events == 2
    assert agg.icr == 50.0
    assert agg.total_voice_events == 0
    assert agg.timeout_or_null_events == 2


def test_embedding_ngram_semantic_similarity():
    svc = EmbeddingService()
    v1 = svc._generate_deterministic_vector("Rezago articulatorio en fonema vibrante multiple rr con palabra perro")
    v2 = svc._generate_deterministic_vector("Dificultad en fonema rr al pronunciar perro en sesion")
    v3 = svc._generate_deterministic_vector("Comprension pragmatica de metaforas abstractas completada")

    sim_related = sum(a * b for a, b in zip(v1, v2))
    sim_unrelated = sum(a * b for a, b in zip(v1, v3))
    assert math.isclose(sum(x * x for x in v1), 1.0, rel_tol=1e-3)
    assert sim_related > 0.45
    assert sim_related > sim_unrelated + 0.25


def test_celery_redis_url_derivation_preserves_ports_ending_in_zero():
    assert _derive_result_backend_url("redis://localhost:6370") == "redis://localhost:6370/1"
    assert _derive_result_backend_url("redis://redis-broker:6379/0") == "redis://redis-broker:6379/1"
    assert _derive_result_backend_url("redis://redis-broker:6379/2") == "redis://redis-broker:6379/2"


def test_positional_phoneme_ipf_and_g2p():
    assert spanish_word_to_phonemes("Perro") == ["p", "e", "rr", "o"]
    assert spanish_word_to_phonemes("Coche") == ["k", "o", "ch", "e"]
    # Repeated phonemes: saying only "ma" for "mama" (2 of 4 phonemes) must be 50%, NOT 100%!
    assert calculate_positional_phoneme_ipf(["m", "a", "m", "a"], ["m", "a"]) == 50.0
    assert calculate_positional_phoneme_ipf(["p", "e", "rr", "o"], ["p", "e", "rr", "o"]) == 100.0


@pytest.mark.asyncio
async def test_srs_resolves_real_atom_id_and_ignores_timeouts(real_db_session):
    from src.repositories.patient_state_repository import PatientStateRepository

    p_repo = PatientStateRepository(real_db_session)
    await p_repo.create_or_init("PAT_SRS_REAL", current_level=4)

    srs = SpacedRepetitionService(real_db_session)
    recipe_activities = [
        {
            "activity_id": "ACT_01",
            "atom_id": "ATOM_L4_01",
            "config": {"target_word": "Perro", "target_phoneme": "rr"},
        }
    ]
    events = [
        {
            "activity_id": "ACT_01",
            "hardware_used": "V-M",
            "status": "VALID_RESPONSE",
            "expected_phonemes": ["p", "e", "rr", "o"],
            "ipf_score": 92.0,
            "tra_sec": 2.4,
        },
        {
            "activity_id": "ACT_01",
            "hardware_used": "V-M",
            "status": "TIMEOUT",
            "expected_phonemes": ["p", "e", "rr", "o"],
            "ipf_score": None,
            "tra_sec": 6.0,
        },
    ]
    now = datetime.now(timezone.utc)
    updates = await srs.update_spaced_repetition(
        patient_id="PAT_SRS_REAL",
        events=events,
        base_time=now,
        recipe_activities=recipe_activities,
    )
    assert len(updates) == 1
    assert updates[0]["action"] == "ENQUEUED_24H"
    assert updates[0]["atom_id"] == "ATOM_L4_01"
    assert updates[0]["phoneme"] == "rr"


@pytest.mark.asyncio
async def test_guardian_ownership_isolation_and_milestone_probes(client_with_db, real_db_session):
    # Seed dictionary atoms including a /rr/ atom and a minigame atom
    real_db_session.add_all(
        [
            ResourceAtom(
                atom_id="ATOM_L2_01",
                target_phoneme="k",
                suggested_level=2,
                semantic_category="hogar",
                articulation_difficulty="MEDIA",
                template="El_Nombrador",
                hardware="V-M",
                target_metric="IPF",
                config={"target_word": "Casa", "expected_phonemes": ["k", "a", "s", "a"]},
            ),
            ResourceAtom(
                atom_id="ATOM_L4_01",
                target_phoneme="rr",
                suggested_level=4,
                semantic_category="animales",
                articulation_difficulty="ALTA",
                template="El_Nombrador",
                hardware="V-M",
                target_metric="IPF",
                config={"target_word": "Perro", "expected_phonemes": ["p", "e", "rr", "o"]},
            ),
            ResourceAtom(
                atom_id="ATOM_MINI_01",
                target_phoneme="rescate",
                suggested_level=2,
                semantic_category="animales",
                articulation_difficulty="BAJA",
                template="Rescate_del_Avatar",
                hardware="T-A",
                target_metric="ICR",
                config={"items_count": 3},
            ),
        ]
    )
    await real_db_session.commit()

    # Guardian A creates a child
    reg_a = await client_with_db.post(
        "/api/v1/auth/register",
        json={"email": "guardian.a@appfasia.org", "password": "PasswordA123", "full_name": "Tutor A"},
    )
    headers_a = {"Authorization": f"Bearer {reg_a.json()['access_token']}"}
    child_res = await client_with_db.post(
        "/api/v1/patients/",
        json={"first_name": "Valeria", "last_name": "Ruiz", "initial_level": 2},
        headers=headers_a,
    )
    patient_id = child_res.json()["patient_id"]

    # Guardian B attempts to access Guardian A's child -> 403 Forbidden
    reg_b = await client_with_db.post(
        "/api/v1/auth/register",
        json={"email": "guardian.b@appfasia.org", "password": "PasswordB123", "full_name": "Tutor B"},
    )
    headers_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}
    forbidden_res = await client_with_db.get(f"/api/v1/patients/{patient_id}/dashboard", headers=headers_b)
    assert forbidden_res.status_code == 403

    # Guardian A submits a Milestone Probe ("Dijo perro hoy") + exogenous tag
    note_res = await client_with_db.post(
        f"/api/v1/patients/{patient_id}/tutor-note",
        json={"tags": ["CANSANCIO"], "milestones": ["Dijo perro muy claro hoy"]},
        headers=headers_a,
    )
    assert note_res.status_code == 200
    assert note_res.json()["recorded_milestones"] == ["Dijo perro muy claro hoy"]

    # Compile recipe: must include Milestone Probe ATOM_L4_01, exclude ATOM_MINI_01, personalize intro, and synthesize fallback_ts_options
    recipe_res = await client_with_db.get(f"/api/v1/sessions/recipe/{patient_id}", headers=headers_a)
    assert recipe_res.status_code == 200
    recipe = recipe_res.json()
    atom_ids = [a["atom_id"] for a in recipe["activities"]]
    assert "ATOM_L4_01" in atom_ids
    assert "ATOM_MINI_01" not in atom_ids
    assert "Valeria" in recipe["narrative"]["avatar_intro_tts"]
    assert any(a["is_milestone_probe"] for a in recipe["activities"])
    for act in recipe["activities"]:
        if act["hardware"] == "V-M":
            assert len(act["config"].get("fallback_ts_options", [])) >= 2


@pytest.mark.asyncio
async def test_audio_evaluate_endpoint_and_uploads_mount(client_with_db):
    fake_wav = b"RIFF" + b"\x10\x27" * 200
    files = {"audio_file": ("attempt.wav", io.BytesIO(fake_wav), "audio/wav")}
    data = {
        "target_word": "Mama",
        "expected_phonemes_json": '["m", "a", "m", "a"]',
        "utterance_hint": "ma",
        "session_id": "SES_EVAL_AUD_01",
        "patient_id": "PAT_001",
        "activity_id": "ACT_01",
    }
    res = await client_with_db.post("/api/v1/audio/evaluate", data=data, files=files)
    assert res.status_code == 200
    body = res.json()
    assert body["ipf_score"] == 50.0
    assert body["is_success"] is False
    assert body["raw_transcription_utterance"] == "ma"
    assert body["detected_phonemes"] == ["m", "a"]
    assert body["storage_uri"].startswith("/api/v1/audio/recordings/PAT_001/")

    # Verify uploaded audio URI is served via authenticated endpoint (200 OK)
    dl_res = await client_with_db.get(body["storage_uri"])
    assert dl_res.status_code == 200

    # Verify frontend contract: expected_phonemes alias + min_ipf_threshold + is_success=True
    files_ok = {"audio_file": ("boca.webm", io.BytesIO(fake_wav), "audio/webm;codecs=opus")}
    data_ok = {
        "target_word": "Boca",
        "expected_phonemes": '["b", "o", "k", "a"]',
        "min_ipf_threshold": "80.0",
        "utterance_hint": "boca",
        "session_id": "SES_EVAL_AUD_02",
        "patient_id": "PAT_001",
        "activity_id": "ACT_02",
    }
    res_ok = await client_with_db.post("/api/v1/audio/evaluate", data=data_ok, files=files_ok)
    assert res_ok.status_code == 200
    body_ok = res_ok.json()
    assert body_ok["ipf_score"] == 100.0
    assert body_ok["is_success"] is True
    assert body_ok["raw_transcription_utterance"] == "boca"
