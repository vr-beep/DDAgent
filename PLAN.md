# Dobry Dom Coliving Bot - Implementation Plan

## Overview
Telegram bot for automating coliving operations: payment reminders, cleaning cost calculations, garbage duty assignments, and payment tracking. Runs in background with minimal communication.

## Tech Stack
- **Language**: Python 3.11+
- **Telegram**: python-telegram-bot v21+ (with ConversationHandler for multi-step flows)
- **LLM**: OpenAI `gpt-4o-mini` (cheapest with vision - $0.15/1M tokens)
- **Database**: SQLite with aiosqlite (WAL mode for concurrency)
- **Logging**: structlog (structured JSON logs)
- **Messages**: Russian
- **Timezone**: PST

## Project Structure
```
DDAgent/
├── .env.example
├── .gitignore
├── requirements.txt
├── data/
│   └── import.csv           # Initial data import (rooms, tenants)
├── config/
│   └── settings.py          # Validated configuration
├── database/
│   ├── db.py                # Connection + WAL mode setup
│   ├── migrate.py           # Migration runner
│   └── migrations/
│       ├── 001_initial.sql
│       └── 002_add_audit_log.sql
├── bot/
│   ├── main.py              # Entry point
│   ├── handlers/
│   │   ├── admin.py         # Admin commands
│   │   ├── members.py       # ChatMemberHandler for new members
│   │   ├── garbage.py       # /myduty
│   │   ├── payments.py      # ConversationHandler for payment flow
│   │   └── onboarding.py    # /start, welcome messages
│   ├── jobs/
│   │   ├── scheduler.py     # Job wrapper with retry logic
│   │   ├── monthly_schedule.py
│   │   ├── payment_reminder.py
│   │   ├── garbage_reminder.py
│   │   ├── payment_followup.py
│   │   └── admin_verify_reminder.py
│   ├── services/            # Business logic
│   │   ├── resident_service.py
│   │   ├── rotation_service.py
│   │   ├── calendar_service.py
│   │   ├── payment_service.py
│   │   └── openai_service.py
│   └── repositories/        # Database access (separated from services)
│       ├── base.py
│       ├── room_repository.py
│       ├── resident_repository.py
│       ├── payment_repository.py      # payment_periods + payment_transactions
│       ├── garbage_repository.py
│       └── settings_repository.py
└── utils/
    ├── messages.py          # Russian templates
    └── logging.py           # structlog setup
```

## Database Schema

**Design principles:**
- Money stored as INTEGER cents (no float rounding errors)
- All tables have `created_at`, `updated_at`
- Triggers auto-update `updated_at`
- Indexes optimized for common queries

### Tables Overview

| Table | Purpose |
|-------|---------|
| `rooms` | Billing units with rent amount |
| `residents` | All group members (tenants, friends, landlords) |
| `admins` | Users who can run admin commands |
| `payment_periods` | Monthly billing cycle per room |
| `payment_transactions` | Individual payment records (supports partial) |
| `garbage_assignments` | Who's assigned to which Wednesday |
| `settings` | Key-value config store |
| `conversation_state` | Ephemeral conversation data (separate from residents) |
| `audit_log` | All admin actions with JSON changes |
| `schema_migrations` | Track applied migrations |

### Full Schema

```sql
-- PRAGMA settings (run on every connection)
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
PRAGMA busy_timeout=5000;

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

-- SCHEMA MIGRATIONS
CREATE TABLE schema_migrations (
    version INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- TRIGGERS for auto-update updated_at
CREATE TRIGGER rooms_updated_at AFTER UPDATE ON rooms
BEGIN UPDATE rooms SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id; END;

CREATE TRIGGER residents_updated_at AFTER UPDATE ON residents
BEGIN UPDATE residents SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id; END;

CREATE TRIGGER payment_periods_updated_at AFTER UPDATE ON payment_periods
BEGIN UPDATE payment_periods SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id; END;
```

### Default Settings
```sql
INSERT INTO settings (key, value) VALUES
    ('last_garbage_resident_id', '0'),
    ('reminder_days_after_5th', '7,10,15'),
    ('cleaning_reference_date', '2025-01-14'),
    ('cleaning_cost_cents', '5000');
```

**Initial data import:** CSV file (`data/import.csv`) → SQLite via `/import` command

## Scheduled Jobs

| Job | Schedule | Action | Channel |
|-----|----------|--------|---------|
| Monthly schedule | Last day of month, 18:00 | Post cleaning cost + garbage duty schedule for next month | **Group** |
| Payment reminder | 2nd of month, 10:00 | Friendly reminder to pay rent | **Group** |
| Garbage duty reminder | Every Wednesday, 11:00 | DM assigned person: "Сегодня баки твои" | Private DM |
| Payment follow-up | Configurable (e.g., 7th, 10th) | DM tenants still unpaid | Private DM |
| Admin verify reminder | 3 days after payment sent | Remind admin to check bank | Private DM to admin |

