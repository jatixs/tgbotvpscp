"""
Central configuration module.
Loads environment variables, configures paths, and sets security parameters (including encryption keys).
"""
import asyncio
import json
import logging
import logging.handlers
import os
import re
import sys

import aiosqlite
from cryptography.fernet import Fernet, InvalidToken

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(BASE_DIR, "logs")
CONFIG_DIR = os.path.join(BASE_DIR, "config")
os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs(CONFIG_DIR, exist_ok=True)
BOT_LOG_DIR = os.path.join(LOG_DIR, "bot")
WATCHDOG_LOG_DIR = os.path.join(LOG_DIR, "watchdog")
NODE_LOG_DIR = os.path.join(LOG_DIR, "node")
TRAFFIC_BACKUP_DIR = os.path.join(LOG_DIR, "traffic_backups")
CONFIG_BACKUP_DIR = os.path.join(LOG_DIR, "config_backups")
LOGS_BACKUP_DIR = os.path.join(LOG_DIR, "logs_backups")
NODES_BACKUP_DIR = os.path.join(LOG_DIR, "nodes_backups")
os.makedirs(BOT_LOG_DIR, exist_ok=True)
os.makedirs(WATCHDOG_LOG_DIR, exist_ok=True)
os.makedirs(NODE_LOG_DIR, exist_ok=True)
os.makedirs(TRAFFIC_BACKUP_DIR, exist_ok=True)
os.makedirs(CONFIG_BACKUP_DIR, exist_ok=True)
os.makedirs(LOGS_BACKUP_DIR, exist_ok=True)
os.makedirs(NODES_BACKUP_DIR, exist_ok=True)
LOG_RETENTION_DAYS = 7

BOT_DB_PATH = os.path.join(CONFIG_DIR, "bot.db")
REBOOT_FLAG_FILE = os.path.join(CONFIG_DIR, "reboot_flag.txt")
RESTART_FLAG_FILE = os.path.join(CONFIG_DIR, "restart_flag.txt")


def load_or_create_key():
    raw_key = os.environ.get("DATA_ENCRYPTION_KEY")
    if not raw_key:
        raise RuntimeError(
            "DATA_ENCRYPTION_KEY env var is required. Refusing to start without an encryption key."
        )

    key = raw_key.strip().encode("utf-8")
    try:
        Fernet(key)
    except (ValueError, TypeError) as exc:
        raise RuntimeError(
            "DATA_ENCRYPTION_KEY must contain a valid Fernet key."
        ) from exc

    return key


DATA_ENCRYPTION_KEY = load_or_create_key()
CIPHER_SUITE = Fernet(DATA_ENCRYPTION_KEY)


_BOOTSTRAPPING = True


def _run_async_compat(coro, operation_name: str):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    if _BOOTSTRAPPING:
        # Importing this module from inside a running loop (e.g. the aerich CLI)
        # must still work: run the coroutine on a private loop in a worker thread.
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(asyncio.run, coro).result()
    coro.close()
    raise RuntimeError(
        f"{operation_name} must be awaited in async code. "
        f"Use the async API instead of the sync compatibility wrapper."
    )


def _normalize_db_blob(value):
    if isinstance(value, bytes):
        return value
    if isinstance(value, str):
        return value.encode("utf-8")
    return bytes(value)


def _decode_config_blob(config_key: str, raw_value):
    raw_bytes = _normalize_db_blob(raw_value)

    try:
        decrypted = CIPHER_SUITE.decrypt(raw_bytes)
        return json.loads(decrypted.decode("utf-8"))
    except InvalidToken:
        try:
            return json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(
                f"Config value '{config_key}' is neither valid Fernet ciphertext nor valid JSON."
            ) from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Config value '{config_key}' could not be decoded.") from exc


async def init_bot_db():
    try:
        async with aiosqlite.connect(BOT_DB_PATH) as conn:
            await conn.execute(
                '''
                CREATE TABLE IF NOT EXISTS bot_config (
                    key TEXT PRIMARY KEY,
                    value BLOB
                )
                '''
            )
            await conn.commit()
    except Exception as exc:
        logging.critical("Error initializing bot.db: %s", exc)
        raise RuntimeError("Failed to initialize bot.db") from exc


