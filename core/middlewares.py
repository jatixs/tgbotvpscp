import logging
import time
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from typing import Any

from aiogram import BaseMiddleware, Bot
from aiogram.types import CallbackQuery, Message

from .i18n import _, get_user_lang
from .utils import anonymize_user

THROTTLE_TIME = 5
THROTTLE_STATE_TTL = 3600
MAX_TRACKED_THROTTLE_USERS = 20_000
THROTTLE_CLEANUP_INTERVAL = 60
user_last_action_info: dict[int, tuple[float, str | None]] = {}
user_throttle_warning_time: dict[int, float] = {}
_last_throttle_cleanup = 0.0


def _cleanup_throttle_state(now: float) -> None:
    global _last_throttle_cleanup
    if (
        now - _last_throttle_cleanup < THROTTLE_CLEANUP_INTERVAL
        and len(user_last_action_info) < MAX_TRACKED_THROTTLE_USERS
    ):
        return
    _last_throttle_cleanup = now
    stale_users = [
        user_id
        for user_id, (timestamp, _action) in user_last_action_info.items()
        if now - timestamp > THROTTLE_STATE_TTL
    ]
    for user_id in stale_users:
        user_last_action_info.pop(user_id, None)
        user_throttle_warning_time.pop(user_id, None)
    overflow = len(user_last_action_info) - MAX_TRACKED_THROTTLE_USERS
    if overflow > 0:
        oldest_users = sorted(
            user_last_action_info,
            key=lambda user_id: user_last_action_info[user_id][0],
        )[:overflow]
        for user_id in oldest_users:
            user_last_action_info.pop(user_id, None)
            user_throttle_warning_time.pop(user_id, None)


class SpamThrottleMiddleware(BaseMiddleware):

    async def __call__(
        self,
        handler: Callable[[Message | CallbackQuery, dict[str, Any]], Awaitable[Any]],
        event: Message | CallbackQuery,
        data: dict[str, Any],
    ) -> Any:
        user_id = event.from_user.id
        username = event.from_user.username
        current_time = time.time()
        _cleanup_throttle_state(current_time)
        bot: Bot = data["bot"]
        user_log_str = anonymize_user(user_id, username)
        current_action_key: str | None = None
        if isinstance(event, Message):
            current_action_key = event.text
        elif isinstance(event, CallbackQuery):
            current_action_key = event.data
        last_timestamp, last_action_key = user_last_action_info.get(user_id, (0, None))
        last_warning_time = user_throttle_warning_time.get(user_id, 0)
        is_throttled = (
            current_time - last_timestamp < THROTTLE_TIME
            and current_action_key is not None
            and (current_action_key == last_action_key)
        )
        if is_throttled:
            logging.info(
                f"Throttling active for {user_log_str}. Action: '{current_action_key}'. Diff: "
                f"{current_time - last_timestamp:.2f}s"
            )
            lang = get_user_lang(user_id)
            if last_warning_time <= last_timestamp:
                try:
                    timeout_message = _("throttle_message", lang, seconds=THROTTLE_TIME)
                    if isinstance(event, CallbackQuery):
                        await event.answer(timeout_message, show_alert=True)
                    elif isinstance(event, Message):
                        await bot.send_message(event.chat.id, timeout_message)
                    user_throttle_warning_time[user_id] = current_time
                except Exception as e:
                    logging.warning(
                        f"Failed to send throttling warning to {user_log_str}: {e}"
                    )
            if isinstance(event, Message):
                try:
                    await event.delete()
                except Exception as exc:
                    logging.debug("Could not delete throttled message: %s", exc)
            elif (
                isinstance(event, CallbackQuery) and last_warning_time > last_timestamp
            ):
                try:
                    await event.answer()
                except Exception as exc:
                    logging.debug("Could not acknowledge throttled callback: %s", exc)
            return
        user_last_action_info[user_id] = (current_time, current_action_key)
        return await handler(event, data)


class AutoDeleteMessageMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[Message, dict[str, Any]], Awaitable[Any]],
        event: Message,
        data: dict[str, Any],
    ) -> Any:
        response = await handler(event, data)
        try:
            await event.delete()
        except Exception:
            logging.debug("Unable to delete handled message", exc_info=True)
        return response


class CallbackTTLMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[CallbackQuery, dict[str, Any]], Awaitable[Any]],
        event: CallbackQuery,
        data: dict[str, Any],
    ) -> Any:
        if event.data in ["selftest_refresh", "cmd_memstats"] or str(event.data).startswith("alert_reply_"):
            return await handler(event, data)
        if str(event.data).startswith(("do_bot_update_agent:", "do_bot_update_nodes:")):
            # The one-use update plan enforces its own expiry.
            return await handler(event, data)

        if event.message and event.message.date:
            now = datetime.now(timezone.utc)
            # Use edit_date if available so the timer resets on every menu update!
            msg_date = event.message.edit_date or event.message.date

            if isinstance(msg_date, int) or isinstance(msg_date, float):
                msg_date = datetime.fromtimestamp(msg_date, tz=timezone.utc)
            elif msg_date.tzinfo is None:
                msg_date = msg_date.replace(tzinfo=timezone.utc)

            if (now - msg_date).total_seconds() > 30:
                lang = get_user_lang(event.from_user.id)
                try:
                    await event.answer(_("callback_stale", lang), show_alert=True)
                except Exception:
                    logging.debug("Unable to acknowledge stale callback", exc_info=True)
                try:
                    await event.message.delete()
                except Exception:
                    logging.debug("Unable to delete stale keyboard", exc_info=True)
                return
        return await handler(event, data)
