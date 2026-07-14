"""Uçtan uca duman testi — in-process SQLite + httpx ASGITransport.

Gerçek Postgres gerektirmeden auth, CRUD, FIFO satış ve stats akışlarını doğrular.
Çalıştır: .venv/bin/python scripts/e2e_smoke.py
"""
import asyncio
import os

os.environ["AUTO_CREATE_TABLES"] = "0"  # tabloları test kendisi kurar

from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import app.database as database

# SQLite'ta FK (ON DELETE SET NULL/CASCADE) davranışını aç.
test_engine = create_async_engine("sqlite+aiosqlite:///:memory:")


@event.listens_for(test_engine.sync_engine, "connect")
def _fk_on(dbapi_conn, _):
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()


TestSession = async_sessionmaker(test_engine, expire_on_commit=False)


async def _override_get_db():
    async with TestSession() as s:
        yield s


import httpx

from app import models  # noqa: F401
from app.database import Base, get_db
from app.main import app

app.dependency_overrides[get_db] = _override_get_db

PASS, FAIL = 0, 0


def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}")
    else:
        FAIL += 1
        print(f"  ✗ {name}  {extra}")


async def main():
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        print("\n[Auth]")
        r = await c.post("/api/auth/register", json={
            "firstName": "Ahmet", "lastName": "Kaya",
            "email": "atkaya03@gmail.com", "password": "secret123"})
        check("register 201", r.status_code == 201, r.text)
        tok = r.json()["accessToken"]
        H = {"Authorization": f"Bearer {tok}"}

        r = await c.post("/api/auth/register", json={
            "firstName": "A", "lastName": "B",
            "email": "atkaya03@gmail.com", "password": "secret123"})
        check("duplicate email 409 email-already-in-use",
              r.status_code == 409 and r.json()["error"]["code"] == "email-already-in-use", r.text)

        r = await c.post("/api/auth/register", json={
            "firstName": "A", "lastName": "B", "email": "x@y.com", "password": "123"})
        check("weak password 400 weak-password",
              r.status_code == 400 and r.json()["error"]["code"] == "weak-password", r.text)

        r = await c.post("/api/auth/login", json={"email": "atkaya03@gmail.com", "password": "nope"})
        check("bad login 401 invalid-credential",
              r.status_code == 401 and r.json()["error"]["code"] == "invalid-credential", r.text)

        r = await c.get("/api/transactions")
        check("no token 401", r.status_code == 401, r.text)

        r = await c.get("/api/auth/me", headers=H)
        check("me returns user", r.status_code == 200 and r.json()["email"] == "atkaya03@gmail.com", r.text)

        print("\n[Cards]")
        r = await c.post("/api/cards", headers=H,
                         json={"lastFourDigits": "1234", "bank": "garantiBbva", "cardType": "credit"})
        check("card 201", r.status_code == 201, r.text)
        card_id = r.json()["id"]
        check("card fields camelCase", r.json()["lastFourDigits"] == "1234" and r.json()["bank"] == "garantiBbva")

        r = await c.post("/api/cards", headers=H,
                         json={"lastFourDigits": "12", "bank": "garantiBbva"})
        check("card short digits 400", r.status_code in (400, 422), r.text)

        print("\n[Transactions + isolation]")
        r = await c.post("/api/transactions", headers=H, json={
            "amount": 250.0, "type": "expense", "category": "food",
            "note": "Market", "cardId": card_id, "date": "2026-07-07T12:00:00Z"})
        check("tx with card 201", r.status_code == 201, r.text)
        tx_id = r.json()["id"]
        check("tx date is Z", r.json()["date"].endswith("Z"), r.json()["date"])

        r = await c.post("/api/transactions", headers=H, json={
            "amount": 30000.0, "type": "income", "category": "salary", "date": "2026-07-01T09:00:00Z"})
        check("income tx 201", r.status_code == 201, r.text)

        r = await c.post("/api/transactions", headers=H, json={
            "amount": 100.0, "type": "expense", "category": "transport", "date": "2026-07-05T09:00:00Z"})
        check("cash expense 201 (cardId null)", r.status_code == 201 and r.json()["cardId"] is None, r.text)

        # İkinci kullanıcı, izolasyon kontrolü
        r = await c.post("/api/auth/register", json={
            "firstName": "Other", "lastName": "User",
            "email": "other@x.com", "password": "secret123"})
        H2 = {"Authorization": f"Bearer {r.json()['accessToken']}"}
        r = await c.get(f"/api/transactions/{tx_id}", headers=H2)
        check("cross-user tx access 404", r.status_code == 404, r.text)
        r = await c.get("/api/transactions", headers=H2)
        check("other user sees empty list", r.status_code == 200 and r.json() == [], r.text)

        print("\n[Stats]")
        r = await c.get("/api/stats/balance", headers=H)
        # 30000 income - (250+100) expense = 29650
        check("balance 29650", r.status_code == 200 and abs(r.json()["balance"] - 29650.0) < 1e-6, r.text)
        r = await c.get("/api/stats/income-expense?filter=month", headers=H)
        check("income-expense month", r.json()["income"] == 30000.0 and r.json()["expense"] == 350.0, r.text)
        r = await c.get("/api/stats/expense-by-category?filter=month", headers=H)
        check("expense-by-category", r.json().get("food") == 250.0 and r.json().get("transport") == 100.0, r.text)
        r = await c.get("/api/stats/expense-by-card?filter=month", headers=H)
        check("expense-by-card cash+card", r.json().get(card_id) == 250.0 and r.json().get("cash") == 100.0, r.text)
        r = await c.get("/api/stats/summary?filter=month", headers=H)
        check("summary shape", set(r.json().keys()) >= {
            "balance", "income", "expense", "expenseByCategory", "expenseByCard", "expenseTrend"}, r.text)

        print("\n[Card delete -> tx card_id NULL]")
        r = await c.delete(f"/api/cards/{card_id}", headers=H)
        check("card delete 204", r.status_code == 204, r.text)
        r = await c.get(f"/api/transactions/{tx_id}", headers=H)
        check("tx card_id set NULL after card delete", r.json()["cardId"] is None, r.text)

        print("\n[Assets FIFO]")
        # 3 alış: 10@2000 (eski), 5@2200, 8@2400
        for q, p, d in [(10, 2000, "2026-05-01T00:00:00Z"),
                        (5, 2200, "2026-06-01T00:00:00Z"),
                        (8, 2400, "2026-06-15T00:00:00Z")]:
            r = await c.post("/api/assets", headers=H,
                             json={"type": "gold", "quantity": q, "buyPrice": p, "date": d})
            check(f"buy {q}@{p}", r.status_code == 201, r.text)

        # Yetersiz miktar
        r = await c.post("/api/assets/sell", headers=H,
                         json={"type": "gold", "sellQuantity": 100, "sellPrice": 2600})
        check("oversell 400 insufficient", r.status_code == 400 and "Yetersiz" in r.json()["error"]["message"], r.text)

        # Var olmayan tür
        r = await c.post("/api/assets/sell", headers=H,
                         json={"type": "usd", "sellQuantity": 1, "sellPrice": 40})
        check("sell missing type 400", r.status_code == 400 and "bulunamadı" in r.json()["error"]["message"], r.text)

        # 12 sat: FIFO -> 10@2000 kaydı silinir, 5@2200 -> 3@2200 kalır
        r = await c.post("/api/assets/sell", headers=H,
                         json={"type": "gold", "sellQuantity": 12, "sellPrice": 2600})
        check("sell 12 -> 200", r.status_code == 200, r.text)
        inc_tx = r.json()["incomeTransactionId"]

        r = await c.get("/api/assets", headers=H)
        assets = r.json()
        buys = sorted([a for a in assets if a["transactionType"] == "buy"], key=lambda a: a["date"])
        sells = [a for a in assets if a["transactionType"] == "sell"]
        # Beklenen buy kalanları: 3@2200, 8@2400
        buy_summary = [(a["quantity"], a["buyPrice"]) for a in buys]
        check("FIFO remaining buys == [(3,2200),(8,2400)]",
              buy_summary == [(3.0, 2200.0), (8.0, 2400.0)], str(buy_summary))
        check("sell row recorded 12@2600",
              len(sells) == 1 and sells[0]["quantity"] == 12.0 and sells[0]["buyPrice"] == 2600.0, str(sells))

        # Otomatik gelir işlemi: 12 * 2600 = 31200, category asset_sale
        r = await c.get(f"/api/transactions/{inc_tx}", headers=H)
        check("auto income tx = 31200 asset_sale",
              r.json()["amount"] == 31200.0 and r.json()["type"] == "income"
              and r.json()["category"] == "asset_sale", r.text)

        r = await c.get("/api/assets/total-value", headers=H)
        # (3*2200)+(8*2400)+(12*2600) = 6600+19200+31200 = 57000
        check("total-value 57000", abs(r.json()["totalValue"] - 57000.0) < 1e-6, r.text)

        r = await c.get("/api/assets/monthly-stats", headers=H)
        check("monthly-stats returns fields",
              "monthlyProfit" in r.json() and "changePercent" in r.json(), r.text)

        print("\n[Goals / Recurring]")
        r = await c.post("/api/goals", headers=H, json={
            "name": "Acil Durum Fonu", "icon": "shield",
            "targetAmount": 100000, "currentAmount": 50000})
        check("goal 201 progress 50", r.status_code == 201 and r.json()["progress"] == 50.0, r.text)
        goal_id = r.json()["id"]
        r = await c.post(f"/api/goals/{goal_id}/contributions", headers=H, json={"amount": 10000})
        check("contribution -> currentAmount 60000, progress 60",
              r.status_code == 201 and r.json()["currentAmount"] == 60000.0
              and r.json()["progress"] == 60.0, r.text)
        r = await c.post(f"/api/goals/{goal_id}/contributions", headers=H, json={"amount": -70000})
        check("over-withdraw 400", r.status_code == 400, r.text)
        r = await c.get(f"/api/goals/{goal_id}/contributions", headers=H)
        check("contributions listed (2)", r.status_code == 200 and len(r.json()) == 2, r.text)
        r = await c.patch(f"/api/goals/{goal_id}", headers=H, json={"targetAmount": 60000})
        check("patch target -> completed", r.status_code == 200 and r.json()["completed"], r.text)
        r = await c.post("/api/recurring-payments", headers=H,
                         json={"title": "Kira", "amount": 15000, "type": "expense"})
        check("recurring 201", r.status_code == 201 and r.json()["title"] == "Kira", r.text)

        print("\n[Auth refresh/logout]")
        reg = await c.post("/api/auth/register", json={
            "firstName": "R", "lastName": "T", "email": "refresh@x.com", "password": "secret123"})
        rt = reg.json()["refreshToken"]
        r = await c.post("/api/auth/refresh", json={"refreshToken": rt})
        check("refresh returns new pair", r.status_code == 200 and "accessToken" in r.json(), r.text)
        new_rt = r.json()["refreshToken"]
        r = await c.post("/api/auth/refresh", json={"refreshToken": rt})
        check("old refresh token revoked after rotation 401", r.status_code == 401, r.text)
        r = await c.post("/api/auth/logout", json={"refreshToken": new_rt})
        check("logout 204", r.status_code == 204, r.text)
        r = await c.post("/api/auth/refresh", json={"refreshToken": new_rt})
        check("refresh after logout 401", r.status_code == 401, r.text)

    print(f"\n=== {PASS} passed, {FAIL} failed ===")
    if FAIL:
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
