<p align="center">
  <img src="https://flagcdn.com/20x15/gb.png" width="16" alt="EN"> English | <a href="CHANGELOG.md"><img src="https://flagcdn.com/20x15/ru.png" width="16" alt="RU"> Русский</a>
</p>

<h1 align="center">📝 Telegram VPS Management Bot — Changelog</h1>

## [1.29.1] - 2027-01-02

### 🚀 Added
* **WebUI notification history.** The panel restores up to 50 events from the past 30 days from an encrypted snapshot in `bot.db`. Read status, dismissed events and clearing the list are independent for each user.
* **Notification filters and grouping.** Added filtering by agent or node, grouping of repeated events, expandable alert history and process load details.

### 🐛 Fixed
* **Billing reminders.** Distinguished a zero amount from an unset amount.
* **Memory, disk and backup unit labels.** Corrected unit labels to KiB, MiB and GiB without changing the underlying values.
* **Database upgrades.** Fixed configuration errors that could interrupt upgrades. The upgrade automatically corrects the comments that caused `SyntaxWarning` messages in older migration files — no manual edits are needed.
* **Switching branches.** Returning to `main` from a test branch could stop an upgrade with `fatal: Needed a single revision`. The installer now fetches the selected branch explicitly and identifies it if the fetch fails.
* **systemd services.** Fixed a failure when removing obsolete services that do not support enabling or disabling automatic startup.

### ✨ Changed

#### WebUI & Monitoring
* **Rental period widget updated.** Added IP-based hosting provider lookup and WebUI brand title for the master server, selectable billing periods (`1 / 3 / 6 / 12 mo.`), estimated budget and daily rate, a `1 / 3 / 6 / 12-month` renewal forecast with dates, live WebUI modal sync with Telegram, and year/month/day formatting on the dashboard for durations over 365 days.
* **SSH login card.** Displays the login method and time; when clocks differ, expand the time row to compare both timestamps.
* **Decimal network units.** Network speeds now use decimal Mbps on agents, nodes and historical charts. Traffic reports count 1 GB as 1,000,000,000 bytes, including per-interface totals.

#### Telegram & Gateway
* **Gateway summaries.** Gateway groups recoveries, distinguishes agent network issues from restarts and uses `ALERT_AGENT_NAME` for the public agent name.
* **Muted nodes.** Muted nodes now use stable numeric IDs instead of tokens.
* **Telegram and administrator restrictions.** Management commands require a private chat, buttons no longer carry node tokens, only the owner can confirm archive export, and administrator actions and Xray downloads are restricted.

#### Security
* **Web terminal SSH host keys.** The web terminal verifies host keys using `config/ssh_known_hosts` with AsyncSSH 2.26.0.
* **Watchdog broker and security headers.** Added browser security headers and isolated Docker watchdog operations behind a dedicated broker.

#### Infrastructure, Installer & CLI
* **Docker builds and CI.** Both images use pinned dependencies with hash checks and remove `pip` and `ensurepip` from the final runtime image (the node image also removes `setuptools` and `wheel`). CI scans both images and dependency lists. The Telegram widget tests now run through `tests/test_all.py`.
* **HTTPS status.** Run `tgcp-bot tls` to see how many nodes have switched to HTTPS and which ones are still pending (`tgcp-bot tls status` still works).
* **Installer messages.** The Russian installer now reports database updates in Russian and clearly states when the database is already up to date.

---

## [1.29.0] - 2026-12-27

> **Upgrading from 1.28.2.** Make a backup. Update the agent first with `deploy_en.sh`, then run the installer once on each older node to update its client. Check that each node receives a signed response from the agent.

### 🚀 Added
* **The Server Uptime card** pulses whenever the agent sends new statistics. The left peak shows CPU load and the right peak shows RAM usage. The pulse stops if updates stop arriving. The card also shows the server’s boot date and time below the uptime.
* **The Disk card** shows current read and write speeds calculated from consecutive samples.
* **CPU and RAM history** is now available in the agent’s dashboard cards. Each card independently supports the same 10 periods as the traffic chart, from 3 minutes to 7 days. The dashboard remembers each selection and updates both charts over one connection.
* **SWAP usage** appears alongside RAM for the agent and nodes. A dashed amber line shows the percentage of swap space in use. RAM and SWAP percentages are calculated separately. The chart leaves gaps when swap is disabled or readings are unavailable and displays measured values of 0%.
* **On upgrade**, the dashboard adds a SWAP field to the existing database and preserves resource history. Collection starts once the agent and the relevant node clients are updated. Earlier SWAP readings are unavailable.
* **Settings Page Layout Editor:** Added independent layout customization for the Settings page, including card reordering, resizing, hiding and restoring, and responsive stacking of compact cards beside taller ones. Saving and resetting apply only to the current page.
* **Global WebUI Search:** Added search for panel sections, commands, nodes and services on the current page via `Ctrl+K` (`⌘K` on Mac) or Search in the More menu, with support for typos, transposed letters, transliteration and incorrect keyboard layouts.
* **Plugin Management:** Administrators can enable or disable installed extensions from `custom/` individually or in groups without restarting the bot. Plugin state is synchronized across Telegram and the WebUI.
* **Billing Period Widget:** Added a customizable dashboard card displaying payment status and the server renewal date.
* **Node installation modes.** Node clients support Docker and Systemd with Root and Secure profiles. Confirmed client updates work in all four modes. Docker clients report host CPU, RAM, network traffic and uptime, but disk usage reflects the container filesystem. Managing host services, listing processes, rebooting and updating the OS require Systemd.

### 🐛 Fixed
* **Network Activity chart.** When switching periods on phones and tablets, the loading animation stays inside the plot area and leaves the axis labels visible.
* **WebUI on narrow screens.** The dashboard no longer scrolls horizontally or cuts off CPU and disk readings. Settings buttons and the selected ping target have room for their labels. In landscape mode, the SSH connection form scrolls so the Connect button stays within reach.
* **WebUI sessions.** Signing out in the Telegram Mini App no longer triggers an automatic sign-in or a session expiry message. The panel rechecks the session when the browser restores a cached page from its history.
* **Telegram sign-in** uses a local widget with an allowlist of destinations and a predefined authentication callback. The installer preserves this version when downloading dependencies.
* **Node Database Migration:** Migrating from `nodes.db` to `node.db` preserves the latest SQLite WAL entries and creates a verified backup before renaming the file.
* **Node backups.** Fixed empty archives after the database rename. Backups include committed changes from the SQLite WAL. Restore accepts both `nodes.db` and `node.db` and checks integrity and schema compatibility before replacing the current database.
* **Agent Updates:** Fixed Systemd restarts after updates from Telegram and the WebUI. The new version must receive a successful Telegram polling response and keep running for five more seconds. Startup failures trigger a rollback.
* **Node updates.** The agent confirms success on a subsequent heartbeat after the node verifies the signed response and completes startup. A lost response no longer triggers a false success notification. If the new client exits during startup or fails to confirm startup within 120 seconds, the previous version is restored.
* **Local Change Detection Before Updates:** System files are compared against the installed revision — incoming changes are no longer reported as local edits.
* **Fresh Installations:** Fixed false APT lock detection caused by the background `unattended-upgrade-shutdown` process on systems without `fuser`.

### ✨ Changed
* **Settings backups** include a consistent snapshot of the live `bot.db` database with the latest committed changes. Restore checks database integrity and schema compatibility before replacing the current database.
* **Node network interfaces.** The panel remembers the selected interface separately for each node and synchronizes the choice across browser tabs. Changing one node’s interface leaves the others unchanged.
* **Dashboard layout.** Visible cards share the available row width according to their selected sizes. Dragging a card preserves its size. The editor previews the resulting widths as percentages and explains why a card may still fill the row after a size change.
* **Mobile navigation.** The panel requests the next page without the previous 120 ms delay. The header and cards appear together in a single transition.
* **CPU and RAM thresholds.** The card background, border and chart turn orange at the warning threshold and red under critical load. The original colors return when usage falls below the threshold.
* **Installation and recovery.** The installer checks free disk space and prevents concurrent runs. Before modifying an existing installation, it saves a snapshot and attempts to restore files and services if deployment fails. Update Docker agents on the host with `deploy_en.sh`. Systemd agents still support updates from Telegram and the WebUI.
* **Resource cards** adapt to desktops, tablets and phones. In size S, a horizontal line animates into a miniature chart. Hovering reveals a magnifier over a softly shaded background. Clicking or tapping opens the full chart with the selected period. Sizes M, STD, W and L offer period selection, tooltips, zoom and reset directly in the card. The menu and magnifier match the resource color.
* **Service controls** check the target name and type against the list of managed Systemd services and Docker containers. Nodes validate the server’s public IP address and port before starting an iPerf test.
* **Documentation.** Updated the WebUI screenshot and the Telegram and WebUI plugin guides. The [Operations Center guide](OPERATIONS.en.md) is now available in English.
* **Removal:** The installer saves a backup by default. Removing the current installation without keeping a copy requires typing `DELETE`.
* **PWA Updates:** Activating a new version clears outdated dashboard caches while preserving caches from other applications.
* **WebUI Redesign & Responsive Navigation:** Refreshed all pages across light, dark and AMOLED themes. On desktop, the sidebar can be pinned, expanded on hover or collapsed to icons; on phones and tablets, the bottom navigation can be pinned, hidden on downward scrolling or displayed without text labels.
* **Sign-In & Reconnection:** Added a personalized greeting and avatar after sign-in. The form clears both fields if the server rejects the Telegram ID or password and retains input on network errors. During a server reboot, the header displays the reconnection attempt number while keeping the dashboard visible.
* **Chart Loading & Live Updates:** Loading skeletons replace zero placeholders and empty traffic charts before data arrives. Actual zero readings remain visible, the dashboard layout is applied before the first paint, traffic and resource charts scroll smoothly as samples arrive, and expanded charts stay synchronized with the main view.
* **Node Network Traffic Monitoring:** Network interface selection is synchronized across each node's card, chart and details. Traffic totals survive reboots, while speeds are calculated from fresh samples. The list shows current speeds with traffic totals in the ⓘ tooltip; node details show totals with speeds in the tooltip.
* **Haptic Feedback Customization:** On supported devices, the More menu offers independent feedback intensity settings for buttons, switches and sliders, with a preview pulse when selecting a level.
* **Holiday Decorations:** From December 15 through January 15, interactive snow accumulates along the top edges of widgets and can be brushed away with a mouse or finger, or shaken off on devices with motion sensor access.
* **Installation & Updates:** WebUI libraries, Telegram scripts and the flag font are served locally. The installer checks local dependency copies if the download source is unavailable, and settings loading messages and node update prompts follow the installer language.

---

## [1.28.2] - 2026-12-07

### 🚀 Added
* **Screenshot Mode:** A toggle in the header and mobile menu blurs sensitive data (IPs, server names, tokens, sessions, logs, and terminal output), saves your choice, and syncs across browser tabs while keeping empty search fields and mode hints readable.
* **PTR Hostname Lookup:** Status reports show the reverse DNS name of the server's public IP (preferring IPv4 with IPv6 fallback) under network traffic stats, and hide the line if none is set.

### 🐛 Fixed
* **Process CPU Usage on Multi-Core Servers:** Fixed CPU percentage calculation where each core counted as `100%` (causing values above `100%`); usage now maps accurately to `0–100%` of total server capacity.
* **Node Mass Commands:** Restored command validation in `/api/nodes/monitor/command` so bulk node actions (`selftest`, `speedtest`, `update`, `reboot`, and others) execute instead of returning `400 Bad Request`, with succeeded/failed counts and clear API error messages in the Nodes Monitor.
* **Login Card in Performance Mode:** Fixed the sign-in card disappearing when Lite / Performance mode disables animations, and preserved the active Magic Link ID screen during periodic Telegram-only status refreshes.
* **Mobile Update Status & Modal Polish:** Fixed mobile layout wrapping and spinner alignment in the Settings update status block, added smooth transitions and proper layering for the Ping Target and Meta modals, and rendered country flag icons properly inside the Node Updates modal.
* **Range Slider Touch Haptics:** Fixed touch tracking on range sliders so haptic feedback triggers reliably on the first drag, track tap, and after interrupted gestures.
* **Login Language Switcher:** Fixed language switching on the sign-in page so all labels, titles, and tooltips update properly.
* **Background Error Logging:** Removed silent error swallowing in background monitoring, node agents, and live panel streams so failures are recorded in logs for faster troubleshooting.

### ✨ Changed
* **Redesigned Agent & Node Updates Block:** Overhauled the updates section in Settings with a compact cluster status badge, a glassmorphic node-by-node breakdown modal with status borders, and each node's actual client version.
* **Refined Sign-In & Magic Link UX:** Moved Magic Link into a dedicated button above Password Login with unified transition animations, replaced the text back link with a redesigned circular back arrow, and used the PWA favicon as the sign-in badge with an automatic fallback icon.
* **More Flexible Touch & Haptic Feedback:** Reworked vibration feedback for confirmed actions and switches, and scoped elastic toggle scaling strictly to touch screens while respecting reduced-motion preferences.
* **Visual Polish:** Added compact tooltip terminal icons, Telegram-blue sign-in styling, symmetric operations history and gateway status icons, and clean CSS icons.
* **Update Without Backup (`deploy.sh` / `deploy_en.sh`):** Replaced the `Show Git diff` prompt on local changes with `Update without backup (overwrite local changes)`.
* **Under-the-Hood Security & Consistency:** Hardened the web UI against unsafe content injection, migrated remaining system command executions across the panel, CLI, watchdog, and node agent to asynchronous `create_subprocess_exec` with static executables (and pure-Python log tailing) without adding suppression comments, deduplicated SSE and auth helpers, unified page translations across the panel, and updated monitoring, README anchor links, and Telegram Login Widget (`Redirect URLs`) documentation.

---

## [1.28.1] - 2026-11-21

Release **1.28.1 (Build 100)** focuses on absolute WebUI production reliability and uncompromised code security hardening. We resolved subtle client-side routing edge cases, introduced seamless IPv4/IPv6 dual-stack infrastructure support, and achieved 100% compliance with our strict Zero-Suppression static analysis standards.

---

### 🌐 Infrastructure & Dual-Stack Networking (IPv4 / IPv6)

* 🔀 **Intelligent IP Address Badges:**
  * **Instant IPv4/IPv6 Toggling:** Server and agent cards now fully support dual-stack networking. When a node provides both addresses, clicking its badge instantly switches between address families. Your preference is retained throughout the session (`sessionStorage`), and copying always targets the currently active address.
  * **Streamlined Address Modal:** The full address list modal opens only when a node has multiple addresses within the same family (e.g. 2+ IPv4 or 2+ IPv6). When exactly one IPv4 and one IPv6 exist, clicking the badge toggles the display directly without modal interruption.
  * **Encrypted Network Transport:** The `/api/agent/ipv4` and `/api/agent/ipv6` endpoints now return encrypted payloads requiring strict session authentication. Node agents now discover global IPv6 addresses directly from OS interfaces without relying on third-party services.

---

### ⚡ Single Page Application Stability (SPA Polish)

* 🔔 **Seamless Notification Center:**
  * **Persistent Notification Bell:** Fixed event listener detachment during SPA view transitions. Viewing, reviewing, and clearing notifications works reliably across all panel sections without full page reloads.
  * **Guaranteed Clear All:** Resolved a modal event interceptor conflict that previously prevented the clear request from reaching the backend. Clearing operations are strictly user-scoped with debounced click protection.
  * **Automatic CSRF Recovery:** When a session token expires during an operation, the panel automatically refreshes authentication credentials and transparently retries the request.

