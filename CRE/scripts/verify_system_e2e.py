#!/usr/bin/env python3
"""
Appfasia CRE (cortex-service) - End-to-End System Verification CLI
Audits and verifies the complete clinical control plane across Sprints 1 to 5.
"""

import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from unittest.mock import AsyncMock, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Schemas
from src.schemas.common import LevelChange, SessionMode
from src.schemas.session_recipe import SessionRecipeSchema
from src.schemas.telemetry_log import TelemetryLogSchema
from src.schemas.clinical_evaluation import ClinicalEvaluationOutputSchema

# Models
from src.models.atom import ResourceAtom
from src.models.patient_state import PatientState
from src.models.telemetry_log import TelemetryLogRecord

# Services
from src.services.nlp_engine import NLPEngine
from src.services.metrics_aggregator import MetricsAggregator
from src.services.clinical_reasoner import ClinicalReasonerService
from src.services.embedding_service import EmbeddingService
from src.services.spaced_repetition_service import SpacedRepetitionService
from src.services.recipe_compiler import SessionRecipeCompiler
from src.services.diagnostic_service import DiagnosticService


def log_header(title: str):
    print("\n" + "=" * 70)
    print(f" [*] {title}")
    print("=" * 70)


def log_step(name: str, passed: bool, detail: str = ""):
    status = "[PASS]" if passed else "[FAIL]"
    print(f"  {status} {name}")
    if detail:
        print(f"         {detail}")


