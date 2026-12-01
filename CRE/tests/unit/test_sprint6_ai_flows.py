import asyncio
from datetime import date
from unittest.mock import AsyncMock, MagicMock
import pytest
from httpx import AsyncClient
from src.models.clinical_memory import PatientClinicalMemory
from src.models.patient_state import PatientState
from src.models.session_summary import SessionAnalyticsHistory
from src.models.telemetry_log import TelemetryLogRecord
from src.schemas.common import LevelChange
from src.services.clinical_prompts import ClinicalPrompts
from src.services.clinical_reasoner import ClinicalReasonerService
from src.services.diagnostic_service import DiagnosticService


def test_daily_cot_prompt_contains_clinical_phases():
    assert "clinical_reasoning_cot" in ClinicalPrompts.SYSTEM_INSTRUCTION
    assert "FASE 1 - CRUCE RECEPTIVO VS EXPRESIVO" in ClinicalPrompts.SYSTEM_INSTRUCTION
    assert "FASE 2 - INMUNIDAD EXOGENA E INERCIA CLINICA" in ClinicalPrompts.SYSTEM_INSTRUCTION
    assert "FASE 3 - TICKETS DE REZAGO" in ClinicalPrompts.SYSTEM_INSTRUCTION
    assert "pgvector" in ClinicalPrompts.SYSTEM_INSTRUCTION

    prompt = ClinicalPrompts.build_evaluation_prompt(
        session_id="SES_COT_01",
        patient_id="PAT_001",
        current_level=3,
        consecutive_deficitary_count=1,
        active_lag_tickets=["rr"],
        tutor_tags=["CANSADO"],
        aggregated_metrics={
            "ipf_avg": 55.0,
            "icr": 88.0,
            "tra_avg": 2.4,
            "failed_phonemes": ["rr"],
            "mastered_phonemes": ["p"],
            "activity_interactions": [{"activity_id": "ACT_1", "suggested_level": 3}],
        },
        nlp_metrics={"lme": 2.3, "rtl": 0.68, "utterances": ["el pero"]},
        historical_memories=["Sesion previa estable en Nivel 3."],
    )
    assert "Chain-of-Thought" in prompt
    assert "CANSADO" in prompt
    assert "suggested_level" in prompt


def test_session_reasoner_quota_failure_uses_deterministic_fallback():
    svc = ClinicalReasonerService()
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = RuntimeError("429 ResourceExhausted quota")
    svc.client = mock_client

    result = svc.evaluate_session(
        session_id="SES_QUOTA_FB",
        patient_id="PAT_001",
        current_level=3,
        consecutive_deficitary_count=0,
        active_lag_tickets=[],
        tutor_tags=["FIEBRE"],
        aggregated_metrics={
            "ipf_avg": 42.0,
            "icr": 50.0,
            "tra_avg": 4.2,
            "total_voice_events": 2,
            "total_receptive_events": 2,
            "failed_phonemes": ["s"],
        },
        nlp_metrics={"lme": 1.8, "rtl": 0.55, "utterances": ["apo"]},
        historical_memories=[],
    )

    assert result.clinical_evaluation.level_change == LevelChange.MAINTAIN
    assert result.clinical_evaluation.assigned_level_effective == 3
    assert result.clinical_evaluation.consecutive_deficitary_sessions == 0
    assert result.clinical_reasoning_cot is not None
    assert "Fase 2" in result.clinical_reasoning_cot


@pytest.mark.asyncio
async def test_session_reasoner_timeout_uses_deterministic_fallback(monkeypatch):
    svc = ClinicalReasonerService()
    svc.client = MagicMock()

    async def fake_wait_for(coro, timeout):
        coro.close()
        raise asyncio.TimeoutError()

    monkeypatch.setattr(asyncio, "wait_for", fake_wait_for)

    result = await svc.aevaluate_session(
        session_id="SES_TIMEOUT_FB",
        patient_id="PAT_001",
        current_level=2,
        consecutive_deficitary_count=0,
        active_lag_tickets=[],
        tutor_tags=[],
        aggregated_metrics={
            "ipf_avg": 91.0,
            "icr": 95.0,
            "tra_avg": 1.9,
            "total_voice_events": 2,
            "total_receptive_events": 2,
        },
        nlp_metrics={"lme": 3.1, "rtl": 0.82, "utterances": ["el perro grande"]},
        historical_memories=[],
    )

    assert result.clinical_evaluation.level_change == LevelChange.PROMOTE
    assert result.clinical_evaluation.assigned_level_effective == 3


