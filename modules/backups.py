import asyncio
import glob
import hashlib
import json
import logging
import os
import time
from datetime import datetime

import psutil
from aiogram import Dispatcher, F, types
from aiogram.types import (
    BufferedInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
)

from core import config
from core import i18n as i18n_module
from core import utils as core_utils
from core.backup_storage import create_archive, restore_archive
from core.auth import is_allowed, send_access_denied_message
from core.i18n import I18nFilter, get_text, get_user_lang
from core.keyboards import get_backup_timer_settings_keyboard, get_backups_menu_keyboard
from core.shared_state import LAST_MESSAGE_IDS
from core.utils import format_traffic

# Lazy import traffic_module when needed

BUTTON_KEY = "btn_backups"
MAX_BACKUPS_PER_TYPE = 5
BACKUP_INTERVAL_STEP = 30
BACKUP_INTERVAL_THRESHOLD = 600

BACKUP_TYPES = {
    "traffic": {
        "dir": config.TRAFFIC_BACKUP_DIR,
        "pattern": "traffic_backup_*.json",
        "title_key": "traffic_backup_menu_title",
        "explanation_key": "traffic_backup_explanation",
        "create_callback": "create_traffic_backup",
    },
    "config": {
        "dir": config.CONFIG_BACKUP_DIR,
        "pattern": "config_backup_*.zip",
        "title_key": "config_backup_menu_title",
        "explanation_key": "config_backup_explanation",
        "create_callback": "create_backup_config",
    },
    "logs": {
        "dir": config.LOGS_BACKUP_DIR,
        "pattern": "logs_backup_*.zip",
        "title_key": "logs_backup_menu_title",
        "explanation_key": "logs_backup_explanation",
        "create_callback": "create_backup_logs",
    },
    "nodes": {
        "dir": config.NODES_BACKUP_DIR,
        "pattern": "nodes_backup_*.zip",
        "title_key": "nodes_backup_menu_title",
        "explanation_key": "nodes_backup_explanation",
        "create_callback": "create_backup_nodes",
    },
}


def _is_settings_allowed(user_id: int) -> bool:
    return user_id == config.ADMIN_USER_ID and is_allowed(user_id, "backups")


def _list_backup_files(backup_type: str) -> list[str]:
    cfg = BACKUP_TYPES[backup_type]
    return sorted(
        (path for path in glob.glob(os.path.join(cfg["dir"], cfg["pattern"]))
         if not os.path.islink(cfg["dir"]) and not os.path.islink(path) and os.path.isfile(path)),
        key=lambda p: os.path.getmtime(p),
        reverse=True,
    )


def _rotate_backups(backup_type: str):
    files = list(reversed(_list_backup_files(backup_type)))
    while len(files) > MAX_BACKUPS_PER_TYPE:
        oldest = files.pop(0)
        try:
            os.remove(oldest)
        except Exception as exc:
            logging.error(f"Failed to remove old {backup_type} backup {oldest}: {exc}")


def _create_backup_file(backup_type: str):
    if backup_type == "traffic":
        from modules import traffic as traffic_module
        rx, tx = traffic_module.get_current_traffic_total()
        timestamp = int(time.time())
        traffic_module.save_backup_file(rx, tx)
        _rotate_backups("traffic")
        expected = os.path.join(config.TRAFFIC_BACKUP_DIR, f"traffic_backup_{timestamp}.json")
        if os.path.exists(expected):
            return expected
        files = _list_backup_files("traffic")
        return files[0] if files else None

    if backup_type == "config":
        created = create_archive(config.CONFIG_BACKUP_DIR, "config", config.CONFIG_DIR)
    elif backup_type == "logs":
        skip_dirs = {
            os.path.basename(config.TRAFFIC_BACKUP_DIR),
            os.path.basename(config.CONFIG_BACKUP_DIR),
            os.path.basename(config.LOGS_BACKUP_DIR),
            os.path.basename(config.NODES_BACKUP_DIR),
        }
        created = create_archive(config.LOGS_BACKUP_DIR, "logs", config.LOG_DIR, skip_dirs=skip_dirs)
    elif backup_type == "nodes":
        created = create_archive(config.NODES_BACKUP_DIR, "nodes", config.CONFIG_DIR)
    else:
        return None

    _rotate_backups(backup_type)
    return created


