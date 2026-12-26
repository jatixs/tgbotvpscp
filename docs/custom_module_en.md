# 🧩 Guide to Creating Plugins and Modules

[Русский](custom_module.md) · [Changelog](CHANGELOG.en.md) · [Web plugins](web_module_en.md)

The project supports two extension models:
1. **Isolated plugins in `custom/`** *(recommended)* — keep core files untouched, survive Git updates and SHA-256 integrity checks, and support **instant runtime enable/disable without restarting**, synchronized between WebUI (`/settings → Plugins`) and Telegram (`🔧 Bot Settings → 🧩 Plugins`).
2. **Built-in core modules in `modules/`** — for contributing first-party features to the core repository.

---

## ⭐ Isolated Bot Plugin (`custom/modules/`)

### `custom/` Directory Layout

```text
custom/
├── my_plugin_core.py          # Shared backend logic/state for Bot & WebUI (not listed as a plugin)
├── modules/
│   └── my_plugin.py           # Bot plugin (ID: module:my_plugin)
└── web/
    ├── routes/
    │   └── my_plugin.py       # WebUI plugin (ID: web:my_plugin)
    ├── templates/
    │   └── my_plugin.html     # Template paired with web:my_plugin (or standalone override)
    └── static/
        ├── my_plugin.css
        └── my_plugin.js
```

> You can scaffold a template with `tgcp-bot integrity new-module my_plugin` (and `new-page my_plugin` for WebUI).

### Bot Plugin Example (`custom/modules/my_plugin.py`)

```python
"""
Short plugin description (the first line is used as a tooltip in WebUI).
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

# Metadata is parsed safely via AST without executing the file
PLUGIN_TITLE = {"ru": "Мой плагин", "en": "My Plugin"}
PLUGIN_DESCRIPTION = "Example isolated plugin with hot enable/disable support."
# Optional: explicit SVG icon from core/static/css/icons.css (otherwise auto-matched by plugin context)
# PLUGIN_ICON = "sparkles"
# Optional: explicit HEX icon color or {"light": "#...", "dark": "#..."} dict
# (otherwise auto-inherited from the plugin's SVG/CSS assets or the matched SVG icon's --icon-color)
# PLUGIN_COLOR = "#6366f1"

# 0 = ALWAYS_ON (loaded at startup, runs background tasks)
# 1 = ON_DEMAND (default)
MODULE_TIER = 0

BUTTON_KEY = "btn_my_plugin"
_CUSTOM_STRINGS = {
    "ru": {"btn_my_plugin": "🧩 Мой плагин"},
    "en": {"btn_my_plugin": "🧩 My Plugin"},
}
_HOOKS_INSTALLED = False


def _install_telegram_hooks() -> None:
    """Register i18n strings and menu button without modifying core files."""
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

    # The orchestrator automatically wraps these hooks with is_plugin_enabled("module:my_plugin")
    keyboards._category_has_visible_buttons = _wrapped_has_visible
    keyboards.get_subcategory_keyboard = _wrapped_get_sub
    _HOOKS_INSTALLED = True


def register_handlers(dp: Dispatcher) -> None:
    """All handlers and sub-routers are automatically guarded by a live plugin-enabled filter."""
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
            f"<b>🧩 {html.escape(PLUGIN_TITLE.get(lang, PLUGIN_TITLE['en']))}</b>\nPlugin is active.",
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
    """Optional: background tasks are cancelled on disable and restarted on re-enable."""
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

### Plugin icon and color

Set `PLUGIN_ICON` to a name from `PLUGIN_ICON_HEX` in `core/plugins.py`, for example `"shield"`. Otherwise the panel chooses an icon based on the title and description. To set theme colors, use `PLUGIN_COLOR = {"light": "#2563eb", "dark": "#93c5fd"}`. The registry reads literals through the AST, so define the values directly in the module.

### How Plugin Lifecycle Management Works

- **Discovery & readable titles (`core/plugins.py`)**: discovers `custom/modules/*.py`, `custom/web/routes/*.py`, and standalone `custom/web/templates/**/*.html` overrides. Define `PLUGIN_TITLE` (string or `{"ru": ..., "en": ...}` dict) or `BUTTON_KEY` + `_CUSTOM_STRINGS`; otherwise the filename stem is humanized (`my_plugin` → `My Plugin`). A web plugin `custom/web/routes/my_plugin.py` without its own `PLUGIN_TITLE` automatically inherits the localized title from a sibling `custom/modules/my_plugin.py`.
- **Hot runtime toggling (`core/orchestrator.py`)**:
  - Every `@dp.message`, `@dp.callback_query`, and `dp.include_router(...)` registered by a custom module is automatically guarded with a live `is_plugin_enabled("module:<stem>")` filter.
  - Monkey-patched hooks on `keyboards.get_main_reply_keyboard`, `keyboards.get_subcategory_keyboard`, and `keyboards._category_has_visible_buttons` installed during `register_handlers` are wrapped automatically so buttons vanish when disabled and return when re-enabled.
  - Background tasks returned from `start_background_tasks(bot)` are cancelled on disable and restarted on enable.
  - Plugins disabled before startup are not imported at boot and are loaded dynamically before `unrecognized_message_handler` when enabled later.
- **Synchronized state**: enabled/disabled flags are stored encrypted in `bot.db` (`plugins_config`) via `core.plugins.apply_plugins_config_async()` and stay in sync between WebUI and Telegram. Management is restricted to `admin` and `root` roles.
- **Pairing with a WebUI plugin**: place shared code in `custom/<name>_core.py`, persist shared settings in `bot.db` via `config.get_bot_config("custom_<name>")` / `config.set_bot_config(...)`, and see [web_module_en.md](web_module_en.md) for the WebUI side and instant UI mount/unmount.

---

## 🏗️ Built-in Core Module (`modules/`)

If you are adding a built-in module directly inside `modules/`, follow the 5 steps below.

---

### 📂 Step 1: Create Module File

Create a new file in the `modules/` directory. For example: `my_feature.py`.

**Path:** `/opt/tg-bot/modules/my_feature.py`

Insert the following template, compatible with the current architecture:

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

# 3. Button function
def get_button() -> KeyboardButton:
    return KeyboardButton(text=_(BUTTON_KEY, config.DEFAULT_LANGUAGE))

# 4. Subcategory
def get_subcategory() -> str:
    return CATEGORY

def has_subcategory() -> bool:
    return True

# 5. Register handlers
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

    # --- Your logic ---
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

### 🌐 Step 2: Add Translations (i18n)

Add texts for the button and responses to the translation dictionary.

**File:** `/opt/tg-bot/core/i18n.py`

Find the `STRINGS` dictionary and add your keys:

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
    # ... (existing strings) ...
}
```