def test_diagnostic_prompt_and_immediate_calibration_without_inertia():
    assert "PROHIBIDO APLICAR INERCIA CLINICA" in ClinicalPrompts.DIAGNOSTIC_SYSTEM_INSTRUCTION
    assert "RAG Genesis" in ClinicalPrompts.DIAGNOSTIC_SYSTEM_INSTRUCTION

    svc = ClinicalReasonerService()
    # Ceiling reached on first diagnostic test -> calibrates immediately to Level 2 (from tentative 3)
    res = svc.evaluate_diagnostic(
        session_id="SES_DIAG_CEILING",
        patient_id="PAT_DIAG_C",
        tentative_level=3,
        age_years=5.0,
        termination_reason="CEILING_REACHED",
        basal_established=False,
        aggregated_metrics={
            "ipf_avg": 45.0,
            "icr": 50.0,
            "tra_avg": 4.4,
            "total_voice_events": 2,
            "total_receptive_events": 3,
            "failed_phonemes": ["r"],
        },
        nlp_metrics={"lme": 1.7, "rtl": 0.5, "utterances": ["ato"]},
    )

    assert res.clinical_evaluation.assigned_level_effective == 2
    assert res.clinical_evaluation.level_change == LevelChange.DEMOTE
    assert res.clinical_evaluation.consecutive_deficitary_sessions == 0
    assert "Reporte Inicial de Diagnostico Fonoaudiologico" in res.parent_report_markdown
    assert "Fortalezas Observadas" in res.parent_report_markdown
    assert "Areas por Fortalecer" in res.parent_report_markdown
    assert "RAG Genesis" in res.rag_summary_text


@pytest.mark.asyncio
async def test_diagnostic_service_uses_basal_confirmed_promotion():
    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.flush = AsyncMock()
    mock_session.commit = AsyncMock()
    mock_session.get.return_value = None

    service = DiagnosticService(mock_session)
    raw_log = {
        "session_id": "SES_DIAG_BASAL",
        "patient_id": "PAT_BASAL_01",
        "termination_reason": "BASAL_CONFIRMED",
        "basal_established": True,
        "ambient_snr_avg_dbfs": -33.0,
        "events": [
            {
                "activity_id": "DIAG_01",
                "hardware_used": "T-S",
                "attempt": 1,
                "status": "VALID_RESPONSE",
                "tra_sec": 1.1,
                "is_correct": True,
            },
            {
                "activity_id": "DIAG_02",
                "hardware_used": "V-M",
                "attempt": 1,
                "status": "VALID_RESPONSE",
                "tra_sec": 1.8,
                "ipf_score": 92.0,
                "raw_transcription_utterance": "el perro corre rapido",
            },
        ],
    }
    service.telemetry_repo.get_by_session_id = AsyncMock(
        return_value=TelemetryLogRecord(
            session_id="SES_DIAG_BASAL",
            patient_id="PAT_BASAL_01",
            raw_log=raw_log,
            status="RECEIVED",
        )
    )
    service.patient_repo.get_by_id = AsyncMock(
        return_value=PatientState(
            patient_id="PAT_BASAL_01",
            birth_date=date(2022, 5, 1),
            current_level=2,
            consecutive_deficitary_count=0,
            active_lag_tickets=[],
        )
    )
    service.patient_repo.update_clinical_state = AsyncMock()
    service.memory_repo.add_memory = AsyncMock()

    evaluation = await service.evaluate_diagnostic_session("SES_DIAG_BASAL")

    assert evaluation.clinical_evaluation.assigned_level_effective == 3
    assert evaluation.clinical_evaluation.level_change == LevelChange.PROMOTE
    assert "Fortalezas Observadas" in evaluation.parent_report_markdown
    service.patient_repo.update_clinical_state.assert_awaited_once()
    service.memory_repo.add_memory.assert_awaited_once()


