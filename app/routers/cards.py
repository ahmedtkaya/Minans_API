"""Kartlar (backend.md Bölüm 10)."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_db
from ..errors import AppError
from ..models import BankTypeEnum, Card
from ..schemas import CardCreate, CardOut
from ..security import get_current_user_id
from ..serializers import card_out

router = APIRouter(prefix="/api/cards", tags=["cards"])

_VALID_BANKS = {b.value for b in BankTypeEnum}


@router.get("", response_model=list[CardOut])
async def list_cards(
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    stmt = select(Card).where(Card.user_id == user_id).order_by(Card.created_at.desc())
    return [card_out(c) for c in (await db.execute(stmt)).scalars().all()]


@router.post("", response_model=CardOut, status_code=status.HTTP_201_CREATED)
async def create_card(
    body: CardCreate,
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    if not (len(body.lastFourDigits) == 4 and body.lastFourDigits.isdigit()):
        raise AppError(400, "invalid-card", "Kart eklenemedi: son 4 hane geçersiz.")
    # Geçersiz banka 'other'a düşer.
    bank = body.bank if body.bank in _VALID_BANKS else "other"
    card = Card(
        user_id=user_id,
        last_four_digits=body.lastFourDigits,
        bank=BankTypeEnum(bank),
        card_type=body.cardType,
    )
    db.add(card)
    await db.commit()
    await db.refresh(card)
    return card_out(card)


@router.delete("/{card_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_card(
    card_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    try:
        pk = uuid.UUID(card_id)
    except ValueError:
        raise AppError(404, "not-found", "Kart bulunamadı.")
    card = await db.get(Card, pk)
    if card is None or card.user_id != user_id:
        raise AppError(404, "not-found", "Kart bulunamadı.")
    # İlgili işlemlerin card_id'si ON DELETE SET NULL ile nakit'e düşer.
    await db.delete(card)
    await db.commit()
    return
