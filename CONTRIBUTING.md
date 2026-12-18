<p align="center">
  <a href="docs/CONTRIBUTING.en.md"><img src="https://flagcdn.com/20x15/gb.png" width="16" alt="EN"> English</a> | <img src="https://flagcdn.com/20x15/ru.png" width="16" alt="RU"> Русский
</p>

# Как помочь проекту (Telegram VPS Management Bot)

Добро пожаловать! Мы всегда рады вашей помощи и идеям! Мы хотим сделать процесс участия максимально простым и прозрачным, будь то:
- Сообщение об ошибке (баг-репорт)
- Обсуждение текущего состояния кода
- Отправка исправления
- Предложение новых функций

## Архитектура и стек технологий

Проект разделен на несколько логических компонентов:
* **Ядро бота (`bot.py`, `core/`)**: Построено на `aiogram 3.x` для взаимодействия с Telegram.
* **WebUI (`core/web/`, `core/static/`)**: Реализовано с помощью `aiohttp` и шаблонов `Jinja2`. Фронтенд использует TailwindCSS и ванильный JS.
* **База данных**: `tortoise-orm` с SQLite через `aiosqlite`.
* **Агент мониторинга (`node/`)**: Легковесный скрипт, устанавливаемый на удаленные VPS для мониторинга и общения с главным ботом.

### Структура проекта
* `core/`: Базовый функционал, Web API, локализация (i18n), конфиги и middlewares.
* `modules/`: Специфичные модули (selftest, биллинг, мониторинг сервисов).
* `node/`: Скрипт-агент, устанавливаемый на управляемые серверы (VPS).
* `watchdog.py`: Демон авто-перезапуска и самовосстановления.
* `manage.py`: CLI-утилита для миграций БД и администрирования.

## Настройка среды разработки

1. **Требования**: Python 3.11 или новее.
2. **Клонирование репозитория**:
   ```bash
   git clone https://github.com/jatixs/tgbotvpscp.git
   cd tgbotvpscp
   ```
3. **Настройка виртуального окружения**:
   ```bash
   python -m venv venv
   source venv/bin/activate  # На Windows: `venv\Scripts\activate`
   ```
4. **Установка зависимостей**:
   ```bash
   pip install -r requirements.txt
   ```
5. **Конфигурация**:
   Используйте отдельную копию проекта и тестового бота. Скопируйте `.env.example` в `.env`, укажите `TG_BOT_TOKEN` и числовой `TG_ADMIN_ID`. Для новой базы один раз добавьте ключ командой ниже. Для существующей базы сохраните исходный ключ. Файл содержит секреты, ограничьте к нему доступ.
   ```bash
   chmod 600 .env
   python -c 'from cryptography.fernet import Fernet; print("\nDATA_ENCRYPTION_KEY=" + Fernet.generate_key().decode())' >> .env
   ```
   При ручном запуске передайте переменные в окружение процесса. В примере для Bash используйте только собственный проверенный файл с корректным синтаксисом оболочки. Значения с пробелами заключайте в кавычки.
6. **Запуск бота**:
   ```bash
   set -a
   source .env
   set +a
   python bot.py
   ```

## Правила разработки

### Стиль кода
- Мы следуем стандартам **PEP 8**.
- В CI Flake8 проверяет синтаксис и неопределённые имена.
  ```bash
  python -m pip install flake8
  python -m flake8 . --extend-exclude=venv,.venv --count --select=E9,F63,F7,F82 --show-source --statistics
  ```
- Используйте аннотации типов везде, где это возможно (например: `def handler(message: types.Message) -> None:`).

### Оформление коммитов
Мы используем стандарт [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/):
- `feat(web): add dark mode toggle` для новых функций.
- `fix(core): resolve null pointer exception` для исправления ошибок.
- `docs: update readme` для изменения документации.
- `style: auto-fix safe ruff linting errors` для форматирования или работы линтера.

### Pull Requests
1. Сделайте Fork репозитория и создайте свою ветку от `main`.
2. Называйте ветку логично: `feature/ваша-функция` или `bugfix/номер-issue`.
3. Запустите `python -m unittest discover -s tests -v` из корня чистой копии проекта с установленными зависимостями, Node.js 18+ и Bash. Для проверки JavaScript отдельно добавьте `-k test_02_javascript_and_spa`. Файл `tests/test_all.py` создаёт временные тесты и удаляет их после прогона. Одновременные запуски требуют отдельных копий проекта. Проверьте установщики командой `bash -n deploy.sh && bash -n deploy_en.sh`.
4. Обновите `docs/CHANGELOG.md`; для изменений auth, node protocol или деплоя синхронизируйте RU/EN документацию и security guidance.
5. Откройте Pull Request!

## Переводы и локализация (i18n)
Все текстовые константы и переводы интерфейса находятся в файле `core/i18n.py`. Если вы добавляете новый текст в UI, пожалуйста, пропишите его в словарях для обоих языков (`en` и `ru`), а не вшивайте жестко (хардкод) в HTML или код.
