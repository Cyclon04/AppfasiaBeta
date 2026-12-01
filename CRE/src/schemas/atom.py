from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class ResourceAtomResponse(BaseModel):
    atom_id: str
    target_phoneme: Optional[str] = None
    suggested_level: int
    semantic_category: str
    articulation_difficulty: str
    template: str
    hardware: str
    target_metric: str
    config: Dict[str, Any]
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class AtomListResponse(BaseModel):
    total: int
    items: List[ResourceAtomResponse]
