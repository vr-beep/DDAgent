# Contributing to DDAgent

Thank you for your interest in contributing to DDAgent! We welcome contributions from the community.

## Table of Contents

- [Code of Conduct](#code-of-conduct)
- [Getting Started](#getting-started)
- [Development Setup](#development-setup)
- [Making Changes](#making-changes)
- [Code Style](#code-style)
- [Testing](#testing)
- [Submitting Changes](#submitting-changes)
- [Reporting Bugs](#reporting-bugs)
- [Requesting Features](#requesting-features)

## Code of Conduct

This project adheres to the Contributor Covenant [Code of Conduct](CODE_OF_CONDUCT.md). By participating, you are expected to uphold this code.

## Getting Started

### Types of Contributions

We welcome:
- 🐛 **Bug fixes** - Fix issues in existing functionality
- ✨ **New features** - Add new capabilities to the bot
- 📝 **Documentation** - Improve README, SETUP, or code docs
- 🧪 **Tests** - Expand test coverage
- 🌍 **Translations** - Help internationalize the bot (currently Russian-only)
- 🎨 **Code quality** - Refactoring, optimizations

## Development Setup

### Prerequisites

- Python 3.11 or higher
- Git
- A Telegram account (for testing)
- OpenAI API key (for testing payment OCR)

### Clone and Install

```bash
# Fork the repository on GitHub first, then clone your fork
git clone https://github.com/YOUR_USERNAME/DDAgent.git
cd DDAgent

# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies (including dev tools)
pip install -r requirements.txt
pip install -r requirements-dev.txt

# Or install as editable package with dev dependencies
pip install -e ".[dev]"
```

### Configuration

```bash
# Copy example environment file
cp .env.example .env

# Edit .env with your test credentials
# Use a separate test bot token, not your production bot!
nano .env
```

### Initialize Database

```bash
# Run migrations
python3 -m database.migrate

# Verify database was created
ls -la data/dobrydom.db
```

### Run the Bot

```bash
# Start bot
python3 -m bot.main

# In another terminal, test in your Telegram test group
```

## Making Changes

### Branching Strategy

1. Create a feature branch from `main`:
   ```bash
   git checkout -b feature/your-feature-name
   # or
   git checkout -b fix/your-bug-fix
   ```

2. Make your changes

3. Keep commits focused and write clear commit messages:
   ```bash
   git commit -m "Add payment reminder retry logic"
   ```

### Commit Messages

- Use present tense ("Add feature" not "Added feature")
- Use imperative mood ("Move cursor to..." not "Moves cursor to...")
- Reference issues: "Fix #123: Resolve payment calculation bug"
- Keep first line under 72 characters

Examples:
```
Add Google Calendar integration for schedules

- Implement calendar sync service
- Add OAuth2 authentication flow
- Update settings to include calendar credentials

Fixes #42
```

## Code Style

We use automated tools to maintain code quality:

### Linting with Ruff

```bash
# Check for linting issues
ruff check .

# Auto-fix issues where possible
ruff check --fix .

# Format code
ruff format .
```

### Type Checking with mypy

```bash
# Run type checker
mypy bot/ --ignore-missing-imports
```

### Style Guidelines

- **Type hints**: Required for all function signatures
  ```python
  def calculate_amount(rent: int, days: int) -> float:
      ...
  ```

- **Docstrings**: Use Google style for public functions/classes
  ```python
  def process_payment(amount: float, user_id: int) -> bool:
      """Process a payment submission.

      Args:
          amount: Payment amount in USD
          user_id: Telegram user ID

      Returns:
          True if payment was processed successfully

      Raises:
          ValueError: If amount is negative
      """
  ```

- **Imports**: Organized by ruff (stdlib, third-party, local)
- **Line length**: 100 characters (configured in pyproject.toml)
- **Naming**:
  - Classes: `PascalCase`
  - Functions/variables: `snake_case`
  - Constants: `UPPER_SNAKE_CASE`
  - Private members: `_leading_underscore`

### Code Organization

- **Handlers**: User-facing commands in `bot/handlers/`
- **Services**: Business logic in `bot/services/`
- **Repositories**: Database access in `bot/repositories/`
- **Jobs**: Scheduled tasks in `bot/jobs/`
- **Utils**: Shared utilities in `utils/`

Don't create new top-level directories without discussion.

## Testing

### Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=bot --cov-report=term

# Run specific test file
pytest tests/unit/test_calendar_service.py

# Run specific test
pytest tests/unit/test_calendar_service.py::TestCalendarService::test_get_cleaning_tuesdays
```

### Writing Tests

- Place unit tests in `tests/unit/`
- Place integration tests in `tests/integration/`
- Use `pytest` fixtures for common setup
- Mock external APIs (OpenAI, Telegram)
- Test both success and error cases

Example test:
```python
import pytest
from bot.services.payment_service import PaymentService

@pytest.mark.asyncio
async def test_calculate_partial_payment(payment_service):
    """Test partial payment calculation."""
    result = await payment_service.calculate_remaining(
        total=1000,
        paid=300,
    )
    assert result == 700
```

### Test Requirements

- All new features must include tests
- Bug fixes should include regression tests
- Maintain or improve code coverage
- All tests must pass before merging

## Submitting Changes

### Pull Request Process

1. **Update your fork**:
   ```bash
   git fetch upstream
   git rebase upstream/main
   ```

2. **Run quality checks**:
   ```bash
   ruff check .
   mypy bot/ --ignore-missing-imports
   pytest
   ```

3. **Push to your fork**:
   ```bash
   git push origin feature/your-feature-name
   ```

4. **Create Pull Request** on GitHub

5. **PR Description Should Include**:
   - What changed and why
   - How to test the changes
   - Screenshots (if UI changes)
   - Related issue numbers

6. **Wait for review**:
   - Maintainers will review within 1-2 weeks
   - Address feedback and update PR
   - Once approved, maintainer will merge

### PR Checklist

Before submitting, ensure:

- [ ] Code follows style guidelines (ruff passes)
- [ ] Type hints are correct (mypy passes)
- [ ] All tests pass (pytest passes)
- [ ] New code has tests
- [ ] Documentation updated (if needed)
- [ ] Commit messages are clear
- [ ] No merge conflicts with main branch

## Reporting Bugs

### Before Reporting

1. **Search existing issues** - Your bug may already be reported
2. **Update to latest version** - Bug may be fixed already
3. **Test with minimal setup** - Isolate the issue

### Bug Report Should Include

- **Description**: Clear description of the bug
- **Steps to Reproduce**: Detailed steps
- **Expected Behavior**: What should happen
- **Actual Behavior**: What actually happens
- **Environment**:
  - DDAgent version
  - Python version
  - OS (Linux, macOS, Windows)
- **Logs**: Relevant error messages or logs
- **Screenshots**: If applicable

## Requesting Features

We welcome feature requests! Please:

1. **Check existing issues** first
2. **Describe the use case** - Why is this needed?
3. **Provide examples** - How would it work?
4. **Consider alternatives** - Are there other approaches?

## Questions?

- 💬 Open a [Discussion](https://github.com/vr-beep/DDAgent/discussions)
- 📖 Check [SETUP.md](SETUP.md) for installation help
- 🔒 See [SECURITY.md](SECURITY.md) for security issues

## Recognition

Contributors will be:
- Listed in release notes
- Mentioned in GitHub contributors page
- Credited in commit history

Thank you for contributing to DDAgent! 🎉
