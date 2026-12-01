from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from src.schemas.common import HardwareType, SessionMode, TemplateType


class OptionItem(BaseModel):
    option_id: str
    image_url: Optional[str] = None
    text: Optional[str] = None
    is_correct: bool


class DraggableBlockItem(BaseModel):
    block_id: str
    text: str
    correct_position: int


class ActivityItem(BaseModel):
    activity_id: str
    atom_id: Optional[str] = None
    suggested_level: Optional[int] = None
    template: str
    hardware: str
    target_metric: str
    is_lag_ticket_remediation: bool = False
    is_milestone_probe: bool = False
    config: Dict[str, Any]


class NarrativeConfig(BaseModel):
    theme: str
    avatar_intro_tts: str
    avatar_outro_tts: str


class ContingencyMinigame(BaseModel):
    template: str
    hardware: str
    trigger_rule: str
    config: Dict[str, Any]


class DiagnosticRules(BaseModel):
    basal_consecutive_success_required: int = 3
    ceiling_consecutive_failures_required: int = 3
    max_interactions: int = 15


class SessionRecipeSchema(BaseModel):
    session_id: str = Field(..., description="Unique session identifier, format SES_YYYYMMDD_XXXX")
    patient_id: str = Field(..., description="Unique patient identifier, format PAT_XXX")
    mode: SessionMode = Field(default=SessionMode.REGULAR_LESSON)
    assigned_level: int = Field(..., ge=1, le=5, description="Fonoaudiological level 1 to 5")
    max_duration_sec: int = Field(..., gt=0, description="Dosage duration limit according to AAP")
    daily_dosage_limit_sec: Optional[int] = Field(default=None, ge=0)
    daily_dosage_used_sec: Optional[int] = Field(default=None, ge=0)
    daily_dosage_remaining_sec: Optional[int] = Field(default=None, ge=0)
    narrative: Optional[NarrativeConfig] = None
    diagnostic_rules: Optional[DiagnosticRules] = None
    activities: List[ActivityItem] = Field(..., min_length=1)
    diagnostic_bank: Optional[Dict[int, List[ActivityItem]]] = None
    contingency_minigame: Optional[ContingencyMinigame] = None
