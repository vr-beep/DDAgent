# DDAgent Bot

Telegram bot for managing shared housing: **rent/cleaning payments**, **garbage rotation**, and **tenant management**. Multi-tenant -- one bot instance serves unlimited groups. Russian UI.

---

## User Flows

### 1. Landlord Sets Up a New House

```
Landlord searches @DobryDomBot on Telegram
        |
        v
Adds bot to their house group chat
        |
        v
Bot posts intro message:
  "Привет! Я бот Dobry Dom. Кто владелец?"
  [ Я владелец ]   <-- inline button
        |
        v
Landlord taps "Я владелец"
        |
        v
Bot DMs landlord a setup wizard:
        |
  Q1: "Сколько стоит одна уборка? (например: 50)"
        --> Landlord types: 50
        |
  Q2: "Дата последней уборки (YYYY-MM-DD):"
        --> Landlord types: 2026-03-10
        |
  Q3: "Выберите часовой пояс:"
        [ America/Los_Angeles ]
        [ America/New_York    ]
        [ Europe/Moscow       ]
        [ Europe/Kyiv         ]
        [ Asia/Almaty         ]
        --> Landlord taps one
        |
        v
Bot confirms in DM + group:
  "Бот настроен и готов к работе!"
        |
        v
Landlord adds rooms:
  /addroom "Believe" 2200
  /addroom "Dream" 1800
   -- or --
  /importsheet https://docs.google.com/spreadsheets/d/...
        |
        v
  DONE. Bot is live for this group.
```

**Time: ~2 minutes. No terminal. No .env file. No deploy.**

---

### 2. New Tenant Joins

```
Tenant joins the Telegram group
        |
        v
Tenant sends any message in group
        |
        v
Bot auto-registers them, prompts:
  "@tenant, напиши мне /start в личку"
        |
Bot DMs admin with role buttons:
  "New member: Slava (@slava)"
  [ Believe ] [ Dream ] [ Friend ] [ Landlord ]
        |
        v
Admin taps a room button
        |
        v
Bot assigns room + infers gender (for garbage duty)
  "Assigned to Believe (tenant) [male]"
        |
        v
Tenant writes /start to bot DM
        |
        v
Bot confirms:
  "Привет! Теперь я смогу отправлять напоминания."
        |
        v
  DONE. Tenant is fully onboarded.
```

---

### 3. Tenant Pays Rent

```
Tenant sends payment screenshot to bot DM
        |
        v
Bot processes with AI (OpenAI Vision):
  "Обрабатываю скриншот... ⏳"
        |
  ┌─ Amount detected ──────────┐
  │  "Сумма: $2200"            │
  │  [ Аренда ] [ Уборка ]     │
  │  [      Оба       ]        │
  └────────────────────────────┘
        |  (or manual entry if OCR fails)
        v
Tenant taps "Аренда"
        |
        v
Bot records payment:
  "Принято $2200. Остаток: $0"
        |
Bot forwards to admin:
  "💰 Новый платёж #42
   От: Slava @slava
   Сумма: $2200 (аренда)
   Подтвердить: /confirm 42"
        |
        v
Admin types /confirm 42
        |
        v
  Payment confirmed.
```

---

### 4. Monthly Cycle (Automated)

```
Last day of month, 6pm
        |
        v
Bot posts to EVERY active group:
  "Расписание на апрель:
   🗑 Вывоз мусора:
     • 2 апр - @anton
     • 9 апр - @dmitry
     • 16 апр - @anton
     • 23 апр - @dmitry

   По уборкам будет 2, за уборку $50"
        |
        v
2nd of month, 10am
        |
        v
Bot posts payment reminder:
  "Можно оплачивать аренду за следующий месяц.
   Отправляйте скриншоты @admin."
        |
        v
Every Wednesday, 11am
        |
        v
Bot DMs the assigned person:
  "Сегодня баки твои 🗑️"
        |
        v
Days 7, 10, 15 (configurable)
        |
        v
Bot DMs unpaid tenants:
  "Напоминаю об оплате) Осталось: аренда $2200"
```

---

### 5. Admin Daily Operations

```
/status          → System overview (rooms, tenants, unpaid)
/pending         → Unconfirmed payments
/confirm <id>    → Approve a payment
/unpaid          → Who hasn't paid this month
/listrooms       → All rooms with tenants
/listtenants     → All residents with details
/onboard         → Classify new unassigned members
/addadmin <id>   → Add another admin
```

---

## Quick Reference

### Resident Commands (DM)
| Command | What it does |
|---------|-------------|
| `/start` | Register with bot |
| `/mystatus` | Check payment status |
| `/myduty` | See garbage schedule |
| Send photo | Submit payment proof |

### Admin Commands (Group)
| Command | What it does |
|---------|-------------|
| `/addroom "Name" 2200` | Add room with rent |
| `/importsheet <url>` | Bulk import from Google Sheets |
| `/confirm <id>` | Approve payment |
| `/paid Room rent` | Mark manual payment |
| `/onboard` | Classify new members |
| `/classify <id> tenant` | Set role |
| `/assignroom <id> "Room"` | Assign room |
| `/setgender <id> male` | Set gender (garbage rotation) |
| `/setreminders 7,10,15` | Payment follow-up days |
| `/addadmin <id>` | Add another admin |
| `/status` | System health |
| `/forcemonthly` | Test monthly schedule |

### Automated Jobs
| When | What |
|------|------|
| Last day of month, 6pm | Post next month's schedule to all groups |
| 2nd of month, 10am | Payment reminder in all groups |
| Every Wednesday, 11am | DM garbage duty person |
| Configurable days | Follow-up DMs to unpaid tenants |

---

## Setup (Self-Hosted)

```bash
git clone <repo>
cd DDAgent
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # Edit with your bot token + OpenAI key
./run.sh
```

`.env` only needs 3 values:
```
TELEGRAM_BOT_TOKEN=<from @BotFather>
OPENAI_API_KEY=<your key>
DATABASE_PATH=./data/dobrydom.db
```

Everything else (rooms, tenants, schedules, timezones) is configured per-group through Telegram.

### Running the Bot

Use `run.sh` to manage the bot process. It handles PID tracking, kills stale instances, and cleans up WAL files automatically.

```bash
./run.sh              # Start (kills old instance if running)
./run.sh stop         # Stop the bot
./run.sh status       # Check if bot is running
./run.sh restart      # Stop + start
./run.sh reset        # Wipe DB + restart (re-triggers setup wizard)
```

---

## Architecture

- **Multi-tenant**: One bot instance, unlimited groups. Each group has its own rooms, tenants, schedules, and settings.
- **Stack**: Python 3.11+ / python-telegram-bot / SQLite / OpenAI Vision
- **Data**: All stored locally in SQLite. No cloud dependency beyond Telegram and OpenAI APIs.

---

**Made for shared living communities**
