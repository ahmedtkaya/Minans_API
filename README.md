# Minans Backend (FastAPI + PostgreSQL)

`backend.md` spesifikasyonunun Python/FastAPI implementasyonu. Firebase (Auth + Firestore)
yerine JWT tabanlı auth + PostgreSQL kullanır.

## Teknolojiler

- **FastAPI** — REST API
- **SQLAlchemy 2 (async) + asyncpg** — PostgreSQL erişimi
- **PyJWT + bcrypt** — access/refresh token, şifre hash
- **Pydantic v2** — doğrulama/serializasyon
- **httpx** — Groq ve döviz API proxy'leri

## Kurulum

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env      # değerleri doldur (DATABASE_URL, JWT sırları, GROQ_API_KEY...)
```

PostgreSQL veritabanını oluştur:

```bash
createdb minans
```

Tablolar açılışta otomatik oluşturulur (`AUTO_CREATE_TABLES=1`). Elle uygulamak istersen:

```bash
psql "postgres://postgres:postgres@localhost:5432/minans" -f db/schema.sql
```

## Çalıştırma

```bash
uvicorn app.main:app --reload --port 8000
```

- Swagger dokümantasyonu: <http://localhost:8000/docs>
- Sağlık kontrolü: <http://localhost:8000/health>

## Proje Yapısı

```
app/
├── main.py             # FastAPI app + router kayıtları
├── config.py           # .env ayarları
├── database.py         # async engine/session + init_models
├── models/             # SQLAlchemy modelleri — tablo başına bir dosya
│                       #   base.py (tipler/kolon yardımcıları), enums.py,
│                       #   user.py, card.py, transaction.py, goal.py, asset.py,
│                       #   recurring_payment.py, ai_insight.py, push_subscription.py
├── schemas/            # Pydantic şemaları — alan başına bir dosya
│                       #   common.py, auth.py, transaction.py, goal.py, asset.py,
│                       #   card.py, recurring_payment.py, stats.py, insight.py,
│                       #   market.py, push.py
├── serializers.py      # ORM -> camelCase JSON dönüşümü
├── security.py         # JWT, bcrypt, auth bağımlılıkları
├── errors.py           # {"error": {"code","message"}} formatı
├── utils.py            # zaman filtreleri, UTC serializasyonu
├── routers/            # auth, transactions, stats, goals, assets,
│                       #   cards, recurring_payments, insights, market, push
└── services/           # stats, asset (FIFO), groq, market iş mantığı
db/schema.sql           # referans DDL
```

## Uygulanan Endpoint'ler (Bölüm 17)

| Grup | Yol |
|------|-----|
| Auth | `POST /api/auth/{register,login,refresh,logout}`, `GET /api/auth/me` |
| İşlemler | `GET/POST /api/transactions`, `GET/PATCH/DELETE /api/transactions/:id` |
| İstatistik | `GET /api/stats/{balance,monthly-change,income-expense,expense-by-category,expense-by-card,total-expense,expense-trend,summary}` |
| Hedefler | `GET/POST /api/goals`, `DELETE /api/goals/:id` |
| Varlıklar | `GET/POST /api/assets`, `POST /api/assets/sell`, `GET /api/assets/{total-value,monthly-stats}` |
| Kartlar | `GET/POST /api/cards`, `DELETE /api/cards/:id` |
| Sabit ödemeler | `GET/POST /api/recurring-payments`, `DELETE /api/recurring-payments/:id` |
| AI | `GET /api/insights`, `POST /api/insights/analyze` |
| Piyasa | `GET /api/market/prices` |
| Alım gücü karnesi | `GET /api/net-worth/{report,snapshots}`, `POST /api/net-worth/backfill`, `PATCH /api/auth/me/opening-balance` |
| Push | `POST /api/push/{subscribe,unsubscribe}` |

## Önemli Davranışlar

- **Kullanıcı izolasyonu:** her sorgu `WHERE user_id = <token.sub>`; başkasının kaydına `404`.
- **Varlık alımı:** `POST /api/assets` otomatik `asset_purchase` **gider** işlemi oluşturur
  (nakit azalır, varlık artar; net değer sabit kalır — mimari.md Bölüm 2.2a).
- **Varlık satışı (FIFO):** `POST /api/assets/sell` en eski alıştan başlayarak düşer, otomatik
  `asset_sale` gelir işlemi oluşturur; hepsi tek DB transaction'ında (`app/services/asset_service.py`).
  Alış lotları silinmez/azaltılmaz; tüketim `asset_lot_sales` defterine yazılır, böylece geçmiş
  portföy her an için yeniden kurulabilir (mimari.md Bölüm 2.2b).
- **Alım gücü karnesi:** aylık net değer snapshot'ları (`net_worth_snapshots`) TL bazında saklanır;
  USD/gram altın karşılıkları o ayın kurlarından türetilir. Kapanmış aylar `is_final=true` ile
  dondurulur, içinde bulunulan ay her istekte canlı hesaplanır. Tarihsel kurlar kullanıcıdan
  bağımsız `market_rate_history` cache'inde tutulur. Rapor için açılış bakiyesi zorunludur
  (`OPENING_BALANCE_REQUIRED`); açılış bakiyesi değişirse tüm snapshot'lar silinip yeniden hesaplanır.
- **AI içgörüleri:** kullanıcı başına günde 1 analiz; aynı gün tekrar istenirse cache'ten
  (`fromCache: true`) döner. Groq API anahtarı yalnızca backend'de.
- **Zaman filtreleri** (`today|week|month|year`) sunucuda `DEFAULT_TIMEZONE` (Europe/Istanbul)
  bazında hesaplanır.
- **Refresh token'lar** `refresh_tokens` tablosunda tutulur; `logout` iptal eder, `refresh` rotasyon yapar.

## Notlar

- Para `NUMERIC(18,2)`, varlık miktarı `NUMERIC(18,6)`; JSON'da sayı olarak döner.
- Tarihler ISO 8601 UTC (`...Z`).
- `refresh_tokens` tablosu spesifikasyondaki şemaya ek olarak eklendi (logout/refresh iptali için).
# Minans_API
