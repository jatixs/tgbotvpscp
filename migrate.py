"""
Database and configuration migration utility.
Ensures safe schema migrations and data encryption during upgrades.
"""
import argparse
import json
import logging
import os
import shutil
from core.deploy_logging import deploy_status_filter

logger = logging.getLogger("Migration")

_MIGRATION_RU = {
    "🧹 Cleaning up backup files...": "🧹 Очистка резервных копий...",
    "✅ Removed backup: %s.bak": "✅ Удалена резервная копия: %s.bak",
    "❌ Error removing %s.bak: %s": "❌ Ошибка удаления %s.bak: %s",
    "No backups found or already removed.": "Резервные копии не найдены или уже удалены.",
    "Cleanup complete. Files removed: %s": "Очистка завершена. Удалено файлов: %s",
    "🔄 Migrating (encrypting) %s...": "🔄 Миграция (шифрование) %s...",
    "   Backup created: %s.bak": "   Создана резервная копия: %s.bak",
    "❌ Error creating backup for %s: %s": "❌ Ошибка создания резервной копии %s: %s",
    "   File %s encrypted successfully.": "   Файл %s успешно зашифрован.",
    "❌ Error encrypting %s: %s": "❌ Ошибка шифрования %s: %s",
    "   File restored from backup.": "   Файл восстановлен из резервной копии.",
    ".env file not found, skipping variable check.": "Файл .env не найден, проверка переменных пропущена.",
    "🔍 Checking environment variables in .env...": "🔍 Проверка переменных окружения в .env...",
    "  + Added variable: %s=%s": "  + Добавлена переменная: %s=%s",
    "✅ Added %s variables to .env": "✅ Добавлено переменных в .env: %s",
    "✅ All environment variables are up to date.": "✅ Все переменные окружения актуальны.",
    "❌ Error checking .env: %s": "❌ Ошибка проверки .env: %s",
    "🔍 Checking WebUI Metadata consistency...": "🔍 Проверка метаданных WebUI...",
    "⚠️ FORCE RESET: Resetting WebUI Metadata to defaults by user request.": "⚠️ Сброс метаданных WebUI до значений по умолчанию по запросу пользователя.",
    "WEB_METADATA is corrupted (not a dict). Resetting to defaults.": "WEB_METADATA повреждён (не словарь). Восстановление значений по умолчанию.",
    "Missing key '%s' in metadata. Adding default.": "В метаданных отсутствует ключ '%s'. Добавляется значение по умолчанию.",
    "Fixed type for key '%s': %s -> %s": "Исправлен тип ключа '%s': %s → %s",
    "Reset key '%s' to default due to type error.": "Ключ '%s' сброшен до значения по умолчанию из-за ошибки типа.",
    "Saving corrected Metadata to system configuration...": "Сохранение исправленных метаданных в системной конфигурации...",
    "Migration completed: Metadata updated.": "Миграция завершена: метаданные обновлены.",
    "WebUI Metadata is valid. No changes needed.": "Метаданные WebUI корректны. Изменения не требуются.",
    "🚀 Starting configuration migration...": "🚀 Начало миграции конфигурации...",
    "✅ All migrations completed successfully.": "✅ Все миграции успешно завершены.",
    "⛔ Critical error during migration: %s": "⛔ Критическая ошибка при миграции: %s",
}


def _localize_migration(record):
    record.msg = _MIGRATION_RU.get(record.msg, record.msg)
    return True

FILES_TO_MIGRATE = [
    "users.json",
    "alerts_config.json",
    "user_settings.json",
    "services.json"
]


def save_encrypted(path: str, data: dict):
    from core.config import CIPHER_SUITE

    json_bytes = json.dumps(data, ensure_ascii=False).encode('utf-8')
    encrypted_data = CIPHER_SUITE.encrypt(json_bytes)
    with open(path, 'wb') as f:
        f.write(encrypted_data)


def cleanup_backups():
    """
    Deletes .bak files in config directory if they exist.
    Called only after a successful migration.
    """
    from core.config import CONFIG_DIR

    logger.info("🧹 Cleaning up backup files...")
    count = 0
    for filename in FILES_TO_MIGRATE:
        backup_path = os.path.join(CONFIG_DIR, f"{filename}.bak")
        if os.path.exists(backup_path):
            try:
                os.remove(backup_path)
                logger.info("✅ Removed backup: %s.bak", filename)
                count += 1
            except OSError as e:
                logger.error("❌ Error removing %s.bak: %s", filename, e)

    if count == 0:
        logger.info("No backups found or already removed.")
    else:
        logger.info("Cleanup complete. Files removed: %s", count)


def migrate_file(filename: str):
    from core.config import CONFIG_DIR

    file_path = os.path.join(CONFIG_DIR, filename)
    backup_path = os.path.join(CONFIG_DIR, f"{filename}.bak")

    if not os.path.exists(file_path):
        return

    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read().strip()
            if not content:
                return
            if not content.startswith('{') and not content.startswith('['):
                return
            data = json.loads(content)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return

    logger.info("🔄 Migrating (encrypting) %s...", filename)

    try:
        shutil.copy2(file_path, backup_path)
        logger.info("   Backup created: %s.bak", filename)
    except Exception as e:
        logger.error("❌ Error creating backup for %s: %s", filename, e)
        raise

    try:
        save_encrypted(file_path, data)
        logger.info("   File %s encrypted successfully.", filename)
    except Exception as e:
        logger.error("❌ Error encrypting %s: %s", filename, e)
        if os.path.exists(backup_path):
            shutil.move(backup_path, file_path)
            logger.warning("   File restored from backup.")
        raise