@pytest.mark.asyncio
async def test_chatbot_endpoint_contextual_gemini_and_guardrails(
    client: AsyncClient, real_db_session, mock_google_genai_cloud
):
    patient = await real_db_session.get(PatientState, "PAT_001")
    patient.first_name = "Mateo"
    patient.birth_date = date(2022, 6, 15)
    patient.current_level = 3
    patient.active_lag_tickets = ["rr", "s"]

    real_db_session.add(
        SessionAnalyticsHistory(
            session_id="SES_CHAT_CTX_01",
            patient_id="PAT_001",
            assigned_level=3,
            ipf_avg=78.0,
            icr=92.0,
            tra_avg=2.1,
            lme=3.1,
            rtl=0.76,
            icg=85.0,
            iac=90.0,
            level_change="MAINTAIN",
        )
    )
    real_db_session.add(
        PatientClinicalMemory(
            patient_id="PAT_001",
            session_id="SES_CHAT_CTX_01",
            rag_summary="Mateo avanzo en comprension y practica el fonema rr.",
            embedding=[0.05] * 768,
        )
    )
    await real_db_session.commit()

    response = await client.post(
        "/api/v1/chatbot/ask",
        json={
            "patient_id": "PAT_001",
            "message": "Como puedo ayudar a Mateo con la pronunciacion en casa?",
            "history": [],
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["patient_id"] == "PAT_001"
    assert data["source"] == "gemini"
    assert data["red_flag_detected"] is False
    assert "Mateo" in data["reply"]
    assert "Expansion del Habla" in data["reply"]
    assert len(data["suggested_followups"]) >= 2

    # Verify dynamic System Prompt injected real patient state & strict guardrails
    call_kwargs = mock_google_genai_cloud.models.generate_content.call_args.kwargs
    sys_prompt = call_kwargs["config"]["system_instruction"]
    assert "Mateo" in sys_prompt
    assert "Nivel 3" in sys_prompt
    assert "rr, s" in sys_prompt
    assert "PROHIBICION TOTAL DE DIAGNOSTICO MEDICO" in sys_prompt
    assert "EXPANSION DEL HABLA" in sys_prompt
    assert "DETECCION DE BANDERAS ROJAS" in sys_prompt


@pytest.mark.asyncio
async def test_chatbot_endpoint_red_flag_and_quota_fallback(
    client: AsyncClient, mock_google_genai_cloud
):
    # Force quota exceeded on Gemini to test fallback + red flag detection simultaneously
    mock_google_genai_cloud.models.generate_content.side_effect = RuntimeError(
        "429 ResourceExhausted"
    )

    response = await client.post(
        "/api/v1/chatbot/ask",
        json={
            "patient_id": "PAT_001",
            "message": "Mi hijo dejo de hablar hace dos semanas y no responde a su nombre, tiene autismo?",
            "history": [{"role": "user", "text": "Hola"}],
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["source"] == "fallback"
    assert data["model_used"] == "deterministic-fallback"
    assert data["red_flag_detected"] is True
    assert "no puedo emitir diagnosticos medicos" in data["reply"].lower()
    assert "fonoaudiologo" in data["reply"].lower()
    assert "Expansion del Habla" in data["reply"]


@pytest.mark.asyncio
async def test_chatbot_endpoint_requires_auth_and_patient_ownership(
    unauth_client: AsyncClient, client: AsyncClient, real_db_session
):
    unauth_resp = await unauth_client.post(
        "/api/v1/chatbot/ask",
        json={"patient_id": "PAT_001", "message": "Hola", "history": []},
    )
    assert unauth_resp.status_code == 401

    missing_resp = await client.post(
        "/api/v1/chatbot/ask",
        json={"patient_id": "PAT_NO_EXISTE", "message": "Hola", "history": []},
    )
    assert missing_resp.status_code == 404

    real_db_session.add(
        PatientState(
            patient_id="PAT_OTHER_G",
            guardian_id="GUARDIAN_OTHER",
            current_level=1,
        )
    )
    await real_db_session.commit()

    forbidden_resp = await client.post(
        "/api/v1/chatbot/ask",
        json={"patient_id": "PAT_OTHER_G", "message": "Hola", "history": []},
    )
    assert forbidden_resp.status_code == 403