def _get_backups_menu_text(lang: str) -> str:
    current = int(getattr(config, "BACKUP_INTERVAL", 0) or 0)
    if current >= BACKUP_INTERVAL_STEP:
        status = get_text("backup_interval_status_on", lang, value=_format_interval_human(current, lang))
    else:
        status = get_text("backup_interval_status_off", lang)
    return f"{get_text('backups_menu_title', lang)}\n\n{status}"


def _normalize_interval(value: int) -> int:
    if value < BACKUP_INTERVAL_STEP:
        return 0
    return (value // BACKUP_INTERVAL_STEP) * BACKUP_INTERVAL_STEP


def _is_autobackup_enabled() -> bool:
    return int(getattr(config, "BACKUP_INTERVAL", 0) or 0) >= BACKUP_INTERVAL_STEP


def _format_interval_human(seconds: int, lang: str) -> str:
    if seconds < BACKUP_INTERVAL_STEP:
        return get_text("backup_interval_disabled_plain", lang)

    days = seconds // 86400
    hours = (seconds % 86400) // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60
    parts = []
    if days:
        parts.append(get_text("time_part_days", lang, value=days))
    if hours:
        parts.append(get_text("time_part_hours", lang, value=hours))
    if minutes:
        parts.append(get_text("time_part_minutes", lang, value=minutes))
    if secs or not parts:
        parts.append(get_text("time_part_seconds", lang, value=secs))
    return " ".join(parts)


async def _adjust_backup_interval(direction: int) -> int:
    current = int(getattr(config, "BACKUP_INTERVAL", 0) or 0)

    if direction > 0:
        if current < BACKUP_INTERVAL_STEP:
            new_value = BACKUP_INTERVAL_STEP
        elif current < BACKUP_INTERVAL_THRESHOLD:
            new_value = current + BACKUP_INTERVAL_STEP
        else:
            new_value = current * 2
    else:
        if current <= BACKUP_INTERVAL_STEP:
            new_value = 0
        elif current <= BACKUP_INTERVAL_THRESHOLD:
            new_value = current - BACKUP_INTERVAL_STEP
        else:
            new_value = current // 2

    new_value = _normalize_interval(new_value)
    payload: dict = {"BACKUP_INTERVAL": new_value}
    if new_value >= BACKUP_INTERVAL_STEP:
        payload["BACKUP_LAST_INTERVAL"] = new_value
    elif current >= BACKUP_INTERVAL_STEP:
        # Going from enabled to 0 via "-" — preserve last known enabled interval for toggle-on
        payload["BACKUP_LAST_INTERVAL"] = current
    await config.save_system_config_async(payload)
    return new_value


async def _toggle_autobackup() -> tuple[bool, int]:
    current = int(getattr(config, "BACKUP_INTERVAL", 0) or 0)
    if current >= BACKUP_INTERVAL_STEP:
        await config.save_system_config_async({
            "BACKUP_LAST_INTERVAL": current,
            "BACKUP_INTERVAL": 0,
        })
        return False, 0

    last_value = int(getattr(config, "BACKUP_LAST_INTERVAL", 0) or 0)
    if last_value < BACKUP_INTERVAL_STEP:
        last_value = int(config.DEFAULT_CONFIG.get("BACKUP_INTERVAL", 300))
    last_value = _normalize_interval(last_value)
    last_value = max(last_value, BACKUP_INTERVAL_STEP)

    await config.save_system_config_async({
        "BACKUP_INTERVAL": last_value,
        "BACKUP_LAST_INTERVAL": last_value,
    })
    return True, last_value


def _get_auto_interval_label(lang: str) -> str:
    current = int(getattr(config, "BACKUP_INTERVAL", 0) or 0)
    return _format_interval_human(current, lang)


def _get_timer_settings_text(lang: str) -> str:
    current = _get_auto_interval_label(lang)
    return get_text("backup_timer_settings_text", lang, current=current)


def _get_backup_delete_menu_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=get_text("btn_backup_traffic", lang), callback_data="open_traffic_backups"),
                InlineKeyboardButton(text=get_text("btn_backup_config", lang), callback_data="open_config_backups"),
            ],
            [
                InlineKeyboardButton(text=get_text("btn_backup_logs", lang), callback_data="open_logs_backups"),
                InlineKeyboardButton(text=get_text("btn_backup_nodes", lang), callback_data="open_nodes_backups"),
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_backup_delete_all", lang),
                    callback_data="confirm_delete_all_backups",
                    style="danger",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_back", lang), callback_data="back_to_backups_main", style="primary"
                ),
            ],
        ]
    )