def init_bot_db_sync():
    return _run_async_compat(init_bot_db(), "init_bot_db()")


async def get_bot_config(key: str, default=None):
    try:
        async with aiosqlite.connect(BOT_DB_PATH) as conn, conn.execute(
            "SELECT value FROM bot_config WHERE key = ?",
            (key,),
        ) as cursor:
            row = await cursor.fetchone()
        if row:
            return _decode_config_blob(key, row[0])
    except Exception as e:
        logging.error(f"Error loading bot config {key}: {e}")
    return default if default is not None else {}


def get_bot_config_sync(key: str, default=None):
    return _run_async_compat(get_bot_config(key, default), f"get_bot_config({key!r})")


async def set_bot_config(key: str, data: dict | list):
    try:
        json_str = json.dumps(data, indent=4, ensure_ascii=False)
        encrypted = CIPHER_SUITE.encrypt(json_str.encode("utf-8"))
        async with aiosqlite.connect(BOT_DB_PATH) as conn:
            await conn.execute(
                "INSERT OR REPLACE INTO bot_config (key, value) VALUES (?, ?)",
                (key, encrypted),
            )
            await conn.commit()
    except Exception as e:
        logging.error(f"Error saving bot config {key}: {e}")
        raise


def set_bot_config_sync(key: str, data: dict | list):
    return _run_async_compat(set_bot_config(key, data), f"set_bot_config({key!r}, ...)")


def _migrate_json_to_db():
    migration_map = {
        "users": os.path.join(CONFIG_DIR, "users.json"),
        "alerts_config": os.path.join(CONFIG_DIR, "alerts_config.json"),
        "services": os.path.join(CONFIG_DIR, "services.json"),
        "user_settings": os.path.join(CONFIG_DIR, "user_settings.json"),
        "system_config": os.path.join(CONFIG_DIR, "system_config.json"),
        "keyboard_config": os.path.join(CONFIG_DIR, "keyboard_config.json"),
        "security_settings": os.path.join(CONFIG_DIR, "security_settings.json"),
        "terminal_creds": os.path.join(CONFIG_DIR, "terminal_creds.json"),
        "dashboard_config": os.path.join(CONFIG_DIR, "dashboard_config.json"),
    }
    for key, file_path in migration_map.items():
        if os.path.exists(file_path):
            try:
                data = {}
                with open(file_path, "rb") as f:
                    raw = f.read()
                if not raw:
                    continue
                try:
                    decrypted = CIPHER_SUITE.decrypt(raw)
                    data = json.loads(decrypted.decode("utf-8"))
                except Exception:
                    data = json.loads(raw.decode("utf-8"))

                set_bot_config_sync(key, data)
                os.rename(file_path, file_path + ".bak")
                logging.info("Migrated %s to DB key %r", file_path, key, extra={"deploy_status": "json_migrated"})
            except Exception as e:
                logging.error(f"Failed to migrate {file_path}: {e}")


init_bot_db_sync()
_migrate_json_to_db()

DEBUG_MODE = os.environ.get("DEBUG", "false").lower() == "true"
UNSAFE_LOGGING = os.environ.get("UNSAFE_LOGGING", "false").lower() == "true"
TOKEN = os.environ.get("TG_BOT_TOKEN")
INSTALL_MODE = os.environ.get("INSTALL_MODE", "secure")
DEPLOY_MODE = os.environ.get("DEPLOY_MODE", "systemd")
ADMIN_USERNAME = os.environ.get("TG_ADMIN_USERNAME")
TG_BOT_NAME = os.environ.get("TG_BOT_NAME", "VPS Bot")
INSTALLED_VERSION = os.environ.get("INSTALLED_VERSION")
WEB_SERVER_HOST = os.environ.get("WEB_SERVER_HOST", "127.0.0.1")
WEB_SERVER_PORT = int(os.environ.get("WEB_SERVER_PORT", 8080))
WEB_PUBLIC_URL = os.environ.get("WEB_PUBLIC_URL", "").strip().rstrip("/")
LEGACY_NODE_BRIDGE = (
    os.environ.get("LEGACY_NODE_BRIDGE", "false").lower() == "true"
    and not os.path.exists(os.path.join(CONFIG_DIR, ".legacy_node_bridge_disabled"))
)
ENABLE_WEB_UI = os.environ.get("ENABLE_WEB_UI", "true").lower() == "true"
try:
    ADMIN_USER_ID = int(os.environ.get("TG_ADMIN_ID"))
