"""Hedefler (backend.md Bölüm 8)."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_db
from ..errors import AppError
from ..models import Goal
from ..schemas import GoalCreate, GoalOut
from ..security import get_current_user_id
from ..serializers import goal_out

router = APIRouter(prefix="/api/goals", tags=["goals"])


@router.get("", response_model=list[GoalOut])
async def list_goals(
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    stmt = select(Goal).where(Goal.user_id == user_id).order_by(Goal.created_at.desc())
    return [goal_out(g) for g in (await db.execute(stmt)).scalars().all()]


@router.post("", response_model=GoalOut, status_code=status.HTTP_201_CREATED)
async def create_goal(
    body: GoalCreate,
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    goal = Goal(
        user_id=user_id,
        name=body.name,
        type=body.type,
        amount=body.amount,
        unit=body.unit,
        buy_price=body.buyPrice,
    )
    db.add(goal)
    await db.commit()
    await db.refresh(goal)
    return goal_out(goal)


@router.delete("/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_goal(
    goal_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    try:
        pk = uuid.UUID(goal_id)
    except ValueError:
        raise AppError(404, "not-found", "Hedef bulunamadı.")
    goal = await db.get(Goal, pk)
    if goal is None or goal.user_id != user_id:
        raise AppError(404, "not-found", "Hedef bulunamadı.")
    await db.delete(goal)
    await db.commit()
    return
