-- Minans PostgreSQL şeması (backend.md Bölüm 4).
-- AUTO_CREATE_TABLES=0 ise bu dosyayı elle uygulayın: psql "$DATABASE_URL" -f db/schema.sql

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ─── users ───────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS users (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    first_name              TEXT NOT NULL,
    last_name               TEXT NOT NULL,
    email                   TEXT NOT NULL UNIQUE,
    password_hash           TEXT NOT NULL,
    -- Alım gücü karnesi (mimari.md Bölüm 3.1)
    opening_balance         NUMERIC(18,2) NOT NULL DEFAULT 0,
    opening_balance_date    DATE,
    net_worth_backfilled_at TIMESTAMPTZ,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ─── cards ───────────────────────────────────────────────
DO $$ BEGIN CREATE TYPE card_type AS ENUM ('debit', 'credit'); EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN CREATE TYPE bank_type AS ENUM (
    'garantiBbva','vakifbank','halkbank','isbank','yapikredi','akbank',
    'ziraatbank','denizbank','finansbank','teb','sekerbank','ingbank',
    'hsbc','kuveytturk','albaraka','other'
); EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE TABLE IF NOT EXISTS cards (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id          UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    last_four_digits TEXT NOT NULL CHECK (char_length(last_four_digits) = 4),
    bank             bank_type NOT NULL DEFAULT 'other',
    card_type        card_type NOT NULL DEFAULT 'debit',
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_cards_user ON cards(user_id, created_at DESC);

-- ─── transactions ────────────────────────────────────────
DO $$ BEGIN CREATE TYPE tx_type AS ENUM ('income', 'expense'); EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE TABLE IF NOT EXISTS transactions (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    amount     NUMERIC(18,2) NOT NULL CHECK (amount >= 0),
    type       tx_type NOT NULL,
    category   TEXT NOT NULL DEFAULT 'other',
    note       TEXT,
    card_id    UUID REFERENCES cards(id) ON DELETE SET NULL,
    date       TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_tx_user_date ON transactions(user_id, date DESC);
CREATE INDEX IF NOT EXISTS idx_tx_user_type ON transactions(user_id, type);

-- ─── goals (hedef birikimler) ────────────────────────────
CREATE TABLE IF NOT EXISTS goals (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id        UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name           TEXT NOT NULL,
    icon           TEXT NOT NULL DEFAULT 'savings',
    target_amount  NUMERIC(18,2) NOT NULL CHECK (target_amount > 0),
    current_amount NUMERIC(18,2) NOT NULL DEFAULT 0 CHECK (current_amount >= 0),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_goals_user ON goals(user_id, created_at DESC);

-- ─── goal_contributions (hedefe ekleme/çekme hareketleri) ─
CREATE TABLE IF NOT EXISTS goal_contributions (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    goal_id    UUID NOT NULL REFERENCES goals(id) ON DELETE CASCADE,
    user_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    amount     NUMERIC(18,2) NOT NULL,
    note       TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_goal_contrib_goal ON goal_contributions(goal_id, created_at DESC);

-- ─── assets ──────────────────────────────────────────────
DO $$ BEGIN CREATE TYPE asset_tx_type AS ENUM ('buy', 'sell'); EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE TABLE IF NOT EXISTS assets (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id          UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    type             TEXT NOT NULL,
    quantity         NUMERIC(18,6) NOT NULL CHECK (quantity > 0),
    buy_price        NUMERIC(18,2) NOT NULL,
    transaction_type asset_tx_type NOT NULL DEFAULT 'buy',
    date             TIMESTAMPTZ NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_assets_user_date ON assets(user_id, date);
CREATE INDEX IF NOT EXISTS idx_assets_user_type ON assets(user_id, type);

-- ─── asset_lot_sales (lot bazlı satış defteri, mimari.md 2.2b) ─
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

-- ─── net_worth_snapshots (mimari.md 3.2) ─────────────────
CREATE TABLE IF NOT EXISTS net_worth_snapshots (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id        UUID          NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    month_key      CHAR(7)       NOT NULL,
    captured_at    TIMESTAMPTZ   NOT NULL,
    is_final       BOOLEAN       NOT NULL DEFAULT FALSE,
    source         VARCHAR(16)   NOT NULL DEFAULT 'live',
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

-- ─── market_rate_history (global kur cache'i, mimari.md 3.3) ─
CREATE TABLE IF NOT EXISTS market_rate_history (
    rate_date     DATE PRIMARY KEY,
    usd_try       NUMERIC(18,6) NOT NULL,
    eur_try       NUMERIC(18,6) NOT NULL,
    gold_gram_try NUMERIC(18,6) NOT NULL,
    fetched_at    TIMESTAMPTZ   NOT NULL DEFAULT now()
);

-- ─── recurring_payments ──────────────────────────────────
CREATE TABLE IF NOT EXISTS recurring_payments (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title      TEXT NOT NULL,
    amount     NUMERIC(18,2) NOT NULL,
    type       tx_type NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_recur_user ON recurring_payments(user_id, created_at DESC);

-- ─── ai_insights ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS ai_insights (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id      UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind         VARCHAR(24) NOT NULL DEFAULT 'spending',
    date_key     TEXT NOT NULL,
    insights     JSONB NOT NULL,
    generated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_ai_user_kind_date UNIQUE (user_id, kind, date_key)
);

-- ─── push_subscriptions ──────────────────────────────────
CREATE TABLE IF NOT EXISTS push_subscriptions (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    onesignal_player_id TEXT NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, onesignal_player_id)
);

-- ─── refresh_tokens (logout/refresh iptali için ek tablo) ─
CREATE TABLE IF NOT EXISTS refresh_tokens (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    jti        TEXT NOT NULL UNIQUE,
    revoked    INTEGER NOT NULL DEFAULT 0,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_refresh_user ON refresh_tokens(user_id);
