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
    return web.json_response({"status": "ok", "echo": str(data.get("value", ""))[:100]})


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

   saved = await config.get_bot_config("custom_my_plugin", {"enabled_mode": "auto"})
   await config.set_bot_config("custom_my_plugin", saved)
   ```
   Values are Fernet-encrypted (`DATA_ENCRYPTION_KEY`) and immediately visible to both Bot and WebUI.
4. **Live state checks & cross-channel notifications**:
   - Check whether the companion part is active at any time via `config.is_plugin_enabled("module:my_plugin")` or `config.is_plugin_enabled("web:my_plugin")`.
   - From WebUI to Telegram: use `bot = request.app.get("bot")` and `core.messaging.send_alert(bot, ...)`.
   - From Bot to WebUI (SSE): append events to `core.shared_state.WEB_NOTIFICATIONS`.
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
core/web/middlewares.py (WAF → Rate Limit → CSRF)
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

## 🚀 Option 1: Adding an API Endpoint

If you need a JSON API built on `aiohttp`, add a handler to `core/web/api_system.py`.

### Step 1: Create Handler

**File:** `/opt/tg-bot/core/web/api_system.py`

```python
# Add at the end of the file before route definitions
@routes.post("/api/my-feature")
async def api_my_feature(request):
    """Example authenticated JSON endpoint."""
    user = get_current_user(request)
    if not user:
        return web.json_response({"error": "Unauthorized"}, status=401)

    data = await request.json()
    param = str(data.get("param", ""))[:100]
    return web.json_response({"status": "ok", "user_id": user["id"], "data": param})
```

### Step 2: Register Route

**File:** `/opt/tg-bot/core/web/api_system.py`

`api_system.py` already declares `routes = web.RouteTableDef()`. The `@routes.post(...)` decorator in the example registers the endpoint; do not create a separate `system_routes` list.

### Step 3: Call from JavaScript

**File:** `/opt/tg-bot/core/static/js/dashboard.js` (or create your own `.js`)

```javascript
function getCsrfToken() {
    const item = document.cookie.split("; ").find(value => value.startsWith("csrf_token="));
    return item ? decodeURIComponent(item.slice("csrf_token=".length)) : "";
}

async function callMyFeature() {
    const response = await fetch("/api/my-feature", {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            "X-CSRF-Token": getCsrfToken()
        },
        body: JSON.stringify({ param: "hello" })
    });
    if (!response.ok) throw new Error(`Request failed: ${response.status}`);
    return response.json();
}
```
> ⚠️ **Important:** Mutating `/api/` requests pass through the CSRF middleware. Send the `csrf_token` cookie value in the `X-CSRF-Token` header; do not disable middleware for a new endpoint.

---

## 🚀 Option 2: Adding an HTML Page

If you need a full page with UI.

### Step 1: Create HTML Template

**File:** `/opt/tg-bot/core/templates/my_feature.html`

```html
<!DOCTYPE html>
<html lang="{{ lang }}" class="dark">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
    <title>{{ page_title }} — {{ app_name }}</title>
    <link rel="stylesheet" href="/static/css/main.css">
    <link rel="stylesheet" href="/static/css/style.css">
    <script src="/static/js/theme_init.js"></script>
</head>
<body class="bg-gray-100 dark:bg-[#0b1120] min-h-screen transition-colors">

    <!-- Navigation (copy from dashboard.html) -->
    <nav class="...">
        <!-- ... -->
    </nav>

    <!-- Your content -->
    <main class="max-w-7xl mx-auto px-4 pt-20 pb-8">
        <div class="bg-white/60 dark:bg-white/5 backdrop-blur-md border border-white/40 dark:border-white/10 rounded-2xl p-6 shadow-lg dark:shadow-none">
            <h1 class="text-xl font-bold text-gray-900 dark:text-white mb-4">
                {{ I18N.my_feature_title }}
            </h1>
            <div id="content">
                <!-- Dynamic content -->
            </div>
        </div>
    </main>
    <script type="application/json" id="page-data">{{ i18n_data | tojson }}</script>

    <script>
        const I18N = JSON.parse(document.getElementById("page-data").textContent);
    </script>
    <script src="/static/js/common.js"></script>
    <script src="/static/js/my_feature.js"></script>
