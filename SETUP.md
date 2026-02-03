# 🚀 DDAgent Bot - Complete Setup & Launch Guide

## Prerequisites (What You Need)

### 1. Install Python
```bash
# Check if you have Python (need 3.11+)
python3 --version

# If not installed, download from python.org
# Or on Mac: brew install python@3.11
# On Linux: sudo apt install python3.11
```

### 2. Install Git
```bash
# Check if installed
git --version

# If not: download from git-scm.com
# Or Mac: brew install git
# Linux: sudo apt install git
```

### 3. Get API Keys & Tokens

#### A. Telegram Bot Token
1. Open Telegram, search for `@BotFather`
2. Send `/newbot`
3. Choose bot name (e.g., "Dobry Dom Bot")
4. Choose username (e.g., "dobrydom_bot")
5. **Copy the token** (looks like: `1234567890:ABCdefGHIjklMNOpqrsTUVwxyz`)

#### B. Get Your Group Chat ID
1. Add your bot to your Telegram group
2. Send any message in the group
3. Visit: `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates`
   (Replace `<YOUR_TOKEN>` with your bot token)
4. Find `"chat":{"id":-1001234567890}` - **copy this number**

#### C. Get Your Telegram ID (for admin)
1. Open Telegram, search for `@userinfobot`
2. Send `/start`
3. **Copy your ID number**

#### D. OpenAI API Key
1. Go to https://platform.openai.com/api-keys
2. Sign up/login
3. Click "Create new secret key"
4. **Copy the key** (starts with `sk-...`)

---

## Step-by-Step Setup

### Step 1: Clone or Download Code
```bash
# Navigate to where you want the project
cd ~/Projects  # or wherever you want

# If you have the code on GitHub:
git clone <your-repo-url>
cd DDAgent

# Or if you have it locally already:
cd /path/to/DDAgent
```

### Step 2: Create Virtual Environment
```bash
# Create virtual environment
python3 -m venv venv

# Activate it
# On Mac/Linux:
source venv/bin/activate

# On Windows:
venv\Scripts\activate

# You should see (venv) in your terminal now
```

### Step 3: Install Dependencies
```bash
# Install required packages
pip install -r requirements.txt

# This installs:
# - aiogram (Telegram bot framework)
# - aiosqlite (async database)
# - openai (AI integration)
# - python-dotenv (environment variables)
# - pytz (timezones)
# etc.
```

### Step 4: Configure Environment
```bash
# Create .env file from example
cp .env.example .env

# Edit .env file (use any text editor)
# On Mac/Linux:
nano .env
# Or: open .env
# Or: vim .env

# On Windows:
notepad .env
```

**Edit these values in `.env`:**
```env
# Paste your bot token from BotFather
TELEGRAM_BOT_TOKEN=1234567890:ABCdefGHIjklMNOpqrsTUVwxyz

# Your group chat ID (with the minus sign!)
GROUP_CHAT_ID=-1001234567890

# Your OpenAI API key
OPENAI_API_KEY=sk-proj-xxxxxxxxxxxxx

# Your Telegram ID (will be first admin)
INITIAL_ADMIN_ID=123456789

# Optional (defaults are fine):
OPENAI_MODEL=gpt-4o-mini
CLEANING_REFERENCE_DATE=2025-01-14
CLEANING_COST_USD=50
TIMEZONE=America/Los_Angeles
DATABASE_PATH=./data/dobrydom.db
LOG_LEVEL=INFO
```

**Save and close** (Ctrl+X, then Y, then Enter in nano)

### Step 5: Create Data Directory
```bash
# Create directory for database
mkdir -p data
```

### Step 6: Initialize Database
```bash
# Run migrations to create database tables
python3 -m database.migrate

# You should see: "Applied migration: 001_initial.sql"
```

### Step 7: Launch Bot
```bash
# Start the bot
python3 -m bot.main

# You should see:
# "Bot started successfully"
# "Scheduled jobs initialized"
```

**🎉 Bot is now running!**

---

## First Time Usage

### 1. Test Bot in Group
1. Go to your Telegram group
2. Someone send any message
3. Bot should detect and register the person

### 2. Test Admin Commands
1. In the group, send: `/status`
2. You should see system stats (as admin)

### 3. Add Your First Room
```bash
# In group, send:
/addroom "Room A" 2200
```

### 4. Classify a Member
```bash
# In group, send:
/onboard

# Or manually:
/classify <telegram_id> tenant
/setgender <telegram_id> male
/assignroom <telegram_id> "Room A"
```

### 5. Test Payment Flow
1. Have someone send `/start` to bot in DM
2. They send a payment screenshot
3. Bot asks them to select type
4. You (admin) get notification with `/confirm <id>`

---

## How to Modify Code (Without IDE)

### Basic Editing with Terminal

```bash
# Edit any file with nano (beginner-friendly):
nano bot/handlers/admin.py

# Or with vim (more powerful):
vim bot/services/payment_service.py

# Or open with default editor:
# Mac:
open -e bot/main.py

# Linux with GUI:
gedit bot/main.py &

# Windows:
notepad bot\main.py
```

