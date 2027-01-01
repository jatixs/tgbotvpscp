import asyncio
import logging
import time
import uuid
from collections.abc import Callable

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from . import config, shared_state
from .i18n import STRINGS, _, get_user_lang
from .shared_state import ALERTS_CONFIG, LAST_MESSAGE_IDS


async def delete_previous_message(user_id: int, command, chat_id: int, bot: Bot):
    try:
        if not isinstance(command, list):
            command = [command]

        user_msgs = LAST_MESSAGE_IDS.get(user_id, {})
        for cmd in command:
            msg_id = user_msgs.get(cmd)
            if msg_id:
                try:
                    await bot.delete_message(chat_id=chat_id, message_id=msg_id)
                except Exception as exc:
                    logging.debug(
                        "Could not delete previous message %s for user %s: %s",
                        msg_id,
                        user_id,
                        exc,
                    )
                user_msgs.pop(cmd, None)
    except Exception as e:
        logging.error(f"Error deleting previous messages: {e}")


async def send_support_message(bot: Bot, user_id: int, lang: str):
    try:
        text = _("start_support_message", lang)
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=_("start_support_button", lang),
                        url="https://yoomoney.ru/to/410011639584793",
                    )
                ]
            ]
        )
        await bot.send_message(
            chat_id=user_id, text=text, reply_markup=keyboard, parse_mode="HTML"
        )
    except Exception as e:
        logging.error(
            f"Failed to send support message to user {user_id}: {e}"
        )


async def _record_web_alert(message_or_func, kwargs, node_token, alert_type, recipients, web_data=None):
    from .web.notification_state import save_notification_history

    try:
        web_text_default = ""
        text_map = {}

        if callable(message_or_func):
            for lang_code in STRINGS.keys():
                try:
                    text_map[lang_code] = message_or_func(lang_code)
                except Exception:
                    logging.debug("Unable to localize alert", exc_info=True)
            web_text_default = text_map.get(config.DEFAULT_LANGUAGE, "")
            if not web_text_default and text_map:
                web_text_default = list(text_map.values())[0]
        else:
            web_text_default = message_or_func
            if kwargs:
                try:
                    web_text_default = web_text_default.format(**kwargs)
                except Exception:
                    logging.debug("Unable to format alert", exc_info=True)

        if web_text_default or text_map:
            source = "node" if node_token else "agent"
            shared_state.WEB_NOTIFICATIONS.appendleft(
                {
                    "id": str(uuid.uuid4()),
                    "text": web_text_default,
                    "text_map": text_map,
                    "time": time.time(),
                    "type": alert_type,
                    "source": source,
                    "data": web_data,
                    "recipients": list(recipients),
                }
            )
            await save_notification_history()
    except Exception as e:
        logging.error(f"Error saving web notification: {e}")


async def send_alert(
    bot: Bot,
    message_or_func: str | Callable[[str], str],
    alert_type: str,
    node_token: str = None,
    web_data: dict | None = None,
    **kwargs,
):
    if not alert_type:
        logging.warning("send_alert called without alert_type")
        return

    from .shared_state import ALLOWED_USERS
    node_id = (web_data or {}).get("node_id")
    if node_token and not node_id:
        from . import nodes_db
        node = await nodes_db.get_node_by_token(node_token)
        if not node:
            return
        node_id = node["id"]
    users_to_alert = []
    for uid, cfg in ALERTS_CONFIG.items():
        is_enabled = cfg.get(alert_type, False)

        if node_token:
            override_key = f"node_{node_id}_{alert_type}"
            if override_key in cfg:
                is_enabled = cfg[override_key]

        if is_enabled and uid in ALLOWED_USERS:
            users_to_alert.append(uid)

    if not users_to_alert:
        return

    await _record_web_alert(message_or_func, kwargs, node_token, alert_type, users_to_alert, web_data)
    for user_id in users_to_alert:
        if user_id not in ALLOWED_USERS:
            continue
        try:
            lang = get_user_lang(user_id)
            text_to_send = (
                message_or_func(lang) if callable(message_or_func) else message_or_func
            )
            if not text_to_send:
                continue
            await bot.send_message(user_id, text_to_send, parse_mode="HTML")
            await asyncio.sleep(0.1)
        except Exception as e:
            logging.error(f"Error sending alert to user {user_id}: {e}")

    try:
        from .web.webpush import send_web_push_for_alert
        asyncio.create_task(
            send_web_push_for_alert(
                user_ids=[uid for uid in users_to_alert if uid in ALLOWED_USERS],
                alert_type=alert_type,
                message_or_func=message_or_func,
                node_token=node_token,
                kwargs=kwargs,
            )
        )
    except Exception as exc:
        logging.error(f"Error initiating web push alert: {exc}")
