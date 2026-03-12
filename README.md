# DDAgent Bot

Telegram bot for shared housing groups: **scheduled reminders** with a setup wizard. Multi-tenant — one bot instance serves unlimited groups. Russian UI.

---

## How It Works

### 1. Add Bot to Group

```
Add @YourBot to a Telegram group
        |
        v
Bot posts intro message with setup button
        |
        v
Admin taps "Давайте начнём 👋" → deep-linked to DM
        |
        v
Setup wizard asks:
  "Когда была последняя уборка? (например: 15 марта)"
        |
        v
Bot creates default reminders and confirms in group:
  "Группа настроена! Напоминания активны."
```

**Time: ~30 seconds. No terminal. No config files.**

### 2. Bot Sends Reminders Automatically

The bot checks every 60 seconds for reminders that are due, then posts them to the group chat.

Default reminders created during setup:
| Schedule | Reminder |
|----------|----------|
| Every 2 weeks (from cleaning date) | Cleaning reminder |
| 1st of month, 10:00 | Rent payment reminder |
| 25th of month, 12:00 | Utility meter readings |

### 3. Custom Reminders via Google Sheet

1. `/settings` in DM → "Подключить таблицу" — bot creates a Google Sheet with your current reminders
2. Edit the sheet: add, remove, or modify reminder rows
3. `/sync` to apply changes (also auto-syncs nightly at 3:00 AM)

Requires `GOOGLE_SERVICE_ACCOUNT_FILE` in `.env` (optional — bot works without it).

### 4. Admin Manages Settings

Admins use `/settings` in DM to:
- Link/open Google Sheet for custom reminders
- Change the cleaning reference date (when no sheet linked)
- Add other admins (by username or forwarded message)

---

## Commands

| Command | Where | What it does |
|---------|-------|-------------|
| `/start` | Group | Triggers setup wizard (first time) |
| `/settings` | DM | Configure group settings (admin only) |
| `/sync` | DM | Pull latest changes from Google Sheet |
| `/test` | Group | Fire all reminders now (for testing) |
| `/reset` | Group | Wipe group data and re-run setup |

---

## Setup (Self-Hosted)

```bash
git clone https://github.com/vr-beep/DDAgent.git
cd DDAgent
python3 -m venv venv && source venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env   # Edit with your bot token
./run.sh
```

`.env` needs only:
```
TELEGRAM_BOT_TOKEN=<from @BotFather>
```

Optional settings:
```
DATABASE_PATH=./data/dobrydom.db
LOG_LEVEL=INFO
JSON_LOG_OUTPUT=false
CONVERSATION_TIMEOUT_MINUTES=30

# Google Sheets (for custom reminders)
# GOOGLE_SERVICE_ACCOUNT_FILE=./credentials/service-account.json
```

### Managing the Bot

```bash
./run.sh              # Start (kills old instance if running)
./run.sh stop         # Stop the bot
./run.sh status       # Check if running
./run.sh restart      # Stop + start
./run.sh reset        # Wipe DB + restart (re-triggers setup wizard)
```

---

## Architecture

- **Multi-tenant**: One bot, unlimited groups. Each group has its own admins, reminders, and settings.
- **Stack**: Python 3.11+ / python-telegram-bot / SQLite / structlog
- **Pattern**: Repository + Service layers, fully async
- **Data**: SQLite for runtime, optional Google Sheets for reminder config.

```
bot/
  handlers/     Setup wizard, settings, test commands
  jobs/         ReminderJob — checks and fires due reminders
  repositories/ AdminRepository, GroupRepository, ReminderRepository
  services/     GroupService, SheetsClient, SheetsSyncService, sheet_parser
config/         Pydantic settings from .env
database/       Schema migrations (auto-applied on startup)
utils/          Date parsing, schedule calculation, logging
```

---

## Development

```bash
ruff check .          # Lint
pytest tests/ -v      # Run tests
```

---

**Made for shared living communities**