* 🧭 **Context Preservation & UI Continuity:**
  * **Persistent Billing Controls:** Server rental metrics and billing drawer triggers in the header bar are preserved when navigating between the Dashboard and Settings.
  * **Complete Settings Hydration:** User lists, node configurations, and system parameters load and render completely regardless of whether accessed directly or via in-app transitions.
  * **Reliable Ping Target Persistence:** Ping target changes (Google, Cloudflare, or internal gateway) are saved immediately to the system configuration without requiring a service restart.

* 🎨 **Visual Consistency & Typography:**
  * **Targeted Emoji Polyfill:** SVG flag replacement now applies exclusively to national country flags on Windows systems. All standard Unicode emojis remain native, and gradient heading cloud icons preserve vector gradient fidelity.

---

### 🛡️ Security Hardening & Zero-Suppression Standards

* 🧱 **Native DOM Construction (Elimination of Raw HTML):**
  * **XSS Vector Eradication:** Dynamic UI rendering (user and node tables, modal windows, auto-save indicators, and keyboard shortcut cards) has been completely rewritten using safe native DOM APIs (`document.createElement`, `document.createElementNS`, `.textContent`, `.replaceChildren`).
  * **Removal of HTML String Sinks:** Eliminated string concatenation and unsafe HTML template parsing, ensuring zero injection attack surfaces and clean security audit reports.

* 🔒 **Object Injection Sink Protection:**
  * Dynamic property accesses across localization dictionaries, configuration tables, and permissions have been migrated to ECMAScript standard methods: `Reflect.get`, `Reflect.set`, and `Array.at`. Prototype poisoning and object injection vectors are eliminated at runtime.

* 📐 **Lexical Scope Isolation & Numeric Safety:**
  * **Lexical Scope Optimization (Biome):** Complex chart gradient generators and dynamic callbacks have been extracted to top-level module scope, preventing closure leaks and serialization warnings.
  * **Integer Precision Guarantees:** Large 32-bit integer boundaries are computed using exponential expressions (`2 ** 32`), eliminating runtime precision loss warnings.
  * **Clean Modal Scoping:** Fixed variable shadowing and duplicate declarations in `showModal`, attaching close and action handlers directly to DOM elements upon instantiation.

* 🎯 **100% Clean Static Code Analysis:**
  * Passed comprehensive audits across Bandit (`-ll`), ESLint, Codacy, and Biome with **zero suppressions** (`# nosec`, `# noqa`, `/* eslint-disable */`). Every finding was resolved through genuine architectural refactoring.

---

### 🔄 Changed

* **Zero-Crash Long Polling for Telegram:** Telegram polling timeout is locked at 20 seconds with exponential backoff from 2 to 30 seconds plus jitter. Brief network drops log at `INFO`, while sustained outages produce summarized reports at most once per minute (`WARNING` after 1 min, `ERROR` after 5 min). Main and notification bot states are isolated.

> **Note:** This update is fully backward compatible. No database migrations or manual reconfiguration are required.

---

## [1.28.0] - 2026-11-19

### 🚀 Major Highlights

* ⚡ **Full Single Page Application (SPA) Web Panel** — Server management is elevated to a modern web app experience without unnecessary page reloads:
  * **Instant section transitions:** Navigating between Main Dashboard (`/`), Server Monitoring (`/nodes`), Operations Center (`/operations`), and Settings (`/settings`) happens instantly via an AJAX client-side router. No white flashes, dropped form state, or script re-execution.
  * **Hardware-Accelerated View Transitions without Jitter:** Integrated browser-native View Transitions API with GPU acceleration for fluid cross-fading. Eliminated double-animation stutter, while preserving an accessible CSS fallback with entrance animations and `aria-busy` indicators for older browsers.
  * **Live URL and History Synchronization:** Filters, tabs, and page numbers (`node_id`, `status`, `page`, `per_page`, `tab`) sync immediately to the address bar via `history.pushState`. Browser Back and Forward buttons operate smoothly and predictably.
  * **Correct Return from Settings:** The Back button returns to node monitoring when Settings was opened from there, or to the dashboard when opened from the main page. The return route survives a page refresh.
  * **Smooth Transitions across Screen Sizes:** The current page and charts remain visible until the request completes, and the incoming page initializes inside the transition. Animation duration and travel adapt to screen dimensions and respect reduced motion preferences. Returning to monitoring displays the last snapshot until fresh data arrives.
  * **Headers without Overlap:** Different header layouts fade out and in sequentially, preventing overlapping controls and stretched snapshots when their dimensions differ.

* 📊 **7-Day Uptime Status Capsules** — Visual reliability tracking on the main dashboard inspired by modern cloud status pages:
  * **6-hour resolution:** The past week is displayed as 28 sleek capsules. Each capsule is split into three 2-hour segments, enabling administrators to assess outages at a glance.
  * **Intuitive color coding:** Green indicates healthy service, yellow highlights internet or ping drops, red marks host downtime or server reboots, and grey represents pre-monitoring time.
  * **Interactive incident cards:** Hovering on desktop or tapping on mobile reveals a detailed card with the exact timestamp, uptime percentage, and down-to-the-minute outage duration for both network and host issues.
  * **Self-pruning storage:** Data is kept in a rolling 7-day window, preventing database bloat while maintaining an accurate recent history.

* 📑 **Operations Center & Infrastructure Audit Trail** — Granular visibility and control over all remote server operations:
  * **Paginated browsing:** Command history no longer causes endless scrolling — switch pages and choose page sizes from 10 to 100 entries.
  * **Full execution context:** Each card displays the dispatcher, progress status, exit code, and terminal logs, with network traffic updates streaming in real time.

---

### 🛡️ Production Stability & Security

* 🖱️ **Protection against Repeated Clicks:**
  * **Latest Selection instead of a Request Queue:** Rapid page and log tab changes are combined with a short delay. Selecting an already loading page or active log stream does not open another connection.
  * **Services without Duplicate Requests:** Identical data requests share one pending connection, list refreshes reuse the active service stream, and another command for the same service is blocked until the previous confirmation and execution finish.
  * **Connection Cleanup and Recovery:** Leaving the dashboard closes log and service streams and cancels queued switches and reconnects. Late events are ignored, and request locks are released after errors, cancellation, or timeouts.

* 🌐 **Resilient Navigation during Server Errors:**
  * **Protection against Stale Prefetch Cache:** HTML pages and error responses use `Cache-Control: no-store`, while prefetch and prerender caches are cleared without resetting sessions or user preferences. The policy also covers HTTP errors and redirects.
  * **502/503/504 Handling without Losing the Current Screen:** Navigation retries a transient gateway failure once unless the server specifies `Retry-After`. If the retry fails, the current page stays visible with a notification instead of forcing navigation to an error document.

* 🔄 **Resilient Telegram Runtime (Zero-Crash Polling):**
  * **`deleteWebhook` Timeout Recovery:** If the Telegram API hangs while purging backlogged updates at startup (`drop_pending_updates=True`), the system automatically falls back to an instant unbinding (`drop_pending_updates=False`) from the 2nd attempt onwards. Eliminates systemd restart crash loops caused by Telegram latency.
  * **Continuous Long Polling:** The main bot update loop gracefully handles network timeouts and 502 Bad Gateway errors by pausing briefly and reconnecting without killing the service process.
  * **Isolated Restart Notifications:** The `core/restart_notification.py` service dispatches maintenance alerts independently from the core bot event loop.

* 🔒 **Core Security Hardening (Subprocess & Code Quality):**
  * **Command Injection Eradication:** Subprocess calls in `manage.py` (`git`, `docker`, `systemctl`, `journalctl`, `sqlite3`, etc.) now strictly use fixed static argument tuples in `asyncio.create_subprocess_exec`, fully neutralizing command injection risks.
  * **Zero-Suppression Standard:** Reached 100% compliance with CodeQL, Codacy, and Bandit standards without relying on suppression comments (`# noqa`, `# nosec`).
  * **Randomness Scope Isolation:** Visual canvas animation helpers in `common.js` are separated from cryptographic utilities, eliminating false positives in security scanners.

* 🧹 **Automated Log Hygiene:**
  * Log retention in `logs/` is reduced from 30 to 7 days, with background pruning every 6 hours to protect server disk space from runaway log growth.

---

### 🎯 Usability & Interface Polish (UX)

* **Refined Terminology:** Eliminated ambiguous and outdated jargon:
  * Replaced "VNC" with "Terminal" / "SSH Terminal" (matching the underlying SSH protocol).
  * Replaced "ROM" ("ПЗУ") with "Disk".
  * Clear "Download / Upload" terminology for speed tests.
  * Removed confusing "(on/off)" suffixes from mute buttons and aligned the conversational tone across UI views.
* **Intuitive Uptime Metrics:** Clarified distinctions between OS uptime and service availability: widget title set to "Server uptime", cumulative runtime labeled "Online", and reliability named "Availability".
* **Node Traffic Synchronization:** Changing the network interface in a node modal immediately recalculates bandwidth usage and updates the interface badge.
* **Resilient Metrics Sparklines:** CPU and Disk sparklines render reliably under sustained steady load or 100% saturation, dynamically switching to alert colors when crossing warning thresholds.
* **Interface Memory:** Active network adapter selections are remembered in the browser individually for each server.

---

### ⚙️ Maintenance & Dependencies
* Resolved vulnerability GHSA-xmj3-9gf7-h52w by bumping `setuptools` to `>=84.1.0`.
* Pruned deprecated callback handlers and dead code in `modules/nodes.py`, `modules/services.py`, and `modules/selftest.py`.
* Preserved local user file edits during automated updates and deployments.

## [1.27.3] - 2026-11-08

### ✨ Added
* 🌐 **Per-Interface Network Monitoring** — Network charts are no longer limited to an aggregated total. A clean interface selector is now available directly in the chart header across both the main dashboard and node inspection modals:
  * **Pinpoint bandwidth hogs instantly:** Effortlessly toggle between total server traffic and specific adapters, such as primary NICs (`eth0`), VPN tunnels (`wg0`), or Docker virtual networks (`docker0`).
  * **Peak bandwidth capture:** In addition to average transfer rates, the system reliably captures short-lived ingress and egress traffic spikes so bursts never go unnoticed.
  * **Smart state retention:** Your selected interface is preserved across views, and active interfaces are detected dynamically.
* ⏱️ **Network Latency (Ping) Integrated into Traffic Charts** — Connection health and bandwidth usage are now unified on a single screen:
  * **Effortless root-cause diagnosis:** Latency (ms) is plotted alongside incoming and outgoing traffic. You can immediately see whether latency spikes correlate with heavy downloads or if the bottleneck lies upstream with the provider.
  * **Persistent latency trends:** Response times are automatically archived alongside standard metrics history, from live second-by-second updates to multi-day overviews.
* 📊 **Expanded node charts.** Expand CPU/RAM and network charts in node dialogs on the dashboard and monitoring page for a closer look. Live updates continue in expanded view, and the translucent background and gradient fills adapt when the window is resized.
* **Node client updates alongside agent updates.** Telegram, the WebUI, and the interactive installer prompt the main administrator to confirm updates for eligible nodes. Once the updated agent starts, confirmed nodes switch to the same Git commit. Older clients need a one-time manual installer update.

### 🐛 Fixed
* **Zoom reset.** The Reset button appears after zooming and hides when the default view is restored. Incoming data alone does not show the button.
* **Network chart rendering.** Traffic lines are smoother, isolated samples appear as points, and the ping line updates smoothly without jumping from the bottom of the chart.
* **Empty logs.** The dashboard shows an empty state when no entries match the selected log level and skips blank lines.
* **Renaming nodes.** Opening the name editor preserves row height and column widths.
* **Users table.** The ID column comes first, followed by name and role.
* **Ping settings.** The interval field, protocol selector, and target button fit on a single row. The button uses the shorter “Internal” label, and the target dialog shows the full name.
* **Russian label capitalization.** Standardized sentence case across labels in the web panel and bot menus, including the ping, service, and traffic update intervals.

## [1.27.2] - 2026-10-31

### 🐛 Fixed
* **Notification Toggle Synchronization Between WebUI and Bot:** Resolved unintended filtering of global notification preferences (`node_resources` and `node_logins`) in `_alerts_for_web`, which previously caused node alert toggles to render as disabled in the WebUI and risk overwriting active bot configurations during auto-save. Added explicit template context flags `check_node_resources` and `check_node_logins`.
* **Node Settings UI Consistency in Telegram:** Standardized the placement of status checkmarks in node alert settings: moved the indicator for "Payment Reminder" to the right side (`💳 Payment Reminder : ✅/❌`), matching the format of all adjacent toggle controls.
* **Logs Level Dropdown Positioning:** Adjusted alignment and positioning for the log filter menu (`left-0 top-full`), preventing the dropdown container from clipping beyond the left boundary of the dashboard card.
* **Client-Side JavaScript:** Resolved an unnecessary return value inside the `forEach` callback in `initGlobalLazyLoad` (`core/static/js/common.js`).

## [1.27.1] - 2026-10-29

### 🚀 Key Feature
* 📋 **Any service's logs right in the dashboard** — the Logs block is no longer limited to bot and server logs. Attach any systemd service or Docker container and follow its journal live (`journalctl -u` for systemd, Docker API for containers), with the last 300 lines of history and the level filter.
  * **Source management:** the "+" button next to the tabs opens a modal with two lists — tracked services and services available to add. Only running ones are shown by default; stopped ones are reachable via search.
  * **Smart search:** tolerates wrong keyboard layout ("тпштч" → `nginx`) and typos including transpositions ("ngnix", "dokcer"), offering matches under a "Did you mean" hint.
  * **Service tab:** while viewing, a dedicated tab with the service name appears. The close icon removes the only source; with several sources an arrow reveals a compact dropdown for switching and removal. Selection persists across sessions.
  * **Safety:** service names are validated against the actual inventory of installed units and containers; commands are built without a shell.

### ⚡ Performance
* **Service discovery orders of magnitude faster.** Previously every service spawned its own `systemctl show` process (hundreds of forks per request on a typical VPS). Now all statuses come from two `systemctl` calls and one Docker request; results are cached server-side (30 s, invalidated on start/stop/restart) and in the browser for the tab lifetime. This speeds up the Telegram bot's service list as well.
* **Static assets without a restart.** The asset version tag (`?v=`) is now derived from JS/CSS modification time instead of being frozen at process start, so browsers reliably receive fresh files after an upgrade.

### 🐛 Fixed
* **Header vanishing on theme switch (mobile):** View Transitions are skipped on narrow screens — the sticky navigation no longer disappears on a scrolled page.
* **Theme slider in accessibility mode:** its position is recalculated after toggling the mode to match the new dimensions.
* **Lazy loading on window resize:** the observer re-initialises when crossing desktop ↔ tablet ↔ mobile breakpoints instead of only at page load.
* **Watchdog consuming resources while idle:** the systemd unit is configured as an event-driven `oneshot` handler (`OnFailure`) before the bot starts; upgrades no longer restart it as a long-running service.
* **Log noise when switching sources:** a connection reset while sending SSE headers (the browser closes the old `EventSource` before the server replies) no longer leaves a `ClientConnectionResetError` traceback — across all SSE endpoints.

