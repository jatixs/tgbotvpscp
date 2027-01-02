<p align="center">
  <a href="../README.md"><img src="https://flagcdn.com/20x15/ru.png" width="16" alt="RU"> Русский</a> | <img src="https://flagcdn.com/20x15/gb.png" width="16" alt="EN"> English
</p>

<p align="center">
  <img src="../assets/banner.png" alt="VPS Manager Telegram Bot" width="100%">
</p>

<p align="center">
  <a href="CHANGELOG.en.md"><img src="https://img.shields.io/badge/version-v1.29.1-blue?style=for-the-badge" alt="Version 1.29.1"/></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-%233670A0.svg?style=for-the-badge&logo=python&logoColor=ffdd54" alt="Python"/></a>
  <a href="https://github.com/jatixs/tgbotvpscp/stargazers"><img src="https://img.shields.io/github/stars/jatixs/tgbotvpscp?style=for-the-badge&logo=github&color=gold" alt="GitHub Stars"/></a>
  <a href="https://github.com/jatixs/tgbotvpscp/releases"><img src="https://img.shields.io/github/downloads/jatixs/tgbotvpscp/total?style=for-the-badge&logo=github&color=blue" alt="Downloads"/></a>
  <a href="https://github.com/jatixs/tgbotvpscp/actions"><img src="https://img.shields.io/github/actions/workflow/status/jatixs/tgbotvpscp/code_check.yml?branch=main&label=tests&style=for-the-badge&logo=githubactions&logoColor=white" alt="Tests"/></a>
  <a href="https://choosealicense.com/licenses/gpl-3.0/"><img src="https://img.shields.io/badge/license-GPL--3.0-lightgrey?style=for-the-badge" alt="License GPL-3.0"/></a>
  <a href="https://github.com/aiogram/aiogram"><img src="https://img.shields.io/badge/aiogram-3.x-orange?style=for-the-badge" alt="Aiogram 3.x"/></a>
  <a href="https://www.docker.com/"><img src="https://img.shields.io/badge/docker-ready-blueviolet?style=for-the-badge&logo=docker&logoColor=white" alt="Docker"/></a>
  <a href="https://releases.ubuntu.com/focal/"><img src="https://img.shields.io/badge/platform-Ubuntu%2020.04%2B-important?style=for-the-badge&logo=ubuntu&logoColor=white" alt="Platform Ubuntu 20.04+"/></a>
</p>

<p align="center">
  <b>v1.29.1</b> — a professional ecosystem for monitoring and managing server infrastructure<br>
  (Systemd / Docker / API / WebUI / PWA / Multi-Node / Remote SSH / Backup Manager)
</p>

<p align="center">
  <img src="../assets/asset_webUI.jpg" alt="VPS Manager Web UI & PWA Showcase" width="100%">
</p>

---

> **Upgrading to 1.29.1.** The web terminal requires trusted SSH keys in `config/ssh_known_hosts` (OpenSSH format). Verify each key independently, reopen Telegram menus and rotate previously distributed node tokens after subscription migration.

## 📋 Table of Contents

