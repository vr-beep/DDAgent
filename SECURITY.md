# Security Policy

## Supported Versions

| Version | Supported          |
| ------- | ------------------ |
| 1.0.x   | :white_check_mark: |

## Reporting a Vulnerability

If you discover a security vulnerability in DDAgent, please help us protect our users by reporting it responsibly.

### How to Report

**Please DO NOT create a public GitHub issue for security vulnerabilities.**

Instead, report security issues through one of these methods:

1. **GitHub Security Advisories** (Preferred)
   - Go to https://github.com/vr-beep/DDAgent/security/advisories
   - Click "New draft security advisory"
   - Provide details about the vulnerability

2. **Email**
   - Send details to: [maintainer email - to be added]
   - Use subject line: "DDAgent Security Vulnerability"

### What to Include

Please provide:
- Description of the vulnerability
- Steps to reproduce the issue
- Potential impact
- Suggested fix (if you have one)
- Your contact information

### Response Timeline

- **Initial Response**: Within 48 hours
- **Status Update**: Within 7 days
- **Fix Timeline**: Depends on severity
  - Critical: 1-3 days
  - High: 7-14 days
  - Medium: 14-30 days
  - Low: Next release

## Security Best Practices for Users

### Protecting Your API Keys

DDAgent requires sensitive API keys. Follow these guidelines:

**DO:**
- ✅ Store all secrets in `.env` file (never commit to git)
- ✅ Use environment variables for all credentials
- ✅ Keep `.env` file permissions restrictive (`chmod 600 .env`)
- ✅ Rotate API keys regularly
- ✅ Use separate API keys for development and production
- ✅ Monitor OpenAI API usage for unexpected spikes

**DON'T:**
- ❌ Hardcode API keys in source code
- ❌ Commit `.env` files to version control
- ❌ Share your `.env` file
- ❌ Expose your Telegram bot token publicly
- ❌ Use production keys in testing

### Sensitive Data Stored by DDAgent

DDAgent stores the following sensitive information locally:

- **Telegram Bot Token** (`TELEGRAM_BOT_TOKEN`)
- **OpenAI API Key** (`OPENAI_API_KEY`)
- **Group Chat ID** (`GROUP_CHAT_ID`)
- **User Telegram IDs** (in SQLite database)
- **Payment screenshots** (in SQLite database as BLOBs)
- **Resident names and room assignments** (in database)

All data is stored in a local SQLite database file (`data/dobrydom.db`). This file should be:
- Backed up regularly
- Encrypted if stored on shared systems
- Protected with file permissions (`chmod 600 data/dobrydom.db`)

### Database Security

The SQLite database contains sensitive information:

```bash
# Set restrictive permissions on database file
chmod 600 data/dobrydom.db

# Backup with encryption
tar -czf - data/dobrydom.db | openssl enc -aes-256-cbc -out backup.tar.gz.enc

# Regular backups (suggested cron job)
0 2 * * * /path/to/backup-script.sh
```

### API Key Rotation

If you suspect your API keys have been compromised:

1. **Telegram Bot Token:**
   - Message @BotFather in Telegram
   - Use `/revoke` command
   - Generate new token
   - Update `.env` file
   - Restart bot

2. **OpenAI API Key:**
   - Visit https://platform.openai.com/api-keys
   - Revoke compromised key
   - Create new key
   - Update `.env` file
   - Restart bot

### Running in Production

Additional security recommendations for production deployments:

- Run bot with a dedicated user account (not root)
- Use systemd service with restricted permissions
- Enable firewall rules (bot only needs outbound HTTPS)
- Monitor logs for suspicious activity
- Keep Python and dependencies updated
- Use virtual environment to isolate dependencies

```bash
# Create dedicated user
sudo useradd -r -s /bin/false ddagent

# Run as service with limited permissions
sudo systemctl enable ddagent
sudo systemctl start ddagent
```

### Network Security

DDAgent communicates with:
- **Telegram API** (api.telegram.org) - HTTPS only
- **OpenAI API** (api.openai.com) - HTTPS only
- **Google Sheets** (optional, for import feature) - HTTPS only

All communication is encrypted over HTTPS. The bot:
- Does NOT expose any HTTP endpoints
- Does NOT require inbound connections
- Does NOT send data to third parties (except Telegram/OpenAI)

### Data Privacy

- **User Data**: Stored locally, never shared with third parties
- **Payment Screenshots**: Sent to OpenAI API for OCR (check OpenAI's privacy policy)
- **Messages**: Not logged or stored beyond operational needs
- **Telegram IDs**: Stored for user identification only

### Known Security Considerations

1. **OpenAI API Costs**: Malicious users could send many payment screenshots to drain OpenAI credits
   - Mitigation: Monitor API usage, set spending limits in OpenAI dashboard

2. **Admin Privileges**: Admin commands are only checked against `INITIAL_ADMIN_ID`
   - Mitigation: Protect admin Telegram ID, don't share it

3. **Group Chat Access**: Bot needs to be in the group chat to function
   - Mitigation: Only add bot to trusted groups

## Security Features

DDAgent includes these security features:

- ✅ Environment-based configuration (no hardcoded secrets)
- ✅ Pydantic validation for all settings
- ✅ Admin-only commands (protected with decorator)
- ✅ Parameterized SQL queries (no SQL injection)
- ✅ WAL mode for SQLite (prevents database corruption)
- ✅ Structured logging (audit trail)
- ✅ No external database dependencies (local SQLite only)

## Vulnerability Disclosure Policy

We follow coordinated vulnerability disclosure:

1. Reporter notifies maintainers privately
2. We investigate and develop a fix
3. We release a patch
4. We publicly disclose the vulnerability (with credit to reporter)

Thank you for helping keep DDAgent and its users safe!
