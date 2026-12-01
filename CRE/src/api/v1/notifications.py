from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.security import get_current_guardian, verify_patient_access
from src.db.session import get_db
from src.models.guardian import Guardian
from src.repositories.notification_repository import NotificationRepository
from src.schemas.notification import GuardianNotificationResponse, NotificationListResponse

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get(
    "/{patient_id}",
    response_model=NotificationListResponse,
    summary="List persisted in-app notifications for a patient",
)
async def list_patient_notifications(
    patient_id: str,
    db: AsyncSession = Depends(get_db),
    current_guardian: Guardian = Depends(get_current_guardian),
) -> NotificationListResponse:
    await verify_patient_access(patient_id, db, current_guardian)
    repo = NotificationRepository(db)
    items = await repo.list_for_patient(patient_id=patient_id, limit=30)
    unread = await repo.unread_count(patient_id=patient_id)
    return NotificationListResponse(
        patient_id=patient_id,
        unread_count=unread,
        items=[GuardianNotificationResponse.model_validate(item) for item in items],
    )


@router.patch(
    "/{patient_id}/{notification_id}/read",
    response_model=GuardianNotificationResponse,
    summary="Mark a single notification as read",
)
async def mark_notification_read(
    patient_id: str,
    notification_id: str,
    db: AsyncSession = Depends(get_db),
    current_guardian: Guardian = Depends(get_current_guardian),
) -> GuardianNotificationResponse:
    await verify_patient_access(patient_id, db, current_guardian)
    repo = NotificationRepository(db)
    notif = await repo.mark_read(notification_id=notification_id, patient_id=patient_id)
    if not notif:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Notification {notification_id} not found",
        )
    await db.commit()
    return GuardianNotificationResponse.model_validate(notif)


@router.post(
    "/{patient_id}/read-all",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Mark all patient notifications as read",
)
async def mark_all_notifications_read(
    patient_id: str,
    db: AsyncSession = Depends(get_db),
    current_guardian: Guardian = Depends(get_current_guardian),
) -> None:
    await verify_patient_access(patient_id, db, current_guardian)
    await NotificationRepository(db).mark_all_read(patient_id=patient_id)
    await db.commit()