def _get_delete_all_confirm_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=get_text("btn_confirm", lang), callback_data="do_delete_all_backups"),
                InlineKeyboardButton(text=get_text("btn_cancel", lang), callback_data="open_backup_delete_menu"),
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_back", lang), callback_data="open_backup_delete_menu", style="primary"
                ),
            ],
        ]
    )


def _delete_all_backups() -> int:
    deleted = 0
    for kind in BACKUP_TYPES:
        for path in _list_backup_files(kind):
            try:
                os.remove(path)
                deleted += 1
            except Exception as exc:
                logging.error(f"Failed to delete backup file {path}: {exc}")
    return deleted


def _restore_backup_file(backup_type: str, filepath: str) -> bool:
    if backup_type == "traffic":
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        backup_rx = int(data.get("rx", 0))
        backup_tx = int(data.get("tx", 0))
        counters = psutil.net_io_counters()
        from modules import traffic as traffic_module
        traffic_module.TRAFFIC_OFFSET["rx"] = backup_rx - counters.bytes_recv
        traffic_module.TRAFFIC_OFFSET["tx"] = backup_tx - counters.bytes_sent
        # Manual restore uses bot-restart accounting (counters not reset), not server-reboot mode
        traffic_module.IS_SERVER_REBOOT = False
        traffic_module.save_backup_file(backup_rx, backup_tx)
        return True

    if backup_type == "config":
        restore_archive(filepath, backup_type, config.CONFIG_DIR)
        config.load_system_config()
        config.load_keyboard_config()
        core_utils.load_alerts_config()
        core_utils.load_services_config()
        i18n_module.load_user_settings()
        return True

    if backup_type in ("logs", "nodes"):
        restore_archive(filepath, backup_type, config.LOG_DIR if backup_type == "logs" else config.CONFIG_DIR)
        return True

    return False


async def _send_backup_file_to_chat(callback: types.CallbackQuery, backup_type: str, file_path: str | None):
    if not file_path or file_path not in _list_backup_files(backup_type):
        return

    lang = get_user_lang(callback.from_user.id)
    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
        with os.fdopen(os.open(file_path, flags), "rb") as f:
            payload = f.read()
        doc = BufferedInputFile(payload, filename=os.path.basename(file_path))
        caption = get_text("backup_file_sent_caption", lang, backup_type=backup_type)
        await callback.bot.send_document(chat_id=config.ADMIN_USER_ID, document=doc,
                                         caption=caption, protect_content=True)
    except Exception:
        logging.exception("Failed to send backup file to owner")
        await callback.message.answer(get_text("error_internal", lang))


def _format_file_size(size_bytes: int) -> str:
    units = ["B", "KiB", "MiB", "GiB"]
    value = float(max(0, size_bytes))
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} {unit}"
        value /= 1024
    return f"{int(size_bytes)} B"


def _format_backup_line(path: str, lang: str, backup_type: str) -> str:
    if backup_type == "traffic":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        date_str = data.get("date", "Unknown")
        rx = format_traffic(data.get("rx", 0), lang)
        tx = format_traffic(data.get("tx", 0), lang)
        return f"📂 <b>{date_str}</b>\n└ ⬇️{rx} | ⬆️{tx}"

    ts = datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d %H:%M:%S")
    size = _format_file_size(os.path.getsize(path))
    return f"📦 <b>{ts}</b>\n└ {size}"


def start_background_tasks(_bot) -> list[asyncio.Task]:
    task = asyncio.create_task(periodic_backups_task(), name="GenericBackups")
    return [task]


async def periodic_backups_task():
    elapsed = 0
    while True:
        await asyncio.sleep(5)
        interval = int(getattr(config, "BACKUP_INTERVAL", 0) or 0)
        if interval < BACKUP_INTERVAL_STEP:
            elapsed = 0
            continue

        elapsed += 5
        if elapsed >= interval:
            elapsed = 0
            for backup_type in ("traffic", "config", "logs", "nodes"):
                try:
                    await asyncio.to_thread(_create_backup_file, backup_type)
                except Exception as exc:
                    logging.error(f"Auto-backup failed for {backup_type}: {exc}")


def get_button() -> KeyboardButton:
    return KeyboardButton(text=get_text(BUTTON_KEY, config.DEFAULT_LANGUAGE))