async def run_e2e_verification():
    start_total = time.perf_counter()
    print("Iniciando Verificacion Integral de Appfasia CRE (Sprints 1 a 5)...")

    # -------------------------------------------------------------
    # SPRINT 1: CONTRATOS ESTRICTOS & SCHEMAS PYDANTIC V2
    # -------------------------------------------------------------
    log_header("SPRINT 1: Contratos Estrictos & Schemas Pydantic v2")
    try:
        from src.core.config import settings
        with open(settings.MOCK_DATA_DIR / "session_recipe_regular.json", "r") as f:
            recipe_raw = json.load(f)
        recipe_model = SessionRecipeSchema(**recipe_raw)
        log_step("SessionRecipeSchema (Regular)", True, f"ID: {recipe_model.session_id}, Actividades: {len(recipe_model.activities)}")

        with open(settings.MOCK_DATA_DIR / "session_recipe_diagnostic.json", "r") as f:
            diag_raw = json.load(f)
        diag_model = SessionRecipeSchema(**diag_raw)
        log_step("SessionRecipeSchema (Diagnostic)", True, f"ID: {diag_model.session_id}, Reglas: {diag_model.diagnostic_rules.max_interactions} max interacciones")

        with open(settings.MOCK_DATA_DIR / "telemetry_log_valid.json", "r") as f:
            telemetry_raw = json.load(f)
        telemetry_model = TelemetryLogSchema(**telemetry_raw)
        log_step("TelemetryLogSchema", True, f"ID: {telemetry_model.session_id}, Eventos: {len(telemetry_model.events)}")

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
            "parent_report_markdown": "# Reporte\nProgreso optimo.",
            "rag_summary_text": "Sesion completada con exito.",
        }
        eval_model = ClinicalEvaluationOutputSchema(**eval_data)
        log_step("ClinicalEvaluationOutputSchema", True, f"Nivel efectivo: {eval_model.clinical_evaluation.assigned_level_effective}")
    except Exception as e:
        log_step("Sprint 1 Schemas", False, str(e))
        return False

    # -------------------------------------------------------------
    # SPRINT 2: MODELOS ORM & PERSISTENCIA
    # -------------------------------------------------------------
    log_header("SPRINT 2: Modelos ORM & Capa de Persistencia")
    try:
        patient = PatientState(
            patient_id="PAT_TEST_VERIFY",
            current_level=2,
            consecutive_deficitary_count=0,
            active_lag_tickets=["p"],
        )
        assert patient.patient_id == "PAT_TEST_VERIFY"
        assert patient.current_level == 2
        log_step("PatientState ORM Model", True, "Atributos longitudinales verificados")

        atom = ResourceAtom(
            atom_id="ATOM_TEST_01",
            target_phoneme="p",
            suggested_level=2,
            semantic_category="animales",
            articulation_difficulty="BAJA",
            template="El_Nombrador",
            hardware="V-M",
            target_metric="IPF",
            config={"target_word": "Pato"},
        )
        assert atom.atom_id == "ATOM_TEST_01"
        log_step("ResourceAtom ORM Model", True, "Diccionario maestro fonoaudiologico verificado")
    except Exception as e:
        log_step("Sprint 2 ORM Models", False, str(e))
        return False

    # -------------------------------------------------------------
    # SPRINT 3: MOTOR NLP (SPACY) & AGREGADOR DE METRICAS
    # -------------------------------------------------------------
    log_header("SPRINT 3: Motor NLP en Espanol & Agregacion de Telemetria")
    try:
        nlp_engine = NLPEngine()
        utterances = ["el pato corre", "la casa bonita", "mama come manzana"]
        nlp_res = nlp_engine.analyze_speech(utterances)
        assert nlp_res["lme"] == 3.0
        assert 0.0 <= nlp_res["rtl"] <= 1.0
        log_step("NLPEngine (spaCy es_core_news_md)", True, f"LME: {nlp_res['lme']}, RTL: {nlp_res['rtl']}")

        sample_telemetry = {
            "session_id": "SES_AUDIT_01",
            "patient_id": "PAT_001",
            "ambient_snr_avg_dbfs": -32.5,
            "events": [
                {
                    "activity_id": "ACT_01",
                    "hardware_used": "T-S",
                    "attempt": 1,
                    "status": "VALID_RESPONSE",
                    "tra_sec": 1.5,
                    "is_correct": True,
                },
                {
                    "activity_id": "ACT_02",
                    "hardware_used": "V-M",
                    "attempt": 1,
                    "status": "VALID_RESPONSE",
                    "tra_sec": 2.2,
                    "ipf_score": 90.0,
                    "raw_transcription_utterance": "el pato",
                },
            ],
            "minigames_triggered": 0,
        }
        agg = MetricsAggregator.aggregate(sample_telemetry)
        assert agg.icr == 100.0
        assert agg.ipf_avg == 90.0
        assert agg.is_noisy_environment is False
        log_step("MetricsAggregator", True, f"IPF: {agg.ipf_avg}%, ICR: {agg.icr}%, TRA: {agg.tra_avg}s, SNR: {agg.ambient_snr_avg_dbfs} dBFS")
    except Exception as e:
        log_step("Sprint 3 NLP & Metrics", False, str(e))
        return False

    # -------------------------------------------------------------
    # SPRINT 4: RAZONADOR CLINICO LLM, INERCIA CLINICA & MEMORIA RAG
    # -------------------------------------------------------------
    log_header("SPRINT 4: Razonador Clinico LLM, Inercia & Memoria RAG")
    try:
        reasoner = ClinicalReasonerService()

        # Inercia 1 dia malo -> NO demociona
        res_1 = reasoner.evaluate_session(
            session_id="SES_BAD_01",
            patient_id="PAT_001",
            current_level=3,
            consecutive_deficitary_count=0,
            active_lag_tickets=[],
            tutor_tags=["DORMIO_BIEN"],
            aggregated_metrics={"ipf_avg": 35.0, "icr": 40.0, "tra_avg": 5.0},
            nlp_metrics={"lme": 1.5, "rtl": 0.5, "utterances": []},
            historical_memories=[],
        )
        assert res_1.clinical_evaluation.level_change == LevelChange.MAINTAIN
        log_step("Inercia Clinica (1 dia deficitario)", True, "Preserva Nivel 3 (MAINTAIN)")

        # Inercia etiqueta ENFERMO -> Ignora deficit
        res_ill = reasoner.evaluate_session(
            session_id="SES_ILL_01",
            patient_id="PAT_001",
            current_level=3,
            consecutive_deficitary_count=2,
            active_lag_tickets=[],
            tutor_tags=["ENFERMO", "FIEBRE"],
            aggregated_metrics={"ipf_avg": 20.0, "icr": 30.0, "tra_avg": 6.0},
            nlp_metrics={"lme": 1.0, "rtl": 0.5, "utterances": []},
            historical_memories=[],
        )
        assert res_ill.clinical_evaluation.level_change == LevelChange.MAINTAIN
        assert res_ill.clinical_evaluation.consecutive_deficitary_sessions == 2
        log_step("Inercia Clinica (Etiqueta ENFERMO)", True, "Ignora deficit y mantiene contador en 2")

        # 3 dias malos consecutivos -> DEMOTE
        res_3 = reasoner.evaluate_session(
            session_id="SES_BAD_03",
            patient_id="PAT_001",
            current_level=3,
            consecutive_deficitary_count=2,
            active_lag_tickets=[],
            tutor_tags=[],
            aggregated_metrics={"ipf_avg": 20.0, "icr": 25.0, "tra_avg": 6.5},
            nlp_metrics={"lme": 1.0, "rtl": 0.5, "utterances": []},
            historical_memories=[],
        )
        assert res_3.clinical_evaluation.level_change == LevelChange.DEMOTE
        assert res_3.clinical_evaluation.assigned_level_effective == 2
        log_step("Inercia Clinica (3 dias deficitarios)", True, "Autoriza descenso a Nivel 2 (DEMOTE)")

        # Embeddings RAG
        emb_service = EmbeddingService()
        vec = emb_service.generate_embedding("Paciente Lucas presenta evolucion positiva en fonema bilabial.")
        assert len(vec) == 768
        norm = sum(x * x for x in vec) ** 0.5
        assert abs(norm - 1.0) < 1e-3
        log_step("EmbeddingService (Gemini text-embedding-004)", True, "Vector unitario de 768 dimensiones generado")
    except Exception as e:
        log_step("Sprint 4 LLM & RAG", False, str(e))
        return False

    # -------------------------------------------------------------
    # SPRINT 5: COMPILADOR DE RECETAS & MODO DIAGNOSTICO
    # -------------------------------------------------------------
    log_header("SPRINT 5: Compilador Dinamico & Modo Diagnostico (Piso y Techo)")
    try:
        mock_db = AsyncMock()
        mock_db.add = MagicMock()
        mock_db.flush = AsyncMock()
        mock_db.commit = AsyncMock()

        diag_service = DiagnosticService(mock_db)

        # Calculo de nivel inicial por edad
        lvl_start = diag_service.calculate_starting_level(3.5)
        assert lvl_start == 3
        log_step("Algoritmo Basal & Ceiling (Nivel Inicial)", True, f"Edad 3.5 anos -> Nivel inicial {lvl_start}")

        # Pre-test diagnosico un-scaffolded
        atom_d = ResourceAtom(
            atom_id="ATOM_DIAG_01",
            target_phoneme="k",
            suggested_level=3,
            semantic_category="hogar",
            articulation_difficulty="MEDIA",
            template="El_Nombrador",
            hardware="V-M",
            target_metric="IPF",
            config={"target_word": "Casa", "scaffolding_audio_url": "assets/audio/hints/pista.mp3"},
        )
        diag_service.dict_repo.list_atoms = AsyncMock(return_value=[atom_d])
        diag_service.patient_repo.create_or_init = AsyncMock()
        diag_service.recipe_repo.save_recipe = AsyncMock()

        diag_recipe = await diag_service.start_diagnostic("PAT_LUCAS_CLI", 3.5)
        assert diag_recipe.mode == SessionMode.DIAGNOSTIC
        assert diag_recipe.max_duration_sec == 600
        assert "scaffolding_audio_url" not in diag_recipe.activities[0].config
        assert diag_recipe.diagnostic_rules.max_interactions == 15
        log_step("Receta Diagnostica Un-scaffolded", True, f"ID: {diag_recipe.session_id}, Reglas: 15 max interacciones")

        # Post-test resolucion de discrepancia motora
        motor_raw_log = {
            "session_id": diag_recipe.session_id,
            "patient_id": "PAT_LUCAS_CLI",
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
                    "tra_sec": 2.5,
                    "ipf_score": 35.0,
                    "raw_transcription_utterance": "asa",
                },
            ],
        }
        rec = TelemetryLogRecord(
            session_id=diag_recipe.session_id,
            patient_id="PAT_LUCAS_CLI",
            raw_log=motor_raw_log,
            status="RECEIVED",
        )
        diag_service.telemetry_repo.get_by_session_id = AsyncMock(return_value=rec)
        patient_diag_state = PatientState(
            patient_id="PAT_LUCAS_CLI",
            current_level=3,
            consecutive_deficitary_count=0,
            active_lag_tickets=[],
        )
        diag_service.patient_repo.get_by_id = AsyncMock(return_value=patient_diag_state)
        diag_service.patient_repo.update_clinical_state = AsyncMock()
        diag_service.memory_repo.add_memory = AsyncMock()

        diag_result = await diag_service.evaluate_diagnostic_session(diag_recipe.session_id)
        assert diag_result.clinical_evaluation.lag_tickets_emitted is True
        assert set(diag_result.clinical_evaluation.target_lag_phonemes) == {"p", "t", "k"}
        log_step("Resolucion Discrepancia Motora", True, "Emite Lag Tickets [p, t, k] sin degradar nivel comprensivo")

        # Compilador de receta regular con dosificacion AAP y remediacion
        compiler = SessionRecipeCompiler(mock_db)
        patient_diag_state.active_lag_tickets = ["p", "t", "k"]
        compiler.patient_repo.get_by_id = AsyncMock(return_value=patient_diag_state)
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

        regular_rec = await compiler.compile_recipe("PAT_LUCAS_CLI")
        assert regular_rec.assigned_level == 3
        assert regular_rec.max_duration_sec == 1080  # AAP L3 dosage
        assert any(act.is_lag_ticket_remediation for act in regular_rec.activities)
        assert regular_rec.narrative.theme == "Aventura_Espacial"
        log_step("SessionRecipeCompiler", True, f"Dosificacion AAP: {regular_rec.max_duration_sec}s, Tema: {regular_rec.narrative.theme}, Remediacion: Si")
    except Exception as e:
        log_step("Sprint 5 Compiler & Diagnostic", False, str(e))
        return False

    elapsed = time.perf_counter() - start_total
    log_header("AUDITORIA FINAL COMPLETADA")
    print(f" [PASS] Todos los sistemas del CRE (Sprints 1 a 5) verificados al 100% en {elapsed:.2f}s.")
    print("=" * 70 + "\n")
    return True


if __name__ == "__main__":
    success = asyncio.run(run_e2e_verification())
    sys.exit(0 if success else 1)
