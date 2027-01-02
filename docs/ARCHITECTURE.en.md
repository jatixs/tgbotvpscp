# 📘 Project Architecture: VPS Manager Telegram Bot

[Русский](ARCHITECTURE.md) · [Changelog](CHANGELOG.en.md) · [Operations Center](OPERATIONS.en.md)

## 🎯 System Overview

**VPS Manager Telegram Bot** is a professional infrastructure management system built on modern asynchronous architecture. The project implements an **Agent-Client** pattern, where the central bot manages a network of remote servers through a unified API.

### 🏗 Architectural Principles

1. **Modularity** — each function is isolated in a separate module
2. **Asynchronicity** — full asyncio support for high performance
3. **Security** — multi-level protection (WAF, Rate Limiting, encryption)
4. **Scalability** — support for unlimited number of remote nodes
5. **Fault Tolerance** — Watchdog system and automatic restart
6. **Separation of Concerns** — web layer in `core/web/`, bot logic in `modules/`

## 🔒 HTTPS and Node Enrollment

`WEB_PUBLIC_URL` is the canonical public HTTPS origin for the panel. Managed TLS configures Nginx and Certbot; an external reverse proxy must issue and renew its own certificate. Systemd WebUI listens on loopback by default, and Docker publishes its port only on host loopback.

HTTPS supports DNS names and globally routable public IPv4 addresses. Let's Encrypt IP certificates use the short-lived profile and are valid for 160 hours. HTTP-01 requires inbound TCP port 80; managed renewal is checked hourly. Private/local IP addresses are not supported.

New agents use the HTTPS origin. `GET /api/agent/https` advertises the URL without a token; bootstrap sends the secret in `X-Node-Token`, and heartbeats are HMAC-signed. An updated agent validates TLS and the same hostname, then persists the HTTPS URL. During migration from an older systemd install, a restricted HTTP bridge temporarily handles only discovery/bootstrap and signed heartbeats. After updating every agent, run `tgcp-bot tls status`, then `tgcp-bot tls finalize`.

Browser pages use numeric node IDs. Agent tokens are never placed in URLs or browser-facing JSON responses.

---

## 📂 Project Structure

### 🔹 Root Level

`network_validation.py` provides shared public-address validation for agent and node speed tests. It is retained in both installation modes; agent modules must not depend on `node/`, which is removed during systemd installation.

The SSH monitor reads journal records from both `sshd` and `sshd-session` (newer OpenSSH versions). SSH and Fail2Ban file monitors use `tail -F` to survive log rotation. Report read errors are distinguished from empty event lists; the SSH report filters login events before limiting the selection.

```
/opt/tg-bot/
├── bot.py                    # Entry point, application initialization
├── watchdog.py              # Health monitoring, auto-restart
├── migrate.py               # Data migration system
├── manage.py                # CLI for bot management
├── .env                     # Configuration (secrets, tokens)
├── scripts/watchdog_broker.py # Docker watchdog broker
├── requirements.in          # Direct dependencies
├── requirements.txt         # Python dependencies
├── docker-compose.yml       # Docker configuration
├── Dockerfile               # Container image
└── deploy.sh               # Automated installer
```

#### **bot.py** — Main Application File
**Purpose:** System entry point, orchestrator of all components

**Core Functions:**
- Initialize Aiogram Bot and Dispatcher with MemoryStorage
- Connect SQLite database (Tortoise ORM)
- Start web server via `core/web/app.py` on `WEB_SERVER_PORT` (default 8080)
- Register **20 built-in modules** and middleware
- Handle lifecycle events (startup/shutdown)
- Integrate with Sentry for error monitoring
- Categorized menu: Monitoring, Management, Security, Tools, Settings
- Fallback handler for unrecognized commands (returns random interesting facts from uselessfacts API, seamlessly translated via Google Translate)

**Module Registration:**
In `bot.py`, `MODULE_CONFIG` assigns five built-in modules to `ModuleTier.ALWAYS_ON` and fifteen to `ModuleTier.ON_DEMAND`. Handlers check permissions separately with `core.auth.is_allowed()`.

**Technologies:** Aiogram 3.x, AsyncIO, Tortoise ORM

---

#### **watchdog.py** — Monitoring System
**Purpose:** Ensure continuous bot operation

**Core Functions:**
- Check bot process activity (health check)
- Automatic restart on failure
- Send status notifications (start/stop/crash)
- Log system events
- Check the bot log for errors

**Operating Modes:**
- Systemd service (classic installation)
- Docker container (containerization)

---

### 🔹 Directory `core/` — System Core

```
core/
├── config.py               # Central configuration
├── auth.py                 # Authorization system (Telegram)
├── i18n.py                 # Internationalization
├── keyboards.py            # UI element generation
├── messaging.py            # Notification system
├── middlewares.py          # Anti-spam, filters (Telegram)
├── utils.py                # Helper utilities
├── nodes_db.py             # Node database (Tortoise ORM)
├── metrics_history.py      # Chart metrics history (3 min … 7 days)
├── models.py               # ORM models
├── orchestrator.py         # Memory Orchestrator (Lazy Loading / GC / hot plugins)
├── plugins.py              # Custom plugin registry (custom/) & synchronized toggling
├── telegram_security.py    # Private chats and user-bound callbacks
├── shared_state.py         # Global state (in-memory)
├── tasks.py                # Background tasks (monitoring, cleanup)
├── web/                    # 🌐 Web server (details below)
│   ├── app.py              # Aiohttp initialization, routing
│   ├── auth.py             # Authentication (Web)
│   ├── middlewares.py      # WAF, Rate Limiting, CSRF
│   ├── api_nodes.py        # Node management API
│   ├── api_system.py       # System settings API
│   ├── streaming.py        # Server-Sent Events (SSE)
│   ├── notification_state.py # WebUI notification history
│   ├── webpush.py          # Web Push notifications (VAPID / RFC 8291)
│   └── views.py            # HTML views (Jinja2)
├── static/                 # CSS, JS, images
│   ├── css/
│   │   ├── login.css       # Auth styles
│   │   ├── main.css        # Tailwind base styles
│   │   └── style.css       # Components and animations
│   └── js/
│       ├── common.js       # Encryption, modals, toast
│       ├── chart_range.js  # Chart period selector and history polling
│       ├── dashboard.js    # Dashboard logic and SSE
│       ├── login.js        # Authentication
│       ├── nodes_monitor.js # Node monitoring
│       ├── settings.js     # Settings and notifications
│       ├── reset_password.js # Password reset
│       └── theme_init.js   # Theme management
└── templates/              # HTML templates (Jinja2)
    ├── dashboard.html      # Main dashboard
    ├── login.html          # Login page
    ├── nodes_monitor.html  # Node monitoring
    ├── reset_password.html # Password reset
    ├── settings.html       # Settings
    └── terminal.html       # Web SSH terminal
```

