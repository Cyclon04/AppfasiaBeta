from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.security import get_current_guardian, verify_patient_access, verify_patient_ownership
from src.db.session import get_db
from src.models.guardian import Guardian
from src.repositories.chat_history_repository import ChatHistoryRepository
from src.repositories.patient_state_repository import PatientStateRepository
from src.schemas.chatbot import ChatbotRequest, ChatbotResponse, PersistedChatMessageResponse
from src.services.chatbot_service import ChatbotService

router = APIRouter(prefix="/chatbot", tags=["Chatbot"])


@router.post(
    "/ask",
    response_model=ChatbotResponse,
    summary="Contextual AI Assistant for Parents and Guardians",
    description=(
        "Answers guardian questions using Gemini Flash Lite with a dynamic system prompt "
        "injecting real-time patient metrics, level, streak, lag tickets, RAG memories, "
        "and strict clinical guardrails (no medical diagnosis, Speech Expansion, red-flag detection)."
    ),
)
async def ask_parent_assistant(
    payload: ChatbotRequest,
    db: AsyncSession = Depends(get_db),
    current_guardian: Guardian = Depends(get_current_guardian),
) -> ChatbotResponse:
    patient_repo = PatientStateRepository(db)
    patient = await patient_repo.get_by_id(payload.patient_id)
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient {payload.patient_id} not found",
        )
    verify_patient_ownership(patient, current_guardian)

    service = ChatbotService(db)
    return await service.answer_guardian_question(
        patient=patient,
        user_message=payload.message,
        history=payload.history,
    )


@router.get(
    "/history/{patient_id}",
    response_model=List[PersistedChatMessageResponse],
    summary="Retrieve persisted guardian chat history for a patient",
)
async def get_chat_history(
    patient_id: str,
    db: AsyncSession = Depends(get_db),
    current_guardian: Guardian = Depends(get_current_guardian),
) -> List[PersistedChatMessageResponse]:
    await verify_patient_access(patient_id, db, current_guardian)
    rows = await ChatHistoryRepository(db).list_messages(patient_id=patient_id, limit=60)
    return [PersistedChatMessageResponse.model_validate(r) for r in rows]


@router.delete(
    "/history/{patient_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Clear persisted guardian chat history for a patient",
)
async def clear_chat_history(
    patient_id: str,
    db: AsyncSession = Depends(get_db),
    current_guardian: Guardian = Depends(get_current_guardian),
) -> None:
    await verify_patient_access(patient_id, db, current_guardian)
    await ChatHistoryRepository(db).clear_history(patient_id=patient_id)
    await db.commit()
