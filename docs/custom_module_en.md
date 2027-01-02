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
- **Synchronized state**: enabled/disabled flags are stored encrypted in `bot.db` (`plugins_config`) via `core.plugins.apply_plugins_config_async()` and stay in sync between WebUI and Telegram. Administrators and the owner can list plugins in the WebUI. Only the owner (`TG_ADMIN_ID`) can enable or disable plugins in the WebUI or Telegram.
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
from core.auth import is_allowed
from core.i18n import I18nFilter, get_user_lang, _

BUTTON_KEY = "btn_my_feature"


def register_handlers(dp: Dispatcher):
    dp.message(I18nFilter(BUTTON_KEY))(my_feature_handler)


async def my_feature_handler(message: types.Message):
    uid = message.from_user.id
    lang = get_user_lang(uid)
    if not is_allowed(uid, "manage_users"):
        await message.answer(_("access_denied_no_rights", lang))
        return
    await message.answer(_("my_feature_response", lang))
```

---

### 🌐 Step 2: Add Translations (i18n)

In `core/i18n.py`, extend the existing language dictionaries. Place this example immediately after the `STRINGS` definition.

```python
STRINGS["ru"].update({
    "btn_my_feature": "✨ Моя функция",
    "my_feature_response": "✅ Модуль работает",
})
STRINGS["en"].update({
    "btn_my_feature": "✨ My feature",
    "my_feature_response": "✅ Module active",
})
```

---

### ⚙️ Step 3: Register Module in Bot

In `bot.py`, register the module after defining `MODULE_CONFIG` and before creating the orchestrator.

```python
MODULE_CONFIG["modules.my_feature"] = {"tier": ModuleTier.ON_DEMAND}
```

For background work that must start immediately, use `ModuleTier.ALWAYS_ON`.

---

### ⌨️ Step 4: Add Button to Menu

In `core/keyboards.py`, add the button after defining `CATEGORY_MAP`. This example uses the same admin or owner permissions as `manage_users`. For an operation with different permissions, define its rule in `core/auth.py` and check it in the handler.

```python
CATEGORY_MAP["cat_tools"].append("btn_my_feature")
ADMIN_ONLY_BTNS.append("btn_my_feature")
```

---

### 🔄 Step 5: Restart Bot

**Systemd:**
```bash
sudo systemctl restart tg-bot
```

**Docker:**
Rebuild the image from the project root after editing built-in code. For the `root` profile, replace `secure` with `root` and `bot-secure` with `bot-root`.

```bash
docker compose --profile secure up -d --build bot-secure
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
