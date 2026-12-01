from datetime import date, datetime
from typing import Any, List, Optional
from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator


def _validate_pediatric_birth_date(value: Optional[date]) -> Optional[date]:
    if value is None:
        return None
    today = date.today()
    if value > today:
        raise ValueError("birth_date cannot be in the future")
    if (today - value).days > int(18 * 365.25):
        raise ValueError("birth_date exceeds pediatric age range (0-18 years)")
    return value


class PatientInitRequest(BaseModel):
    patient_id: str = Field(..., description="Unique patient identifier, e.g. PAT_001")
    initial_level: int = Field(default=1, ge=1, le=5, description="Initial fonoaudiological level")


class PatientCreateRequest(BaseModel):
    first_name: str = Field(..., min_length=1, max_length=64, description="Child's first name")
    last_name: str = Field(..., min_length=1, max_length=64, description="Child's last name")
    birth_date: Optional[date] = Field(default=None, description="Birth date for age-based calibration")
    diagnosis_notes: Optional[str] = Field(default=None, description="Previous clinical diagnosis or notes")
    initial_level: int = Field(default=1, ge=1, le=5, description="Initial starting level (1 to 5)")
    avatar_id: str = Field(default="avatar_explorer", description="Selected avatar theme identifier")

    @field_validator("birth_date")
    @classmethod
    def validate_birth_date(cls, value: Optional[date]) -> Optional[date]:
        return _validate_pediatric_birth_date(value)


class PatientUpdateRequest(BaseModel):
    first_name: Optional[str] = Field(default=None, max_length=64)
    last_name: Optional[str] = Field(default=None, max_length=64)
    birth_date: Optional[date] = None
    diagnosis_notes: Optional[str] = None
    avatar_id: Optional[str] = None
    is_active: Optional[bool] = None

    @field_validator("birth_date")
    @classmethod
    def validate_birth_date(cls, value: Optional[date]) -> Optional[date]:
        return _validate_pediatric_birth_date(value)


class TutorContextNoteRequest(BaseModel):
    tags: List[str] = Field(
        default_factory=list,
        description="Clinical context tags (e.g. ['CANSANCIO', 'FIEBRE_LEVE', 'DORMIO_BIEN'])",
    )
    milestones: List[str] = Field(
        default_factory=list,
        description="Parent-reported milestones to probe in next session (e.g. ['Dijo perro claro', 'Armo frases de 3 palabras'])",
    )
    note: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Optional textual note explaining the child's daily condition",
    )


class PatientStateResponse(BaseModel):
    patient_id: str
    current_level: int
    consecutive_deficitary_count: int
    last_evaluation_date: Optional[datetime] = None
    active_lag_tickets: List[Any] = Field(default_factory=list)
    pending_context_tags: List[Any] = Field(default_factory=list)
    pending_milestones: List[Any] = Field(default_factory=list)
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)

    @field_validator("active_lag_tickets", "pending_context_tags", "pending_milestones", mode="before")
    @classmethod
    def coerce_null_lists(cls, value: Any) -> List[Any]:
        if value is None:
            return []
        return list(value)


class PatientProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    patient_id: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    birth_date: Optional[date] = None
    diagnosis_notes: Optional[str] = None
    guardian_id: Optional[str] = None
    avatar_id: str = "avatar_explorer"
    is_active: bool = True
    diagnostic_completed: bool = False
    current_level: int = 1
    consecutive_deficitary_count: int = 0
    last_evaluation_date: Optional[datetime] = None
    active_lag_tickets: List[Any] = Field(default_factory=list)
    pending_context_tags: List[Any] = Field(default_factory=list)
    pending_milestones: List[Any] = Field(default_factory=list)
    updated_at: Optional[datetime] = None

    @field_validator("active_lag_tickets", "pending_context_tags", "pending_milestones", mode="before")
    @classmethod
    def coerce_null_lists(cls, value: Any) -> List[Any]:
        if value is None:
            return []
        return list(value)

    @computed_field
    def full_name(self) -> str:
        parts = [self.first_name, self.last_name]
        full = " ".join([p for p in parts if p])
        return full or self.patient_id

    @computed_field
    def age_years(self) -> Optional[float]:
        if not self.birth_date:
            return None
        today = date.today()
        days = (today - self.birth_date).days
        return round(days / 365.25, 1)