except (ValueError, TypeError):
    print("Error: TG_ADMIN_ID env var must be set and be an integer.")
    sys.exit(1)
if not TOKEN:
    print("Error: TG_BOT_TOKEN env var is not set.")
    sys.exit(1)
TG_CLIENT_ID = os.environ.get("TG_CLIENT_ID", "").strip()
TG_CLIENT_SECRET = os.environ.get("TG_CLIENT_SECRET", "").strip()


def get_telegram_client_id() -> str:
    """Return configured Telegram Client ID or default to Bot ID extracted from TOKEN."""
    if TG_CLIENT_ID:
        return TG_CLIENT_ID
    if TOKEN and ":" in TOKEN:
        return TOKEN.split(":", 1)[0]
    return ""


DEFAULT_LANGUAGE = os.environ.get("DEFAULT_LANGUAGE", "ru").lower().strip()
if DEFAULT_LANGUAGE not in ("ru", "en"):
    DEFAULT_LANGUAGE = "ru"
DEFAULT_CONFIG = {
    "TRAFFIC_INTERVAL": 5,
    "BACKUP_INTERVAL": 300,
    "BACKUP_LAST_INTERVAL": 300,
    "SERVICES_INTERVAL": 5,
    "PING_INTERVAL": 30,
    "PING_MODE": "http",
    "PING_TARGET": "google",
    "RESOURCE_CHECK_INTERVAL": 60,
    "CPU_THRESHOLD": 90.0,
    "RAM_THRESHOLD": 90.0,
    "DISK_THRESHOLD": 95.0,
    "RESOURCE_ALERT_COOLDOWN": 1800,
    "NODE_OFFLINE_TIMEOUT": 20,
}
DEFAULT_KEYBOARD_CONFIG = {
    "enable_selftest": True,
    "enable_uptime": True,
    "enable_speedtest": True,
    "enable_traffic": True,
    "enable_top": True,
    "enable_sshlog": True,
    "enable_fail2ban": True,
    "enable_logs": True,
    "enable_vless": True,
    "enable_xray": True,
    "enable_update": True,
    "enable_restart": True,
    "enable_reboot": True,
    "enable_notifications": True,
    "enable_users": True,
    "enable_nodes": True,
    "enable_optimize": True,
    "enable_services": True,
    "enable_billing": True,
}

