"""İşlemler (backend.md Bölüm 6)."""
from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..database import get_db
from ..errors import AppError
from ..models import Card, Transaction
from ..schemas import TransactionCreate, TransactionOut, TransactionUpdate
from ..security import get_current_user_id
from ..serializers import transaction_out
from ..utils import start_date_for_filter, to_utc

router = APIRouter(prefix="/api/transactions", tags=["transactions"])


async def _load_owned(db, user_id, tx_id: str) -> Transaction:
    try:
        pk = uuid.UUID(tx_id)
    except ValueError:
        raise AppError(404, "not-found", "İşlem bulunamadı.")
    tx = await db.get(Transaction, pk)
    if tx is None or tx.user_id != user_id:
        raise AppError(404, "not-found", "İşlem bulunamadı.")
    return tx


async def _validate_card(db, user_id, card_id: Optional[str]) -> Optional[uuid.UUID]:
    if not card_id:
        return None
    try:
        pk = uuid.UUID(card_id)
    except ValueError:
        raise AppError(400, "invalid-card", "Transaction eklenemedi: geçersiz kart.")
    card = await db.get(Card, pk)
    if card is None or card.user_id != user_id:
        raise AppError(400, "invalid-card", "Transaction eklenemedi: kart bulunamadı.")
    return pk


@router.get("", response_model=list[TransactionOut])
async def list_transactions(
    filter: Optional[str] = Query(default=None),
    from_: Optional[str] = Query(default=None, alias="from"),
    to: Optional[str] = Query(default=None),
    type: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    stmt = select(Transaction).where(Transaction.user_id == user_id)

    start = start_date_for_filter(filter, settings.default_timezone)
    if start is not None:
        stmt = stmt.where(Transaction.date >= start)

    if from_:
        stmt = stmt.where(Transaction.date >= _parse_dt(from_, "from"))
    if to:
        stmt = stmt.where(Transaction.date <= _parse_dt(to, "to"))
    if type in ("income", "expense"):
        stmt = stmt.where(Transaction.type == type)

    stmt = stmt.order_by(Transaction.date.desc()).limit(limit).offset(offset)
    rows = (await db.execute(stmt)).scalars().all()
    return [transaction_out(t) for t in rows]


def _parse_dt(value: str, field: str):
    from datetime import datetime

    try:
        return to_utc(datetime.fromisoformat(value.replace("Z", "+00:00")))
    except ValueError:
        raise AppError(400, "invalid-date", f"Geçersiz tarih ({field}).")


@router.post("", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
async def create_transaction(
    body: TransactionCreate,
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    card_id = await _validate_card(db, user_id, body.cardId)
    tx = Transaction(
        user_id=user_id,
        amount=body.amount,
        type=body.type,
        category=body.category or "other",
        note=body.note,
        card_id=card_id,
        date=to_utc(body.date),
    )
    db.add(tx)
    await db.commit()
    await db.refresh(tx)
    return transaction_out(tx)


@router.get("/{tx_id}", response_model=TransactionOut)
async def get_transaction(
    tx_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    tx = await _load_owned(db, user_id, tx_id)
    return transaction_out(tx)


@router.patch("/{tx_id}", response_model=TransactionOut)
async def update_transaction(
    tx_id: str,
    body: TransactionUpdate,
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    tx = await _load_owned(db, user_id, tx_id)
    data = body.model_dump(exclude_unset=True)
    if "amount" in data:
        tx.amount = data["amount"]
    if "type" in data:
        tx.type = data["type"]
    if "category" in data and data["category"] is not None:
        tx.category = data["category"]
    if "note" in data:
        tx.note = data["note"]
    if "cardId" in data:
        tx.card_id = await _validate_card(db, user_id, data["cardId"])
    if "date" in data and data["date"] is not None:
        tx.date = to_utc(data["date"])
    await db.commit()
    await db.refresh(tx)
    return transaction_out(tx)


@router.delete("/{tx_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_transaction(
    tx_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    tx = await _load_owned(db, user_id, tx_id)
    await db.delete(tx)
    await db.commit()
    return