---

#### **config.py** — Configuration Center
**Purpose:** Centralized settings management

**Loaded Parameters:**
- `TG_BOT_TOKEN` (`TOKEN`) — Telegram bot token
- `ALERT_BOT_TOKEN` — Gateway bot token (optional)
- `ALERT_AGENT_NAME` — public agent name in Gateway summaries
- `TG_ADMIN_ID` (`ADMIN_USER_ID`) — Main administrator ID
- `TG_CLIENT_ID` — Telegram client ID. Defaults to the bot ID from the token.
- `TG_CLIENT_SECRET` — optional installer setting. It does not select the login verification method.
- `WEB_SERVER_HOST`, `WEB_SERVER_PORT` — Web server settings
- `DEPLOY_MODE` — runtime (`systemd` or `docker`)
- `INSTALL_MODE` — permission profile (`secure` or `root`)
- `DEFAULT_LANGUAGE` — Default language
- `ENABLE_WEB_UI` — Enable web interface
- Directory paths (logs, config, backups)

**Functions:**
- `get_bot_config()` — Read encrypted configs
- `set_bot_config()` — Save with Fernet encryption
- `save_system_config()` — Write system settings
- `save_keyboard_config()` — Keyboard configuration
- `save_plugins_config()` / `is_plugin_enabled()` — Custom plugins state (`plugins_config` in `bot.db`)
- `setup_logging()` — Logging setup (Debug/Release)

---

#### **auth.py** — Authorization System (Telegram)
**Purpose:** Bot user access control

**Role Hierarchy:**
1. **Root/Owner** (ADMIN_USER_ID) — full access, including dangerous operations
2. **Admins** — node management, user management, link generation
3. **Users** — statistics viewing only

**Functions:**
- `core.rbac.is_root()` — Check owner status
- `core.rbac.is_admin()` — Check administrative rights
- `is_allowed()` — Validate command access
- `load_users()` / `save_users()` — Encrypted user list management
- `refresh_user_names()` — Update names via Telegram API

**Storage:** key `users` in the `bot_config` table of `config/bot.db` (Fernet)

---

#### **i18n.py** — Internationalization System
**Purpose:** Multi-language interface support

**Supported Languages:**
- Russian (ru) — primary
- English (en) — full translation

**Translation Structure:**
```python
STRINGS = {
    "ru": {"key_name": "Русский текст"},
    "en": {"key_name": "English text"},
}
```

**Core Functions:**
- `get_text(key, lang)` — Get translation (alias `_()`)
- `get_user_lang(user_id)` — User language from cache
- `set_user_lang(user_id, lang)` — Set language
- `I18nFilter` — Aiogram filter for intercepting buttons in any language

**Storage:** Language settings in `shared_state.USER_SETTINGS`

---

#### **keyboards.py** — UI Generator
**Purpose:** Dynamic Telegram keyboard creation

**Keyboard Types:**
1. **Reply Keyboard** — Main categorized menu
2. **Inline Keyboard** — Callback buttons in messages

**Functions:**
- `get_main_reply_keyboard(user_id)` — Main menu (5 categories)
- `get_subcategory_keyboard(category, user_id)` — Category submenu
- `get_manage_users_keyboard()` — User management
- `get_keyboard_settings_inline()` — Button visibility settings
- `get_plugins_settings_inline()` — Enable/disable `custom/` plugins (owner only)

**Adaptivity:** Buttons automatically hide/show based on:
- User role (Root/Admin/User)
- Installation mode (`INSTALL_MODE`: root/secure)
- Visibility configuration (`KEYBOARD_CONFIG`)


**Generation Features:**
- **Dynamic Pagination:** Buttons are adaptively arranged in a 2-column grid (`get_subcategory_keyboard`).
- **Visibility Control:** Admins can hide/show modules via `KEYBOARD_CONFIG`.
- **Role-based Access:** Button filtering based on roles (Root/Admin/User) and deployment mode.
---

#### **messaging.py** — Notification System
**Purpose:** Centralized message and alert sending

**Functions:**
- `send_alert()` — selects authorized recipients using event subscriptions and per-node overrides.
  - HTML markup support
  - Automatic translation to recipient's language
  - Duplication to web panel via SSE
- `delete_previous_message()` — Delete old message (anti-spam)
- `send_support_message()` — Support link

**Notification Types:**
- ⚠️ Resource threshold exceeded (CPU/RAM/Disk)
- 🔒 SSH logins to server
- 🛡️ IP ban via Fail2Ban
- 📡 Node downtime (configurable offline timeout, default 20 s)
- 🚀 System events (bot start/restart)

**Delivery Channels:**
- Telegram API (direct delivery)
- Web panel via `WEB_NOTIFICATIONS` deque + SSE
- Logging to `logs/bot/bot.log`

---

#### **middlewares.py** — Middleware Layer (Telegram)
**Purpose:** Request processing before bot handler invocation

**1. SpamThrottleMiddleware:**
- Repeating the same action within 5 seconds is throttled per user.
- Last request time stored in memory
- Applied globally for messages and callback queries

**2. AutoDeleteMessageMiddleware:**
- Attempts to delete the incoming message after the handler returns.

