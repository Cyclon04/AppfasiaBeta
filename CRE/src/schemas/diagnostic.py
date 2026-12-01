from typing import Optional
from pydantic import BaseModel, Field


class DiagnosticStartRequest(BaseModel):
    patient_id: str = Field(..., description="Unique patient identifier, e.g. PAT_001")
    age_years: float = Field(
        ...,
        ge=0.0,
        le=18.0,
        description="Chronological age in years to establish initial diagnostic baseline (0.0 to 18.0 years)",
    )
    diagnosis_notes: Optional[str] = Field(
        default=None,
        description="Optional clinical diagnosis notes used to calibrate starting difficulty",
    )
