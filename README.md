<p align="center">
  <a href="docs/README.en.md"><img src="https://flagcdn.com/20x15/gb.png" width="16" alt="EN"> English</a> | <img src="https://flagcdn.com/20x15/ru.png" width="16" alt="RU"> Русский
</p>

<p align="center">
  <img src="assets/banner.png" alt="VPS Manager Telegram Bot" width="100%">
</p>

<p align="center">
  <a href="docs/CHANGELOG.md"><img src="https://img.shields.io/badge/version-v1.29.1-blue?style=for-the-badge" alt="Version 1.29.1"/></a>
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
  <b>v1.29.1</b> — профессиональная экосистема для мониторинга и управления серверной инфраструктурой<br>
  (Systemd / Docker / API / WebUI / PWA / Multi-Node / Remote SSH / Backup Manager)
</p>

<p align="center">
  <img src="assets/asset_webUI.jpg" alt="VPS Manager Web UI & PWA Showcase" width="100%">
</p>

---

> **Обновление 1.29.1.** Веб-терминалу нужен файл доверенных ключей `config/ssh_known_hosts`. После миграции подписок замените ранее выданные токены нод. [Порядок обновления и проверки](#переход-на-1291)

## 📋 Оглавление

1. [О проекте](#-о-проекте)
2. [Ключевые возможности](#-ключевые-возможности)
3. [Архитектура](#-архитектура)
4. [Быстрый старт](#-быстрый-старт)
5. [Веб-интерфейс](#-веб-интерфейс)
6. [API](#-api-endpoints)
7. [Безопасность](#-безопасность)
8. [Структура проекта](#-структура-проекта)
9. [Документация](#-документация)
10. [Лицензия](#-лицензия)

---

## 📖 О проекте

**VPS Manager Telegram Bot** — это комплексное решение enterprise-класса для управления серверной инфраструктурой через Telegram и веб-интерфейс.

### 🎯 Для кого этот проект?

- 👨‍💻 **Системные администраторы** — автоматизация рутинных задач
- 🔧 **DevOps инженеры** — мониторинг множества серверов из одной точки
- 🛡️ **VPN провайдеры** — управление X-ray/VLESS панелями
- ☁️ **Хостинг-провайдеры** — клиентский мониторинг

### 💡 Проблемы, которые решает проект

- 🎯 **Централизованное управление** — один интерфейс для всех серверов  
- 📈 **Мониторинг в реальном времени** — мгновенные обновления без перезагрузки  
- 🔐 **Безопасность** — защита корпоративного уровня с WAF и аудитом  
- 🌐 **Масштабируемость** — управление несколькими удаленными серверами
- 📱 **Мобильность** — управление с телефона через Telegram  

---

## ✨ Ключевые возможности

### ⚡ Производительность
- **Полная асинхронность** — AsyncIO, aiohttp, aiosqlite
- **Ограниченное потребление ресурсов** — кэширование и фоновая очистка
- **Кольцевые буферы** — оптимизация памяти через deque
- **Memory Orchestrator** — динамическая выгрузка неиспользуемых модулей

### 🌍 Мульти-серверное управление
- **Неограниченное количество нод** — масштабируемая архитектура
- **Метрики в реальном времени** — CPU, RAM, Disk, Network (HTTP / ICMP ping)
- **Веб-терминал (SSH)** — доступ к консоли через WebUI с поддержкой проверки ключа хоста, зашифрованных SSH-ключей (с кодовой фразой/passphrase) и виртуальной клавиатурой для мобильных устройств (Ctrl, Alt, Tab, Esc, стрелки)
- **Оптимизация системы** — интерактивный модуль настройки VPS (BBR, Swap, очистка кэша)

### 💳 Система биллинга и аренды
- **Виджет «Сроки аренды»** — учёт аренды нод и главного сервера (€/$/₽), период оплаты (`1/3/6/12 мес.`), определение провайдера по IP, остаток бюджета, ставка в сутки, прогноз на `1/3/6/12 мес.` и синхронизация Telegram с WebUI
- **Умные напоминания** — автоматические алерты за 3 дня до конца оплаты

### 💬 Умный Telegram-интерфейс
- **Шлюз Поддержки (Gateway Bot)** — выделенный клиентский бот с рассылками и ответами на тикеты прямо из админ-панели, со встроенной защитой от флуда
- **Умная очистка (Smart Cleanup)** — автоматическая очистка чата от команд и старых меню
- **Защита от спама** — встроенный SpamThrottle для защиты Telegram API
- **Интерактивные виджеты** — меню с сохранением состояния (чекбоксы) и живыми таймерами

### 🛡️ Защита доступа и данных
- **Web-защита** — заголовки безопасности, CSRF, ограничение частоты запросов и фильтрация подозрительных запросов
- **Telegram Login (OIDC)** — беспарольная авторизация OpenID Connect через официальный виджет с валидацией JWT RS256 (JWKS Telegram) и поддержкой режима Telegram-only
- **Вход по паролю** — ограничение числа неудачных попыток с одного IP.
- **Аудит** — журнал событий безопасности.
- **Хранение данных** — для проверки пароля панели используется хеш Argon2. Значения настроек в `bot_config`, включая сохранённые данные терминала, шифруются с помощью Fernet.
- **Контроль целостности ядра** — встроенный аудит SHA-256 для проверки системных файлов
- **DOMPurify** — строгая фильтрация контента на стороне клиента

### 🎨 Современный веб-интерфейс
- **PWA** — работает как нативное приложение (поддержка iOS / Android)
- **SSE (Server-Sent Events)** — обновления графиков и логов без перезагрузки
- **4 вида тем оформления** — Системная, Светлая, Темная и AMOLED
- **Адаптивный дизайн** — подход Mobile-first
- **Перетаскивание (Drag & Drop)** — ручная и автоматическая сортировка серверов

### ⚙️ Менеджер сервисов 
- **Статус в реальном времени** — все systemd сервисы
- **Управление в 1 клик** — Запуск / Остановка / Перезапуск
- **Детальная информация** — логи, uptime, PID

### 📦 Менеджер бэкапов и обновлений
- **Автоматические резервные копии** — по таймеру сохраняются данные о трафике, настройки, журналы и база нод.
- **Обновление агента** — через установщик в Docker и Systemd. Для Systemd также доступны Telegram и WebUI.
- **Миграции базы данных** — установщик обновляет схему с помощью Aerich.

### 🔔 Умные уведомления
- **Лента WebUI** — до 50 событий на всю панель за последние 30 дней. Доступны группировка, фильтры по источнику и скрытие отдельных записей. У каждого пользователя свои отметки о прочтении и скрытые записи.
- **Gateway** — укажите `ALERT_AGENT_NAME` в `.env`, чтобы задать публичное имя агента в сводках.
- **Web Push уведомления (PWA и браузер)** — фоновые Push-уведомления (VAPID / RFC 8291) на смартфонах (Android, iOS 16.4+ PWA) и ПК даже при закрытом приложении
- **Управление Push-подписками** — переключатель в настройках, мгновенные тестовые алерты и кнопка отзыва подписок на всех устройствах
- **Настраиваемые пороги** — CPU/RAM/Disk по выбору
- **Уведомления о простоях** — интеллектуальное определение недоступности серверов
- **SSH мониторинг** — уведомления о входах (в том числе по SSH-ключам)
- **Интеграция с Fail2Ban** — автоматическая блокировка подозрительных IP
- **Alert-bot** — вспомогательный бот-ретранслятор для уведомлений/новостей 

### 🌐 Интернационализация
- **Русский язык** — полная локализация
- **English** — complete translation
- **Переключение на лету** — без перезапуска бота

### 🐳 Docker & DevOps
- **Docker Compose** — простой деплой (Secure и Root режимы)
- **Watchdog** — автоперезапуск при сбое
- **Health checks** — мониторинг состояния

---

## 🧩 Архитектура

**Паттерн Agent-Client** с централизованным управлением:

```
┌─────────────────────────────────────────────────┐
│  Telegram Bot (Main Agent)                      │
│  ├── SQLite DB (nodes, users, metrics)          │
│  ├── Web Dashboard (Aiohttp + SSE)               │
│  ├── API на базе aiohttp (HTTP + Real-time)     │
│  └── Background Tasks (monitoring, alerts)       │
└─────────────────────────────────────────────────┘
              ↓         ↓         ↓
    ┌─────────┴─────────┴─────────┴───────┐
    │                                     │
┌───▼────┐  ┌────────┐  ┌────────┐  ┌─────▼───┐
│ Node 1 │  │ Node 2 │  │ Node 3 │  │ Node N  │
│ (VPS)  │  │ (VPS)  │  │ (VPS)  │  │ (VPS)   │
└────────┘  └────────┘  └────────┘  └─────────┘
```

**Технологический стек:**
- **Backend:** Python 3.11+, Aiogram 3.x, Aiohttp, Tortoise ORM
- **Database:** SQLite (aiosqlite)
- **Frontend:** Tailwind CSS, Vanilla JavaScript, Chart.js
- **Real-time:** Server-Sent Events (SSE)
- **Security:** Argon2, Fernet
- **Infrastructure:** Docker, Docker Compose, Systemd

📖 Подробнее: [ARCHITECTURE.md](docs/ARCHITECTURE.md)

---

## 🚀 Быстрый старт

### 📌 Системные требования

**Минимальные:**
- Ubuntu 20.04+ / Debian 11+
- Python 3.11+
- 1 GB RAM
- 10 GB Disk

**Рекомендуемые:**
- 2 GB RAM
- 20 GB SSD
- 2 CPU cores

### 1️⃣ Подготовка

1. Получите токен бота в [@BotFather](https://t.me/BotFather)
2. Узнайте свой Telegram ID через [@userinfobot](https://t.me/userinfobot)
3. Настройте **Telegram Login Widget (OIDC)** в [@BotFather](https://t.me/BotFather) для входа в веб-панель:
   - Отправьте команду `/mybots` и выберите вашего бота.
   - Перейдите в **Bot Settings** ➔ **Login Widget** (или откройте веб-интерфейс BotFather через кнопку в меню).
   - **Client ID**: числовой идентификатор вашего бота (совпадает с цифрами токена до двоеточия `:`, например `1234567890`).
   - **Client Secret**: нажмите **Generate Secret** (или **View Secret**) в настройках Login Widget и скопируйте сгенерированный секретный ключ.
   - В разделе **Redirect URLs** добавьте точный адрес страницы входа вашей панели:
     `https://<ваш_домен_или_ip>/login` (например: `https://dashboard.example.com/login`), а также корень `https://<ваш_домен_или_ip>/`.
     > ⚠️ **Важно:** Telegram OIDC строго проверяет `redirect_uri`. Если точный адрес со страницей `/login` не добавлен в Redirect URLs, при попытке входа Telegram вернет ошибку `redirect_uri required`.
4. Убедитесь, что установлены `curl` и `git`:
   ```bash
   sudo apt update && sudo apt install -y curl git wget
   ```

### 2️⃣ Установка главного бота
```bash
bash <(wget -qO- https://raw.githubusercontent.com/jatixs/tgbotvpscp/main/deploy.sh)
```

**Режимы установки:**
- `1) Systemd - Secure` — рекомендуемый вариант с отдельным ограниченным пользователем
- `2) Systemd - Root` — полный доступ к хосту
- `3) Docker - Secure` — контейнерный secure-профиль
- `4) Docker - Root` — root внутри контейнера. Доступ к Docker хоста ограничен настройками прокси

Установщик запросит токен Telegram, ID администратора и настройки WebUI. Панель публикуется по HTTPS origin из `WEB_PUBLIC_URL`; внутренний порт не следует открывать напрямую в Интернет.

Managed TLS принимает домен или глобальный публичный IPv4. IP-сертификат Let's Encrypt использует short-lived profile и действует 160 часов; HTTP-01 требует входящий TCP/80, renewal проверяется ежечасно. Частные и локальные IPv4 не поддерживаются. При внешнем reverse proxy укажите его HTTPS origin и настройте сертификат/renewal на proxy.

### 3️⃣ Подключение удаленных серверов (нод)

1. В Telegram откройте **Ноды** → **Добавить ноду**, задайте имя и сохраните выданный секретный token.
2. На удаленном сервере запустите установщик и выберите **5) НОДА (Клиент)**.
3. Укажите HTTPS origin master, например `https://panel.example.com` или `https://203.0.113.10`, и node token.

Для существующих агентов сначала обновите master, затем обновите ноды. Агент проверяет same-host HTTPS endpoint и сохраняет новый URL; временный HTTP bridge принимает только discovery/bootstrap и HMAC-защищенный heartbeat. Проверьте прогресс командой `sudo tgcp-bot tls status`; после подтверждения всех нод закройте bridge: `sudo tgcp-bot tls finalize`.

**Режимы ноды.** В меню доступны Systemd Root, Systemd Secure, Docker Root и Docker Secure. Для автоматической установки добавьте к выданной команде `--node-deploy=systemd` или `--node-deploy=docker` и `--node-mode=secure` или `--node-mode=root`. Без параметров новая нода устанавливается в Systemd Root.

В Docker клиент получает счётчики сети, ЦП, памяти и времени работы через доступные только для чтения файлы `/proc`. Диск отражает файловую систему контейнера. Управление службами хоста, перезагрузка, список процессов и обновление ОС недоступны. Выберите Systemd для этих операций и учитывайте права пользователя службы.

**Переход с 1.28.2.** Сохраните резервную копию. Сначала обновите агента через `deploy.sh`, затем один раз запустите обновление через установщик на каждой старой ноде. Убедитесь, что после запуска нода получила подписанный ответ агента. Если старая база `nodes.db` ещё не переименована, установщик сохраняет проверенную копию `config/nodes.db.pre-migration.bak`.

**Обновление клиентов нод.** Главный администратор подтверждает список нод. Каждый клиент проверяет указанную ревизию и возвращается к предыдущей, если за 120 секунд не получил подтверждение запуска. Результаты доступны при повторной проверке обновлений в WebUI. Для обновления зависимостей клиента или смены режима используйте установщик на хосте. Агента в Docker обновляйте через установщик, агента в Systemd также можно обновлять через Telegram и WebUI.

**Удаление.** Enter сохраняет копию в `/opt/tgbot-backup.*/app`. Для удаления текущей установки без сохранения копии введите `DELETE`. Созданные ранее архивы и сертификаты остаются на сервере. Храните резервные копии в защищённом месте.

### 🔑 Доступ к WebUI

Открывайте HTTPS origin, указанный при установке, например `https://panel.example.com/`. Установщик создает случайный initial password и показывает его в конце установки; общего пароля `admin` нет. Сменить пароль можно командой `sudo tgcp-bot webpass`.

#### 📲 Вход через Telegram (Telegram Login / OIDC)
Веб-панель поддерживает авторизацию в один клик через официальный виджет Telegram Login (OIDC):
- **Client ID** и **Client Secret** запрашиваются при установке/обновлении скриптом `deploy.sh` или настраиваются вручную в файле `.env` (`TG_CLIENT_ID` и `TG_CLIENT_SECRET`).
- Для `id_token` сервер проверяет подпись и данные OIDC. Для старого формата виджета он проверяет HMAC с токеном бота. Формат запроса определяет способ проверки.
- При включённом режиме **Telegram-only** (`telegram_only_mode`) форма ввода пароля и вход по одноразовым ссылкам скрываются, обеспечивая максимальный уровень безопасности.

##### 📋 Пошаговое получение Client ID и Client Secret в @BotFather:
1. Откройте [@BotFather](https://t.me/BotFather) в Telegram и отправьте команду `/mybots`.
2. Выберите вашего бота для панели.
3. Перейдите в **Bot Settings** ➔ **Login Widget**.
4. **Client ID**: это числовой ID вашего бота. Он виден в окне Login Widget, а также совпадает с числовой частью вашего токена бота до двоеточия `:` (например, если токен `1234567890:AAFn...`, то Client ID равен `1234567890`).
5. **Client Secret**: нажмите **Generate Secret** (или **View/Reset Secret**) в меню Login Widget. Скопируйте полученную строку секрета.
6. **Redirect URLs**: нажмите **Redirect URLs** (или **Link Domain**) и укажите:
   - `https://<домен_панели>/login` (например: `https://dashboard.example.com/login`)
   - `https://<домен_панели>/`
   *(Если URL со страницей `/login` не указан, при входе Telegram вернёт ошибку `redirect_uri required`)*.

Agent routes: `GET /api/agent/https` публикует HTTPS origin без токена; `GET /api/node/bootstrap` принимает token через `X-Node-Token`; `POST /api/heartbeat` принимает HMAC-подписанный heartbeat.

---

## 💻 Веб-интерфейс

### Основные функции

#### 📊 Панель управления (Dashboard)
- Графики CPU/RAM/Disk в реальном времени
- Список всех нод с текущими статусами
- Сетевой трафик (текущий и исторический)
- В списке нод показана скорость. Нажмите ⓘ рядом с именем ноды, чтобы увидеть объём трафика. В окне ноды оба объёма показаны в одну строку, а подсказка «Трафик» показывает текущую скорость. ↓ означает входящий трафик, ↑ — исходящий.
- Выбор периода графиков от 3 минут до 7 дней (агент и окна нод), история хранится в базе скользящим окном
- Быстрые действия (перезагрузка, обновление)
- Перетаскивание (Drag & Drop) для сортировки нод
- Визуальные предупреждения при пиковых нагрузках 

#### ⚙️ Настройки (Settings)
- **Настройка уведомлений** — пороги по умолчанию (CPU 90%, RAM 90%, диск 95%)
- **Настройка клавиатуры** — видимость кнопок в Telegram
- **Управление плагинами** — синхронное включение/отключение расширений из `custom/` в WebUI и Telegram без перезапуска
- **Управление пользователями** — добавление/удаление пользователей
- **Язык** — смена языка интерфейса

#### 🛠️ Диспетчер служб (Service Manager)
- Статус всех systemd сервисов
- Управление (Запуск / Остановка / Перезапуск)
- Добавление в мониторинг
- Детальная информация (PID, uptime, логи)

#### 📝 Журналы (Logs)
- Журналы бота (в реальном времени)
- Журналы Watchdog
- Журналы нод (для каждой ноды отдельно)
- Журналы аудита (события безопасности)

### 🔌 API Endpoints

**Важно:**
- `GET /api` и `GET /api/` возвращают JSON-индекс с описанием групп маршрутов и не отдают метрики.
- `GET /api/events`, `GET /api/events/logs`, `GET /api/events/node`, `GET /api/events/services` являются внутренними SSE-потоками и не предназначены для прямого открытия в браузере.
- Для SSE требуется клиент с заголовком `Accept: text/event-stream` (`EventSource` в WebUI).
- `GET /api/terminal/ws` является внутренним WebSocket endpoint и для обычного HTTP-запроса возвращает `426 Upgrade Required`.

**Auth API:**
- `GET /api/me/avatar` — миниатюра Telegram для приветствия после входа, если в сеансе нет фото
- `POST /api/login/request` — запрос magic link через Telegram
- `POST /api/login/password` — вход главного администратора по Telegram ID и паролю
- `POST /logout` — завершение сеанса
- `GET /api/login/magic` — вход по magic link
- `POST /api/auth/telegram` — вход через Telegram widget
- `POST /api/auth/webapp` — Авторизация через Telegram WebApp
- `POST /api/login/reset` — запрос сброса пароля
- `POST /api/reset/confirm` — подтверждение сброса пароля
- `GET /api/security/telegram_only_mode` — текущее состояние режима Telegram-only
- `POST /api/security/telegram_only_mode` — переключение режима Telegram-only
- `GET /api/sessions/list` — список активных веб-сессий
- `POST /api/sessions/revoke` — отзыв одной сессии
- `POST /api/sessions/revoke_all` — отзыв всех остальных сессий
- `POST /api/settings/password` — смена пароля веб-панели

**Node API:**
- `GET /api/heartbeat` — health probe для агента/нод
- `GET /api/agent/https` — публичный HTTPS origin для migration discovery
- `GET /api/node/bootstrap` — bootstrap с секретом в `X-Node-Token`
- `POST /api/heartbeat` — heartbeat от ноды с HMAC-подписью
- `GET /api/nodes/list` — список нод
- `POST /api/nodes/add` — добавить ноду
- `POST /api/nodes/delete` — удалить ноду
- `POST /api/nodes/rename` — переименовать ноду
- `POST /api/nodes/reset-uptime` — сброс статистики аптайма ноды
- `GET /api/nodes/monitor/list` — данные страницы мониторинга
- `GET /api/nodes/monitor/detail?node_id=...` — детали ноды, доступны через WebUI-сессию
- `GET /api/nodes/monitor/services?node_id=...` — сервисы ноды, доступны через WebUI-сессию
- `POST /api/nodes/monitor/command` — отправить команду на ноду
- `POST /api/nodes/monitor/service_action` — действие над сервисом ноды

**System API:**
- `GET /api/health` — публичная проверка доступности панели и статуса перезапуска
- `GET /api/logs` — последние строки bot log
- `GET /api/logs/system` — системные логи
- `POST /api/logs/clear` — очистка логов
- `POST /api/settings/save` — сохранение настроек уведомлений
- `POST /api/settings/system` — сохранение системных порогов
- `POST /api/settings/keyboard` — сохранение конфигурации клавиатуры
- `GET /api/settings/plugins` — список плагинов `custom/`, их состояние и ассеты WebUI (admin/root)
- `POST /api/settings/plugins` — включение/отключение плагинов `custom/` в рантайме (только владелец)
- `POST /api/settings/metadata` — сохранение web metadata
- `POST /api/settings/language` — смена языка WebUI
- `POST /api/users/action` — управление пользователями
- `POST /api/system/reset-uptime` — сброс статистики аптайма мастер-сервера
- `GET /api/update/check` — проверка обновлений
- `POST /api/update/run` — запуск обновления
- `GET /api/notifications/list` — список уведомлений
- `POST /api/notifications/read` — отметить уведомления прочитанными
- `POST /api/notifications/dismiss/{notification_id}` — скрыть одно событие для текущего пользователя
- `POST /api/notifications/clear` — очистить список текущего пользователя
- `POST /api/traffic/reset` — сброс статистики трафика
- `GET /api/services` — список управляемых сервисов
- `GET /api/services/available` — список доступных сервисов
- `GET /api/services/info/{name}` — информация о сервисе
- `POST /api/services/{action}` — действие над сервисом (`start|stop|restart`)
- `POST /api/services/manage` — добавить или удалить сервис из мониторинга

**Web Push API:**
- `GET /api/push/vapid-key` — получение публичного VAPID-ключа для браузера
- `GET /api/push/status` — статус активности и количество подписок пользователя
- `POST /api/push/subscribe` — сохранение подписки браузера на Web Push (endpoint, p256dh, auth)
- `POST /api/push/unsubscribe` — отписка текущего браузера
- `POST /api/push/revoke-all` — отзыв всех Web Push подписок пользователя на всех устройствах
- `POST /api/push/test` — отправка тестового Push-уведомления

**Streaming / Internal API:**
- `GET /api/events` — основной SSE поток dashboard
- `GET /api/events/logs` — SSE поток логов
- `GET /api/events/node` — SSE поток детальной карточки ноды
- `GET /api/events/node/services` — SSE поток статусов сервисов конкретной ноды
- `GET /api/events/services` — SSE поток менеджера сервисов
- `GET /api/events/metrics` — зашифрованный SSE поток истории для графиков за период (`range=3m…7d`, `source=agent|node&node_id=…`)
- `GET /api/agent/ipv4` — IPv4-адреса агента
- `GET /api/agent/ipv6` — IPv6-адреса агента
- `GET /api/auth/status` — Проверка сессии WebUI
- `GET /api/operations` — История операций с фильтрами (admin/root)
- `GET /api/operations/stream?ids=1,2` — SSE для 1–50 операций (admin/root)
- `GET /api/terminal/creds` — загрузка сохраненных SSH credentials
- `POST /api/terminal/creds` — сохранение SSH credentials
- `GET /api/terminal/stats` — статистика сервера для web terminal
- `GET /api/terminal/ws` — WebSocket endpoint терминала

### 📱 Возможности PWA

**Установка как приложение:**
1. Откройте Dashboard в браузере
2. Нажмите "Установить" (Chrome) или "Добавить на главный экран" (Mobile)
3. Используйте как нативное приложение

**Преимущества PWA:**
- При потере сети из кэша доступны только сохранённые публичные ресурсы. Для работы с серверами нужно подключение.
- Иконка на рабочем столе
- Полноэкранный режим
- Web Push на поддерживаемых устройствах. Подписку и тестовое уведомление можно настроить в панели.

---

## 🔒 Безопасность

### Права доступа в Telegram

Управление доступно только в личном чате. Владелец определяется по `TG_ADMIN_ID`. Режим установки `root` задаёт доступные системные операции.

| Операция | Пользователь | Администратор | Владелец |
|---|---|---|---|
| Статистика и свои уведомления | Да | Да | Да |
| Запуск и перезапуск управляемой службы | Нет | Да | Да |
| Остановка и изменение списка служб | Нет | Нет | Да |
| Добавление и удаление обычных пользователей | Нет | Да | Да |
| Назначение администраторов, управление плагинами и архивами | Нет | Нет | Да |
| Перезагрузка VPS, перезапуск агента, оптимизация и команда обновления агента | Нет | Нет | В режиме root |
| Журналы и Fail2ban | Нет | В режиме root | В режиме root |

Контейнеры обновляйте на хосте. Перед загрузкой пользовательских плагинов проверяйте их код — он выполняется с правами бота.

### Уровни защиты

#### Уровень 1: Telegram Bot
- Whitelist — только авторизованные Telegram ID
- Role-Based Access Control (RBAC)
- Повтор того же действия пользователя в течение 5 секунд ограничивается.

#### Уровень 2: Web Panel
- **Argon2** — рекомендованное OWASP хеширование паролей
- **Server-side sessions** — безопасные куки
- **CSRF** — Токен проверяется для POST, PUT и DELETE в `/api/`, кроме `/api/heartbeat`, `/api/login/*` и `/api/auth/*`.
- **Brute-force Protection** — до 5 неудачных попыток входа по паролю с одного IP за последние 5 минут
- **Rate Limiting** — ограничение частоты запросов с учетом доверенной proxy-конфигурации

#### Уровень 3: WAF (Web Application Firewall)

Фильтр ищет признаки SQL-инъекций, XSS, обхода путей и внедрения команд. Он дополняет проверку прав и входных данных.

#### Уровень 4: Data Encryption
- **Fernet** — шифрует значения настроек в таблице `bot_config` базы `config/bot.db`.
- Fernet с префиксом `fw1:` для отдельных полей SSE и защищённых данных API

#### Уровень 5: Audit Logging

**Записываются:**
- Login attempts (success/fail)
- Password resets
- User additions/deletions
- Configuration changes
- WAF triggers

**Privacy:**
- IP маскируются (203.0.113.XXX)
- Токены скрываются (abc123...)
- Не публикуйте `.env`, резервные копии и журналы доступа

**Файл:** `logs/audit/audit.log`

Для WebUI задавайте `WEB_PUBLIC_URL` со схемой `https://`. При внешнем reverse proxy сертификатом управляет proxy; при managed TLS установщик настраивает Nginx/Certbot. TCP/80 необходим для ACME HTTP-01. Старые агенты мигрируют после обновления master и node; закройте временный bridge командой `tgcp-bot tls finalize`, когда `tgcp-bot tls status` не показывает ожидающих нод.

---

## 📁 Структура проекта

```
/opt/tg-bot/
├── bot.py                    # Точка входа
├── watchdog.py              # Автоперезапуск
├── migrate.py               # Миграция данных
├── manage.py                # CLI управление
├── .env                     # Конфигурация
├── requirements.in          # Прямые зависимости
├── requirements.txt         # Python зависимости
├── docker-compose.yml       # Docker конфигурация
├── Dockerfile               # Образ контейнера
├── deploy.sh                # Установщик
├── core/                    # Ядро системы
│   ├── tls_config.py        # Проверка TLS endpoint и Certbot arguments
│   ├── config.py            # Загрузка конфигурации
│   ├── auth.py              # Авторизация
│   ├── integrity.py         # Аудит целостности системы (SHA-256)
│   ├── i18n.py              # Мультиязычность
│   ├── keyboards.py         # UI генератор
│   ├── messaging.py         # Уведомления
│   ├── middlewares.py       # Middleware бота
│   ├── models.py            # ORM модели (Tortoise)
│   ├── nodes_db.py          # База данных нод
│   ├── metrics_history.py   # История метрик для графиков (3 мин … 7 дней)
│   ├── shared_state.py      # Мост Bot ↔ Web
│   ├── tasks.py             # Фоновые задачи
│   ├── utils.py             # Утилиты
│   ├── web/                 # Web-слой (aiohttp)
│   │   ├── app.py           # Маршруты и инициализация
│   │   ├── auth.py          # Web-авторизация (пароль/magic link/Telegram)
│   │   ├── middlewares.py   # WAF, CSRF, Rate Limiting
│   │   ├── api_nodes.py     # API нод на базе aiohttp
│   │   ├── api_system.py    # Системный API на базе aiohttp
│   │   ├── streaming.py     # SSE потоки и WebSocket терминал
│   │   ├── views.py         # Jinja2 HTML страницы
│   │   ├── notification_state.py # История уведомлений WebUI
│   │   └── webpush.py       # Web Push API (подписки и VAPID доставка)
│   ├── static/              # CSS, JS
│   └── templates/           # HTML шаблоны
├── modules/                 # Функциональные модули (20 модулей)
│   ├── selftest.py          # Сводка о сервере
│   ├── traffic.py           # Мониторинг трафика
│   ├── services.py          # Менеджер сервисов
│   ├── nodes.py             # Управление нодами
│   ├── users.py             # Управление пользователями
│   ├── backups.py           # Менеджер бэкапов
│   ├── notifications.py     # Фоновые алерты
│   └── ...                  # +13 модулей
├── node/                    # Агент удаленного сервера
│   ├── node.py              # Агент и HTTPS migration flow
│   └── endpoint_migration.py # Проверка same-host перехода на HTTPS
├── scripts/                 # Host-side helpers установщика и CLI
│   └── tls_finalize.py      # Закрытие legacy bridge, в том числе в Docker
└── tests/test_all.py        # Тесты Python, интеграционные проверки и JavaScript
```

📖 Подробная документация: [ARCHITECTURE.md](docs/ARCHITECTURE.md)

---

## 📚 Документация

### Руководства

- 📖 [**ARCHITECTURE.md**](docs/ARCHITECTURE.md) — Полная архитектура проекта
- 🛡️ [**SECURITY.md**](SECURITY.md) — Безопасный деплой, HTTPS и миграция агентов
- 🛠️ [**CONTRIBUTING.md**](CONTRIBUTING.md) — Разработка и тестирование
- 🧩 [**custom_module.md**](docs/custom_module.md) — Создание плагина (`custom/`) и модуля для бота
- 💻 [**web_module.md**](docs/web_module.md) — Создание веб-плагина (`custom/web/`) и синхронизация WebUI + Бот
- 🕘 [Центр операций](docs/OPERATIONS.md) — история команд, статусы и восстановление после сбоев
- 📝 [**CHANGELOG.md**](docs/CHANGELOG.md) — История изменений

### Полезные команды

#### Управление ботом (Docker)

Команды ниже приведены для профиля Secure. Для Root замените `bot-secure` на `bot-root`.

```bash
# Статус
docker compose -f /opt/tg-bot/docker-compose.yml ps

# Перезапуск
docker compose -f /opt/tg-bot/docker-compose.yml restart bot-secure

# Логи (real-time)
docker compose -f /opt/tg-bot/docker-compose.yml logs -f bot-secure

# Остановка
docker compose -f /opt/tg-bot/docker-compose.yml stop

# Запуск
docker compose -f /opt/tg-bot/docker-compose.yml up -d
```

#### Управление ботом (Systemd)

```bash
# Статус
sudo systemctl status tg-bot

# Перезапуск
sudo systemctl restart tg-bot

# Логи
sudo journalctl -u tg-bot -f

# Остановка
sudo systemctl stop tg-bot
```

#### Резервная копия

Для полной копии остановите бота и другие процессы, которые пишут в базу. Выполните команды с правами на чтение каталога установки и запись в закрытый каталог резервных копий. После проверки архива снова запустите бота.

Архив содержит `.env` и каталог `config/`. В версии 1.29.1 база нод называется `node.db`, до миграции — `nodes.db`. В `.env` хранятся токены и ключ шифрования. Ограничьте доступ к архиву.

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

Для копии только базы нод используйте меню резервных копий в Telegram. Бота можно оставить запущенным. Архив включает подтверждённые записи из журнала SQLite WAL. Для восстановления нужен исходный ключ `DATA_ENCRYPTION_KEY`.

#### Обновление

Для Docker и Systemd запустите `deploy.sh` и выберите «Обновить агента». Установщик сохраняет `.env` и данные приложения. В Systemd обновление также доступно через Telegram и WebUI.

Проверить состояние агента и перезапустить его можно через CLI.

```bash
sudo tgcp-bot status
sudo tgcp-bot restart
```

При переходе на HTTPS проверьте состояние нод командами `sudo tgcp-bot tls status` и `sudo tgcp-bot tls check`. Закройте временный HTTP-мост командой `sudo tgcp-bot tls finalize` только после перехода всех нод на HTTPS.

Версия сборки агента и ноды — **1.29.1**. Установщик записывает версию агента в `INSTALLED_VERSION`. Если значение не задано, агент читает первый заголовок версии в [журнале изменений](docs/CHANGELOG.md). Клиент ноды также определяет версию по этому файлу.

#### Переход на 1.29.1

1. **До первого подключения через веб-терминал** сверьте отпечаток ключа SSH-сервера через консоль провайдера. Добавьте проверенный публичный ключ в `config/ssh_known_hosts` в формате OpenSSH. Для порта 22 укажите имя или адрес, для другого порта — `[имя]:порт`. Проверьте владельца файла и права чтения сервисного пользователя. При смене ключа повторно сверьте отпечаток.
2. **После обновления** заново откройте меню через `/menu` или `/start`. Проверьте роли пользователей и подписки. Отключите добавление управляющего бота в группы.
3. **После миграции подписок** замените ранее выданные токены на агенте и соответствующих нодах. Сохраните ID нод. Проверьте heartbeat и доставку уведомлений. Для пересозданной ноды проверьте подписки вручную.
4. **За обратным прокси** проверьте HTTPS, атрибут `Secure` у сессионной cookie и заголовки ответа. Проверьте вход через Telegram, терминал, уведомления и плагины. Переводите остальные директивы CSP из режима наблюдения в обязательный после проверки источников и перехода на nonce или внешние скрипты.
5. **Для резервных копий** проверьте шифрование хранилища, сроки хранения и восстановление на отдельном стенде. Защита от пересылки в Telegram не шифрует содержимое ZIP.

В архивы из меню Telegram файл `config/ssh_known_hosts` не входит. Восстановите проверенные ключи хостов отдельно.

---

## 🤝 Участие в проекте

Мы приветствуем вклад в проект! 

### Как помочь:

1. 🐛 **Сообщить о баге** — [Issues](https://github.com/jatixs/tgbotvpscp/issues)
2. 💡 **Предложить функцию** — [Discussions](https://github.com/jatixs/tgbotvpscp/discussions)
3. 🔄 **Отправить Pull Request**
4. 📝 **Улучшить документацию**
5. ⭐ **Поставить звезду** — это мотивирует!

### Разработка

```bash
# Клонирование
git clone https://github.com/jatixs/tgbotvpscp.git
cd tgbotvpscp

# Создание виртуального окружения
python3 -m venv venv
source venv/bin/activate

# Установка зависимостей
pip install --require-hashes -r requirements.txt

# Проверки в чистой копии проекта (Node.js 18+ и Bash)
python -m unittest discover -s tests -v
```

Для запуска бота с тестовыми данными см. [настройку окружения](CONTRIBUTING.md).

### Зависимости и проверка выпуска

Для бота выполните команды в корне проекта, для ноды — в каталоге `node`. Чтобы обновить и косвенные зависимости, добавьте `--upgrade` к команде сборки списка.

```bash
uv pip compile --python-version 3.11 --universal --generate-hashes --no-header --no-annotate --no-strip-extras -o requirements.txt requirements.in
pip-audit --require-hashes --disable-pip -r requirements.txt
```

При замене образов сверяйте digest мультиплатформенного манифеста. Для Xray обновляйте версию и контрольные суммы одновременно.

Перед выпуском прогоните тесты на Linux, соберите оба образа и проверьте профили Compose `secure` и `root`. Проверьте права на тома, отсутствие опубликованных портов Docker API, события watchdog и отказ в операциях над другими контейнерами.

Проверьте CI, отчёты SARIF и предупреждения Dependabot. Блокируйте выпуск при наличии исправимых уязвимостей зависимостей или исправимых проблем HIGH/CRITICAL в контейнерах. Для 1.29.1 отдельно проверьте Dependabot № 50 и наличие исправления [CVE-2026-137940 в Pillow](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9).

---

## 📄 Лицензия

Этот проект распространяется под лицензией **GPL-3.0**. См. файл [LICENSE](LICENSE) для деталей.

---

## 👤 Автор

**Jatix**

- 📧 Почта: [jatix.com@mail.ru](mailto:jatix.com@mail.ru)
- 💬 Telegram: [@jatix](https://t.me/faridshykhaliev)
- 🌐 GitHub: [@jatixs](https://github.com/jatixs)

---

## 💎 Поддержать проект

Если проект оказался полезным, поддержите его:

- ⭐ **Поставь звезду** на GitHub
- 📢 **Поделись** с друзьями
- ☕ **[Донат](https://yoomoney.ru/to/410011639584793)**

---

<p align="center">
  <b>Версия:</b> v1.29.1<br>
  <b>Лицензия:</b> GPL-3.0 license<br>
  <br>
  Сделано с ❤️ для сообщества DevOps
</p>