# --- MANAGED SERVICES CONFIG ---
# This list acts as a whitelist of services to monitor.
# Only services that physically exist (installed/loaded) on the system will be displayed.
MANAGED_SERVICES = [
    # Core Services
    {"name": "ssh", "type": "systemd"},
    {"name": "sshd", "type": "systemd"},
    {"name": "cron", "type": "systemd"},
    {"name": "docker", "type": "systemd"},
    {"name": "ufw", "type": "systemd"},
    {"name": "fail2ban", "type": "systemd"},

    # Web Servers
    {"name": "nginx", "type": "systemd"},
    {"name": "apache2", "type": "systemd"},
    {"name": "httpd", "type": "systemd"},
    {"name": "caddy", "type": "systemd"},

    # Databases
    {"name": "mysql", "type": "systemd"},
    {"name": "mariadb", "type": "systemd"},
    {"name": "postgresql", "type": "systemd"},
    {"name": "redis-server", "type": "systemd"},
    {"name": "redis", "type": "systemd"},
    {"name": "mongodb", "type": "systemd"},
    {"name": "mongod", "type": "systemd"},

    # VPN / Proxy
    {"name": "xray", "type": "systemd"},
    {"name": "v2ray", "type": "systemd"},
    {"name": "wg-quick@wg0", "type": "systemd"},

    # Docker Containers (Common)
    {"name": "portainer", "type": "docker"},
    {"name": "nginx-proxy-manager", "type": "docker"},
    {"name": "watchtower", "type": "docker"},

    # Bot itself if in docker
    {"name": "bot-core", "type": "docker"},
]
# ------------------------------
TRAFFIC_INTERVAL = DEFAULT_CONFIG["TRAFFIC_INTERVAL"]
BACKUP_INTERVAL = DEFAULT_CONFIG["BACKUP_INTERVAL"]
BACKUP_LAST_INTERVAL = DEFAULT_CONFIG["BACKUP_LAST_INTERVAL"]
SERVICES_INTERVAL = DEFAULT_CONFIG["SERVICES_INTERVAL"]
PING_INTERVAL = DEFAULT_CONFIG["PING_INTERVAL"]
PING_MODE = DEFAULT_CONFIG["PING_MODE"]
PING_TARGET = DEFAULT_CONFIG["PING_TARGET"]
RESOURCE_CHECK_INTERVAL = DEFAULT_CONFIG["RESOURCE_CHECK_INTERVAL"]
CPU_THRESHOLD = DEFAULT_CONFIG["CPU_THRESHOLD"]
RAM_THRESHOLD = DEFAULT_CONFIG["RAM_THRESHOLD"]
DISK_THRESHOLD = DEFAULT_CONFIG["DISK_THRESHOLD"]
RESOURCE_ALERT_COOLDOWN = DEFAULT_CONFIG["RESOURCE_ALERT_COOLDOWN"]
NODE_OFFLINE_TIMEOUT = DEFAULT_CONFIG["NODE_OFFLINE_TIMEOUT"]
KEYBOARD_CONFIG = DEFAULT_KEYBOARD_CONFIG.copy()
PLUGINS_CONFIG: dict[str, bool] = {}

# --- NEW: WEB METADATA STORAGE ---
WEB_METADATA = {}
# ---------------------------------


def _apply_system_config(data):
    global \
        TRAFFIC_INTERVAL, \
        BACKUP_INTERVAL, \
        BACKUP_LAST_INTERVAL, \
        SERVICES_INTERVAL, \
        PING_INTERVAL, \
        PING_MODE, \
        PING_TARGET, \
        RESOURCE_CHECK_INTERVAL, \
        CPU_THRESHOLD, \
        RAM_THRESHOLD, \
        DISK_THRESHOLD, \
        RESOURCE_ALERT_COOLDOWN, \
        NODE_OFFLINE_TIMEOUT, \
        WEB_METADATA
    if not data:
        return

    TRAFFIC_INTERVAL = data.get("TRAFFIC_INTERVAL", DEFAULT_CONFIG["TRAFFIC_INTERVAL"])
    BACKUP_INTERVAL = data.get("BACKUP_INTERVAL", DEFAULT_CONFIG["BACKUP_INTERVAL"])
    BACKUP_LAST_INTERVAL = data.get("BACKUP_LAST_INTERVAL", DEFAULT_CONFIG["BACKUP_LAST_INTERVAL"])
    SERVICES_INTERVAL = data.get("SERVICES_INTERVAL", DEFAULT_CONFIG["SERVICES_INTERVAL"])
    PING_INTERVAL = data.get("PING_INTERVAL", DEFAULT_CONFIG["PING_INTERVAL"])
    PING_MODE = data.get("PING_MODE", DEFAULT_CONFIG["PING_MODE"])
    PING_TARGET = data.get("PING_TARGET", DEFAULT_CONFIG["PING_TARGET"])
    RESOURCE_CHECK_INTERVAL = data.get("RESOURCE_CHECK_INTERVAL", DEFAULT_CONFIG["RESOURCE_CHECK_INTERVAL"])
    CPU_THRESHOLD = data.get("CPU_THRESHOLD", DEFAULT_CONFIG["CPU_THRESHOLD"])
    RAM_THRESHOLD = data.get("RAM_THRESHOLD", DEFAULT_CONFIG["RAM_THRESHOLD"])
    DISK_THRESHOLD = data.get("DISK_THRESHOLD", DEFAULT_CONFIG["DISK_THRESHOLD"])
    RESOURCE_ALERT_COOLDOWN = data.get("RESOURCE_ALERT_COOLDOWN", DEFAULT_CONFIG["RESOURCE_ALERT_COOLDOWN"])
    NODE_OFFLINE_TIMEOUT = data.get("NODE_OFFLINE_TIMEOUT", DEFAULT_CONFIG["NODE_OFFLINE_TIMEOUT"])
    WEB_METADATA = data.get("WEB_METADATA", {})


