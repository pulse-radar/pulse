"""Phone/computer notifications: public key, subscribe this device, test."""

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_current_auth
from app.core.database import get_db_session
from app.services import push

router = APIRouter(prefix="/push", tags=["push"])


class PushStatus(BaseModel):
    public_key: str
    devices: int


class EndpointIn(BaseModel):
    endpoint: str


@router.get("", response_model=PushStatus)
async def push_status(auth: AuthContext = Depends(get_current_auth), session: AsyncSession = Depends(get_db_session)) -> PushStatus:
    _, public = await push.vapid_keys(session)
    return PushStatus(public_key=public, devices=await push.device_count(session, auth.user.id))


@router.post("/subscriptions", status_code=204)
async def subscribe_device(
    payload: push.PushSubscriptionIn,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    await push.subscribe(session, auth.user.id, payload, request.headers.get("user-agent"))
    return Response(status_code=204)


@router.post("/subscriptions/remove", status_code=204)
async def unsubscribe_device(
    payload: EndpointIn, auth: AuthContext = Depends(get_current_auth), session: AsyncSession = Depends(get_db_session)
) -> Response:
    await push.unsubscribe(session, auth.user.id, payload.endpoint)
    return Response(status_code=204)


@router.post("/test")
async def send_test(auth: AuthContext = Depends(get_current_auth), session: AsyncSession = Depends(get_db_session)) -> dict:
    reached = await push.send_to_user(
        session,
        auth.user.id,
        {"title": "PULSE ✅", "body": "As notificações estão funcionando neste aparelho.", "url": "/dashboard", "tag": "pulse-test"},
    )
    return {"devices": reached}