---

### ⚙️ Step 3: Register Module in Bot

**File:** `/opt/tg-bot/bot.py`

Find the `MODULE_CONFIG` dictionary and add your module:

```python
MODULE_CONFIG = {
    # ... other modules ...
    "modules.my_feature": {"tier": ModuleTier.ON_DEMAND},  # <--- your module
}
```

*Note:* The Orchestrator (`core/orchestrator.py`) will automatically discover your module, lazy-load it on the first call, and register its handlers. This approach helps save RAM.

---

### ⌨️ Step 4: Add Button to Menu

**File:** `/opt/tg-bot/core/keyboards.py`

Find the `get_subcategory_keyboard` function and add the button to the desired category:

```python
elif category == "cat_tools":
    kb = [
        [speedtest.get_button(), top.get_button()],
        [my_feature.get_button()],  # <--- your button
        [i18n.get_text_button("btn_back_to_menu", user_id)]
    ]
```

Don't forget to import the module at the top of `keyboards.py`:
```python
from modules import my_feature
```

---

### 🔄 Step 5: Restart Bot

**Systemd:**
```bash
sudo systemctl restart tg-bot
```

**Docker:**
```bash
docker compose restart
```

---

### 🧩 Optional: Background Tasks

If your module needs a periodic task (e.g., check every 60 seconds):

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

✅ **Done!** Your module is now part of the bot.

## Security and Lifecycle

- Check permissions inside every sensitive handler, including `callback_query`; a visible button or previously opened menu does not establish authorization.
- Never put node tokens, bot tokens, or other secrets in callback data, URLs, user-visible messages, or WebUI payloads.
- Escape user-controlled text with `html.escape` before inserting it into Telegram HTML; do not interpolate untrusted values into HTML.
- Set timeouts and response-size limits for network calls. Every cache must have an upper bound and a time-to-live.
- Create background tasks in `start_background_tasks()` and return them to the orchestrator; handle `asyncio.CancelledError` so shutdown can complete.
- After changing a module, run `python -m unittest discover -s tests` and verify permissions for both message and callback handlers.
