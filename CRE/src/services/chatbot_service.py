import asyncio
from datetime import datetime, timezone
import logging
import math
import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.config import settings
from src.models.patient_state import PatientState
from src.repositories.chat_history_repository import ChatHistoryRepository
from src.repositories.clinical_memory_repository import ClinicalMemoryRepository
from src.repositories.session_analytics_repository import SessionAnalyticsRepository
from src.repositories.telemetry_repository import TelemetryRepository
from src.schemas.chatbot import ChatHistoryMessage, ChatbotResponse
from src.services.clinical_prompts import ClinicalPrompts
from src.services.embedding_service import EmbeddingService
from src.services.recipe_compiler import SessionRecipeCompiler

logger = logging.getLogger("chatbot_service")

CHATBOT_LLM_TIMEOUT_SEC = 18.0

LEVEL_TITLES: Dict[int, str] = {
    1: "Descubrimiento Linguistico (0-2 anos)",
    2: "Estructuracion Telegrafica y Expansion (2-4 anos)",
    3: "Consolidacion Sintactica y Fonologica (4-6 anos)",
    4: "Competencia Metalinguistica Inicial (6-8 anos)",
    5: "Razonamiento Pragmatico y Abstracto (8-11 anos)",
}

RED_FLAG_KEYWORDS: Tuple[str, ...] = (
    "dejo de hablar",
    "perdio palabras",
    "retroceso",
    "ya no habla",
    "no responde a su nombre",
    "no escucha",
    "parece sordo",
    "no reacciona a sonidos",
    "no hace contacto visual",
    "no puede tragar",
    "se atraganta",
    "se atora al comer",
    "disfagia",
    "babeo excesivo",
    "babea mucho",
    "convulsion",
    "fiebre alta",
    "mutismo",
    "autolesion",
    "no balbucea",
)