async def load_system_config_async():
    try:
        data = await get_bot_config("system_config", {})
        if data:
            _apply_system_config(data)
            logging.info("System config loaded successfully from bot.db.", extra={"deploy_status": "system"})
    except Exception as e:
        logging.error(f"Error loading system config: {e}")


def load_system_config():
    # Sync compatibility for CLI/import paths. Async runtime should use await load_system_config_async().
    return _run_async_compat(load_system_config_async(), "load_system_config_async()")


def _apply_resource_thresholds(new_config):
    global CPU_THRESHOLD, RAM_THRESHOLD, DISK_THRESHOLD, RESOURCE_ALERT_COOLDOWN
    if "CPU_THRESHOLD" in new_config:
        CPU_THRESHOLD = float(new_config["CPU_THRESHOLD"])
    if "RAM_THRESHOLD" in new_config:
        RAM_THRESHOLD = float(new_config["RAM_THRESHOLD"])
    if "DISK_THRESHOLD" in new_config:
        DISK_THRESHOLD = float(new_config["DISK_THRESHOLD"])
    if "RESOURCE_ALERT_COOLDOWN" in new_config:
        RESOURCE_ALERT_COOLDOWN = int(new_config["RESOURCE_ALERT_COOLDOWN"])


async def save_system_config_async(new_config: dict):
    global \
        TRAFFIC_INTERVAL, \
        BACKUP_INTERVAL, \
        BACKUP_LAST_INTERVAL, \
        SERVICES_INTERVAL, \
        PING_INTERVAL, \
        PING_MODE, \
        PING_TARGET, \
        RESOURCE_CHECK_INTERVAL, \
        NODE_OFFLINE_TIMEOUT, \
        WEB_METADATA
    try:
        if "TRAFFIC_INTERVAL" in new_config:
            TRAFFIC_INTERVAL = int(new_config["TRAFFIC_INTERVAL"])
        if "BACKUP_INTERVAL" in new_config:
            BACKUP_INTERVAL = int(new_config["BACKUP_INTERVAL"])
        if "BACKUP_LAST_INTERVAL" in new_config:
            BACKUP_LAST_INTERVAL = int(new_config["BACKUP_LAST_INTERVAL"])
        if "SERVICES_INTERVAL" in new_config:
            SERVICES_INTERVAL = int(new_config["SERVICES_INTERVAL"])
        if "PING_INTERVAL" in new_config:
            PING_INTERVAL = int(new_config["PING_INTERVAL"])
        if "PING_MODE" in new_config:
            PING_MODE = str(new_config["PING_MODE"])
        if "PING_TARGET" in new_config:
            PING_TARGET = str(new_config["PING_TARGET"])
        if "RESOURCE_CHECK_INTERVAL" in new_config:
            RESOURCE_CHECK_INTERVAL = int(new_config["RESOURCE_CHECK_INTERVAL"])
        if "NODE_OFFLINE_TIMEOUT" in new_config:
            NODE_OFFLINE_TIMEOUT = int(new_config["NODE_OFFLINE_TIMEOUT"])
        _apply_resource_thresholds(new_config)

        # --- UPDATE METADATA ---
        if "WEB_METADATA" in new_config:
            WEB_METADATA = new_config["WEB_METADATA"]
        # -----------------------

        config_to_save = {
            "TRAFFIC_INTERVAL": TRAFFIC_INTERVAL,
            "BACKUP_INTERVAL": BACKUP_INTERVAL,
            "BACKUP_LAST_INTERVAL": BACKUP_LAST_INTERVAL,
            "SERVICES_INTERVAL": SERVICES_INTERVAL,
            "PING_INTERVAL": PING_INTERVAL,
            "PING_MODE": PING_MODE,
            "PING_TARGET": PING_TARGET,
            "RESOURCE_CHECK_INTERVAL": RESOURCE_CHECK_INTERVAL,
            "CPU_THRESHOLD": CPU_THRESHOLD,
            "RAM_THRESHOLD": RAM_THRESHOLD,
            "DISK_THRESHOLD": DISK_THRESHOLD,
            "RESOURCE_ALERT_COOLDOWN": RESOURCE_ALERT_COOLDOWN,
            "NODE_OFFLINE_TIMEOUT": NODE_OFFLINE_TIMEOUT,
            "WEB_METADATA": WEB_METADATA,
        }
        await set_bot_config("system_config", config_to_save)
        logging.info("System config saved.", extra={"deploy_status": "system_saved"})
    except Exception as e:
        logging.error(f"Error saving system config: {e}")


