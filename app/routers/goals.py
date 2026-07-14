"""Hedef birikimler: CRUD + para ekleme/çekme hareketleri."""
from __future__ import annotations

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_db
from ..errors import AppError
from ..models import Goal, GoalContribution
from ..schemas import GoalContributionCreate, GoalContributionOut, GoalCreate, GoalOut, GoalUpdate
from ..security import get_current_user_id
from ..serializers import goal_contribution_out, goal_out

router = APIRouter(prefix="/api/goals", tags=["goals"])


async def _load_owned(db: AsyncSession, user_id: uuid.UUID, goal_id: str) -> Goal:
    try:
        pk = uuid.UUID(goal_id)
    except ValueError:
        raise AppError(404, "not-found", "Hedef bulunamadı.")
    goal = await db.get(Goal, pk)
    if goal is None or goal.user_id != user_id:
        raise AppError(404, "not-found", "Hedef bulunamadı.")
    return goal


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
        icon=body.icon,
        target_amount=body.targetAmount,
        current_amount=body.currentAmount,
    )
    db.add(goal)
    await db.flush()
    if body.currentAmount > 0:
        db.add(GoalContribution(
            goal_id=goal.id,
            user_id=user_id,
            amount=body.currentAmount,
            note="Başlangıç birikimi",
        ))
    await db.commit()
    await db.refresh(goal)
    return goal_out(goal)


@router.get("/{goal_id}", response_model=GoalOut)
async def get_goal(
    goal_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    goal = await _load_owned(db, user_id, goal_id)
    return goal_out(goal)


@router.patch("/{goal_id}", response_model=GoalOut)
async def update_goal(
    goal_id: str,
    body: GoalUpdate,
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    goal = await _load_owned(db, user_id, goal_id)
    data = body.model_dump(exclude_unset=True)
    if data.get("name") is not None:
        goal.name = data["name"]
    if data.get("icon") is not None:
        goal.icon = data["icon"]
    if data.get("targetAmount") is not None:
        goal.target_amount = data["targetAmount"]
    await db.commit()
    await db.refresh(goal)
    return goal_out(goal)


@router.delete("/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_goal(
    goal_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    goal = await _load_owned(db, user_id, goal_id)
    await db.delete(goal)
    await db.commit()
    return


@router.post(
    "/{goal_id}/contributions",
    response_model=GoalOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_contribution(
    goal_id: str,
    body: GoalContributionCreate,
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    if body.amount == 0:
        raise AppError(400, "invalid-amount", "Tutar sıfır olamaz.")
    goal = await _load_owned(db, user_id, goal_id)
    amount = Decimal(str(body.amount))
    new_current = Decimal(goal.current_amount) + amount
    if new_current < 0:
        raise AppError(400, "insufficient-savings", "Birikim eksiye düşemez.")
    goal.current_amount = new_current
    db.add(GoalContribution(goal_id=goal.id, user_id=user_id, amount=amount, note=body.note))
    await db.commit()
    await db.refresh(goal)
    return goal_out(goal)


@router.get("/{goal_id}/contributions", response_model=list[GoalContributionOut])
async def list_contributions(
    goal_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    goal = await _load_owned(db, user_id, goal_id)
    stmt = (
        select(GoalContribution)
        .where(GoalContribution.goal_id == goal.id)
        .order_by(GoalContribution.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return [goal_contribution_out(c) for c in (await db.execute(stmt)).scalars().all()]
