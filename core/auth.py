import logging
import os
import urllib.parse

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from argon2 import PasswordHasher

from . import config
from .config import (
    ADMIN_USER_ID,
    ADMIN_USERNAME,
    INSTALL_MODE,
    get_bot_config_sync,
    set_bot_config_sync,
)
from .i18n import _, log_text
from .messaging import delete_previous_message
from .shared_state import ALLOWED_USERS, LAST_MESSAGE_IDS, USER_NAMES
from .utils import escape_html


def build_user_record(group: str, p_hash=None) -> dict:
    return {"group": group, "password_hash": p_hash}


def load_users():
    try:
        ALLOWED_USERS.clear()
        USER_NAMES.clear()
        data = get_bot_config_sync("users", {})
        if data:
            for user in data.get("allowed_users", []):
                uid = int(user["id"])
                group = user.get("group", "users")
                password_hash = user.get("password_hash", None)
                ALLOWED_USERS[uid] = {"group": group, "password_hash": password_hash}
            USER_NAMES.update(data.get("user_names", {}))
        else:
            logging.info("Users config empty. Initializing.")
        if ADMIN_USER_ID not in ALLOWED_USERS:
            logging.info(f"Main admin ID {ADMIN_USER_ID} not found, adding.")
            initial_pass = os.environ.get("TG_WEB_INITIAL_PASSWORD")
            if initial_pass:
                logging.info("Using generated password.")
                ph = PasswordHasher()
                p_hash = ph.hash(initial_pass)
            else:
                logging.warning("No initial web password configured; password login remains disabled until reset.")
                p_hash = None
            ALLOWED_USERS[ADMIN_USER_ID] = {"group": "admins", "password_hash": p_hash}
            USER_NAMES[str(ADMIN_USER_ID)] = _(
                "default_admin_name", config.DEFAULT_LANGUAGE
            )
            save_users()
        elif isinstance(ALLOWED_USERS[ADMIN_USER_ID], str):
            ALLOWED_USERS[ADMIN_USER_ID] = build_user_record("admins")
        logging.info(log_text("users_loaded", count=len(ALLOWED_USERS)))
    except Exception as e:
        logging.error(f"Critical error loading users: {e}", exc_info=True)
        ALLOWED_USERS[ADMIN_USER_ID] = build_user_record("admins")
        save_users()


def save_users():
    try:
        user_names_to_save = {str(k): v for k, v in USER_NAMES.items()}
        allowed_users_to_save = []
        for uid, data in ALLOWED_USERS.items():
            if isinstance(data, str):
                group = data
                p_hash = None
            else:
                group = data.get("group", "users")
                p_hash = data.get("password_hash")
            allowed_users_to_save.append(
                {"id": int(uid), "group": group, "password_hash": p_hash}
            )
        data = {
            "allowed_users": allowed_users_to_save,
            "user_names": user_names_to_save,
        }
        set_bot_config_sync("users", data)
    except Exception as e:
        logging.error(f"Error saving users: {e}", exc_info=True)


async def load_users_async():
    try:
        ALLOWED_USERS.clear()
        USER_NAMES.clear()
        data = await config.get_bot_config("users", {})
        if data:
            for user in data.get("allowed_users", []):
                uid = int(user["id"])
                group = user.get("group", "users")
                password_hash = user.get("password_hash", None)
                ALLOWED_USERS[uid] = {"group": group, "password_hash": password_hash}
            USER_NAMES.update(data.get("user_names", {}))
        else:
            logging.info("Users config empty. Initializing.")
        if ADMIN_USER_ID not in ALLOWED_USERS:
            logging.info(f"Main admin ID {ADMIN_USER_ID} not found, adding.")
            initial_pass = os.environ.get("TG_WEB_INITIAL_PASSWORD")
            if initial_pass:
                logging.info("Using generated password.")
                ph = PasswordHasher()
                p_hash = ph.hash(initial_pass)
            else:
                logging.warning("No initial web password configured; password login remains disabled until reset.")
                p_hash = None
            ALLOWED_USERS[ADMIN_USER_ID] = {"group": "admins", "password_hash": p_hash}
            USER_NAMES[str(ADMIN_USER_ID)] = _(
                "default_admin_name", config.DEFAULT_LANGUAGE
            )
            await save_users_async()
        elif isinstance(ALLOWED_USERS[ADMIN_USER_ID], str):
            ALLOWED_USERS[ADMIN_USER_ID] = build_user_record("admins")
        logging.info(log_text("users_loaded", count=len(ALLOWED_USERS)))
    except Exception as e:
        logging.error(f"Critical error loading users: {e}", exc_info=True)
        ALLOWED_USERS[ADMIN_USER_ID] = build_user_record("admins")
        await save_users_async()