def save_system_config(new_config: dict):
    # Sync compatibility for CLI/import paths. Async runtime should use await save_system_config_async(...).
    return _run_async_compat(save_system_config_async(new_config), "save_system_config_async(...)")


async def load_keyboard_config_async():
    global KEYBOARD_CONFIG
    try:
        data = await get_bot_config("keyboard_config", {})
        if data:
            new_config = KEYBOARD_CONFIG.copy()
            new_config.update(data)
            if "enable_nodes" not in new_config:
                new_config["enable_nodes"] = True
            KEYBOARD_CONFIG = new_config
            logging.info("Keyboard config loaded from bot.db.", extra={"deploy_status": "keyboard"})
        else:
            logging.info("Keyboard config not found or empty, using defaults.", extra={"deploy_status": "keyboard_default"})
    except Exception as e:
        logging.error(f"Error loading keyboard config: {e}")


def load_keyboard_config():
    # Sync compatibility for CLI/import paths. Async runtime should use await load_keyboard_config_async().
    return _run_async_compat(load_keyboard_config_async(), "load_keyboard_config_async()")


async def save_keyboard_config_async(new_config: dict):
    try:
        for key in DEFAULT_KEYBOARD_CONFIG:
            if key in new_config:
                KEYBOARD_CONFIG[key] = bool(new_config[key])
        await set_bot_config("keyboard_config", KEYBOARD_CONFIG)
        logging.info("Keyboard config saved to bot.db.")
    except Exception as e:
        logging.error(f"Error saving keyboard config: {e}")


def save_keyboard_config(new_config: dict):
    # Sync compatibility for CLI/import paths. Async runtime should use await save_keyboard_config_async(...).
    return _run_async_compat(save_keyboard_config_async(new_config), "save_keyboard_config_async(...)")


async def load_plugins_config_async():
    try:
        data = await get_bot_config("plugins_config", {})
        if isinstance(data, dict):
            PLUGINS_CONFIG.clear()
            for key, value in data.items():
                if isinstance(key, str) and key.strip():
                    PLUGINS_CONFIG[key.strip()] = bool(value)
            logging.info("Plugins config loaded from bot.db.", extra={"deploy_status": "plugins"})
        else:
            logging.info("Plugins config not found or empty, using defaults.", extra={"deploy_status": "plugins_default"})
    except Exception as e:
        logging.error(f"Error loading plugins config: {e}")


def load_plugins_config():
    # Sync compatibility for CLI/import paths. Async runtime should use await load_plugins_config_async().
    return _run_async_compat(load_plugins_config_async(), "load_plugins_config_async()")