**3. CallbackTTLMiddleware:**
- Ordinary menu buttons expire 30 seconds after the last edit or initial send. A stale click triggers a warning and an attempt to delete the menu. Update confirmations use the plan expiry. See `CallbackTTLMiddleware` for the self-test, memory statistics and Gateway reply exceptions.

---

#### **utils.py** — Utilities and Helpers
**Purpose:** Common helper functions

**Formatting:**
- `format_traffic(bytes_value, lang)` — Convert bytes to KB/MB/GB
- `format_uptime(seconds, lang)` — Convert seconds to readable format
- `get_country_flag(ip_or_code)` — Get country flag by IP (GeoIP)

**Security:**
- `encrypt_for_web(text)` — Fernet with the `fw1:` prefix for selected SSE fields and protected API payloads
- `decrypt_for_web(data)` — Client-side decryption
- `log_audit_event()` — audit-event recording; operators must define retention and compliance requirements separately
- `mask_sensitive_data()` — Mask IPs, tokens, passwords in logs

**System:**
- `get_host_path()` — Correct Docker paths (`/proc_host`)
- `get_app_version()` — Version from CHANGELOG
- `get_server_timezone_label()` — Server timezone
- `generate_favicons()` — Generate PWA icons

**Service Configuration:**
- `load_services_config()` / `save_services_config()` — Work with the `services` key in `bot_config` (Fernet)

---

#### **nodes_db.py** — Node Database
**Purpose:** Remote server management via Tortoise ORM

**ORM:** Tortoise ORM + SQLite (`config/node.db`).

When only the legacy `config/nodes.db` exists, `migrate_nodes_database()` checkpoints the WAL, checks database integrity and creates `config/nodes.db.pre-migration.bak` before renaming the database to `node.db`. Migration errors stop startup.

**Core Functions:**
- `init_db()` — Initialize database and schema
- `create_node()` — Register new node (generate token)
- `get_node_by_token()` — Search by authorization token
- `update_node_heartbeat()` — Update metrics (CPU, RAM, Disk)
- `get_all_nodes()` — List all servers
- `delete_node()` — Delete node (together with its metrics history)

Every heartbeat also feeds a sample into `metrics_history` (network speed is derived from the `net_rx`/`net_tx` counter delta between heartbeats).

---

#### **metrics_history.py** — Chart Metrics History
**Purpose:** store agent and node CPU/RAM/disk/network for charts with a selectable period (Zabbix/Grafana style)

**Storage (table `metric_samples`, sliding window like RRD):**

| Tier (`res`) | Step | Retained | Serves periods |
|--------------|------|----------|----------------|
| `0` — raw samples | 2 s (agent) / heartbeat (node) | 1 h 10 min | 3m, 10m, 30m, 1h |
| `60` — minute buckets | 60 s | 25 h | 3h, 6h, 12h |
| `300` — five-minute buckets | 300 s | 7 d 2 h | 1d, 3d, 7d |

**How it works:**
- `record_sample()` — queues a sample in an in-memory buffer; network speed is stored in bytes/s (from counters or a ready rate)
- `maintenance_loop()` (background task `metrics-history`): flushes the buffer to the DB every 10 s with a single `bulk_create`, rebuilds the 60/300 s buckets for the last 3/15 minutes idempotently once a minute (after startup — for the whole retention of the lower tier), and deletes rows past retention every 10 minutes
- `query_series(source, range, since)` — picks the tier for the period and, when needed, averages down to the output step (6h → 120 s, 12h → 180 s, 3d → 15 min, 7d → 30 min); `since` yields increments for the `/api/events/metrics` SSE stream
- Sources: `agent` and `node:<id>`; deleting a node drops its history

**Footprint:** at steady state ≈ 5–6k rows per source (~0.5 MB); the database does not grow unbounded, SQLite reuses freed pages.

---

#### **models.py** — ORM Models
**Purpose:** Data structure definition (Tortoise ORM)

**Models:**
- `Node` — node configuration, statistics and billing
- `NodeOperation`, `NodeClientUpdate` — commands and node client update jobs
- `MetricSample`, `NetworkSample`, `PingSample` — resource, interface traffic and latency history
- `WebPushSubscription` — browser push subscriptions

**Migrations:** Managed via Aerich (`aerich.ini`)

---

#### **orchestrator.py** — Memory Orchestrator
**Purpose:** Dynamic module loading management to save RAM

**Functions:**
- Lazy Loading of "heavy" modules (e.g., matplotlib in speedtest)
- Unloading modules from memory after 5 minutes of inactivity (Garbage Collection)
- Protection against RAM exhaustion on low-end VPS
- Management of dependencies and handler registration (aiogram)
- Runtime enable/disable for `custom/modules/` plugins (`set_module_enabled`), live handler and keyboard hook guards, background task cancellation/restart without restarting the bot

---

#### **shared_state.py** — Global State
**Purpose:** In-memory storage for high performance

**Key Structures:**
- `ALLOWED_USERS: dict` — Authorized user cache
- `USER_SETTINGS: dict` — Language settings
- `USER_NAMES: dict` — User names (Telegram)
- `AUTH_TOKENS: dict` — single-use WebUI login tokens
- `NODE_TRAFFIC_MONITORS: dict` — Active traffic monitors
- `ALERTS_CONFIG: dict` — Per-user notification preferences
- `AGENT_HISTORY: deque` — Last 60 agent samples for SSE (current network speed); long-term history lives in `metrics_history`
- `WEB_NOTIFICATIONS: deque` — Web panel notifications
- `WEB_USER_LAST_READ`, `WEB_USER_CLEARED_AT` — per-user read and clear timestamps
- `WEB_USER_DISMISSED` — event IDs hidden by each user

**Features:**
- `collections.deque` for memory limitation
- Periodic cleanup via `gc.collect()`

---

#### **tasks.py** — Background Tasks
**Purpose:** Periodic processes launched at web server startup

**agent_monitor():**
- Updates agent public IP cache (`AGENT_IP_CACHE`)
- Updates country flag (`AGENT_FLAG`)
- Measures agent ping (`AGENT_PING_CACHE`)
- Records metrics history to `AGENT_HISTORY` (CPU%, RAM%, RX, TX) and passes the sample to `metrics_history.record_sample()`

