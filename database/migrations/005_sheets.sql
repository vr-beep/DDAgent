-- Add Google Sheets integration columns to groups
ALTER TABLE groups ADD COLUMN sheet_url TEXT;
ALTER TABLE groups ADD COLUMN sheet_hash TEXT;

-- Add sheet sync and firing state to reminders
ALTER TABLE reminders ADD COLUMN sheet_row_id INTEGER;
ALTER TABLE reminders ADD COLUMN last_fired_at TEXT;
ALTER TABLE reminders ADD COLUMN updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP;
ALTER TABLE reminders ADD COLUMN interval_val INTEGER;
