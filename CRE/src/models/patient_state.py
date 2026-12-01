from datetime import date, datetime, timezone
from typing import Any, List, Optional
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from src.db.base import Base


class PatientState(Base):
    __tablename__ = "patients_state"

    patient_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    first_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    last_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    birth_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    diagnosis_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    guardian_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        ForeignKey("guardians.guardian_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    avatar_id: Mapped[str] = mapped_column(String(32), nullable=False, default="avatar_explorer")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    diagnostic_completed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )

    # Clinical longitudinal state
    current_level: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    consecutive_deficitary_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_evaluation_date: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    active_lag_tickets: Mapped[List[Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default="[]",
    )
    pending_context_tags: Mapped[List[Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default="[]",
    )
    pending_milestones: Mapped[List[Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default="[]",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relationships
    guardian = relationship("Guardian", back_populates="patients")
    spaced_repetition_items = relationship(
        "SpacedRepetitionItem",
        back_populates="patient",
        cascade="all, delete-orphan",
    )
    clinical_memories = relationship(
        "PatientClinicalMemory",
        back_populates="patient",
        cascade="all, delete-orphan",
    )
    analytics_history = relationship(
        "SessionAnalyticsHistory",
        back_populates="patient",
        cascade="all, delete-orphan",
    )
