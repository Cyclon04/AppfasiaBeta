from datetime import timedelta
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.config import settings
from src.core.jwt import create_access_token, hash_password, verify_password
from src.core.security import get_current_guardian
from src.db.session import get_db
from src.models.guardian import Guardian
from src.schemas.auth import (
    GuardianLoginRequest,
    GuardianProfileResponse,
    GuardianRegisterRequest,
    GuardianUpdateRequest,
    TokenResponse,
    VerifyPasswordRequest,
    VerifyPasswordResponse,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new Guardian/Tutor account",
    description="Creates a new guardian account with encrypted credentials and returns an immediate JWT access token.",
)
async def register_guardian(
    payload: GuardianRegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    # 1. Check for existing email
    stmt = select(Guardian).where(Guardian.email == payload.email.lower())
    result = await db.execute(stmt)
    if result.scalars().first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )

    # 2. Create new guardian
    guardian_id = f"GRD_{uuid.uuid4().hex[:12].upper()}"
    hashed_pwd = hash_password(payload.password)
    guardian = Guardian(
        guardian_id=guardian_id,
        email=payload.email.lower(),
        hashed_password=hashed_pwd,
        full_name=payload.full_name.strip(),
        phone=payload.phone.strip() if payload.phone else None,
    )
    db.add(guardian)
    await db.commit()
    await db.refresh(guardian)

    # 3. Issue JWT Access Token
    token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    token = create_access_token(
        data={"sub": guardian.guardian_id, "email": guardian.email},
        expires_delta=token_expires,
    )

    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=int(token_expires.total_seconds()),
        guardian_id=guardian.guardian_id,
        full_name=guardian.full_name,
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Log in Guardian with email and password",
    description="Authenticates credentials and returns a signed JWT access token for mobile/web sessions.",
)
async def login_guardian(
    payload: GuardianLoginRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    stmt = select(Guardian).where(Guardian.email == payload.email.lower())
    result = await db.execute(stmt)
    guardian = result.scalars().first()

    if not guardian or not verify_password(payload.password, guardian.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    token = create_access_token(
        data={"sub": guardian.guardian_id, "email": guardian.email},
        expires_delta=token_expires,
    )

    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=int(token_expires.total_seconds()),
        guardian_id=guardian.guardian_id,
        full_name=guardian.full_name,
    )


@router.get(
    "/me",
    response_model=GuardianProfileResponse,
    summary="Get current authenticated Guardian profile",
    description="Returns the profile information for the guardian associated with the current Bearer token.",
)
async def get_me(
    current_guardian: Guardian = Depends(get_current_guardian),
) -> GuardianProfileResponse:
    return GuardianProfileResponse.model_validate(current_guardian)


@router.put(
    "/me",
    response_model=GuardianProfileResponse,
    summary="Update current authenticated Guardian profile",
    description="Updates the guardian's name, email, phone, and optionally password (requiring current_password).",
)
async def update_me(
    payload: GuardianUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_guardian: Guardian = Depends(get_current_guardian),
) -> GuardianProfileResponse:
    if payload.email is not None:
        normalized_email = payload.email.lower().strip()
        if normalized_email != current_guardian.email.lower():
            stmt = select(Guardian).where(Guardian.email == normalized_email)
            existing = (await db.execute(stmt)).scalars().first()
            if existing and existing.guardian_id != current_guardian.guardian_id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Ya existe una cuenta registrada con este correo electrónico.",
                )
            current_guardian.email = normalized_email

    if payload.full_name is not None:
        cleaned_name = payload.full_name.strip()
        if len(cleaned_name) < 2:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="El nombre completo debe tener al menos 2 caracteres.",
            )
        current_guardian.full_name = cleaned_name

    if payload.phone is not None:
        cleaned_phone = payload.phone.strip()
        current_guardian.phone = cleaned_phone if cleaned_phone else None

    if payload.new_password is not None:
        if not payload.current_password or not verify_password(
            payload.current_password, current_guardian.hashed_password
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="La contraseña actual es incorrecta.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        current_guardian.hashed_password = hash_password(payload.new_password)

    await db.commit()
    await db.refresh(current_guardian)
    return GuardianProfileResponse.model_validate(current_guardian)


@router.post(
    "/verify-password",
    response_model=VerifyPasswordResponse,
    summary="Verify Guardian password",
    description="Validates current guardian password for parental gate or elevated operations.",
)
async def verify_guardian_password(
    payload: VerifyPasswordRequest,
    current_guardian: Guardian = Depends(get_current_guardian),
) -> VerifyPasswordResponse:
    if not verify_password(payload.password, current_guardian.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Contraseña incorrecta.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return VerifyPasswordResponse(
        status="ok",
        verified=True,
        guardian_id=current_guardian.guardian_id,
    )