### ✨ Interface
* **Consistent Logs controls:** the level filter and source switcher share the same height and visual style; the block title is shortened to "Logs". The output area has a fixed height and no longer shrinks when the selected source has few entries.
* **Mobile layout:** on narrow screens the controls take their own full-width row with no gaps or wrapping; labels shrink to "Bot"/"Server", long service names truncate with an ellipsis, and on the narrowest screens the filter keeps only its icon.
* **Documentation & UI asset refresh:** updated the project screenshot gallery (`assets/`) — mobile PWA client, web console, responsive metric charts and node monitoring views.

## [1.27.0] - 2026-10-26

### 🚀 Key Innovations
* 🔐 **One-Click Telegram Sign-In (OIDC)** — Upgraded the web console with native Telegram Login widget support, enabling seamless one-click cryptographic authentication without manual password entry.
* 🔔 **Cross-Platform Background Web Push** — Real-time infrastructure alerting now extends beyond the messenger: critical alerts regarding resource spikes, service downtimes, and unauthorized SSH sessions are delivered straight to your desktop and mobile OS (Android/iOS) even when the browser is closed.
* 🌐 **Resilient Connection & Session State Management** — Re-architected the web client's networking layer: added graceful background reconnection when roaming across networks or unlocking mobile devices, granular connectivity status telemetry, and encrypted persistent session storage (`config/web_sessions.enc`) ensuring active logins survive server restarts and upgrades.
* 🧩 **Modular Custom Extensions & Integrity Verification** — Established a robust foundation for platform customizability: user-defined bot modules and custom dashboard views now reside within an isolated `custom/` directory featuring automatic discovery and upgrade persistence. The system core is strictly safeguarded by a SHA-256 cryptographic verification engine.
* 📢 **Client Alert Gateway & Two-Way Helpdesk** — The subscriber communication module (`client_alerts`) has evolved into a comprehensive customer engagement platform:
  * **Bilingual Auto-Detection:** Automatically matches subscriber locale (`ru`/`en`) based on Telegram client preferences, complete with instant in-chat language switching.
  * **Two-Way Helpdesk Ticket Flow:** Clients can message the gateway bot directly (protected by a sliding-window anti-flood filter scaling up to 20,000 states), while administrators reply with a single tap from the master bot via inline FSM workflows.
  * **Interactive Polls & Real-Time Reaction Telemetry:** Native Telegram poll broadcasts with live response aggregation and subscriber reaction tracking recorded directly into broadcast metrics.
  * **Broadcast History & Concurrent Recall:** Sent broadcasts are tracked in an interactive registry with engagement statistics, featuring instant mass deletion across all subscribers via concurrent async worker pools.
  * **Granular Preference Management:** Subscribers can independently tailor notification filters per infrastructure node, toggle broadcast streams, or activate mute-all modes guarded by confirmation dialogs.

### ✨ Performance & Interface Refinements
* 🛡️ **Zero-Overhead Event-Driven Watchdog** — Redesigned failover monitoring: systemd environments leverage an ultra-responsive `OnFailure` hook while Docker deployments utilize real-time streaming events, dropping idle memory consumption to a strict 0 MB. In the event of an unexpected fault, Watchdog spins up in milliseconds, dispatches an exhaustive diagnostic traceback to Telegram, and immediately relinquishes resources.
* 📊 **Persistent Traffic Accounting & Guaranteed Backups** — Network traffic telemetry now maintains unbroken continuity: metrics are automatically checkpointed upon service shutdown and instantly restored across restarts (systemd, Docker, or node reboots) with zero data loss. Scheduled auto-backups operate in a non-blocking background queue with robust storage lock prevention.
* 🎨 **Seamless Theme Adaptation & Fluid Micro-Interactions** — Completely redesigned the visual aesthetics and responsiveness of theme switching: the dashboard now natively honors OS system preferences out of the box (automatically matching Light or Dark mode without unnecessary steps), the mobile selector features a premium frosted-glass sliding pill indicator, and desktop controls incorporate fluid, tactile micro-animations. Theme transitions across the entire interface now feel cinematic with soft crossfade blending and frame-perfect chart rendering.
* 📳 **Refined Tactile Haptic Feedback** — Standardized tactile response across both WebUI and Telegram Mini App: control switches, sliders, and navigation buttons now provide delightful physical confirmation with customizable intensity settings.
* 🖥️ **Instant Terminal & Streamlined VNC** — Cold-start latency for web console and VNC sessions has been reduced to near-instant levels, encrypted modern OpenSSH keys are fully recognized, and node network credentials can be copied with a single tap.
* 📜 **Next-Gen Linux SSH Session Tracking** — Audit telemetry and Fail2Ban integration natively support `sshd-session` process topologies on modern distributions (Ubuntu 24.04 and Debian 12), coupled with standardized ISO timestamps and pre-filtered query parsing to reduce CPU load.
* 📱 **Adaptive Layout & Guided Onboarding** — The dashboard is meticulously adapted for any screen width with streamlined metric timelines, modernized form controls, and an interactive CLI installation flow with pre-configurable `.env` locale defaults.
* 🛡️ **Two-Step Infrastructure Guardrails in Telegram** — Destructive node commands (reboots, package upgrades, and daemon restarts) now enforce mandatory interactive confirmation dialogs with role-based permission verification.

### 🔒 Platform Hardening & Security
* **Perimeter Validation & Secure Telegram Avatars** — Strict input sanitization for network destinations and iPerf endpoints (`network_validation.py`) eliminates SSRF and command injection attack vectors. Telegram profile avatars are routed and cached securely through an internal reverse-proxy gateway, preventing third-party tracking and CORS leakage.
* **At-Rest Secret Encryption & UI Isolation** — Terminal session credentials are encrypted on disk via AES-128 (Fernet), dynamic DOM containers are strictly sanitized against XSS, cookies enforce strict isolation flags, and server logs are scrubbed of sensitive runtime tokens.
* **Runtime Modernization** — Production environments standardized on Python 3.11 with core security dependency updates (`setuptools >= 84.1.0`, `Pillow 13.0.0`) addressing upstream CVE disclosures.


## [1.26.1] - 2026-10-14

### ✨ Improved
* **Unattended, Non-Interactive Installation:** The installer (`deploy.sh` and `deploy_en.sh`) now runs completely unattended: suppresses `needrestart` prompts during daemon/kernel updates, automatically resolves package config conflicts, and waits up to 60 seconds for `apt/dpkg` locks. Fresh installs and upgrades on Debian 12+ and Ubuntu 22.04+ no longer hang in the terminal.
* **Ookla Speedtest on Any Ubuntu Release:** Speedtest repository setup now automatically falls back to a compatible release for all Ubuntu versions that lack official Ookla repo entries (including Ubuntu 24.04 `noble`).
* **Disk Usage Breakdown:** The storage widget now surfaces the top 5 heaviest directories in the root partition (such as `/usr` or `/var`), skipping pseudo-filesystems. Sizes are recalculated in the background every 5 minutes without causing disk I/O spikes. Clicking toggles between data size and percentage.
* **Clear Process Naming:** CPU and RAM monitoring now cleanly distinguishes bot services as `tg-bot` (main engine) and `tg-watchdog` (monitoring/alerting) instead of listing generic `python` processes.
* **Snappier Web Terminal:** Terminal CPU load sampling has been streamlined to a fast 0.1-second interval, eliminating stream lag when opening the console.

### 🐛 Fixed
* **WebUI Script Stability:** Fixed scope issues for web panel functions (settings save buttons, filters, and bulk node commands now remain interactive across SPA page transitions). Replaced unsafe direct `eval()` calls with sandboxed execution.
* **Node Setup Order:** Working directories and Python virtual environments are now created before running speed tests, preventing missing path errors during first-time node setup.
* **Environment Migration Bug:** Fixed an unhandled error in `migrate.py` (`lines_to_add` undefined) when automatically inserting missing `.env` variables.
* **Node Connection Diagnostics:** When node requests are intercepted by a reverse proxy or CDN (Cloudflare, Nginx error screens, etc.), the node clearly identifies the missing signature header rather than failing silently.
* **Documentation Links:** Fixed broken Table of Contents anchor links in the project README.


## [1.26.0] - 2026-10-07

### 🚀 New Features
* **HTTPS for an IP address.** The installer sets up Nginx + Certbot not only for a domain but also for a public IPv4 without one (160-hour certificate with automatic renewal). An existing certificate (Nginx, Cloudflare Origin, Certbot) is reused so repeated runs don't hit Let's Encrypt limits. Requires inbound port 80; private IPs are not supported.
* **Agent migration to HTTPS.** Nodes move in stages (master first, then nodes): the agent discovers the HTTPS address and validates the certificate, while a restricted HMAC-signed HTTP bridge covers the transition. Managed with `tgcp-bot tls status | check | finalize`.
* **Chart period.** Resource and network charts (agent and node windows) got a period selector from 3 minutes to 7 days. History is stored in the database (raw samples for an hour, per-minute for a day, five-minute for a week), delivered over an encrypted SSE stream; short periods update live.
* **`tgcp-bot` CLI.** Commands for status, restart, changing the initial password, and controlling the HTTPS migration.
* **WebUI Logs.** Added dropdowns for instant real-time log filtering by level (INFO, WARN, ERROR) for the bot.

### ✨ Improved
* **Seamless updates.** The new version is prepared in a separate copy and swapped in only when ready; `.env`, configuration, and logs are preserved. Systemd ↔ Docker and Docker profile switches no longer delete data.
* **Installer.** Shorter, clearer messages, technical Nginx/Certbot output is hidden, and failures state the cause and next step. Operation headers now say exactly what is happening: install, reinstall, update, or uninstall of the agent or the node. A failed HTTPS setup leaves the previous one intact.
* **Node window.** Text, emoji, icons, and chart fonts scale to the screen; long names shrink to fit and the country flag is shown as an SVG icon. The node ID is shown next to the name, and the Settings table now has an "ID" column instead of "Token".
* **Top processes.** Clicking a value toggles between percent and the real figure (CPU frequency, memory in use, disk share).
* **Maintenance.** Internal caches are bounded by size and age (no Redis needed), unused dependencies removed, tests added for HTTPS/Certbot/migration, documentation updated (RU/EN).

### 🐛 Fixed
* The browser no longer keeps stale JS/CSS after an update — no hard refresh required.
* The installer waits for apt/dpkg to be released (up to 10 minutes) instead of failing with "Code: 100".
* Telegram billing: the currency no longer resets to dollars after changing the amount or date.

### 🔒 Security
* Roles are checked right before every privileged action in Telegram and the WebUI.
* Removed the default `admin` password — the installer generates a random one.
* Node tokens never appear in pages or URLs; the panel works by numeric ID.
* The SSH terminal verifies the server host key; reverse-proxy headers are trusted only from configured proxies.
* In the Secure Docker profile the bot only reads Docker data; the WebUI on the host is reachable only via the local address.

---
## [1.25.3] - 2026-09-27

### 🔒 Security:
* **Dependencies:** Patched CVE-2026-62949 (Denial of Service) by updating the `asyncssh` library.
* **Core:** Conducted a comprehensive code security audit. Addressed potential random number generation vulnerabilities (CodeQL) and prevented crashes during system interrupts.

### ✨ Improved:
* **WebUI & UX:** Major interface upgrade: added strict localized form validation for settings, improved keyboard accessibility (fixed `Tab`/`Ctrl` conflicts), and enhanced modal stability. Unreliable emojis were replaced with cross-platform SVG icons.
* **Monitoring (Selftest):** System reports are now more concise — the bot no longer clutters the summary with zero-values when it isn't consuming resources (CPU, RAM).
* **Code Optimization:** Executed a deep refactoring of the core and modules (over 40 files). Enforced strict typing standards (Ruff), removed dead code, and optimized imports, making the bot faster and more reliable.

### 🐛 Bugfixes:
* **Localization:** Restored missing translations for toast notifications on the login and password reset screens.

### 📝 Documentation:
* **Administration:** Published comprehensive guides: a security policy (`SECURITY.md` with deployment Best Practices) and `CONTRIBUTING.md`. All technical documentation is now fully bilingual (EN/RU) with easy navigation.

---
## [1.25.2] - 2026-09-20

### ✨ Improved:
* **WebUI / UI Refactoring:** Conducted a global UI refactoring: all emojis have been replaced with modern SVG equivalents and CSS indicators to ensure uniform and stable rendering across all devices.
* **WebUI / Logging:** Implemented automatic server-side log filtering before sending them to the web interface (stripping bot-generated emojis), while preserving the original characters in the log files for historical records.
* **WebUI / Security:** Added built-in `filter_zalgo` filtering at the core level to prevent injection of non-standard unicode characters and text distortion.
* **Updates:** Added confirmation dialogs before initiating system (apt) and Xray/3X-UI updates to prevent accidental execution of long-running processes.
* **Translations:** Added a fallback translation API (MyMemory) for fun facts in case of a `429 Too Many Requests` error from Google Translate (common for datacenter IPs).
* **Logging:** Improved and localized translation error logs. Removed bulky HTML response bodies from logs to keep the console clean.

### 🐛 Bugfixes:
* **WebUI / Telegram API:** Removed incompatible parameters and emojis from update confirmation buttons, restoring native `style` support for proper rendering in both the WebUI and Telegram.
* **System Update:** Added a check for the `update_os.sh` script before execution. If missing, a safe `apt` wrapper command is executed to prevent false `command not found` errors.
* **Traffic Charts:** Tooltips in the "Node Management" modal and agent network activity charts are now correctly formatted in Mbps and Kbps instead of raw numerical byte values.

---
## [1.25.1] - 2026-09-03

### ✨ Improved:
* **WebUI:**
  * **Easter Egg:** Click the site name in the header 7 times.
  * **Billing Indicator:** The billing icon in the header is now additionally color-coded (green/yellow/red/gray) based on the upcoming payment status.
  * **Dashboard Footer:** The "Powered by Python" badge on the uptime card now has a language icon and cleaner alignment.
  * **AMOLED Theme:** Toast notifications and loading overlays (node details modal, system logs panel) now use a true black background instead of a blue-gray tint, matching the rest of the AMOLED design.
  * **Network Activity:** Traffic chart legend labels renamed from RX/TX to ВХ/ИСХ (incoming/outgoing) for the Russian-language interface.

### 🐛 Bugfixes:
* **Traffic Charts:** Fixed incorrect traffic chart rendering when resizing the widget block.
* **Modals:** Fixed a bug where closing the node details modal (or any other modal) would abruptly scroll the page back to the top instead of staying where it was opened from.
* **Security (WebUI):** The "Hidden Blocks" panel now renders widget names via safe `textContent` instead of `innerHTML`, eliminating a potential XSS vector through block names.
* **Graceful Shutdown:** Fixed graceful shutdown handling for the main bot and alert bot.

### 🔧 Refactoring:
* **Logging:** Translated all logging messages to English for consistency and easier log analysis.
* **Localized Logging:** Implemented localized logging messages for better clarity and consistency.

---
## [1.25.0] - 2026-08-20

### 🚀 New Features:
* **WebUI:**
  * **Dashboard Constructor:** Added a new custom interface building feature! You can now rearrange widgets on the main page using drag-and-drop. Blocks automatically adjust their size and width to elegantly fill empty space without leaving gaps. Your custom layout is automatically saved for your device.
  * **Mini Charts:** Added CPU/RAM/Disk mini load charts to the quick stats block (similar to the traffic chart), plus a clear Uptime/Downtime split-bar visualization.

### 🔒 Security & API:
* **Package Security:** Pinned `setuptools` version (>=83.0.0) across deployment scripts to fix CVE-2025-47273 (Path Traversal) and CVE-2026-59890 (MANIFEST.in bypass).
* **Sudo Isolation:** Restricted bot user permissions. Removed `NOPASSWD: ALL` (and `apt` access) to prevent privilege escalation, added support for safe bash wrapper scripts.

