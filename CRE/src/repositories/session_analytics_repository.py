from datetime import date, datetime, timedelta, timezone
from typing import List, Optional
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from src.models.session_summary import SessionAnalyticsHistory
from src.repositories.base import BaseRepository


class SessionAnalyticsRepository(BaseRepository[SessionAnalyticsHistory]):
    def __init__(self, session: AsyncSession):
        super().__init__(SessionAnalyticsHistory, session)

    async def record_session(
        self,
        session_id: str,
        patient_id: str,
        assigned_level: int,
        ipf_avg: float,
        icr: float,
        tra_avg: float,
        lme: float,
        rtl: float,
        icg: float,
        iac: float,
        level_change: str,
        session_date: Optional[datetime] = None,
        session_mode: str = "REGULAR_LESSON",
        duration_sec: int = 0,
        termination_reason: str = "COMPLETED_NORMALLY",
    ) -> SessionAnalyticsHistory:
        # Check if already recorded
        stmt = select(SessionAnalyticsHistory).where(SessionAnalyticsHistory.session_id == session_id)
        result = await self.session.execute(stmt)
        existing = result.scalars().first()
        if existing:
            return existing

        record = SessionAnalyticsHistory(
            session_id=session_id,
            patient_id=patient_id,
            session_date=session_date or datetime.now(timezone.utc),
            assigned_level=assigned_level,
            session_mode=session_mode,
            duration_sec=max(0, int(duration_sec or 0)),
            termination_reason=termination_reason,
            ipf_avg=round(float(ipf_avg), 2),
            icr=round(float(icr), 2),
            tra_avg=round(float(tra_avg), 2),
            lme=round(float(lme), 2),
            rtl=round(float(rtl), 3),
            icg=round(float(icg), 2),
            iac=round(float(iac), 2),
            level_change=level_change,
        )
        self.session.add(record)
        await self.session.flush()
        return record

    async def get_patient_history(
        self,
        patient_id: str,
        limit: int = 30,
    ) -> List[SessionAnalyticsHistory]:
        stmt = (
            select(SessionAnalyticsHistory)
            .where(SessionAnalyticsHistory.patient_id == patient_id)
            .order_by(
                SessionAnalyticsHistory.session_date.desc(),
                SessionAnalyticsHistory.id.desc(),
            )
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        rows = list(result.scalars().all())
        rows.reverse()
        return rows

    async def count_patient_sessions(self, patient_id: str) -> int:
        stmt = select(func.count(SessionAnalyticsHistory.id)).where(
            SessionAnalyticsHistory.patient_id == patient_id
        )
        result = await self.session.execute(stmt)
        count_val = result.scalar_one_or_none()
        return int(count_val) if isinstance(count_val, int) else 0

    async def calculate_streak_days(
        self,
        patient_id: str,
        reference_date: Optional[date] = None,
    ) -> int:
        stmt = (
            select(SessionAnalyticsHistory.session_date)
            .where(SessionAnalyticsHistory.patient_id == patient_id)
            .order_by(SessionAnalyticsHistory.session_date.desc())
        )
        result = await self.session.execute(stmt)
        raw_dates = result.scalars().all()
        distinct_days = sorted(
            {
                dt.date() if isinstance(dt, datetime) else dt
                for dt in raw_dates
                if isinstance(dt, (datetime, date))
            },
            reverse=True,
        )
        if not distinct_days:
            return 0

        today = reference_date or datetime.now(timezone.utc).date()
        # Active streak holds if most recent session was today or yesterday
        if (today - distinct_days[0]).days > 1:
            return 0

        streak = 1
        for idx in range(1, len(distinct_days)):
            if (distinct_days[idx - 1] - distinct_days[idx]) == timedelta(days=1):
                streak += 1
            else:
                break
        return streak