1. [About](#-about-the-project)
2. [Key Features](#-key-features)
3. [Architecture](#-architecture)
4. [Quick Start](#-quick-start)
5. [Web Interface](#-web-interface)
6. [API](#-api-endpoints)
7. [Security](#-security)
8. [Project Structure](#-project-structure)
9. [Documentation](#-documentation)
10. [License](#-license)

---

## 📖 About the Project

**VPS Manager Telegram Bot** is a comprehensive enterprise-class solution for managing server infrastructure via Telegram and web interface.

### 🎯 Who is this for?

- 👨‍💻 **System Administrators** — automate routine tasks
- 🔧 **DevOps Engineers** — monitor multiple servers from one place
- 🛡️ **VPN Providers** — manage X-ray/VLESS panels
- ☁️ **Hosting Providers** — client monitoring

### 💡 Problems this project solves

- 🎯 **Centralized Management** — one interface for all servers  
- 📈 **Real-time Monitoring** — instant updates without reloading  
- 🔐 **Security** — enterprise-grade protection with WAF and audit logging  
- 🌐 **Scalability** — manage multiple remote servers
- 📱 **Mobility** — manage from your phone via Telegram  

---

## ✨ Key Features

### ⚡ Performance
- **Fully Asynchronous** — AsyncIO, aiohttp, aiosqlite
- **Bounded runtime footprint** — cache limits and background cleanup
- **Ring Buffers** — memory optimization via deque
- **Memory Orchestrator** — dynamic unloading of unused modules

### 🌍 Multi-Server Management
- **Unlimited Nodes** — scalable architecture
- **Real-time Metrics** — CPU, RAM, Disk, Network (HTTP / ICMP ping)
- **Web Terminal (SSH)** — browser console access with host-key verification, encrypted SSH key support (passphrase modal), and mobile virtual keyboard (Ctrl, Alt, Tab, Esc, arrows)
- **System Optimization** — interactive VPS tuning module (BBR, Swap, cache cleanup)

### 💳 Billing & Rental System
- **Rental Period Widget** — rental tracking for nodes and master server (€/$/₽), billing period (`1/3/6/12 mo.`), provider lookup by IP, remaining budget, daily rate, `1/3/6/12-month` forecast, and Telegram-to-WebUI sync
- **Smart Reminders** — automatic alerts 3 days before the payment deadline

### 💬 Smart Telegram UX
- **Support Gateway (Alert Bot)** — dedicated client-facing bot with broadcasting and ticket replies directly from the admin panel, featuring built-in Anti-Flood
- **Smart Cleanup** — auto-deletes user commands and stale bot menus
- **Anti-Spam Protection** — built-in SpamThrottle to protect Telegram API limits
- **Interactive Widgets** — inline menus with state-preserving checkboxes and live timers

### 🛡️ Access and data protection
- **Web protections** — security headers, CSRF, rate limiting, and suspicious-request filtering
- **Telegram Login (OIDC)** — modern passwordless OpenID Connect authentication via the official widget with cryptographic JWT RS256 (Telegram JWKS) verification and Telegram-only mode
- **Password login** — limits failed attempts per IP address.
- **Audit log** — records security events.
- **Storage** — the panel checks passwords against Argon2 hashes. Fernet encrypts configuration values in `bot_config`, including saved terminal credentials.
- **Core Integrity Check** — built-in SHA-256 verification of system files
- **DOMPurify** — strict client-side content sanitization

### 🎨 Modern Web Interface
- **PWA** — works like a native app (iOS / Android support)
- **SSE (Server-Sent Events)** — real-time charts and logs without reloading
- **4 Theme Options** — System, Light, Dark, and AMOLED
- **Responsive Design** — mobile-first approach
- **Drag & Drop** — manual and automatic server sorting

### ⚙️ Service Manager
- **Real-time Status** — all systemd services
- **1-Click Control** — Start / Stop / Restart
- **Detailed Info** — logs, uptime, PID

### 📦 Backups & Updates Manager
- **Scheduled backups** include traffic counters, settings, logs and the node database.
- **Agent updates** use the installer for Docker and Systemd. Systemd also supports updates from Telegram and the WebUI.
- **Database migrations** use Aerich to update the schema during installation and upgrades.

### 🔔 Smart Notifications
- **WebUI inbox** — up to 50 events across the panel for up to 30 days. Group related alerts, filter by source and dismiss individual entries. Read and dismissal status are personal.
- **Gateway** — set `ALERT_AGENT_NAME` in `.env` to choose the public agent name in status summaries.
- **Web Push Notifications (PWA & Desktop)** — background Push notifications (VAPID / RFC 8291) on mobile (Android, iOS 16.4+ PWA) and PC even when app is closed
- **Push Subscription Management** — settings toggle, instant test alerts, and one-click revocation across all devices
- **Customizable Thresholds** — CPU/RAM/Disk limits
- **Downtime Alerts** — intelligent server unavailability detection
- **SSH Monitoring** — login notifications (including SSH keys)
- **Fail2Ban Integration** — blocking suspicious IPs
- **Alert-bot** — auxiliary relay bot for notifications and news

### 🌐 Internationalization
- **Russian** — full localization
- **English** — complete translation
- **Switch On-the-fly** — no restart needed

### 🐳 Docker & DevOps
- **Docker Compose** — easy deployment (Secure and Root modes)
- **Watchdog** — auto-restart on crash
- **Health Checks** — state monitoring

---

## 🧩 Architecture

**Agent-Client Pattern** with centralized management:

```
┌──────────────────────────────────────────────────┐
│                 🤖 Telegram Bot                  │
│                  (Main Agent)                    │
│                                                  │
│  ├─ 📊 SQLite DB        (nodes, users, metrics) │
│  ├─ 🌐 Web Dashboard    (aiohttp + SSE)         │
│  ├─ 🔌 Bot Core         (aiogram handlers)      │
│  └─ ⏰ Background Tasks  (monitoring, alerts)    │
└──────────────────────────────────────────────────┘
                     ↓     ↓     ↓
        ┌────────────┴─────┴─────┴────────────┐
        │                                      │
┌───────▼──────┐  ┌───────▼──────┐  ┌────────▼──────┐  ┌────────▼──────┐
│    Node 1    │  │    Node 2    │  │    Node 3     │  │     Node N     │
│    (VPS)     │  │    (VPS)     │  │    (VPS)      │  │     (VPS)      │
└──────────────┘  └──────────────┘  └───────────────┘  └───────────────┘

```

**Technology Stack:**
- **Backend:** Python 3.11+, Aiogram 3.x, Aiohttp, Tortoise ORM
- **Database:** SQLite (aiosqlite)
- **Frontend:** Tailwind CSS, Vanilla JavaScript, Chart.js
- **Real-time:** Server-Sent Events (SSE)
- **Security:** Argon2, Fernet
- **Infrastructure:** Docker, Docker Compose, Systemd

📖 Learn more: [ARCHITECTURE.en.md](ARCHITECTURE.en.md)

---

## 🚀 Quick Start

### 📌 System Requirements

**Minimum:**
- Ubuntu 20.04+ / Debian 11+
- Python 3.11+
- 1 GB RAM
- 10 GB Disk

**Recommended:**
- 2 GB RAM
- 20 GB SSD
- 2 CPU cores

### 1️⃣ Preparation

1. Get a bot token from [@BotFather](https://t.me/BotFather)
2. Find your Telegram ID via [@userinfobot](https://t.me/userinfobot)
3. Configure the **Telegram Login Widget (OIDC)** in [@BotFather](https://t.me/BotFather) for web dashboard access:
   - Send `/mybots` and select your bot.
   - Go to **Bot Settings** ➔ **Login Widget** (or open BotFather's web interface via the menu button).
   - **Client ID**: numeric ID of your bot (equals the bot token digits before the colon `:`, e.g. `1234567890`).
   - **Client Secret**: click **Generate Secret** (or **View Secret**) in the Login Widget settings and copy the generated secret key.
   - Under **Redirect URLs**, add the exact URL of your panel login page:
     `https://<your_domain_or_ip>/login` (e.g. `https://dashboard.example.com/login`), as well as the root origin `https://<your_domain_or_ip>/`.
     > ⚠️ **Important:** Telegram OIDC strictly verifies `redirect_uri`. If the exact address with `/login` is not added to Redirect URLs, Telegram will fail on login with `redirect_uri required`.
4. Ensure `curl` and `git` are installed:
   ```bash
   sudo apt update && sudo apt install -y curl git wget
   ```

### 2️⃣ Install Main Bot
```bash
bash <(wget -qO- https://raw.githubusercontent.com/jatixs/tgbotvpscp/main/deploy_en.sh)
```

**Installation modes:**
- `1) Systemd - Secure` — recommended, runs under a dedicated limited user
- `2) Systemd - Root` — full host access
- `3) Docker - Secure` — containerized secure profile
- `4) Docker - Root` — root inside the container with access to the host Docker API limited by the proxy configuration

The installer asks for the Telegram token, administrator ID, and WebUI settings. The panel is published at the HTTPS origin in `WEB_PUBLIC_URL`; do not expose its internal port directly to the Internet.

Managed TLS accepts a domain or globally routable public IPv4. Let's Encrypt IP certificates use the short-lived profile and are valid for 160 hours; HTTP-01 requires inbound TCP/80, and renewal is checked hourly. Private/local IPv4 addresses are not supported. With an external reverse proxy, set its HTTPS origin and configure certificate renewal there.

### 3️⃣ Connect Remote Servers (Nodes)

1. In Telegram, open **Nodes** → **Add Node**, name the node, and keep the generated secret token.
2. Run the installer on the remote server and select **5) NODE (Client)**.
3. Enter the master's HTTPS origin, such as `https://panel.example.com` or `https://203.0.113.10`, and the node token.

For existing agents, update the master first, then update each node. The agent validates a same-host HTTPS endpoint and persists its new URL; the temporary HTTP bridge only accepts discovery/bootstrap and HMAC-protected heartbeats. Check progress with `sudo tgcp-bot tls status`; after all nodes confirm, close the bridge with `sudo tgcp-bot tls finalize`.

**Node modes.** Choose Systemd Root, Systemd Secure, Docker Root or Docker Secure. For unattended installation append `--node-deploy=systemd` or `--node-deploy=docker` and `--node-mode=secure` or `--node-mode=root` to the generated command. New installations default to Systemd Root.

The Docker client reads host network counters, CPU, memory and uptime from read-only files in `/proc`. Disk usage reflects the container filesystem. Host services, reboot, process lists and OS updates are unavailable. Use Systemd for these operations, subject to service account permissions.

**Upgrading from 1.28.2.** Take a backup. Update the agent first through `deploy_en.sh`, then use the installer once on each older node. Verify that each client receives a signed response from the agent. If the legacy database is still named `nodes.db`, migration saves a verified copy in `config/nodes.db.pre-migration.bak`.

**Updating node clients.** The main administrator confirms the list of nodes. Each client checks the selected revision and rolls back if startup remains unconfirmed for 120 seconds. Check for updates again in the WebUI to see the results. Use the host installer for client dependency changes and mode switches. Update Docker agents via the host installer. Systemd agents also support Telegram and WebUI updates.

**Removal.** Enter preserves a copy in `/opt/tgbot-backup.*/app`. Type `DELETE` to remove the current installation without retaining a new copy. Older archives and certificates remain on the host. Keep all backups private.

### 🔑 WebUI Access

Open the HTTPS origin selected during installation, for example `https://panel.example.com/`. The installer generates and displays a random initial password at completion; there is no shared `admin` password. Change it with `sudo tgcp-bot webpass`.

#### 📲 Sign In with Telegram (Telegram Login / OIDC)
The web dashboard supports one-click authorization via the official Telegram Login Widget (OIDC):
- **Client ID** and **Client Secret** are requested during installation/upgrade by `deploy_en.sh` or can be configured manually in `.env` (`TG_CLIENT_ID` and `TG_CLIENT_SECRET`).
- The server verifies the OIDC signature and claims for `id_token` and checks the HMAC using the bot token for legacy widget data. The request format determines which check runs.
- When **Telegram-only mode** (`telegram_only_mode`) is enabled, password entry and one-time magic link options are hidden, providing maximum security.

##### 📋 Step-by-Step: Obtaining Client ID and Client Secret in @BotFather:
1. Open [@BotFather](https://t.me/BotFather) in Telegram and send `/mybots`.
2. Select your dashboard bot.
3. Go to **Bot Settings** ➔ **Login Widget**.
4. **Client ID**: numeric ID of your bot. It is displayed in widget settings and equals the digits before the colon `:` in your bot token (e.g., if token is `1234567890:AAFn...`, Client ID is `1234567890`).
5. **Client Secret**: click **Generate Secret** (or **View/Reset Secret**) in the Login Widget menu. Copy the generated secret key.
6. **Redirect URLs**: click **Redirect URLs** (or **Link Domain**) and add:
   - `https://<panel_domain>/login` (e.g. `https://dashboard.example.com/login`)
   - `https://<panel_domain>/`
   *(If the exact URL with `/login` is omitted, Telegram will return the `redirect_uri required` error on login attempts)*.

Agent routes: `GET /api/agent/https` advertises the HTTPS origin without a token; `GET /api/node/bootstrap` accepts the token in `X-Node-Token`; `POST /api/heartbeat` accepts HMAC-signed heartbeats.

---

## 💻 Web Interface

### Main Features

#### 📊 Dashboard
- Real-time CPU/RAM/Disk charts
- List of all nodes with statuses
- Network traffic (current and historical)
- Node cards show transfer rates. Select ⓘ next to a node name to see totals. Node details show both totals on one line. Select Traffic to see current rates. ↓ means inbound and ↑ means outbound.
- Chart period from 3 minutes to 7 days (agent and node windows); history is kept in the database as a sliding window
- Quick actions (reboot, update)
- Drag & Drop node sorting 
- Visual alerts during peak loads 

#### ⚙️ Settings
- **Alerts Config** — default thresholds (CPU 90%, RAM 90%, disk 95%)
- **Keyboard Config** — button visibility in Telegram
- **Plugin Management** — synchronized runtime enable/disable for `custom/` extensions in WebUI and Telegram without restart
- **User Management** — add/remove users
- **Language** — change interface language

#### 🛠️ Service Manager
- Status of all systemd services
- Control (Start/Stop/Restart)
- Add to monitoring
- Detailed info (PID, uptime, logs)

#### 📝 Logs
- Bot logs (real-time)
- Watchdog logs
- Node logs (separate for each node)
- Audit logs (security events)

### 🔌 API Endpoints

**Important:**
- `GET /api` and `GET /api/` return a JSON index with route groups and do not expose metrics.
- `GET /api/events`, `GET /api/events/logs`, `GET /api/events/node`, and `GET /api/events/services` are internal SSE streams and are not meant to be opened directly in a browser.
- SSE endpoints require a client that sends `Accept: text/event-stream` (`EventSource` in WebUI).
- `GET /api/terminal/ws` is an internal WebSocket endpoint and returns `426 Upgrade Required` for a regular HTTP request.

**Auth API:**
- `GET /api/me/avatar` — Telegram thumbnail for the welcome screen when the session has no photo
- `POST /api/login/request` — request a magic link via Telegram
- `POST /api/login/password` — sign in as the main administrator with a Telegram ID and password
- `POST /logout` — end the current session
- `GET /api/login/magic` — login via magic link
- `POST /api/auth/telegram` — login via Telegram widget
- `POST /api/auth/webapp` — WebApp authorization
- `POST /api/login/reset` — request password reset
- `POST /api/reset/confirm` — confirm password reset
- `GET /api/security/telegram_only_mode` — get Telegram-only mode state
- `POST /api/security/telegram_only_mode` — toggle Telegram-only mode
- `GET /api/sessions/list` — list active web sessions
- `POST /api/sessions/revoke` — revoke one session
- `POST /api/sessions/revoke_all` — revoke all other sessions
- `POST /api/settings/password` — change web panel password

**Node API:**
- `GET /api/heartbeat` — health probe for agent/node
- `GET /api/agent/https` — public HTTPS origin for migration discovery
- `GET /api/node/bootstrap` — bootstrap authenticated by `X-Node-Token`
- `POST /api/heartbeat` — node heartbeat with HMAC signature
- `GET /api/nodes/list` — list nodes
- `POST /api/nodes/add` — add node
- `POST /api/nodes/delete` — delete node
- `POST /api/nodes/rename` — rename node
- `POST /api/nodes/reset-uptime` — reset node uptime stats
- `GET /api/nodes/monitor/list` — monitoring page data
- `GET /api/nodes/monitor/detail?node_id=...` — node details, protected by a WebUI session
- `GET /api/nodes/monitor/services?node_id=...` — node services, protected by a WebUI session
- `POST /api/nodes/monitor/command` — send command to node
- `POST /api/nodes/monitor/service_action` — perform node service action

**System API:**
- `GET /api/health` — public panel health and restart status check
- `GET /api/logs` — bot log tail
- `GET /api/logs/system` — system logs
- `POST /api/logs/clear` — clear logs
- `POST /api/settings/save` — save alert settings
- `POST /api/settings/system` — save system thresholds
- `POST /api/settings/keyboard` — save keyboard configuration
- `GET /api/settings/plugins` — list `custom/` plugins, states, and WebUI assets (admin/root)
- `POST /api/settings/plugins` — toggle `custom/` plugins at runtime (owner only)
- `POST /api/settings/metadata` — save web metadata
- `POST /api/settings/language` — switch WebUI language
- `POST /api/users/action` — manage users
- `POST /api/system/reset-uptime` — reset master server uptime stats
- `GET /api/update/check` — check updates
- `POST /api/update/run` — run update
- `GET /api/notifications/list` — list notifications
- `POST /api/notifications/read` — mark notifications as read
- `POST /api/notifications/dismiss/{notification_id}` — hide one event for the current user
- `POST /api/notifications/clear` — clear the current user's list
- `POST /api/traffic/reset` — reset traffic statistics
- `GET /api/services` — managed services list
- `GET /api/services/available` — available services list
- `GET /api/services/info/{name}` — service info
- `POST /api/services/{action}` — service action (`start|stop|restart`)
- `POST /api/services/manage` — add or remove service from monitoring

**Web Push API:**
- `GET /api/push/vapid-key` — retrieve public VAPID key for browser push subscription
- `GET /api/push/status` — push subscription status and active device count
- `POST /api/push/subscribe` — register browser Web Push subscription (endpoint, p256dh, auth)
- `POST /api/push/unsubscribe` — unsubscribe current browser device
- `POST /api/push/revoke-all` — revoke all Web Push subscriptions across all devices
- `POST /api/push/test` — dispatch a test Push alert to user devices

**Streaming / Internal API:**
- `GET /api/events` — main dashboard SSE stream
- `GET /api/events/logs` — logs SSE stream
- `GET /api/events/node` — node details SSE stream
- `GET /api/events/node/services` — SSE stream for node services
- `GET /api/events/services` — service manager SSE stream
- `GET /api/events/metrics` — encrypted SSE stream with chart history for a period (`range=3m…7d`, `source=agent|node&node_id=…`)
- `GET /api/agent/ipv4` — Agent IPv4 addresses
- `GET /api/agent/ipv6` — Agent IPv6 addresses
- `GET /api/auth/status` — Check the WebUI session
- `GET /api/operations` — Filtered operation history (admin/root)
- `GET /api/operations/stream?ids=1,2` — SSE for 1–50 operations (admin/root)
- `GET /api/terminal/creds` — load saved SSH credentials
- `POST /api/terminal/creds` — save SSH credentials
- `GET /api/terminal/stats` — server stats for web terminal
- `GET /api/terminal/ws` — terminal WebSocket endpoint

### 📱 PWA Features

**Install as app:**
1. Open Dashboard in browser
2. Click "Install" (Chrome) or "Add to Home Screen" (Mobile)
3. Use as native app

**PWA Benefits:**
- Only cached public assets are available offline. Managing servers requires a network connection.
- Icon on desktop
- Fullscreen mode
- Web Push on supported devices. Subscribe and send a test notification in Settings.

---

## 🔒 Security

### Telegram permissions

Management is available in private chats. `TG_ADMIN_ID` identifies the owner. The `root` installation profile also controls access to system actions.

| Action | User | Admin | Owner |
|---|---|---|---|
| Statistics and personal alerts | Yes | Yes | Yes |
| Start or restart a managed service | No | Yes | Yes |
| Stop a service or change the service list | No | No | Yes |
| Add or remove regular users | No | Yes | Yes |
| Assign administrators, toggle plugins or manage archives | No | No | Yes |
| Reboot the VPS, restart the agent, optimize or request an agent update | No | No | Root mode |
| Logs and Fail2ban | No | Root mode | Root mode |

Update containers on the host. Review custom plugins before loading them because they run with the bot's permissions.

### Security Levels

#### Level 1: Telegram Bot
- Whitelist — only authorized Telegram IDs
- Role-Based Access Control (RBAC)
- Repeating the same action within 5 seconds is throttled per user.

#### Level 2: Web Panel
- **Argon2** — OWASP recommended password hashing
- **Server-side sessions** — secure cookies
- **CSRF** — The server checks tokens on POST, PUT and DELETE under `/api/`, except for `/api/heartbeat`, `/api/login/*` and `/api/auth/*`.
- **Brute-force Protection** — up to 5 failed password attempts per IP in a rolling 5-minute window
- **Rate Limiting** — request throttling that respects the trusted-proxy configuration

#### Level 3: WAF (Web Application Firewall)

The filter looks for patterns associated with SQL injection, XSS, path traversal and command injection. It complements authorization and input validation.

#### Level 4: Data Encryption
- **Fernet** — encrypts configuration values in the `bot_config` table of `config/bot.db`.
- Fernet with the `fw1:` prefix for selected SSE fields and protected API payloads

#### Level 5: Audit Logging

**Recorded:**
- Login attempts (success/fail)
- Password resets
- User additions/deletions
- Configuration changes
- WAF triggers

**Privacy:**
- IPs masked (203.0.113.XXX)
- Tokens hidden (abc123...)
- Do not publish `.env`, backups, or access logs

**File:** `logs/audit/audit.log`

Set `WEB_PUBLIC_URL` to an `https://` origin. With an external reverse proxy, the proxy owns the certificate; managed TLS configures Nginx/Certbot through the installer. TCP/80 is required for ACME HTTP-01. Existing agents migrate after the master and nodes are updated; close the temporary bridge with `tgcp-bot tls finalize` once `tgcp-bot tls status` reports no pending nodes.

---

## 📁 Project Structure

```
/opt/tg-bot/
├── bot.py                    # Entry point
├── watchdog.py              # Auto-restart
├── migrate.py               # Data migration
├── manage.py                # CLI management
├── .env                     # Configuration
├── requirements.in          # Direct dependencies
├── requirements.txt         # Python dependencies
├── docker-compose.yml       # Docker configuration
├── Dockerfile               # Container image
├── deploy_en.sh             # Installer
├── core/                    # System core
│   ├── tls_config.py        # TLS endpoint validation and Certbot arguments
│   ├── config.py            # Configuration loader
│   ├── auth.py              # Authorization
│   ├── integrity.py         # System integrity verification (SHA-256)
│   ├── i18n.py              # Multilingual
│   ├── keyboards.py         # UI generator
│   ├── messaging.py         # Notifications
│   ├── middlewares.py       # Bot middlewares
│   ├── models.py            # ORM models (Tortoise)
│   ├── nodes_db.py          # Node database
│   ├── metrics_history.py   # Chart metrics history (3 min … 7 days)
│   ├── shared_state.py      # Bot ↔ Web state bridge
│   ├── tasks.py             # Background tasks
│   ├── utils.py             # Utilities
│   ├── web/                 # Web layer (aiohttp)
│   │   ├── app.py           # Routes & init
│   │   ├── auth.py          # Web auth (password/magic link/Telegram)
│   │   ├── middlewares.py   # WAF, CSRF, Rate Limiting
│   │   ├── api_nodes.py     # aiohttp-based node API
│   │   ├── api_system.py    # aiohttp-based system API
│   │   ├── streaming.py     # SSE streams & WebSocket terminal
│   │   ├── views.py         # Jinja2 HTML pages
│   │   ├── notification_state.py # WebUI notification history
│   │   └── webpush.py       # Web Push API (subscriptions & VAPID delivery)
│   ├── static/              # CSS, JS
│   └── templates/           # HTML templates
├── modules/                 # Functional modules (20 modules)
│   ├── selftest.py          # Server summary
│   ├── traffic.py           # Traffic monitoring
│   ├── services.py          # Service manager
│   ├── nodes.py             # Node management
│   ├── users.py             # User management
│   ├── backups.py           # Backup manager
│   ├── notifications.py     # Background alerts
│   └── ...                  # +13 modules
├── node/                    # Remote server agent
│   ├── node.py              # Agent and HTTPS migration flow
│   └── endpoint_migration.py # Same-host HTTPS migration validation
├── scripts/                 # Host-side installer and CLI helpers
│   └── tls_finalize.py      # Close the legacy bridge, including Docker
└── tests/test_all.py        # Python, integration and JavaScript tests
```

📖 Detailed documentation: [ARCHITECTURE.en.md](ARCHITECTURE.en.md)

---

## 📚 Documentation

### Guides

- 📖 [**ARCHITECTURE.en.md**](ARCHITECTURE.en.md) — Complete project architecture
- 🛡️ [**SECURITY.en.md**](SECURITY.en.md) — Secure deployment, HTTPS, and agent migration
- 🛠️ [**CONTRIBUTING.en.md**](CONTRIBUTING.en.md) — Development and testing
- 🧩 [**custom_module_en.md**](custom_module_en.md) — Creating a bot plugin (`custom/`) and core module
- 💻 [**web_module_en.md**](web_module_en.md) — Creating a web plugin (`custom/web/`) and WebUI + Bot sync
- 🕘 [Operations Center](OPERATIONS.en.md) — command history, statuses and recovery
- 📝 [**CHANGELOG.en.md**](CHANGELOG.en.md) — Change history

### Useful Commands

#### Bot Management (Docker)

The examples use the Secure profile. For Root, replace `bot-secure` with `bot-root`.

```bash
# Status
docker compose -f /opt/tg-bot/docker-compose.yml ps

# Restart
docker compose -f /opt/tg-bot/docker-compose.yml restart bot-secure

# Logs (real-time)
docker compose -f /opt/tg-bot/docker-compose.yml logs -f bot-secure

# Stop
docker compose -f /opt/tg-bot/docker-compose.yml stop

# Start
docker compose -f /opt/tg-bot/docker-compose.yml up -d
```

#### Bot Management (Systemd)

```bash
# Status
sudo systemctl status tg-bot

# Restart
sudo systemctl restart tg-bot

# Logs
sudo journalctl -u tg-bot -f

# Stop
sudo systemctl stop tg-bot
```

#### Backup

For a complete snapshot, stop the bot and any other processes writing to the database. Run these commands with read access to the installation and write access to a private backup directory. Restart the bot after verifying the archive.

The archive contains `.env` and the `config/` directory. The node database is named `node.db` in 1.29.1 and `nodes.db` before migration. Restrict access to the archive because `.env` contains tokens and the encryption key.

```bash
(
  set -eu
  umask 077
  cd /opt/tg-bot
  mkdir -p /backup
  archive="/backup/tg-bot-$(date +%Y%m%d-%H%M%S).tar.gz"
  tar -czf "$archive" .env config/
  tar -tzf "$archive"
  if [ -d logs ]; then tar -czf "${archive%.tar.gz}-logs.tar.gz" logs/; fi
)
```

To back up just the node database while the bot is running, use the backup menu in Telegram. The archive includes committed changes from the SQLite WAL. Keep the original `DATA_ENCRYPTION_KEY` for recovery.

#### Update

For Docker and Systemd, run `deploy_en.sh` and select the agent update option. The installer preserves `.env` and application data. Systemd also supports updates through Telegram and the WebUI.

Use the CLI to check the agent status or restart it.

```bash
sudo tgcp-bot status
sudo tgcp-bot restart
```

During HTTPS migration, check the nodes with `sudo tgcp-bot tls status` and `sudo tgcp-bot tls check`. Run `sudo tgcp-bot tls finalize` to close the temporary HTTP bridge only after all nodes have switched to HTTPS.

Agent and node build version: **1.29.1**. The installer records the agent version in `INSTALLED_VERSION`. If unset, the agent reads the first version heading in the [release notes](CHANGELOG.md). The node client also reads its version from that file.

#### Upgrading to 1.29.1

1. Before opening the web terminal, verify the host fingerprint through the provider console. Add the trusted public key to `config/ssh_known_hosts` in OpenSSH format. Use the host name or address for port 22 and `[host]:port` otherwise. Check that the service account can read the file. Verify replacement keys independently.
2. Reopen the private Telegram menu with `/menu` or `/start`. Check roles and subscriptions. Disable group invitations for the management bot.
3. After Gateway migrates subscriptions, rotate the old tokens on both the agent and nodes. Keep the node IDs. Check heartbeats and alerts, especially for recreated nodes.
4. Behind a reverse proxy, check HTTPS, the session cookie's `Secure` attribute and response headers. Test Telegram login, terminal access, notifications and plugins before enforcing report-only CSP directives.
5. Test backup recovery separately. Telegram forwarding protection does not encrypt the ZIP archive.

Telegram backups exclude `config/ssh_known_hosts`. Restore the verified host keys separately.

---

## 🤝 Contributing

We welcome contributions to the project!

### How to help:

1. 🐛 **Report a bug** — [Issues](https://github.com/jatixs/tgbotvpscp/issues)
2. 💡 **Suggest a feature** — [Discussions](https://github.com/jatixs/tgbotvpscp/discussions)
3. 🔄 **Submit a Pull Request**
4. 📝 **Improve documentation**
5. ⭐ **Star the project** — it motivates!

### Development

```bash
# Clone
git clone https://github.com/jatixs/tgbotvpscp.git
cd tgbotvpscp

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install --require-hashes -r requirements.txt

# Run checks in a clean checkout (Node.js 18+ and Bash)
python -m unittest discover -s tests -v
```

See [development setup](CONTRIBUTING.en.md) to run the bot with test data.

### Dependencies and release checks

Run these commands in the repository root for the agent and in `node/` for the node client. Add `--upgrade` to the compile command to refresh transitive dependencies.

```bash
uv pip compile --python-version 3.11 --universal --generate-hashes --no-header --no-annotate --no-strip-extras -o requirements.txt requirements.in
pip-audit --require-hashes --disable-pip -r requirements.txt
```

Run the tests on Linux, build both images and check the `secure` and `root` Compose profiles. Verify volume permissions, Docker API isolation and watchdog recovery. Review CI, SARIF and Dependabot findings before release.

---

## 📄 License

This project is licensed under **GPL-3.0**. See [LICENSE](../LICENSE) file for details.

---

## 👤 Author

**Jatix**

- 📧 Email: [jatix.com@mail.ru](mailto:jatix.com@mail.ru)
- 💬 Telegram: [@jatix](https://t.me/faridshykhaliev)
- 🌐 GitHub: [@jatixs](https://github.com/jatixs)

---

## 💎 Support the Project

If you find this project useful, support it:

- ⭐ **Star** on GitHub
- 📢 **Share** with friends
- ☕ **[Donate](https://yoomoney.ru/to/410011639584793)**

---

<p align="center">
  <b>Version:</b> v1.29.1<br>
  <b>License:</b> GPL-3.0 license<br>
  <br>
  Made with ❤️ for the DevOps community
</p>
