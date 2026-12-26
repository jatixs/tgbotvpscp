# 🌐 Инструкция по созданию веб-плагинов и веб-модулей

[English](web_module_en.md) · [История изменений](CHANGELOG.md) · [Плагины бота](custom_module.md)

Данное руководство описывает:
1. **Веб-плагины в `custom/web/`** — рекомендуемый способ. Панель обнаруживает их автоматически. Управляйте ими в разделе «Плагины» в настройках WebUI или бота.
2. **Встроенные веб-модули ядра (`core/web/`)** — для доработки основной панели.

---

## ⭐ Изолированный веб-плагин (`custom/web/`)

### Структура файлов

```text
custom/
├── my_plugin_core.py               # Общая бизнес-логика и состояние для бота и WebUI
├── modules/
│   └── my_plugin.py                # Бот-часть плагина (ID: module:my_plugin)
└── web/
    ├── routes/
    │   └── my_plugin.py            # Маршруты и хуки WebUI (ID: web:my_plugin)
    ├── templates/
    │   └── my_plugin.html          # Шаблон страницы (связывается с web:my_plugin по имени файла)
    └── static/
        ├── my_plugin.css           # Доступен по /static/custom/my_plugin.css
        └── my_plugin.js            # Доступен по /static/custom/my_plugin.js
```

> Создать заготовку можно командой `tgcp-bot integrity new-page my_plugin`.
> Если в `custom/web/templates/` размещён шаблон без одноимённого файла в `custom/web/routes/` (например, переопределение системного шаблона), он появится отдельной строкой в категории **Шаблоны WebUI** (`tpl:<путь>`) и будет переключаться через `_PluginAwareTemplateLoader`.

### Оформление в списке плагинов

Для `my_plugin.py` реестр ищет акцентный цвет в `custom/web/static/my_plugin.svg`, затем в `my_plugin.css` и одноимённом HTML-шаблоне. Для тёмной темы в CSS используйте селекторы с `.dark` или `.amoled`. Явный `PLUGIN_COLOR` имеет приоритет. Принимаются цвета `#RGB` и `#RRGGBB`. Значение `PLUGIN_ICON` выбирает встроенный значок. [Пример метаданных](custom_module.md).

### Шаг 1: Маршруты и инъекция виджета (`custom/web/routes/my_plugin.py`)

