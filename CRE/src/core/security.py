from typing import Optional
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.jwt import decode_access_token
from src.db.session import get_db
from src.models.guardian import Guardian
from src.models.patient_state import PatientState

http_bearer = HTTPBearer(auto_error=False)


async def get_current_guardian(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(http_bearer),
    db: AsyncSession = Depends(get_db),
) -> Guardian:
    """
    FastAPI dependency resolving the authenticated Guardian.
    Validates standard JWT Bearer token strictly.
    """
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales no proporcionadas o token JWT invalido.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token JWT invalido o expirado.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    guardian_id = str(payload["sub"])
    stmt = select(Guardian).where(Guardian.guardian_id == guardian_id)
    result = await db.execute(stmt)
    guardian = result.scalars().first()

    if not guardian:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="La cuenta de tutor no existe o ha sido deshabilitada.",
        )

    return guardian


def verify_patient_ownership(patient: PatientState, current_guardian: Guardian) -> None:
    """
    Ensures an authenticated Guardian cannot read or mutate another Guardian's child
    or any unowned/legacy patient without an explicit guardian_id.
    """
    if not patient.guardian_id or patient.guardian_id != current_guardian.guardian_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tiene permiso para acceder a este perfil de paciente.",
        )


async def verify_patient_access(
    patient_id: str,
    db: AsyncSession,
    current_guardian: Guardian,
) -> PatientState:
    """
    Resolves an active PatientState by ID and enforces strict Guardian ownership.
    Raises 404 if missing/inactive and 403 if owned by another Guardian or unowned.
    """
    patient = await db.get(PatientState, patient_id)
    if not isinstance(patient, PatientState) or getattr(patient, "is_active", True) is False:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient {patient_id} not found",
        )
    verify_patient_ownership(patient, current_guardian)
    return patient


def get_current_patient_id(
    x_patient_id: Optional[str] = Header(default=None, alias="X-Patient-Id"),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(http_bearer),
) -> Optional[str]:
    """
    Extracts the active patient identifier from a validated Bearer JWT (+ optional X-Patient-Id selector).
    Requires valid authentication.
    """
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales de autenticacion no proporcionadas.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token JWT invalido o expirado.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if x_patient_id:
        return x_patient_id
    if "patient_id" in payload:
        return str(payload["patient_id"])
    if "sub" in payload:
        return str(payload["sub"])

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="No se pudo determinar el identificador de paciente del token.",
    )
