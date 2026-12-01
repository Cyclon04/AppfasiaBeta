from datetime import datetime
from typing import Any, Dict, Optional
from sqlalchemy import DateTime, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from src.db.base import Base


class ResourceAtom(Base):
    __tablename__ = "resources_dictionary"

    atom_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    target_phoneme: Mapped[Optional[str]] = mapped_column(String(16), nullable=True, index=True)
    suggested_level: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    semantic_category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    articulation_difficulty: Mapped[str] = mapped_column(String(16), nullable=False)
    template: Mapped[str] = mapped_column(String(64), nullable=False)
    hardware: Mapped[str] = mapped_column(String(8), nullable=False)
    target_metric: Mapped[str] = mapped_column(String(16), nullable=False)
    config: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    __table_args__ = (
        Index("ix_resources_dictionary_level_phoneme", "suggested_level", "target_phoneme"),
        Index("ix_resources_dictionary_template_hardware", "template", "hardware"),
    )
