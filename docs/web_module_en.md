# 🌐 Guide to Creating Web Plugins and Web Modules

[Русский](web_module.md) · [Changelog](CHANGELOG.en.md) · [Bot plugins](custom_module_en.md)

This guide covers:
1. **Web plugins in `custom/web/`** are the recommended approach. The panel discovers them automatically. Manage them under Plugins in the web panel or bot settings.
2. **Built-in core web modules (`core/web/`)** — for extending the core panel itself.

---

## ⭐ Isolated WebUI Plugin (`custom/web/`)

### Directory Layout

```text
custom/
├── my_plugin_core.py               # Shared business logic & state for Bot and WebUI
├── modules/
│   └── my_plugin.py                # Bot plugin (ID: module:my_plugin)
└── web/
    ├── routes/
    │   └── my_plugin.py            # WebUI routes & widget hooks (ID: web:my_plugin)
    ├── templates/
    │   └── my_plugin.html          # Page template (paired with web:my_plugin by stem)
    └── static/
        ├── my_plugin.css           # Served at /static/custom/my_plugin.css
        └── my_plugin.js            # Served at /static/custom/my_plugin.js
```

> Scaffold a starter page with `tgcp-bot integrity new-page my_plugin`.
> Standalone templates placed in `custom/web/templates/` without a matching file in `custom/web/routes/` (e.g., core template overrides) appear under **WebUI Templates** (`tpl:<path>`) and are toggled via `_PluginAwareTemplateLoader`.

### Appearance in the plugin list

For `my_plugin.py`, the registry looks for an accent color in `custom/web/static/my_plugin.svg`, then in `my_plugin.css` and the matching HTML template. Use CSS selectors with `.dark` or `.amoled` for dark themes. An explicit `PLUGIN_COLOR` takes precedence. Accepted formats are `#RGB` and `#RRGGBB`. Set `PLUGIN_ICON` to select a built-in icon. See the [metadata example](custom_module_en.md).

### Step 1: Routes & Widget Hook (`custom/web/routes/my_plugin.py`)

```python
"""
Short description of the web plugin (shown as a tooltip in Settings).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any
from aiohttp import web

from core import config
from core.rbac import is_admin
from core.utils import decrypt_request_payload
from core.web import auth as web_auth
from core.web import views as web_views

# Optional: if omitted, inherits localized title from custom/modules/my_plugin.py
# or humanizes the filename stem (my_plugin -> My Plugin)
PLUGIN_TITLE = {"ru": "Мой веб-плагин", "en": "My Web Plugin"}

routes = web.RouteTableDef()
_WIDGET_TEMPLATES = frozenset({"dashboard.html", "nodes_monitor.html", "settings.html", "operations.html"})
_HOOK_INSTALLED = False


def _asset_ver() -> str:
    target = Path(config.BASE_DIR) / "custom" / "web" / "static" / "my_plugin.js"
    try:
        return str(int(target.stat().st_mtime))
    except OSError:
        return "1"


def _install_widget_hook() -> None:
    """Inject CSS/JS into panel pages. core/web/app.py automatically guards this hook by plugin state."""
    global _HOOK_INSTALLED
    if _HOOK_INSTALLED:
        return

    orig_render = web_views._render_html_response

    def _wrapped_render(template_name: str, context: dict[str, Any], request: web.Request) -> web.Response:
        response = orig_render(template_name, context, request)
        if template_name not in _WIDGET_TEMPLATES or getattr(response, "content_type", "") != "text/html":
            return response
        user = web_auth.get_current_user(request)
        if not user or not is_admin(user):
            return response

        body = response.text or ""
        if "/static/custom/my_plugin.js" in body or "</body>" not in body:
            return response

        ver = _asset_ver()
        injection = (
            f'\n    <link rel="stylesheet" href="/static/custom/my_plugin.css?v={ver}">'
            f'\n    <script src="/static/custom/my_plugin.js?v={ver}" defer></script>\n</body>'
        )
        response.text = body.replace("</body>", injection, 1)
        return response

    web_views._render_html_response = _wrapped_render
    _HOOK_INSTALLED = True


@routes.get("/api/custom/my_plugin/status")
async def api_my_plugin_status(request: web.Request) -> web.Response:
    user = web_auth.get_current_user(request)
    if not user:
        return web.json_response({"error": "Unauthorized"}, status=401)
    if not is_admin(user):
        return web.json_response({"error": "Forbidden"}, status=403)
    return web.json_response({"status": "ok"})


@routes.post("/api/custom/my_plugin/action")
async def api_my_plugin_action(request: web.Request) -> web.Response:
    user = web_auth.get_current_user(request)
    if not user:
        return web.json_response({"error": "Unauthorized"}, status=401)
    if not is_admin(user):
        return web.json_response({"error": "Forbidden"}, status=403)

    data = await decrypt_request_payload(request)
    if not isinstance(data, dict) or not isinstance(data.get("value"), str):
        return web.json_response({"error": "Invalid value"}, status=400)
    return web.json_response({"status": "ok", "echo": data["value"][:100]})


_install_widget_hook()
```

