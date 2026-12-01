from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional, Set
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.config import settings
from src.models.atom import ResourceAtom
from src.models.clinical_evaluation import ClinicalEvaluationRecord
from src.models.patient_state import PatientState
from src.repositories.clinical_memory_repository import ClinicalMemoryRepository
from src.repositories.dictionary_repository import DictionaryRepository, MINIGAME_TEMPLATES
from src.repositories.patient_state_repository import PatientStateRepository
from src.repositories.session_analytics_repository import SessionAnalyticsRepository
from src.repositories.session_recipe_repository import SessionRecipeRepository
from src.repositories.telemetry_repository import TelemetryRepository
from src.schemas.clinical_evaluation import (
    ClinicalEvaluationOutputSchema,
    ClinicalEvaluationSummary,
    ComputedMetrics,
)
from src.schemas.common import LevelChange, SessionMode
from src.schemas.session_recipe import (
    ActivityItem,
    DiagnosticRules,
    SessionRecipeSchema,
)
from src.services.clinical_reasoner import ClinicalReasonerService, NON_PHONEME_META_TARGETS
from src.services.embedding_service import EmbeddingService
from src.services.metrics_aggregator import MetricsAggregator
from src.services.nlp_engine import NLPEngine
from src.services.recipe_compiler import SessionRecipeCompiler, ensure_vm_fallback_options

logger = logging.getLogger("diagnostic_service")


