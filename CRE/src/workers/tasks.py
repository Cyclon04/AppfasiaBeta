import asyncio
from datetime import datetime, timezone
import logging
from typing import Any, Dict, List
from src.db.session import AsyncSessionLocal, engine
from src.models.clinical_evaluation import ClinicalEvaluationRecord
from src.models.patient_state import PatientState
from src.models.session_recipe import SessionRecipeRecord
from src.repositories.clinical_memory_repository import ClinicalMemoryRepository
from src.repositories.patient_state_repository import PatientStateRepository
from src.repositories.session_analytics_repository import SessionAnalyticsRepository
from src.repositories.session_recipe_repository import SessionRecipeRepository
from src.repositories.telemetry_repository import TelemetryRepository
from src.schemas.common import SessionMode
from src.services.clinical_reasoner import ClinicalReasonerService
from src.services.embedding_service import EmbeddingService
from src.services.metrics_aggregator import MetricsAggregator
from src.services.nlp_engine import NLPEngine
from src.services.recipe_compiler import SessionRecipeCompiler
from src.services.spaced_repetition_service import SpacedRepetitionService
from src.workers.celery_app import celery_app

logger = logging.getLogger("celery_tasks")


async def async_process_telemetry(session_id: str) -> Dict[str, Any]:
    """
    Complete end-to-end asynchronous processing pipeline:
    1. Status update to PROCESSING
    2. Primary device metrics aggregation (IPF, TRA, ICR, SNR, phoneme mastery/failure)
    3. NLP structural metrics via spaCy (LME, RTL)
    4. Semantic RAG historical context retrieval from pgvector
    5. Deliberative clinical reasoning with Gemini failover / ClinicalReasonerService
    6. Vector embedding generation (768-dim) and storage in patient_clinical_memory
    7. Patient longitudinal state update (level, clinical inertia, lag ticket resolution)
    8. Spaced repetition queue progression (24H -> 72H -> 7D -> 21D)
    9. Longitudinal analytics persistence, evaluation record upsert, status -> PROCESSED
    """
    async with AsyncSessionLocal() as session:
        telemetry_repo = TelemetryRepository(session)
        record = await telemetry_repo.get_by_session_id(session_id)

        if not record:
            logger.error("Telemetry record for session %s not found", session_id)
            raise ValueError(f"Telemetry log for session {session_id} does not exist")

        # 1. Update status to PROCESSING
        await telemetry_repo.update_status(session_id, "PROCESSING")
        await session.commit()

        raw_log = record.raw_log
        patient_id = record.patient_id
        logger.info("Starting clinical processing for session %s (patient: %s)", session_id, patient_id)

        # Retrieve compiled session recipe if available to resolve canonical atom_id & target_phoneme
        recipe_repo = SessionRecipeRepository(session)
        recipe_record = await recipe_repo.get_by_session_id(session_id)
        if (
            session_id.startswith("SES_DIAG_")
            or (isinstance(recipe_record, SessionRecipeRecord) and recipe_record.mode == "DIAGNOSTIC")
        ):
            from src.services.diagnostic_service import DiagnosticService

            logger.info("Routing diagnostic session %s to DiagnosticService", session_id)
            diag_eval = await DiagnosticService(session).evaluate_diagnostic_session(session_id)
            return {
                "status": "PROCESSED",
                "session_id": session_id,
                "patient_id": patient_id,
                "assigned_level": diag_eval.clinical_evaluation.assigned_level_effective,
                "level_change": diag_eval.clinical_evaluation.level_change.value,
            }

        recipe_activities: List[Dict[str, Any]] = []
        if isinstance(recipe_record, SessionRecipeRecord) and isinstance(recipe_record.recipe, dict):
            recipe_activities = recipe_record.recipe.get("activities", [])

        # 2. Extract and compute primary device metrics
        aggregated = MetricsAggregator.aggregate(raw_log, recipe_activities=recipe_activities)

        # 3. Structural NLP processing with spaCy (LME, RTL)
        nlp_engine = NLPEngine()
        nlp_results = nlp_engine.analyze_speech(aggregated.transcription_utterances)

        # 4. Retrieve patient longitudinal state & merge any pending tutor context notes/milestones
        patient_repo = PatientStateRepository(session)
        patient_state = await patient_repo.get_by_id(patient_id)
        if not patient_state:
            patient_state = await patient_repo.create_or_init(patient_id=patient_id, current_level=1)
            await session.commit()

        pending_tags = list(getattr(patient_state, "pending_context_tags", None) or [])
        pending_milestones = list(getattr(patient_state, "pending_milestones", None) or [])
        merged_tags = list(dict.fromkeys([*(aggregated.tutor_context_tags or []), *pending_tags]))
        merged_milestones = list(
            dict.fromkeys([*(aggregated.tutor_reported_milestones or []), *pending_milestones])
        )

        # 5. Semantic Vector RAG retrieval from pgvector (with recent fallback)
        embedding_service = EmbeddingService()
        memory_repo = ClinicalMemoryRepository(session)
        query_text = (
            f"Nivel {patient_state.current_level}. IPF {aggregated.ipf_avg}%, ICR {aggregated.icr}%. "
            f"Fonemas fallidos: {aggregated.failed_phonemes}. Enunciados: {aggregated.transcription_utterances}."
        )
        query_embedding = await embedding_service.agenerate_embedding(query_text)
        historical_summaries: List[str] = []
        try:
            similar_pairs = await memory_repo.search_similar_memories(
                patient_id=patient_id,
                query_embedding=query_embedding,
                limit=3,
            )
            historical_summaries = [
                pair[0].rag_summary
                for pair in (similar_pairs or [])
                if pair and getattr(pair[0], "rag_summary", None)
            ]
        except Exception:
            historical_summaries = []

        if not historical_summaries:
            recent_memories = await memory_repo.get_recent_memories(patient_id=patient_id, limit=3)
            historical_summaries = [
                m.rag_summary for m in (recent_memories or []) if getattr(m, "rag_summary", None)
            ]

        # 6. Deliberative clinical reasoning with Gemini Flash Lite failover
        reasoner = ClinicalReasonerService()
        evaluation = await reasoner.aevaluate_session(
            session_id=session_id,
            patient_id=patient_id,
            current_level=patient_state.current_level,
            consecutive_deficitary_count=patient_state.consecutive_deficitary_count,
            active_lag_tickets=patient_state.active_lag_tickets or [],
            tutor_tags=merged_tags,
            aggregated_metrics={
                "ipf_avg": aggregated.ipf_avg,
                "tra_avg": aggregated.tra_avg,
                "icr": aggregated.icr,
                "is_noisy_environment": aggregated.is_noisy_environment,
                "total_voice_events": aggregated.total_voice_events,
                "total_receptive_events": aggregated.total_receptive_events,
                "timeout_or_null_events": aggregated.timeout_or_null_events,
                "failed_phonemes": aggregated.failed_phonemes,
                "mastered_phonemes": aggregated.mastered_phonemes,
                "activity_interactions": aggregated.activity_interactions,
            },
            nlp_metrics=nlp_results,
            historical_memories=historical_summaries,
            tutor_reported_milestones=merged_milestones,
        )

        # 7. Generate vector embedding for RAG summary (768-dim)
        rag_embedding = await embedding_service.agenerate_embedding(evaluation.rag_summary_text)

        # 8. Persist clinical memory with pgvector (idempotent upsert by session_id)
        await memory_repo.upsert_memory(
            patient_id=patient_id,
            session_id=session_id,
            rag_summary=evaluation.rag_summary_text,
            embedding=rag_embedding,
        )

        # 9. Resolve mastered Lag Tickets and merge newly emitted Lag Tickets
        existing_lags = [str(p).strip().lower() for p in (patient_state.active_lag_tickets or [])]
        mastered_set = {str(p).strip().lower() for p in aggregated.mastered_phonemes}
        new_emitted = [
            str(p).strip().lower()
            for p in (
                evaluation.clinical_evaluation.target_lag_phonemes
                if evaluation.clinical_evaluation.lag_tickets_emitted
                else []
            )
        ]
        resolved_lags = [
            ph for ph in existing_lags if ph not in mastered_set or ph in new_emitted
        ]
        for ph in new_emitted:
            if ph and ph not in resolved_lags:
                resolved_lags.append(ph)

        await patient_repo.update_clinical_state(
            patient_id=patient_id,
            new_level=evaluation.clinical_evaluation.assigned_level_effective,
            consecutive_deficitary_count=evaluation.clinical_evaluation.consecutive_deficitary_sessions,
            active_lag_tickets=resolved_lags,
            evaluation_date=datetime.now(timezone.utc),
        )
        if isinstance(patient_state, PatientState) and (pending_tags or pending_milestones):
            await patient_repo.clear_pending_context(patient_id=patient_id)

        # 10. Update Spaced Repetition Queue
        srs_service = SpacedRepetitionService(session)
        await srs_service.update_spaced_repetition(
            patient_id=patient_id,
            events=raw_log.get("events", []),
            base_time=datetime.now(timezone.utc),
            recipe_activities=recipe_activities,
        )

        # 11. Record compact longitudinal analytics for instant dashboard charts
        analytics_repo = SessionAnalyticsRepository(session)
        await analytics_repo.record_session(
            session_id=session_id,
            patient_id=patient_id,
            assigned_level=evaluation.clinical_evaluation.assigned_level_effective,
            ipf_avg=aggregated.ipf_avg,
            icr=aggregated.icr,
            tra_avg=aggregated.tra_avg,
            lme=evaluation.computed_metrics.lme,
            rtl=evaluation.computed_metrics.rtl,
            icg=evaluation.computed_metrics.icg,
            iac=evaluation.computed_metrics.iac,
            level_change=evaluation.clinical_evaluation.level_change.value,
            session_mode=str(raw_log.get("mode", "REGULAR_LESSON")),
            duration_sec=int(raw_log.get("total_duration_sec", 0) or 0),
            termination_reason=str(raw_log.get("termination_reason", "COMPLETED_NORMALLY")),
        )

        # 12. Store evaluation output record idempotently
        existing_eval = await session.get(ClinicalEvaluationRecord, session_id)
        if isinstance(existing_eval, ClinicalEvaluationRecord):
            existing_eval.evaluation_output = evaluation.model_dump()
        else:
            eval_record = ClinicalEvaluationRecord(
                session_id=session_id,
                patient_id=patient_id,
                evaluation_output=evaluation.model_dump(),
            )
            session.add(eval_record)

        # 14. Emit persistent in-app guardian notification (idempotent-safe best effort)
        try:
            guardian_id = getattr(patient_state, "guardian_id", None) if isinstance(patient_state, PatientState) else None
            if guardian_id:
                from src.repositories.notification_repository import NotificationRepository
                notif_repo = NotificationRepository(session)
                lvl_eff = evaluation.clinical_evaluation.assigned_level_effective
                def_cnt = evaluation.clinical_evaluation.consecutive_deficitary_sessions
                if def_cnt >= 2:
                    await notif_repo.create_notification(
                        patient_id=patient_id,
                        guardian_id=guardian_id,
                        category="CLINICAL_ALERT",
                        title="Observacion clinica recomendada",
                        message=f"Se registraron {def_cnt} sesiones consecutivas con rendimiento bajo. La proxima leccion incluira refuerzo.",
                    )
                else:
                    await notif_repo.create_notification(
                        patient_id=patient_id,
                        guardian_id=guardian_id,
                        category="SESSION_COMPLETED",
                        title="Sesion evaluada por el CRE",
                        message=f"Sesion {session_id} completada en Nivel {lvl_eff}. Reporte clinico actualizado.",
                    )
        except Exception:
            pass

        # 13. Pre-compile the next daily session recipe using the LLM's therapeutic prescription
        try:
            if isinstance(patient_state, PatientState):
                patient_state.current_level = evaluation.clinical_evaluation.assigned_level_effective
                patient_state.active_lag_tickets = resolved_lags
                compiler = SessionRecipeCompiler(session)
                await compiler.compile_recipe(
                    patient_id=patient_id,
                    mode=SessionMode.REGULAR_LESSON,
                    llm_plan=evaluation.next_session_plan,
                )
        except Exception as compile_err:
            logger.debug("Pre-compilation of next daily session skipped: %s", compile_err)

        # 14. Mark telemetry status as PROCESSED
        await telemetry_repo.update_status(session_id, "PROCESSED")
        await session.commit()

        logger.info(
            "Successfully completed clinical pipeline for session %s. Level result: %s (Effective: %d)",
            session_id,
            evaluation.clinical_evaluation.level_change.value,
            evaluation.clinical_evaluation.assigned_level_effective,
        )

        return evaluation.model_dump()


