from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class GuardianRegisterRequest(BaseModel):
    email: EmailStr = Field(..., description="Guardian valid email address")
    password: str = Field(..., min_length=6, description="Password (at least 6 characters)")
    full_name: str = Field(..., min_length=2, max_length=128, description="Guardian full name")
    phone: Optional[str] = Field(default=None, max_length=32, description="Optional phone number")


class GuardianLoginRequest(BaseModel):
    email: EmailStr = Field(..., description="Registered email address")
    password: str = Field(..., description="Account password")


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    guardian_id: str
    full_name: str


class GuardianProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    guardian_id: str
    email: str
    full_name: str
    phone: Optional[str] = None
    created_at: datetime


class GuardianUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=128)
    email: Optional[EmailStr] = Field(default=None)
    phone: Optional[str] = Field(default=None, max_length=32)
    current_password: Optional[str] = Field(default=None)
    new_password: Optional[str] = Field(default=None, min_length=6)


class VerifyPasswordRequest(BaseModel):
    password: str = Field(..., description="Guardian account password to verify")


class VerifyPasswordResponse(BaseModel):
    status: str = "ok"
    verified: bool = True
    guardian_id: str
