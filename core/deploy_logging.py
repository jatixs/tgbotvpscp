"""Formatting for installer-only status messages; normal runtime logs are untouched."""


def deploy_status_filter(lang):
    """Format only deployment progress records, leaving diagnostics intact."""
    labels = {
        "system": ("Системные настройки загружены из bot.db.", "System settings loaded from bot.db."),
        "keyboard": ("Настройки клавиатуры загружены из bot.db.", "Keyboard settings loaded from bot.db."),
        "plugins": ("Настройки плагинов загружены из bot.db.", "Plugin settings loaded from bot.db."),
        "keyboard_default": ("Клавиатура настроена по умолчанию", "Using default keyboard settings"),
        "plugins_default": ("Плагины настроены по умолчанию", "Using default plugin settings"),
        "database": ("База данных нод подключена", "Node database connected"),
        "json_migrated": ("Файл %s перенесён в БД (ключ %s)", "Migrated %s to DB key %s"),
        "database_renamed": ("База данных переименована: %s → %s", "Database renamed from %s to %s"),
        "system_saved": ("Системные настройки сохранены", "System settings saved"),
    }

    def format_status(record):
        key = getattr(record, "deploy_status", None)
        if key in labels:
            icon = "🔵" if key.endswith("_default") else "✅"
            ru, en = labels[key]
            record.msg = f"  {icon} {en if lang == 'en' else ru}"
            # Keep interpolation arguments for deployment records with paths or other details.
        return True

    return format_status