### ✨ Improved:
* **WebUI:**
  * **Animations:** Added a smooth "decryption" animation for data (IP Address, Ping) when the dashboard loads before receiving SSE responses, eliminating visual jumps and text flashes.
  * **Navigation:** Optimized the layout of buttons in the navigation bar into logical groups (settings, admin, personalization, profile). The "Edit UI" button now hides its text on mobile devices to save space.
  * **Upload:** Reduced client upload size limit from 50 MB to 5 MB to protect against memory exhaustion (DoS vector).
* **Architecture:** Fixed a potential memory leak in background task management within the module orchestrator.
* **Network Logic:** Completely overhauled the internal ping measurement mechanism. The bot no longer initiates independent requests to nodes (which could be blocked by firewalls), but instead extracts accurate latency data directly from the heartbeat packets of the closest available node.

### 🐛 Bugfixes:
* **System (Systemd):** Fixed the bot process crash by timeout (`stop-sigterm timed out. Killing.`) during `systemctl` restart. The issue was caused by a race condition in the background log monitoring (`tail`, `journalctl`), which immediately respawned upon shutdown.
* **WebUI:**
  * **Layout:** The system logs block no longer collapses and changes its size during the initial page load.
  * **Adaptive Dashboard Grid:** Blocks within the same row are now always height-aligned, and their inner content (services list, node cards, system logs window) correctly adapts to the available space and to manual block resizing, instead of leaving empty stretched areas.
  * **Node Cards:** Reworked node card stats layout (CPU/RAM/Disk/traffic) into a compact grid instead of inline styles, rendering correctly at any size of the "Node Management" block.
  * **Add Node:** Resolved a conflict between two request encryption implementations (`encryptData`) in `common.js` and `dashboard.js` — an older XOR function in `dashboard.js` was overriding the correct AES function, causing the server to fail decryption and return a "Name required" error when trying to add a node.

---
## [1.24.4] - 2026-08-16

### 🔒 Security & API:
* **IP Spoofing Protection:** Strengthened the logic for determining the client's real IP address when using proxy servers. The system now strictly verifies request sources, preventing attackers from bypassing IP blocks by forging headers.
* **Web Interface Security:** Implemented modern security standards (HTTP Security Headers) across all web responses. This protects the control panel from cross-site scripting (XSS), clickjacking, and enforces secure connections (HSTS).
* **Command Injection Prevention:** Eliminated potential vulnerabilities (Shell Injection) in the SSH log viewer and system monitoring (Top) modules. All requests are now strictly isolated before executing server commands.
* **Dependencies Update:** Updated system libraries to patch known vulnerabilities, improving overall bot stability and security.
* **Total Encryption:** All outgoing data from the client to the server (including authorization) is now encrypted on the fly using custom encryption, preventing interception of sensitive information.
* **Smooth Interface (SSE):** Data loading in the web panel (monitoring, charts) has been migrated to continuous Server-Sent Events. Information now updates instantly without delays or redundant server requests, and all streams are securely encrypted.
* **Invisible Protection:** A smart request interceptor has been implemented in the browser. It automatically encrypts outgoing packets and decrypts server responses, working completely transparently to the user.

### ✨ Improved:
* **WebUI (Ping Target Modal):** Increased spacing between radio buttons and labels for better visual readability.
* **WebUI (Ping Target Button):** The button next to the HTTP/TCP/ICMP switcher now always displays the currently selected target (Google, Cloudflare, Internal network) instead of static text.
* **WebUI (Toast Notification):** Selecting a ping target and clicking "Apply" now shows a toast notification with the selected target name.
* **Localization:** The "Between servers / Agent ↔ Nodes" option has been renamed to "Internal network / Ping to your nodes" (EN) and "Внутренняя сеть / Пинг до ваших нод" (RU) for better clarity. Button and toast are fully localized.

---
## [1.24.3] - 2026-07-11

### 🚀 New Features:
* **Gateway Bot (Support Gateway):** Introduced a brand new module for communicating with users and clients. You can now launch a second, independent Telegram bot (by setting `ALERT_BOT_TOKEN` in `.env`) that acts as a gateway for your clients.
  - **Ticket System:** Any messages from clients are forwarded to the administrator in the main bot as convenient tickets. The administrator can reply to them directly with a single click.
  - **System Notifications:** The Gateway Bot automatically monitors node statuses and sends notifications to clients with a list of servers whenever a failure occurs (node downtime) or is resolved.
  - **Mass Broadcasts:** Added the ability to send informational messages, photos, and videos to all Gateway Bot subscribers via a convenient inline control panel.
  - **Anti-Flood & Protection:** Built-in strict spam protection — the bot accepts messages no more than once every 3 seconds and forcibly requires using the "Reply" function to maintain a dialogue, protecting the admin from flood.
  - **Notification management from Alert Bot:** Convenient notification management button both globally from the main bot for all clients (by node) and on the client side.
### ✨ Improved:
* **Button rotation:** Due to the additional features of the node, the order of the buttons and the ability to flip through the buttons (6 buttons per 1 page) have been changed.

---
## [1.24.1] - 2026-07-05

### 🛡️ Security & SAST:
* **WebUI (XSS Protection):** Fixed multiple SAST warnings and potential XSS vulnerabilities. All `innerHTML` assignments involving user data were rewritten using the secure `DOMPurify.sanitize(..., { RETURN_DOM_FRAGMENT: true })` pattern.
* **Unique Identifiers:** Replaced the cryptographically weak `Math.random()` with the secure `window.crypto.getRandomValues()` generator to prevent predictable IDs in modal windows.
* **Core / Subprocess:** Hardened shell command execution in the `fail2ban` module and node agent (`node.py`). Potentially unsafe calls to `create_subprocess_shell` and `subprocess.run` were migrated to `create_subprocess_exec` and static argument lists to prevent Shell Injection vulnerabilities.

### 🚀 Added / Improved:
* **Billing System:** Introduced a comprehensive payment tracking system. For each node and the master server, an admin can now set a rental cost, select a currency (€ / $ / ₽), and configure the next payment date directly from the Telegram bot.
* **Automatic Reminders (Billing):** A background task automatically detects the node's hosting provider (via ip-api) and sends the administrator a warning 3 days before the end of the paid period.
* **WebUI (Rental and Modal Windows):** Informative badges showing the remaining number of days until payment have been added to node cards and the web panel header. The modal window displays details: provider, cost, and exact payment date.
* **DB (Auto Migrations):** An automatic migration mechanism via `aerich` has been implemented, guaranteeing correct database schema updates without data loss.
* **Ping Method Selection:** A switch for the latency measurement method has been added to the WebUI settings: `ICMP` or `HTTP` (`HEAD` request), which solves the problem of ICMP packets being blocked by strict firewalls.
* **Localization and Language Purity:** Conducted a massive cleanup of the interface. In the Russian localization, more than 35 anglicisms were removed ("CPU/RAM/Disk" → "ЦП/ОЗУ/Диск", "Restart/Stop" → "Перезапуск/Остановка", "Offline" → "Не в сети", etc.). For the English localization, pop-up notifications (toasts) were rewritten to a more natural language (for example, "Lite version enabled" instead of "Light Version: ON").
* **Design and Aesthetics:** Redundant green backgrounds and outlines for active elements and badges in node modal windows were removed. The design has become more minimalist, strict, and modern.

### 🔧 Fixed:
* **WebUI (Page Scrolling):** Fixed an unpleasant bug in the dashboard where closing a node details window on desktop devices caused the page to scroll to the very top. Now the scroll position is correctly saved and restored across all device types.
* **WebUI (Node Monitor — SSE):** Fixed an issue with the Server-Sent Events (SSE) channel responsible for pre-rendering services — data is now displayed instantly.
* **WebUI (DOMPurify Protection):** Click handlers on billing buttons have been refactored to prevent their accidental removal by the strict anti-XSS filter `DOMPurify`.
* **Core / Middlewares:** Fixed `AttributeError: 'int' object has no attribute 'tzinfo'` in `CallbackTTLMiddleware` when processing stale callback queries.
* **WebUI (Responsiveness):** The settings page layout has been reworked and now correctly scales on narrow mobile screens without content cropping.
* **Nodes / Agent:** Removed unused global variables in `node.py`, eliminating linter warnings on import.

---
## [1.23.4] - 2026-07-02

### 🔧 Fixed:
* **Nodes / Selftest:** Fixed node selftest command output. The i18n template `selftest_results_body` parameter names did not match those sent by the node agent (`cpu`/`mem`/`disk` instead of `cpu_val`/`mem_val`/`disk_val`), causing unresolved placeholders in the message. Added missing parameters `cpu_bot`, `mem_bot`, `disk_bot` (displayed as "N/A" since the bot process does not run on nodes). CPU, RAM, and Disk values are now formatted in human-readable units (GHz/MHz, MB, GB) matching the main selftest output.

---
## [1.23.3] - 2026-06-17

### 🛡️ Security & SAST:
* **WebUI (XSS Protection):** Fixed multiple SAST warnings and potential XSS vulnerabilities. All `innerHTML` assignments involving user data were rewritten using the secure `DOMPurify.sanitize(..., { RETURN_DOM_FRAGMENT: true })` pattern.
* **Unique Identifiers:** Replaced the cryptographically weak `Math.random()` with the secure `window.crypto.getRandomValues()` generator to prevent predictable IDs in modal windows.
* **Core / Subprocess:** Hardened shell command execution in the `fail2ban` module and node agent (`node.py`). Potentially unsafe calls to `create_subprocess_shell` and `subprocess.run` were migrated to `create_subprocess_exec` and static argument lists to prevent Shell Injection vulnerabilities.

### 🚀 Added / Improved:
* **Network Monitoring (Ping):** The ping measurement mechanism on nodes has been migrated from `ICMP` to `HTTP` (`HEAD` request), resolving the issue of ICMP packets being blocked by strict firewalls and making measurements more accurate and stable.
* **Node Management:** Node ping frequency is now synchronized with the `PING_INTERVAL` parameter from the general panel settings. Nodes cache the result and save traffic by not sending redundant requests on every heartbeat.
* **WebUI (Sorting):** The standard `<select>` for node sorting has been replaced with a Custom Dropdown supporting custom icons for a more modern look. Adjusted spacing and icon positioning.
* **WebUI (Dashboard & Monitoring):** A colored badge displaying the current node ping has been added to node cards. Implemented a unified visual style for ping display across the main page and the monitoring section.

---
## [1.23.2] - 2026-06-16

### 🛡️ Security & CI/CD:
* **XSS Protection (DOMPurify):** Integrated the `DOMPurify` library for strict client-side sanitization of HTML content before rendering dynamic elements (modals, buttons with loaders).
* **Open Redirect Protection:** Added strict validation of `window.location.origin` in the client-side SPA routing (link click interception) to block unauthorized redirects to third-party domains.
* **Supply Chain Security:** Versions for all GitHub Actions (`checkout`, `setup-python`, `shellcheck`, `gitleaks`, `trivy`) are now pinned to full commit SHA hashes instead of mutable tags (`@v4`, `@master`).
* **Static Analysis (SAST):** Resolved Semgrep false-positives in safe `subprocess_exec` calls and log formatters.

### ✨ Improved (UX/UI):
* **AMOLED Theme:** Added a new deep dark theme specifically designed for OLED screens, saving battery and providing a perfect true black background (`#000000`).
* **Responsiveness:** Completely redesigned the logic for displaying the header and mobile menu (Wand button) for the Settings and Nodes Monitor sections. Tools now correctly hide on desktop and show on mobile devices via pure CSS.
* **Accessibility (Inclusive Design):** Added a new feature for visually impaired users, allowing them to adapt interface elements for a more comfortable experience.
* **Performance (Light Version):** The client-side WebUI now supports a "Light Version" mode, enabling pages to load and run significantly faster on low-end hardware.

### 🔧 Fixed:
* **Favicon Upload:** Resolved the "Request too large" bug when uploading custom favicons. The strict WAF limit on the request body size has been increased from 10KB to 5MB, and the Nginx `client_max_body_size` limit has been adjusted, allowing seamless transmission of Base64 images.
---
## [1.23.1] - 2026-06-15

### 🐛 Bug Fixes:
* **Logs:** Fixed a bug where clicking the "Logs" button resulted in an "Unknown command" easter egg. The issue was caused by an incompatibility between `aiogram.Router` in `logs.py` and the new Memory Orchestrator. The handler was refactored to use standard dispatcher registration, restoring proper proxying and lazy-loading.

---
## [1.23.0] - 2026-06-14

### 🚀 Core & Architecture:
* **Memory Orchestrator:** Implemented `core/orchestrator.py` for dynamic memory management (Garbage Collection). Heavy modules are now lazy-loaded and unloaded after 5 minutes of inactivity, saving RAM on low-end VPS.
* **Self-Diagnostics:** The diagnostics module now collects the actual resource consumption of the bot process itself. System metrics (including CPU frequency) have been shifted from general percentages to absolute values to more accurately reflect real-time load. Added an interactive "Update status" button.
* **VPS Optimization:** Introduced a powerful interactive module for system tuning (BBR configuration, Swap setup, cache/log cleanup, snapd removal, Nginx tuning). Options are seamlessly selected via an inline menu with state-preserving checkboxes.

### 🤖 Telegram Bot UI/UX:
* **Chat Hygiene (Smart Cleanup):** Introduced `AutoDeleteMessageMiddleware` to instantly delete user commands, alongside a smart deletion logic for old bot responses. The chat is no longer cluttered with duplicate messages.
* **Top Processes:** Completely redesigned the module's interface. The output of the top 10 server processes by CPU and RAM consumption is now formatted as a compact ASCII table perfectly optimized for mobile screens.
* **Anti-Spam (SpamThrottle):** Completely reimagined the `SpamThrottleMiddleware` protection layer. The rate-limiting logic has been improved to provide more reliable protection against flooding and API overload.
* **Interface Protection:** Rewrote menu invocation logic to prevent the system keyboard from overlapping Telegram inline buttons. Added `CallbackTTLMiddleware` to automatically expire and remove stale menus (older than 30 seconds).
* **Interactivity:** Background Speedtests now feature a live ticking timer, fully compliant with Telegram API rate limits.
* **Ergonomics & Easter Eggs:** Returning to the main menu is now less intrusive (no long greeting). Added a fallback handler for unknown commands that displays random interesting facts with a live typing animation and auto-translation.

### 🌐 WebUI & Dashboard:
* **Drag-and-Drop & Sorting:** Integrated SortableJS to support manual node sorting via Drag & Drop, plus a dropdown menu for automatic sorting (by lowest ping or alphabetical). Custom order is saved automatically.
* **Anomaly Monitoring (Alerts):** Added dynamic warning indicators (⚠️) to the WebUI dashboard. Progress bars now turn orange or red when CPU, RAM, or Disk consumption reaches the configured limits.
* **Design & Grid Alignment:** Synchronized chart colors across the dashboard. The RX/TX traffic columns have been completely redesigned with minimalist icons, unit headers, and strict grid alignment with other metrics (CPU/RAM/DISK).

### 📦 Dependencies & Documentation:
* **Libraries:** Bumped all Python packages to their latest stable and compatible versions (aiogram 3.28.2, tortoise-orm 0.25.4, aiohttp 3.13.5, etc.).
* **Documentation:** Updated `ARCHITECTURE.en.md` and `custom_module_en.md` to reflect the new Memory Orchestrator, Middlewares, and the updated plugin registration system.