### Project Structure
```
DDAgent/
├── bot/
│   ├── handlers/       # Command handlers (where commands are defined)
│   │   ├── admin.py    # Admin commands (/addroom, /confirm, etc.)
│   │   ├── members.py  # Member join/leave detection
│   │   └── ...
│   ├── services/       # Business logic
│   │   ├── payment_service.py    # Payment processing
│   │   ├── rotation_service.py   # Garbage rotation
│   │   ├── calendar_service.py   # Schedule calculations
│   │   └── openai_service.py     # AI integration
│   ├── repositories/   # Database access
│   └── main.py        # Bot entry point
├── config/
│   └── settings.py    # Configuration loader
├── database/
│   ├── db.py          # Database connection
│   └── migrations/    # Database schema
├── utils/
│   ├── messages.py    # UI text (Russian messages)
│   └── logging.py     # Logging setup
├── .env               # Your secrets (DO NOT COMMIT!)
├── .env.example       # Template
└── requirements.txt   # Python packages
```

### Common Modifications

#### Change Payment Reminder Days
```bash
# Edit config/settings.py
nano config/settings.py

# Find: DEFAULT_REMINDER_DAYS
# Change to whatever days you want
DEFAULT_REMINDER_DAYS = "5,8,12,20"  # Example
```

#### Change Messages (UI Text)
```bash
# Edit utils/messages.py
nano utils/messages.py

# All Russian messages are here
# Search for the message you want to change
```

#### Change Cleaning Cost Default
```bash
# Edit .env file
nano .env

# Change:
CLEANING_COST_USD=75  # Instead of 50
```

#### Add New Admin Command
```bash
# Edit bot/handlers/admin.py
nano bot/handlers/admin.py

# Add at bottom:
@router.message(Command("mycommand"), IsAdmin())
async def my_new_command(message: Message):
    await message.reply("My response!")
```

### After Making Changes

```bash
# Stop bot (Ctrl+C in terminal where it's running)

# Restart bot
python3 -m bot.main

# Or if you want to run in background:
nohup python3 -m bot.main > bot.log 2>&1 &

# View logs:
tail -f bot.log
```

---

## Running in Background (Production)

### Option 1: Using Screen
```bash
# Install screen (if needed)
# Mac: brew install screen
# Linux: sudo apt install screen

# Start screen session
screen -S dobrydom

# Run bot
python3 -m bot.main

# Detach: Press Ctrl+A, then D
# Reattach: screen -r dobrydom
# Kill: screen -X -S dobrydom quit
```

### Option 2: Using systemd (Linux)
```bash
# Create service file
sudo nano /etc/systemd/system/dobrydom.service

# Paste:
[Unit]
Description=Dobry Dom Telegram Bot
After=network.target

[Service]
Type=simple
User=YOUR_USERNAME
WorkingDirectory=/path/to/DDAgent
ExecStart=/path/to/DDAgent/venv/bin/python3 -m bot.main
Restart=always

[Install]
WantedBy=multi-user.target

# Enable and start
sudo systemctl enable dobrydom
sudo systemctl start dobrydom

# Check status
sudo systemctl status dobrydom

# View logs
sudo journalctl -u dobrydom -f
```

### Option 3: Using nohup (Simple)
```bash
# Run in background
nohup python3 -m bot.main > bot.log 2>&1 &

# Check if running
ps aux | grep bot.main

# Stop (find PID from ps command)
kill <PID>

# View logs
tail -f bot.log
```

---

## Troubleshooting

### Bot doesn't start
```bash
# Check .env file exists and has correct values
cat .env

# Check Python version
python3 --version  # Should be 3.11+

# Check database exists
ls -la data/

# Run migrations again
python3 -m database.migrate
```

### Bot not responding in group
```bash
# Check bot is added to group
# Check GROUP_CHAT_ID is correct (with minus sign!)
# Check bot has admin permissions in group
```

### Commands not working
```bash
# Check you're an admin
# Your Telegram ID should match INITIAL_ADMIN_ID in .env

# Check logs for errors
tail -f bot.log
```

### OpenAI errors
```bash
# Check API key is valid
# Check you have credits: https://platform.openai.com/usage
# Check OPENAI_API_KEY in .env has no spaces
```

---

## Daily Operations Cheat Sheet

```bash
# Start bot
python3 -m bot.main

# Stop bot
Ctrl+C

# View what's running
ps aux | grep bot.main

# Check database
sqlite3 data/dobrydom.db
> .tables
> SELECT * FROM residents;
> .quit

# Backup database
cp data/dobrydom.db data/backup-$(date +%Y%m%d).db

# View logs in real-time
tail -f bot.log

# Search logs for errors
grep ERROR bot.log
```

---

## Next Steps

1. ✅ Bot running? Test `/status` in group
2. ✅ Add rooms: `/addroom` or `/importsheet`
3. ✅ Classify members: `/onboard`
4. ✅ Test payment: Send screenshot in DM
5. ✅ Wait for scheduled jobs (end of month, Wednesdays)
6. ✅ Monitor: `/pending`, `/unpaid` daily

---

**Need help?** Check the logs or ask specific questions about what's not working!
