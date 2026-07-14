-- Hedefler: varlık-bazlı eski goals tablosunu TL-bazlı hedef birikim modeline geçirir.
-- Eski mekanizma kullanımda olmadığı için tablo yeniden oluşturulur (mevcut satırlar silinir).
-- Uygulama: psql "$DATABASE_URL" -f db/migrations/2026-07-13_goals_savings.sql
--          (veya: python scripts/migrate.py db/migrations/2026-07-13_goals_savings.sql)

BEGIN;

DROP TABLE IF EXISTS goal_contributions;
DROP TABLE IF EXISTS goals CASCADE;

CREATE TABLE goals (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id        UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name           TEXT NOT NULL,
    icon           TEXT NOT NULL DEFAULT 'savings',
    target_amount  NUMERIC(18,2) NOT NULL CHECK (target_amount > 0),
    current_amount NUMERIC(18,2) NOT NULL DEFAULT 0 CHECK (current_amount >= 0),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_goals_user ON goals(user_id, created_at DESC);

CREATE TABLE goal_contributions (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    goal_id    UUID NOT NULL REFERENCES goals(id) ON DELETE CASCADE,
    user_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    amount     NUMERIC(18,2) NOT NULL,
    note       TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_goal_contrib_goal ON goal_contributions(goal_id, created_at DESC);

COMMIT;
