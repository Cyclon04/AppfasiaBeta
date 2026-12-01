from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from src.models.spaced_repetition import SpacedRepetitionItem
from src.repositories.base import BaseRepository


class SpacedRepetitionRepository(BaseRepository[SpacedRepetitionItem]):
    def __init__(self, session: AsyncSession):
        super().__init__(SpacedRepetitionItem, session)

    async def schedule_atom(
        self,
        patient_id: str,
        atom_id: str,
        target_phoneme: Optional[str],
        interval_stage: str,
        scheduled_for: datetime,
    ) -> SpacedRepetitionItem:
        item = SpacedRepetitionItem(
            patient_id=patient_id,
            atom_id=atom_id,
            target_phoneme=target_phoneme,
            interval_stage=interval_stage,
            scheduled_for=scheduled_for,
            status="PENDING",
        )
        self.session.add(item)
        await self.session.flush()
        return item

    async def get_due_items(
        self,
        patient_id: str,
        reference_time: Optional[datetime] = None,
        limit: int = 10,
    ) -> List[SpacedRepetitionItem]:
        ref_time = reference_time or datetime.now(timezone.utc)
        stmt = (
            select(SpacedRepetitionItem)
            .where(
                SpacedRepetitionItem.patient_id == patient_id,
                SpacedRepetitionItem.status == "PENDING",
                SpacedRepetitionItem.scheduled_for <= ref_time,
            )
            .order_by(SpacedRepetitionItem.scheduled_for.asc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_pending_items(
        self,
        patient_id: str,
    ) -> List[SpacedRepetitionItem]:
        stmt = (
            select(SpacedRepetitionItem)
            .where(
                SpacedRepetitionItem.patient_id == patient_id,
                SpacedRepetitionItem.status == "PENDING",
            )
            .order_by(SpacedRepetitionItem.scheduled_for.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update_status(self, item_id: int, status: str) -> Optional[SpacedRepetitionItem]:
        item = await self.get(item_id)
        if item:
            item.status = status
            await self.session.flush()
        return item
