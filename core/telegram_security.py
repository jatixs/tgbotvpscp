"""Private control plane and short-lived Telegram keyboard references."""
import asyncio
import secrets
import sys
import time
from collections import OrderedDict

from aiogram.types import CallbackQuery


async def private_chat(handler, event, data):
    message = event.message if isinstance(event, CallbackQuery) else event
    sender = event.from_user
    if not (sender and message and message.chat.type == "private" and message.chat.id == sender.id):
        if isinstance(event, CallbackQuery):
            await event.answer()
        return
    return await handler(event, data)


class ControlPanel:
    """Only opaque, user-bound references leave the process for administrative actions."""

    def __init__(self):
        self.actions = OrderedDict()
        self.dispatcher = None
        self.expiry = {}

    @staticmethod
    def persistent(value):
        # Long-lived, non-secret controls have their own handler checks.
        return value in {
            "cmd_memstats",
            "selftest_refresh",
            "master_billing_menu",
            "master_billing_forecast",
            "master_billing_change_amount",
            "master_billing_change_currency",
            "master_billing_change_period",
            "master_billing_shift_date",
        } or value.startswith("alert_reply_")

    @staticmethod
    def reusable(value):
        # Opaque, user-bound popup/prompt controls that leave the current keyboard in place.
        return value.startswith((
            "billing_forecast_",
            "billing_change_amount_",
            "billing_shift_date_",
        ))

    def issue(self, uid, value):
        now = time.monotonic()
        while self.actions and (len(self.actions) >= 16384 or next(iter(self.actions.values()))[0] <= now):
            self.actions.popitem(last=False)
        key = "ui:" + secrets.token_urlsafe(18)
        self.actions[key] = (now + 300, uid, value)
        return key

    def expire_dialog(self, uid, state):
        self.expiry.pop(uid, None)
        asyncio.create_task(state.clear())

    def revoke(self, uid):
        timer = self.expiry.pop(uid, None)
        if timer:
            timer.cancel()
        for key in [key for key, entry in self.actions.items() if entry[1] == uid]:
            self.actions.pop(key, None)

    def resolve(self, uid, key):
        now = time.monotonic()
        entry = self.actions.get(key)
        if not entry or entry[1] != uid or entry[0] <= now:
            return None
        value = entry[2]
        if self.reusable(value):
            self.actions[key] = (now + 300, uid, value)
        else:
            self.actions.pop(key)
        return value

    async def outgoing(self, make_request, bot, method):
        markup = getattr(method, "reply_markup", None)
        if getattr(markup, "inline_keyboard", None) and any(
            button.callback_data for row in markup.inline_keyboard for button in row
        ):
            uid = int(method.chat_id)
            rows = []
            for row in markup.inline_keyboard:
                buttons = []
                for button in row:
                    value = button.callback_data
                    if value and not self.persistent(value) and not value.startswith("ui:"):
                        button = button.model_copy(update={"callback_data": self.issue(uid, value)})
                    buttons.append(button)
                rows.append(buttons)
            method = method.model_copy(update={"reply_markup": markup.model_copy(update={"inline_keyboard": rows})})
        return await make_request(bot, method)

    async def incoming(self, handler, event, data):
        from .auth import is_allowed
        from .config import ADMIN_USER_ID
        from .i18n import get_text as _
        from .i18n import get_user_lang

        uid = event.from_user.id
        callback = isinstance(event, CallbackQuery)
        if callback:
            raw = event.data or ""
            value = raw if self.persistent(raw) else self.resolve(uid, raw)
            if not value:
                await event.answer(_("menu_button_expired", get_user_lang(uid)), show_alert=True)
                return
            event = event.model_copy(update={"data": value}).as_(event.bot)
        state = data.get("state")
        active = data.get("raw_state")
        allowed = is_allowed(uid, "menu")
        if active:
            group = active.partition(":")[0]
            required = {"GenerateVlessStates": "generate_vless", "ManageUsersStates": "manage_users",
                        "AddNodeStates": "nodes"}.get(group)
            if not allowed or not (is_allowed(uid, required) if required else uid == ADMIN_USER_ID):
                await state.clear()
                data["raw_state"] = None
                if callback:
                    await event.answer(_("menu_button_expired", get_user_lang(uid)))
                return
        if not allowed:
            if callback and not value.startswith("set_lang_"):
                await event.answer()
                return
            if not callback and (event.text or "").partition(" ")[0].partition("@")[0] not in {"/start", "/menu"}:
                return
        try:
            return await handler(event, data)
        finally:
            if state:
                timer = self.expiry.pop(uid, None)
                if timer:
                    timer.cancel()
                if await state.get_state() or await state.get_data():
                    self.expiry[uid] = asyncio.get_running_loop().call_later(300, self.expire_dialog, uid, state)


panel = ControlPanel()


async def revoke_context(uid, bot):
    panel.revoke(uid)
    dispatcher = panel.dispatcher
    if dispatcher and bot:
        await dispatcher.fsm.get_context(bot=bot, chat_id=uid, user_id=uid).clear()
    web = sys.modules.get("core.web.auth")
    if web:
        for key, session in list(web.SERVER_SESSIONS.items()):
            if int(session.get("id", 0)) == uid:
                web.SERVER_SESSIONS.pop(key, None)
        web._save_sessions_to_disk()
