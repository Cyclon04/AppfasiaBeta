import asyncio
import hashlib
import json
import logging
from typing import Any, Dict, List, Optional
from fastapi import HTTPException, status
from src.core.config import settings
from src.schemas.clinical_evaluation import (
    ClinicalEvaluationOutputSchema,
    ClinicalEvaluationSummary,
    ComputedMetrics,
    NextSessionPlanSchema,
    PrescribedActivityBlueprint,
)
from src.schemas.common import LevelChange
from src.services.clinical_prompts import ClinicalPrompts

logger = logging.getLogger("clinical_reasoner")

EXOGENOUS_IMMUNITY_TAGS = {
    "ENFERMO",
    "CANSADO",
    "CANSANCIO",
    "FIEBRE",
    "FIEBRE_LEVE",
    "MAL_SUENO",
    "MALESTAR_FISICO",
    "ENTORNO_RUIDOSO",
    "SICK",
    "TIRED",
}

NON_PHONEME_META_TARGETS = {
    "sintaxis",
    "pragmatica",
    "categorizacion",
    "rescate",
    "burbujas",
    "memorama",
}

LLM_TIMEOUT_SEC = 25.0


def has_exogenous_immunity(tutor_tags: List[str], is_noisy_environment: bool = False) -> bool:
    if is_noisy_environment:
        return True
    return any(str(tag).strip().upper() in EXOGENOUS_IMMUNITY_TAGS for tag in (tutor_tags or []))


def _extract_clean_phonemes(phonemes: Optional[List[Any]]) -> List[str]:
    clean: List[str] = []
    for ph in phonemes or []:
        normalized = str(ph).strip().lower()
        if normalized and normalized not in NON_PHONEME_META_TARGETS and normalized not in clean:
            clean.append(normalized)
    return clean


