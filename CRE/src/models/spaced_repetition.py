from datetime import datetime
from typing import Optional
from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from src.db.base import Base


class SpacedRepetitionItem(Base):
    __tablename__ = "spaced_repetition_queue"

    item_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    patient_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("patients_state.patient_id", ondelete="CASCADE"),
        nullable=False,
    )
    atom_id: Mapped[str] = mapped_column(String(64), nullable=False)
    target_phoneme: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    interval_stage: Mapped[str] = mapped_column(String(16), nullable=False)  # '24H', '72H', '7D', '21D'
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")  # 'PENDING', 'COMPLETED', 'RESET'
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    patient = relationship("PatientState", back_populates="spaced_repetition_items")

    __table_args__ = (
        Index("ix_srs_patient_schedule_status", "patient_id", "scheduled_for", "status"),
    )
