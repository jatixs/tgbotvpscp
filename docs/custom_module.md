# 🧩 Инструкция по созданию плагинов и модулей

[English](custom_module_en.md) · [История изменений](CHANGELOG.md) · [Веб-плагины](web_module.md)

Проект поддерживает два формата расширений:
1. **Изолированные плагины в `custom/`** *(рекомендуемый способ)* — не затрагивают системные файлы, защищены от перезаписи при обновлениях из Git и поддерживают **мгновенное включение/отключение без перезапуска** синхронно из WebUI (`/settings → Плагины`) и Telegram-бота (`🔧 Настройки бота → 🧩 Плагины`).
2. **Встроенные системные модули в `modules/`** — для контрибьюции в ядро проекта.

---

## ⭐ Изолированный плагин бота (`custom/modules/`)

### Структура директории `custom/`

```text
custom/
├── my_plugin_core.py          # Общая логика/состояние бота и WebUI (не считается отдельным плагином)
├── modules/
│   └── my_plugin.py           # Плагин бота (ID: module:my_plugin)
└── web/
    ├── routes/
    │   └── my_plugin.py       # Веб-плагин (ID: web:my_plugin)
    ├── templates/
    │   └── my_plugin.html     # Шаблон, связанный с web:my_plugin (или отдельный override)
    └── static/
        ├── my_plugin.css
        └── my_plugin.js
```

> Создать заготовку можно командой `tgcp-bot integrity new-module my_plugin` (и `new-page my_plugin` для WebUI).

### Пример плагина бота (`custom/modules/my_plugin.py`)

```python
"""
Краткое описание плагина (первая строка используется как подсказка в WebUI).
"""
from __future__ import annotations

import asyncio
import html
import logging
from aiogram import Dispatcher, F, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton

from core import config, i18n, keyboards
from core.auth import is_allowed
from core.i18n import I18nFilter, _, get_user_lang

# Метаданные читаются безопасно через AST (без импорта файла)
PLUGIN_TITLE = {"ru": "Мой плагин", "en": "My Plugin"}
PLUGIN_DESCRIPTION = "Пример изолированного плагина с горячим вкл/выкл."
# Опционально: явная SVG-иконка из core/static/css/icons.css (иначе подбирается автоматически по контексту)
# PLUGIN_ICON = "sparkles"
# Опционально: явный HEX-цвет иконки или словарь {"light": "#...", "dark": "#..."}
# (иначе автоматически наследуется из SVG/CSS плагина или из --icon-color выбранной SVG-иконки)
# PLUGIN_COLOR = "#6366f1"

# 0 = ALWAYS_ON (загружается при старте, запускает фоновые задачи)
# 1 = ON_DEMAND (по умолчанию)
MODULE_TIER = 0

BUTTON_KEY = "btn_my_plugin"
_CUSTOM_STRINGS = {
    "ru": {"btn_my_plugin": "🧩 Мой плагин"},
    "en": {"btn_my_plugin": "🧩 My Plugin"},
}
_HOOKS_INSTALLED = False


def _install_telegram_hooks() -> None:
    """Регистрация локализации и кнопки в меню без правки системных файлов."""
    global _HOOKS_INSTALLED
    if _HOOKS_INSTALLED:
        return

    for lang_code, entries in _CUSTOM_STRINGS.items():
        target = i18n.STRINGS.setdefault(lang_code, {})
        for key, value in entries.items():
            target.setdefault(key, value)
    if hasattr(i18n.get_all_translations, "cache_clear"):
        i18n.get_all_translations.cache_clear()

    orig_has_visible = keyboards._category_has_visible_buttons
    orig_get_sub = keyboards.get_subcategory_keyboard

    def _wrapped_has_visible(category_key: str, user_id: int) -> bool:
        if category_key == "cat_tools" and is_allowed(user_id, "manage_users"):
            return True
        return orig_has_visible(category_key, user_id)

    def _wrapped_get_sub(category_key: str, user_id: int):
        markup = orig_get_sub(category_key, user_id)
        if category_key != "cat_tools" or not is_allowed(user_id, "manage_users"):
            return markup
        label = _(BUTTON_KEY, get_user_lang(user_id))
        rows = list(markup.keyboard)
        if not any(btn.text == label for row in rows for btn in row):
            rows.insert(max(0, len(rows) - 1), [KeyboardButton(text=label)])
            markup.keyboard = rows
        return markup

    # Оркестратор автоматически обернёт эти хуки проверкой is_plugin_enabled("module:my_plugin")
    keyboards._category_has_visible_buttons = _wrapped_has_visible
    keyboards.get_subcategory_keyboard = _wrapped_get_sub
    _HOOKS_INSTALLED = True


def register_handlers(dp: Dispatcher) -> None:
    """Все хендлеры и роутеры автоматически защищаются фильтром активности плагина."""
    _install_telegram_hooks()

    @dp.message(Command("my_plugin"))
    @dp.message(I18nFilter(BUTTON_KEY))
    async def my_plugin_handler(message: types.Message) -> None:
        user_id = message.from_user.id
        lang = get_user_lang(user_id)
        if not is_allowed(user_id, "manage_users"):
            await message.answer(_("access_denied_no_rights", lang))
            return

        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="Ping", callback_data="my_plugin_ping")],
                [InlineKeyboardButton(text=_("btn_back_to_menu", lang), callback_data="back_to_menu")],
            ]
        )
        await message.answer(
            f"<b>🧩 {html.escape(PLUGIN_TITLE.get(lang, PLUGIN_TITLE['en']))}</b>\nПлагин активен.",
            reply_markup=kb,
            parse_mode="HTML",
        )

    @dp.callback_query(F.data == "my_plugin_ping")
    async def my_plugin_ping(callback: types.CallbackQuery) -> None:
        if not is_allowed(callback.from_user.id, "manage_users"):
            await callback.answer(_("access_denied_no_rights", get_user_lang(callback.from_user.id)), show_alert=True)
            return
        await callback.answer("Pong!", show_alert=True)


def start_background_tasks(bot) -> list[asyncio.Task]:
    """Опционально: фоновые задачи останавливаются при выключении и перезапускаются при включении."""
    async def _worker():
        while True:
            try:
                await asyncio.sleep(60)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logging.error("my_plugin background error: %s", exc)

    return [asyncio.create_task(_worker(), name="custom_my_plugin")]
```