class ClinicalReasonerService:
    def __init__(self, model_name: str = settings.GEMINI_FLASH_LITE_MODEL):
        self.model_name = model_name
        self.client = None

        if not settings.GEMINI_API_KEY.startswith("mock-") and settings.GEMINI_API_KEY != "tu-gemini-api-key-aqui":
            try:
                from google import genai
                self.client = genai.Client(api_key=settings.GEMINI_API_KEY)
            except Exception as e:
                logger.warning("Could not initialize GenAI Client: %s. Fallback engine ready.", str(e))

    def _candidate_models(self, preferred_model: Optional[str] = None) -> List[str]:
        base = preferred_model or self.model_name
        fallbacks = (
            settings.GEMINI_FLASH_FALLBACK_MODELS
            if base == settings.GEMINI_FLASH_MODEL
            else settings.GEMINI_FLASH_LITE_FALLBACK_MODELS
        )
        chain = [base]
        for fb in fallbacks:
            if fb not in chain:
                chain.append(fb)
        return chain

    def _run_structured_deliberation(
        self,
        system_instruction: str,
        user_prompt: str,
        preferred_model: Optional[str] = None,
        temperature: float = 0.2,
    ) -> Optional[ClinicalEvaluationOutputSchema]:
        """Executes Gemini structured JSON generation across the model failover chain."""
        if self.client is None:
            return None

        for candidate_model in self._candidate_models(preferred_model):
            try:
                logger.info("Deliberating with Gemini model: %s", candidate_model)
                response = self.client.models.generate_content(
                    model=candidate_model,
                    contents=user_prompt,
                    config={
                        "system_instruction": system_instruction,
                        "response_mime_type": "application/json",
                        "response_schema": ClinicalEvaluationOutputSchema,
                        "temperature": temperature,
                    },
                )
                if getattr(response, "text", None):
                    parsed = json.loads(response.text)
                    return ClinicalEvaluationOutputSchema(**parsed)
            except Exception as e:
                logger.warning(
                    "Gemini deliberation failed on model %s: %s.",
                    candidate_model,
                    str(e),
                )
        return None

    def evaluate_session(
        self,
        session_id: str,
        patient_id: str,
        current_level: int,
        consecutive_deficitary_count: int,
        active_lag_tickets: List[Any],
        tutor_tags: List[str],
        aggregated_metrics: Dict[str, Any],
        nlp_metrics: Dict[str, Any],
        historical_memories: List[str],
        tutor_reported_milestones: Optional[List[str]] = None,
    ) -> ClinicalEvaluationOutputSchema:
        """
        Executes deliberative clinical evaluation using Gemini Flash Lite CoT failover chain,
        falling back to the deterministic engine if Gemini fails due to latency or quota limits.
        Raises 503 if no Gemini client is configured.
        """
        if self.client is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Servicio de deliberacion clinica Gemini no disponible. Configure una clave GEMINI_API_KEY valida.",
            )

        user_prompt = ClinicalPrompts.build_evaluation_prompt(
            session_id=session_id,
            patient_id=patient_id,
            current_level=current_level,
            consecutive_deficitary_count=consecutive_deficitary_count,
            active_lag_tickets=active_lag_tickets,
            tutor_tags=tutor_tags,
            aggregated_metrics=aggregated_metrics,
            nlp_metrics=nlp_metrics,
            historical_memories=historical_memories,
            tutor_reported_milestones=tutor_reported_milestones,
        )

        evaluation_output = self._run_structured_deliberation(
            system_instruction=ClinicalPrompts.SYSTEM_INSTRUCTION,
            user_prompt=user_prompt,
            preferred_model=self.model_name,
        )

        if evaluation_output is None:
            logger.warning(
                "All Gemini models failed or timed out for session %s; activating deterministic fallback.",
                session_id,
            )
            evaluation_output = self._deterministic_clinical_eval(
                session_id=session_id,
                patient_id=patient_id,
                current_level=current_level,
                consecutive_deficitary_count=consecutive_deficitary_count,
                active_lag_tickets=active_lag_tickets,
                tutor_tags=tutor_tags,
                aggregated_metrics=aggregated_metrics,
                nlp_metrics=nlp_metrics,
            )

        return self._apply_clinical_guardrails(
            evaluation=evaluation_output,
            session_id=session_id,
            patient_id=patient_id,
            current_level=current_level,
            consecutive_deficitary_count=consecutive_deficitary_count,
            tutor_tags=tutor_tags,
            aggregated_metrics=aggregated_metrics,
            nlp_metrics=nlp_metrics,
        )

    async def aevaluate_session(
        self,
        session_id: str,
        patient_id: str,
        current_level: int,
        consecutive_deficitary_count: int,
        active_lag_tickets: List[Any],
        tutor_tags: List[str],
        aggregated_metrics: Dict[str, Any],
        nlp_metrics: Dict[str, Any],
        historical_memories: List[str],
        tutor_reported_milestones: Optional[List[str]] = None,
    ) -> ClinicalEvaluationOutputSchema:
        if self.client is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Servicio de deliberacion clinica Gemini no disponible. Configure una clave GEMINI_API_KEY valida.",
            )
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(
                    self.evaluate_session,
                    session_id=session_id,
                    patient_id=patient_id,
                    current_level=current_level,
                    consecutive_deficitary_count=consecutive_deficitary_count,
                    active_lag_tickets=active_lag_tickets,
                    tutor_tags=tutor_tags,
                    aggregated_metrics=aggregated_metrics,
                    nlp_metrics=nlp_metrics,
                    historical_memories=historical_memories,
                    tutor_reported_milestones=tutor_reported_milestones,
                ),
                timeout=LLM_TIMEOUT_SEC,
            )
        except asyncio.TimeoutError:
            logger.warning(
                "Async session evaluation timed out after %.1fs for %s; using deterministic fallback.",
                LLM_TIMEOUT_SEC,
                session_id,
            )
            fallback = self._deterministic_clinical_eval(
                session_id=session_id,
                patient_id=patient_id,
                current_level=current_level,
                consecutive_deficitary_count=consecutive_deficitary_count,
                active_lag_tickets=active_lag_tickets,
                tutor_tags=tutor_tags,
                aggregated_metrics=aggregated_metrics,
                nlp_metrics=nlp_metrics,
            )
            return self._apply_clinical_guardrails(
                evaluation=fallback,
                session_id=session_id,
                patient_id=patient_id,
                current_level=current_level,
                consecutive_deficitary_count=consecutive_deficitary_count,
                tutor_tags=tutor_tags,
                aggregated_metrics=aggregated_metrics,
                nlp_metrics=nlp_metrics,
            )

    def evaluate_diagnostic(
        self,
        session_id: str,
        patient_id: str,
        tentative_level: int,
        age_years: Optional[float],
        termination_reason: str,
        basal_established: Optional[bool],
        aggregated_metrics: Dict[str, Any],
        nlp_metrics: Dict[str, Any],
    ) -> ClinicalEvaluationOutputSchema:
        """
        Executes initial Basal & Ceiling diagnostic deliberation without clinical inertia.
        Falls back to deterministic Basal/Ceiling calibration on latency or quota failures.
        """
        user_prompt = ClinicalPrompts.build_diagnostic_prompt(
            session_id=session_id,
            patient_id=patient_id,
            tentative_level=tentative_level,
            age_years=age_years,
            termination_reason=termination_reason,
            basal_established=basal_established,
            aggregated_metrics=aggregated_metrics,
            nlp_metrics=nlp_metrics,
        )

        evaluation_output = self._run_structured_deliberation(
            system_instruction=ClinicalPrompts.DIAGNOSTIC_SYSTEM_INSTRUCTION,
            user_prompt=user_prompt,
            preferred_model=settings.GEMINI_FLASH_MODEL,
            temperature=0.2,
        )

        if evaluation_output is None:
            logger.warning(
                "Using deterministic diagnostic fallback for session %s (client=%s).",
                session_id,
                "configured" if self.client else "none",
            )
            evaluation_output = self._deterministic_diagnostic_eval(
                session_id=session_id,
                patient_id=patient_id,
                tentative_level=tentative_level,
                termination_reason=termination_reason,
                basal_established=basal_established,
                aggregated_metrics=aggregated_metrics,
                nlp_metrics=nlp_metrics,
            )

        return self._apply_diagnostic_guardrails(
            evaluation=evaluation_output,
            session_id=session_id,
            patient_id=patient_id,
            tentative_level=tentative_level,
            aggregated_metrics=aggregated_metrics,
            nlp_metrics=nlp_metrics,
        )

    async def aevaluate_diagnostic(
        self,
        session_id: str,
        patient_id: str,
        tentative_level: int,
        age_years: Optional[float],
        termination_reason: str,
        basal_established: Optional[bool],
        aggregated_metrics: Dict[str, Any],
        nlp_metrics: Dict[str, Any],
    ) -> ClinicalEvaluationOutputSchema:
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(
                    self.evaluate_diagnostic,
                    session_id=session_id,
                    patient_id=patient_id,
                    tentative_level=tentative_level,
                    age_years=age_years,
                    termination_reason=termination_reason,
                    basal_established=basal_established,
                    aggregated_metrics=aggregated_metrics,
                    nlp_metrics=nlp_metrics,
                ),
                timeout=LLM_TIMEOUT_SEC,
            )
        except asyncio.TimeoutError:
            logger.warning(
                "Async diagnostic evaluation timed out after %.1fs for %s; using deterministic fallback.",
                LLM_TIMEOUT_SEC,
                session_id,
            )
            fallback = self._deterministic_diagnostic_eval(
                session_id=session_id,
                patient_id=patient_id,
                tentative_level=tentative_level,
                termination_reason=termination_reason,
                basal_established=basal_established,
                aggregated_metrics=aggregated_metrics,
                nlp_metrics=nlp_metrics,
            )
            return self._apply_diagnostic_guardrails(
                evaluation=fallback,
                session_id=session_id,
                patient_id=patient_id,
                tentative_level=tentative_level,
                aggregated_metrics=aggregated_metrics,
                nlp_metrics=nlp_metrics,
            )

    def _deterministic_clinical_eval(
        self,
        session_id: str,
        patient_id: str,
        current_level: int,
        consecutive_deficitary_count: int,
        active_lag_tickets: List[Any],
        tutor_tags: List[str],
        aggregated_metrics: Dict[str, Any],
        nlp_metrics: Dict[str, Any],
    ) -> ClinicalEvaluationOutputSchema:
        """Deterministic fonoaudiological rule engine replicating clinical CoT deliberation."""
        ipf_avg = float(aggregated_metrics.get("ipf_avg", 0.0))
        icr = float(aggregated_metrics.get("icr", 0.0))
        lme = float(nlp_metrics.get("lme", 0.0))
        rtl = min(1.0, max(0.0, float(nlp_metrics.get("rtl", 0.0))))

        voice_evaluated = int(aggregated_metrics.get("total_voice_events", 1)) > 0
        receptive_evaluated = int(aggregated_metrics.get("total_receptive_events", 1)) > 0
        is_noisy = bool(aggregated_metrics.get("is_noisy_environment", False))

        effective_ipf_basis = ipf_avg if voice_evaluated else icr
        effective_icr_basis = icr if receptive_evaluated else ipf_avg
        icg = round(min(100.0, max(50.0, effective_ipf_basis * 0.9 + 10.0)), 1)
        iac = round(min(100.0, max(50.0, effective_icr_basis * 0.95)), 1)

        is_immune = has_exogenous_immunity(tutor_tags, is_noisy_environment=is_noisy)
        voice_deficit = voice_evaluated and ipf_avg < 60.0
        receptive_deficit = receptive_evaluated and icr < 60.0
        is_deficitary = voice_deficit or receptive_deficit

        new_deficit_count = consecutive_deficitary_count
        level_change = LevelChange.MAINTAIN
        effective_level = current_level

        if not voice_evaluated and not receptive_evaluated:
            level_change = LevelChange.MAINTAIN
            effective_level = current_level
        elif is_deficitary:
            if not is_immune:
                new_deficit_count += 1
                if new_deficit_count >= 3:
                    level_change = LevelChange.DEMOTE
                    effective_level = max(1, current_level - 1)
                    new_deficit_count = 0
            else:
                logger.info(
                    "Session deficitary but ignored due to exogenous context (tags=%s, noisy=%s)",
                    tutor_tags,
                    is_noisy,
                )
        else:
            new_deficit_count = 0
            voice_mastered = (not voice_evaluated) or (ipf_avg >= 85.0)
            receptive_mastered = (not receptive_evaluated) or (icr >= 90.0)
            if voice_mastered and receptive_mastered and current_level < 5:
                level_change = LevelChange.PROMOTE
                effective_level = current_level + 1

        raw_failed = _extract_clean_phonemes(aggregated_metrics.get("failed_phonemes"))
        lag_emitted = False
        target_lags: List[str] = []
        if current_level >= 3 and (raw_failed or (voice_evaluated and ipf_avg < 65.0)):
            lag_emitted = True
            target_lags = raw_failed if raw_failed else ["p", "t"]

        cot_trace = (
            f"Fase 1 (ICR vs IPF/LME): ICR={icr}%, IPF={ipf_avg}%, LME={lme}, RTL={rtl}. "
            f"Fase 2 (Inercia e Inmunidad): is_immune={is_immune}, is_deficitary={is_deficitary}, "
            f"prev_deficits={consecutive_deficitary_count} -> {level_change.value} (Nivel {effective_level}). "
            f"Fase 3 (Lag Tickets): lag_emitted={lag_emitted}, targets={target_lags}."
        )

        parent_md = f"""# Reporte de Progreso en Casa
**Sesión:** {session_id} | **Paciente:** {patient_id} | **Nivel Actual:** {effective_level}

---

### ¿Cómo avanzamos hoy?
Completó sus actividades del día con entusiasmo. Mostró un desempeño de comprensión del {icr}% y una claridad de pronunciación al hablar del {ipf_avg}%, respondiendo con soltura y tranquilidad a los juegos propuestos.

### Resumen de logros comunicativos
- **Comprensión de consignas:** {icr}% (seguimiento fluido de instrucciones)
- **Claridad de pronunciación:** {ipf_avg}% (articulación de palabras y sonidos)
- **Estructura de oraciones:** {lme} palabras por turno de habla

### Consejos para acompañar en casa
1. **Expansión del Habla:** Cuando diga una palabra suelta, repítela con cariño agregando una palabra funcional (por ejemplo, si dice "agua", responder: "¡Sí, qué rica agua fresca!").
2. **Juegos de conversación:** Festeja cada intento comunicativo del infante con sonrisas y contacto visual, modelando las palabras con naturalidad y sin corregir con presión.
"""

        rag_summary = (
            f"Sesion {session_id} completada en Nivel {effective_level}. "
            f"IPF: {ipf_avg}%, ICR: {icr}%, LME: {lme}, RTL: {rtl}. "
            f"Fonemas rezago: {target_lags}. Resolucion clinica: {level_change.value}."
        )

        return ClinicalEvaluationOutputSchema(
            clinical_reasoning_cot=cot_trace,
            session_id=session_id,
            patient_id=patient_id,
            computed_metrics=ComputedMetrics(
                lme=lme,
                rtl=rtl,
                icg=icg,
                iac=iac,
            ),
            clinical_evaluation=ClinicalEvaluationSummary(
                level_change=level_change,
                assigned_level_effective=effective_level,
                consecutive_deficitary_sessions=new_deficit_count,
                lag_tickets_emitted=lag_emitted,
                target_lag_phonemes=target_lags,
            ),
            parent_report_markdown=parent_md,
            rag_summary_text=rag_summary,
        )

    def _deterministic_diagnostic_eval(
        self,
        session_id: str,
        patient_id: str,
        tentative_level: int,
        termination_reason: str,
        basal_established: Optional[bool],
        aggregated_metrics: Dict[str, Any],
        nlp_metrics: Dict[str, Any],
    ) -> ClinicalEvaluationOutputSchema:
        """Deterministic Basal & Ceiling calibration fallback without clinical inertia."""
        ipf_avg = float(aggregated_metrics.get("ipf_avg", 0.0))
        icr = float(aggregated_metrics.get("icr", 0.0))
        tra_avg = float(aggregated_metrics.get("tra_avg", 0.0))
        lme = float(nlp_metrics.get("lme", 0.0))
        rtl = min(1.0, max(0.0, float(nlp_metrics.get("rtl", 0.0))))

        voice_evaluated = int(aggregated_metrics.get("total_voice_events", 0)) > 0
        receptive_evaluated = int(aggregated_metrics.get("total_receptive_events", 0)) > 0
        is_motor_deficit = receptive_evaluated and voice_evaluated and icr >= 80.0 and ipf_avg < 50.0
        raw_failed = _extract_clean_phonemes(aggregated_metrics.get("failed_phonemes"))
        mastered = _extract_clean_phonemes(aggregated_metrics.get("mastered_phonemes"))

        lag_tickets: List[str] = []
        if is_motor_deficit:
            effective_base_level = tentative_level
            lag_tickets = raw_failed if raw_failed else ["p", "t", "k"]
        elif termination_reason == "CEILING_REACHED" or basal_established is False:
            effective_base_level = max(tentative_level - 1, 1)
            lag_tickets = raw_failed
        elif (
            ((not voice_evaluated) or ipf_avg >= 80.0)
            and ((not receptive_evaluated) or icr >= 80.0)
            and (voice_evaluated or receptive_evaluated)
        ):
            effective_base_level = min(tentative_level + 1, 5)
        elif (voice_evaluated and ipf_avg < 50.0) and (receptive_evaluated and icr < 50.0):
            effective_base_level = max(tentative_level - 1, 1)
            lag_tickets = raw_failed
        else:
            effective_base_level = tentative_level
            if effective_base_level >= 3 and raw_failed:
                lag_tickets = raw_failed

        if effective_base_level > tentative_level:
            level_change = LevelChange.PROMOTE
        elif effective_base_level < tentative_level:
            level_change = LevelChange.DEMOTE
        else:
            level_change = LevelChange.MAINTAIN

        icg_val = 85.0 if icr >= 70.0 else 60.0
        iac_val = 90.0 if icr >= 70.0 else 65.0

        strengths: List[str] = []
        if receptive_evaluated and icr >= 75.0:
            strengths.append(f"Excelente comprensión auditiva ({icr}%): entiende con facilidad consignas e identifica objetos y conceptos sin dificultad.")
        if voice_evaluated and ipf_avg >= 75.0:
            strengths.append(f"Muy buena claridad al pronunciar ({ipf_avg}%): articula las palabras de forma clara, segura y comprensible.")
        if mastered:
            strengths.append(f"Sonidos dominados con seguridad: /{', /'.join(mastered)}/.")
        if not strengths:
            strengths.append("Gran motivación, curiosidad y entusiasmo para participar en cada una de las actividades del juego.")

        improvements: List[str] = []
        if lag_tickets:
            improvements.append(
                f"Acompañar y reforzar con juegos cariñosos los sonidos /{', /'.join(lag_tickets)}/ para darle más confianza al hablar."
            )
        elif voice_evaluated and ipf_avg < 70.0:
            improvements.append("Continuar practicando la pronunciación de palabras cotidianas en voz alta mediante juegos de imitación.")
        if receptive_evaluated and icr < 75.0:
            improvements.append("Dar indicaciones sencillas de un solo paso a la vez, acompañadas de gestos visuales amigables.")
        if not improvements:
            improvements.append("Seguir enriqueciendo su vocabulario diario y motivar frases más completas durante el juego libre.")

        strengths_md = "\n".join(f"- {s}" for s in strengths)
        improvements_md = "\n".join(f"- {g}" for g in improvements)

        parent_md = f"""# Resumen de Valoración Inicial
**Paciente:** {patient_id} | **Nivel de inicio sugerido:** Nivel {effective_base_level}

---

### ¿Cómo le fue en esta primera sesión?
Completó su sesión inicial de juego adaptativo de manera independiente y con muy buena concentración. Las actividades se adaptaron automáticamente a su ritmo para identificar en qué etapa se siente más cómodo.

- **Comprensión de consignas:** {icr}% (reconoce palabras y sigue instrucciones con agilidad)
- **Claridad de pronunciación:** {ipf_avg}% (precisión en los sonidos y palabras evaluadas)
- **Tiempo de respuesta:** {tra_avg} segundos (tiempo natural que toma para responder cada consigna)

### ¿En qué destaca? (Sus mayores fortalezas)
{strengths_md}

### ¿Qué podemos acompañar y reforzar?
{improvements_md}

### Consejos prácticos para estimular en casa
1. **Expansión del Habla en familia:** Cuando diga una palabra o frase corta (por ejemplo: "manzana"), repítela con cariño sumando una o dos palabras nuevas ("¡Sí, qué rica manzana roja!").
2. **Celebrar sus intentos de comunicación:** Festeja cada vez que intente nombrar algo sin presionarlo a repetir de forma obligada; modelar con el ejemplo en un espacio tranquilo es la mejor estimulación.
"""

        cot_trace = (
            f"Diagnostico Basal/Ceiling: termination_reason={termination_reason}, basal_established={basal_established}, "
            f"tentative_level={tentative_level}. ICR={icr}%, IPF={ipf_avg}%, motor_discrepancy={is_motor_deficit}. "
            f"Nivel real calibrado: {effective_base_level}, lag_tickets={lag_tickets}."
        )
        rag_summary = (
            f"RAG Genesis Diagnostico {session_id} ({termination_reason}). "
            f"Nivel Base Asignado: {effective_base_level}. IPF: {ipf_avg}%, ICR: {icr}%, LME: {lme}. "
            f"Discrepancia motora: {'SI' if is_motor_deficit else 'NO'}. Rezago: {lag_tickets}."
        )

        return ClinicalEvaluationOutputSchema(
            clinical_reasoning_cot=cot_trace,
            session_id=session_id,
            patient_id=patient_id,
            computed_metrics=ComputedMetrics(
                lme=lme,
                rtl=rtl,
                icg=icg_val,
                iac=iac_val,
            ),
            clinical_evaluation=ClinicalEvaluationSummary(
                level_change=level_change,
                assigned_level_effective=effective_base_level,
                consecutive_deficitary_sessions=0,
                lag_tickets_emitted=len(lag_tickets) > 0,
                target_lag_phonemes=lag_tickets,
            ),
            parent_report_markdown=parent_md,
            rag_summary_text=rag_summary,
        )

    @staticmethod
    def _apply_clinical_guardrails(
        evaluation: ClinicalEvaluationOutputSchema,
        session_id: str,
        patient_id: str,
        current_level: int,
        consecutive_deficitary_count: int,
        tutor_tags: List[str],
        aggregated_metrics: Optional[Dict[str, Any]] = None,
        nlp_metrics: Optional[Dict[str, Any]] = None,
    ) -> ClinicalEvaluationOutputSchema:
        """
        Hard clinical invariants for regular daily sessions:
        1. Canonical session_id, patient_id, and deterministic spaCy LME/RTL cannot be altered by LLM.
        2. A child can NEVER be demoted if consecutive_deficitary_count < 2 (fewer than 3 consecutive deficits).
        3. If exogenous tags (illness, fatigue, poor sleep, noisy environment) are active, DEMOTE and
           deficit counter increments are strictly prohibited.
        4. assigned_level_effective MUST match level_change.
        """
        evaluation.session_id = session_id
        evaluation.patient_id = patient_id

        if nlp_metrics is not None:
            if "lme" in nlp_metrics:
                evaluation.computed_metrics.lme = round(max(0.0, float(nlp_metrics["lme"])), 2)
            if "rtl" in nlp_metrics:
                evaluation.computed_metrics.rtl = round(
                    min(1.0, max(0.0, float(nlp_metrics["rtl"]))), 3
                )

        is_noisy = bool((aggregated_metrics or {}).get("is_noisy_environment", False))
        is_immune = has_exogenous_immunity(tutor_tags, is_noisy_environment=is_noisy)

        summary = evaluation.clinical_evaluation
        summary.target_lag_phonemes = _extract_clean_phonemes(summary.target_lag_phonemes)
        summary.lag_tickets_emitted = len(summary.target_lag_phonemes) > 0

        if summary.level_change == LevelChange.DEMOTE or summary.assigned_level_effective < current_level:
            if is_immune or consecutive_deficitary_count < 2:
                logger.warning("Clinical guardrail triggered: Demotion rejected due to clinical inertia rules.")
                summary.level_change = LevelChange.MAINTAIN
                summary.assigned_level_effective = current_level
                if is_immune:
                    summary.consecutive_deficitary_sessions = consecutive_deficitary_count
                else:
                    summary.consecutive_deficitary_sessions = min(
                        2, max(summary.consecutive_deficitary_sessions, consecutive_deficitary_count + 1)
                    )
            else:
                summary.level_change = LevelChange.DEMOTE
                summary.assigned_level_effective = max(1, current_level - 1)
                summary.consecutive_deficitary_sessions = 0
        elif summary.level_change == LevelChange.PROMOTE:
            metrics = aggregated_metrics or {}
            voice_eval = int(metrics.get("total_voice_events", 1)) > 0
            rec_eval = int(metrics.get("total_receptive_events", 1)) > 0
            ipf_val = float(metrics.get("ipf_avg", 0.0))
            icr_val = float(metrics.get("icr", 0.0))
            voice_ok = (not voice_eval) or ipf_val >= 85.0
            rec_ok = (not rec_eval) or icr_val >= 90.0
            if (voice_eval or rec_eval) and voice_ok and rec_ok:
                summary.assigned_level_effective = min(5, current_level + 1)
                summary.consecutive_deficitary_sessions = 0
            else:
                logger.warning("Clinical guardrail triggered: Promotion rejected due to unmet mastery thresholds.")
                summary.level_change = LevelChange.MAINTAIN
                summary.assigned_level_effective = current_level
                summary.consecutive_deficitary_sessions = consecutive_deficitary_count
        else:
            summary.level_change = LevelChange.MAINTAIN
            summary.assigned_level_effective = current_level
            metrics = aggregated_metrics or {}
            voice_eval = int(metrics.get("total_voice_events", 0)) > 0
            rec_eval = int(metrics.get("total_receptive_events", 0)) > 0
            ipf_val = float(metrics.get("ipf_avg", 0.0))
            icr_val = float(metrics.get("icr", 0.0))
            is_def = (voice_eval and ipf_val < 60.0) or (rec_eval and icr_val < 60.0)
            if is_immune and summary.consecutive_deficitary_sessions > consecutive_deficitary_count:
                summary.consecutive_deficitary_sessions = consecutive_deficitary_count
            elif not is_immune and is_def and summary.consecutive_deficitary_sessions <= consecutive_deficitary_count:
                summary.consecutive_deficitary_sessions = min(2, consecutive_deficitary_count + 1)

        if not evaluation.next_session_plan or not evaluation.next_session_plan.prescribed_activities:
            evaluation.next_session_plan = ClinicalReasonerService._build_clinical_next_session_plan(
                session_id=session_id,
                patient_id=patient_id,
                effective_level=summary.assigned_level_effective,
                lag_phonemes=summary.target_lag_phonemes,
                aggregated_metrics=aggregated_metrics or {},
            )

        return evaluation

    @staticmethod
    def _apply_diagnostic_guardrails(
        evaluation: ClinicalEvaluationOutputSchema,
        session_id: str,
        patient_id: str,
        tentative_level: int,
        aggregated_metrics: Optional[Dict[str, Any]] = None,
        nlp_metrics: Optional[Dict[str, Any]] = None,
    ) -> ClinicalEvaluationOutputSchema:
        """
        Diagnostic calibration guardrails (no clinical inertia):
        - Preserves canonical IDs and spaCy LME/RTL.
        - Forces consecutive_deficitary_sessions = 0.
        - Allows immediate calibration across levels 1..5.
        - Protects against unfair level drop when receptive-motor discrepancy is detected.
        """
        evaluation.session_id = session_id
        evaluation.patient_id = patient_id

        if nlp_metrics is not None:
            if "lme" in nlp_metrics:
                evaluation.computed_metrics.lme = round(max(0.0, float(nlp_metrics["lme"])), 2)
            if "rtl" in nlp_metrics:
                evaluation.computed_metrics.rtl = round(
                    min(1.0, max(0.0, float(nlp_metrics["rtl"]))), 3
                )

        metrics = aggregated_metrics or {}
        voice_evaluated = int(metrics.get("total_voice_events", 0)) > 0
        receptive_evaluated = int(metrics.get("total_receptive_events", 0)) > 0
        icr = float(metrics.get("icr", 0.0))
        ipf_avg = float(metrics.get("ipf_avg", 0.0))
        is_motor_deficit = receptive_evaluated and voice_evaluated and icr >= 80.0 and ipf_avg < 50.0

        summary = evaluation.clinical_evaluation
        summary.consecutive_deficitary_sessions = 0
        calibrated = max(1, min(5, int(summary.assigned_level_effective)))

        clean_lags = _extract_clean_phonemes(summary.target_lag_phonemes)
        agg_failed = _extract_clean_phonemes(metrics.get("failed_phonemes"))
        for ph in agg_failed:
            if ph not in clean_lags:
                clean_lags.append(ph)

        if is_motor_deficit:
            calibrated = max(calibrated, tentative_level)
            if not clean_lags:
                clean_lags = ["p", "t", "k"]

        summary.assigned_level_effective = calibrated
        summary.target_lag_phonemes = clean_lags
        summary.lag_tickets_emitted = len(clean_lags) > 0

        if calibrated > tentative_level:
            summary.level_change = LevelChange.PROMOTE
        elif calibrated < tentative_level:
            summary.level_change = LevelChange.DEMOTE
        else:
            summary.level_change = LevelChange.MAINTAIN

        if not any(header in (evaluation.parent_report_markdown or "") for header in ["Reporte Inicial", "Resumen de Valoración", "Valoracion Inicial", "Diagnostico Fonoaudiologico"]):
            evaluation.parent_report_markdown = (
                "# Resumen de Valoración Inicial\n\n"
                + (evaluation.parent_report_markdown or "").lstrip("# ").strip()
            )

        if not evaluation.next_session_plan or not evaluation.next_session_plan.prescribed_activities:
            evaluation.next_session_plan = ClinicalReasonerService._build_clinical_next_session_plan(
                session_id=session_id,
                patient_id=patient_id,
                effective_level=summary.assigned_level_effective,
                lag_phonemes=summary.target_lag_phonemes,
                aggregated_metrics=metrics,
            )

        return evaluation

    @staticmethod
    def _build_clinical_next_session_plan(
        session_id: str,
        patient_id: str,
        effective_level: int,
        lag_phonemes: List[str],
        aggregated_metrics: Optional[Dict[str, Any]] = None,
        recently_seen_words: Optional[List[str]] = None,
    ) -> NextSessionPlanSchema:
        """
        Synthesizes a clinical therapist session prescription (4 to 5 diverse activities)
        for the patient's next session based on calibrated level, active lag phonemes,
        and rotational variety across the visual & linguistic catalog.
        """
        seed_int = int(
            hashlib.sha256(f"{session_id}:{patient_id}:{effective_level}".encode("utf-8")).hexdigest()[:8],
            16,
        )

        # Master phoneme -> candidate words from the 25-concept visual catalog
        phoneme_word_pool: Dict[str, List[str]] = {
            "m": ["Mamá", "Manzana"],
            "p": ["Papá", "Pato", "Pelota"],
            "b": ["Vaca", "Boca", "Barco", "Avión"],
            "t": ["Taza", "Auto"],
            "k": ["Casa", "Cubo"],
            "g": ["Gato"],
            "s": ["Sapo", "Sol", "Zapato"],
            "l": ["Luna"],
            "f": ["Fuego"],
            "ch": ["Coche"],
            "r": ["Pera"],
            "rr": ["Perro", "Rana"],
            "pl": ["Plátano"],
            "tr": ["Tren"],
        }

        level_words: Dict[int, List[tuple[str, str]]] = {
            1: [("Mamá", "m"), ("Papá", "p"), ("Vaca", "b"), ("Pelota", "p"), ("Pato", "p"), ("Sol", "s")],
            2: [("Casa", "k"), ("Taza", "t"), ("Boca", "b"), ("Gato", "g"), ("Manzana", "m"), ("Auto", "t"), ("Cubo", "k")],
            3: [("Sapo", "s"), ("Luna", "l"), ("Fuego", "f"), ("Coche", "ch"), ("Barco", "b"), ("Avión", "b"), ("Zapato", "s")],
            4: [("Perro", "rr"), ("Pera", "r"), ("Plátano", "pl"), ("Tren", "tr"), ("Rana", "rr")],
            5: [("Tren", "tr"), ("Perro", "rr"), ("Plátano", "pl"), ("Fuego", "f")],
        }

        sentence_bank_by_level: Dict[int, List[List[str]]] = {
            1: [["mamá", "dame", "agua"], ["mira", "la", "pelota"], ["el", "pato", "nada"]],
            2: [
                ["el", "perro", "corre"],
                ["el", "gato", "duerme"],
                ["mamá", "toma", "taza"],
                ["papá", "mira", "el", "sol"],
            ],
            3: [
                ["la", "niña", "come", "manzana"],
                ["el", "sapo", "salta", "alto"],
                ["la", "luna", "brilla", "hoy"],
                ["el", "barco", "va", "por", "agua"],
            ],
            4: [
                ["ayer", "fuimos", "al", "parque"],
                ["el", "tren", "viaja", "muy", "rapido"],
                ["mi", "perro", "juega", "con", "pelota"],
                ["comimos", "un", "platano", "muy", "dulce"],
            ],
            5: [
                ["aunque", "llovia", "salimos", "a", "jugar"],
                ["cuando", "sale", "la", "luna", "dormimos"],
                ["si", "estudiamos", "juntos", "aprendemos", "mas"],
            ],
        }

        pragmatic_bank: List[Dict[str, Any]] = [
            {
                "q": "Juan sale de casa llevando un paraguas abierto. Por que lo lleva?",
                "ans": "Porque esta lloviendo afuera",
                "dist": ["Porque tiene hambre", "Porque va a dormir"],
            },
            {
                "q": "Que significa la expresion: estar en las nubes?",
                "ans": "Estar distraido pensando en otra cosa",
                "dist": ["Volar en un avion alto", "Tener frio en la lluvia"],
            },
            {
                "q": "Sofia se pone su abrigo y bufanda antes de salir. Como esta el clima?",
                "ans": "Hace mucho frio afuera",
                "dist": ["Hace mucho calor en la playa", "Es hora de almorzar"],
            },
            {
                "q": "Que significa la frase: hablar hasta por los codos?",
                "ans": "Hablar muchisimo y con gran entusiasmo",
                "dist": ["Tener dolor en los brazos", "Caminar en silencio"],
            },
        ]

        category_pairs: List[List[str]] = [
            ["animales", "juguetes"],
            ["alimentos", "vehiculos"],
            ["animales", "alimentos"],
            ["hogar", "naturaleza"],
            ["vehiculos", "animales"],
        ]

        all_distractors = ["Pelota", "Gato", "Sol", "Zapato", "Casa", "Manzana", "Auto", "Luna"]
        seen_set = {w.strip().lower() for w in (recently_seen_words or []) if w}
        for inter in (aggregated_metrics or {}).get("activity_interactions") or []:
            if isinstance(inter, dict) and inter.get("target_word"):
                seen_set.add(str(inter["target_word"]).strip().lower())

        blueprints: List[PrescribedActivityBlueprint] = []
        used_words: set[str] = set()

        def _pick_distractors(target_w: str) -> List[str]:
            cands = [d for d in all_distractors if d.lower() != target_w.lower()]
            idx = seed_int % max(1, len(cands))
            rotated = cands[idx:] + cands[:idx]
            return rotated[:2]

        # 1. Lag ticket remediation activities (up to 2)
        clean_lags = _extract_clean_phonemes(lag_phonemes)
        for lag_ph in clean_lags[:2]:
            candidates = phoneme_word_pool.get(lag_ph, ["Papá", "Casa"])
            chosen = next((w for w in candidates if w.lower() not in used_words), candidates[0])
            used_words.add(chosen.lower())
            blueprints.append(
                PrescribedActivityBlueprint(
                    template="El_Nombrador",
                    target_metric="IPF",
                    target_phoneme=lag_ph,
                    is_lag_remediation=True,
                    target_word=chosen,
                    distractor_words=_pick_distractors(chosen),
                    custom_prompt_text=f"Di en voz alta: {chosen}",
                    custom_scaffolding_hint=f"Escucha con atencion el sonido /{lag_ph}/ en {chosen}",
                )
            )

        # 2. Level-specific core activities (rotated by seed_int and avoiding seen_set)
        lvl_candidates = list(level_words.get(effective_level, level_words[2]))
        offset = seed_int % len(lvl_candidates)
        rotated_lvl = lvl_candidates[offset:] + lvl_candidates[:offset]
        # Prioritize words not in seen_set
        rotated_lvl.sort(key=lambda item: (item[0].lower() in seen_set))

        for idx, (word, ph) in enumerate(rotated_lvl):
            if len(blueprints) >= 3:
                break
            if word.lower() in used_words:
                continue
            used_words.add(word.lower())
            use_identificador = (idx % 2 == 1)
            blueprints.append(
                PrescribedActivityBlueprint(
                    template="El_Identificador" if use_identificador else "El_Nombrador",
                    target_metric="ICR" if use_identificador else "IPF",
                    target_phoneme=ph,
                    is_lag_remediation=False,
                    target_word=word,
                    distractor_words=_pick_distractors(word),
                    custom_prompt_text=(
                        f"Busca la imagen de {word}" if use_identificador else f"Nombralo en voz alta: {word}"
                    ),
                )
            )

        # 3. Structural / Syntactic / Categorization activity (El_Constructor)
        if effective_level <= 2 and (seed_int % 2 == 0):
            chosen_cats = category_pairs[seed_int % len(category_pairs)]
            blueprints.append(
                PrescribedActivityBlueprint(
                    template="El_Constructor",
                    target_metric="ICR",
                    target_phoneme="categorizacion",
                    category_pair=chosen_cats,
                    custom_prompt_text=f"Clasifica cada tarjeta en {chosen_cats[0]} o {chosen_cats[1]}",
                )
            )
        else:
            sentences = sentence_bank_by_level.get(effective_level, sentence_bank_by_level[2])
            chosen_sentence = sentences[seed_int % len(sentences)]
            blueprints.append(
                PrescribedActivityBlueprint(
                    template="El_Constructor",
                    target_metric="ICG",
                    target_phoneme="sintaxis",
                    sentence_words=chosen_sentence,
                    custom_prompt_text=f"Ordena la oracion: {' '.join(chosen_sentence)}",
                )
            )

        # 4. For Level >= 3, add a 5th activity (Pragmatic inference for L4-5 or additional Categorization/Naming for L3)
        target_count = 5 if effective_level >= 3 else 4
        if len(blueprints) < target_count:
            if effective_level >= 4:
                prag = pragmatic_bank[seed_int % len(pragmatic_bank)]
                blueprints.append(
                    PrescribedActivityBlueprint(
                        template="El_Identificador",
                        target_metric="IAC",
                        target_phoneme="pragmatica",
                        pragmatic_question=prag["q"],
                        pragmatic_correct_answer=prag["ans"],
                        pragmatic_distractors=prag["dist"],
                        custom_prompt_text=prag["q"],
                    )
                )
            else:
                chosen_cats = category_pairs[(seed_int + 1) % len(category_pairs)]
                blueprints.append(
                    PrescribedActivityBlueprint(
                        template="El_Constructor",
                        target_metric="ICR",
                        target_phoneme="categorizacion",
                        category_pair=chosen_cats,
                        custom_prompt_text=f"Agrupa las tarjetas de {chosen_cats[0]} y {chosen_cats[1]}",
                    )
                )

        focus_summary = (
            f"Plan clinico Nivel {effective_level}: refuerzo articulatorio en {clean_lags} y consolidacion multimodal."
            if clean_lags
            else f"Plan clinico Nivel {effective_level}: progresion fonologica, comprensiva y morfosintactica."
        )

        return NextSessionPlanSchema(
            clinical_focus_summary=focus_summary,
            prescribed_activities=blueprints[:target_count],
        )

    def plan_next_session(
        self,
        patient_id: str,
        patient_name: str,
        current_level: int,
        active_lag_tickets: List[str],
        pending_milestones: List[str],
        recently_seen_words: List[str],
        recent_memories: List[str],
        diagnosis_notes: str = "",
    ) -> NextSessionPlanSchema:
        """
        Uses Gemini LLM as a Clinical Curriculum Planner to design the next session's
        exercises from templates and the concept catalog, with deterministic clinical fallback.
        """
        if self.client is not None:
            user_prompt = ClinicalPrompts.build_session_planner_prompt(
                patient_id=patient_id,
                patient_name=patient_name,
                current_level=current_level,
                active_lag_tickets=active_lag_tickets,
                pending_milestones=pending_milestones,
                recently_seen_words=recently_seen_words,
                recent_memories=recent_memories,
                diagnosis_notes=diagnosis_notes,
            )
            for candidate_model in self._candidate_models(self.model_name):
                try:
                    response = self.client.models.generate_content(
                        model=candidate_model,
                        contents=user_prompt,
                        config={
                            "system_instruction": ClinicalPrompts.SESSION_PLANNER_SYSTEM_INSTRUCTION,
                            "response_mime_type": "application/json",
                            "response_schema": NextSessionPlanSchema,
                            "temperature": 0.35,
                        },
                    )
                    if getattr(response, "text", None):
                        parsed = json.loads(response.text)
                        if isinstance(parsed, dict) and parsed.get("prescribed_activities"):
                            return NextSessionPlanSchema(**parsed)
                except Exception as e:
                    logger.debug("LLM session planner fallback on %s: %s", candidate_model, e)

        return self._build_clinical_next_session_plan(
            session_id=f"PLAN_{patient_id}_{len(recently_seen_words)}",
            patient_id=patient_id,
            effective_level=current_level,
            lag_phonemes=active_lag_tickets,
            recently_seen_words=recently_seen_words,
        )

    async def aplan_next_session(
        self,
        patient_id: str,
        patient_name: str,
        current_level: int,
        active_lag_tickets: List[str],
        pending_milestones: List[str],
        recently_seen_words: List[str],
        recent_memories: List[str],
        diagnosis_notes: str = "",
    ) -> NextSessionPlanSchema:
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(
                    self.plan_next_session,
                    patient_id=patient_id,
                    patient_name=patient_name,
                    current_level=current_level,
                    active_lag_tickets=active_lag_tickets,
                    pending_milestones=pending_milestones,
                    recently_seen_words=recently_seen_words,
                    recent_memories=recent_memories,
                    diagnosis_notes=diagnosis_notes,
                ),
                timeout=12.0,
            )
        except Exception:
            return self._build_clinical_next_session_plan(
                session_id=f"PLAN_{patient_id}_{len(recently_seen_words)}",
                patient_id=patient_id,
                effective_level=current_level,
                lag_phonemes=active_lag_tickets,
                recently_seen_words=recently_seen_words,
            )
