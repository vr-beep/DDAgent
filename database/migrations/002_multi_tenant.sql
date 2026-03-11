-- Multi-tenant support: add groups table, scope all data by group_id

-- GROUPS table: one row per Telegram group using the bot
CREATE TABLE groups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL UNIQUE,
    name TEXT,
    cleaning_reference_date TEXT NOT NULL DEFAULT '2026-03-10',
    cleaning_cost_cents INTEGER NOT NULL DEFAULT 5000,
    timezone TEXT NOT NULL DEFAULT 'America/Los_Angeles',
    admin_username TEXT NOT NULL DEFAULT 'admin',
    is_active BOOLEAN NOT NULL DEFAULT 1,
    setup_complete BOOLEAN NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_groups_chat_id ON groups(chat_id);

-- Add group_id to rooms
ALTER TABLE rooms ADD COLUMN group_id INTEGER REFERENCES groups(id) ON DELETE CASCADE;
CREATE INDEX idx_rooms_group ON rooms(group_id);
-- Drop old unique constraint on name, replace with per-group unique
-- SQLite doesn't support DROP CONSTRAINT, so we create a unique index instead
CREATE UNIQUE INDEX idx_rooms_name_group ON rooms(name, group_id);

-- Add group_id to residents
ALTER TABLE residents ADD COLUMN group_id INTEGER REFERENCES groups(id) ON DELETE CASCADE;
CREATE INDEX idx_residents_group ON residents(group_id);
-- A person can be in multiple groups, so (telegram_id, group_id) is unique
CREATE UNIQUE INDEX idx_residents_telegram_group ON residents(telegram_id, group_id);

-- Rebuild admins table to support multi-tenant (same person can be admin in multiple groups)
CREATE TABLE admins_new (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id INTEGER NOT NULL,
    group_id INTEGER REFERENCES groups(id) ON DELETE CASCADE,
    added_by INTEGER,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(telegram_id, group_id)
);
INSERT INTO admins_new (telegram_id, group_id, added_by, created_at)
    SELECT telegram_id, NULL, added_by, created_at FROM admins;
DROP TABLE admins;
ALTER TABLE admins_new RENAME TO admins;
CREATE INDEX idx_admins_group ON admins(group_id);

-- Add group_id to settings
-- Settings are now per-group; drop old primary key approach via new table
CREATE TABLE settings_new (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER REFERENCES groups(id) ON DELETE CASCADE,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(group_id, key)
);
INSERT INTO settings_new (group_id, key, value, updated_at)
    SELECT NULL, key, value, updated_at FROM settings;
DROP TABLE settings;
ALTER TABLE settings_new RENAME TO settings;
CREATE INDEX idx_settings_group_key ON settings(group_id, key);

-- Add group_id to garbage_assignments
ALTER TABLE garbage_assignments ADD COLUMN group_id INTEGER REFERENCES groups(id) ON DELETE CASCADE;
CREATE INDEX idx_garbage_group ON garbage_assignments(group_id);

-- Add group_id to audit_log
ALTER TABLE audit_log ADD COLUMN group_id INTEGER REFERENCES groups(id) ON DELETE CASCADE;

-- Add group_id to conversation_state
ALTER TABLE conversation_state ADD COLUMN group_id INTEGER REFERENCES groups(id) ON DELETE CASCADE;

-- Rebuild garbage_assignments to remove UNIQUE on assigned_date (multiple groups = multiple assignments per date)
CREATE TABLE garbage_assignments_new (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    resident_id INTEGER NOT NULL REFERENCES residents(id) ON DELETE CASCADE,
    assigned_date DATE NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'notified', 'completed')),
    notified_at TIMESTAMP,
    group_id INTEGER REFERENCES groups(id) ON DELETE CASCADE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
INSERT INTO garbage_assignments_new (id, resident_id, assigned_date, status, notified_at, group_id, created_at)
    SELECT id, resident_id, assigned_date, status, notified_at, group_id, created_at FROM garbage_assignments;
DROP TABLE garbage_assignments;
ALTER TABLE garbage_assignments_new RENAME TO garbage_assignments;
CREATE INDEX idx_garbage_date ON garbage_assignments(assigned_date);
CREATE INDEX idx_garbage_group_new ON garbage_assignments(group_id);
CREATE UNIQUE INDEX idx_garbage_date_group ON garbage_assignments(assigned_date, group_id);

-- Trigger for groups updated_at
CREATE TRIGGER groups_updated_at AFTER UPDATE ON groups
BEGIN UPDATE groups SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id; END;

-- Trigger for new settings table
CREATE TRIGGER settings_updated_at_new AFTER UPDATE ON settings
BEGIN UPDATE settings SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id; END;
