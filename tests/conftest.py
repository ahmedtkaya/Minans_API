"""Async test fixture'ları — SQLite in-memory (taşınabilir tipler sayesinde)."""
from __future__ import annotations

import sys
import pathlib
from datetime import date, timedelta
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.database import Base
import app.models  # noqa: F401 — metadata dolsun
from app.models import User
from app.services.market_service import RateSet


@pytest_asyncio.fixture
async def db():
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as session:
        yield session
    await engine.dispose()


@pytest_asyncio.fixture
async def user(db):
    u = User(
        first_name="Test",
        last_name="User",
        email="test@example.com",
        password_hash="x",
        opening_balance=Decimal("1000.00"),
        opening_balance_date=date.today() - timedelta(days=120),
    )
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


@pytest_asyncio.fixture
async def other_user(db):
    u = User(
        first_name="Other",
        last_name="User",
        email="other@example.com",
        password_hash="x",
        opening_balance=Decimal("500.00"),
        opening_balance_date=date.today() - timedelta(days=120),
    )
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


def make_rates(day: date | None = None, *, usd="40", eur="45", gold="4000") -> RateSet:
    return RateSet(
        rate_date=day or date.today(),
        usd_try=Decimal(usd),
        eur_try=Decimal(eur),
        gold_gram_try=Decimal(gold),
    )
