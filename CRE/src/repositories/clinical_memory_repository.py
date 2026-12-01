import inspect
import math
from typing import List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from src.models.clinical_memory import PatientClinicalMemory
from src.repositories.base import BaseRepository


def _cosine_distance(vec_a: List[float], vec_b: List[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 1.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 1.0
    similarity = max(-1.0, min(1.0, dot / (norm_a * norm_b)))
    return round(1.0 - similarity, 6)


class ClinicalMemoryRepository(BaseRepository[PatientClinicalMemory]):
    def __init__(self, session: AsyncSession):
        super().__init__(PatientClinicalMemory, session)

    async def add_memory(
        self,
        patient_id: str,
        session_id: str,
        rag_summary: str,
        embedding: Optional[List[float]] = None,
    ) -> PatientClinicalMemory:
        memory = PatientClinicalMemory(
            patient_id=patient_id,
            session_id=session_id,
            rag_summary=rag_summary,
            embedding=embedding,
        )
        self.session.add(memory)
        await self.session.flush()
        return memory

    async def upsert_memory(
        self,
        patient_id: str,
        session_id: str,
        rag_summary: str,
        embedding: Optional[List[float]] = None,
    ) -> PatientClinicalMemory:
        stmt = select(PatientClinicalMemory).where(
            PatientClinicalMemory.patient_id == patient_id,
            PatientClinicalMemory.session_id == session_id,
        )
        result = await self.session.execute(stmt)
        scalars_obj = result.scalars() if result is not None else None
        if inspect.isawaitable(scalars_obj):
            scalars_obj = await scalars_obj
        existing = scalars_obj.first() if scalars_obj is not None else None
        if inspect.isawaitable(existing):
            existing = await existing
        if isinstance(existing, PatientClinicalMemory):
            existing.rag_summary = rag_summary
            existing.embedding = embedding
            await self.session.flush()
            return existing
        return await self.add_memory(
            patient_id=patient_id,
            session_id=session_id,
            rag_summary=rag_summary,
            embedding=embedding,
        )

    async def search_similar_memories(
        self,
        patient_id: str,
        query_embedding: List[float],
        limit: int = 3,
    ) -> List[Tuple[PatientClinicalMemory, float]]:
        """
        Retrieves the top-k most clinically relevant historical sessions for the patient
        using cosine distance on pgvector (with automatic Python cosine fallback on SQLite).
        """
        try:
            distance_expr = PatientClinicalMemory.embedding.cosine_distance(query_embedding)
            stmt = (
                select(PatientClinicalMemory, distance_expr.label("distance"))
                .where(
                    PatientClinicalMemory.patient_id == patient_id,
                    PatientClinicalMemory.embedding.is_not(None),
                )
                .order_by(distance_expr.asc())
                .limit(limit)
            )
            result = await self.session.execute(stmt)
            return [(row[0], float(row[1])) for row in result.all()]
        except Exception:
            recent = await self.get_recent_memories(patient_id=patient_id, limit=50)
            scored: List[Tuple[PatientClinicalMemory, float]] = []
            for mem in recent:
                if not isinstance(mem, PatientClinicalMemory) or mem.embedding is None:
                    continue
                dist = _cosine_distance(list(mem.embedding), query_embedding)
                scored.append((mem, dist))
            scored.sort(key=lambda pair: pair[1])
            return scored[:limit]

    async def get_recent_memories(
        self,
        patient_id: str,
        limit: int = 5,
    ) -> List[PatientClinicalMemory]:
        stmt = (
            select(PatientClinicalMemory)
            .where(PatientClinicalMemory.patient_id == patient_id)
            .order_by(PatientClinicalMemory.created_at.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
