from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth
from app.core.database import get_db_session
from app.schemas.auth import (
    LoginRequest,
    OrganizationSummary,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    session: AsyncSession = Depends(get_db_session),
) -> TokenResponse:
    return await AuthService(session).register(payload)


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    session: AsyncSession = Depends(get_db_session),
) -> TokenResponse:
    return await AuthService(session).login(payload)


@router.post("/refresh", response_model=TokenResponse)
async def refresh_tokens(
    payload: RefreshRequest,
    session: AsyncSession = Depends(get_db_session),
) -> TokenResponse:
    return await AuthService(session).refresh(payload.refresh_token)


@router.get("/me")
async def get_me(auth: AuthContext = Depends(get_current_auth)) -> dict:
    return {
        "user": UserResponse.model_validate(auth.user),
        "organization": OrganizationSummary(
            id=auth.organization.id,
            name=auth.organization.name,
            slug=auth.organization.slug,
            is_personal=auth.organization.is_personal,
            role=auth.role,
        ),
    }