**metrics_history.maintenance_loop() — every 10 seconds:**
- Flushes the sample buffer into the `metric_samples` table
- Builds minute and five-minute buckets once a minute
- Deletes data past retention (70 min / 25 h / 7 d 2 h) every 10 minutes

**cleanup_monitor() — every 600 seconds:**
- Removes expired web sessions
- Cleans `RESET_TOKENS` (TTL 10 min)
- Cleans `AUTH_TOKENS` (TTL 5 min)
- Cleans `CSRF_TOKENS` (TTL 1 hour)
- Resets `LOGIN_ATTEMPTS` per IP (5 min window)

---

### 🔹 Directory `core/web/` — Web Server

The web layer is implemented as a separate package with clear separation of concerns:

```
core/web/
├── app.py              # Initialization, routing, lifecycle
├── auth.py             # Authentication (OIDC, Telegram widget, password, magic link)
├── middlewares.py      # WAF, Rate Limiting, CSRF Protection
├── api_nodes.py        # aiohttp-based API for nodes (heartbeat, CRUD, commands)
├── api_system.py       # aiohttp-based API for settings, logs, users, Web Push
├── streaming.py        # Server-Sent Events (5 streams, incl. chart history)
├── webpush.py          # Web Push module (RFC 8291 aes128gcm, VAPID, delivery)
└── views.py            # HTML pages (Jinja2 rendering)
```

#### **app.py** — Web Server Entry Point
**Purpose:** Create and configure aiohttp Application

**Functions:**
- Creates `aiohttp.web.Application` with middleware stack
- Registers routes from 5 modules (views, auth, nodes, system, streaming)
- Serves static files (`/static/`)
- Launches background tasks from `tasks.py` on startup
- Handles graceful shutdown via `shutdown_event`

**Routing:**
```text
view_routes      → HTML pages
auth_routes      → Authentication
node_routes      → Node API
system_routes    → System API (including Web Push)
streaming_routes → SSE streams
```

---

#### **auth.py** (web) — Web Panel Authentication
**Purpose:** Multiple login methods with different session TTLs and OpenID Connect support

**Authentication Methods:**

| Method | Session TTL | Available To |
|--------|-----------|--------------|
| Telegram Login (OIDC) | 30 days | All bot users |
| Telegram Widget (legacy HMAC) | 30 days | All bot users |
| Password (Argon2) | 7 days | Main admin only |
| Magic Link | 30 days (session) / 5 min (link) | All bot users |

**Endpoints:**
- `POST /api/auth/telegram` — Telegram authorization (OIDC ID token via JWT RS256 or legacy HMAC)
- `POST /api/auth/webapp` — Authorization via Telegram WebApp
- `POST /api/login/password` — Password login (ADMIN only)
- `POST /api/login/request` — Request magic link (sends to Telegram)
- `GET /api/login/magic?token=...` — Activate magic link
- `POST /logout` — Logout and delete session
- `POST /api/login/reset` — Request password reset
- `POST /api/reset/confirm` — Reset password by token
- `GET /api/security/telegram_only_mode` — Current Telegram-only mode state
- `POST /api/security/telegram_only_mode` — Toggle Telegram-only mode

**Security:**
- Telegram ID Token verification: JWKS caching from `https://oauth.telegram.org/.well-known/jwks.json`, RS256 signature, issuer (`https://oauth.telegram.org`), audience (`TG_CLIENT_ID`), and expiry (exp) validation.
- `telegram_only_mode`: hides password login form and ID magic link options to prevent brute-force attacks.
- Rate limiting: 5 attempts per 5 minutes (per IP)
- Password verification against an Argon2 hash.
- The server verifies the OIDC signature and claims for `id_token` and checks the HMAC using the bot token for legacy widget data. The request format determines which check runs.
- CSRF tokens expire after one hour.

---

#### **webpush.py** (web) — Web Push Notifications
**Purpose:** Background Push Notifications for PWA and desktop browsers (RFC 8291, RFC 8292)

**Functions:**
- VAPID keypair management (NIST P-256 EC key generation, secure storage in `webpush_vapid`)
- Payload encryption according to `aes128gcm` using HKDF
- Asynchronous HTTP delivery to browser push services (Google FCM, Apple APNs, Mozilla Autopush)
- Expired subscription handling (HTTP 404 / 410 Gone) with automatic database purging
- System alerts dispatching: CPU/RAM/Disk threshold violations, node downtime, SSH logins, Fail2ban bans

#### **middlewares.py** (web) — request handling

`create_web_app()` installs security headers, HTTPS enforcement, rate limiting, CSRF and request filtering in that order.

- **API rate limit.** Each IP and path under `/api/` shares a limit of 100 requests per minute across POST, PUT and DELETE. Excess requests receive HTTP 429. Proxy header handling depends on `TRUSTED_PROXIES`.
- **CSRF.** The server checks tokens on POST, PUT and DELETE under `/api/`, except for `/api/heartbeat`, `/api/login/*` and `/api/auth/*`.
- **WAF.** The filter looks for patterns associated with SQL injection, XSS, path traversal and command injection. It complements authorization and input validation.

---

#### **api_nodes.py** — Node Management API
**Purpose:** CRUD operations and heartbeat protocol

**Note:**
- `GET /api` and `GET /api/` return an API JSON index instead of metrics.
- Opening `GET /api/events*` directly in a browser is not supported; these routes are internal SSE streams for WebUI only.

**Key Endpoint — `/api/heartbeat`:**
- Nodes send status with HMAC signature
- Updates metrics: CPU, RAM, Disk, Uptime, Network Speed
- Processes SSH logins → sends alerts
- Returns command queue for the node

