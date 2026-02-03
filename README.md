# 🏠 DDAgent Bot - Quick Reference

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![CI](https://github.com/vr-beep/DDAgent/workflows/CI/badge.svg)](https://github.com/vr-beep/DDAgent/actions)

## What It Does
Telegram bot for managing shared housing: **rent/cleaning payments**, **garbage rotation**, and **tenant management** (Russian UI).

---

## 👤 FOR RESIDENTS

### Commands
- `/start` - Register with bot
- `/mystatus` - Check payment status
- `/myduty` - See garbage schedule

### Paying Rent/Cleaning
1. Send payment screenshot to bot DM
2. Bot extracts amount (AI-powered)
3. Select: Rent / Cleaning / Both
4. Wait for admin confirmation

---

## 🔑 FOR ADMINS

### Essential Commands
```bash
# Setup
/addroom "Room A" 2200       # Add room ($2200/month)
/importsheet <url>           # Bulk import from Google Sheets
/setreminders 7,10,15        # Payment reminder days

# Daily Operations
/onboard                     # Classify new members
/pending                     # View pending payments
/confirm <id>                # Approve payment
/unpaid                      # See who hasn't paid

# Status Checks
/status                      # System overview
/listrooms                   # All rooms
/listtenants                 # All residents
```

### Member Management
```bash
/classify <id> tenant        # Set role (tenant/friend/landlord)
/setgender <id> male         # Set gender (for garbage duty)
/assignroom <id> "Room A"    # Assign room
```

---

## 🤖 AUTOMATION

| When | What |
|------|------|
| **Last day, 6pm** | Next month's garbage/cleaning schedule posted |
| **2nd, 10am** | Payment reminder to group |
| **Wed, 11am** | DM garbage duty person |
| **Days 7,10,15** | Follow-up reminders to unpaid |

---

## 🔧 FEATURES

✅ **AI Payment Processing** - OCR from screenshots (OpenAI Vision)
✅ **Smart Rotation** - Fair garbage duty (male residents only)
✅ **Auto Billing** - Monthly rent + cleaning costs
✅ **Multi-Role** - Tenants, friends, landlords
✅ **Partial Payments** - Tracks cumulative amounts
✅ **Import Tools** - Google Sheets + CSV support

---

## ⚙️ SETUP (.env)

```env
TELEGRAM_BOT_TOKEN=<BotFather token>
GROUP_CHAT_ID=<group Telegram ID>
OPENAI_API_KEY=<OpenAI key>
INITIAL_ADMIN_ID=<your Telegram ID>
CLEANING_COST_USD=50
TIMEZONE=America/Los_Angeles
```

---

## 🔒 Security & Privacy

DDAgent handles sensitive data responsibly:

- **Local Storage**: All data in SQLite database on your server (not cloud)
- **Environment Variables**: API keys via .env file (never committed to git)
- **Minimal Permissions**: Bot needs only basic Telegram group permissions
- **Data Stored**: Resident info, payment screenshots, schedules

**Important**: Never commit `.env` files. Keep `TELEGRAM_BOT_TOKEN` and `OPENAI_API_KEY` secret.

See [SECURITY.md](SECURITY.md) for vulnerability reporting.

---

## 📊 DATA TRACKED

- **Rooms** - Name, rent, active status
- **Residents** - Role, gender, room, payment history
- **Payments** - Screenshots, amounts, confirmation status
- **Garbage Duty** - Weekly assignments, reminders

---

## 🚀 QUICK START

**Admin First Setup:**
1. Configure `.env` → Start bot
2. `/addroom` or `/importsheet` for rooms
3. Let members join group
4. `/onboard` to classify everyone
5. Test with `/forcemonthly`

**New Tenant:**
1. Join group → `/start` in bot DM
2. Admin assigns room
3. Send payment screenshot when ready

---

## 💡 KEY WORKFLOWS

**Payment:** Screenshot → AI extract → Select type → Admin confirms
**Garbage:** Auto-assign Wed → DM reminder → Weekly rotation
**Monthly:** Post schedule → Remind day 2 → Follow-up days 7,10,15

---

## 📋 USE CASES
Co-living, student housing, communes, hostels (10-50 residents)

**Tech:** Python + aiogram + SQLite + OpenAI + Google Sheets

---

## 📚 Documentation

- **[SETUP.md](SETUP.md)** - Complete installation and launch guide
- **[API Documentation](#)** - Coming soon

---

## 🛠️ Installation

```bash
# Clone and setup
git clone <your-repo>
cd DDAgent
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Configure
cp .env.example .env
# Edit .env with your tokens

# Initialize and run
python3 -m database.migrate
python3 -m bot.main
```

See [SETUP.md](SETUP.md) for detailed instructions.

---

## 📝 Contributing

Contributions welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) for:
- Development setup
- Code style guidelines
- Testing requirements
- Pull request process

---

## 📄 License

Licensed under the MIT License - see [LICENSE](LICENSE) file for details.

---

## 🙏 Acknowledgments

- [python-telegram-bot](https://github.com/python-telegram-bot/python-telegram-bot) - Telegram Bot API wrapper
- [OpenAI](https://openai.com/) - Payment screenshot OCR
- All contributors and testers

---

**Made with ❤️ for shared living communities**
