import uuid
from typing import List, Optional
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from src.models.guardian_notification import GuardianNotification
from src.repositories.base import BaseRepository


class NotificationRepository(BaseRepository[GuardianNotification]):
    def __init__(self, session: AsyncSession):
        super().__init__(GuardianNotification, session)

    async def create_notification(
        self,
        patient_id: str,
        guardian_id: str,
        category: str,
        title: str,
        message: str,
    ) -> GuardianNotification:
        notif = GuardianNotification(
            notification_id=f"NTF_{uuid.uuid4().hex[:12].upper()}",
            patient_id=patient_id,
            guardian_id=guardian_id,
            category=category,
            title=title,
            message=message,
            is_read=False,
        )
        self.session.add(notif)
        await self.session.flush()
        return notif

    async def list_for_patient(self, patient_id: str, limit: int = 30) -> List[GuardianNotification]:
        stmt = (
            select(GuardianNotification)
            .where(GuardianNotification.patient_id == patient_id)
            .order_by(GuardianNotification.created_at.desc(), GuardianNotification.id.desc())
            .limit(limit)
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def unread_count(self, patient_id: str) -> int:
        stmt = select(func.count(GuardianNotification.id)).where(
            GuardianNotification.patient_id == patient_id,
            GuardianNotification.is_read.is_(False),
        )
        res = await self.session.execute(stmt)
        return int(res.scalar() or 0)

    async def mark_read(self, notification_id: str, patient_id: str) -> Optional[GuardianNotification]:
        stmt = select(GuardianNotification).where(
            GuardianNotification.notification_id == notification_id,
            GuardianNotification.patient_id == patient_id,
        )
        res = await self.session.execute(stmt)
        notif = res.scalars().first()
        if notif:
            notif.is_read = True
            await self.session.flush()
        return notif

    async def mark_all_read(self, patient_id: str) -> None:
        stmt = (
            update(GuardianNotification)
            .where(
                GuardianNotification.patient_id == patient_id,
                GuardianNotification.is_read.is_(False),
            )
            .values(is_read=True)
        )
        await self.session.execute(stmt)
        await self.session.flush()