**Endpoints:**
```
GET  /api/heartbeat                     — Health probe
GET  /api/agent/https                   — Public HTTPS origin advertised to agents
GET  /api/node/bootstrap                — Bootstrap using X-Node-Token
POST /api/heartbeat                     — Node heartbeat with HMAC signature
GET  /api/nodes/list                    — Node list (encrypted)
POST /api/nodes/add                     — Add node
POST /api/nodes/delete                  — Delete node
POST /api/nodes/rename                  — Rename (admin only)
GET  /api/nodes/monitor/list            — Data for monitoring page
GET  /api/nodes/monitor/detail?node_id= — Node details by numeric ID (WebUI session)
GET  /api/nodes/monitor/services?node_id= — Services by numeric ID (WebUI session)
POST /api/nodes/monitor/command         — Send command to node
POST /api/nodes/monitor/service_action  — Manage service on node
GET  /api/services                      — Managed services list
GET  /api/services/available            — Available services list
GET  /api/services/info/{name}          — Service details
POST /api/services/{action}             — Start/Stop/Restart service
POST /api/services/manage               — Add/remove service from monitoring
```

---

#### **api_system.py** — System API
**Purpose:** Settings, logs, users, updates

**Endpoints:**
```
GET  /api/logs                 — Bot logs (last 300 lines)
GET  /api/logs/system          — System logs (journalctl)
POST /api/logs/clear           — Clear logs

POST /api/settings/save        — Save notifications (alerts)
POST /api/settings/system      — Global resource thresholds and system intervals
POST /api/settings/keyboard    — Bot button visibility
GET  /api/settings/plugins     — List custom/ plugins, states, and WebUI assets (admin/root)
POST /api/settings/plugins     — Enable/disable custom/ plugins at runtime (owner only)
POST /api/settings/metadata    — Favicon, Title, Description (SEO)
POST /api/settings/language    — Switch WebUI language

POST /api/users/action         — Add/delete users
GET  /api/sessions/list        — Active web sessions
POST /api/sessions/revoke      — Revoke session
POST /api/sessions/revoke_all  — Revoke all other sessions

GET  /api/update/check         — Check updates (GitHub)
POST /api/update/run           — Run update

GET  /api/notifications/list   — Notification list
POST /api/notifications/read   — Mark as read
POST /api/notifications/dismiss/{notification_id} — Hide one event for the current user
POST /api/notifications/clear  — Clear the current user’s list
POST /api/traffic/reset        — Reset traffic statistics
GET  /api/agent/ipv4                    — Agent IPv4 addresses
GET  /api/agent/ipv6                    — Agent IPv6 addresses
GET  /api/auth/status                   — Check the WebUI session
GET  /api/operations                    — Filtered operation history (admin/root)
GET  /api/operations/stream?ids=1,2     — SSE for 1–50 operations (admin/root)
```

---

#### **streaming.py** — Server-Sent Events
**Purpose:** Real-time updates without WebSocket

**SSE Streams:**

**1. `GET /api/events` — Main stream:**
- `agent_stats` — CPU, RAM, Disk, Network, last 60 samples (for current speed); the charts themselves subscribe to the `/api/events/metrics` stream
- `nodes_list` — All nodes with statuses
- `notifications` — Notifications (filtered by last read)

**2. `GET /api/events/logs` — Real-time logs:**
- Bot logs — file watching (`tail -f` style)
- System logs — `journalctl --follow`

**3. `GET /api/events/node` — Specific node details:**
- Statistics, availability, billing (the modal charts subscribe to `/api/events/metrics`)
- Updates by numeric `node_id`; the agent token is not sent to the browser

**4. `GET /api/events/services` — Service Manager stream:**
- Real-time systemd service states
- Updates for the Service Manager page

**5. `GET /api/events/metrics?source=agent|node&node_id=…&range=3m…7d` — Chart history:**
- Event `metrics_history`: `{range, step, span, now, full, data}` — `data` is an encrypted (`encrypt_for_web`) JSON array of points `[{t, c, r, d, rx, tx}]`, `rx`/`tx` in bytes/s, `step` in seconds (`0` = raw points)
- The first message is a full snapshot (`full: true`), then increments at a period-dependent interval (3 s for 3m … 5 min for 7d); the last bucket is re-sent until it is complete
- Changing the period in the browser reopens the stream with a new `range`; nodes are addressed by numeric `node_id`

**Restriction:** a regular browser navigation to `GET /api/events*` returns informational text instead of metrics. Proper usage requires `EventSource` with `Accept: text/event-stream`. Likewise, `GET /api/terminal/ws` requires `Upgrade: websocket` and returns `426 Upgrade Required` for a plain HTTP request.

The format depends on the event. For example, `metrics_history` uses `encrypt_for_web()` for the `data` field.

---

#### **views.py** — HTML Views
**Purpose:** Server-side page rendering via Jinja2

**Routes:**
```
GET  /                → dashboard.html (auth required)
GET  /login           → login.html
GET  /nodes           → nodes_monitor.html
GET  /operations      → operations.html
GET  /settings        → settings.html
GET  /terminal        → terminal.html (web terminal)
GET  /reset_password  → reset_password.html
GET  /site.webmanifest → PWA manifest (JSON)
```

**Template Context:**
Context depends on the page. For panel pages, `_enrich_shell_context()` supplies `web_brand_name`, `web_version`, `user_name`, `is_main_admin` and `user_is_admin`. See the [WebUI guide](web_module_en.md) for a working `_render_html_response()` example.

---

### 🔹 Directory `modules/` — Functional Modules

```
modules/
├── selftest.py             # Server summary (CPU/RAM/Disk/IP)
├── traffic.py              # Network traffic monitoring
├── uptime.py               # Uptime without reboot
├── top.py                  # Top-10 processes by CPU
├── speedtest.py            # Speed test (iperf3 / Ookla)
├── notifications.py        # Background checks and alerts
├── users.py                # User management
├── client_alerts.py        # Gateway Bot / Alert System (Tickets, Broadcasts)
├── nodes.py                # Node management (Monitoring, Billing, UI)
├── services.py             # System services manager
├── backups.py              # Backup manager (Traffic/Config/Logs/Nodes)
├── vless.py                # VLESS link generation
├── xray.py                 # Xray Core update
├── sshlog.py               # SSH login logs
├── fail2ban.py             # Blocked IP logs
├── logs.py                 # System logs (journalctl)
├── update.py               # Bot and system update
├── reboot.py               # Server reboot
├── restart.py              # Bot restart
└── optimize.py             # System optimization
```


