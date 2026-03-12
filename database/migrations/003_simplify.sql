-- Unified reminders table for all scheduled notifications

CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
    type TEXT NOT NULL DEFAULT 'system' CHECK (type IN ('system', 'custom')),
    name TEXT NOT NULL,
    text TEXT NOT NULL,
    schedule_type TEXT NOT NULL CHECK (schedule_type IN ('daily', 'weekly', 'monthly', 'biweekly', 'date')),
    schedule_day INTEGER,
    schedule_time TEXT NOT NULL DEFAULT '10:00',
    reference_date TEXT,
    active BOOLEAN NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_reminders_group ON reminders(group_id);
CREATE INDEX idx_reminders_active ON reminders(group_id, active);
