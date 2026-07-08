"""AI içgörüleri (backend.md Bölüm 12)."""
from __future__ import annotations

import uuid

import httpx
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_db
from ..errors import AppError
from ..schemas import InsightsResponse
from ..security import get_current_user_id
from ..services import groq_service

router = APIRouter(prefix="/api/insights", tags=["insights"])


@router.get("", response_model=InsightsResponse)
async def get_insights(
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    return await groq_service.get_today_insights(db, user_id)


@router.post("/analyze", response_model=InsightsResponse)
async def analyze(
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    try:
        return await groq_service.analyze(db, user_id)
    except RuntimeError as e:
        raise AppError(500, "insights-config", str(e))
    except httpx.HTTPError:
        raise AppError(502, "insights-unavailable", "AI analizi şu anda yapılamıyor.")