def ensure_env_variables():
    """
    Checks the .env file for all required variables.
    Adds missing variables with default values.
    """
    from core import config

    env_file = os.path.join(config.BASE_DIR, ".env")

    if not os.path.exists(env_file):
        logger.warning(".env file not found, skipping variable check.")
        return

    logger.info("🔍 Checking environment variables in .env...")

    default_web_host = "127.0.0.1"
    # Docker Compose overrides this inside the container; keep the persisted host default private.

    required_vars = {
        "WEB_SERVER_HOST": default_web_host,
        "WEB_SERVER_PORT": "8080",
        "INSTALL_MODE": "secure",
        "DEPLOY_MODE": "systemd",
        "ENABLE_WEB_UI": "true",
        "DEBUG": "false",
        "TG_BOT_NAME": "VPS Bot",
    }

    optional_vars = [
        "SENTRY_DSN",
        "TG_ADMIN_USERNAME",
        "TG_BOT_CONTAINER_NAME",
        "COMPOSE_PROFILES",
        "WEB_DOMAIN",
        "WEB_PUBLIC_URL",
        "HTTPS_PORT",
        "HTTPS_EMAIL",
        "WEB_TLS_MODE",
        "LEGACY_NODE_BRIDGE",
        "TG_CLIENT_ID",
        "TG_CLIENT_SECRET",
    ]

    try:
        with open(env_file, 'r', encoding='utf-8') as f:
            content = f.read()

        existing_vars = set()
        lines_to_add = []
        for line in content.split('\n'):
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                var_name = line.split('=')[0].strip()
                existing_vars.add(var_name)

        for var_name, default_val in required_vars.items():
            if var_name not in existing_vars:
                lines_to_add.append(f'{var_name}="{default_val}"')
                logger.info("  + Added variable: %s=%s", var_name, default_val)

        for var_name in optional_vars:
            if var_name not in existing_vars:
                lines_to_add.append(f'{var_name}=""')

        if lines_to_add:
            with open(env_file, 'a', encoding='utf-8') as f:
                f.write('\n' + '\n'.join(lines_to_add) + '\n')
            logger.info("✅ Added %s variables to .env", len(lines_to_add))
        else:
            logger.info("✅ All environment variables are up to date.")

    except Exception as e:
        logger.error("❌ Error checking .env: %s", e)
        raise


def migrate_metadata(force_reset=False):
    """
    Validates and restores WEB_METADATA in system_config.json.
    If the structure is corrupted or keys are missing, resets/supplements to defaults.
    Supports --reset-meta flag for forced reset.
    """
    from core import config

    logger.info("🔍 Checking WebUI Metadata consistency...")
    current_meta = getattr(config, "WEB_METADATA", {})
    defaults = {
        "favicon": "/static/favicon.ico",
        "title": "",
        "description": "",
        "keywords": "",
        "locked": False
    }

    modified = False

    if force_reset:
        logger.warning("⚠️ FORCE RESET: Resetting WebUI Metadata to defaults by user request.")
        current_meta = defaults.copy()
        modified = True

    elif not isinstance(current_meta, dict):
        logger.warning("WEB_METADATA is corrupted (not a dict). Resetting to defaults.")
        current_meta = defaults.copy()
        modified = True

    else:
        for key, default_val in defaults.items():
            if key not in current_meta:
                logger.info("Missing key '%s' in metadata. Adding default.", key)
                current_meta[key] = default_val
                modified = True
            else:
                val = current_meta[key]
                expected_type = type(default_val)
                if not isinstance(val, expected_type) and val is not None:
                    try:
                        if expected_type == bool:
                            current_meta[key] = str(val).lower() in ("true", "1", "yes", "on")
                        elif expected_type == str:
                            current_meta[key] = str(val)
                        elif expected_type == int:
                            current_meta[key] = int(val)

                        modified = True
                        logger.warning("Fixed type for key '%s': %s -> %s", key, val, current_meta[key])
                    except Exception:
                        current_meta[key] = default_val
                        modified = True
                        logger.warning("Reset key '%s' to default due to type error.", key)
    if modified:
        logger.info("Saving corrected Metadata to system configuration...")
        config.WEB_METADATA = current_meta
        config.save_system_config({"WEB_METADATA": current_meta})
        logger.info("Migration completed: Metadata updated.")
    else:
        logger.info("WebUI Metadata is valid. No changes needed.")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Database and configuration migration")
    parser.add_argument("--lang", choices=("ru", "en"), help="Installer output language")
    parser.add_argument("--reset-meta", action="store_true")
    parser.add_argument("--verbose", "-v", action="store_true", help="Show migration progress")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(message)s" if args.lang or not args.verbose else "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )
    root = logging.getLogger()
    status_filter = deploy_status_filter(args.lang) if args.lang else None
    if status_filter:
        root.addFilter(status_filter)
    localize = (args.lang or os.getenv("DEFAULT_LANGUAGE", "ru")).lower() == "ru"
    if localize:
        logger.addFilter(_localize_migration)

    try:
        logger.info("🚀 Starting configuration migration...")
        ensure_env_variables()
        for filename in FILES_TO_MIGRATE:
            migrate_file(filename)
        migrate_metadata(args.reset_meta)
        logger.info("✅ All migrations completed successfully.")
        cleanup_backups()
    except Exception as e:
        logger.critical("⛔ Critical error during migration: %s", e)
        return 1
    finally:
        if status_filter:
            root.removeFilter(status_filter)
        if localize:
            logger.removeFilter(_localize_migration)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
