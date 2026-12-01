from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field
from src.schemas.patient_state import PatientProfileResponse


class MetricsPoint(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    session_id: str
    session_date: datetime
    assigned_level: int
    session_mode: str = "REGULAR_LESSON"
    duration_sec: int = 0
    termination_reason: str = "COMPLETED_NORMALLY"
    ipf_avg: float = Field(..., description="Indice Precision Fonologica (%)")
    icr: float = Field(..., description="Indice Comprension Receptiva (%)")
    tra_avg: float = Field(..., description="Tasa Respuesta Auditiva (s)")
    lme: float = Field(..., description="Longitud Media Enunciado")
    rtl: float = Field(..., description="Riqueza Lexica")
    icg: float = Field(..., description="Indice Correccion Gramatical (%)")
    iac: float = Field(..., description="Indice Adecuacion Comunicativa (%)")
    level_change: str


class DashboardResponse(BaseModel):
    patient_profile: PatientProfileResponse
    total_sessions_completed: int
    streak_days: int
    consecutive_deficitary_count: int
    active_lag_tickets: List[str]
    pending_context_tags: List[str] = Field(default_factory=list)
    pending_milestones: List[str] = Field(default_factory=list)
    daily_dosage_limit_sec: int = 900
    daily_dosage_used_sec: int = 0
    daily_dosage_remaining_sec: int = 900
    metrics_history: List[MetricsPoint]
    latest_report_markdown: str
    clinical_alerts: List[str]
    home_recommendations: List[str]