#### **client_alerts.py** — Gateway Bot (Support Gateway)
**Purpose:** A dedicated Telegram bot for client communication, broadcasts, and notifications.
**Features:**
- Runs in parallel with the main bot using a separate token (ALERT_BOT_TOKEN).
- **Ticket System:** Client messages are forwarded to admins as tickets with direct Reply support.
- **Mass Broadcasts:** Functionality to send informational messages to all clients (subscribers).
- **Anti-Flood:** Built-in spam protection (Throttle) preventing bot overload.
- Gateway stores subscriptions and preferences in `config/alert_subscribers.json`. Before polling, it replaces legacy tokens in `muted_nodes` with numeric node IDs.

#### **nodes.py** — Node Management (Telegram UI)
**Purpose:** Interactive remote server management directly via Telegram bot.
**Features:**
- Generate authorization tokens for new nodes in a few clicks.
- **Billing Tracking:** Built-in tracking of rent days and costs for master server and nodes.
- Detailed state monitoring (CPU/RAM/Disk/Network) presented in clean cards within Telegram.
- Delete and rename nodes via interactive menus.

#### Module interface

The orchestrator calls `register_handlers(dp)` when present. Modules can return a list of background tasks from `start_background_tasks(bot)`. Built-in menu buttons are defined in `CATEGORY_MAP` in `core/keyboards.py`. See the [module guide](custom_module_en.md) for an example.

---

#### **notifications.py** — Alert System
**Purpose:** Background monitoring and notifications

**System configuration defaults (`core/config.py`):**

| Parameter | Default | Consumer |
|---|---:|---|
| `CPU_THRESHOLD` / `RAM_THRESHOLD` / `DISK_THRESHOLD` | 90% / 90% / 95% | Resource alerts for the central server and nodes |
| `TRAFFIC_INTERVAL` | 5 s | Traffic monitoring |
| `SERVICES_INTERVAL` | 5 s | WebUI service status SSE |
| `PING_INTERVAL` | 30 s | Central server and node latency measurements |
| `NODE_OFFLINE_TIMEOUT` | 20 s | Node availability and downtime alerts |
| `RESOURCE_CHECK_INTERVAL` | 60 s | Central server resource monitoring |
| `RESOURCE_ALERT_COOLDOWN` | 1800 s | Repeated resource alerts |

**Mechanism:**
- `resource_monitor()` checks central server resources after an initial 15-second delay, then sleeps for `RESOURCE_CHECK_INTERVAL` between iterations.
- `modules/nodes.py::nodes_monitor()` checks node availability and resources, sleeping 20 seconds between iterations. Startup grace is the initial offline timeout plus 15 seconds.
- Resource alerts are generated at or above the configured thresholds; recovery alerts are generated below them. Persistent violations can trigger repeat alerts after the cooldown.
- The offline timeout is a detection threshold, not a guaranteed delivery interval; the monitor cadence and delivery latency also apply.

**Configuration and API responsibilities:**
- `POST /api/settings/system` saves global thresholds and intervals through `save_system_config_async()`.
- `POST /api/settings/save` saves notification preferences, including per-node subscriptions; it does not set resource thresholds.
- Both central server and node resource monitors use global thresholds. Per-node alert state and subscription preferences are separate.
- `send_alert()` centralizes notification delivery. Traffic, service and ping intervals do not directly schedule resource alerts.
- Runtime consumers should read current configuration values rather than retain imported scalar snapshots. Currently, some node REST handlers retain an imported offline timeout, while the node monitor and SSE read current configuration.
- The current WebUI system settings form submits both threshold and interval fields together; the two visual save groups are not independent at the payload level.

---

#### **services.py** — Service Manager
**Purpose:** Manage systemd services via bot and WebUI

**Capabilities:**
- View status of all services (ssh, docker, nginx, mysql, etc.)
- Start/Stop/Restart services
- Add/remove from monitoring list
- Real-time updates via SSE

**Security:**
- Fernet with the `fw1:` prefix for selected SSE fields and protected API payloads
- Persistent configuration: the `services` key in `bot_config` (Fernet)

---

#### **backups.py** — Backup Manager
**Purpose:** Backup management

**Categories:** Traffic / Config / Logs / Nodes

**Capabilities:**
- Manual backup creation with file delivery to Telegram
- Auto-backup with configurable timer (30 sec step → x2 after 10 min)
- Rotation: keep 5 latest copies, auto-delete oldest
- Restore and bulk deletion

The `core/backup_storage.py` module snapshots open databases through the SQLite Backup API. Node restores accept `node.db` or the legacy `nodes.db` and write to `config/node.db`. Empty archives and archives containing only `nodes.json` are rejected. Snapshots missing tables or columns from the live schema require migration before restore.

---

### 🔹 Directory `node/` — Client for Remote Servers

```
node/
├── node.py                 # Metrics and agent communication
├── operation_journal.py    # Local command journal
├── software_update.py      # Client updates
├── endpoint_migration.py   # HTTPS migration
├── Dockerfile              # Client image
└── compose.yml             # Docker deployment
```

#### **node.py** — Node Agent
**Purpose:** Lightweight client for remote VPS

**Functions:**
- Collect system metrics (CPU, RAM, Disk, Uptime, Network Speed)
- Heartbeat to main server (`POST /api/heartbeat`) with HMAC signature
- Execute commands on request from agent (selftest, speedtest, reboot)
- SSH monitoring with login log delivery
- Service management on node (on request from WebUI)

**Requirements:**
- Python 3.10+ for the node client and Python 3.11+ for the main agent.
- The client uses `requests` and `psutil`, plus `PyYAML` for YAML checks.
- Reachable public HTTPS origin on the master; managed TLS also needs inbound TCP/80

---

## 🔐 Security System

### Security Levels

#### 1️⃣ Telegram Bot Security
- **Whitelist** — Only authorized Telegram IDs
- **Role-based Access Control** — Root / Admin / User
- Repeating the same action within 5 seconds is throttled per user.