async def _mark_telemetry_failed(session_id: str, dispose_engine: bool = False) -> None:
    try:
        async with AsyncSessionLocal() as session:
            repo = TelemetryRepository(session)
            await repo.update_status(session_id, "FAILED")
            await session.commit()
    except Exception as mark_err:
        logger.warning("Could not mark session %s as FAILED: %s", session_id, mark_err)
    finally:
        if dispose_engine and not str(engine.url).startswith("sqlite"):
            await engine.dispose()


async def _run_celery_pipeline_with_pool_cleanup(session_id: str) -> Dict[str, Any]:
    try:
        return await async_process_telemetry(session_id)
    finally:
        if not str(engine.url).startswith("sqlite"):
            await engine.dispose()


@celery_app.task(name="process_telemetry_task", queue="telemetry_processing", bind=True, max_retries=3)
def process_telemetry_task(self, session_id: str) -> Dict[str, Any]:
    """
    Celery task entrypoint executed asynchronously by worker.
    Disposes asyncpg connection pool before event loop closes and marks FAILED if retries exhaust.
    """
    try:
        return asyncio.run(_run_celery_pipeline_with_pool_cleanup(session_id))
    except Exception as exc:
        logger.exception("Error executing process_telemetry_task for %s: %s", session_id, exc)
        if self.request.retries >= self.max_retries:
            asyncio.run(_mark_telemetry_failed(session_id))
            raise
        raise self.retry(exc=exc, countdown=2 ** self.request.retries)
