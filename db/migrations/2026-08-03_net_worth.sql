-- Alım Gücü Karnesi (mimari.md) — şema migration'ı.
-- Uygulama: python scripts/migrate.py db/migrations/2026-08-03_net_worth.sql

-- ─── users: açılış bakiyesi + backfill damgası (Bölüm 3.1) ─
ALTER TABLE users
  ADD COLUMN IF NOT EXISTS opening_balance         NUMERIC(18,2) NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS opening_balance_date    DATE,
  ADD COLUMN IF NOT EXISTS net_worth_backfilled_at TIMESTAMPTZ;

-- ─── ai_insights: kind kolonu + yeni unique (Bölüm 4.6) ────
ALTER TABLE ai_insights
  ADD COLUMN IF NOT EXISTS kind VARCHAR(24) NOT NULL DEFAULT 'spending';

-- Eski unique (user_id, date_key) kaldırılır; adı kuruluma göre değişebilir.
ALTER TABLE ai_insights DROP CONSTRAINT IF EXISTS uq_ai_user_date;
ALTER TABLE ai_insights DROP CONSTRAINT IF EXISTS ai_insights_user_id_date_key_key;
DO $$ BEGIN
    ALTER TABLE ai_insights
      ADD CONSTRAINT uq_ai_user_kind_date UNIQUE (user_id, kind, date_key);
EXCEPTION WHEN duplicate_table THEN NULL; WHEN duplicate_object THEN NULL; END $$;

-- ─── asset_lot_sales: lot bazlı satış defteri (Bölüm 2.2b) ─
CREATE TABLE IF NOT EXISTS asset_lot_sales (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id        UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    asset_id       UUID NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    amount         NUMERIC(18,6) NOT NULL CHECK (amount > 0),
    unit_price     NUMERIC(18,6) NOT NULL,
    sold_at        TIMESTAMPTZ NOT NULL,
    transaction_id UUID REFERENCES transactions(id) ON DELETE SET NULL,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_asset_lot_sales_user_date ON asset_lot_sales (user_id, sold_at);
CREATE INDEX IF NOT EXISTS ix_asset_lot_sales_asset ON asset_lot_sales (asset_id);

-- ─── net_worth_snapshots (Bölüm 3.2) ───────────────────────
CREATE TABLE IF NOT EXISTS net_worth_snapshots (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id        UUID          NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    month_key      CHAR(7)       NOT NULL,          -- '2026-07'
    captured_at    TIMESTAMPTZ   NOT NULL,          -- ayın son günü (veya bugün)
    is_final       BOOLEAN       NOT NULL DEFAULT FALSE,
    source         VARCHAR(16)   NOT NULL DEFAULT 'live',  -- live | backfill | estimated

    cash_try       NUMERIC(18,2) NOT NULL,
    assets_try     NUMERIC(18,2) NOT NULL,
    net_worth_try  NUMERIC(18,2) NOT NULL,

    usd_try        NUMERIC(18,6) NOT NULL CHECK (usd_try > 0),
    eur_try        NUMERIC(18,6) NOT NULL CHECK (eur_try > 0),
    gold_gram_try  NUMERIC(18,6) NOT NULL CHECK (gold_gram_try > 0),

    created_at     TIMESTAMPTZ   NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ   NOT NULL DEFAULT now(),
    CONSTRAINT uq_net_worth_user_month UNIQUE (user_id, month_key)
);
CREATE INDEX IF NOT EXISTS ix_net_worth_user_month ON net_worth_snapshots (user_id, month_key DESC);

-- ─── market_rate_history: global kur cache'i (Bölüm 3.3) ───
CREATE TABLE IF NOT EXISTS market_rate_history (
    rate_date     DATE PRIMARY KEY,
    usd_try       NUMERIC(18,6) NOT NULL,
    eur_try       NUMERIC(18,6) NOT NULL,
    gold_gram_try NUMERIC(18,6) NOT NULL,
    fetched_at    TIMESTAMPTZ   NOT NULL DEFAULT now()
);
