# Custom Reminders via Google Sheets

**Date:** 2026-03-11
**Status:** Approved

## Problem

Landlord wants to add custom notifications (set it and forget it). Editing reminders in a Telegram chat conversation is painful for 10+ items. A spreadsheet is familiar, editable from phone, and shows everything at a glance.

## Solution

Google Sheet as the config source for reminders. Bot syncs Sheet → SQLite DB. Landlord edits the sheet, runs `/sync` to apply changes.

## Google Sheet Format

One sheet per group, created by the bot. Columns:

| ID | Message | Freq | Interval | Day | Start | Time | Active |
|----|---------|------|----------|-----|-------|------|--------|
| 1 | Уборка квартиры | weeks | 2 | — | 2026-03-01 | 10:00 | yes |
| 2 | Оплата аренды | monthly | 1 | 1 | — | 10:00 | yes |
| 3 | Показания счётчиков | monthly | 1 | 25 | — | 12:00 | yes |
| 4 | Проверка фильтра воды | months | 3 | — | 2026-03-01 | 09:00 | yes |
| 5 | Продление страховки | date | — | 2026-06-15 | — | 10:00 | yes |

**Column definitions:**

- **ID** — integer, assigned by landlord. Stable row identity for upserts.
- **Message** — reminder text sent to group chat.
- **Freq** — dropdown: `daily`, `weekly`, `monthly`, `weeks`, `months`, `date`.
- **Interval** — integer. E.g., 2 for "every 2 weeks". Null for daily/date.
- **Day** — day of week (Mon,Wed,Fri) for weekly, day of month (1-31) for monthly, target date (ISO) for one-shot. Null for daily.
- **Start** — anchor date for "every N" cycles. Required for weeks/months freq.
- **Time** — HH:MM fire time.
- **Active** — yes/no. Disable without deleting.

**Timezone** stored once in group settings (not per-row).

## SQLite Schema

New migration adds to existing `reminders` table or replaces it:

```sql
CREATE TABLE custom_reminders (
    id            INTEGER PRIMARY KEY,  -- from sheet ID column
    group_id      INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
    message       TEXT NOT NULL,
    freq          TEXT NOT NULL CHECK(freq IN ('daily','weekly','monthly','weeks','months','date')),
    interval_val  INTEGER,
    interval_unit TEXT CHECK(interval_unit IN ('days','weeks','months') OR interval_unit IS NULL),
    day_of_week   TEXT,
    day_of_month  INTEGER CHECK(day_of_month BETWEEN 1 AND 31 OR day_of_month IS NULL),
    target_date   TEXT,
    start_date    TEXT,
    fire_time     TEXT NOT NULL,
    active        INTEGER NOT NULL DEFAULT 1,
    last_fired_at TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX idx_custom_reminders_group ON custom_reminders(group_id);
CREATE INDEX idx_custom_reminders_active ON custom_reminders(active, group_id);
```

**Key rule:** `last_fired_at` lives only in DB, never in the sheet. Sheet is config, DB is state.

## Data Flow

```
Sheet (config) --/sync or nightly--> DB (runtime) --ReminderJob--> Telegram group
```

One direction only. Bot never writes config back to the sheet.

**Single exception:** one-time seed when sheet is first created (DB → Sheet).

## Sync Flow

Two triggers, same logic:

1. **`/sync` command** — landlord runs manually after editing sheet.
2. **Nightly cron** — safety net, runs once at 3:00 AM.

```
/sync or nightly cron
        |
        v
Fetch sheet via Google Sheets API
        |
        v
Hash full sheet content
        |
Same as last hash? → skip, reply "No changes"
        |  (changed)
        v
Parse row by row:
  - Valid → upsert into DB by ID (preserve last_fired_at)
  - Invalid → collect error (row number + reason)
  - ID in DB but missing from sheet → soft-delete (active=0)
        |
        v
Reply to landlord:
  "Synced 5 reminders. 1 error: row 4 — invalid Freq value"
```

## Setup & Linking Flow

```
1. Add bot to group → /start → setup wizard (existing flow)
        |
        v
2. Wizard asks cleaning date → creates 4 defaults in DB
   Bot works immediately — no sheet required.
        |
        v
3. Landlord wants custom reminders → /settings → "Подключить таблицу"
        |
        v
4. Bot creates Google Sheet via API, seeds with current DB reminders,
   replies: "Таблица создана! <link>  Редактируйте её, затем /sync"
        |
        v
5. From now on: edit Sheet → /sync (+ nightly auto-sync)
```

**Sheet is optional.** Bot works without one. Sheet unlocks power-user editing.

## Settings Changes

Once a sheet is linked:

- **Remove** "Change cleaning date" from `/settings` — sheet owns all schedule config.
- **Add** "Подключить таблицу" button to `/settings`.
- **Keep** add admin, view status in `/settings`.

The 4 hardcoded `_SYSTEM_DEFAULTS` remain for initial setup (before sheet exists). Once seeded into sheet, sheet owns them.

## Error Handling

### Sync errors

- Invalid `Freq` value → skip row, report: "Строка 3: неизвестный тип расписания"
- Missing required field → skip row, report which field
- Duplicate IDs → reject entire sync with error message
- Empty sheet → reject sync, keep DB as-is

### Google API errors

- API down during `/sync` → "Не удалось подключиться к Google. Попробуйте позже."
- API down during nightly cron → log error, skip, retry next night
- Bot keeps firing from DB regardless — no outage impact

### Sheet access

- Access revoked → `/sync` fails: "Нет доступа к таблице. Проверьте права."
- Sheet deleted → same error, landlord can link a new one via `/settings`

### Schedule edge cases

- `monthly`, Day=31, February → fire on last day of month
- One-shot date in the past → auto-deactivate on sync, warn landlord
- `Interval=0` or negative → reject row
- ID in DB but not in sheet → soft-delete (`active=0`), don't hard-delete
- Re-added ID → reactivates, `last_fired_at` preserved

## New Components

| Component | Role |
|-----------|------|
| `bot/services/sheets_sync.py` | Fetch sheet, parse, validate, upsert |
| `bot/handlers/sync_handler.py` | `/sync` command handler |
| Nightly job in `bot/jobs/` | Calls same sync logic on schedule |
| Migration `005_custom_reminders.sql` | New table + `sheet_url` column on groups |

## Technical Notes

- Google Sheets API via **service account** — bot owns credentials, landlord's sheet is shared with the service account email. No OAuth dance.
- Sheet URL stored in `groups.sheet_url`.
- Google Sheets data validation dropdowns on `Freq` column — set up programmatically when bot creates the sheet.
- Sheet hash stored in DB to skip no-op syncs.
