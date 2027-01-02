<p align="center">
  <img src="https://flagcdn.com/20x15/gb.png" width="16" alt="EN"> English | <a href="../CONTRIBUTING.md"><img src="https://flagcdn.com/20x15/ru.png" width="16" alt="RU"> Русский</a>
</p>

# Contributing to Telegram VPS Management Bot

Welcome! We love your input! We want to make contributing to this project as easy and transparent as possible, whether it's:
- Reporting a bug
- Discussing the current state of the code
- Submitting a fix
- Proposing new features

## Architecture & Tech Stack

This project is divided into several logical components:
* **Bot Core (`bot.py`, `core/`)**: Built on `aiogram 3.x` for Telegram bot interactions.
* **WebUI (`core/web/`, `core/static/`)**: Built with `aiohttp` and `Jinja2` templates. Frontend styling uses TailwindCSS and vanilla JS.
* **Database**: `tortoise-orm` with SQLite through `aiosqlite`.
* **VPS Node Agent (`node/`)**: Lightweight monitoring agent installed on remote VPS nodes, communicating with the main bot.

### Project Structure
* `core/`: Core functionality, Web API, i18n, configs, and middlewares.
* `modules/`: Feature-specific modules (like selftest, billing, services monitoring).
* `node/`: The node script installed on managed VPS.
* `watchdog.py`: Auto-restart and self-healing daemon.
* `manage.py`: CLI for database migrations and administration.

## Development Setup

1. **Prerequisites**: Python 3.11 or higher.
2. **Clone the repository**:
   ```bash
   git clone https://github.com/jatixs/tgbotvpscp.git
   cd tgbotvpscp
   ```
3. **Set up a virtual environment**:
   ```bash
   python3 -m venv venv
   source venv/bin/activate  # On Windows use `venv\Scripts\activate`
   ```
4. **Install dependencies**:
   ```bash
   python -m pip install --require-hashes -r requirements.txt
   ```
5. **Configuration**:
   Use a separate checkout and a test bot. Copy `.env.example` to `.env`, set `TG_BOT_TOKEN` and a numeric `TG_ADMIN_ID`. For a new database, append a key once with the command below. Keep the original key for an existing database. Restrict access to this file because it contains secrets.
   ```bash
   chmod 600 .env
   # Only for a new database with no key in .env
   python -c 'from cryptography.fernet import Fernet; print("\nDATA_ENCRYPTION_KEY=" + Fernet.generate_key().decode())' >> .env
   ```
   For manual startup, export the variables into the process environment. The Bash example below requires a trusted, shell-compatible file. Quote values containing spaces.
6. **Run the bot**:
   ```bash
   set -a
   source .env
   set +a
   python bot.py
   ```

## Development Guidelines

### Code Style
- We follow **PEP 8** standards.
- CI runs Flake8 to check syntax and undefined names.
  ```bash
  python -m pip install flake8
  python -m flake8 . --extend-exclude=venv,.venv --count --select=E9,F63,F7,F82 --show-source --statistics
  ```
- Use Python type hinting wherever possible (e.g., `def handler(message: types.Message) -> None:`).

### Committing Changes
We follow [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/):
- `feat(web): add dark mode toggle` for new features.
- `fix(core): resolve null pointer exception` for bug fixes.
- `docs: update readme` for documentation.
- `style: auto-fix safe ruff linting errors` for formatting/linting changes.

### Pull Requests
1. Fork the repo and create your branch from `main`.
2. Name your branch logically: `feature/your-feature-name` or `bugfix/issue-number`.
3. Run `python -m unittest discover -s tests -v` from the root of a clean checkout with project dependencies, Node.js 18+ and Bash installed. Append `-k test_02_javascript_and_spa` for JavaScript only. The runner in `tests/test_all.py` creates temporary test files and removes them after each run. Use separate checkouts for concurrent runs. Check both installers with `bash -n deploy.sh && bash -n deploy_en.sh`.
4. Keep `docs/CHANGELOG.md` and `docs/CHANGELOG.en.md` in sync. The bot reads the first `## [X.Y.Z]` section and displays up to 3,000 characters. Check both READMEs for the same version before release. Update both languages of the guides and security policy when changing authentication, the node protocol or deployment.
5. Open a Pull Request!

## Translations (i18n)
All text constants and interface translations are located in `core/i18n.py`. If you are adding new UI text, please define it in the i18n dictionaries for both English (`en`) and Russian (`ru`), rather than hardcoding it into the HTML or Python strings.
