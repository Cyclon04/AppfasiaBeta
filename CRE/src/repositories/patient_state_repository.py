from datetime import date, datetime, timezone
from typing import Any, List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from src.models.patient_state import PatientState
from src.repositories.base import BaseRepository


class PatientStateRepository(BaseRepository[PatientState]):
    def __init__(self, session: AsyncSession):
        super().__init__(PatientState, session)

    async def get_by_id(self, patient_id: str) -> Optional[PatientState]:
        return await self.get(patient_id)

    async def list_by_guardian(self, guardian_id: str) -> List[PatientState]:
        stmt = (
            select(PatientState)
            .where(PatientState.guardian_id == guardian_id)
            .where(PatientState.is_active.is_(True))
            .order_by(PatientState.updated_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_patient(
        self,
        patient_id: str,
        first_name: str,
        last_name: str,
        guardian_id: str,
        birth_date: Optional[date] = None,
        diagnosis_notes: Optional[str] = None,
        current_level: int = 1,
        avatar_id: str = "avatar_explorer",
    ) -> PatientState:
        new_patient = PatientState(
            patient_id=patient_id,
            first_name=first_name,
            last_name=last_name,
            guardian_id=guardian_id,
            birth_date=birth_date,
            diagnosis_notes=diagnosis_notes,
            current_level=current_level,
            avatar_id=avatar_id,
            consecutive_deficitary_count=0,
            active_lag_tickets=[],
            pending_context_tags=[],
            pending_milestones=[],
            is_active=True,
        )
        self.session.add(new_patient)
        await self.session.flush()
        await self.session.refresh(new_patient)
        return new_patient

    async def update_patient(
        self,
        patient_id: str,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        birth_date: Optional[date] = None,
        diagnosis_notes: Optional[str] = None,
        avatar_id: Optional[str] = None,
        is_active: Optional[bool] = None,
        clear_birth_date: bool = False,
        clear_diagnosis_notes: bool = False,
    ) -> Optional[PatientState]:
        patient = await self.get(patient_id)
        if not patient:
            return None

        if first_name is not None:
            patient.first_name = first_name
        if last_name is not None:
            patient.last_name = last_name
        if clear_birth_date:
            patient.birth_date = None
        elif birth_date is not None:
            patient.birth_date = birth_date
        if clear_diagnosis_notes:
            patient.diagnosis_notes = None
        elif diagnosis_notes is not None:
            patient.diagnosis_notes = diagnosis_notes
        if avatar_id is not None:
            patient.avatar_id = avatar_id
        if is_active is not None:
            patient.is_active = is_active

        patient.updated_at = datetime.now(timezone.utc)
        await self.session.flush()
        await self.session.refresh(patient)
        return patient

    async def create_or_init(
        self,
        patient_id: str,
        current_level: int = 1,
        guardian_id: Optional[str] = None,
    ) -> PatientState:
        existing = await self.get(patient_id)
        if existing:
            return existing

        new_state = PatientState(
            patient_id=patient_id,
            guardian_id=guardian_id,
            current_level=current_level,
            consecutive_deficitary_count=0,
            active_lag_tickets=[],
            pending_context_tags=[],
            pending_milestones=[],
            is_active=True,
        )
        self.session.add(new_state)
        await self.session.flush()
        return new_state

    async def update_clinical_state(
        self,
        patient_id: str,
        new_level: int,
        consecutive_deficitary_count: int,
        active_lag_tickets: Optional[List[Any]] = None,
        evaluation_date: Optional[datetime] = None,
    ) -> Optional[PatientState]:
        state = await self.get(patient_id)
        if not state:
            return None

        state.current_level = new_level
        state.consecutive_deficitary_count = consecutive_deficitary_count
        if active_lag_tickets is not None:
            state.active_lag_tickets = active_lag_tickets
        state.last_evaluation_date = evaluation_date or datetime.now(timezone.utc)

        await self.session.flush()
        return state

    async def append_pending_context(
        self,
        patient_id: str,
        tags: Optional[List[str]] = None,
        milestones: Optional[List[str]] = None,
    ) -> Optional[PatientState]:
        state = await self.get(patient_id)
        if not isinstance(state, PatientState):
            return None

        existing_tags = list(state.pending_context_tags or [])
        for tag in tags or []:
            cleaned = tag.strip().upper()
            if cleaned and cleaned not in existing_tags:
                existing_tags.append(cleaned)
        state.pending_context_tags = existing_tags

        existing_milestones = list(state.pending_milestones or [])
        for ms in milestones or []:
            cleaned_ms = ms.strip()
            if cleaned_ms and cleaned_ms not in existing_milestones:
                existing_milestones.append(cleaned_ms)
        state.pending_milestones = existing_milestones

        state.updated_at = datetime.now(timezone.utc)
        await self.session.flush()
        return state

    async def clear_pending_context(
        self,
        patient_id: str,
        clear_tags: bool = True,
        clear_milestones: bool = True,
    ) -> Optional[PatientState]:
        state = await self.get(patient_id)
        if not isinstance(state, PatientState):
            return None
        if clear_tags:
            state.pending_context_tags = []
        if clear_milestones:
            state.pending_milestones = []
        state.updated_at = datetime.now(timezone.utc)
        await self.session.flush()
        return state
