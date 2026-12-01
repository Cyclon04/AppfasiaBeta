from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set


NON_PENALIZING_STATUSES = {"TIMEOUT", "NULL_ATTEMPT", "NOISY_ENVIRONMENT"}


@dataclass
class AggregatedTelemetryMetrics:
    session_id: str
    patient_id: str
    ipf_avg: float
    tra_avg: float
    icr: float
    minigames_triggered: int
    ambient_snr_avg_dbfs: float
    is_noisy_environment: bool
    tutor_context_tags: List[str] = field(default_factory=list)
    tutor_reported_milestones: List[str] = field(default_factory=list)
    transcription_utterances: List[str] = field(default_factory=list)
    total_events: int = 0
    total_voice_events: int = 0
    total_receptive_events: int = 0
    timeout_or_null_events: int = 0
    failed_phonemes: List[str] = field(default_factory=list)
    mastered_phonemes: List[str] = field(default_factory=list)
    activity_interactions: List[Dict[str, Any]] = field(default_factory=list)


class MetricsAggregator:
    @staticmethod
    def aggregate(
        telemetry_data: Dict[str, Any],
        recipe_activities: Optional[List[Dict[str, Any]]] = None,
    ) -> AggregatedTelemetryMetrics:
        session_id = telemetry_data.get("session_id", "")
        patient_id = telemetry_data.get("patient_id", "")
        raw_snr = telemetry_data.get("ambient_snr_avg_dbfs")
        ambient_snr = float(raw_snr) if raw_snr is not None else -35.0
        tutor_tags = list(telemetry_data.get("tutor_context_tags") or [])
        milestones = list(telemetry_data.get("tutor_reported_milestones") or [])
        minigames = int(telemetry_data.get("minigames_triggered", 0))

        recipe_map: Dict[str, Dict[str, Any]] = {}
        for act in recipe_activities or []:
            act_id = act.get("activity_id")
            if act_id:
                recipe_map[act_id] = act

        events = telemetry_data.get("events", [])
        total_events = len(events)

        # Voice metrics (V-M) deduplicated by activity_id (latest valid attempt)
        voice_ipf_by_activity: Dict[str, float] = {}
        utterances: List[str] = []
        failed_phonemes_set: Set[str] = set()
        mastered_phonemes_set: Set[str] = set()

        # Receptive metrics (T-S and T-A) deduplicated by activity_id
        receptive_activity_ids: Set[str] = set()
        receptive_first_attempt_success_ids: Set[str] = set()

        # Reaction time (TRA) and non-penalizing null/timeout counters
        tra_scores: List[float] = []
        timeout_or_null_events = 0
        interactions: List[Dict[str, Any]] = []

        for idx, ev in enumerate(events):
            if ev.get("is_minigame") is True:
                continue

            act_id = ev.get("activity_id") or f"ACT_{idx + 1:02d}"
            recipe_act = recipe_map.get(act_id, {})
            recipe_cfg = recipe_act.get("config") or {}

            hw = ev.get("hardware_used")
            attempt = int(ev.get("attempt", 1) or 1)
            is_correct = ev.get("is_correct")
            status = ev.get("status")
            tra_sec = ev.get("tra_sec")

            is_non_penalizing = (
                isinstance(status, str) and status.upper() in NON_PENALIZING_STATUSES
            )
            if is_non_penalizing:
                timeout_or_null_events += 1
                interactions.append(
                    {
                        "activity_id": act_id,
                        "atom_id": ev.get("atom_id") or recipe_act.get("atom_id"),
                        "suggested_level": recipe_act.get("suggested_level"),
                        "template": recipe_act.get("template"),
                        "target_metric": recipe_act.get("target_metric"),
                        "hardware_used": hw,
                        "attempt": attempt,
                        "status": status,
                    }
                )
                continue

            if tra_sec is not None and (
                status is None or str(status).upper() in ("VALID_RESPONSE", "SUCCESS")
            ):
                tra_scores.append(float(tra_sec))

            resolved_phoneme = (
                ev.get("target_phoneme")
                or recipe_cfg.get("target_phoneme")
                or ((ev.get("expected_phonemes") or [None])[0])
            )

            if hw == "V-M":
                ipf = ev.get("ipf_score")
                if ipf is not None:
                    ipf_val = float(ipf)
                    voice_ipf_by_activity[act_id] = ipf_val
                    if resolved_phoneme:
                        ph_clean = str(resolved_phoneme).strip().lower()
                        min_thresh = float(recipe_cfg.get("min_ipf_threshold", 80.0))
                        if ipf_val < 65.0:
                            failed_phonemes_set.add(ph_clean)
                        elif ipf_val >= min_thresh:
                            mastered_phonemes_set.add(ph_clean)

                raw_transcription = ev.get("raw_transcription_utterance")
                if raw_transcription and raw_transcription.strip():
                    utterances.append(raw_transcription.strip())

            elif hw in ("T-S", "T-A"):
                receptive_activity_ids.add(act_id)
                if attempt == 1 and is_correct is True:
                    receptive_first_attempt_success_ids.add(act_id)

            interactions.append(
                {
                    "activity_id": act_id,
                    "atom_id": ev.get("atom_id") or recipe_act.get("atom_id"),
                    "suggested_level": recipe_act.get("suggested_level"),
                    "template": recipe_act.get("template"),
                    "target_metric": recipe_act.get("target_metric"),
                    "is_milestone_probe": bool(recipe_act.get("is_milestone_probe", False)),
                    "target_word": recipe_cfg.get("target_word") or recipe_cfg.get("prompt_text"),
                    "target_phoneme": resolved_phoneme,
                    "hardware_used": hw,
                    "attempt": attempt,
                    "status": status or "VALID_RESPONSE",
                    "ipf_score": ev.get("ipf_score"),
                    "is_correct": is_correct,
                    "utterance": ev.get("raw_transcription_utterance"),
                    "arranged_sequence": ev.get("arranged_sequence"),
                }
            )

        voice_ipf_scores = list(voice_ipf_by_activity.values())
        receptive_events_count = len(receptive_activity_ids)
        receptive_first_attempt_successes = len(receptive_first_attempt_success_ids)

        # Calculate Averages
        ipf_avg = round(sum(voice_ipf_scores) / len(voice_ipf_scores), 2) if voice_ipf_scores else 0.0
        tra_avg = round(sum(tra_scores) / len(tra_scores), 2) if tra_scores else 0.0
        icr = (
            round((receptive_first_attempt_successes / receptive_events_count) * 100.0, 2)
            if receptive_events_count > 0
            else 0.0
        )

        # Ambient noise check (AAP / Section 2.1: noise floor above -25 dBFS triggers alert)
        is_noisy = ambient_snr > -25.0

        # A phoneme failed in any turn of the session is not marked mastered for that session
        clean_mastered = sorted(mastered_phonemes_set - failed_phonemes_set)
        clean_failed = sorted(failed_phonemes_set)

        return AggregatedTelemetryMetrics(
            session_id=session_id,
            patient_id=patient_id,
            ipf_avg=ipf_avg,
            tra_avg=tra_avg,
            icr=icr,
            minigames_triggered=minigames,
            ambient_snr_avg_dbfs=ambient_snr,
            is_noisy_environment=is_noisy,
            tutor_context_tags=tutor_tags,
            tutor_reported_milestones=milestones,
            transcription_utterances=utterances,
            total_events=total_events,
            total_voice_events=len(voice_ipf_scores),
            total_receptive_events=receptive_events_count,
            timeout_or_null_events=timeout_or_null_events,
            failed_phonemes=clean_failed,
            mastered_phonemes=clean_mastered,
            activity_interactions=interactions,
        )
