#!/usr/bin/env python3
"""
Appfasia CRE - Live Gemini API Verification Script
Tests real connectivity, embedding generation, clinical deliberation,
and clinical inertia guardrails against live Google Gemini endpoints.
"""
import sys
from pathlib import Path
import time

CRE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CRE_DIR))

from src.core.config import settings
from src.services.embedding_service import EmbeddingService
from src.services.clinical_reasoner import ClinicalReasonerService
from src.schemas.common import LevelChange


def test_1_live_embeddings():
    print("=" * 65)
    print("TEST 1: Live Gemini Embedding Generation (768 Dimensions)")
    print("=" * 65)
    print(f"Embedding model configured: {settings.GEMINI_EMBEDDING_MODEL}")
    
    t0 = time.time()
    service = EmbeddingService()
    sample_text = (
        "Paciente Lucas: Diagnostico de Afasia Expresiva infantil. "
        "Dificultades en discriminacion fonologica de pares minimos /p/-/b/."
    )
    vector = service.generate_embedding(sample_text)
    elapsed = time.time() - t0
    
    print(f"Generated Vector Dimension: {len(vector)}")
    print(f"Sample values (first 5): {vector[:5]}")
    print(f"Latency: {elapsed:.2f}s")
    
    # Assertions
    assert len(vector) == 768, f"Expected 768 dimensions, got {len(vector)}"
    assert service.client is not None, "GenAI Client was not initialized"
    print("TEST 1 PASSED: Embedding vector is active and pgvector-ready.\n")


def test_2_live_clinical_deliberation_promotion():
    print("=" * 65)
    print("TEST 2: Live Clinical Deliberation (Outstanding Progress -> Promotion)")
    print("=" * 65)
    print(f"Reasoning model configured: {settings.GEMINI_FLASH_LITE_MODEL}")
    
    reasoner = ClinicalReasonerService()
    assert reasoner.client is not None, "GenAI Client was not initialized in ClinicalReasoner"

    t0 = time.time()
    result = reasoner.evaluate_session(
        session_id="SES_LIVE_PROMO_01",
        patient_id="PAC_SOFIA_LIVE",
        current_level=2,
        consecutive_deficitary_count=0,
        active_lag_tickets=[],
        tutor_tags=["ATENTA", "ENTUSIASMADA"],
        aggregated_metrics={"ipf_avg": 94.2, "icr": 96.0, "tra_avg": 1.15},
        nlp_metrics={"lme": 3.4, "rtl": 0.85},
        historical_memories=[
            "Sesion previa: demostro gran motivacion con reforzadores visuales interactivos.",
            "Consolido fonemas oclusivos bilabiales /p/, /b/ y /m/ con alta precision."
        ],
    )
    elapsed = time.time() - t0
    
    print(f"Deliberation Latency: {elapsed:.2f}s")
    print(f"Assigned Level: {result.clinical_evaluation.assigned_level_effective}")
    print(f"Level Decision: {result.clinical_evaluation.level_change}")
    print(f"ICG (Indice Correccion Gramatical): {result.computed_metrics.icg}%")
    print(f"IAC (Indice Adecuacion Comunicativa): {result.computed_metrics.iac}%")
    print(f"Lag Tickets Emitted: {result.clinical_evaluation.lag_tickets_emitted}")
    print(f"RAG Vector Summary:\n  -> {result.rag_summary_text}")
    print("\nParent Report (First 250 characters):")
    print(f"  {result.parent_report_markdown[:250]}...")
    
    assert result.computed_metrics.icg > 0
    assert result.computed_metrics.iac > 0
    assert len(result.parent_report_markdown) > 50
    print("TEST 2 PASSED: Deliberative reasoning and parent report synthesized.\n")


def test_3_live_clinical_inertia_guardrail():
    print("=" * 65)
    print("TEST 3: Live Clinical Inertia & Guardrail (Fatigue vs Demotion)")
    print("=" * 65)
    
    reasoner = ClinicalReasonerService()
    t0 = time.time()
    result = reasoner.evaluate_session(
        session_id="SES_LIVE_TIRED_02",
        patient_id="PAC_MATEO_LIVE",
        current_level=3,
        consecutive_deficitary_count=2,  # Already had 2 deficit sessions
        active_lag_tickets=[],
        tutor_tags=["CANSADO", "FIEBRE_LEVE"],  # Tutor logged fatigue/illness
        aggregated_metrics={"ipf_avg": 42.0, "icr": 48.0, "tra_avg": 3.85},
        nlp_metrics={"lme": 1.1, "rtl": 0.30},
        historical_memories=["Nivel 3: Trabajo en oraciones de estructura SVO."],
    )
    elapsed = time.time() - t0
    
    print(f"Deliberation Latency: {elapsed:.2f}s")
    print(f"Level Decision: {result.clinical_evaluation.level_change}")
    print(f"Assigned Level: {result.clinical_evaluation.assigned_level_effective}")
    print(f"Consecutive Deficits: {result.clinical_evaluation.consecutive_deficitary_sessions}")
    print(f"Lag Tickets Emitted: {result.clinical_evaluation.lag_tickets_emitted}")
    print(f"RAG Vector Summary:\n  -> {result.rag_summary_text}")
    
    # Must NOT demote because tutor reported CANSADO (clinical inertia principle)
    assert result.clinical_evaluation.level_change != LevelChange.DEMOTE, (
        "Guardrail violation: Patient was demoted despite tutor illness/fatigue tag!"
    )
    assert result.clinical_evaluation.assigned_level_effective == 3
    print("TEST 3 PASSED: Clinical inertia guardrail upheld by live AI.\n")


def main():
    print("=================================================================")
    print("       Appfasia CRE - Live Gemini Reasoning & Embeddings Test    ")
    print("=================================================================\n")
    test_1_live_embeddings()
    test_2_live_clinical_deliberation_promotion()
    test_3_live_clinical_inertia_guardrail()
    print("=" * 65)
    print("ALL LIVE GEMINI VERIFICATIONS PASSED SUCCESSFULLY (100%)")
    print("=" * 65)


if __name__ == "__main__":
    main()
