from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Body, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    ACCESS_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    AuthContext,
    get_current_auth,
)
from app.core.config import get_settings
from app.core.database import get_db_session
from app.core.exceptions import UnauthorizedError
from app.core.redis import redis_manager
from app.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    OrganizationSummary,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    ResetTokenStatus,
    TokenResponse,
    UserResponse,
)
from app.services import mfa
from app.services.auth import AuthService
from app.services.password_reset import PasswordResetService, deliver_reset_email

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_auth_cookies(
    response: Response,
    tokens: TokenResponse,
    remember_me: bool = True,
) -> None:
    settings = get_settings()
    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=tokens.access_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.access_token_expire_minutes * 60,
        path="/",
    )
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=tokens.refresh_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=(settings.refresh_token_expire_days * 86400) if remember_me else None,
        path="/api/v1/auth",
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(key=ACCESS_COOKIE_NAME, path="/")
    response.delete_cookie(key=REFRESH_COOKIE_NAME, path="/api/v1/auth")


@router.get("/signup")
async def signup_status() -> dict:
    """Whether new workspaces can be created from the login page."""
    return {"open": get_settings().signup_open()}


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> TokenResponse:
    if not get_settings().signup_open():
        from app.core.exceptions import ForbiddenError

        raise ForbiddenError(
            code="SIGNUP_CLOSED",
            message="Cadastros novos estão fechados no momento. Peça um convite ao administrador da sua empresa.",
        )
    tokens = await AuthService(session).register(payload)
    _set_auth_cookies(response, tokens, remember_me=True)
    return tokens


@router.post("/login", response_model=TokenResponse | mfa.MfaChallengeOut)
async def login(
    payload: LoginRequest,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> TokenResponse | mfa.MfaChallengeOut:
    svc = AuthService(session)
    user, org, role = await svc.authenticate(payload)
    if user.mfa_enabled:
        # Password is right, but the session only starts after the code (202 = one more step).
        response.status_code = status.HTTP_202_ACCEPTED
        return await mfa.start_challenge(
            session, user, purpose="LOGIN", channel=user.mfa_channel or "EMAIL", remember_me=payload.remember_me
        )
    tokens = svc._build_token_response(user, org, role)
    _set_auth_cookies(response, tokens, remember_me=payload.remember_me)
    return tokens


@router.post("/login/verify", response_model=TokenResponse)
async def login_verify(
    payload: mfa.MfaVerifyRequest,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> TokenResponse:
    user, challenge = await mfa.verify(session, payload.challenge_id, payload.code, purpose="LOGIN")
    tokens = await AuthService(session).tokens_for_user(user)
    _set_auth_cookies(response, tokens, remember_me=challenge.remember_me)
    return tokens


@router.post("/login/resend", response_model=mfa.MfaChallengeOut)
async def login_resend(
    payload: mfa.MfaChallengeRef,
    session: AsyncSession = Depends(get_db_session),
) -> mfa.MfaChallengeOut:
    return await mfa.resend(session, payload.challenge_id)


@router.get("/mfa", response_model=mfa.MfaStatus)
async def mfa_status(auth: AuthContext = Depends(get_current_auth)) -> mfa.MfaStatus:
    return await mfa.status_for(auth.user)


@router.post("/mfa/setup", response_model=mfa.MfaChallengeOut)
async def mfa_setup(
    payload: mfa.MfaSetupRequest,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> mfa.MfaChallengeOut:
    if payload.channel == "WHATSAPP" and not (auth.user.whatsapp_phone and auth.user.whatsapp_verified_at):
        from app.core.exceptions import PulseError

        raise PulseError(code="WHATSAPP_NOT_VERIFIED", message="Confirme seu WhatsApp no perfil antes.", status_code=422)
    return await mfa.start_challenge(session, auth.user, purpose="SETUP", channel=payload.channel)


@router.post("/mfa/confirm", response_model=mfa.MfaStatus)
async def mfa_confirm(
    payload: mfa.MfaVerifyRequest,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> mfa.MfaStatus:
    return await mfa.enable(session, auth.user, payload.challenge_id, payload.code)


@router.post("/mfa/disable", response_model=mfa.MfaStatus)
async def mfa_disable(
    payload: mfa.MfaDisableRequest,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> mfa.MfaStatus:
    return await mfa.disable(session, auth.user, payload.password)


@router.post("/refresh", response_model=TokenResponse)
async def refresh_tokens(
    request: Request,
    response: Response,
    payload: RefreshRequest | None = Body(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> TokenResponse:
    token_value = (
        payload.refresh_token
        if payload is not None and payload.refresh_token
        else request.cookies.get(REFRESH_COOKIE_NAME)
    )
    if not token_value:
        raise UnauthorizedError(
            code="MISSING_REFRESH_TOKEN",
            message="Refresh token not provided.",
        )
    tokens = await AuthService(session).refresh(token_value)
    _set_auth_cookies(response, tokens, remember_me=True)
    return tokens


@router.post("/logout", status_code=status.HTTP_200_OK)
async def logout(
    request: Request,
    response: Response,
) -> dict[str, str]:
    raw_access = request.cookies.get(ACCESS_COOKIE_NAME)
    if not raw_access:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.lower().startswith("bearer "):
            raw_access = auth_header[7:].strip()

    if raw_access:
        try:
            from app.core.security import decode_token

            claims = decode_token(raw_access)
            jti = claims.get("jti")
            exp = claims.get("exp")
            if isinstance(jti, str) and isinstance(exp, (int, float)):
                ttl = int(exp - datetime.now(UTC).timestamp())
                await redis_manager.revoke_token(jti, ttl)
        except Exception:
            pass

    _clear_auth_cookies(response)
    return {"status": "logged_out"}


@router.get("/me")
async def get_me(
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    if auth.organization.name.strip().upper() == "OPERÇÕES":
        auth.organization.name = "OPERAÇÕES"
        await session.flush()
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


FORGOT_RESPONSE = {
    "status": "ok",
    "message": "Se existir uma conta com esse e-mail, enviaremos um link para redefinir a senha.",
}


@router.post("/password/forgot", status_code=status.HTTP_202_ACCEPTED)
async def forgot_password(
    payload: ForgotPasswordRequest,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    """Identical response whether or not the account exists (no enumeration)."""
    pending = await PasswordResetService(session).request_reset(payload.email)
    if pending is not None:
        await session.commit()
        # Sent after the response: delivery time never leaks account existence.
        background.add_task(deliver_reset_email, pending)
    return FORGOT_RESPONSE


@router.get("/password/reset/validate", response_model=ResetTokenStatus)
async def validate_reset_token(
    token: str = Query(min_length=1, max_length=200),
    session: AsyncSession = Depends(get_db_session),
) -> ResetTokenStatus:
    return ResetTokenStatus(valid=await PasswordResetService(session).is_valid(token))


@router.post("/password/reset")
async def reset_password(
    payload: ResetPasswordRequest,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    await PasswordResetService(session).reset(payload.token, payload.new_password)
    await session.commit()
    _clear_auth_cookies(response)
    return {"status": "password_reset", "message": "Senha redefinida. Entre com a nova senha."}
