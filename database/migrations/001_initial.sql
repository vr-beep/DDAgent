-- Initial database schema for Dobry Dom bot

-- SCHEMA MIGRATIONS (must be first)
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ROOMS
CREATE TABLE rooms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    rent_amount INTEGER NOT NULL,  -- Cents
    is_active BOOLEAN NOT NULL DEFAULT 1,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_rooms_active ON rooms(is_active) WHERE is_active = 1;

-- RESIDENTS
CREATE TABLE residents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id INTEGER NOT NULL UNIQUE,
    telegram_username TEXT,
    first_name TEXT,
    last_name TEXT,
    room_id INTEGER REFERENCES rooms(id) ON DELETE SET NULL,
    member_type TEXT NOT NULL DEFAULT 'unknown'
        CHECK (member_type IN ('unknown', 'tenant', 'friend', 'landlord')),
    gender TEXT CHECK (gender IN ('male', 'female', 'unknown')),
    is_active BOOLEAN NOT NULL DEFAULT 1,
    bot_started BOOLEAN NOT NULL DEFAULT 0,
    joined_group_at TIMESTAMP,
    left_group_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_residents_telegram ON residents(telegram_id);
CREATE INDEX idx_residents_room ON residents(room_id) WHERE room_id IS NOT NULL;
CREATE INDEX idx_residents_male_tenants ON residents(is_active, member_type, gender)
    WHERE is_active = 1 AND member_type = 'tenant' AND gender = 'male';

-- ADMINS
CREATE TABLE admins (
    telegram_id INTEGER PRIMARY KEY,
    added_by INTEGER,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- PAYMENT PERIODS (monthly billing per room)
CREATE TABLE payment_periods (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id INTEGER NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
    year INTEGER NOT NULL,
    month INTEGER NOT NULL,
    rent_amount_due INTEGER NOT NULL,      -- Snapshot at billing time
    cleaning_amount_due INTEGER NOT NULL,  -- cleanings × $50
    rent_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (rent_status IN ('pending', 'partial', 'sent', 'confirmed')),
    cleaning_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (cleaning_status IN ('pending', 'partial', 'sent', 'confirmed')),
    rent_paid INTEGER NOT NULL DEFAULT 0,
    cleaning_paid INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (room_id, year, month)
);
CREATE INDEX idx_payment_periods_lookup ON payment_periods(year, month, room_id);

-- PAYMENT TRANSACTIONS (individual payments, supports partial)
CREATE TABLE payment_transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    payment_period_id INTEGER NOT NULL REFERENCES payment_periods(id) ON DELETE CASCADE,
    paid_by_resident_id INTEGER REFERENCES residents(id) ON DELETE SET NULL,
    payment_type TEXT NOT NULL CHECK (payment_type IN ('rent', 'cleaning', 'both')),
    amount INTEGER NOT NULL,  -- Cents
    image_file_id TEXT,       -- Telegram file_id
    status TEXT NOT NULL DEFAULT 'sent'
        CHECK (status IN ('sent', 'confirmed', 'rejected')),
    confirmed_by_admin_id INTEGER REFERENCES admins(telegram_id),
    confirmed_at TIMESTAMP,
    notes TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_transactions_period ON payment_transactions(payment_period_id);
CREATE INDEX idx_transactions_pending ON payment_transactions(status) WHERE status = 'sent';

-- GARBAGE ASSIGNMENTS
CREATE TABLE garbage_assignments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    resident_id INTEGER NOT NULL REFERENCES residents(id) ON DELETE CASCADE,
    assigned_date DATE NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'notified', 'completed')),
    notified_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_garbage_date ON garbage_assignments(assigned_date);

-- SETTINGS (key-value store)
CREATE TABLE settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- CONVERSATION STATE (ephemeral, auto-cleanup)
CREATE TABLE conversation_state (
    resident_id INTEGER PRIMARY KEY REFERENCES residents(id) ON DELETE CASCADE,
    state TEXT NOT NULL,
    data TEXT,  -- JSON
    started_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP NOT NULL
);
CREATE INDEX idx_conversation_expires ON conversation_state(expires_at);

-- AUDIT LOG
CREATE TABLE audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    admin_id INTEGER,
    action TEXT NOT NULL,  -- 'room.create', 'payment.confirm'
    entity_type TEXT NOT NULL,
    entity_id INTEGER,
    changes TEXT  -- JSON: {"field": {"old": x, "new": y}}
);
CREATE INDEX idx_audit_timestamp ON audit_log(timestamp);
CREATE INDEX idx_audit_entity ON audit_log(entity_type, entity_id);

-- TRIGGERS for auto-update updated_at
CREATE TRIGGER rooms_updated_at AFTER UPDATE ON rooms
BEGIN UPDATE rooms SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id; END;

CREATE TRIGGER residents_updated_at AFTER UPDATE ON residents
BEGIN UPDATE residents SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id; END;

CREATE TRIGGER payment_periods_updated_at AFTER UPDATE ON payment_periods
BEGIN UPDATE payment_periods SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id; END;

CREATE TRIGGER settings_updated_at AFTER UPDATE ON settings
BEGIN UPDATE settings SET updated_at = CURRENT_TIMESTAMP WHERE key = NEW.key; END;

-- DEFAULT SETTINGS
INSERT INTO settings (key, value) VALUES
    ('last_garbage_resident_id', '0'),
    ('reminder_days_after_5th', '7,10,15'),
    ('cleaning_reference_date', '2025-01-14'),
    ('cleaning_cost_cents', '5000'),
    ('max_followup_reminders', '5');