What the core (`core/web/app.py`) handles automatically:
- Every `@routes.*` handler is wrapped with `is_plugin_enabled("web:my_plugin")` — disabled routes immediately return `404`.
- Injected `<link>` and `<script>` tags under `/static/custom/` are automatically tagged with `data-custom-plugin="web:my_plugin"`.
- When a plugin is enabled from `/settings`, the server (`extract_custom_web_assets`) returns its RBAC-filtered CSS/JS URLs so the browser loads them immediately without a reload.

### Step 2: Instant UI Mount/Unmount Without Page Reload (`custom/web/static/my_plugin.js`)

To remove and restore your widget **immediately without reloading the page**, listen for `panel:custom-plugin-toggle` and call `event.preventDefault()`:

```javascript
(() => {
    if (window.__myPluginInitialized) return;
    window.__myPluginInitialized = true;

    const PLUGIN_ID = 'web:my_plugin';
    let mounted = false;
    let observer = null;

    function mountWidget() {
        if (mounted) return;
        mounted = true;
        const btn = document.createElement('button');
        btn.id = 'myPluginBtn';
        btn.type = 'button';
        btn.textContent = 'My Plugin';
        btn.setAttribute('data-custom-plugin', PLUGIN_ID);
        document.body.appendChild(btn);
        // Attach MutationObserver / event listeners here
    }

    function unmountWidget() {
        mounted = false;
        if (observer) {
            observer.disconnect();
            observer = null;
        }
        document.getElementById('myPluginBtn')?.remove();
    }

    // Respond to live toggles from WebUI or Telegram sync
    window.addEventListener('panel:custom-plugin-toggle', event => {
        const detail = event && event.detail;
        if (!detail || detail.pluginId !== PLUGIN_ID) return;
        event.preventDefault(); // Tells settings.js this plugin manages its own DOM (no reload)
        if (detail.enabled) {
            mountWidget();
        } else {
            unmountWidget();
        }
    });

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', mountWidget);
    } else {
        mountWidget();
    }
})();
```

> If a plugin script does not handle `panel:custom-plugin-toggle`, `settings.js` automatically disables its `<link data-custom-plugin>` stylesheets, removes `[data-custom-plugin]` elements, and falls back to a clean reload if an already-running script had no unmount handler.

---

## 🔄 Synchronizing Bot and WebUI Plugins

Administrators and the owner can list plugins in the WebUI. Only the owner (`TG_ADMIN_ID`) can enable or disable plugins in the WebUI or Telegram.

While the plugin dialog is open in a visible tab, it checks `GET /api/settings/plugins` every five seconds. To update one plugin, send only the changed key to `POST /api/settings/plugins`, for example `{"web:my_plugin": false}`. This preserves changes made to other plugins in Telegram.

The Telegram bot and WebUI (`aiohttp`) run **in the same Python process and event loop**, so keeping `custom/modules/my_plugin.py` and `custom/web/routes/my_plugin.py` in sync follows 4 simple rules:

1. **Matching filename stems** — give both parts the same stem (`custom/modules/my_plugin.py` and `custom/web/routes/my_plugin.py`) so localized titles and `custom/web/templates/my_plugin.html` pair automatically.
2. **Shared logic in `custom/<name>_core.py`** — place shared business logic, caches, and helpers directly under `custom/` (top-level `.py` files in `custom/` are treated as libraries, not separate toggleable plugins) and import them from both sides:
   ```python
   from custom.my_plugin_core import get_state, update_state
   ```
3. **Shared encrypted persistence in `bot.db`** — store plugin settings via `core.config`:
   ```python
   from core import config

   async def set_mode(mode):
       saved = await config.get_bot_config("custom_my_plugin", {"enabled_mode": "auto"})
       saved["enabled_mode"] = mode
       await config.set_bot_config("custom_my_plugin", saved)
   ```
   Values are Fernet-encrypted (`DATA_ENCRYPTION_KEY`) and immediately visible to both Bot and WebUI.
4. **Live state checks & cross-channel notifications**:
   - Check whether the companion part is active at any time via `config.is_plugin_enabled("module:my_plugin")` or `config.is_plugin_enabled("web:my_plugin")`.
   - From WebUI to Telegram: use `bot = request.app.get("bot")` and `core.messaging.send_alert(bot, ...)`.
   - Use `send_alert()` for notifications from the bot as well. The web panel receives the event via SSE.
   - **Enforce matching RBAC on both sides**: verify `auth.is_allowed(user_id, ...)` / `user_id == config.ADMIN_USER_ID` in Bot handlers, and `get_current_user(request)` + `core.rbac.is_admin(user)` / `core.rbac.is_root(user)` in WebUI endpoints.

---

## 🏗️ Built-in Core Web Module (`core/web/`)

The core web layer is located in `core/web/` and built on **aiohttp** + **Jinja2**. Each component handles its own area:

| File | Purpose |
|------|---------|
| `core/web/app.py` | Initialization, routes, lifecycle |
| `core/web/views.py` | HTML pages (Jinja2) |
| `core/web/auth.py` | Authentication |
| `core/web/api_system.py` | System API |
| `core/web/api_nodes.py` | Node API |
| `core/web/streaming.py` | SSE streams (incl. chart history) |
| `core/web/middlewares.py` | WAF, CSRF, Rate Limiting |

---

## 📋 Architecture Overview

```
Browser (Frontend)
    ↓ HTTP / SSE
core/web/middlewares.py (Security headers → HTTPS → Rate Limit → CSRF → WAF)
    ↓
core/web/app.py (routing)
    ├── views.py       → Jinja2 HTML
    ├── api_system.py  → JSON API
    ├── api_nodes.py   → JSON API
    ├── streaming.py   → SSE streams (incl. chart history)
    └── auth.py        → Authentication
    ↓
core/shared_state.py (in-memory data)
core/nodes_db.py (SQLite)
core/metrics_history.py (SQLite, metrics history)
core/messaging.py (Telegram notifications)
```

---

## 🚀 Step 1. API handler

Add the handler to `core/web/api_system.py`. The decorator uses the existing `routes` table. This example returns only the caller’s own text.

```python
@routes.post("/api/my-feature")
async def api_my_feature(request):
    user = get_current_user(request)
    if not user:
        return web.json_response({"error": "Unauthorized"}, status=401)
    if request.content_type != "application/json":
        return web.json_response({"error": "Expected JSON"}, status=415)
    try:
        data = await request.json()
    except ValueError:
        return web.json_response({"error": "Invalid JSON"}, status=400)
    param = data.get("param") if isinstance(data, dict) else None
    if not isinstance(param, str) or not 1 <= len(param) <= 100:
        return web.json_response({"error": "Invalid param"}, status=400)
    return web.json_response({"data": param})
```

---

## 🚀 Step 2. HTML page

This page calls the endpoint above. Add the translations shown below and register the route in `core/web/views.py`. The panel’s `_render_html_response()` renders Jinja2 and sets the CSRF cookie.

