# Use Case Specifications

## UC-1: Set Up Reminder Bot

**Goal:** Landlord configures the bot for their house group so that scheduled reminders begin firing.

**Primary Actor:** Landlord

**Secondary Actor:** Telegram API (delivers messages, handles callbacks)

**Preconditions:**
1. Landlord has a Telegram group chat for the house.
2. Bot is not yet a member of that group.

**Assumption:** Landlord has received a link to the bot (e.g. t.me/DobryDomBot).

**Trigger:** Landlord adds the bot to the group chat.

**Primary Flow:**

| Step | Actor / System | Action |
|------|---------------|--------|
| 1 | Landlord | Adds bot to the group chat |
| 2 | System | Detects addition via `my_chat_member` event, identifies who added the bot, verifies they are a Telegram group admin |
| 3 | System | Creates group record, registers landlord as admin, posts to group: "Привет! Я бот напоминаний." |
| 4 | System | Sends DM to landlord: "Давайте настроим напоминания. Когда следующая уборка? Напишите день и месяц, например: 15 марта" |
| 5 | Landlord | Types day and month, e.g. `15 марта` |
| 6 | System | Replies in DM: "Следующая уборка: 15 марта. Каждый второй вторник я напомню в группу про уборку. Всё верно?" Displays buttons: "Да", "Изменить дату" |
| 7 | Landlord | Taps "Да" |
| 8 | System | Saves date and timezone, creates 4 default reminders in the `reminders` table, marks group as `setup_complete=1`. Replies in DM (see message below) |

**Setup confirmation message (step 8):**

```
Всё настроено! Буду напоминать в группу:

🧹 Уборка — каждый второй вторник
   ближайшая: 15 марта, 09:00

🗑 Вынос баков — каждую среду
   ближайший: 18 марта, 08:00

💰 Оплата аренды — 2-го и 5-го числа
   ближайшая: 2 апреля, 10:00

Хотите добавить ещё?
[Добавить напоминание]
```

Next fire dates are computed on the fly via a shared utility function `get_next_fire_date(reminder, now)`. The same function is used in `/listreminders` and `/settings` displays.

**Alternative Flows:**
- **6a.** Landlord taps "Изменить дату" -- Flow returns to step 4.

**Exception Flows:**
- **2a.** Person who added bot is not a group admin -- System posts to group: "Попросите администратора группы добавить бота." Use case ends.
- **2b.** Group already set up (`setup_complete=1`) -- System posts to group: "Привет! Я бот напоминаний." No setup wizard triggered. Reminders continue as before.
- **2c.** Group exists but `setup_complete=0` (setup was interrupted) -- System resumes wizard from where it left off, sends DM to the admin who originally started setup.
- **4a.** Landlord has never started a DM with the bot -- System cannot deliver DM. System posts in group: "Не могу написать в ЛС. Напишите мне /start в личные сообщения." System schedules one follow-up after 24 hours with button "Начать настройку" (links to bot DM). If still no response, stops. Landlord can always send any message to the bot DM to resume.
- **5c.** Unparseable date or bare number without month -- System replies in DM: "Напишите день и месяц, например: 15 марта или 15 апреля." Flow returns to step 4.
- **DM fallback.** If a registered admin sends any message to the bot DM outside of an active wizard, system replies with a list of available commands: /setup, /settings, /addreminder, /listreminders, /removereminder, /reset.
- **Reset.** Admin sends `/reset` in bot DM -- System deletes the group record, all reminders, and admin records for this group from the DB. Replies: "Всё удалено. Добавьте бота в группу заново, чтобы начать с нуля." Use case ends. This is for testing and re-setup purposes.

**Default reminders created at step 8:**

| name | text | schedule_type | schedule_day | schedule_time |
|------|------|--------------|-------------|--------------|
| Уборка | Сегодня уборка! | biweekly | 1 (Tue) | 09:00 |
| Баки | Сегодня баки! | weekly | 2 (Wed) | 08:00 |
| Оплата | Напоминаю об оплате аренды | monthly | 2 | 10:00 |
| Оплата | Напоминаю об оплате аренды | monthly | 5 | 10:00 |

All 4 rows have `type = 'system'` and `active = 1`. The "Уборка" row uses the landlord's date as `reference_date`.

**Postconditions:**
- **Success guarantee:** Group record exists with `setup_complete=1`. 4 default reminders exist in the `reminders` table. Landlord is registered as admin. The scheduler will pick up these reminders on their next matching day.
- **Minimal guarantee:** If setup is abandoned mid-wizard or bot restarts, group record exists with `setup_complete=0` and no reminders are created. Landlord can resume by re-adding the bot or sending `/setup` in DM.

---

## UC-2: Change Bot Settings

**Goal:** Landlord updates the cleaning reference date, timezone, or admin list after initial setup.

**Primary Actor:** Landlord (admin)

**Preconditions:**
1. Group setup is complete (`setup_complete=1`).
2. Landlord is registered as admin for this group.

**Trigger:** Landlord sends `/settings` in bot DM.

**Primary Flow:**

| Step | Actor / System | Action |
|------|---------------|--------|
| 1 | Landlord | Sends `/settings` in bot DM |
| 2 | System | Verifies sender is admin, replies with current settings: "Текущие настройки: Следующая уборка: 15 марта." Displays inline buttons: "Изменить дату уборки", "Добавить администратора", "Отмена" |
| 3 | Landlord | Taps one of the buttons |
| 4 | System | Asks for new value (date or admin's Telegram username) with "Отмена" button |
| 5 | Landlord | Provides new value or taps "Отмена" |
| 6 | System | Validates, saves, confirms: "Дата уборки обновлена. Следующая: 22 апреля." |

**Alternative Flows:**
- **3a.** Landlord taps "Добавить администратора" -- System asks: "Перешлите сообщение от нового администратора или введите username." Landlord provides info. System adds admin, confirms: "Администратор добавлен." Flow ends.
- **5a.** Landlord taps "Отмена" at any step -- System replies: "Отменено." Use case ends, old settings preserved.

**Exception Flows:**
- **2a.** Sender is not admin -- System replies: "Только администратор может менять настройки." Use case ends.
- **5b.** Invalid value (bad date format, unknown username) -- System replies with error and "Отмена" button. Flow returns to step 4.

**Postconditions:**
- **Success guarantee:** Updated value is saved. For cleaning date, the `reference_date` on the Уборка reminder is updated. Future cleaning reminders use the new date. Change is confirmed to landlord in DM only (tenants are not notified).
- **Minimal guarantee:** Old settings remain if landlord cancels or abandons the flow.