async def save_plugins_config_async(new_config: dict):
    try:
        if isinstance(new_config, dict):
            for key, value in new_config.items():
                if isinstance(key, str) and key.strip():
                    PLUGINS_CONFIG[key.strip()] = bool(value)
        await set_bot_config("plugins_config", PLUGINS_CONFIG)
        logging.info("Plugins config saved to bot.db.")
    except Exception as e:
        logging.error(f"Error saving plugins config: {e}")


def save_plugins_config(new_config: dict):
    # Sync compatibility for CLI/import paths. Async runtime should use await save_plugins_config_async(...).
    return _run_async_compat(save_plugins_config_async(new_config), "save_plugins_config_async(...)")


def is_plugin_enabled(plugin_id: str) -> bool:
    """Return True if the custom plugin is enabled (defaults to True)."""
    if not plugin_id:
        return True
    return bool(PLUGINS_CONFIG.get(plugin_id, True))


load_system_config()
load_keyboard_config()
load_plugins_config()


class RedactingFormatter(logging.Formatter):

    def __init__(self, orig_formatter):
        self.orig_formatter = orig_formatter
        self._datefmt = orig_formatter.datefmt

    def format(self, record):
        msg = self.orig_formatter.format(record)
        # Credentials stay private even when diagnostic logging is enabled.
        for secret in (TOKEN, os.getenv("ALERT_BOT_TOKEN"), os.getenv("TG_CLIENT_SECRET"),
                       os.getenv("DATA_ENCRYPTION_KEY")):
            if secret:
                msg = msg.replace(secret, "[REDACTED]")
        msg = re.sub(r"(?<![a-fA-F0-9])[a-fA-F0-9]{32}(?![a-fA-F0-9])", "[REDACTED]", msg)
        if UNSAFE_LOGGING:
            return msg
        msg = re.sub("\\d{8,10}:[\\w-]{35}", "[TOKEN_REDACTED]", msg)
        ip_pattern = "\\b(?!(?:127\\.0\\.0\\.1|0\\.0\\.0\\.0|localhost))(?:\\d{1,3}\\.){3}\\d{1,3}\\b"
        msg = re.sub(ip_pattern, "[IP_REDACTED]", msg)
        msg = re.sub("\\b[a-fA-F0-9]{32,64}\\b", "[HASH_REDACTED]", msg)
        msg = re.sub("\\b(id|user_id|chat_id|user)=(\\d+)\\b", "\\1=[ID_REDACTED]", msg)
        msg = re.sub("@[\\w_]{5,}", "@[USERNAME_REDACTED]", msg)
        return msg

    def __getattr__(self, attr):
        return getattr(self.orig_formatter, attr)


def setup_logging(log_directory, log_filename_prefix):
    log_format_str = "%(asctime)s - %(levelname)s - %(name)s - %(message)s"
    base_formatter = logging.Formatter(log_format_str)
    secure_formatter = RedactingFormatter(base_formatter)
    log_file_path = os.path.join(log_directory, f"{log_filename_prefix}.log")
    rotating_handler = logging.handlers.TimedRotatingFileHandler(
        log_file_path, when="midnight", interval=1, backupCount=LOG_RETENTION_DAYS, encoding="utf-8"
    )
    rotating_handler.suffix = "%Y-%m-%d"
    rotating_handler.setFormatter(secure_formatter)
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(secure_formatter)
    logger = logging.getLogger()
    logger.setLevel(logging.DEBUG if DEBUG_MODE else logging.INFO)
    if logger.hasHandlers():
        logger.handlers.clear()
    logger.addHandler(rotating_handler)
    logger.addHandler(console_handler)
    mode_name = "DEBUG" if DEBUG_MODE else "RELEASE"
    try:
        from .i18n import log_text  # local import: i18n depends on this module

        redaction = "OFF" if UNSAFE_LOGGING else "ON"
        logging.info(log_text("logging_initialized", mode=mode_name, redaction=redaction))
    except Exception:
        logging.info(
            f"Logging initialized. Mode: {mode_name}. Sensitive data redaction: {('OFF' if UNSAFE_LOGGING else 'ON')}"
        )
    logging.getLogger("urllib3.connectionpool").setLevel(logging.ERROR)


