from datetime import datetime
from typing import List
from pydantic import BaseModel, ConfigDict


class GuardianNotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    notification_id: str
    patient_id: str
    category: str
    title: str
    message: str
    is_read: bool
    created_at: datetime


class NotificationListResponse(BaseModel):
    patient_id: str
    unread_count: int
    items: List[GuardianNotificationResponse]
