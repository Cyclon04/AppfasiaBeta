from datetime import datetime
from typing import List, Literal
from pydantic import BaseModel, ConfigDict, Field


class ChatHistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(..., min_length=1, max_length=2000)


class PersistedChatMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: str
    role: Literal["user", "assistant"]
    text: str
    source: str = "gemini"
    red_flag_detected: bool = False
    created_at: datetime


class ChatbotRequest(BaseModel):
    patient_id: str = Field(..., min_length=1, max_length=64)
    message: str = Field(..., min_length=1, max_length=2000)
    history: List[ChatHistoryMessage] = Field(default_factory=list, max_length=12)


class ChatbotResponse(BaseModel):
    patient_id: str
    reply: str
    model_used: str
    source: Literal["gemini", "fallback"]
    red_flag_detected: bool = False
    suggested_followups: List[str] = Field(default_factory=list)
