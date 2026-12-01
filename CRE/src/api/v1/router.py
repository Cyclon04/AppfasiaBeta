from fastapi import APIRouter
from src.api.v1.audio import direct_audio_router, router as audio_router
from src.api.v1.auth import router as auth_router
from src.api.v1.chatbot import router as chatbot_router
from src.api.v1.diagnostic import router as diagnostic_router
from src.api.v1.dictionary import router as dictionary_router
from src.api.v1.health import router as health_router
from src.api.v1.notifications import router as notifications_router
from src.api.v1.patients import router as patients_router
from src.api.v1.sessions import router as sessions_router
from src.api.v1.telemetry import router as telemetry_router

api_v1_router = APIRouter()

api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(sessions_router)
api_v1_router.include_router(telemetry_router)
api_v1_router.include_router(audio_router)
api_v1_router.include_router(direct_audio_router)
api_v1_router.include_router(patients_router)
api_v1_router.include_router(dictionary_router)
api_v1_router.include_router(diagnostic_router)
api_v1_router.include_router(chatbot_router)
api_v1_router.include_router(notifications_router)