SENTRY_DSN = os.environ.get("SENTRY_DSN")


def _repair_aerich_comments():
    """Preserve SQLite's escaped slashes in legacy Aerich Python strings."""
    import tempfile
    from pathlib import Path

    directory = Path(BASE_DIR) / "migrations" / "models"
    if directory.parent.is_symlink() or directory.is_symlink() or not directory.is_dir():
        return
    # Tortoise escapes slashes in SQL comments. Aerich copied them verbatim
    # into triple-quoted Python strings. Only touch the two affected comments.
    comments = (
        rb"/* Measured interface rates and per-interval RX\/TX peaks, in bytes per second. */",
        rb"/* Browser \/ PWA subscription for Web Push notifications. */",
    )
    for path in directory.iterdir():
        if not re.fullmatch(r"\d+_.*\.py", path.name) or path.is_symlink() or not path.is_file():
            continue
        source = path.read_bytes()
        repaired = source
        for comment in comments:
            repaired = repaired.replace(comment, comment.replace(rb"\/", rb"\\/"))
        if repaired == source:
            continue
        # A partial migration file would block all future upgrades.
        with tempfile.TemporaryDirectory(dir=directory, prefix=".repair-") as tmp:
            staged = Path(tmp) / path.name
            staged.write_bytes(repaired)
            staged.chmod(path.stat().st_mode & 0o777)
            staged.replace(path)


def migrate_nodes_database(directory):
    """Checkpoint a stopped legacy database before changing its filename."""
    import sqlite3
    import tempfile
    from contextlib import closing
    from pathlib import Path

    old, new = Path(directory) / "nodes.db", Path(directory) / "node.db"
    if new.exists() or not old.exists():
        return str(new)
    with (old.parent / ".nodes-migration.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX)
        if new.exists() or not old.exists():
            return str(new)
        if any(Path(str(new) + ext).exists() for ext in ("-wal", "-shm", "-journal")):
            raise RuntimeError("Unexpected SQLite sidecars for node.db")
        with closing(sqlite3.connect(old.as_uri() + "?mode=rw", uri=True, timeout=5)) as db:
            if db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]:
                raise RuntimeError("Legacy nodes database is busy")
            if db.execute("PRAGMA journal_mode=DELETE").fetchone()[0].lower() != "delete":
                raise RuntimeError("Unable to leave WAL mode")
            if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise RuntimeError("Legacy nodes database failed integrity check")
            with tempfile.NamedTemporaryFile(dir=directory, prefix=".nodes-", delete=False) as tmp:
                backup = Path(tmp.name)
            try:
                with closing(sqlite3.connect(backup)) as copy:
                    db.backup(copy)
                    if copy.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                        raise RuntimeError("Legacy nodes backup failed integrity check")
                backup.replace(old.with_name("nodes.db.pre-migration.bak"))
            finally:
                backup.unlink(missing_ok=True)
        old.rename(new)
        logging.info("Database renamed from %s to %s", old, new, extra={"deploy_status": "database_renamed"})
        return str(new)


OLD_DB_URL = os.path.join(CONFIG_DIR, 'nodes.db')
NEW_DB_URL = migrate_nodes_database(CONFIG_DIR)

# Aerich imports this config before compiling migration modules, including when
# an older installer or the runtime guard launched the CLI after a Git update.
if "aerich.cli" in sys.modules:
    _repair_aerich_comments()

DB_URL = f"sqlite://{NEW_DB_URL}"
TORTOISE_ORM = {
    "connections": {"default": DB_URL},
    "apps": {
        "models": {
            "models": ["core.models", "aerich.models"],
            "default_connection": "default",
        }
    },
}

_BOOTSTRAPPING = False
