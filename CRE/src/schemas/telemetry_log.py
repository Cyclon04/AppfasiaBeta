from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator


class TelemetryEvent(BaseModel):
    activity_id: str
    atom_id: Optional[str] = None
    target_phoneme: Optional[str] = None
    hardware_used: str
    attempt: int = Field(..., ge=1)
    status: str
    tra_sec: float = Field(..., ge=0.0)
    scaffolding_used: bool = False
    is_minigame: bool = False

    # Fields for Touch Selection (T-S) and Touch Arrange (T-A)
    selected_option_id: Optional[str] = None
    arranged_sequence: Optional[List[str]] = None
    is_correct: Optional[bool] = None

    # Fields for Voice / Microphone (V-M)
    expected_phonemes: Optional[List[str]] = None
    detected_phonemes: Optional[List[str]] = None
    ipf_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    raw_transcription_utterance: Optional[str] = None


class TelemetryLogSchema(BaseModel):
    session_id: str = Field(..., description="Unique session identifier matching the recipe")
    patient_id: str = Field(..., description="Unique patient identifier")
    start_time_unix: int = Field(..., description="Unix epoch timestamp in seconds")
    end_time_unix: int = Field(..., description="Unix epoch timestamp in seconds")
    termination_reason: str = Field(..., description="Reason session ended")
    ambient_snr_avg_dbfs: float = Field(..., description="Ambient signal to noise ratio in dBFS")
    tutor_context_tags: List[str] = Field(default_factory=list, description="Tags like DORMIO_BIEN, ENFERMO")
    tutor_reported_milestones: List[str] = Field(default_factory=list)
    basal_established: Optional[bool] = None
    events: List[TelemetryEvent] = Field(...)
    minigames_triggered: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _validate_timestamps_and_events(self) -> "TelemetryLogSchema":
        if self.end_time_unix < self.start_time_unix:
            raise ValueError("end_time_unix must be greater than or equal to start_time_unix")
        early_exit_reasons = {
            "ABORTED_BY_USER",
            "DOSAGE_TIMEOUT",
            "MAX_DURATION_EXCEEDED",
        }
        if len(self.events) == 0 and self.termination_reason not in early_exit_reasons:
            raise ValueError("Telemetry events cannot be empty unless session was aborted or timed out early")
        return self


class TelemetrySubmissionResponse(BaseModel):
    status: str = "RECEIVED"
    session_id: str
    message: str = "Telemetry accepted for async processing"


class TelemetryStatusResponse(BaseModel):
    session_id: str
    patient_id: str
    status: str
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)