```python
"""
Краткое описание веб-плагина (отображается в подсказке в настройках).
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

# Необязательно: если не задать, название унаследуется от custom/modules/my_plugin.py
# или автоматически сформируется из имени файла (my_plugin -> My Plugin)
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
    """Подключение CSS/JS на страницы панели. core/web/app.py автоматически защитит хук по состоянию плагина."""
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

Что делает ядро (`core/web/app.py`) автоматически:
- Все `@routes.*` оборачиваются проверкой `is_plugin_enabled("web:my_plugin")` — при отключении маршруты сразу возвращают `404`.
- Все инъекции `<link>` и `<script>`, указывающие на `/static/custom/`, автоматически помечаются атрибутом `data-custom-plugin="web:my_plugin"`.
- При включении плагина в `/settings` сервер (`extract_custom_web_assets`) передаёт список его CSS/JS на клиент с учётом RBAC текущего пользователя, и браузер подгружает их без перезагрузки страницы.

### Шаг 2: Мгновенное снятие/подключение UI без перезагрузки (`custom/web/static/my_plugin.js`)

Чтобы виджет исчезал и появлялся в интерфейсе **мгновенно без перезагрузки страницы**, подпишитесь на событие `panel:custom-plugin-toggle` и вызовите `event.preventDefault()`:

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
        // Здесь же запускайте MutationObserver / слушатели событий
    }

    function unmountWidget() {
        mounted = false;
        if (observer) {
            observer.disconnect();
            observer = null;
        }
        document.getElementById('myPluginBtn')?.remove();
    }

    // Реакция на мгновенное переключение в WebUI или синхронизацию с Telegram
    window.addEventListener('panel:custom-plugin-toggle', event => {
        const detail = event && event.detail;
        if (!detail || detail.pluginId !== PLUGIN_ID) return;
        event.preventDefault(); // Сообщает settings.js, что плагин сам управляет DOM (без reload)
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

> Если скрипт не обрабатывает `panel:custom-plugin-toggle`, `settings.js` автоматически отключит его `<link data-custom-plugin>` и удалит элементы `[data-custom-plugin]`, а при необходимости выполнит безопасную перезагрузку страницы.

---

## 🔄 Синхронизация между бот-плагином и веб-плагином

Открытое окно плагинов в видимой вкладке запрашивает `GET /api/settings/plugins` каждые пять секунд. Для изменения одного плагина отправляйте в `POST /api/settings/plugins` только изменённый ключ, например `{"web:my_plugin": false}`. Так изменения других плагинов из Telegram сохранятся.

Telegram-бот и WebUI (`aiohttp`) работают **в одном Python-процессе и одном event loop**, поэтому синхронизация между `custom/modules/my_plugin.py` и `custom/web/routes/my_plugin.py` строится по 4 правилам:

1. **Единое имя файла (stem)** — называйте оба файла одинаково (`custom/modules/my_plugin.py` и `custom/web/routes/my_plugin.py`). Тогда в настройках плагинов отобразятся понятные локализованные названия, а шаблон `custom/web/templates/my_plugin.html` автоматически привяжется к `web:my_plugin`.
2. **Общая логика в `custom/<name>_core.py`** — выносите бизнес-логику, валидацию, кэш и работу с БД в отдельный файл прямо в корне `custom/` (корневые `.py` файлы в `custom/` не попадают в список плагинов как отдельные переключатели) и импортируйте его из обоих плагинов:
   ```python
   from custom.my_plugin_core import get_state, update_state
   ```
3. **Общее зашифрованное хранилище в `bot.db`** — сохраняйте настройки плагина через `core.config`:
   ```python
   from core import config

   saved = await config.get_bot_config("custom_my_plugin", {"enabled_mode": "auto"})
   await config.set_bot_config("custom_my_plugin", saved)
   ```
   Данные шифруются через `Fernet` (`DATA_ENCRYPTION_KEY`) и доступны сразу и боту, и WebUI.
4. **Проверка состояния и взаимные уведомления**:
   - Проверить, активна ли связанная часть плагина, можно в любой момент через `config.is_plugin_enabled("module:my_plugin")` или `config.is_plugin_enabled("web:my_plugin")`.
   - Из WebUI в Telegram: используйте `bot = request.app.get("bot")` и `core.messaging.send_alert(bot, ...)`.
   - Из бота в WebUI (SSE): добавляйте уведомления в `core.shared_state.WEB_NOTIFICATIONS`.
   - **RBAC должен совпадать с обеих сторон**: в боте проверяйте `auth.is_allowed(user_id, ...)` / `user_id == config.ADMIN_USER_ID`, а в WebUI — `get_current_user(request)` и `core.rbac.is_admin(user)` / `core.rbac.is_root(user)`.

---

## 🏗️ Встроенный веб-модуль ядра (`core/web/`)

Веб-слой ядра находится в `core/web/` и построен на **aiohttp** + **Jinja2**. Каждый компонент отвечает за свою область:

| Файл | Назначение |
|------|-----------|
| `core/web/app.py` | Инициализация, маршруты, lifecycle |
| `core/web/views.py` | HTML-страницы (Jinja2) |
| `core/web/auth.py` | Аутентификация |
| `core/web/api_system.py` | Системные API |
| `core/web/api_nodes.py` | API нод |
| `core/web/streaming.py` | SSE-потоки (в том числе история графиков) |
| `core/web/middlewares.py` | WAF, CSRF, Rate Limiting |

---

## 📋 Обзор архитектуры

```
Браузер (Frontend)
    ↓ HTTP / SSE
core/web/middlewares.py (WAF → Rate Limit → CSRF)
    ↓
core/web/app.py (маршрутизация)
    ├── views.py       → Jinja2 HTML
    ├── api_system.py  → JSON API
    ├── api_nodes.py   → JSON API
    ├── streaming.py   → SSE потоки (включая историю графиков)
    └── auth.py        → Аутентификация
    ↓