**Retry logic:**
- Jobs wrapped in `scheduler.py` with try/catch
- On failure: retry up to 3 times with 1-hour delay
- After 3 failures: notify admin via DM
- Admin can manually trigger with `/forceschedule`

## Core Features

### 1. Payment Tracking & Reminders

**Group reminder (2nd of month):**
```
Ребята, напоминаю что сегодня {date}, можно смело оплачивать аренду за следующий месяц. И отправлять скриншоты оплаты @{admin}. Спасибо ✨
```

**Payment confirmation flow (Private DM):**

Uses `ConversationHandler` with states:
```
WAITING_IMAGE → WAITING_AMOUNT → WAITING_TYPE → DONE
```

1. Tenant sends payment confirmation image to bot
2. Bot uses `gpt-4o-mini` Vision to read amount from image
   - **If fails:** "Не смог распознать сумму. Напиши сумму платежа:" → `WAITING_AMOUNT`
3. Bot checks against expected amounts (room rent + cleaning)
4. Bot asks: "Это оплата за аренду / уборку / оба?" [Аренда] [Уборка] [Оба] → `WAITING_TYPE`
5. Tenant confirms
6. **If partial payment:** "Принято $X. Остаток: $Y. Пришли остаток когда оплатишь"
   - **If full:** "Спасибо!"
7. Bot stores `image_file_id` and marks payment as "sent" (or "partial")
8. Bot notifies admin + forwards image: "@username оплатил аренду $X"
9. Admin verifies → `/confirm` → Bot replies: "Получено!"

**Conversation timeout:** 30 minutes. If no response, reset to initial state.

**Edge cases:**
- User sends new image mid-flow → restart flow with new image
- User types gibberish → "Не понял. Нажми кнопку или отправь /cancel"

**Follow-up reminders (Private DM):**
- Configurable days after 5th (e.g., 7th, 10th, 15th)
- Private DM to unpaid tenants only

### 2. Cleaning Cost Calculation
- Config: reference cleaning date (e.g., 2025-01-14) + $50 per cleaning per room
- Calculate cleaning Tuesdays in upcoming month (every 2 weeks from reference)
- Formula: number_of_cleanings × $50 = amount per room
- Auto-create cleaning payment records for each room
- (Included in monthly schedule message)

### 3. Garbage Duty Assignment
- Only **male tenants** are eligible for garbage duty
- **Round-robin rotation** - keeps track of last assigned person, continues from there
- At end of month: calculate all Wednesdays in next month
- Assign each Wednesday to next male tenant in rotation
- Store assignments in database (can be swapped later via `/swap`)

**Example:** 3 male tenants (Ivan → Petro → Sergey), January has 4 Wednesdays:
- 8 янв → Ivan
- 15 янв → Petro
- 22 янв → Sergey
- 29 янв → Ivan (rotation continues)

### 4. Monthly Schedule (end of month message)
One combined message posted to group on last day of month.

**Tone:** Friendly, casual with emojis. GPT-4 generates contextual greeting (seasonal where appropriate).

**Content:**
- Garbage duty schedule (all Wednesdays with assigned names)
- Cleaning count + amount per room

**Example message:**
```
Всем привет и с наступающим 🎄

Прикрепляю расписание закатывания баков на январь:
• 8 янв - @Ivan
• 15 янв - @Petro
• 22 янв - @Sergey
• 29 янв - @Ivan

По уборкам в январе будет 3, за уборку $150 💸
```

### 5. Member Management
- Detect new members via ChatMemberHandler
- GPT-4 infers gender from Slavic names (confidence > 0.8)
- Admin classifies member type: `/classify <id> tenant|friend|landlord`
- Admin assigns tenant to room: `/assignroom <id> <room_name>`
- Admin can override gender: `/setgender <id> male|female`
- Track when members leave/removed from group

### 6. Onboarding (Bot DM Limitation)
**Problem:** Bot can't DM users who haven't started chat first.

**Solution:**
1. When new member added to group → Bot sends welcome in group:
   ```
   Привет @username! Напиши мне в личку /start чтобы получать напоминания об оплате 😊
   ```
2. When admin first adds bot to group → Welcome message:
   ```
   Привет! Я бот Dobry Dom. Чтобы я мог отправлять личные напоминания, каждому нужно написать мне /start в личку.
   ```
3. Track who has started bot (`bot_started` flag in residents)

## Admin Commands
**Security:** Only users in `admins` table can run these commands.

**Room management:**
- `/addroom <name> <rent>` - Add new room (e.g., `/addroom "Room A" 2200`)
- `/removeroom <name>` - Remove room (fails if has active tenants)
- `/listrooms` - Show all rooms with rent and tenants
- `/setrent <room_name> <amount>` - Update room rent

