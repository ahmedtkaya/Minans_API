"""Bildirim abonelikleri (backend.md Bölüm 14)."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_db
from ..models import PushSubscription
from ..schemas import PushSubscribeRequest
from ..security import get_current_user_id

router = APIRouter(prefix="/api/push", tags=["push"])


@router.post("/subscribe", status_code=status.HTTP_204_NO_CONTENT)
async def subscribe(
    body: PushSubscribeRequest,
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    stmt = select(PushSubscription).where(
        PushSubscription.user_id == user_id,
        PushSubscription.onesignal_player_id == body.onesignalPlayerId,
    )
    existing = (await db.execute(stmt)).scalar_one_or_none()
    if existing is None:
        db.add(
            PushSubscription(user_id=user_id, onesignal_player_id=body.onesignalPlayerId)
        )
        await db.commit()
    return


@router.post("/unsubscribe", status_code=status.HTTP_204_NO_CONTENT)
async def unsubscribe(
    body: PushSubscribeRequest,
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    stmt = select(PushSubscription).where(
        PushSubscription.user_id == user_id,
        PushSubscription.onesignal_player_id == body.onesignalPlayerId,
    )
    row = (await db.execute(stmt)).scalar_one_or_none()
    if row is not None:
        await db.delete(row)
        await db.commit()
    return
