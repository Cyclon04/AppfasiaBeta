from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from src.models.telemetry_log import TelemetryLogRecord
from src.repositories.base import BaseRepository


class TelemetryRepository(BaseRepository[TelemetryLogRecord]):
    def __init__(self, session: AsyncSession):
        super().__init__(TelemetryLogRecord, session)

    async def save_log(
        self,
        session_id: str,
        patient_id: str,
        raw_log: Dict[str, Any],
        status: str = "RECEIVED",
    ) -> TelemetryLogRecord:
        existing = await self.get(session_id)
        if isinstance(existing, TelemetryLogRecord):
            existing.raw_log = raw_log
            if existing.status not in ("PROCESSED", "PROCESSING"):
                existing.status = status
            await self.session.flush()
            return existing

        try:
            begin_nested = getattr(self.session, "begin_nested", None)
            nested = begin_nested() if callable(begin_nested) else None
            if nested is not None and hasattr(nested, "__aenter__"):
                async with nested:
                    record = TelemetryLogRecord(
                        session_id=session_id,
                        patient_id=patient_id,
                        raw_log=raw_log,
                        status=status,
                    )
                    self.session.add(record)
                    await self.session.flush()
                    return record
            else:
                record = TelemetryLogRecord(
                    session_id=session_id,
                    patient_id=patient_id,
                    raw_log=raw_log,
                    status=status,
                )
                self.session.add(record)
                await self.session.flush()
                return record
        except Exception:
            existing = await self.get(session_id)
            if isinstance(existing, TelemetryLogRecord):
                existing.raw_log = raw_log
                if existing.status not in ("PROCESSED", "PROCESSING"):
                    existing.status = status
                await self.session.flush()
                return existing
            raise

    async def get_by_session_id(self, session_id: str) -> Optional[TelemetryLogRecord]:
        return await self.get(session_id)

    async def update_status(self, session_id: str, status: str) -> Optional[TelemetryLogRecord]:
        record = await self.get(session_id)
        if record:
            record.status = status
            await self.session.flush()
        return record

    async def list_by_patient(self, patient_id: str, limit: int = 10) -> List[TelemetryLogRecord]:
        stmt = (
            select(TelemetryLogRecord)
            .where(TelemetryLogRecord.patient_id == patient_id)
            .order_by(TelemetryLogRecord.created_at.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_daily_accumulated_seconds(
        self,
        patient_id: str,
        reference_date: Optional[date] = None,
    ) -> int:
        target_day = reference_date or datetime.now(timezone.utc).date()
        records = await self.list_by_patient(patient_id=patient_id, limit=50)
        total_sec = 0
        for rec in records:
            if not isinstance(rec, TelemetryLogRecord):
                continue
            raw = rec.raw_log or {}
            start_ts = raw.get("start_time_unix")
            end_ts = raw.get("end_time_unix")
            rec_day: Optional[date] = None
            if isinstance(end_ts, (int, float)) and end_ts > 0:
                rec_day = datetime.fromtimestamp(end_ts, tz=timezone.utc).date()
            elif rec.created_at is not None:
                rec_day = rec.created_at.date()

            if rec_day == target_day and isinstance(start_ts, (int, float)) and isinstance(end_ts, (int, float)):
                duration = max(0, int(end_ts - start_ts))
                # Cap individual session contribution to 1800s sanity ceiling
                total_sec += min(duration, 1800)
        return total_sec
