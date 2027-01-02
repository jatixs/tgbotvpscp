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
    if not isinstance(data, dict) or not isinstance(data.get("value"), str):
        return web.json_response({"error": "Invalid value"}, status=400)
    return web.json_response({"status": "ok", "echo": data["value"][:100]})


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

Список плагинов в WebUI доступен администраторам и владельцу. Включать и отключать плагины в WebUI и Telegram может только владелец (`TG_ADMIN_ID`).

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

   async def set_mode(mode):
       saved = await config.get_bot_config("custom_my_plugin", {"enabled_mode": "auto"})
       saved["enabled_mode"] = mode
       await config.set_bot_config("custom_my_plugin", saved)
   ```
   Данные шифруются через `Fernet` (`DATA_ENCRYPTION_KEY`) и доступны сразу и боту, и WebUI.
4. **Проверка состояния и взаимные уведомления**:
   - Проверить, активна ли связанная часть плагина, можно в любой момент через `config.is_plugin_enabled("module:my_plugin")` или `config.is_plugin_enabled("web:my_plugin")`.
   - Из WebUI в Telegram: используйте `bot = request.app.get("bot")` и `core.messaging.send_alert(bot, ...)`.
   - Для уведомлений из бота также используйте `send_alert()`. Веб-панель получит событие через SSE.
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
core/web/middlewares.py (Security headers → HTTPS → Rate Limit → CSRF → WAF)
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

## 🚀 Шаг 1. Обработчик API

Добавьте обработчик в `core/web/api_system.py`. Декоратор использует существующую таблицу `routes`. В этом примере пользователю возвращается только его собственный текст.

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

## 🚀 Шаг 2. HTML-страница

Страница ниже вызывает обработчик из первого примера. Добавьте переводы из раздела ниже и зарегистрируйте маршрут в `core/web/views.py`. Функция `_render_html_response()` использует Jinja2 и устанавливает cookie для CSRF.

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

## 🔗 Уведомления Telegram и WebUI

Для реального события мониторинга вызывайте `send_alert()` из `core/messaging.py`. Например, после обнаружения превышения порога CPU используйте существующую подписку `resources`. В обработчике WebUI сначала проверьте сессию и права на операцию. Экземпляр бота доступен через `request.app["bot"]`, если он передан при создании приложения.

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

Не добавляйте записи в `WEB_NOTIFICATIONS` вручную. `send_alert()` определяет получателей, формирует запись с ID и временем, сохраняет историю и отправляет уведомления. Если подписчиков нет, запись не создаётся. Для собственного типа события предусмотрите настройку подписки. Настройки хранятся по ID пользователя, например `ALERTS_CONFIG.get(uid, {}).get("resources", False)`.
---

## 🔒 Безопасность

### Обязательные правила
1. Проверяйте пользователя через `get_current_user(request)`; не читайте несуществующий `request["session"]`.
2. Для операций администратора используйте `core.rbac.is_admin(user)`; проверку делайте в каждом API/callback handler.
3. Для новых маршрутов POST, PUT и DELETE в `/api/` передавайте значение cookie `csrf_token` в заголовке `X-CSRF-Token`.
4. Валидируйте тип, диапазон и размер входных данных; авторизация не заменяет валидацию.
5. Не отправляйте node tokens, passwords или иные секреты в browser payloads. Клиентское шифрование не является проверкой прав доступа.

---

## 📝 Добавление переводов для WebUI

**Файл:** `/opt/tg-bot/core/i18n.py`

После определения `STRINGS` добавьте ключи в оба языковых раздела.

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

## 🔄 Перезапуск

После всех изменений:

**Systemd:**
```bash
sudo systemctl restart tg-bot
```

**Docker:**

После изменения встроенного кода пересоберите образ из корня проекта. Для профиля `root` замените `secure` на `root` и `bot-secure` на `bot-root`.

```bash
docker compose --profile secure up -d --build bot-secure
```

✅ **Готово!** Ваш веб-модуль интегрирован с ботом и WebUI.
