from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from src.db.session import get_db
from src.repositories.dictionary_repository import DictionaryRepository
from src.schemas.atom import AtomListResponse, ResourceAtomResponse

router = APIRouter(prefix="/dictionary", tags=["Dictionary"])


@router.get(
    "/atoms",
    response_model=AtomListResponse,
    summary="List and filter fonoaudiological atoms from Master Dictionary",
    description="Allows administrative and clinical filtering of stimuli atoms by level, phoneme, category and hardware.",
)
async def list_atoms(
    suggested_level: Optional[int] = Query(default=None, ge=1, le=5),
    target_phoneme: Optional[str] = Query(default=None),
    semantic_category: Optional[str] = Query(default=None),
    template: Optional[str] = Query(default=None),
    hardware: Optional[str] = Query(default=None),
    target_metric: Optional[str] = Query(default=None),
    exclude_minigames: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> AtomListResponse:
    repo = DictionaryRepository(db)
    items = await repo.list_atoms(
        suggested_level=suggested_level,
        target_phoneme=target_phoneme,
        semantic_category=semantic_category,
        template=template,
        hardware=hardware,
        target_metric=target_metric,
        exclude_minigames=exclude_minigames,
        limit=limit,
        offset=offset,
    )
    total = await repo.count_atoms(
        suggested_level=suggested_level,
        target_phoneme=target_phoneme,
        semantic_category=semantic_category,
        template=template,
        hardware=hardware,
        target_metric=target_metric,
        exclude_minigames=exclude_minigames,
    )
    return AtomListResponse(
        total=total,
        items=[ResourceAtomResponse.model_validate(item) for item in items],
    )


@router.get(
    "/atoms/{atom_id}",
    response_model=ResourceAtomResponse,
    summary="Get single fonoaudiological atom by atom_id",
)
async def get_atom(
    atom_id: str,
    db: AsyncSession = Depends(get_db),
) -> ResourceAtomResponse:
    repo = DictionaryRepository(db)
    atom = await repo.get_by_id(atom_id)
    if not atom:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Atom {atom_id} not found in master dictionary",
        )
    return ResourceAtomResponse.model_validate(atom)
