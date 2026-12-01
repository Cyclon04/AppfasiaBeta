from typing import Any, Dict, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from src.models.session_recipe import SessionRecipeRecord
from src.repositories.base import BaseRepository


class SessionRecipeRepository(BaseRepository[SessionRecipeRecord]):
    def __init__(self, session: AsyncSession):
        super().__init__(SessionRecipeRecord, session)

    async def save_recipe(
        self,
        session_id: str,
        patient_id: str,
        mode: str,
        recipe: Dict[str, Any],
    ) -> SessionRecipeRecord:
        existing = await self.get(session_id)
        if isinstance(existing, SessionRecipeRecord):
            existing.patient_id = patient_id
            existing.mode = mode
            existing.recipe = recipe
            await self.session.flush()
            return existing

        record = SessionRecipeRecord(
            session_id=session_id,
            patient_id=patient_id,
            mode=mode,
            recipe=recipe,
        )
        self.session.add(record)
        await self.session.flush()
        return record

    async def get_by_session_id(self, session_id: str) -> Optional[SessionRecipeRecord]:
        return await self.get(session_id)

    async def get_latest_by_patient(self, patient_id: str) -> Optional[SessionRecipeRecord]:
        stmt = (
            select(SessionRecipeRecord)
            .where(SessionRecipeRecord.patient_id == patient_id)
            .order_by(SessionRecipeRecord.created_at.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_latest_regular_by_patient(self, patient_id: str) -> Optional[SessionRecipeRecord]:
        stmt = (
            select(SessionRecipeRecord)
            .where(
                SessionRecipeRecord.patient_id == patient_id,
                SessionRecipeRecord.mode == "REGULAR_LESSON",
            )
            .order_by(SessionRecipeRecord.created_at.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()