```python
@routes.get("/my-feature")
async def my_feature_page(request):
    user = web_auth.get_current_user(request)
    if not user:
        raise web.HTTPFound("/login")
    lang = get_user_lang(int(user["id"]))
    return _render_html_response("my_feature.html", {
        "lang": lang,
        "title": _("web_my_feature_title", lang),
        "action": _("web_my_feature_action", lang),
    }, request)
```

**`core/templates/my_feature.html`**

```html
<!doctype html>
<html lang="{{ lang }}">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{{ title }}</title>
    <script defer src="/static/js/my_feature.js?v={{ asset_ver }}"></script>
</head>
<body>
    <h1>{{ title }}</h1>
    <button id="run" type="button">{{ action }}</button>
    <output id="result" aria-live="polite"></output>
</body>
</html>
```

**`core/static/js/my_feature.js`**

```javascript
const run = document.getElementById("run");
const result = document.getElementById("result");
run.addEventListener("click", async () => {
    run.disabled = true;
    try {
        const cookie = document.cookie.split("; ").find(s => s.startsWith("csrf_token="));
        const response = await fetch("/api/my-feature", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRF-Token": cookie ? decodeURIComponent(cookie.slice("csrf_token=".length)) : ""
            },
            body: JSON.stringify({param: document.title})
        });
        if (!response.ok) throw new Error("HTTP " + response.status);
        result.textContent = (await response.json()).data;
    } catch (error) {
        result.textContent = error.message;
    } finally {
        run.disabled = false;
    }
});
```

---

## 🔗 Telegram and WebUI notifications

For actual monitoring events, call `send_alert()` from `core/messaging.py`. For example, use the existing `resources` subscription when CPU usage crosses its threshold. In a WebUI handler, check the session and operation permissions first. The bot is available as `request.app["bot"]` if supplied at application startup.

```python
from core.messaging import send_alert


async def notify_cpu_alert(bot, usage, threshold):
    await send_alert(
        bot,
        lambda lang: ("Высокая нагрузка CPU" if lang == "ru" else "High CPU usage")
        + f": {usage:.1f}%",
        alert_type="resources",
        web_data={"metrics": [{
            "metric": "cpu", "usage": usage, "threshold": threshold, "state": "high"
        }]},
    )
```

Do not append directly to `WEB_NOTIFICATIONS`. The helper resolves recipients, records an ID and timestamp, saves history and sends notifications. If nobody subscribes, no entry is created. Provide subscription controls for any new event type. Preferences are keyed by user ID, for example `ALERTS_CONFIG.get(uid, {}).get("resources", False)`.
---

## 🔒 Security

### Mandatory Rules
1. Resolve the authenticated user with `get_current_user(request)`; do not read a nonexistent `request["session"]`.
2. Use `core.rbac.is_admin(user)` for administrator operations and enforce permissions in every API/callback handler.
3. For new POST, PUT and DELETE routes under `/api/`, send the `csrf_token` cookie value in the `X-CSRF-Token` header.
4. Validate input types, ranges, and sizes; authentication does not replace validation.
5. Never send node tokens, passwords, or other secrets in browser payloads. Client-side encryption is not an authorization check.

---

## 📝 Adding Translations for WebUI

**File:** `/opt/tg-bot/core/i18n.py`

After defining `STRINGS`, extend both language dictionaries.

```python
STRINGS["ru"].update({
    "web_my_feature_title": "Моя функция",
    "web_my_feature_action": "Проверить",
})
STRINGS["en"].update({
    "web_my_feature_title": "My feature",
    "web_my_feature_action": "Test",
})
```

---

## 🔄 Restart

After all changes:

**Systemd:**
```bash
sudo systemctl restart tg-bot
```

**Docker:**

Rebuild the image from the project root after editing built-in code. For the `root` profile, replace `secure` with `root` and `bot-secure` with `bot-root`.

```bash
docker compose --profile secure up -d --build bot-secure
```

✅ **Done!** Your web module is integrated with the bot and WebUI.