### Значок и цвет плагина

Задайте `PLUGIN_ICON` именем из `PLUGIN_ICON_HEX` в `core/plugins.py`, например `"shield"`. Без явного имени панель выбирает значок по названию и описанию. Для разных тем укажите `PLUGIN_COLOR = {"light": "#2563eb", "dark": "#93c5fd"}`. Реестр читает литералы через AST, поэтому задавайте значения прямо в файле модуля.

### Как работает управление жизненным циклом плагинов

- **Обнаружение и названия (`core/plugins.py`)**: сканируются `custom/modules/*.py`, `custom/web/routes/*.py` и автономные шаблоны `custom/web/templates/**/*.html`. Задайте `PLUGIN_TITLE` (строку или словарь `{"ru": ..., "en": ...}`) либо `BUTTON_KEY` + `_CUSTOM_STRINGS` — иначе имя автоматически преобразуется из имени файла (`my_plugin` → `My Plugin`). Если веб-плагин `custom/web/routes/my_plugin.py` не задаёт свой `PLUGIN_TITLE`, он автоматически наследует локализованное название от `custom/modules/my_plugin.py`.
- **Горячее выключение/включение без перезапуска (`core/orchestrator.py`)**:
  - Все `@dp.message`, `@dp.callback_query` и `dp.include_router(...)` кастомного модуля получают живой фильтр `is_plugin_enabled("module:<stem>")`.
  - Хуки `keyboards.get_main_reply_keyboard`, `keyboards.get_subcategory_keyboard` и `keyboards._category_has_visible_buttons`, установленные внутри `register_handlers`, автоматически обёртываются проверкой активности плагина.
  - Фоновые задачи из `start_background_tasks(bot)` отменяются при отключении и запускаются снова при включении.
  - Если плагин был отключён до старта бота, он не импортируется при запуске и подгружается динамически в момент включения (хендлеры вставляются перед fallback-обработчиком `unrecognized_message_handler`).
- **Синхронизация состояния**: флаги активности сохраняются в зашифрованном виде в `bot.db` (`plugins_config`) через `core.plugins.apply_plugins_config_async()` и действуют мгновенно в обоих интерфейсах (WebUI и Telegram). Доступ к управлению плагинами ограничен ролями `admin` и `root`.
- **Связка с веб-плагином**: общую логику выносите в `custom/<name>_core.py`, общие настройки храните в `bot.db` через `config.get_bot_config("custom_<name>")` / `config.set_bot_config(...)`, а подробности по WebUI-части и мгновенной синхронизации интерфейса смотрите в [web_module.md](web_module.md).

---

## 🏗️ Встроенный модуль ядра (`modules/`)

Если вы добавляете штатный модуль непосредственно в `modules/`, выполните 5 шагов ниже.

---

### 📂 Шаг 1: Создание файла модуля

Создайте новый файл в директории `modules/`. Например: `my_feature.py`.

**Путь:** `/opt/tg-bot/modules/my_feature.py`

Вставьте следующий шаблон, совместимый с текущей архитектурой:

```python
import asyncio
import logging
from aiogram import Dispatcher, types
from aiogram.types import KeyboardButton

# Core imports
from core.i18n import _, I18nFilter, get_user_lang
from core import config
from core.auth import is_allowed, send_access_denied_message
from core.messaging import delete_previous_message
from core.shared_state import LAST_MESSAGE_IDS

# 1. Unique button key (must be added to i18n)
BUTTON_KEY = "btn_my_feature"

# 2. Menu category (monitoring / management / security / tools)
CATEGORY = "tools"

# 3. Button factory
def get_button() -> KeyboardButton:
    return KeyboardButton(text=_(BUTTON_KEY, config.DEFAULT_LANGUAGE))

# 4. Submenu category
def get_subcategory() -> str:
    return CATEGORY

def has_subcategory() -> bool:
    return True

# 5. Handler registration
def register_handlers(dp: Dispatcher):
    dp.message(I18nFilter(BUTTON_KEY))(my_feature_handler)

# 6. Main logic
async def my_feature_handler(message: types.Message):
    user_id = message.from_user.id
    chat_id = message.chat.id
    lang = get_user_lang(user_id)
    command = "my_feature"

    # --- Permission check ---
    if not is_allowed(user_id, command):
        await send_access_denied_message(message.bot, user_id, chat_id, command)
        return

    # --- Chat cleanup ---
    await delete_previous_message(user_id, command, chat_id, message.bot)

    # --- Custom logic ---
    try:
        result_data = "Task completed successfully!"
        response_text = _("my_feature_response", lang, data=result_data)
    except Exception as e:
        logging.error(f"Error in my_feature: {e}")
        response_text = _("error_with_details", lang, error=str(e))

    # --- Send response ---
    sent_message = await message.answer(response_text, parse_mode="HTML")
    LAST_MESSAGE_IDS.setdefault(user_id, {})[command] = sent_message.message_id
```

---

### 🌐 Шаг 2: Добавление переводов (i18n)

Добавьте тексты для кнопки и ответов в словарь переводов.

**Файл:** `/opt/tg-bot/core/i18n.py`

Найдите словарь `STRINGS` и добавьте ваши ключи:

```python
STRINGS = {
    "btn_my_feature": {
        "ru": "✨ Моя Функция",
        "en": "✨ My Feature"
    },
    "my_feature_response": {
        "ru": "✅ Результат:\n<b>{data}</b>",
        "en": "✅ Result:\n<b>{data}</b>"
    },
    # ... (существующие строки) ...
}
```

---

### ⚙️ Шаг 3: Регистрация модуля в боте

**Файл:** `/opt/tg-bot/bot.py`

Найдите словарь `MODULE_CONFIG` и добавьте ваш модуль:

```python
MODULE_CONFIG = {
    # ... other modules ...
    "modules.my_feature": {"tier": ModuleTier.ON_DEMAND},  # <--- your module
}
```

*Примечание:* Оркестратор (`core/orchestrator.py`) автоматически найдет ваш модуль, загрузит его при первом вызове (Lazy Loading) и зарегистрирует обработчики. Это позволяет экономить оперативную память.

---

### ⌨️ Шаг 4: Добавление кнопки в меню

**Файл:** `/opt/tg-bot/core/keyboards.py`

Найдите функцию `get_subcategory_keyboard` и добавьте кнопку в нужную категорию:

```python
elif category == "cat_tools":
    kb = [
        [speedtest.get_button(), top.get_button()],
        [my_feature.get_button()],  # <--- your button
        [i18n.get_text_button("btn_back_to_menu", user_id)]
    ]
```

Не забудьте импортировать модуль в начале файла `keyboards.py`:
```python
from modules import my_feature
```

---

### 🔄 Шаг 5: Перезапуск бота

**Systemd:**
```bash
sudo systemctl restart tg-bot
```

**Docker:**
```bash
docker compose restart
```

---

### 🧩 Опционально: Фоновые задачи

Если вашему модулю нужна периодическая задача (например, проверка каждые 60 секунд):

```python
def start_background_tasks(bot) -> list:
    task = asyncio.create_task(_my_background_loop(bot))
    return [task]

async def _my_background_loop(bot):
    while True:
        try:
            # Your logic
            pass
        except asyncio.CancelledError:
            break
        except Exception as e:
            logging.error(f"Background task error: {e}")
        await asyncio.sleep(60)
```

✅ **Готово!** Ваш модуль теперь часть бота.

## Безопасность и жизненный цикл

- Проверяйте права внутри каждого чувствительного handler, включая `callback_query`: наличие кнопки или ранее открытого меню не подтверждает права пользователя.
- Не помещайте node tokens, bot tokens или другие секреты в callback data, URL, пользовательские сообщения и WebUI payload.
- Если вставляете пользовательский текст в HTML-сообщение Telegram, экранируйте его через `html.escape`; не вставляйте непроверенные значения в HTML.
- Для сетевых запросов задавайте timeout и ограничивайте размер ответа. Любые кэши должны иметь верхнюю границу размера и срок жизни.
- Фоновые задачи создавайте в `start_background_tasks()` и возвращайте их оркестратору; корректно завершайте цикл при `asyncio.CancelledError`.
- После изменения модуля выполните `python -m unittest discover -s tests` и проверьте сценарии прав доступа для сообщений и callbacks.