def register_handlers(dp: Dispatcher):
    dp.message(I18nFilter(BUTTON_KEY))(backups_main_menu_handler)
    dp.callback_query(F.data == "back_to_backups_main")(backups_main_menu_callback)
    dp.callback_query(F.data == "close_backups_menu")(close_menu_handler)
    dp.callback_query(F.data == "open_traffic_backups")(traffic_backup_ui_handler)
    dp.callback_query(F.data == "open_config_backups")(config_backup_ui_handler)
    dp.callback_query(F.data == "open_logs_backups")(logs_backup_ui_handler)
    dp.callback_query(F.data == "open_nodes_backups")(nodes_backup_ui_handler)
    dp.callback_query(F.data == "create_traffic_backup")(create_traffic_backup_handler)
    dp.callback_query(F.data == "create_backup_config")(create_config_backup_handler)
    dp.callback_query(F.data == "create_backup_logs")(create_logs_backup_handler)
    dp.callback_query(F.data == "create_backup_nodes")(create_nodes_backup_handler)
    dp.callback_query(F.data == "open_backup_delete_menu")(open_backup_delete_menu_handler)
    dp.callback_query(F.data == "confirm_delete_all_backups")(confirm_delete_all_backups_handler)
    dp.callback_query(F.data == "do_delete_all_backups")(do_delete_all_backups_handler)
    dp.callback_query(F.data == "open_backup_timer_settings")(backup_timer_settings_handler)
    dp.callback_query(F.data == "backup_interval_inc")(backup_interval_inc_handler)
    dp.callback_query(F.data == "backup_interval_dec")(backup_interval_dec_handler)
    dp.callback_query(F.data == "backup_interval_reset")(backup_interval_reset_handler)
    dp.callback_query(F.data == "backup_toggle_enabled")(backup_toggle_enabled_handler)
    dp.callback_query(F.data == "backup_interval_noop")(backup_interval_noop_handler)
    dp.callback_query(F.data.startswith("archive:"))(archive_action)


def _archive_ref(path):
    stat = os.stat(path, follow_symlinks=False)
    identity = (path, stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns)
    return hashlib.sha256(repr(identity).encode()).hexdigest()[:24]


async def archive_action(callback: types.CallbackQuery):
    uid = callback.from_user.id
    lang = get_user_lang(uid)
    if not _is_settings_allowed(uid) or callback.message.chat.id != uid:
        await callback.answer(get_text("access_denied_generic", lang), show_alert=True)
        return
    _, stage, action, kind, ref = callback.data.split(":")
    if kind not in BACKUP_TYPES or action not in {"send", "restore", "delete"}:
        await callback.answer("⌛ /menu")
        return
    try:
        path = next((p for p in _list_backup_files(kind) if _archive_ref(p) == ref), None)
        if not path:
            await callback.answer("⌛ /menu", show_alert=True)
            return
        if stage == "ask":
            labels = {"send": (f"Отправить в личный чат {uid}", f"Send to private chat {uid}"),
                      "restore": ("Восстановить", "Restore"), "delete": ("Удалить", "Delete")}
            title = labels[action][lang != "ru"]
            markup = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text=get_text("btn_confirm", lang),
                                     callback_data=f"archive:do:{action}:{kind}:{ref}"),
                InlineKeyboardButton(text=get_text("btn_cancel", lang), callback_data=f"open_{kind}_backups"),
            ]])
            await callback.message.edit_text(f"{title} — {os.path.basename(path)}?", reply_markup=markup,
                                             parse_mode=None)
            await callback.answer()
            return
        if stage != "do":
            return
        if action == "delete":
            os.remove(path)
            await callback.answer(get_text("backup_deleted", lang))
        elif action == "send":
            await callback.answer()
            await _send_backup_file_to_chat(callback, kind, path)
        else:
            if not await asyncio.to_thread(_restore_backup_file, kind, path):
                raise ValueError("Unsupported backup")
            if kind == "config":
                await core_utils.migrate_node_preferences()
            await callback.answer(get_text("backup_restored", lang), show_alert=True)
    except Exception:
        logging.exception("Archive operation failed")
        await callback.answer(get_text("error_internal", lang), show_alert=True)
    await _show_backup_ui(callback, kind)


async def backups_main_menu_handler(message: types.Message):
    """Entry to backups main menu (via reply button)"""
    user_id = message.from_user.id
    chat_id = message.chat.id
    lang = get_user_lang(user_id)

    if not _is_settings_allowed(user_id):
        await send_access_denied_message(message.bot, user_id, chat_id, "manage_users")
        return

    text = _get_backups_menu_text(lang)
    kb = get_backups_menu_keyboard(lang, get_text("backup_interval_value", lang, value=_get_auto_interval_label(lang)))

    sent_msg = await message.answer(text, reply_markup=kb, parse_mode="HTML")
    LAST_MESSAGE_IDS.setdefault(user_id, {})["backups_menu"] = sent_msg.message_id