def _normalize_spanish(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def detect_red_flags(message: str) -> bool:
    normalized = _normalize_spanish(message)
    return any(keyword in normalized for keyword in RED_FLAG_KEYWORDS)


class ChatbotService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.analytics_repo = SessionAnalyticsRepository(db)
        self.memory_repo = ClinicalMemoryRepository(db)
        self.telemetry_repo = TelemetryRepository(db)
        self.client = None

        if not settings.GEMINI_API_KEY.startswith("mock-") and settings.GEMINI_API_KEY != "tu-gemini-api-key-aqui":
            try:
                from google import genai
                self.client = genai.Client(api_key=settings.GEMINI_API_KEY)
            except Exception as e:
                logger.warning("Could not initialize GenAI Client for chatbot: %s", str(e))

    def _candidate_models(self) -> List[str]:
        chain = [settings.GEMINI_FLASH_LITE_MODEL]
        for fb in settings.GEMINI_FLASH_LITE_FALLBACK_MODELS:
            if fb not in chain:
                chain.append(fb)
        return chain

    @staticmethod
    def _compute_age_label(patient: PatientState) -> str:
        birth_val = getattr(patient, "birth_date", None)
        if not birth_val:
            return "Edad no registrada"
        today_date = datetime.now(timezone.utc).date()
        birth_date = birth_val.date() if isinstance(birth_val, datetime) else birth_val
        total_days = max(0, (today_date - birth_date).days)
        years = total_days // 365
        months = (total_days % 365) // 30
        return f"{years} anos y {months} meses" if years > 0 else f"{months} meses"

    @staticmethod
    def _build_conversation_contents(
        history: List[ChatHistoryMessage],
        user_message: str,
    ) -> str:
        lines: List[str] = []
        for turn in history[-8:]:
            speaker = "Tutor" if turn.role == "user" else "Asistente"
            lines.append(f"{speaker}: {turn.text.strip()}")
        lines.append(f"Tutor (consulta actual): {user_message.strip()}")
        return "\n".join(lines)

    def _generate_with_gemini_sync(
        self,
        system_prompt: str,
        conversation_contents: str,
    ) -> Tuple[Optional[str], Optional[str]]:
        if self.client is None:
            return None, None

        for candidate_model in self._candidate_models():
            try:
                logger.info("Chatbot querying Gemini model: %s", candidate_model)
                response = self.client.models.generate_content(
                    model=candidate_model,
                    contents=conversation_contents,
                    config={
                        "system_instruction": system_prompt,
                        "temperature": 0.4,
                    },
                )
                text = getattr(response, "text", None)
                if text and text.strip():
                    return text.strip(), candidate_model
            except Exception as e:
                logger.warning(
                    "Chatbot Gemini error on model %s: %s",
                    candidate_model,
                    str(e),
                )
        return None, None

    @staticmethod
    def _build_suggested_followups(
        patient_name: str,
        active_lag_tickets: List[str],
        red_flag_detected: bool,
    ) -> List[str]:
        if red_flag_detected:
            return [
                "Que informacion debo llevar a la consulta con el fonoaudiologo?",
                f"Como acompanar a {patient_name} con calma mientras esperamos la cita?",
            ]
        followups = [
            f"Como aplico la Expansion del Habla hoy con {patient_name}?",
            f"Cual es el resumen actual de {patient_name}?",
        ]
        if active_lag_tickets:
            followups.append(
                f"Que juegos breves ayudan con los fonemas {', '.join(active_lag_tickets[:3])}?"
            )
        else:
            followups.append("Que actividades cortas podemos hacer hoy en casa?")
        return followups[:3]

    @staticmethod
    def _build_contextual_fallback(
        patient_name: str,
        current_level: int,
        streak_days: int,
        total_sessions: int,
        daily_dosage_remaining_min: int,
        active_lag_tickets: List[str],
        latest_metrics: Dict[str, Any],
        user_message: str,
        red_flag_detected: bool,
    ) -> str:
        normalized = _normalize_spanish(user_message)
        parts: List[str] = []

        if red_flag_detected:
            parts.append(
                f"Aviso importante para el cuidado de {patient_name}: los signos que mencionas "
                "(como regresion del lenguaje, falta de respuesta auditiva o dificultad fisica) "
                "requieren una valoracion presencial prioritaria con su pediatra o fonoaudiologo clinico. "
                "Esta orientacion digital no realiza diagnosticos medicos ni sustituye al especialista."
            )

        off_topic_keywords = (
            "programacion",
            "python",
            "javascript",
            "codigo",
            "receta de cocina",
            "pastel",
            "futbol",
            "criptomoneda",
            "bitcoin",
            "politica",
            "elecciones",
            "ecuacion",
            "derivada",
            "integral",
        )
        speech_context_keywords = (
            "habla",
            "lenguaje",
            "fonema",
            "palabra",
            "sesion",
            "nivel",
            "terapia",
            "fonoaudiolog",
            "appfasia",
            "expansion",
            "hijo",
            "hija",
            "nino",
            "nina",
        )
        if (
            not red_flag_detected
            and any(kw in normalized for kw in off_topic_keywords)
            and not any(sk in normalized for sk in speech_context_keywords)
        ):
            return (
                f"Soy el asistente fonoaudiologico de Appfasia Beta y mi funcion es orientarte "
                f"exclusivamente sobre el desarrollo del lenguaje, la estimulacion en casa y el progreso "
                f"terapeutico de {patient_name}. Si tienes dudas sobre sus fonemas, sesiones o tecnicas "
                f"como la Expansion del Habla, con gusto te ayudo."
            )

        diagnosis_terms = ("diagnostico", "autismo", "tdah", "apraxia", "trastorno", "enfermedad")
        if any(kw in normalized for kw in diagnosis_terms) or bool(re.search(r"\btea\b", normalized)):
            parts.append(
                "No puedo emitir diagnosticos medicos ni clinicos a traves del asistente. "
                "Para una evaluacion diagnostica formal, comparte el reporte longitudinal de Appfasia con su fonoaudiologo o pediatra."
            )

        if any(kw in normalized for kw in ("resumen", "metrica", "como va", "avance", "progreso")):
            if total_sessions > 0:
                parts.append(
                    f"Estado actual de {patient_name} (Nivel {current_level}): lleva {total_sessions} sesiones completadas "
                    f"(racha de {streak_days} dias), comprension receptiva (ICR) de {latest_metrics.get('icr', 0.0)}%, "
                    f"precision vocal (IPF) de {latest_metrics.get('ipf_avg', 0.0)}% y longitud media (LME) de "
                    f"{latest_metrics.get('lme', 0.0)} palabras. Tiempo restante hoy segun pauta AAP: {daily_dosage_remaining_min} min."
                )
            else:
                parts.append(
                    f"{patient_name} se encuentra en Nivel {current_level} y aun no registra sesiones evaluadas. "
                    "Completar la evaluacion inicial permitira calibrar sus metricas."
                )
        elif active_lag_tickets and any(kw in normalized for kw in ("fonema", "sonido", "pronunci", "rezago", "habla")):
            parts.append(
                f"{patient_name} tiene refuerzo activo en los fonemas {', '.join(active_lag_tickets)} dentro del Nivel {current_level}."
            )

        lag_example = active_lag_tickets[0] if active_lag_tickets else "agua"
        parts.append(
            f"Sugerencia con tecnica de Expansion del Habla para {patient_name}: cuando intente nombrar un objeto o diga una palabra corta "
            f"(por ejemplo '{lag_example}'), valida su intento con calidez, repite el modelo claro y agrega 1 o 2 palabras naturales "
            "(como 'si, dame mas agua'), sin corregir con presion ni exigir repeticiones forzadas."
        )

        return "\n\n".join(parts)

    async def answer_guardian_question(
        self,
        patient: PatientState,
        user_message: str,
        history: List[ChatHistoryMessage],
    ) -> ChatbotResponse:
        patient_id = patient.patient_id
        patient_name = patient.first_name or "tu hijo"
        current_level = int(patient.current_level or 1)
        level_title = LEVEL_TITLES.get(current_level, LEVEL_TITLES[2])
        age_label = self._compute_age_label(patient)
        active_lag_tickets = [str(t) for t in (patient.active_lag_tickets or [])]

        # Fetch real-time analytics, streak, dosage, and RAG memories safely
        history_records = await self.analytics_repo.get_patient_history(patient_id, limit=5)
        total_sessions = max(
            await self.analytics_repo.count_patient_sessions(patient_id),
            len(history_records),
        )
        streak_days = await self.analytics_repo.calculate_streak_days(patient_id)

        daily_limit = SessionRecipeCompiler.DOSAGE_DURATIONS.get(current_level, 720)
        try:
            daily_used = await self.telemetry_repo.get_daily_accumulated_seconds(patient_id)
            if not isinstance(daily_used, (int, float)):
                daily_used = 0
        except Exception:
            daily_used = 0
        daily_remaining_min = math.ceil(max(0, daily_limit - daily_used) / 60)

        latest_record = history_records[-1] if history_records else None
        latest_metrics: Dict[str, Any] = {
            "ipf_avg": getattr(latest_record, "ipf_avg", 0.0) if latest_record else 0.0,
            "icr": getattr(latest_record, "icr", 0.0) if latest_record else 0.0,
            "tra_avg": getattr(latest_record, "tra_avg", 0.0) if latest_record else 0.0,
            "lme": getattr(latest_record, "lme", 0.0) if latest_record else 0.0,
            "rtl": getattr(latest_record, "rtl", 0.0) if latest_record else 0.0,
            "icg": getattr(latest_record, "icg", 0.0) if latest_record else 0.0,
            "iac": getattr(latest_record, "iac", 0.0) if latest_record else 0.0,
        }

        recent_memories: List[str] = []
        try:
            emb_service = EmbeddingService()
            query_vec = await emb_service.agenerate_embedding(user_message)
            similar = await self.memory_repo.search_similar_memories(
                patient_id=patient_id, query_embedding=query_vec, limit=3
            )
            recent_memories = [
                m.rag_summary for m, _dist in (similar or []) if getattr(m, "rag_summary", None)
            ]
        except Exception:
            recent_memories = []

        if not recent_memories:
            try:
                memories = await self.memory_repo.get_recent_memories(patient_id=patient_id, limit=3)
                recent_memories = [
                    m.rag_summary for m in (memories or []) if getattr(m, "rag_summary", None)
                ]
            except Exception:
                recent_memories = []

        red_flag_detected = detect_red_flags(user_message)
        system_prompt = ClinicalPrompts.build_chatbot_system_prompt(
            patient_name=patient_name,
            age_label=age_label,
            current_level=current_level,
            level_title=level_title,
            streak_days=streak_days,
            total_sessions=total_sessions,
            consecutive_deficitary_count=int(patient.consecutive_deficitary_count or 0),
            daily_dosage_remaining_min=daily_remaining_min,
            active_lag_tickets=active_lag_tickets,
            latest_metrics=latest_metrics,
            recent_memories=recent_memories,
            red_flag_detected=red_flag_detected,
        )
        conversation_contents = self._build_conversation_contents(history, user_message)

        reply_text: Optional[str] = None
        model_used: Optional[str] = None
        if self.client is not None:
            try:
                reply_text, model_used = await asyncio.wait_for(
                    asyncio.to_thread(
                        self._generate_with_gemini_sync,
                        system_prompt,
                        conversation_contents,
                    ),
                    timeout=CHATBOT_LLM_TIMEOUT_SEC,
                )
            except asyncio.TimeoutError:
                logger.warning("Chatbot Gemini call timed out for patient %s", patient_id)
            except Exception as e:
                logger.warning("Chatbot Gemini failure for patient %s: %s", patient_id, str(e))

        followups = self._build_suggested_followups(
            patient_name=patient_name,
            active_lag_tickets=active_lag_tickets,
            red_flag_detected=red_flag_detected,
        )

        if reply_text and model_used:
            final_reply = reply_text
            final_model = model_used
            final_source: str = "gemini"
        else:
            final_reply = self._build_contextual_fallback(
                patient_name=patient_name,
                current_level=current_level,
                streak_days=streak_days,
                total_sessions=total_sessions,
                daily_dosage_remaining_min=daily_remaining_min,
                active_lag_tickets=active_lag_tickets,
                latest_metrics=latest_metrics,
                user_message=user_message,
                red_flag_detected=red_flag_detected,
            )
            final_model = "deterministic-fallback"
            final_source = "fallback"

        guardian_id = getattr(patient, "guardian_id", None)
        if guardian_id:
            try:
                chat_repo = ChatHistoryRepository(self.db)
                await chat_repo.append_message(
                    patient_id=patient_id,
                    guardian_id=guardian_id,
                    role="user",
                    text=user_message,
                    source=final_source,
                    red_flag_detected=red_flag_detected,
                )
                await chat_repo.append_message(
                    patient_id=patient_id,
                    guardian_id=guardian_id,
                    role="assistant",
                    text=final_reply,
                    source=final_source,
                    red_flag_detected=red_flag_detected,
                )
                await self.db.commit()
            except Exception:
                pass

        return ChatbotResponse(
            patient_id=patient_id,
            reply=final_reply,
            model_used=final_model,
            source=final_source,
            red_flag_detected=red_flag_detected,
            suggested_followups=followups,
        )