---
## [1.22.5] - 2026-06-08

### 🚀 Added:
* **Uptime:** Added the ability to reset the uptime and downtime counters of the main server and nodes to system values via the WebUI (button in details) and Telegram bot (inline button). The reset button is now conditionally displayed only if there is accumulated downtime (counters are not at system defaults). Updated the button UI layout in the WebUI for consistency.

### ⚡ Performance and Optimization:
* **Speedtest:** Added `asyncio.Semaphore` to cap concurrent ping subprocesses (max 15), preventing CPU spikes and "Too many open files" errors on low-end servers.
* **Speedtest / Security:** Replaced `create_subprocess_shell` with `create_subprocess_exec` for `iperf3` and `ping` commands to improve security and execution efficiency.
* **Speedtest / I/O:** Moved blocking file I/O operations (writing server cache files) to `asyncio.to_thread` to prevent event loop blocking.

### 🔧 Fixed:
* **Nodes / Telegram API:** In `api_nodes.py`, added handling for `TelegramRetryAfter` in `process_node_result_background` with a retry loop. This prevents results (like speedtest) from being dropped when multiple nodes reply simultaneously and hit Telegram API limits.
* **Nodes / Heartbeat:** Fixed a race condition in the agent's `send_heartbeat` function in `node.py`. Instead of blindly calling `.clear()` on `PENDING_RESULTS` and `SSH_EVENTS`, it now safely removes only the specific items that were successfully transmitted to the server.

---
## [1.22.4] - 2026-05-24