core/shared_state.py (in-memory данные)
core/nodes_db.py (SQLite)
core/metrics_history.py (SQLite, история метрик)
core/messaging.py (Telegram уведомления)
```

---

## 🚀 Вариант 1: Добавление API-эндпоинта

Если вам нужен JSON API на базе `aiohttp`, добавьте хендлер в `core/web/api_system.py`.

### Шаг 1: Создание хендлера

**Файл:** `/opt/tg-bot/core/web/api_system.py`

```python
# Add to the end of the file before route definitions
@routes.post("/api/my-feature")
async def api_my_feature(request):
    """Example authorized JSON endpoint."""
    user = get_current_user(request)
    if not user:
        return web.json_response({"error": "Unauthorized"}, status=401)

    data = await request.json()
    param = str(data.get("param", ""))[:100]
    return web.json_response({"status": "ok", "user_id": user["id"], "data": param})
```

### Шаг 2: Регистрация маршрута

**Файл:** `/opt/tg-bot/core/web/api_system.py`

В `api_system.py` уже объявлен `routes = web.RouteTableDef()`. Декоратор `@routes.post(...)` из примера выше регистрирует маршрут; отдельный список `system_routes` создавать не нужно.

### Шаг 3: Вызов из JavaScript

**Файл:** `/opt/tg-bot/core/static/js/dashboard.js` (или создайте свой `.js`)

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
> ⚠️ **Важно:** изменяющие `/api/` запросы проходят CSRF middleware. Передавайте значение cookie `csrf_token` в заголовке `X-CSRF-Token`; не отключайте middleware для нового endpoint.

---

## 🚀 Вариант 2: Добавление HTML-страницы

Если вам нужна полноценная страница с UI.

### Шаг 1: Создание HTML-шаблона

**Файл:** `/opt/tg-bot/core/templates/my_feature.html`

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

    <!-- Custom content -->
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

### Шаг 2: Добавление view

**Файл:** `/opt/tg-bot/core/web/views.py`

```python
async def my_feature_page(request):
    """Feature page view."""
    user = get_current_user(request)
    if not user:
        raise web.HTTPFound("/login")

    lang = get_user_lang(user["id"])

    # Collect strings for frontend i18n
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

### Шаг 3: Регистрация маршрута

**Файл:** `/opt/tg-bot/core/web/views.py`
В `views.py` используйте существующую таблицу `routes`:

```python
@routes.get("/my-feature")
async def my_feature_page(request):
    ...
```

### Шаг 4: Создание JavaScript

**Файл:** `/opt/tg-bot/core/static/js/my_feature.js`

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

## 🔗 Вариант 3: Связь WebUI с Telegram-ботом

Для двусторонней связи между WebUI и ботом используйте `shared_state` и `messaging`.

### Отправка уведомления из WebUI в Telegram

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

### Отправка данных из бота в WebUI (через SSE)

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

### Чтение общего состояния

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

## 🔒 Безопасность

### Обязательные правила
1. Проверяйте пользователя через `get_current_user(request)`; не читайте несуществующий `request["session"]`.
2. Для операций администратора используйте `core.rbac.is_admin(user)`; проверку делайте в каждом API/callback handler.
3. Изменяющие `/api/` requests должны пройти CSRF middleware с заголовком `X-CSRF-Token`.
4. Валидируйте тип, диапазон и размер входных данных; авторизация не заменяет валидацию.
5. Не отправляйте node tokens, passwords или иные секреты в browser payloads. Клиентское шифрование не является проверкой прав доступа.

---

## 📝 Добавление переводов для WebUI

**Файл:** `/opt/tg-bot/core/i18n.py`

Все строки для веб-интерфейса имеют префикс `web_`:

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

## 🔄 Перезапуск

После всех изменений:

**Systemd:**
```bash
sudo systemctl restart tg-bot
```

**Docker:**
```bash
docker compose restart
```

✅ **Готово!** Ваш веб-модуль интегрирован с ботом и WebUI.
