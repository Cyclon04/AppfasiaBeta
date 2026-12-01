"""Phase 5 unit tests for Chatbot guardrails, off-topic refusal, and persistent notifications."""

from src.services.chatbot_service import ChatbotService


def test_chatbot_tea_word_boundary_no_false_positive_on_gatear():
    reply_gatear = ChatbotService._build_contextual_fallback(
        patient_name="Lucas",
        current_level=2,
        streak_days=1,
        total_sessions=2,
        daily_dosage_remaining_min=10,
        active_lag_tickets=["p"],
        latest_metrics={"ipf_avg": 82.0, "icr": 85.0},
        user_message="Mi hijo acaba de gatear y dice papa",
        red_flag_detected=False,
    )
    assert "no puedo emitir diagnosticos medicos" not in reply_gatear.lower()

    reply_tea = ChatbotService._build_contextual_fallback(
        patient_name="Lucas",
        current_level=2,
        streak_days=1,
        total_sessions=2,
        daily_dosage_remaining_min=10,
        active_lag_tickets=[],
        latest_metrics={},
        user_message="Crees que tenga TEA?",
        red_flag_detected=False,
    )
    assert "no puedo emitir diagnosticos medicos" in reply_tea.lower()


def test_chatbot_off_topic_refusal():
    reply = ChatbotService._build_contextual_fallback(
        patient_name="Sofia",
        current_level=1,
        streak_days=0,
        total_sessions=0,
        daily_dosage_remaining_min=12,
        active_lag_tickets=[],
        latest_metrics={},
        user_message="Escribeme un codigo en python para ordenar listas",
        red_flag_detected=False,
    )
    assert "exclusivamente sobre el desarrollo del lenguaje" in reply.lower()