async def save_users_async():
    try:
        user_names_to_save = {str(k): v for k, v in USER_NAMES.items()}
        allowed_users_to_save = []
        for uid, data in ALLOWED_USERS.items():
            if isinstance(data, str):
                group = data
                p_hash = None
            else:
                group = data.get("group", "users")
                p_hash = data.get("password_hash")
            allowed_users_to_save.append(
                {"id": int(uid), "group": group, "password_hash": p_hash}
            )
        data = {
            "allowed_users": allowed_users_to_save,
            "user_names": user_names_to_save,
        }
        await config.set_bot_config("users", data)
    except Exception as e:
        logging.error(f"Error saving users: {e}", exc_info=True)


def is_allowed(user_id, command=None):
    if user_id not in ALLOWED_USERS:
        return False
    user_data = ALLOWED_USERS[user_id]
    user_group = (
        user_data if isinstance(user_data, str) else user_data.get("group", "users")
    )
    user_commands = [
        "start",
        "menu",
        "back_to_menu",
        "uptime",
        "traffic",
        "selftest",
        "get_id",
        "get_id_inline",
        "notifications_menu",
        "toggle_alert_resources",
        "toggle_alert_logins",
        "toggle_alert_bans",
        "alert_downtime_stub",
        "language",
        "settings",
        "backups",
        "services",
        # BUTTON_KEY aliases used by modules
        "btn_uptime",
        "btn_traffic",
        "btn_selftest",
        "btn_notifications",
        "btn_backups",
    ]
    admin_only_commands = [
        "manage_users",
        "generate_vless",
        "speedtest",
        "top",
        "updatexray",
        "adduser",
        "add_user",
        "delete_user",
        "set_group",
        "change_group",
        "back_to_manage_users",
        "back_to_delete_users",
        "nodes",
        "node_add_new",
        "nodes_list_refresh",
        "enable_services",
        # BUTTON_KEY aliases used by modules
        "btn_users",
        "btn_speedtest",
        "btn_top",
        "btn_xray",
        "btn_vless",
        "btn_nodes",
        "btn_services",
    ]
    root_only_commands = [
        "reboot_confirm",
        "reboot",
        "fail2ban",
        "sshlog",
        "logs",
        "restart",
        "update",
        "optimize",
        # BUTTON_KEY aliases used by modules
        "btn_sshlog",
        "btn_fail2ban",
        "btn_logs",
        "btn_update",
        "btn_restart",
        "btn_reboot",
        "btn_optimize",
    ]
    if command in user_commands:
        return True
    is_admin_group = user_id == ADMIN_USER_ID or user_group == "admins"
    if command in admin_only_commands:
        return is_admin_group
    if command in root_only_commands:
        if INSTALL_MODE == "root" and is_admin_group:
            return True
        return False
    if command and (
        command.startswith("delete_user_")
        or command.startswith("request_self_delete_")
        or command.startswith("confirm_self_delete_")
        or command.startswith("select_user_change_group_")
        or command.startswith("set_group_")
        or command.startswith("node_select_")
        or command.startswith("node_delete_")
        or command.startswith("node_cmd_")
    ):
        return is_admin_group
    return False