#### 2️⃣ Web Panel Security
- **Argon2** — Password hashing (OWASP recommended)
- **Server-side sessions** — Secure cookies (7–30 days TTL)
- **CSRF** — The server checks tokens on POST, PUT and DELETE under `/api/`, except for `/api/heartbeat`, `/api/login/*` and `/api/auth/*`.
- **Brute-force Protection** — up to 5 failed password attempts per IP in a rolling 5-minute window
- **Rate Limiting** — 100 requests per minute per IP and API path (POST, PUT, DELETE).
- **Magic Link** — Passwordless login via Telegram (TTL 5 min)
- **Telegram Login** — The server verifies the OIDC signature and claims for `id_token` and checks the HMAC using the bot token for legacy widget data. The request format determines which check runs.

#### 3️⃣ WAF (Web Application Firewall)
The filter looks for patterns associated with SQL injection, XSS, path traversal and command injection. It complements authorization and input validation.

#### 4️⃣ Data Encryption
- **Fernet** — encryption of `bot_config` values and selected node fields
- Fernet with the `fw1:` prefix for selected SSE fields and protected API payloads
- **HMAC** — Heartbeat message signing from nodes

#### 5️⃣ Audit Logging
**Location:** `logs/audit/audit.log`

The audit helper records security and administrative events. Mask client IPs and secrets in warning logs, restrict access to log files, and define an explicit retention period. An audit log alone does not establish regulatory compliance.

---

## 🔄 Application Lifecycle

### Startup Sequence

```
1. Load .env configuration
2. Initialize logging system
3. Connect to SQLite database (Tortoise ORM)
4. Load encrypted configs (users, alerts, services)
5. Initialize Telegram Bot and Dispatcher
6. Configure `ModuleOrchestrator` from `MODULE_CONFIG`
7. Start aiohttp WebUI using `WEB_SERVER_HOST`, `WEB_SERVER_PORT`
8. Start application and module background tasks
9. Start Telegram polling and notify the administrator
```

### Shutdown Sequence

```
1. Signal received (SIGTERM/SIGINT)
2. Stop Aiogram polling
3. Cancel background tasks (graceful, 5 sec timeout)
4. Stop web server (cleanup, 5 sec timeout)
5. Close DB connections (Tortoise ORM)
6. Close bot HTTP session
7. Log completion
```

### Watchdog Flow

- **systemd.** Watchdog checks the service at five-second intervals, handles failures and reports recovery.
- **Docker Compose.** Watchdog reads container status and events and can request a restart through `watchdog-broker`. The broker targets only `tg-bot-secure` or `tg-bot-root` according to the installation profile.

---

## 📊 Data Flows

### Metrics Collection Flow (Nodes → Agent)

```
Remote Node (node.py)
    ↓ (heartbeat at the configured interval)
POST /api/heartbeat (HMAC signature)
    {
        "cpu": 45.2, "ram": 72.1,
        "disk": 38.5, "uptime": 864000,
        "net_speed": {"rx": 1024, "tx": 512}
    }
    ↓
api_nodes.py → HMAC validation
    ↓
Update nodes_db (SQLite) + sample into metrics_history
    ↓
Check thresholds → Send alert (if needed)
    ↓
Broadcast via SSE → WebUI updates in real-time
```

### Chart History Flow

```
agent_monitor (every 2 s) / node heartbeat
    ↓ record_sample()
In-memory buffer → (10 s) → metric_samples res=0
    ↓ (1 min, idempotent)
res=60 (minute average) → res=300 (five-minute average)
    ↓ (10 min) delete older than 70 min / 25 h / 7 d 2 h

Browser: chart_range.js → EventSource /api/events/metrics?range=…
    ↓ full snapshot, then increments every 3 s … 5 min (depends on period); `data` is decrypted with decryptData(); the stream is closed in background tabs
Chart.js: gaps for missing data, axis labels by period length, zoom reset on period change
```

### User Interaction Flow (Telegram)

```
User (Telegram)
    ↓
Send command or press button
    ↓
SpamThrottleMiddleware (1 req/sec)
    ↓
Auth check (is_allowed → role-based)
    ↓
I18nFilter (language routing)
    ↓
Module handler (e.g., selftest.py)
    ↓
Execute system command (if root mode)
    ↓
Format response (HTML)
    ↓
Send message + store ID for deletion
```

### SSE Event Flow (Server → Browser)

In `handle_sse_stream()`, the server retrieves the current user's notifications with `get_user_notifications()`. Monitoring data comes from separate snapshots. Only selected fields, such as a node's IP address, pass through `encrypt_for_web()`.

`_write_sse()` sends a named event with JSON in the `data` field. The browser handles each event through `EventSource`.

---

## 🎨 Frontend Architecture

### Technologies
- **xterm.js** — browser-based SSH terminal
- AsyncSSH verifies host keys using `config/ssh_known_hosts`. Telegram archives exclude this file.


### Key Files

#### **login.js**
- The form posts `user_id` and `password` to `POST /api/login/password`. With `Accept: application/json`, successful sign-in and rejected credentials return JSON. A regular HTML form still redirects on success.
- After session creation, `consume_dashboard_entry()` enables the dashboard animation once within one minute. Performance mode and reduced motion skip the transition.

#### **dashboard.js**
- `formatBytes()` — Size formatting
- `handleSSENodesList(event)` — Connect to main SSE stream
- `initServicesSSE()` — SSE for service manager
- `updateAgentStatsUI()` — Update CPU/RAM/Disk cards and mini charts
- `renderAgentChart(series)` / `renderNodeResChart(series)` / `renderNodeNetChart(series)` — Charts fed by the period controller
- `updateNodesListUI(data)` — Render node list