**Tenant management:**
- `/classify <telegram_id> tenant|friend|landlord` - Set member type
- `/setgender <telegram_id> male|female` - Set gender
- `/assignroom <telegram_id> <room_name>` - Assign tenant to room
- `/removetenant <telegram_id>` - Mark tenant as inactive
- `/listtenants` - Show active tenants with rooms
- `/listunclassified` - Show pending classifications

**Payments:**
- `/confirm @username rent|cleaning|both` - Confirm pending payment
- `/paid <room_name> rent|cleaning|both` - Manually mark room as paid
- `/pending` - Show all pending payments
- `/unpaid` - Show rooms that haven't paid this month
- `/history <room_name>` - Show payment history for room

**Schedule & System:**
- `/garbagequeue` - Show rotation order
- `/forceschedule` - Manually trigger monthly schedule (retry if missed)
- `/addadmin <telegram_id>` - Add admin
- `/setreminders <days>` - Set follow-up reminder days (e.g., "7,10,15")
- `/import` - Import data from CSV file (`data/import.csv`)
- `/status` - Health check (uptime, pending payments, next job, last errors)

## User Commands (Private chat with bot)
- `/start` - Start bot (required for DMs to work)
- `/cancel` - Cancel current payment flow
- Send payment confirmation image → Bot reads and processes
- `/mystatus` - Check my payment status for current month
- `/myduty` - Check my scheduled garbage duties this month

## Message Templates (Short & Casual)

| Trigger | Message |
|---------|---------|
| Tenant sends payment screenshot | "Спасибо!" |
| Admin confirms payment | "Получено!" |
| Wednesday garbage reminder (DM) | "Сегодня баки твои" or "Напоминаю)" |

## Configuration (.env)
```
TELEGRAM_BOT_TOKEN=xxx
GROUP_CHAT_ID=-100xxx
OPENAI_API_KEY=sk-xxx
OPENAI_MODEL=gpt-4o-mini
CLEANING_REFERENCE_DATE=2025-01-14
CLEANING_COST_USD=50
TIMEZONE=America/Los_Angeles
INITIAL_ADMIN_ID=xxx
DATABASE_PATH=./data/dobrydom.db
LOG_LEVEL=INFO
CONVERSATION_TIMEOUT_MINUTES=30
```

**Validation on startup:** Settings class validates all required env vars and types.

## Implementation Order

### Phase 1: Foundation
1. **Project setup**: requirements.txt, .env.example, .gitignore
2. **Config**: settings.py with validation
3. **Logging**: structlog setup
4. **Database**: migrations system, initial schema, WAL mode
5. **Bot skeleton**: main.py with Application setup

### Phase 2: Data Layer
6. **Repositories**: base, room, resident, payment repositories
7. **CSV import**: `/import` command for initial data

### Phase 3: Core Services
8. **Services**: calendar_service, resident_service, rotation_service, payment_service
9. **OpenAI integration**: gpt-4o-mini for gender + vision

### Phase 4: Scheduled Jobs
10. **Scheduler**: job wrapper with retry logic
11. **Group jobs**: monthly_schedule, payment_reminder
12. **Private DM jobs**: garbage_reminder, payment_followup, admin_verify_reminder

### Phase 5: Handlers
13. **Onboarding**: /start, welcome messages
14. **Member detection**: ChatMemberHandler
15. **Payment handler**: ConversationHandler with states + timeout
16. **Admin commands**: all commands + /status
17. **User commands**: mystatus, myduty

### Phase 6: Testing
18. **Unit tests**: services, repositories, calendar logic
19. **Integration tests**: handlers, conversation flows
20. **E2E tests**: full payment flow, monthly schedule

### Phase 7: Deployment
21. **Deployment**: systemd service or Docker

## Key Files to Create

**Foundation:**
1. `requirements.txt` - Dependencies
2. `config/settings.py` - Validated configuration
3. `utils/logging.py` - structlog setup
4. `database/db.py` - Connection + WAL mode
5. `database/migrate.py` - Migration runner
6. `database/migrations/001_initial.sql` - Schema

**Data Layer:**
7. `bot/repositories/base.py` - Base repository class
8. `bot/repositories/payment_repository.py` - Payment DB access

**Services:**
9. `bot/services/calendar_service.py` - Date calculations
10. `bot/services/payment_service.py` - Payment business logic
11. `bot/services/openai_service.py` - gpt-4o-mini integration

**Jobs:**
12. `bot/jobs/scheduler.py` - Retry wrapper
13. `bot/jobs/monthly_schedule.py` - End of month schedule

**Handlers:**
14. `bot/handlers/payments.py` - ConversationHandler for payments
15. `bot/handlers/admin.py` - Admin commands
16. `bot/handlers/onboarding.py` - /start and welcome

**Other:**
17. `bot/main.py` - Entry point
18. `utils/messages.py` - Russian templates
19. `data/import.csv` - Initial data template
