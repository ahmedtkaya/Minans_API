-- Minans PostgreSQL şeması (backend.md Bölüm 4).
-- AUTO_CREATE_TABLES=0 ise bu dosyayı elle uygulayın: psql "$DATABASE_URL" -f db/schema.sql

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ─── users ───────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS users (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    first_name    TEXT NOT NULL,
    last_name     TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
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
    date_key     TEXT NOT NULL,
    insights     JSONB NOT NULL,
    generated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, date_key)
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
