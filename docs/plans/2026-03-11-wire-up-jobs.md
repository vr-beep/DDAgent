# Wire Up Scheduled Jobs Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Wire all 4 scheduled jobs into `bot/main.py` so reminders actually fire, and fix the 2 runtime bugs in job code.

**Architecture:** Instantiate missing repos/services in `setup_bot()`, create job instances, use existing `JobScheduler` to schedule them based on reminders in DB. Fix `PaymentFollowupJob` missing `group_id` arg. Store admin username during setup.

**Tech Stack:** python-telegram-bot JobQueue, SQLite, existing `JobScheduler` class

---

### Task 1: Fix `PaymentFollowupJob.get_active_tenants()` missing `group_id`

**Files:**
- Modify: `bot/jobs/payment_followup.py:101-114`

**Step 1: Fix the bug**

In `_send_reminders_for_room`, the `room` dict already has a `group_id` field from the payment query. Pass it through:

```python
# line 110: change
tenants = await self.resident_repo.get_active_tenants()
# to
tenants = await self.resident_repo.get_active_tenants(room["group_id"])
```

But we need to verify `room` has `group_id`. Check `payment_service.get_unpaid_rooms` — it's called with `group_id` in `_run_for_group`. Simpler: pass `group_id` as parameter.

Change `_send_reminders_for_room` signature to accept `group_id`:

In `_run_for_group` (line 98):
```python
await self._send_reminders_for_room(room, today, group_id)
```

In `_send_reminders_for_room` (line 101):
```python
async def _send_reminders_for_room(
    self, room: dict[str, Any], today: date, group_id: int
) -> None:
```

Line 110:
```python
tenants = await self.resident_repo.get_active_tenants(group_id)
```

**Step 2: Verify no syntax errors**

Run: `python3 -c "from bot.jobs.payment_followup import PaymentFollowupJob; print('OK')"`

---

### Task 2: Store admin username during setup

**Files:**
- Modify: `bot/handlers/setup.py:256-262` (in `_handle_confirm`)
- Modify: `bot/repositories/group_repository.py` (add `update_admin_username` method if missing)

**Step 1: In `_handle_confirm`, after `mark_setup_complete`, save admin's username**

```python
# After line 261 (mark_setup_complete), add:
admin_user = update.effective_user
admin_username = admin_user.username or admin_user.first_name
await self.group_repo.update_admin_username(group_id, admin_username)
```

**Step 2: Add `update_admin_username` to `GroupRepository`**

Check if method exists first. If not, add:

```python
async def update_admin_username(self, group_id: int, username: str) -> int:
    return await self._update("groups", "id", group_id, {"admin_username": username})
```

**Step 3: Verify**

Run: `python3 -c "from bot.handlers.setup import SetupHandler; print('OK')"`

---

### Task 3: Wire up repos, services, and jobs in `main.py`

**Files:**
- Modify: `bot/main.py`
- Modify: `bot/repositories/__init__.py` (export missing repos)
- Modify: `bot/services/__init__.py` (export missing services)

**Step 1: Add missing exports to `bot/repositories/__init__.py`**

```python
from .base import BaseRepository
from .admin_repository import AdminRepository
from .garbage_repository import GarbageRepository
from .group_repository import GroupRepository
from .payment_repository import PaymentRepository
from .reminder_repository import ReminderRepository
from .resident_repository import ResidentRepository
from .room_repository import RoomRepository
from .settings_repository import SettingsRepository

__all__ = [
    "BaseRepository",
    "AdminRepository",
    "GarbageRepository",
    "GroupRepository",
    "PaymentRepository",
    "ReminderRepository",
    "ResidentRepository",
    "RoomRepository",
    "SettingsRepository",
]
```

**Step 2: Add missing exports to `bot/services/__init__.py`**

```python
from .group_service import GroupService
from .payment_service import PaymentService
from .rotation_service import RotationService

__all__ = [
    "GroupService",
    "PaymentService",
    "RotationService",
]
```

Note: Do NOT export OpenAIService — it requires an API key and is only needed for MonthlyScheduleJob which has other unresolved issues (missing `get_calendar_service`). Skip MonthlyScheduleJob for now.

**Step 3: Wire everything in `main.py`**

After existing repo instantiation, add:

```python
from bot.repositories import (
    AdminRepository,
    GarbageRepository,
    GroupRepository,
    PaymentRepository,
    ReminderRepository,
    ResidentRepository,
    RoomRepository,
    SettingsRepository,
)
from bot.services import GroupService, PaymentService, RotationService
from bot.jobs.scheduler import JobScheduler
from bot.jobs.garbage_reminder import GarbageReminderJob
from bot.jobs.payment_reminder import PaymentReminderJob
from bot.jobs.payment_followup import PaymentFollowupJob
```

In `setup_bot()`, after existing repos:

```python
# Additional repositories
garbage_repo = GarbageRepository(db)
payment_repo = PaymentRepository(db)
resident_repo = ResidentRepository(db)
room_repo = RoomRepository(db)
settings_repo = SettingsRepository(db)

# Additional services
rotation_service = RotationService(
    garbage_repo=garbage_repo,
    resident_repo=resident_repo,
    settings_repo=settings_repo,
)
payment_service = PaymentService(
    payment_repo=payment_repo,
    room_repo=room_repo,
    settings_repo=settings_repo,
    admin_repo=admin_repo,
)
```

**Step 4: Verify imports**

Run: `python3 -c "from bot.main import setup_bot; print('OK')"`

---

### Task 4: Schedule jobs using `JobScheduler`

**Files:**
- Modify: `bot/main.py` — add scheduling after `app` is built

**Step 1: Add job scheduling in `setup_bot()` after handler registration**

```python
# Job scheduling
from datetime import time
from zoneinfo import ZoneInfo

tz = ZoneInfo("America/Los_Angeles")  # default, groups may override

# Get admin IDs for error notifications
admins = await admin_repo.get_all_admin_ids()  # need to check if this method exists

scheduler = JobScheduler(
    app=app,
    timezone="America/Los_Angeles",
    admin_ids=admins,
)

# Garbage reminder — daily at 08:00 (job checks if there's an assignment for today)
garbage_job = GarbageReminderJob(
    bot=app.bot,
    rotation_service=rotation_service,
    garbage_repo=garbage_repo,
    group_repo=group_repo,
)
scheduler.schedule_daily("garbage_reminder", garbage_job.run, time(8, 0, tzinfo=tz))

# Payment reminder — daily at 10:00 (job checks if it's the 2nd or 5th)
payment_job = PaymentReminderJob(
    bot=app.bot,
    group_repo=group_repo,
)
scheduler.schedule_monthly("payment_reminder_2nd", payment_job.run, day=2, run_time=time(10, 0, tzinfo=tz))
scheduler.schedule_monthly("payment_reminder_5th", payment_job.run, day=5, run_time=time(10, 0, tzinfo=tz))

# Payment follow-up — daily at 11:00 (job checks reminder_days setting)
followup_job = PaymentFollowupJob(
    bot=app.bot,
    payment_service=payment_service,
    resident_repo=resident_repo,
    settings_repo=settings_repo,
    group_repo=group_repo,
)
scheduler.schedule_daily("payment_followup", followup_job.run, time(11, 0, tzinfo=tz))
```

Note: Need to check if `admin_repo.get_all_admin_ids()` exists. If not, pass empty list `[]` for now — admin notifications are nice-to-have.

**Step 2: Verify bot starts without errors**

Run: `pkill -f "bot.main"; rm -f data/dobrydom.db data/dobrydom.db-shm data/dobrydom.db-wal && python3 -m bot.main`

Check logs for `job_scheduled_daily` and `job_scheduled_monthly` entries.

---

### Task 5: Smoke test

**Step 1: Restart bot with clean DB**

```bash
pkill -f "bot.main"
rm -f data/dobrydom.db data/dobrydom.db-shm data/dobrydom.db-wal
python3 -m bot.main
```

**Step 2: Verify startup logs show:**
- `bot_configured`
- `job_scheduled_daily` for garbage_reminder
- `job_scheduled_monthly` for payment_reminder_2nd and payment_reminder_5th
- `job_scheduled_daily` for payment_followup

**Step 3: Add bot to test group and complete setup**
- Verify setup message appears
- Complete wizard in DM
- Verify welcome message replaces setup message
- Check DB: `SELECT admin_username FROM groups WHERE id = 1;` — should show actual username

---

## Out of Scope (deferred)

- **MonthlyScheduleJob** — depends on `GroupService.get_calendar_service()` which doesn't exist, plus `OpenAIService` needs API key config. Requires separate design work.
- **`bot_data` persistence** — setup message ID lost on restart. Low priority since fallback sends new message.
- **Reminder count persistence** — `PaymentFollowupJob._reminder_counts` resets on restart. Low priority.