#### **chart_range.js**
- `createChartRangeController({ key, mount, canvasId, getSource, render })` — period dropdown button (Minutes / Hours / Days) next to a chart
- Subscribes to the SSE stream `/api/events/metrics` (`EventSource`), receives a full snapshot and increments, decrypts `data` via `decryptData()`; reopens the stream on period change and reconnects after a drop
- Passes a normalized `series` to `render` (`labels`, `cpu`, `ram`, `disk`, `rx`/`tx` in Kbps, `null` on gaps)
- Remembers the choice in `localStorage` (`chartRange:<key>`), shows a “Live” indicator for periods ≤ 1 h, resets zoom on period change, stops when the modal closes or on SPA navigation

The interface selection for each node is stored in `localStorage` under `chartInterface:node_<id>`. The card and chart share this selection. The `storage` event synchronizes tabs on the same origin. If the selected interface has no sample, `renderNodeNetwork()` displays “—”. Choose All interfaces to restore aggregate counters.

#### **nodes_monitor.js**
- `connectNodesMonitorStream()` — Load nodes via API
- Filtering: by status (online/offline), by CPU load
- Search by name and IP
- Sorting (name, CPU, RAM, ping)
- Multi-select + bulk commands
- Modal: Resources/Network charts with period selector (`chart_range.js`), services, actions

#### **settings.js**
- Notification center (alert toggles with hint tooltips)
- Thresholds: CPU/RAM/Disk (range 50–99%)
- Intervals: traffic, services, ping, timeout
- Password change with validation
- Favicon upload (resize → 512x512 → base64 PNG)
- User management, sessions, updates
- Custom `custom/` plugin management (modal, bot synchronization, instant WebUI mount/unmount via `panel:custom-plugin-toggle`)

#### **common.js**
- Touch feedback for taps, switches and sliders uses Telegram HapticFeedback in Mini Apps with API 6.1+ or `navigator.vibrate` in browsers. Levels are stored in `localStorage`.
- `encryptRequestPayload()` / `decryptApiResponse()` — handling encrypted API requests and responses
- `animateModalOpen()` / `animateModalClose()` — Modal animations
- `showToast()` — Toast notifications

#### **theme_init.js**
- Auto-detect system theme (prefers-color-scheme)
- Light/dark toggle, saved to localStorage
- Cross-tab synchronization
- Dynamic status-bar (iOS)

---

## 🗄️ Data Structures

### WebUI notification history

The `bot_config` table in `bot.db` stores an encrypted `web_notification_history_v1`
record. The panel retains up to 50 events in total from the last 30 days. The bot checks
expiry at startup, on writes and every 10 minutes. No schema migration is required.

Users see only events addressed to them at delivery and enabled in their current
settings. Reading, dismissing and clearing notifications affect only the current user.
Recipient lists stay on the server. The bot restores history before starting the WebUI
without sending the notifications again.

### SQLite storage

* `config/bot.db` contains `bot_config(key TEXT PRIMARY KEY, value BLOB)`. Keys such as `users`, `user_settings`, `services` and `alerts_config` hold encrypted JSON values. After successfully importing a legacy configuration file, `_migrate_json_to_db()` appends `.bak` to its name.
* In `config/node.db`, the `nodes` table stores a lookup hash (`token_hash`), encrypted `token_safe`, `name` and `ip` fields and a `stats` JSON object. See the [ORM models](../core/models.py) for current fields, types and indexes.
* In `metric_samples`, `network_samples` and `ping_samples`, `source` identifies the source, `t` is the timestamp and `res` is the aggregation interval in seconds. [RETENTION](../core/metrics_history.py) defines how long samples are kept.

---

## 🚀 Installation Modes

### Root Mode
- Full system access
- Host `/proc` mounting → `/proc_host` in Docker
- ✅ Server reboot, journalctl reading, apt upgrade

### Secure Mode (Recommended)
- Container isolation, user `tgbot` (UID 1000)
- ✅ Monitoring, web panel, bot management
- ❌ No reboot, no system logs

---

## Maintenance and shutdown

- `core/log_maintenance.py` scans only direct files matching `logs/bot/bot.log.*`, `logs/watchdog/watchdog.log.*` and `logs/node/node.log.*`. Supported suffixes are `YYYY-MM-DD` and positive rotation numbers, optionally ending in `.gz`. Files must be strictly older than `LOG_RETENTION_DAYS` (7 days), measured by `mtime`. Active files, symlinks, nested directories, audit and backup directories are excluded. This prunes history; it does not limit active-file size.
- `bot.py` starts `LogMaintenance` and tracks it with the other background tasks for shutdown. Scanning uses `asyncio.to_thread`; the normal interval is 6 hours, reduced to 5 minutes after an error. Orchestrator GC only unloads modules.
- `core/telegram_runtime.py` clears the webhook and warms the `bot.me()` cache. Each operation gets up to 5 attempts with a 30-second timeout. Network errors, timeouts, 5xx responses and `RetryAfter` are retried; permanent errors and exhausted attempts fail startup. The dispatcher starts once; aiogram retries subsequent `getUpdates` calls. The shared SIGINT/SIGTERM handler cancels the main task, including preparation; polling cancellation stops the dispatcher first. The bot owner closes its session.
- During updates managed by `scripts/runtime_guard.py`, the agent writes its PID to `.release-ready` after the first successful `getUpdates` response. The guard checks that the process stays alive for five more seconds. The node client writes its PID after verifying the signed agent response and reports `busy=true` while `.release-rollback/pending` exists. The startup deadline is 120 seconds.
- `.backups/pre_update_*` stores local-edit snapshots, not temporary installation files. Snapshots and legacy `.backup` are never deleted automatically; administrators remove old copies manually after reviewing the changes they need. Both survive reinstalls and are excluded from Git and the Docker build context. An ordinary restart flag does not confirm a successful update or authorize backup cleanup.

## 📚 Dependencies

### Python Packages (Core)
- `aiogram 3.x` — Telegram Bot API
- `aiohttp` — Async HTTP server
- `tortoise-orm` — SQLite ORM
- `cryptography` — Fernet encryption
- `argon2-cffi` — Password hashing (OWASP)
- `psutil` — System metrics
- `aiosqlite` — Async SQLite
- `jinja2` — HTML template engine
- `sentry-sdk` — Error monitoring (optional)
- `aerich` — DB migrations
