from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from src.db.base import Base


class Guardian(Base):
    """
    Guardian/Tutor entity representing parents or caregivers managing patient accounts.
    """
    __tablename__ = "guardians"

    guardian_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    email: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    hashed_password: Mapped[str] = mapped_column(String(256), nullable=False)
    full_name: Mapped[str] = mapped_column(String(128), nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relationship to managed patients (SET NULL on guardian delete, preserving patient history)
    patients = relationship(
        "PatientState",
        back_populates="guardian",
        cascade="save-update, merge",
        passive_deletes=True,
    )