class DiagnosticService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.dict_repo = DictionaryRepository(session)
        self.patient_repo = PatientStateRepository(session)
        self.recipe_repo = SessionRecipeRepository(session)
        self.telemetry_repo = TelemetryRepository(session)
        self.memory_repo = ClinicalMemoryRepository(session)
        self.analytics_repo = SessionAnalyticsRepository(session)

    @staticmethod
    def calculate_starting_level(
        age_years: float,
        diagnosis_notes: Optional[str] = None,
    ) -> int:
        """
        Maps chronological age minus 0.5 years confidence offset into the 5 clinical
        Brown / Bloom & Lahey developmental brackets (Handoff Section 3.1 & Section 5):
          - Level 1: 0 to < 2 years
          - Level 2: 2 to < 4 years
          - Level 3: 4 to < 6 years
          - Level 4: 6 to < 8 years
          - Level 5: 8 to 18 years (clamped to Level 5)
        Applies a conservative -1 bracket offset when diagnosis_notes indicate
        expressive/motor impairment or significant language delay.
        """
        effective_age = max(0.0, float(age_years) - 0.5)
        if effective_age < 2.0:
            base_level = 1
        elif effective_age < 4.0:
            base_level = 2
        elif effective_age < 6.0:
            base_level = 3
        elif effective_age < 8.0:
            base_level = 4
        else:
            base_level = 5

        if diagnosis_notes:
            lowered = diagnosis_notes.lower()
            clinical_markers = (
                "afasia",
                "apraxia",
                "disfasia",
                "sever",
                "moderad",
                "retraso",
                "autis",
                "no habla",
                "preverbal",
            )
            if any(marker in lowered for marker in clinical_markers):
                base_level = max(1, base_level - 1)
        return base_level

    @classmethod
    def _build_progressive_level_order(cls, initial_level: int) -> List[int]:
        """
        Orders diagnostic candidate levels starting at initial_level (to establish Basal),
        followed by progressive upward levels (to locate Ceiling), and lower fallback levels.
        """
        ordered: List[int] = [initial_level]
        for lv in range(initial_level + 1, 6):
            ordered.append(lv)
        for lv in range(initial_level - 1, 0, -1):
            ordered.append(lv)
        return ordered

    async def start_diagnostic(
        self,
        patient_id: str,
        age_years: float,
        diagnosis_notes: Optional[str] = None,
        reference_time: Optional[datetime] = None,
    ) -> SessionRecipeSchema:
        """
        Pre-Test: Compiles diagnostic session recipe adhering to Basal & Ceiling protocol.
        Builds progressive activities and a per-level diagnostic_bank (Levels 1-5)
        so the IRE can adaptively step up/down in real time without live CRE calls.
        """
        now = reference_time or datetime.now(timezone.utc)
        date_str = now.strftime("%Y%m%d")
        session_id = f"SES_DIAG_{date_str}_{uuid.uuid4().hex[:4].upper()}"

        initial_level = self.calculate_starting_level(age_years, diagnosis_notes=diagnosis_notes)

        # Initialize or sync patient starting baseline level
        patient = await self.patient_repo.create_or_init(
            patient_id=patient_id, current_level=initial_level
        )
        if isinstance(patient, PatientState) and patient.current_level != initial_level:
            patient.current_level = initial_level
        await self.session.flush()

        # Build per-level diagnostic_bank (Levels 1-5) and progressive activities
        diagnostic_bank: Dict[int, List[ActivityItem]] = {lv: [] for lv in range(1, 6)}
        bank_seen_ids: Set[str] = set()
        for lv in range(1, 6):
            lv_bank_atoms = await self.dict_repo.list_atoms(
                suggested_level=lv,
                exclude_minigames=True,
                limit=6,
            )
            for idx, atom in enumerate(lv_bank_atoms or [], 1):
                if not isinstance(atom, ResourceAtom):
                    continue
                if atom.template in MINIGAME_TEMPLATES or str(atom.atom_id).startswith("ATOM_MINI"):
                    continue
                if atom.atom_id in bank_seen_ids:
                    continue
                bank_seen_ids.add(atom.atom_id)
                diag_config = ensure_vm_fallback_options(dict(atom.config), atom.hardware)
                diag_config.pop("scaffolding_audio_url", None)
                diagnostic_bank[lv].append(
                    ActivityItem(
                        activity_id=f"DIAG_L{lv}_{idx:02d}",
                        atom_id=atom.atom_id,
                        suggested_level=atom.suggested_level,
                        template=atom.template,
                        hardware=atom.hardware,
                        target_metric=atom.target_metric,
                        is_lag_ticket_remediation=False,
                        config=diag_config,
                    )
                )

        # Retrieve progressive multi-level bank of up to 15 un-scaffolded non-minigame atoms
        collected_atoms: List[ResourceAtom] = []
        seen_ids: Set[str] = set()
        for lv in self._build_progressive_level_order(initial_level):
            per_level_limit = 4 if lv == initial_level else 3
            lv_atoms = await self.dict_repo.list_atoms(
                suggested_level=lv,
                exclude_minigames=True,
                limit=per_level_limit,
            )
            for atom in lv_atoms or []:
                if not isinstance(atom, ResourceAtom):
                    continue
                if atom.template in MINIGAME_TEMPLATES or str(atom.atom_id).startswith("ATOM_MINI"):
                    continue
                if atom.atom_id not in seen_ids:
                    seen_ids.add(atom.atom_id)
                    collected_atoms.append(atom)
                if len(collected_atoms) >= 15:
                    break
            if len(collected_atoms) >= 15:
                break

        if not collected_atoms:
            fallback_atoms = await self.dict_repo.list_atoms(exclude_minigames=True, limit=15)
            for atom in fallback_atoms or []:
                if isinstance(atom, ResourceAtom) and atom.atom_id not in seen_ids:
                    seen_ids.add(atom.atom_id)
                    collected_atoms.append(atom)

        activities: List[ActivityItem] = []
        for i, atom in enumerate(collected_atoms[:15], 1):
            # Strip scaffolding audio in diagnostic mode to test pure independent capacity
            diag_config = ensure_vm_fallback_options(dict(atom.config), atom.hardware)
            diag_config.pop("scaffolding_audio_url", None)

            activities.append(
                ActivityItem(
                    activity_id=f"DIAG_{i:02d}",
                    atom_id=atom.atom_id,
                    suggested_level=atom.suggested_level,
                    template=atom.template,
                    hardware=atom.hardware,
                    target_metric=atom.target_metric,
                    is_lag_ticket_remediation=False,
                    config=diag_config,
                )
            )

        if not activities:
            activities.append(
                ActivityItem(
                    activity_id="DIAG_01",
                    atom_id="ATOM_L1_04",
                    suggested_level=initial_level,
                    template="El_Identificador",
                    hardware="T-S",
                    target_metric="ICR",
                    is_lag_ticket_remediation=False,
                    config={
                        "timeout_sec": 6.0,
                        "audio_stimulus_url": "assets/audio/prompts/busca_pelota.mp3",
                        "options": [
                            {"option_id": "OPT_1", "image_url": "assets/img/pelota.png", "text": "Pelota", "is_correct": True},
                            {"option_id": "OPT_2", "image_url": "assets/img/zapato.png", "text": "Zapato", "is_correct": False},
                        ],
                    },
                )
            )

        diagnostic_rules = DiagnosticRules(
            basal_consecutive_success_required=3,
            ceiling_consecutive_failures_required=3,
            max_interactions=15,
        )

        recipe = SessionRecipeSchema(
            session_id=session_id,
            patient_id=patient_id,
            mode=SessionMode.DIAGNOSTIC,
            assigned_level=initial_level,
            max_duration_sec=600,
            diagnostic_rules=diagnostic_rules,
            activities=activities,
            diagnostic_bank=diagnostic_bank,
            contingency_minigame=None,
        )

        await self.recipe_repo.save_recipe(
            session_id=session_id,
            patient_id=patient_id,
            mode=SessionMode.DIAGNOSTIC.value,
            recipe=recipe.model_dump(),
        )

        logger.info(
            "Created diagnostic recipe %s for patient %s (Starting Level %d for age %.1f, %d items)",
            session_id,
            patient_id,
            initial_level,
            age_years,
            len(activities),
        )
        return recipe

    async def evaluate_diagnostic_session(self, session_id: str) -> ClinicalEvaluationOutputSchema:
        """
        Post-Test: Evaluates diagnostic telemetry log using Basal/Ceiling progression and
        receptive vs articulatory discrepancy rules (with Gemini Flash deliberation when enabled),
        assigns Real Base Level in patients_state, records analytics & RAG memory, marks telemetry
        PROCESSED, and pre-compiles the first regular therapeutic session recipe.
        """
        record = await self.telemetry_repo.get_by_session_id(session_id)
        if not record:
            raise ValueError(f"Telemetry log for session {session_id} not found")

        raw_log = record.raw_log
        patient_id = record.patient_id

        recipe_activities: List[Dict[str, Any]] = []
        try:
            recipe_rec = await self.recipe_repo.get_by_session_id(session_id)
            if recipe_rec and isinstance(getattr(recipe_rec, "recipe", None), dict):
                recipe_activities = recipe_rec.recipe.get("activities", [])
        except Exception:
            recipe_activities = []

        aggregated = MetricsAggregator.aggregate(raw_log, recipe_activities=recipe_activities)
        nlp_engine = NLPEngine()
        nlp_results = nlp_engine.analyze_speech(aggregated.transcription_utterances)

        ipf_avg = aggregated.ipf_avg
        icr = aggregated.icr
        lme = nlp_results["lme"]
        rtl = nlp_results["rtl"]

        patient_state = await self.patient_repo.get_by_id(patient_id)
        initial_level = (
            patient_state.current_level
            if isinstance(patient_state, PatientState)
            else 2
        )

        age_years: Optional[float] = None
        if isinstance(patient_state, PatientState) and getattr(patient_state, "birth_date", None):
            birth_val = patient_state.birth_date
            today_date = datetime.now(timezone.utc).date()
            birth_date = birth_val.date() if isinstance(birth_val, datetime) else birth_val
            age_years = round(max(0.0, (today_date - birth_date).days / 365.25), 1)

        termination_reason = str(raw_log.get("termination_reason") or "COMPLETED_NORMALLY")
        basal_established = raw_log.get("basal_established")

        # Specialized Basal & Ceiling clinical deliberation (no clinical inertia)
        flash_reasoner = ClinicalReasonerService(model_name=settings.GEMINI_FLASH_MODEL)
        evaluation = await flash_reasoner.aevaluate_diagnostic(
            session_id=session_id,
            patient_id=patient_id,
            tentative_level=initial_level,
            age_years=age_years,
            termination_reason=termination_reason,
            basal_established=basal_established,
            aggregated_metrics={
                "ipf_avg": ipf_avg,
                "tra_avg": aggregated.tra_avg,
                "icr": icr,
                "is_noisy_environment": aggregated.is_noisy_environment,
                "total_voice_events": aggregated.total_voice_events,
                "total_receptive_events": aggregated.total_receptive_events,
                "timeout_or_null_events": aggregated.timeout_or_null_events,
                "tutor_context_tags": aggregated.tutor_context_tags,
                "failed_phonemes": [
                    p for p in aggregated.failed_phonemes if p not in NON_PHONEME_META_TARGETS
                ],
                "mastered_phonemes": aggregated.mastered_phonemes,
                "activity_interactions": aggregated.activity_interactions,
            },
            nlp_metrics=nlp_results,
        )

        effective_base_level = evaluation.clinical_evaluation.assigned_level_effective
        lag_tickets = (
            list(evaluation.clinical_evaluation.target_lag_phonemes)
            if evaluation.clinical_evaluation.lag_tickets_emitted
            else []
        )
        icg_val = evaluation.computed_metrics.icg
        iac_val = evaluation.computed_metrics.iac
        rag_summary = evaluation.rag_summary_text

        # Update patient state with calibrated Real Base Level and initial lag tickets
        await self.patient_repo.update_clinical_state(
            patient_id=patient_id,
            new_level=effective_base_level,
            consecutive_deficitary_count=0,
            active_lag_tickets=lag_tickets,
            evaluation_date=datetime.now(timezone.utc),
        )
        patient_record = await self.patient_repo.get_by_id(patient_id)
        if isinstance(patient_record, PatientState):
            patient_record.diagnostic_completed = True
            await self.session.flush()
            if patient_record.guardian_id:
                try:
                    from src.repositories.notification_repository import NotificationRepository
                    await NotificationRepository(self.session).create_notification(
                        patient_id=patient_id,
                        guardian_id=patient_record.guardian_id,
                        category="DIAGNOSTIC_READY",
                        title="Evaluacion diagnostica completada",
                        message=f"Nivel base asignado: Nivel {effective_base_level}. La primera leccion personalizada esta lista.",
                    )
                except Exception:
                    pass

        # Store RAG Genesis Memory (idempotent upsert)
        emb_service = EmbeddingService()
        embedding = await emb_service.agenerate_embedding(rag_summary)
        await self.memory_repo.upsert_memory(
            patient_id=patient_id,
            session_id=session_id,
            rag_summary=rag_summary,
            embedding=embedding,
        )

        # Record longitudinal analytics point
        try:
            await self.analytics_repo.record_session(
                session_id=session_id,
                patient_id=patient_id,
                assigned_level=effective_base_level,
                ipf_avg=ipf_avg,
                icr=icr,
                tra_avg=aggregated.tra_avg,
                lme=lme,
                rtl=rtl,
                icg=icg_val,
                iac=iac_val,
                level_change=evaluation.clinical_evaluation.level_change.value,
                session_mode=telemetry_payload.mode.value,
                duration_sec=int(telemetry_payload.total_duration_sec or 0),
                termination_reason=telemetry_payload.termination_reason.value,
            )
        except Exception:
            pass

        # Store Clinical Evaluation idempotently
        existing_eval = await self.session.get(ClinicalEvaluationRecord, session_id)
        if isinstance(existing_eval, ClinicalEvaluationRecord):
            existing_eval.evaluation_output = evaluation.model_dump()
        else:
            eval_record = ClinicalEvaluationRecord(
                session_id=session_id,
                patient_id=patient_id,
                evaluation_output=evaluation.model_dump(),
            )
            self.session.add(eval_record)

        await self.telemetry_repo.update_status(session_id, "PROCESSED")

        # Pre-compile the patient's first regular therapeutic session recipe (Handoff Section 5 Post-Test)
        try:
            if isinstance(patient_state, PatientState):
                patient_state.current_level = effective_base_level
                patient_state.active_lag_tickets = lag_tickets
                compiler = SessionRecipeCompiler(self.session)
                await compiler.compile_recipe(
                    patient_id=patient_id,
                    mode=SessionMode.REGULAR_LESSON,
                    llm_plan=evaluation.next_session_plan,
                )
        except Exception as compile_err:
            logger.debug("Pre-compilation after diagnostic skipped: %s", compile_err)

        await self.session.commit()
        return evaluation