async def backups_main_menu_callback(callback: types.CallbackQuery):
    """Return to backups main menu (Back button)"""
    if not _is_settings_allowed(callback.from_user.id):
        await callback.answer()
        return
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    text = _get_backups_menu_text(lang)
    kb = get_backups_menu_keyboard(lang, get_text("backup_interval_value", lang, value=_get_auto_interval_label(lang)))
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")


async def backup_interval_inc_handler(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not _is_settings_allowed(user_id):
        await callback.answer(get_text("access_denied_generic", lang), show_alert=True)
        return

    new_value = await _adjust_backup_interval(1)
    await callback.answer(get_text("backup_interval_changed", lang, value=_format_interval_human(new_value, lang)))
    await _refresh_timer_settings(callback)


async def backup_interval_dec_handler(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not _is_settings_allowed(user_id):
        await callback.answer(get_text("access_denied_generic", lang), show_alert=True)
        return

    new_value = await _adjust_backup_interval(-1)
    if new_value < BACKUP_INTERVAL_STEP:
        await callback.answer(get_text("backup_interval_disabled_notice", lang))
    else:
        await callback.answer(get_text("backup_interval_changed", lang, value=_format_interval_human(new_value, lang)))
    await _refresh_timer_settings(callback)


async def _refresh_timer_settings(callback: types.CallbackQuery):
    """Re-render the timer settings view without re-checking auth."""
    lang = get_user_lang(callback.from_user.id)
    text = _get_timer_settings_text(lang)
    kb = get_backup_timer_settings_keyboard(lang, _is_autobackup_enabled())
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")


async def backup_timer_settings_handler(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not _is_settings_allowed(user_id):
        await callback.answer(get_text("access_denied_generic", lang), show_alert=True)
        return
    await _refresh_timer_settings(callback)


async def backup_toggle_enabled_handler(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not _is_settings_allowed(user_id):
        await callback.answer(get_text("access_denied_generic", lang), show_alert=True)
        return

    enabled, value = await _toggle_autobackup()
    if enabled:
        await callback.answer(get_text("backup_toggle_enabled_toast", lang, value=_format_interval_human(value, lang)))
    else:
        await callback.answer(get_text("backup_toggle_disabled_toast", lang))
    await _refresh_timer_settings(callback)


async def backup_interval_noop_handler(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    current = int(getattr(config, "BACKUP_INTERVAL", 0) or 0)
    if current < BACKUP_INTERVAL_STEP:
        await callback.answer(get_text("backup_interval_disabled_notice", lang), show_alert=True)
        return

    await callback.answer(
        get_text("backup_next_due_alert", lang, value=_format_interval_human(current, lang)),
        show_alert=True,
    )


async def backup_interval_reset_handler(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not _is_settings_allowed(user_id):
        await callback.answer(get_text("access_denied_generic", lang), show_alert=True)
        return

    default_interval = int(config.DEFAULT_CONFIG.get("BACKUP_INTERVAL", 300))
    was_enabled = _is_autobackup_enabled()
    # Reset interval value but preserve enabled/disabled state
    payload: dict = {"BACKUP_LAST_INTERVAL": default_interval}
    payload["BACKUP_INTERVAL"] = default_interval if was_enabled else 0
    await config.save_system_config_async(payload)
    await callback.answer(
        get_text("backup_interval_reset_done", lang, value=_format_interval_human(default_interval, lang))
    )
    await _refresh_timer_settings(callback)


async def open_backup_delete_menu_handler(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not _is_settings_allowed(user_id):
        await callback.answer(get_text("access_denied_generic", lang), show_alert=True)
        return

    text = get_text("backup_delete_menu_text", lang)
    kb = _get_backup_delete_menu_keyboard(lang)
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")


async def confirm_delete_all_backups_handler(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not _is_settings_allowed(user_id):
        await callback.answer(get_text("access_denied_generic", lang), show_alert=True)
        return

    text = get_text("backup_delete_all_confirm_text", lang)
    kb = _get_delete_all_confirm_keyboard(lang)
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")


async def do_delete_all_backups_handler(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not _is_settings_allowed(user_id):
        await callback.answer(get_text("access_denied_generic", lang), show_alert=True)
        return

    deleted = await asyncio.to_thread(_delete_all_backups)
    await callback.answer(get_text("backup_delete_all_done", lang, count=deleted), show_alert=True)
    await open_backup_delete_menu_handler(callback)


async def _show_backup_ui(callback: types.CallbackQuery, backup_type: str):
    if backup_type not in BACKUP_TYPES:
        await callback.answer("Unknown backup type", show_alert=True)
        return

    user_id = callback.from_user.id
    if not _is_settings_allowed(user_id):
        await callback.answer(get_text("access_denied_generic", get_user_lang(user_id)), show_alert=True)
        return

    lang = get_user_lang(user_id)
    auto_interval = _get_auto_interval_label(lang)
    backups = _list_backup_files(backup_type)
    cfg = BACKUP_TYPES[backup_type]
    header = get_text(cfg["title_key"], lang)
    explanation = get_text(cfg["explanation_key"], lang, auto_interval=auto_interval)
    text = f"{header}\n{explanation}"

    buttons = []

    if not backups:
        text += f"\n{get_text('no_backups', lang)}"
    else:
        text += "\n"
        for backup_path in backups:
            try:
                ref = _archive_ref(backup_path)
                text += _format_backup_line(backup_path, lang, backup_type) + "\n"
                buttons.append(
                    [
                        InlineKeyboardButton(
                            text="📤", callback_data=f"archive:ask:send:{backup_type}:{ref}",
                        ),
                        InlineKeyboardButton(
                            text=f"♻️ {get_text('btn_restore_backup', lang)}",
                            callback_data=f"archive:ask:restore:{backup_type}:{ref}",
                        ),
                        InlineKeyboardButton(
                            text=f"🗑 {get_text('btn_delete', lang)}",
                            callback_data=f"archive:ask:delete:{backup_type}:{ref}",
                        ),
                    ]
                )
            except Exception as exc:
                logging.debug(f"Failed to render backup line for {backup_path}: {exc}")

    buttons.insert(
        0,
        [
            InlineKeyboardButton(
                text=get_text("btn_create_backup", lang),
                callback_data=cfg["create_callback"],
            )
        ],
    )
    buttons.append(
        [
            InlineKeyboardButton(
                text=f"{get_text('btn_back', lang)}", callback_data="back_to_backups_main", style="primary"
            )
        ]
    )

    await callback.message.edit_text(
        text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), parse_mode="HTML"
    )


async def traffic_backup_ui_handler(callback: types.CallbackQuery):
    await _show_backup_ui(callback, "traffic")


async def config_backup_ui_handler(callback: types.CallbackQuery):
    await _show_backup_ui(callback, "config")


async def logs_backup_ui_handler(callback: types.CallbackQuery):
    await _show_backup_ui(callback, "logs")


async def nodes_backup_ui_handler(callback: types.CallbackQuery):
    await _show_backup_ui(callback, "nodes")


async def _create_backup_and_refresh(callback: types.CallbackQuery, backup_type: str):
    user_id = callback.from_user.id
    if not _is_settings_allowed(user_id):
        await callback.answer(get_text("access_denied_generic", get_user_lang(user_id)), show_alert=True)
        return

    try:
        created_path = await asyncio.to_thread(_create_backup_file, backup_type)
        if not created_path:
            raise ValueError("No backup created")
    except Exception:
        logging.exception("Failed to create %s backup", backup_type)
        message = "Не удалось создать резервную копию" if get_user_lang(user_id) == "ru" else "Backup failed"
        await callback.answer(message, show_alert=True)
        return
    await callback.answer(get_text("backup_created", get_user_lang(user_id)))
    await _show_backup_ui(callback, backup_type)


async def create_traffic_backup_handler(callback: types.CallbackQuery):
    await _create_backup_and_refresh(callback, "traffic")


async def create_config_backup_handler(callback: types.CallbackQuery):
    await _create_backup_and_refresh(callback, "config")


async def create_logs_backup_handler(callback: types.CallbackQuery):
    await _create_backup_and_refresh(callback, "logs")


async def create_nodes_backup_handler(callback: types.CallbackQuery):
    await _create_backup_and_refresh(callback, "nodes")


async def close_menu_handler(callback: types.CallbackQuery):
    await callback.answer()
    try:
        await callback.message.delete()
    except Exception as exc:
        logging.debug("Unable to delete backup menu message: %s", exc)
