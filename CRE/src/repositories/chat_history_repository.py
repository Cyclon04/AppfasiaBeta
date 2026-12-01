from typing import List
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from src.models.guardian_chat_message import GuardianChatMessage
from src.repositories.base import BaseRepository


class ChatHistoryRepository(BaseRepository[GuardianChatMessage]):
    def __init__(self, session: AsyncSession):
        super().__init__(GuardianChatMessage, session)

    async def list_messages(self, patient_id: str, limit: int = 50) -> List[GuardianChatMessage]:
        stmt = (
            select(GuardianChatMessage)
            .where(GuardianChatMessage.patient_id == patient_id)
            .order_by(GuardianChatMessage.id.asc())
            .limit(limit)
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def append_message(
        self,
        patient_id: str,
        guardian_id: str,
        role: str,
        text: str,
        source: str = "gemini",
        red_flag_detected: bool = False,
    ) -> GuardianChatMessage:
        msg = GuardianChatMessage(
            patient_id=patient_id,
            guardian_id=guardian_id,
            role=role,
            text=text,
            source=source,
            red_flag_detected=red_flag_detected,
        )
        self.session.add(msg)
        await self.session.flush()
        return msg

    async def clear_history(self, patient_id: str) -> None:
        stmt = delete(GuardianChatMessage).where(GuardianChatMessage.patient_id == patient_id)
        await self.session.execute(stmt)
        await self.session.flush()
