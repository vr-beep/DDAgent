# Dobry Dom Bot - Test Plan

## QA Review: Requirements Gaps Found

| # | Gap | Risk | Fix |
|---|-----|------|-----|
| 1 | No payment amount validation | Data corruption | Add: amount > 0 |
| 2 | Two people pay same room simultaneously | Race condition | DB transaction lock |
| 3 | No limit on follow-up reminders | Spam forever | Max 5 reminders |
| 4 | OpenAI API down | Bot stuck | 30s timeout + manual fallback |
| 5 | `/confirm` by @username | Duplicate names | Use telegram_id |
| 6 | Garbage duty person removed mid-month | Orphan assignment | Reassign to next |
| 7 | CSV import malformed | Crash | Validate + show errors |

---

## Test Structure

```
tests/
├── conftest.py                    # Shared fixtures
├── unit/
│   ├── test_calendar_service.py
│   ├── test_rotation_service.py
│   ├── test_payment_service.py
│   └── test_openai_service.py
├── integration/
│   ├── test_admin_commands.py
│   ├── test_payment_flow.py
│   ├── test_member_detection.py
│   └── test_scheduled_jobs.py
└── e2e/
    ├── test_full_payment_flow.py
    └── test_monthly_cycle.py
```

---

## Unit Tests

### `test_calendar_service.py`

| Test | Description |
|------|-------------|
| `test_cleaning_tuesdays_jan_2025` | Reference 2025-01-14 → [14, 28] |
| `test_cleaning_tuesdays_feb_2025` | → [11, 25] |
| `test_cleaning_count_matches_dates` | count == len(dates) |
| `test_wednesdays_in_month` | Jan 2025: [1, 8, 15, 22, 29] |
| `test_reference_date_far_past` | 100 weeks ago still works |

### `test_rotation_service.py`

| Test | Description |
|------|-------------|
| `test_round_robin_3_people` | A→B→C→A→B... |
| `test_rotation_continues_across_months` | Last Jan ≠ first Feb |
| `test_rotation_one_person` | Same every week |
| `test_rotation_zero_people` | Raises error |
| `test_person_removed_mid_month` | Reassign remaining |

### `test_payment_service.py`

| Test | Description |
|------|-------------|
| `test_create_payment_period` | Correct amounts |
| `test_create_payment_period_idempotent` | No duplicates |
| `test_record_full_payment` | Status → 'sent' |
| `test_record_partial_payment` | Status → 'partial' |
| `test_two_partials_complete` | Sum = full |
| `test_confirm_payment` | Status → 'confirmed' |
| `test_get_unpaid_rooms` | Only pending/partial |
| `test_negative_payment_rejected` | Validation error |
| `test_zero_payment_rejected` | Validation error |
| `test_payment_inactive_room` | Rejected |

### `test_openai_service.py`

| Test | Description |
|------|-------------|
| `test_extract_amount_success` | $2,200 → 220000 cents |
| `test_extract_amount_fails` | Returns None |
| `test_gender_ivan` | Male, high confidence |
| `test_gender_oksana` | Female, high confidence |
| `test_gender_sasha` | Unknown, low confidence |
| `test_api_timeout` | Returns None after 30s |

---

## Integration Tests

### `test_admin_commands.py`

| Test | Description |
|------|-------------|
| `test_non_admin_rejected` | Returns 'unauthorized' |
| `test_addroom_creates` | Room in DB |
| `test_addroom_duplicate_fails` | Error message |
| `test_removeroom_with_tenants_fails` | Error |
| `test_removeroom_empty_succeeds` | Marked inactive |
| `test_setrent_updates` | Audit log created |
| `test_classify_tenant` | Updates member_type |
| `test_assignroom` | Links resident to room |
| `test_confirm_payment` | Status updated, user notified |
| `test_paid_manual` | Transaction created |
| `test_status_health` | Shows uptime, pending |
| `test_import_csv` | Rooms/tenants created |
| `test_import_malformed` | Error with line number |

### `test_payment_flow.py`

| Test | Description |
|------|-------------|
| `test_image_extracts_amount` | Bot shows amount + buttons |
| `test_select_rent` | Transaction created |
| `test_select_cleaning` | Cleaning transaction |
| `test_select_both` | Two transactions |
| `test_image_unreadable` | Asks manual amount |
| `test_manual_amount_accepted` | Flow continues |
| `test_invalid_amount_retries` | 'abc' → error |
| `test_partial_payment` | Shows remaining |
| `test_timeout_resets` | After 30 min |
| `test_cancel_clears` | /cancel works |
| `test_new_image_restarts` | Old state discarded |
| `test_no_room_rejected` | Error message |

### `test_member_detection.py`

| Test | Description |
|------|-------------|
| `test_new_member_creates_resident` | In DB as 'unknown' |
| `test_welcome_message_sent` | To group |
| `test_gender_auto_inferred` | OpenAI called |
| `test_member_left` | left_group_at set |
| `test_bot_started` | Flag updated |

### `test_scheduled_jobs.py`

| Test | Description |
|------|-------------|
| `test_monthly_creates_assignments` | All Wednesdays |
| `test_monthly_creates_periods` | All rooms |
| `test_monthly_posts_message` | To group |
| `test_payment_reminder_2nd` | Sent on 2nd |
| `test_garbage_reminder_wed` | DM at 11am |
| `test_followup_configured_days` | 7, 10, 15 |
| `test_followup_max_5` | Stops after 5 |
| `test_retry_3_times` | On failure |
| `test_admin_notified_after_failures` | After 3 fails |

---

## E2E Tests

### `test_full_payment_flow.py`

```
1. Tenant sends image
2. Bot extracts amount
3. Tenant selects 'rent'
4. Bot says 'Спасибо!'
5. Admin receives notification
6. Admin runs /confirm
7. Tenant receives 'Получено!'
8. Room status = 'confirmed'
```

### `test_monthly_cycle.py`

```
1. End Dec: monthly schedule posted
2. Jan 2: payment reminder
3. Tenants pay throughout month
4. Jan 8, 15, 22, 29: garbage reminders
5. Jan 7, 10, 15: follow-ups to unpaid
6. End Jan: next monthly schedule
```

---

## Fixtures (conftest.py)

```python
@pytest.fixture
async def db():
    """In-memory SQLite"""
    async with aiosqlite.connect(':memory:') as conn:
        await conn.executescript(SCHEMA_SQL)
        yield conn

@pytest.fixture
async def sample_rooms(db):
    """Room A ($2200), Room B ($1800)"""

@pytest.fixture
async def sample_residents(db, sample_rooms):
    """Ivan (male), Petro (male), Oksana (female)"""

@pytest.fixture
def mock_openai():
    """Mock OpenAI API"""

@pytest.fixture
def mock_telegram():
    """Mock Telegram Bot"""
```

---

## Coverage Requirements

| Module | Min Coverage |
|--------|--------------|
| calendar_service | 95% |
| rotation_service | 95% |
| payment_service | 90% |
| repositories/* | 85% |
| handlers/* | 80% |
| jobs/* | 80% |
| **Overall** | **85%** |

---

## CI Pipeline

```yaml
name: Tests
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.11'
      - run: pip install -r requirements.txt -r requirements-dev.txt
      - run: pytest --cov=bot --cov-fail-under=85
```