</body>
</html>
```

### Step 2: Add View

**File:** `/opt/tg-bot/core/web/views.py`

```python
async def my_feature_page(request):
    """Your feature page."""
    user = get_current_user(request)
    if not user:
        raise web.HTTPFound("/login")

    lang = get_user_lang(user["id"])

    # Collect i18n strings for frontend
    i18n_keys = ["my_feature_title", "my_feature_desc"]
    i18n_data = {k: get_text(k, lang) for k in i18n_keys}

    context = {
        "lang": lang,
        "page_title": get_text("my_feature_title", lang),
        "app_name": "VPS Manager",
        "i18n_data": i18n_data,
        "I18N": i18n_data,
    }

    return aiohttp_jinja2.render_template("my_feature.html", request, context)
```

### Step 3: Register Route

**File:** `/opt/tg-bot/core/web/views.py`
In `views.py`, use the existing route table:

```python
@routes.get("/my-feature")
async def my_feature_page(request):
    ...
```

### Step 4: Create JavaScript

**File:** `/opt/tg-bot/core/static/js/my_feature.js`

```javascript
document.addEventListener('DOMContentLoaded', () => {
    loadData();
});

async function loadData() {
    try {
        const resp = await fetch('/api/my-feature');
        const data = await resp.json();
        renderContent(data);
    } catch (err) {
        console.error('Load error:', err);
    }
}

function renderContent(data) {
    const container = document.getElementById('content');
    const paragraph = document.createElement("p");
    paragraph.className = "text-gray-700 dark:text-gray-300";
    paragraph.textContent = String(data.data ?? "");
    container.replaceChildren(paragraph);
}
```

---

## 🔗 Option 3: Connecting WebUI with Telegram Bot

For two-way communication between WebUI and the bot, use `shared_state` and `messaging`.

### Sending Notification from WebUI to Telegram

```python
# In your API handler (core/web/api_system.py)
from core.messaging import send_alert
from core.rbac import is_admin
from core.web.auth import get_current_user

@routes.post("/api/my-action")
async def api_my_action(request):
    user = get_current_user(request)
    if not user:
        return web.json_response({"error": "Unauthorized"}, status=401)
    if not is_admin(user):
        return web.json_response({"error": "Forbidden"}, status=403)

    data = await request.json()
    result = do_something(data)
    bot = request.app.get("bot")
    if bot:
        await send_alert(bot, "Action performed from WebUI", alert_type="system")
    return web.json_response({"status": "ok", "result": result})
```

### Sending Data from Bot to WebUI (via SSE)

```python
# In your module (modules/my_feature.py)
from core.shared_state import WEB_NOTIFICATIONS
import time

async def my_feature_handler(message):
    # ... your logic ...

    # Send event to WebUI via SSE
    WEB_NOTIFICATIONS.append({
        "type": "my_feature",
        "title": "Event from bot",
        "message": "Action performed via Telegram",
        "timestamp": time.time()
    })
```

### Reading Shared State

```python
# In WebUI API (core/web/api_system.py)
from core.shared_state import ALERTS_CONFIG, ALLOWED_USERS

async def api_get_status(request):
    user = get_current_user(request)
    if not user:
        return web.json_response({"error": "Unauthorized"}, status=401)

    return web.json_response({
        "alerts_enabled": ALERTS_CONFIG.get("global_enabled", True),
        "users_count": len(ALLOWED_USERS),
    })
```

```python
# In bot module (modules/my_feature.py)
from core.shared_state import WEB_NOTIFICATIONS

# Bot can read WebUI notifications and vice versa
```

---

## 🔒 Security

### Mandatory Rules
1. Resolve the authenticated user with `get_current_user(request)`; do not read a nonexistent `request["session"]`.
2. Use `core.rbac.is_admin(user)` for administrator operations and enforce permissions in every API/callback handler.
3. Mutating `/api/` requests must pass the CSRF middleware with the `X-CSRF-Token` header.
4. Validate input types, ranges, and sizes; authentication does not replace validation.
5. Never send node tokens, passwords, or other secrets in browser payloads. Client-side encryption is not an authorization check.

---

## 📝 Adding Translations for WebUI

**File:** `/opt/tg-bot/core/i18n.py`

All web interface strings use the `web_` prefix:

```python
STRINGS = {
    "web_my_feature_title": {
        "ru": "Моя функция",
        "en": "My Feature"
    },
    "web_my_feature_desc": {
        "ru": "Описание функции",
        "en": "Feature description"
    },
}
```

---

## 🔄 Restart

After all changes:

**Systemd:**
```bash
sudo systemctl restart tg-bot
```

**Docker:**
```bash
docker compose restart
```

✅ **Done!** Your web module is integrated with the bot and WebUI.
