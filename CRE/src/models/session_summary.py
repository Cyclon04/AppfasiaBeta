from datetime import datetime, timezone
from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from src.db.base import Base


class SessionAnalyticsHistory(Base):
    """
    Compact longitudinal time-series metrics table for instant dashboard rendering.
    Stores the aggregated 7 clinical metrics for each completed session.
    """
    __tablename__ = "session_analytics_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    patient_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("patients_state.patient_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    session_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )
    assigned_level: Mapped[int] = mapped_column(Integer, nullable=False)
    session_mode: Mapped[str] = mapped_column(
        String(32), default="REGULAR_LESSON", server_default="REGULAR_LESSON", nullable=False
    )
    duration_sec: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    termination_reason: Mapped[str] = mapped_column(
        String(64), default="COMPLETED_NORMALLY", server_default="COMPLETED_NORMALLY", nullable=False
    )

    # The 7 clinical metrics
    ipf_avg: Mapped[float] = mapped_column(Float, nullable=False)  # Indice Precision Fonologica (%)
    icr: Mapped[float] = mapped_column(Float, nullable=False)      # Indice Comprension Receptiva (%)
    tra_avg: Mapped[float] = mapped_column(Float, nullable=False)  # Tasa Respuesta Auditiva (s)
    lme: Mapped[float] = mapped_column(Float, nullable=False)      # Longitud Media Enunciado
    rtl: Mapped[float] = mapped_column(Float, nullable=False)      # Riqueza / Diversidad Lexica
    icg: Mapped[float] = mapped_column(Float, nullable=False)      # Indice Correccion Gramatical (%)
    iac: Mapped[float] = mapped_column(Float, nullable=False)      # Indice Adecuacion Comunicativa (%)

    level_change: Mapped[str] = mapped_column(String(16), nullable=False)  # MAINTAIN, PROMOTE, DEMOTE

    # Relationship
    patient = relationship("PatientState", back_populates="analytics_history")
