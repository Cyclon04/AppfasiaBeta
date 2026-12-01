from datetime import datetime, timedelta, timezone
import logging
from typing import Any, Dict, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from src.models.spaced_repetition import SpacedRepetitionItem
from src.repositories.spaced_repetition_repository import SpacedRepetitionRepository

logger = logging.getLogger("spaced_repetition_service")

NON_VALID_STATUSES = {"TIMEOUT", "NULL_ATTEMPT", "NOISY_ENVIRONMENT"}


class SpacedRepetitionService:
    STAGE_PROGRESSION = {
        "24H": ("72H", timedelta(hours=72)),
        "72H": ("7D", timedelta(days=7)),
        "7D": ("21D", timedelta(days=21)),
        "21D": ("COMPLETED", None),
    }

    def __init__(self, session: AsyncSession):
        self.session = session
        self.repo = SpacedRepetitionRepository(session)

    async def update_spaced_repetition(
        self,
        patient_id: str,
        events: List[Dict[str, Any]],
        base_time: datetime,
        recipe_activities: Optional[List[Dict[str, Any]]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Updates the Spaced Repetition Queue following the Leitner schedule (24H -> 72H -> 7D -> 21D)
        for mastered vocal atoms (IPF >= 80%, TRA <= 4s), resetting to 24H if IPF < 60%.
        Resolves canonical dictionary atom_id and target_phoneme from the compiled session recipe,
        and ignores timeouts / null attempts / minigame turns.
        """
        updates: List[Dict[str, Any]] = []

        recipe_map: Dict[str, Dict[str, Any]] = {}
        for act in recipe_activities or []:
            act_id = act.get("activity_id")
            if act_id:
                recipe_map[act_id] = act

        due_items = await self.repo.get_due_items(patient_id=patient_id, reference_time=base_time, limit=50)
        due_list: List[SpacedRepetitionItem] = [
            it for it in (due_items or []) if isinstance(it, SpacedRepetitionItem)
        ]
        due_atom_ids = {it.atom_id for it in due_list if it.atom_id}
        due_by_atom: Dict[str, SpacedRepetitionItem] = {
            it.atom_id: it for it in due_list if it.atom_id
        }

        # Inspect future-scheduled PENDING items only to avoid duplicate rows and catch regressions
        pending_by_atom: Dict[str, SpacedRepetitionItem] = dict(due_by_atom)
        try:
            all_pending = await self.repo.get_pending_items(patient_id=patient_id)
            if isinstance(all_pending, list):
                for it in all_pending:
                    if isinstance(it, SpacedRepetitionItem) and it.atom_id and it.atom_id not in pending_by_atom:
                        pending_by_atom[it.atom_id] = it
        except Exception:
            pass

        processed_atoms: set[str] = set()

        for ev in events:
            if ev.get("is_minigame") is True:
                continue
            hw = ev.get("hardware_used")
            if hw != "V-M":
                continue

            status = ev.get("status")
            if isinstance(status, str) and status.upper() in NON_VALID_STATUSES:
                continue

            raw_ipf = ev.get("ipf_score")
            if raw_ipf is None:
                continue

            ipf = float(raw_ipf)
            tra = float(ev.get("tra_sec", 0.0) or 0.0)

            act_id = ev.get("activity_id", "ATOM_VM")
            recipe_act = recipe_map.get(act_id, {})
            recipe_cfg = recipe_act.get("config") or {}

            atom_id = (
                ev.get("atom_id")
                or recipe_act.get("atom_id")
                or act_id
            )
            if atom_id in processed_atoms:
                continue

            phoneme = (
                ev.get("target_phoneme")
                or recipe_cfg.get("target_phoneme")
                or (ev.get("expected_phonemes") or ["p"])[0]
            )

            due_item = due_by_atom.get(atom_id)
            pending_item = pending_by_atom.get(atom_id)

            # Case 1: Item mastered (IPF >= 80% and TRA <= 4.0s)
            if ipf >= 80.0 and tra <= 4.0:
                if due_item and atom_id in due_atom_ids:
                    processed_atoms.add(atom_id)
                    current_stage = due_item.interval_stage
                    next_stage, delta = self.STAGE_PROGRESSION.get(current_stage, ("COMPLETED", None))

                    await self.repo.update_status(due_item.item_id, "COMPLETED")
                    due_by_atom.pop(atom_id, None)
                    pending_by_atom.pop(atom_id, None)

                    if next_stage != "COMPLETED" and delta is not None:
                        new_scheduled = base_time + delta
                        new_item = await self.repo.schedule_atom(
                            patient_id=patient_id,
                            atom_id=due_item.atom_id,
                            target_phoneme=phoneme,
                            interval_stage=next_stage,
                            scheduled_for=new_scheduled,
                        )
                        if isinstance(new_item, SpacedRepetitionItem):
                            pending_by_atom[new_item.atom_id] = new_item
                        updates.append(
                            {
                                "action": "PROMOTED",
                                "atom_id": due_item.atom_id,
                                "phoneme": phoneme,
                                "new_stage": next_stage,
                            }
                        )
                    else:
                        updates.append(
                            {
                                "action": "MASTERED_ALL_STAGES",
                                "atom_id": due_item.atom_id,
                                "phoneme": phoneme,
                            }
                        )
                elif not pending_item:
                    processed_atoms.add(atom_id)
                    scheduled_24h = base_time + timedelta(hours=24)
                    new_item = await self.repo.schedule_atom(
                        patient_id=patient_id,
                        atom_id=atom_id,
                        target_phoneme=phoneme,
                        interval_stage="24H",
                        scheduled_for=scheduled_24h,
                    )
                    if isinstance(new_item, SpacedRepetitionItem):
                        pending_by_atom[atom_id] = new_item
                    updates.append({"action": "ENQUEUED_24H", "atom_id": atom_id, "phoneme": phoneme})

            # Case 2: Regression (IPF < 60%) on an active review item
            elif ipf < 60.0 and pending_item:
                processed_atoms.add(atom_id)
                await self.repo.update_status(pending_item.item_id, "RESET")
                rescheduled = base_time + timedelta(hours=24)
                reset_item = await self.repo.schedule_atom(
                    patient_id=patient_id,
                    atom_id=pending_item.atom_id,
                    target_phoneme=phoneme,
                    interval_stage="24H",
                    scheduled_for=rescheduled,
                )
                if isinstance(reset_item, SpacedRepetitionItem):
                    pending_by_atom[pending_item.atom_id] = reset_item
                updates.append(
                    {
                        "action": "RESET_TO_24H",
                        "atom_id": pending_item.atom_id,
                        "phoneme": phoneme,
                    }
                )

        return updates
