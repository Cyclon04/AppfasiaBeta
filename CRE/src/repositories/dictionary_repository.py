from typing import List, Optional
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from src.models.atom import ResourceAtom
from src.repositories.base import BaseRepository


MINIGAME_TEMPLATES = (
    "Rescate_del_Avatar",
    "Cazador_Burbujas_Foneticas",
    "Memorama_Auditivo",
)


class DictionaryRepository(BaseRepository[ResourceAtom]):
    def __init__(self, session: AsyncSession):
        super().__init__(ResourceAtom, session)

    async def get_by_id(self, atom_id: str) -> Optional[ResourceAtom]:
        return await self.get(atom_id)

    async def list_atoms(
        self,
        suggested_level: Optional[int] = None,
        max_suggested_level: Optional[int] = None,
        target_phoneme: Optional[str] = None,
        semantic_category: Optional[str] = None,
        template: Optional[str] = None,
        hardware: Optional[str] = None,
        target_metric: Optional[str] = None,
        exclude_minigames: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> List[ResourceAtom]:
        stmt = select(ResourceAtom)

        if suggested_level is not None:
            stmt = stmt.where(ResourceAtom.suggested_level == suggested_level)
        if max_suggested_level is not None:
            stmt = stmt.where(ResourceAtom.suggested_level <= max_suggested_level)
        if target_phoneme is not None:
            stmt = stmt.where(ResourceAtom.target_phoneme == target_phoneme)
        if semantic_category is not None:
            stmt = stmt.where(ResourceAtom.semantic_category == semantic_category)
        if template is not None:
            stmt = stmt.where(ResourceAtom.template == template)
        if hardware is not None:
            stmt = stmt.where(ResourceAtom.hardware == hardware)
        if target_metric is not None:
            stmt = stmt.where(ResourceAtom.target_metric == target_metric)
        if exclude_minigames:
            stmt = stmt.where(
                ResourceAtom.template.notin_(MINIGAME_TEMPLATES),
                ~ResourceAtom.atom_id.startswith("ATOM_MINI"),
            )

        stmt = stmt.order_by(ResourceAtom.suggested_level, ResourceAtom.atom_id).limit(limit).offset(offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_atoms(
        self,
        suggested_level: Optional[int] = None,
        target_phoneme: Optional[str] = None,
        semantic_category: Optional[str] = None,
        template: Optional[str] = None,
        hardware: Optional[str] = None,
        target_metric: Optional[str] = None,
        exclude_minigames: bool = False,
    ) -> int:
        stmt = select(func.count(ResourceAtom.atom_id))
        if suggested_level is not None:
            stmt = stmt.where(ResourceAtom.suggested_level == suggested_level)
        if target_phoneme is not None:
            stmt = stmt.where(ResourceAtom.target_phoneme == target_phoneme)
        if semantic_category is not None:
            stmt = stmt.where(ResourceAtom.semantic_category == semantic_category)
        if template is not None:
            stmt = stmt.where(ResourceAtom.template == template)
        if hardware is not None:
            stmt = stmt.where(ResourceAtom.hardware == hardware)
        if target_metric is not None:
            stmt = stmt.where(ResourceAtom.target_metric == target_metric)
        if exclude_minigames:
            stmt = stmt.where(
                ResourceAtom.template.notin_(MINIGAME_TEMPLATES),
                ~ResourceAtom.atom_id.startswith("ATOM_MINI"),
            )

        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def bulk_create(self, atoms: List[ResourceAtom]) -> List[ResourceAtom]:
        self.session.add_all(atoms)
        await self.session.flush()
        return atoms
