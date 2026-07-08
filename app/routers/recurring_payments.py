"""Sabit ödemeler (backend.md Bölüm 11)."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_db
from ..errors import AppError
from ..models import RecurringPayment
from ..schemas import RecurringPaymentCreate, RecurringPaymentOut
from ..security import get_current_user_id
from ..serializers import recurring_out

router = APIRouter(prefix="/api/recurring-payments", tags=["recurring-payments"])


@router.get("", response_model=list[RecurringPaymentOut])
async def list_recurring(
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    stmt = (
        select(RecurringPayment)
        .where(RecurringPayment.user_id == user_id)
        .order_by(RecurringPayment.created_at.desc())
    )
    return [recurring_out(r) for r in (await db.execute(stmt)).scalars().all()]


@router.post("", response_model=RecurringPaymentOut, status_code=status.HTTP_201_CREATED)
async def create_recurring(
    body: RecurringPaymentCreate,
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    row = RecurringPayment(
        user_id=user_id, title=body.title, amount=body.amount, type=body.type
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return recurring_out(row)


@router.delete("/{payment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_recurring(
    payment_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    try:
        pk = uuid.UUID(payment_id)
    except ValueError:
        raise AppError(404, "not-found", "Sabit ödeme bulunamadı.")
    row = await db.get(RecurringPayment, pk)
    if row is None or row.user_id != user_id:
        raise AppError(404, "not-found", "Sabit ödeme bulunamadı.")
    await db.delete(row)
    await db.commit()
    return