### 🔧 Fixed:
* **Deploy:** Fixed incorrect indentation in the `docker-compose.yml` generation block within the `deploy.sh` and `deploy_en.sh` installation scripts. This previously caused YAML parsing errors ("mapping values are not allowed in this context") preventing successful Docker container startup.(issue #72)
* **Auth / WebUI:** Fixed an infinite redirect loop on the login page when accessing via HTTP; `secure=True` and `samesite="Strict"` session cookie flags are now applied dynamically only during HTTPS connections. (Issue #69)
* **Nodes / WebUI:** Fixed a bug involving the attempted encryption of the node name, which previously prevented new nodes from being successfully created. (issue #71)
* **Nodes / WebUI:** Fixed the XOR data encryption algorithm for the web interface. Full UTF-8 support is now established by switching to byte-based encryption via `TextEncoder`/`TextDecoder`, allowing the use of emojis (e.g., 🇷🇺) and multi-byte characters in node names without corruption.

---
## [1.22.2] - 2026-04-18

### ✨ Improved:
* **Uptime / Bot:** The `uptime` module has been reworked to match the node uptime report format. It now displays a full 7-field report: Current OS Uptime, Last Outage, Last Reboot, Total Working Time, Total Downtime, Internet Downtime, Physical Unavailability.
* **Uptime / Backend:** Added accumulation of `total_online_seconds` and `total_internet_downtime_seconds` in the `agent_monitor` loop, persistent DB save every 60 seconds, and state restoration via `load_agent_availability_async` in `bot.py`.
* **WebUI / Dashboard:** The uptime card hint on the main page has been reworked into a full 7-field report matching nodes; added `formatDuration` helper function.
* **WebUI / Nodes Monitor:** The uptime popover now uses full `I18N` localization; status row removed from all uptime popovers and hints.
* **Nodes / Uptime:** Reworked node availability tracking. The server now accumulates total uptime and downtime, records the last outage and last reboot timestamps, and separates internet downtime from physical unavailability using heartbeat gaps and `boot_time`.
* **Bot / WebUI / Dashboard:** The `Uptime / Downtime` report is now shown consistently in the node action button, offline details, nodes monitor, and dashboard node modals.
* **Selftest:** External IP output in selftest now uses the `IPv4 / IPv6` format, and internet status is considered healthy when at least one address family is reachable.

### 🛡️ Security:
* **WAF / WebUI:** Eliminated false positive `403 {"error": "Malicious request detected"}` responses for legitimate login and server update requests.
* **WAF:** Narrowed `COMMAND_INJECTION` signatures so ordinary `form-urlencoded` and `JSON` requests are no longer blocked because of `&`, `;`, or `|` in safe contexts.
* **WAF / Nodes:** Excluded the trusted internal `/api/heartbeat` endpoint from WAF inspection so node heartbeats, logs, and diagnostic output cannot trigger false `SQL_INJECTION` / `XSS` / `COMMAND_INJECTION` blocks.
* **WAF:** Corrected regex escaping for the `XSS` and `PATH_TRAVERSAL` signatures so the protection targets real attacks without breaking normal WebUI flows.
* **ORM / Encryption:** Closed the fail-open path in `EncryptedTextField` (`core/models.py`) — encryption and decryption failures now raise explicit exceptions instead of writing or returning plaintext.
* **Configuration / Keys:** Removed unsafe encryption key storage in `config/security.key`; the application now requires `DATA_ENCRYPTION_KEY` from the environment and fails fast if the key is missing or invalid.
* **Logging:** `RedactingFormatter` now always masks tokens, IP addresses, hashes, and identifiers even in debug mode; raw logs are only possible with explicit `UNSAFE_LOGGING=true`.
* **Docker / Compose:** Removed dangerous `privileged`, `pid: host`, `network_mode: host`, `/:/host`, and direct `docker.sock` access; Docker API access now goes through `Tecnativa Docker Socket Proxy` with reduced permissions.

### ⚙️ Architecture & Infrastructure:
* **SQLite / Event Loop:** Migrated `core/config.py` from synchronous `sqlite3` to `aiosqlite`; config load/save paths are now async, and hot bot and WebUI paths were switched to direct `await` usage instead of `to_thread` workarounds.
* **Deploy:** Updated `deploy.sh` and `deploy_en.sh` to migrate legacy encryption keys into `.env`, generate `DATA_ENCRYPTION_KEY` for new installs, and emit a hardened `docker-compose.yml`.
* **Dependencies:** Further pinned key Python dependency versions to reduce supply-chain drift and improve reproducible builds.
* **CI / Dependencies:** Fixed the `aiogram` / `aiohttp` installation conflict in GitHub Actions. `requirements.txt` now uses a compatible and secure dependency set, so `pip install -r requirements.txt` and `safety` checks should no longer fail with `ResolutionImpossible` or outdated vulnerable pins.

### 🔧 Fixed:
* **Nodes / Notifications:** Strengthened `alert_agent_down` / `alert_agent_recovered` deduplication in `node/node.py` into incident-state tracking. A node now emits only one `down` alert for an active outage and only one `recovery` alert after that outage is conclusively closed, even when the connection flaps, the process restarts, or parallel node instances race.
* **Nodes / Logging:** Removed noisy repeated `Agent detected as unreachable` log entries and shortened Cloudflare `502` HTML responses in node logs to a compact summary instead of dumping the full error page.
* **Configuration / Linting:** Fixed the `F824` error in `core/config.py` by removing an unnecessary `global` declaration from `load_system_config_async()`, which was breaking the Python validation step in CI.

---
## [1.22.1] - 2026-04-17

### 🔧 Fixed:
* **Dashboard:** Fixed encrypted raw value being displayed instead of the node name in the modal header (`dashboard.js` — added `decryptData` call for `data.name`).
* **Bot:** Fixed flake8 F823 error in `bot.py` — the throwaway variable `_` in `for _, cfg in configurable` conflicted with the imported translation function `_`. Renamed to `_btn`.

---
## [1.22.0] - 2026-04-16

### 🚀 Added:
* **Charts:** Added `zoom` and `pan` support for interactive chart navigation in the WebUI.
* **Charts:** Prepared backend support for selectable time ranges across all chart types.
* **Statistics:** Implemented backend historical metric collection and rotation logic for future chart periodization.
* **Bot Menu / WebUI:** Category sections are now automatically hidden when all buttons within them are disabled by the user (supported in both the bot and the WebUI settings page).

### ⚙️ Architecture & Refactoring:
* **Core/Web:** Decomposed the monolithic `core/server.py` into a modular routing layer under `core/web/` (`app.py`, `middlewares.py`, `auth.py`, `api_nodes.py`, `api_system.py`, `views.py`, `streaming.py`).
* **Background Tasks:** Extracted `agent_monitor` and `cleanup_monitor` loops into `core/tasks.py`.
* **Technical Debt:** Removed massive code duplication and unresolved git merge artifacts.
* **RBAC:** Created a centralized `core/rbac.py` module with a role model (`ROLE_USER` / `ROLE_ADMIN`). All web modules (`api_nodes.py`, `api_system.py`, `streaming.py`) have been migrated to use it instead of scattered ad-hoc checks.

### 🛡️ Security:
* **Web Terminal:** Fixed SSRF in `handle_terminal_ws` by strictly validating the target IP against registered nodes only.
* **CSRF:** Implemented global `csrf_middleware` protection for all mutating API endpoints.
* **Sessions:** Prevented Stored XSS by sanitizing `User-Agent` headers before storing them in sessions.
* **Cookies:** Hardened session cookies with the `secure=True` flag to reduce MitM risk.
* **Telegram Auth:** Reduced Telegram auth token TTL from 24 hours to 15 minutes to mitigate replay attacks.
* **Logs:** Fixed the Symlink / Arbitrary File Deletion vulnerability in `handle_clear_logs`.
* **Passwords:** Reworked default password validation to use `PasswordHasher`, mitigating timing attacks.
* **Auth:** Fixed fail-open in `core/auth.py` — `is_allowed()` now returns `False` by default instead of `True`; added `btn_*` aliases for all commands to their respective role lists; fixed the `"fall2ban"` → `"fail2ban"` typo in the root-only commands list.

### ⚡ Performance & Infrastructure:
* **SQLite:** Wrapped blocking `bot.db` queries in `asyncio.to_thread` to avoid blocking the Event Loop.
* **Docker:** Secured web server port binding to `127.0.0.1:8080:8080`, preventing direct bypass of WAF and rate limiting. (thanks [@artemkaa_2001](https://github.com/artemkaa2001)).
* **Dependencies:** Pinned strict dependency versions in `requirements.txt`.

### 🔧 Fixed:
* **UI:** Applied miscellaneous visual fixes for `save` badges.
* **Documentation:** Updated project documentation to match the new architecture and the 1.22.0 release.
* **Backups:** Fixed 8 logical bugs in `modules/backups.py`: removed a broken `delete_previous_message` stub; fixed the `IS_SERVER_REBOOT` flag during manual traffic restore; fixed text rendering order (title before explanation) in menus; `backup_interval_reset` now preserves the ON/OFF timer state; fixed incorrect `BACKUP_LAST_INTERVAL` decrement; removed duplicate auth check in `_refresh_timer_settings`.
* **Nodes — duplicate alerts:** Fixed duplicate `alert_agent_down` / `alert_agent_recovered` notifications in `node/node.py`. Added `AGENT_STABLE_SINCE`: a recovery alert is only sent after the agent has been consistently reachable for `AGENT_ALERT_DELAY_SECONDS`; any failure resets the stability window without touching the original `AGENT_DOWN_SINCE`.

---
## [1.21.0] - 2026-04-08

### 🚀 Added:
* **Web Terminal (VNC):** A fully featured, secure web terminal for managing the server directly from your browser (with WebSocket support).
* **Database (bot.db):** Migrated all configuration JSON files into a single secure SQLite database for improved reliability.
* **Encryption:** Terminal settings and system configurations are now securely encrypted using the Fernet (AES) algorithm.
* **PWA:** Added haptic feedback (tactile response) when interacting with WebUI elements.
* **Network Monitoring:** Added network interface speed display for nodes.

### ✨ Improved:
* **Web UI (Mobile):** Completely reworked web terminal adaptability for mobile devices (interactive Termius-style keyboard, `100dvh` handling).
* **Monitoring:** Added real-time server resource consumption statistics directly within the web terminal (CPU, RAM, ROM, Uptime, Ping).
* **Design:** Updated the desktop terminal appearance, removed unnecessary borders, and added a custom context menu with copy/paste support.

### 🔧 Fixed:
* **RAM Stats:** Fixed RAM free and used space calculation logic.
* **General:** Minor fixes and bugfixes.

---
## [1.20.0] - 2026-03-15

### 🚀 Added:
* **WebUI:** Support for enabling and disabling authorization methods (password login or via the official Telegram widget).
* **Core & Deployment:** Agent (client) availability check via the active nodes system — Reverse Heartbeat mechanism. Integrated into the core and installation scripts.
* **Backups:** Full in-bot backup manager for `Traffic / Config / Logs / Nodes` with manual creation, file delivery to chat, restore, and delete actions.
* **Backups:** Bulk “Delete all backups” action with confirmation.
* **Backups:** Dedicated auto-backup timer settings screen: 30s step up to 10 minutes, nonlinear scaling after 10 minutes (`x2` / `/2`), reset button, and `ON/OFF` toggle.
* **Xray:** Support for updating the Xray core for **3X-UI** panel (native installation and Docker container) via the `x-ui update` command. Auto-detection: checks for native installation first, then falls back to Docker.

### ✨ Changed:
* **Bot:** Updated color scheme for inline buttons (confirmation, cancel, and "Back" buttons).
* **Deployment:** Increased flexibility of the installation menu (improved script navigation).
* **Backups:** “How it works” section now dynamically shows the currently selected auto-backup interval.
* **Backups:** Backup interval display is now human-readable (`days / hours / minutes / seconds`).

### 🔧 Fixed:
* **WebUI:** Errors in the design of node status badges (Node badge).
* **WebUI:** Localization (translation) issues in the web interface.
* **Bot:** Completed full localization of all system notifications (alerts).
* **Bot:** Prevented false positive node offline/recovery alerts upon main agent restart by introducing a startup grace period.
* **Bot:** Deduplicated SSH login notifications to prevent spam from redundant log entries (added a 10-second cooldown per IP).
* **Backups:** Auto-backup ON/OFF now preserves and restores the last configured timer value.
* **Backups:** Backup rotation is unified across all categories (keeps latest 5 backups, removes oldest automatically).
* **Nodes:** Fixed false "Node offline" alert triggered during Speedtest execution. Speedtest now runs in a background thread, keeping the heartbeat cycle unblocked. Same applies to the `update` command.
* **Nodes:** Fixed duplicate traffic result messages appearing after stopping the traffic monitor.

---
## [1.19.0] - 2026-02-18

### 🚀 WebUI and Monitoring:

* **Node Monitoring:** Added a full-fledged monitoring page with server cards. Filtering by status (online/offline), viewing brief/detailed information, and managing services on each node is implemented.
* **Ping Check:** A ping indicator (Ping Badge) has been added to the interface (network activity block).
* **Hotkeys:** Added support for hotkeys for easy editing of text fields and working with windows (thanks [@artemkaa_2001](https://github.com/artemkaa2001)).

### ⚙️ System Logic and Network:

* **Smart Speedtest:** The speed testing logic has been completely redesigned. Geolocation separation has been introduced: `iperf3` is used for the RU segment, and `Speedtest by Ookla` is used for other regions.
* **Integrity Check:** Added checkers for `venv` and environment variables (`.env`) to identify missing parameters necessary for the correct operation of the bot.
* **Deploy Scripts:** Scripts `deploy.sh `and `deploy_en.sh ` adapted to the new changes. The bot is installed, updated, and deleted correctly in both Docker and Systemd mode.
* **Code Cleanup:** Outdated and unsupported code has been removed (Legacy code cleanup).

### 🛡️ Security:

* **CodeQL Alerts:** Fixed vulnerabilities and potential errors identified by the CodeQL static analysis system.
* **Hardening:** Security audit criticisms have been fixed to improve the overall security of the project.

### 🔧 Fixed:

* **Issue #21:** Fixed an issue with updating the Xray core in the Marzban panel.
* **Issue #61:** Fixes visual and logical errors in the web interface.
* **Database:** Fixed errors that occurred during database migration and creation of the "null" configuration.
* **General:** Many minor fixes from previous versions and improved user experience (UX).

### ✨ UI/UX improvements:

* **Notifications:** We duplicated the notification center. It is now available in both the WebUI and the bot. The configuration is saved and synchronized on the fly between the bot and the WebUI.
* **Intervals:** Added new interval variables for ping checking and service manager. The configuration is fully synchronized with the bot. Web-First practice.


---
## [1.18.1] - 2026-02-03

### 🔧 Fixed:

 **Minor Fixes:** Various small bug fixes and stability improvements.

---
## [1.18.0] - 2026-01-27

### 🚀 Service Manager:

* **SSE for Services:** Implemented Server-Sent Events stream for `/api/services` with automatic updates every 5 seconds.
* **End-to-End Encryption:** Service data is encrypted on the backend (AES-256-CBC + Base64) and decrypted on the frontend.
* **Persistent Configuration:** Service Manager settings are saved to encrypted file `/opt/tg-bot/config/services.json` (Fernet encryption).
* **Smart Reload:** The service refresh button restarts the SSE connection instead of creating new polling requests.
* **Detailed Information:** Service info modal styled to match the hint system design.
* **UI/UX:** Added colored user role badges: Owner (red), Admins (green), Users (orange/amber).

### 🛡️ Security & Audit:

* **Comprehensive Protection:** Implemented WAF, Rate Limiting, and Brute-force protection for Web Panel and API.
* **Audit System:** Added detailed security event logging to `logs/audit/audit.log`.
* **Privacy:** Implemented automatic masking of sensitive data (IPs, tokens, passwords) in logs.
* **Vulnerability Fixes:**
    * Patched 6+ Shell Injection vulnerabilities (replaced unsafe `os.system` calls).
    * Enforced stronger password requirements (min 8 chars, NIST compliant).
    * Added DoS protection against memory leaks in token management.

### ⚙️ Optimization & Refactoring:

* **Project Structure:** Audit module merged into `core/utils.py`, removed redundant `core/audit.py`.
* **Code Localization:** All source code comments translated to English (International Standard).
* **Fixes:** Optimized secure Docker command execution in `watchdog` and `manage.py`.

### 🔧 Internal Improvements:

* **Utilities Module:** Added `load_services_config()` and `save_services_config()` functions for encrypted configuration management.
* **Data Migration:** `services.json` file added to the automatic migration list (`migrate.py`).
* **Startup Loading:** Service configuration is automatically loaded on bot startup.

---
## [1.17.0] - 2026-01-27

### 🚀 WebUI & PWA:

* **PWA Scroll Fix:** Fixed an issue with "uncontrolled" inertial scrolling and scroll jumps after page reload or PWA restart.
* **Lazy Load Logic:** Fixed the "lazy loading" behavior — content (lists, logs) now loads smoothly and correctly while scrolling.
* **Notification Rotation:** Added visual indication of the event source. New **AGENT** and **NODE** badges (Dark Mode supported) allow you to instantly distinguish between alerts from the main server and remote nodes.
* **Rendering Optimization:** Improved web app performance on mobile devices.

### ⚙️ Core & Optimization:

* **Memory Efficiency:** Deep resource consumption optimization. Implemented ring buffers (`deque`) and regular garbage collection tasks, significantly reducing RAM usage during long-term bot operation.
* **Flexible Notifications:** The alerts section has been completely redesigned. Settings are now split into Global (for the Agent) and Individual (for each Node), with switch synchronization added.
* **Fail2Ban Anti-Flood:** Fixed a bug that caused mass sending of old ban notifications (`Restore Ban`) immediately after a server reboot.

### 🖥 Node Agent (Client):

* **Full Localization (i18n):** Responses from remote nodes are now fully translated and delivered in the language selected by the user in the bot settings.
* **SSH Monitoring:** Added support for tracking SSH logins on remote nodes with detailed notifications (IP, Country Flag, Auth Method).

### ✨ Misc:

* **UI/UX:** Updated the icon in the node details modal window.
* **Visuals:** Minor layout fixes and improved text readability in Dark Mode.

---
## [1.16.2] - 2026-01-24

### 🚀 PWA & Mobile Adaptation:

* **Progressive Web App (PWA):** The Web Panel now fully supports installation as an app on Android and iOS. Added `site.webmanifest` for proper Home Screen appearance.
* **Adaptive iOS Design:** Introduced support for `viewport-fit=cover` and safe area CSS variables (`safe-area-inset`). The UI now correctly respects the "notch" and system home indicator on iPhones.
* **Dynamic Status Bar:** The system bar color now automatically syncs with the current theme (Light/Dark) for a native app experience.

### ✨ SEO & Personalization (WebUI):

* **Metadata Builder:** Added a UI for configuring SEO tags (Title, Description, Keywords) without editing source code.
* **Favicon Manager:** Implemented a flexible system for changing the panel logo:
* **Smart Upload:** Upload files from your device or paste images from the clipboard (Ctrl+V).
* **Auto-Optimization:** Client-side automatic resizing and compression to 512x512px to prevent upload errors and save bandwidth.

### 🛡️ Security & Fixes:

* **Client-Side Security:** Implemented browser-side validation and processing of media files to reduce server load and protect against buffer overflows.
* **CI/CD Hardening:** Updated CodeQL and Trivy security configurations, resolved potential dependency vulnerabilities.
* **Visual Fixes:** Corrected padding in modals and navigation for mobile devices, fixed artifacts in Dark Mode.

---
## [1.16.1] - 2026-01-23

### 🛡️ Security:

* **CodeQL Alerts:** Fixed security vulnerabilities and potential code issues identified by CodeQL static analysis.
* **Security Optimization:** Addressed critical alerts to improve the overall security posture of the project.

---
## [1.16.0] - 2026-01-22

### 🚀 Node Management (Multi-Interface):

* **Node Renaming:** You can now change a server's name either through the web interface or directly using Telegram bot commands.
* **SSE (Real-time):** The web interface has fully transitioned to **Server-Sent Events** technology. Server statuses, charts, and logs now update instantly without delays.
* **Interactive Logs:** Real-time log streaming with smart auto-scroll and visual loading indicators (spinners).

### 📦 Backup & Traffic Module:

* **Traffic Data Protection:** Statistics are no longer lost during **server shutdowns** or **internet connection outages**. Data is saved automatically and restored as soon as the server is back online.
* **New Backup Module:** A dedicated module (`backups.py`) allows you to manage traffic backups (manual creation and deletion) directly through the bot.
* **Automatic Saving:** The system takes a "snapshot" of traffic data every 5 minutes.
* **Smart Reboot Recognition:** The bot automatically detects whether it was a simple script restart or a full server reboot (via `boot_time`), ensuring continuous and accurate traffic calculation.
* **State Synchronization:** Full real-time synchronization of backup states between the backend and the web interface.

### 🛡️ Security & Monitoring:

* **SSH Monitoring:** Added recognition of **SSH key** logins (in addition to password logins) with instant notifications to the administrator.
* **Config Encryption:** Sensitive data on disk is now protected with **Fernet encryption** (AES), and passwords use the modern **Argon2** algorithm.
* **Web Data Obfuscation:** IP addresses and session tokens are transmitted to the browser in an encrypted format to prevent interception.

### 👷 System & Deployment (deploy.sh):

* **Environment Isolation:** Python and Docker updates to the latest versions now occur strictly within the isolated bot environment (`venv`), keeping the host system clean.
* **Accelerated Updates:** Implemented SHA-256 hash checks—the script skips dependency and database migration steps if no changes are detected.
* **CLI Utility `tgcp-bot`:** A system-wide command is automatically created for managing the bot and its database directly from the terminal.
* **Watchdog Refactoring:** The "observer" system has been completely redesigned to eliminate freezes and improve overall stability.

### ✨ UI/UX & Performance:

* **Visual Feedback:** Added clear indicators for connection quality and current server states (Online, Offline, or Restarting).
* **Blur Effects:** Private content in the web interface is now hidden from users without appropriate access rights.
* **Performance:** Significantly reduced network and CPU load by eliminating constant API polling in favor of SSE.
* **Code Cleanup:** Performed global project refactoring, formatting, and architectural improvements.

---
## [1.15.2] - 2026-01-10

### 🚀 Added:

* **CLI:** Integrated Command Line Interface (CLI) for convenient interaction and bot management via console.

### 🛡️ Core & Security:

* **Core:** Added support for migrations and encryption; optimized request streams.
* **Security:** Enhanced internal security measures.

### 🪵 Logging:

* **Privacy:** Automatic redaction of sensitive data in release logs.
* **Modes:** Introduced "Debug" and "Release" logging modes.

### 🚀 Deploy:

* **Automation:** Automated execution of migrations during updates.

### 🧹 Project:

* **Refactoring:** Source code has been completely redesigned and structured to improve readability and maintainability.
* **Cleanup:** Global code formatting and removal of redundant comments.

---
## [1.15.1] - 2026-01-07

### ✨ Improved (WebUI):

* **Jinja2 Migration:** Migrated to the **Jinja2** template engine. This improves page rendering performance and simplifies future interface development.
* **Code Cleanup:** Performed deep cleanup and optimization of the web agent code.

### 🛡️ Security:

* **Code Review Patch:** Implemented security fixes and code improvements based on internal audit (Code Review) results.

### 👷 CI/CD:

* **Workflows:** Updated branch checking logic in GitHub Actions for more accurate CI/CD pipeline operation.

### 🔧 Fixed:

* **Pop-ups:** Fixed display and behavior of pop-up windows in the web interface.
---

## [1.15.0] - 2026-01-05

### 🚀 Added (WebUI Features):

* **Node Search:** Implemented a search function to quickly filter servers in the node list.
* **Global Session View:** The Main Administrator can now view active sessions of all bot users in the "Active Sessions" widget.
* **Smooth Animations:** Added smooth transitions and animations for modal windows.

### ✨ Improved (UX/UI):

* **Mobile Adaptation:**
* Visual corrections for modal windows to ensure proper centering.
* Improved handling of layout shifts when the on-screen keyboard is active on mobile devices.
* Enhanced general page adaptability for various screen sizes.

* **Detail Level:** Increased the detail of displayed content and information across the dashboard.
* **Auth & Reset Pages:** Refactored the Authorization and Password Reset pages for a better user experience.
* **Visual Polish:** Numerous visual changes to improve the intuitive interface and overall user experience.

### 🛡️ Security:

* **Critical Security Fix:** Addressed a critical vulnerability to ensure system safety.
* **Auth Logic:** Corrected the behavior of credential requests when the bot is restarting or updating.

### 🔧 Fixed:

* **Console Spam:** Fixed a bug causing constant "access denied" errors in the browser console.
* **Minor Fixes:** Various small bug fixes and stability improvements.

---

## [1.14.0] - 2026-01-02

## 🔄 New update system (Smart Update)

The update module (`modules/update.py `) has been completely rewritten.

* **Separation of updates:** Previously, the upgrade command just ran the `apt upgrade'. Now the bot offers a choice:
* **Update the bot:** Downloads fresh code from Git, updates dependencies (`pip`), and restarts the service (Systemd or Docker).
* **Update the system:** Performs the standard update of Linux packages ('apt update && apt upgrade`).

* **Self-Healing:** The bot has learned how to restart its process after updating. For Docker, a container restart mechanism is implemented via `docker restart` (using the container name from the environment variables).
* **Background check:** Added the `auto_update_checker` task, which checks for a new version on GitHub every 6 hours and sends a notification to the administrator with a Changelog.

### 🌐 Web Interface Improvements (WebUI)

Into the core of the web server (`core/server.py `) added a number of new APIs and functions:

* **Sessions Manager:**
* Added API `api_get_sessions' to view all active logins (IP, browser, login time).
* Implemented the possibility of **forced termination of sessions** (the "Log out on all devices" button or revocation of a specific session) via `api_revoke_session'.

* **Notification Center:**
* The web dashboard now has a notification bell (API `api_get_notifications`), which stores the history of important events (inputs, errors), and not only sends them to Telegram.

* **Web update:**
* A tab has been added to the WebUI settings to check and run bot updates directly from the browser (`api_check_update`, `api_run_update').

### 🛡️ Security

* **Password protection (Brute-Force Protection):**
* Implemented `check_rate_limit` in 'core/server.py `. If there are 5 unsuccessful login attempts from one IP, this IP is blocked for 5 minutes.

* **Restoring access (Magic Link):**
* If you forgot the password from the web panel, you can now request the **Magic Link** (temporary login link) via the Telegram bot and reset the password ('handle_reset_request`).

### 📜 Changes in `deploy.sh `:

* **Configuration caching:** Added the `load_cached_env` function, which automatically downloads settings (Token, Admin ID, Port) from an existing `.env` file or its backup (`/tmp/tgbot_env.bak`).
* **Simplify reinstallation:** The installation logic (`install_systemd_logic', `install_docker_logic`, `install_node_logic`) has been updated to use the downloaded data. Now the script skips the steps of entering tokens and settings, if they were entered earlier.
* **Intellectual issues:** The 'msg_question` function now checks for the value of a variable before requesting input. If the value is loaded from the cache, the question is not asked to the user.

---
## [1.13.2] - 2025-12-09

### 🚀 Low-End Server Optimization
*Refactored code for stable operation on servers with limited resources (specifically < 1GB RAM).*

* **Log Reader:** Rewrote the log reading mechanism in `core/server.py`. Instead of loading the entire file into memory, it now uses `collections.deque` to stream only the last 300 lines. This prevents RAM spikes (OOM Kills) with large log files.
* **Database (Nodes DB):** Optimized the node list query (`get_all_nodes`). The heavy metric `history` data is now loaded only when viewing a specific node details, rather than for the entire list at once.
* **Memory Cleanup:** Removed the obsolete `buttons_map` mechanism in `bot.py` and `keyboards.py`, which duplicated button objects in memory but was no longer used.
* **Server List Caching:** Optimized the loading of the large JSON server list in `speedtest.py` (switched to streamed processing).

### 🧹 Cleanup & Misc
* **Dependencies:** Removed the `Pillow` library from `requirements.txt`. QR code generation has been switched to native `qrcode` methods to reduce heavy dependencies.
* **Legacy Code:** Removed unused imports and "dead" code remaining from older menu versions.

---

## [1.13.0] - 2025-12-07

### 🚀 Added:

* **Categorized Menu (New UX):**
    * Complete redesign of the Telegram bot navigation. Instead of a long list of commands, a structured menu with 5 categories has been introduced: **📊 Monitoring**, **⚙️ Management**, **🛡️ Security**, **🛠️ Tools**, and **🔧 Settings**.
    * This makes the interface cleaner and simplifies access to functions.

* **Keyboard Builder:**
    * Implemented a **module visibility management system**. Administrators can now enable or disable the display of any buttons in the bot menu at their discretion.
    * Configuration is available in two ways:
        1.  **Via Web Panel:** New "Bot Keyboard" section in Settings with toggles and bulk actions.
        2.  **Via Bot:** Interactive configuration menu (Settings -> 🎛 Configure Buttons).

### ✨ Improved:

* **Web Interface (Settings):**
    * The settings page design has been updated to support the keyboard configurator. Added save animations and loading states.
* **Bot Navigation:**
    * Improved logic for "Back" buttons: they now return the user to the corresponding subcategory instead of the main menu.
---

## [1.12.4] - 2025-12-06

### 🚑 Hotfixes:

* **Docker Compatibility (ProcFS):**
    * Fixed `500 Internal Server Error` and `OCI runtime create failed` on newer Docker/Linux kernel versions caused by restricted mounting over the `/proc` system directory (masked paths).
    * Updated `docker-compose.yml` to use safe mount paths: host metrics are now mounted to `/proc_host` (e.g., `/proc/uptime` -> `/proc_host/uptime`).
    * Updated the bot core (`bot.py`) and utilities (`core/utils.py`) to read system data (CPU, RAM, Uptime) from the new `/proc_host` directory when running inside a container.

### 🚀 Added:

* **Automatic HTTPS Configuration:**
    * Added an **SSL** setup wizard to the installation scripts (`deploy.sh` and `deploy_en.sh`).
    * You can now automatically deploy **Nginx** as a reverse proxy and obtain a free **Let's Encrypt** certificate (Certbot) for secure Web Panel access during installation.

### ✨ Improved:

* **Deployment Scripts:**
    * Updated `docker-compose.yml` generation in `deploy.sh` to implement safe mount paths.
    * Added `psmisc` utility installation (provides `fuser`/`lsof` commands) for more reliable port usage checks before SSL setup.
* **Telegram Authorization Integration:**
	* The authorization page now has three authorization forms: HTTP (unsecured connection) - authorization via Magic Link, HTTPS - the official Telegram authorization widget, and http/https - authorization via ID and password**.
---

## [1.12.3] - 2025-11-25

### ✨ Web Interface Improvements (UX):

* **Hints System:**
    * Added interactive icons with tooltips for all input fields on the **Settings** page (CPU/RAM/Disk Thresholds, Traffic Intervals, and Timeouts).
    * Added pop-up tooltips on the **Dashboard** when clicking on resource and traffic metrics, explaining the indicators.
* **Enhanced Validation:**
    * Added dynamic name validation (minimum 2 characters) in the Node creation form (`settings.js`) with visual blocking of the create button.
* **Interface:** Added new loading and transition animations on the login and settings pages.

### 🪵 Logging and File System:

* **Node Log Isolation:** Added a separate directory `logs/node/` for storing client-side (agent) logs.
* **Extended Log Clearing:**
    * The API (`core/server.py`) now supports granular log clearing. You can clear bot logs, watchdog logs, or node logs separately (supported via the `type` parameter in the request).
    * Updated the log clearing button in the Web-UI with improved process indication.

### 🛡️ Security:

* **Rate Limiter (Web-Login):**
    * Implemented protection against Brute-Force attacks on the login form in `core/server.py`. The IP address is blocked for 5 minutes after 5 failed password attempts.
* **System Modals:** Implemented a new system of secure modal windows (`showModalConfirm`, `showModalPrompt`) in `common.js` for confirming critical actions, replacing standard browser `alert/confirm`.

### 🔧 Fixes and Optimization:

* **Settings Validation:** Added checks for minimum and maximum values for traffic update intervals (5-100 sec) and node timeout.
* **i18n:** Added missing translation keys for new tooltips and log clearing confirmation modals.

---
## [1.12.2] - 2025-11-23

### ✨ Core & UX Improvements:

* **Web Interface (UX):** Added comprehensive, stylized tooltips (hints) to all input fields (Thresholds, Intervals) on the Settings page and all resource metrics (CPU, RAM, Traffic) on the Dashboard for enhanced usability.
* **Speedtest Prioritization:** Implemented advanced server selection logic to prioritize geographical proximity over raw ping: **Continent** > **Country** > **Domain Name** > **Minimum Ping**. This significantly improves regional test accuracy.
* **Speedtest Stability:** Hardened iperf3 test logic to be more resilient against common errors ("server is busy," "connection refused," JSON parsing failures). This improves the success rate of test attempts.

### 🖥 Node Agent (Client)

* **Full Speedtest Implementation:** The Node Agent (`node/node.py`) now executes and fully parses results from dual **iperf3** tests (Download/Upload) instead of using a placeholder ping.
* **Traffic Monitoring:** Fixed live traffic display (`btn_traffic`) to correctly calculate and report instantaneous network **speed (Mbit/s)** alongside total traffic volume (GB/TB).
* **Enhanced Selftest (`btn_selftest`):** Improved the node information report to include:
    * Formatted Uptime, Kernel/OS version, and external IP.
    * Reliable Internet Connectivity check using an **HTTP HEAD request** (`curl -I`) instead of relying solely on ICMP ping.
* **Uptime Display Fix:** Corrected the display of Node Uptime in the Telegram management menu to show the properly formatted `Xd Yh Zm` string (instead of raw seconds).

### 🔧 Fixes:

* **SSH Log Date:** Fixed a regression in the `selftest` module where the date and time were missing from the "Last SSH Login" entry.

---

## [1.12.1] - 2025-11-23

### 🚑 Hotfixes:

* **Node Agent (`node/node.py`):**
    * Fixed a critical bug where the agent file was overwritten with server module code. This caused a `ModuleNotFoundError: No module named 'aiogram'` error when starting on remote nodes.
    * Restored the correct lightweight agent code using only `requests` and `psutil`.

* **Variable Name Conflict (i18n):**
    * Resolved `TypeError: 'bytes' object is not callable` and `UnboundLocalError` errors.
    * In modules `selftest`, `fail2ban`, `sshlog`, and `xray`, the `_` variable (translation function) was accidentally overwritten by the `stderr` output of system commands. Variables have been renamed, and conflicts resolved.

* **Freeze on Restart (Watchdog/Systemd):**
    * Fixed an issue where the `tg-bot` service did not stop correctly and was killed by the system due to timeout (`SIGKILL`).
    * Added forced termination of the process group (`tail -f`) in the `notifications.py` module when stopping the bot.
    * Added proper handling of `asyncio.CancelledError` in `core/server.py` (Web Agent), allowing background tasks to terminate gracefully.

### 🔧 Misc:

* Added missing imports (`requests`, `signal`) in `core/server.py` and `modules/notifications.py`.
* Improved stability of background monitors.
---

## [1.12.0] - 2025-11-23

### ⚡️ Architecture & Performance:

* **SQLite Migration:**
    * Completely abandoned JSON files (`nodes.json`) for data storage. Implemented **SQLite** database (via `aiosqlite`) for reliable storage of nodes, tasks, and metric history.
    * Implemented **seamless migration**: upon the first launch, the bot will automatically transfer all existing nodes from JSON to the database.
* **Async Core (AsyncIO):**
    * Fully replaced the blocking `requests` library with asynchronous `aiohttp` throughout the project (`core/utils.py`, `speedtest`, `server`).
    * Network delays (e.g., when fetching country flags or IPs) no longer block the bot and interface operations.

### 🛡️ Security:

* **Shell Injection Protection:**
    * Implemented mandatory command argument escaping using `shlex.quote()` in `xray`, `speedtest`, and `nodes` modules. This eliminates the risk of arbitrary command execution via manipulation of container names or addresses.

### 🔧 Fixed & Updated:

* **Dependencies:** Added `aiosqlite` and `aiohttp` to `requirements.txt`.
* **Speedtest:** The module has been rewritten to use `aiohttp` and secure subprocess calls.
* **Web Server:** Updated application initialization to work with the asynchronous DB.
---

## [1.11.1] - 2025-11-22

### 🛡️ Security:

* **Session Vulnerability Fix:**
    * Completely removed user data storage in cookies. Implemented **server-side sessions** using cryptographically secure random tokens.
    * Set `HttpOnly=True` and `SameSite=Lax` flags for the session cookie to protect against interception (XSS) and request forgery (CSRF).
* **XSS Protection (Web-UI):**
    * Implemented mandatory HTML character escaping in the dashboard (`dashboard.js`) for node names, IP addresses, and tokens to prevent malicious JS code execution.
* **Brute-Force Protection:**
    * Added a **Rate Limiter** for the Web Panel login form. Limit: 5 failed attempts per 5 minutes from a single IP.
* **CI/CD Fixes (Bandit):**
    * Resolved security errors `B602` (subprocess with shell=True) in `node`, `xray`, and `optimize` modules by explicitly marking safe calls.

### 🔧 Fixed:

* Restored the GitHub Actions (Security Scan) pipeline, which was previously blocked due to Bandit false positives.
---

## [1.11.0] - 2025-11-22

### 🚀 Added:

* **Node Management (Multi-server):** Implemented "Agent-Server" architecture. The main bot can now manage multiple remote servers (nodes) via a single interface.
    * New module **"🖥 Nodes"** (`btn_nodes`) to view the list of connected servers, their status, and execute commands.
    * Remote command support: `Traffic`, `Top`, `Speedtest`, `Uptime`, `Reboot`.
* **Agent (`tg-node`):** Lightweight client script (`node/node.py`) for installation on subordinate servers. Runs as a systemd service and sends statistics to the main bot.
* **Built-in Web Server:** Integrated an asynchronous `aiohttp` server (port 8080) into the bot core to receive heartbeats from nodes and serve the Web-UI.
* **Web Interface:** Accessing the bot's IP in a browser now displays a stylish HTML Status Page showing agent status and the active node count.
* **`deploy.sh` Update:** Added menu option **"8) Install NODE (Client)"** for quick setup of remote servers with automatic service generation.

### ✨ Improved:

* **API Stability (Throttling):** Implemented a "smart" message editing throttling mechanism in `traffic` and `speedtest` modules. This prevents `TelegramRetryAfter` (Flood Wait) errors during frequent status updates.
* **Notification System:** Added a new alert type — **"Node Downtime"**. The bot will notify the admin if a remote server stops sending heartbeats (20-second timeout) and when connectivity is restored.
* **Database:** Added `core/nodes_db.py` module for storing node configuration and state in JSON format.

### 🔧 Fixed:

* **Dependencies:** Added `aiohttp` library to `requirements.txt`, required for the aiohttp-based API.
* **Logging:** Optimized log structure for Node client mode.

---
## [1.10.14] - 2025-11-03

### 🚀 Added:

* **Full Docker Support:** Added the ability to install and run the bot in Docker containers (`root` and `secure` modes).
* **Docker Deployment Scripts:** `deploy.sh` and `deploy_en.sh` have been completely refactored to support selection between `Systemd (Classic)` and `Docker (Isolated)` installations.
* **Docker Dependency:** The `docker` Python library has been added to `requirements.txt` for the watchdog to interact with the Docker API.
* **Docker Configuration:** New environment variables (`DEPLOY_MODE`, `TG_BOT_NAME`, `TG_BOT_CONTAINER_NAME`) added to `.env.example` for Docker deployment.
* **`get_host_path` Utility:** Added a function to `core/utils.py` to correctly resolve paths to host system files (e.g., `/proc/`, `/var/log/`) when running in `docker-root` mode.

### ✨ Improved:

* **Watchdog (`watchdog.py`):** Completely rewritten to support `DEPLOY_MODE`. It can now monitor the status of both `systemd` services and Docker containers using the Docker SDK.
* **Module Docker Compatibility:** Modules `selftest`, `uptime`, `fail2ban`, `logs`, `notifications`, and `sshlog` updated to use `get_host_path()` for host file access, ensuring functionality in `docker-root` mode.
* **Server Management from Docker:**
    * The `reboot.py` module now correctly executes a host reboot (`chroot /host /sbin/reboot`) from `docker-root` mode.
    * The `restart.py` module now executes `docker restart <container_name>` if the bot is running in Docker.
* **Docker Install Reliability:** Applied a `cgroups` fix (creating `daemon.json`) in `deploy.sh` for stable Docker startup on modern OSes (e.g., Debian 12) and improved `docker-compose` installation logic.
* **Deployment Scripts (`deploy.sh`, `deploy_en.sh`):** Functions `update_bot`, `uninstall_bot`, and `check_integrity` now correctly detect and manage both Systemd and Docker installations.

### 🔧 Fixed:

* **Authentication (`core/auth.py`):** Fixed a critical bug in `load_users` and `is_allowed` where admin rights were checked using the localized string ("Админы") from the `main` branch instead of the "admins" key.
* **Permissions (`core/auth.py`):** Clarified the logic for `root_only_commands` to always require administrator privileges (`is_admin_group`) in addition to `INSTALL_MODE="root"`.
* **Security (`modules/logs.py`):** Fixed an XSS (HTML-injection) vulnerability in the "Recent Events" module by adding `escape_html` to the `journalctl` output (escaping was missing in `main`).

---

## [1.10.13] - 2025-10-26

### ✨ Improved:

* **Speedtest Localization:**
    * Results now display the country flag and city (instead of `Location`).
    * The `Server` field has been renamed to `Provider` for clarity.
* **Speedtest Server Lists:**
    * When the VPS geolocation is determined as Russia (`RU`), the bot will now attempt to use a list of Russian iperf3 servers from [GitHub](https://github.com/itdoginfo/russian-iperf3-servers) (in YAML format).
    * Added YAML file parsing for the Russian server list.
    * Added error handling for YAML list download/parsing with a fallback to the main JSON list.
    * The `deploy.sh`/`deploy_en.sh` scripts now install the `python3-yaml` system dependency.
* **Spam Protection:** Added a middleware handler (`core/middlewares.py`) that prevents overly frequent button presses (5-second cooldown).
* **Error Handling:** Improved exception handling in the `get_country_flag` function (`core/utils.py`) for more accurate detection and logging of network/API errors.
* **Logging:** Enhanced logging of unexpected errors using `logging.exception` to automatically include stack traces.
* **i18n Structure:** Keys within the translation dictionaries (`core/i18n.py`) have been sorted alphabetically for easier navigation.

### 🔧 Fixed:

* **Dependencies:** `PyYAML` added to `requirements.txt`. `python3-yaml` added to `deploy.sh`/`deploy_en.sh`.
* **Formatting:** Minor fixes to formatting and imports.

### 📝 Documentation:

* **Adding a Module:** Added a section with instructions on how to create and integrate custom modules in `../README.md` and `README.en.md`.
* Updated version and build numbers.

---
<details>
<summary><h2>🧩 How to Add a Custom Module (Template):</h2></summary>

1.  **Create file:** `modules/my_module.py`
2.  **Write code:**
```
    # /opt/tg-bot/modules/my_module.py
    from aiogram import Dispatcher, types
    from aiogram.types import KeyboardButton
    from core.i18n import _, I18nFilter, get_user_lang
    from core import config
    from core.auth import is_allowed
    from core.messaging import delete_previous_message

    # 1. Unique key for the button in i18n
    BUTTON_KEY = "btn_my_command"

    # 2. Function to get the button
    def get_button() -> KeyboardButton:
        return KeyboardButton(text=_(BUTTON_KEY, config.DEFAULT_LANGUAGE))

    # 3. Function to register handlers
    def register_handlers(dp: Dispatcher):
        # Register handler for the button text (language aware)
        dp.message(I18nFilter(BUTTON_KEY))(my_command_handler)
        # Add other handlers (callback, state...) if needed

    # 4. Main command handler
    async def my_command_handler(message: types.Message):
        user_id = message.from_user.id
        chat_id = message.chat.id
        lang = get_user_lang(user_id)
        command_name_for_auth = "my_command" # Name for permission check

        # Check permissions
        if not is_allowed(user_id, command_name_for_auth):
            # await send_access_denied_message(message.bot, user_id, chat_id, command_name_for_auth)
            await message.reply(_("access_denied_generic", lang)) # Simple message
            return

        # Delete previous message from this command (if any)
        await delete_previous_message(user_id, command_name_for_auth, chat_id, message.bot)

        # --- Your logic here ---
        response_text = _("my_module_response", lang, data="some data")
        # ---

        # Send the response
        sent_message = await message.answer(response_text)
        # Optional: save message ID for future deletion
        # core.shared_state.LAST_MESSAGE_IDS.setdefault(user_id, {})[command_name_for_auth] = sent_message.message_id

    # Optional: background tasks
    # def start_background_tasks(bot: Bot) -> list[asyncio.Task]:
    #     task = asyncio.create_task(my_background_job(bot))
    #     return [task]
    # async def my_background_job(bot: Bot):
    #     while True: ... await asyncio.sleep(interval)
```
3.  **Add translations:** In `core/i18n.py`, add `"btn_my_command": "My Command"` to `'en'` and `"btn_my_command": "Моя Команда"` to `'ru'`, as well as `"my_module_response": "Result: {data}"`, etc. Remember to run `sort_strings()` in `i18n.py` or sort manually.
4.  **Register module:** In `bot.py`, add `from modules import my_module` and `register_module(my_module)`.
5.  **Restart bot:** `sudo systemctl restart tg-bot`.
</details>

---

<p align="center">
  <i>Version 1.10.13 (Build 40) — Speedtest improvements (YAML, RU servers, localization), spam protection, code cleanup, and documentation updates.</i>
</p>

---

## [1.10.12] - 2025-10-22

### What's new?

#### 🚀 Added:

* **Multilingual Support (i18n):**
    * Added full support for **Russian and English languages** for all bot messages, buttons, menus, errors, and notifications.
    * Introduced a new `core/i18n.py` module to manage translations, including the `STRINGS` dictionary, functions for loading/saving settings (`load_user_settings`, `save_user_settings`), determining (`get_user_lang`) and setting (`set_user_lang`) user language, and the main translation function `get_text` (alias `_`).
    * Users can now select their language via the new "🇷🇺 Язык" / "🇬🇧 Language" button in the main menu, with settings saved in `config/user_settings.json`.
    * Added `I18nFilter` for Aiogram, allowing handlers to react to text commands regardless of language.
    * Added an inline keyboard for language selection (`get_language_keyboard`).
* **Documentation:** Added English versions `README.en.md` and `CHANGELOG.en.md` with switching links.
* **Deployment Script:** Added an English version of the deployment script `deploy_en.sh`.
* **Dependencies:** `iperf3` is now added as a dependency installed via `deploy.sh` / `deploy_en.sh`.

#### ✨ Improved:

* **Code Structure:** All user-facing strings have been externalized from module and core code into `core/i18n.py`.
* **`speedtest` Module:**
    * Completely rewritten to use `iperf3` instead of `speedtest-cli`.
    * Implemented finding the closest `iperf3` server by ping, prioritizing based on VPS country/continent.
    * Added message editing to display test status updates (locating, pinging, downloading, uploading).
    * Implemented multiple connection attempts to different servers in case of errors.
* **`traffic` Module:**
    * Added an inline "⏹ Stop" button to the traffic monitoring message.
    * Pressing the main button again no longer stops monitoring; the inline button must be used.
* **Watchdog (`watchdog.py`):**
    * All error and status messages now use the i18n system (in the default language).
    * Improved handling of network errors (`requests.exceptions.RequestException`) and JSON decoding errors when sending/editing Telegram messages.
    * Improved logic for detecting `inactive`/`failed` status from `systemctl` errors.
    * Added distinct statuses/messages for planned restarts of the bot and the watchdog itself.
* **Logging:**
    * Implemented daily log rotation for `bot.py` and `watchdog.py` logs.
    * Bot and watchdog logs are now saved in separate subdirectories (`logs/bot/`, `logs/watchdog/`).
* **`users` Module:** When deleting a user, their language and notification settings are now also removed.
* **`xray` Module:** Adjusted Xray update commands for Amnezia (added `wget`/`unzip` installation) and Marzban (added check for `.env` file existence).
* **Utilities (`core/utils.py`):** `format_traffic` and `format_uptime` functions now support i18n for units (B, KB, y, d, etc.).
* **Keyboards (`core/keyboards.py`):** All button texts are now translated into the user's language.

#### 🔧 Fixed:

* **i18n:**
    * Fixed handling of non-integer `user_id` when setting language.
    * Added error handling for string formatting and checks for translation key existence in `get_text`.
* **`users` Module:** Fixed the use of string keys (`admins`/`users`) instead of localized names in `callback_data` when changing groups.
* **Circular Imports:** Resolved potential circular import issues between `core/shared_state.py` and `core/i18n.py`.
* **Imports:** Corrected relative imports (`from . import ...`) within the core package for proper functionality.
* **`selftest` Module:** Moved the import of `_` inside the handler function to avoid potential i18n initialization issues.

---

<p align="center">
  <i>Version 1.10.12 (Build 38) — Added full support for Russian and English languages (i18n), rewrote Speedtest module using iperf3.</i>
</p>

---

## [1.10.11] - 2025-10-21

### What's new?

#### 🚀 Added:
* **"⚡️ Optimize" Button:** Added a new module (`optimize.py`) to execute a set of system cleanup and optimization commands (root admins only).
* **Log Check by Watchdog:** `watchdog.py` now checks `bot.log` for errors (`ERROR`/`CRITICAL`) after the bot service starts.
* **Update Notifications:**
    * `watchdog.py` now periodically checks GitHub Releases and notifies about new versions.
    * `bot.py` now checks for updates on startup and notifies the administrator.
* **Version Display in `deploy.sh`:** The installation/update script now shows the locally installed and latest available versions from GitHub.
* **Bot Name in Watchdog:** `watchdog.py` now uses the bot name from the `TG_BOT_NAME` variable (if set in `.env`) in its notifications.

#### ✨ Improved:
* **Watchdog Status Logic:** Improved tracking and display of bot service statuses ("Unavailable" 🔴 -> "Starting" 🟡 -> "Active" 🟢 / "Active with errors" 🟠).
* **Log Monitoring:** Reworked the `reliable_tail_log_monitor` function in `modules/notifications.py` for greater stability and elimination of `asyncio` errors.
* **`deploy.sh` Script:**
    * Improved detection of the target branch when run with an argument or via `bash <(wget ...)`.
    * Added clearer information about branches and versions in the menu.
* Minor changes in code formatting and message texts.

#### 🔧 Fixed:
* **`AssertionError: feed_data after feed_eof` Error:** Resolved an `asyncio` race condition error when reading logs (`tail -f`) in `modules/notifications.py`.
* **`NameError: name 're' is not defined` Error:** Added the missing `import re` in the `modules/optimize.py` module.
* **`unexpected EOF while looking for matching }'` Error:** Fixed bash syntax (missing parenthesis) in the `run_with_spinner` function in `deploy.sh`.
* **User Saving Error:** Corrected the user loading logic in `core/auth.py` so that added users are correctly saved to `users.json`.
* **New User Name Display:** New users are now immediately displayed with the name obtained from the Telegram API, rather than the temporary "New\_ID".

---

<p align="center">
  <i>Version 1.10.11 (Build 37) — Added optimization feature, improved Watchdog, fixed monitoring and user saving errors.</i>
</p>

---

## [1.10.10] - 2025-10-20

### 💥 Breaking Changes

-   **Complete Modularization:** The bot's code (`bot.py`) has been completely reorganized. Logic is divided into the core (`core/`) and function modules (`modules/`). The old structure is no longer supported.
-   **Reworked `deploy.sh`:** The installation/update script (`deploy.sh`) now uses `git clone` / `git reset` for file management and includes an installation integrity check. The old installation method via `curl` has been removed. **A clean (re)installation using the new `deploy.sh` is required.**

### 🚀 Added

-   **Integrity Check in `deploy.sh`:** The `deploy.sh` script now automatically checks for the presence of all necessary files (`core/`, `modules/`, `.git`, `venv/`, `.env`, `systemd` services) before displaying the menu.
-   **"Smart" Routing in `deploy.sh`:** Depending on the integrity check result (OK, PARTIAL, NOT_FOUND), `deploy.sh` directs the user to the appropriate menu (Installation, Management, or Error Message/Reinstallation suggestion).
-   **Automatic `.gitignore` Creation:** The `deploy.sh` script now creates a `.gitignore` file to protect user files (`.env`, `config/`, `logs/`, `venv/`) from being overwritten during updates via `git`.

### ✨ Improved

-   **Project Structure:** The new modular architecture (`core/`, `modules/`) significantly improves code readability, simplifies maintenance, and makes adding new features easier.
-   **Installation/Update Reliability:** Using `git` in `deploy.sh` instead of `curl` ensures all current project files are obtained and simplifies the update process.
-   **Menu Button Grouping:** Buttons in the main `ReplyKeyboard` menu are now grouped into logical categories for better navigation (although submenus were removed in favor of a single menu).

### 🔧 Fixed

-   **User ID Error in "Back to Menu" Callback:** Fixed an issue where pressing the inline "Back to Menu" button used the bot's ID instead of the user's ID, resulting in access denial.
-   **`NameError: name 'KeyboardButton' is not defined` Error:** Resolved a missing import of `KeyboardButton` in `bot.py`.
-   **`systemd` Service Parsing Error:** Corrected incorrect formatting of the `[Service]` section in `.service` files created by `deploy.sh` (all directives were on one line).

---

<p align="center">
  <i>Version 1.10.10 (Build 36) — Major refactoring to improve structure, stability, and deployment process.</i>
</p>

---

## [1.10.9] - 2025-10-19

### 🔧 Fixed (Hotfixes)

-   **Freezing on Shutdown/Restart:** Completely resolved the issue where the bot would hang for 90 seconds (`SIGTERM timeout`) when stopping the service. Implemented correct signal handling (`SIGINT`/`SIGTERM`) and shutdown sequence: stop polling, cancel background tasks (including `tail`) with timeouts, close session. Fixed `RuntimeError: Event loop is closed` and `AttributeError` during session closure.
-   **False Alert System Trigger:** The Alert system (`watchdog.py`) now correctly ignores planned restarts initiated by the bot (checks `restart_flag.txt`).
-   **Duplicate Resource Alerts:** Resource checking has been completely removed from the Alert system (`watchdog.py`) and is now performed only by the bot (`bot.py`), respecting user settings.

### 🚀 Added

-   **Log Monitoring:** The bot now monitors SSH login events (`auth.log`/`secure`) and Fail2Ban bans (`fail2ban.log`) in the background using `tail -f`.
-   **Notification Settings:**
    -   Added a "🔔 Notifications" menu allowing users to enable/disable alerts for resources (CPU/RAM/Disk), SSH logins, and Fail2Ban bans.
    -   Settings are saved in `config/alerts_config.json`.
-   **Repeat Resource Alerts:** The resource monitor now sends repeat notifications if the load remains high for longer than the set cooldown period (`RESOURCE_ALERT_COOLDOWN`).
-   **Branch Selection in `deploy.sh`:** The installation/update script now allows selecting the GitHub branch (`main` or `develop`) before downloading files.
-   **Service Status Editing:** The Alert system (`watchdog.py`) now edits a single message to display status changes: Unavailable 🔴 -> Activating 🟡 -> Active 🟢.

### ✨ Improved

-   **Button Navigation:**
    -   The "🔙 Back to Menu" button now edits the message to "Returning to menu...", providing a smoother transition.
    -   "🔙 Back" buttons in submenus use `edit_text` to navigate one step back within the same message.
    -   Added a "❌ Cancel" button for VLESS link generation.
-   **Alert System (`watchdog.py`):**
    -   Renamed to "Alert System" with a 🚨 emoji in messages.
    -   Improved service status detection (`activating`) using `systemctl status`.
    -   Standardized status texts.

---

## [1.10.8] - 2025-10-17

# 🎉 Release VPS Manager Bot v1.10.8 (Build 31)

We are pleased to introduce a new version of our bot! This release focuses on intelligent automation and significantly improving the user experience during installation and usage.

---

### 🚀 What's new

-   **X-ray Panel Support:** The bot now automatically detects popular control panels (Marzban, Amnezia) and can update their X-ray Core directly from the menu! *(Note: 3x-UI functionality was not explicitly added in the previously provided code)*

### ✨ Improvements

-   **New Graphical Installer:** The `deploy.sh` script has been completely redesigned. Installation, updating, and removal of the bot now occur in a beautiful and intuitive interactive mode with colors and animations.

### 🔧 Fixes

-   **Correct Restart:** Fixed the issue where the bot would get "stuck" on the message «Bot is restarting». You will now always receive a notification upon successful completion of the process.

---

Thank you for using our bot! We hope you enjoy the new features. Please use our improved script for installation or updating.

---
---

## [1.10.7] - 2025-10-15

# 🎉 First release: Telegram bot for managing your VPS!

Hello everyone!

I am pleased to present the first public release of a multifunctional Telegram bot for monitoring and administering your VPS/VDS server. This project was created to make server management as convenient, fast, and secure as possible, allowing key operations to be performed directly from the messenger.

The main feature of the project is not only the functional bot but also the powerful `deploy.sh` script, which makes installing, configuring, and maintaining the bot incredibly simple.

---

### 🚀 Key bot features (v1.10.7)

The bot provides different levels of access to commands depending on the user's role and the installation mode.

#### For all authorized users:
* 📊 **System Information:** View CPU, RAM, disk load, and server uptime.
* 📡 **Traffic Monitoring:** Display total and current network traffic in real time.
* 🆔 **Get ID:** A quick way to find out your Telegram ID for authorization.

#### For administrators:
* 👤 **User Management:** Add, remove, and assign roles (Admin/User) directly through the bot interface.
* 🔗 **VLESS Generator:** Create VLESS links and QR codes by sending an X-ray JSON config.
* 🚀 **Speed Test:** Run Speedtest to check the server's internet connection speed.
* 🔥 **Top Processes:** View the list of most resource-intensive processes.
* 🩻 **Update X-ray:** Quickly update the X-ray core in a Docker container.

#### Features available only in `Root` mode:
* 🔄 **Server Management:** Safely reboot the VPS and restart the bot itself.
* 🛡️ **Security:** View Fail2Ban logs and recent successful SSH logins.
* 📜 **System Logs:** Display recent events from the system journal.
* ⚙️ **System Update:** Run a full package update on the server (`apt update && apt upgrade`).

---

### 🛠️ Management script (`deploy.sh`) (v1.10.7)

Installing and managing the bot has never been easier!

* **All-in-One Menu:** Install, update, check integrity, and remove the bot through a convenient console menu.
* **Two Installation Modes:**
    * **Secure:** The bot runs as a separate system user with limited privileges. Safe and ideal for most tasks.
    * **Root:** The bot gets full system control, unlocking access to all administrative commands.
* **Automatic Setup:** The script automatically creates a `systemd` service for auto-start and reliable bot operation.
* **Dependency Installation:** The script installs all necessary software, including Python, `venv`, Fail2Ban, and Speedtest-CLI.

---

### 📝 Future plans (as of v1.10.7)
* Expand the list of supported commands and system metrics.
* Add Docker support for deploying the bot itself.
* More flexible role and permission system.

I welcome your feedback, suggestions, and bug reports in the **Issues** section on GitHub!

Thank you for your interest!

**Full Changelog**: https://github.com/jatixs/tgbotvpscp/blob/main/CHANGELOG.md