async def refresh_user_names(bot: Bot):
    needs_save = False
    user_ids_to_check = list(ALLOWED_USERS.keys())
    lang = config.DEFAULT_LANGUAGE
    new_user_prefix = _("default_new_user_name", lang, uid="").split("_")[0]
    id_user_prefix = _("default_id_user_name", lang, uid="").split(" ")[0]
    admin_name_default = _("default_admin_name", lang).casefold()
    for uid in user_ids_to_check:
        uid_str = str(uid)
        current_name = USER_NAMES.get(uid_str)
        should_refresh = (
            not current_name
            or current_name.startswith(new_user_prefix)
            or current_name.startswith(id_user_prefix)
            or (uid == ADMIN_USER_ID and current_name.casefold() == admin_name_default)
        )
        if should_refresh:
            new_name = _("default_id_user_name", lang, uid=uid)
            try:
                chat = await bot.get_chat(uid)
                fetched_name = chat.first_name or chat.username
                if fetched_name:
                    new_name = escape_html(fetched_name)
                if current_name != new_name:
                    USER_NAMES[uid_str] = new_name
                    needs_save = True
            except TelegramBadRequest as e:
                if (
                    "chat not found" in str(e).lower()
                    or "bot was blocked by the user" in str(e).lower()
                ):
                    if current_name != new_name:
                        USER_NAMES[uid_str] = new_name
                        needs_save = True
                else:
                    logging.error(f"API error while updating name {uid}: {e}")
            except Exception as e:
                logging.error(f"Error updating name {uid}: {e}")
    if needs_save:
        await save_users_async()


async def get_user_name(bot: Bot, user_id: int) -> str:
    uid_str = str(user_id)
    cached_name = USER_NAMES.get(uid_str)
    lang = config.DEFAULT_LANGUAGE
    try:
        from .i18n import get_user_lang

        lang = get_user_lang(user_id)
    except ImportError as exc:
        logging.debug("User language support unavailable while naming user %s: %s", user_id, exc)
    except Exception as exc:
        logging.debug("Could not resolve language for user %s: %s", user_id, exc)
    new_user_prefix = _("default_new_user_name", lang, uid="").split("_")[0]
    id_user_prefix = _("default_id_user_name", lang, uid="").split(" ")[0]
    if (
        cached_name
        and (not cached_name.startswith(new_user_prefix))
        and (not cached_name.startswith(id_user_prefix))
    ):
        return cached_name
    new_name = _("default_id_user_name", lang, uid=user_id)
    try:
        chat = await bot.get_chat(user_id)
        fetched_name = chat.first_name or chat.username
        if fetched_name:
            new_name = escape_html(fetched_name)
            USER_NAMES[uid_str] = new_name
            await save_users_async()
            return new_name
        else:
            if cached_name != new_name:
                USER_NAMES[uid_str] = new_name
                await save_users_async()
            return new_name
    except Exception as e:
        logging.error(f"Error getting name for ID {user_id}: {e}")
        if cached_name != new_name:
            USER_NAMES[uid_str] = new_name
            await save_users_async()
        return new_name


async def send_access_denied_message(
    bot: Bot, user_id: int, chat_id: int, command: str
):
    await delete_previous_message(user_id, command, chat_id, bot)
    lang = config.DEFAULT_LANGUAGE
    try:
        from .i18n import get_user_lang

        lang = get_user_lang(user_id)
    except Exception:
        logging.debug("Unable to determine user language", exc_info=True)
    text_to_send = f"my ID: {user_id}"
    admin_link = ""
    if ADMIN_USERNAME:
        admin_link = (
            f"https://t.me/{ADMIN_USERNAME}?text={urllib.parse.quote(text_to_send)}"
        )
    else:
        admin_link = f"tg://user?id={ADMIN_USER_ID}"
    button_text = _("access_denied_button", lang)
    message_text = _("access_denied_message", lang, user_id=user_id)
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=button_text, url=admin_link)]]
    )
    try:
        sent_message = await bot.send_message(
            chat_id, message_text, reply_markup=keyboard, parse_mode="HTML"
        )
        LAST_MESSAGE_IDS.setdefault(user_id, {})[command] = sent_message.message_id
    except Exception as e:
        logging.error(f"Failed to send access denial to user {user_id}: {e}")


def check_user_password(user_id: int, password: str) -> bool:
    from argon2.exceptions import VerifyMismatchError
    user_data = ALLOWED_USERS.get(user_id)
    if not isinstance(user_data, dict):
        return False
    p_hash = user_data.get("password_hash")
    if not p_hash:
        return False
    try:
        ph = PasswordHasher()
        return ph.verify(p_hash, password)
    except VerifyMismatchError:
        return False
    except Exception as e:
        logging.error(f"Error verifying password for {user_id}: {e}")
        return False
