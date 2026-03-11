-- Drop legacy tables no longer used after simplification to reminder bot.
-- Order: children before parents (foreign key dependencies).

DROP TABLE IF EXISTS payment_transactions;
DROP TABLE IF EXISTS payment_periods;
DROP TABLE IF EXISTS garbage_assignments;
DROP TABLE IF EXISTS conversation_state;
DROP TABLE IF EXISTS residents;
DROP TABLE IF EXISTS rooms;
DROP TABLE IF EXISTS audit_log;
DROP TABLE IF EXISTS settings;
