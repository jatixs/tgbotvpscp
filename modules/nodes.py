"""
Telegram node management module.
Provides interface (Inline keyboards) for adding, editing, and monitoring nodes directly in chat.
"""
import asyncio
import html
import logging
import math
import os
import shlex
import time
import uuid
from datetime import datetime

from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton

from core import config, nodes_db, shared_state
from core.auth import is_allowed, send_access_denied_message
from core.billing import (
    VALID_PERIOD_MONTHS,
    build_billing_card_text,
    build_billing_forecast_alert,
    detect_provider_by_ip,
    format_billing_amount,
    format_master_display_name,
    normalize_billing_period,
    resolve_master_provider,
)
from core.i18n import I18nFilter, _, get_user_lang, log_text
from core.keyboards import (
    get_back_keyboard,
    get_master_billing_keyboard,
    get_node_billing_keyboard,
    get_node_management_keyboard,
    get_node_service_actions_keyboard,
    get_node_services_keyboard,
    get_nodes_delete_keyboard,
    get_nodes_list_keyboard,
)
from core.messaging import delete_previous_message, send_alert
from core.shared_state import (
    ACTIVE_NODE_SPEEDTESTS,
    LAST_MESSAGE_IDS,
    NODE_TRAFFIC_MONITORS,
)
from core.utils import build_node_uptime_report, format_uptime

BUTTON_KEY = "btn_nodes"
AGENT_START_TIME = time.time()


class AddNodeStates(StatesGroup):
    waiting_for_name = State()


class RenameNodeStates(StatesGroup):
    waiting_for_new_name = State()


class NodeBillingStates(StatesGroup):
    waiting_for_amount = State()
    waiting_for_date_shift = State()


class MasterBillingStates(StatesGroup):
    waiting_for_amount = State()
    waiting_for_date_shift = State()


def _parse_billing_amount(text: str | None) -> float:
    amount = float((text or "").replace(",", "."))
    if not math.isfinite(amount):
        raise ValueError("Non-finite billing amount")
    return amount


def _fmt_billing_amount(amount, currency: str, lang: str, period_months: int = 1) -> str:
    """Format billing amount: None→not-set, 0→free, else '{amount} {currency}{period}'."""
    return format_billing_amount(amount, currency, lang, period_months=period_months)


async def _ensure_node_provider(node_or_obj, token: str | None = None) -> str | None:
    if isinstance(node_or_obj, dict):
        provider = node_or_obj.get("provider_name")
        ip = node_or_obj.get("ip")
    else:
        provider = getattr(node_or_obj, "provider_name", None)
        ip = getattr(node_or_obj, "ip", None)
    if provider:
        return provider
    detected = await detect_provider_by_ip(ip)
    if not detected:
        return None
    try:
        if isinstance(node_or_obj, dict) and token:
            t_hash = nodes_db._get_token_hash(token)
            node_obj = await nodes_db.Node.get_or_none(token_hash=t_hash)
            if node_obj:
                node_obj.provider_name = detected
                node_obj.is_cloud = True
                await node_obj.save(update_fields=["provider_name", "is_cloud"])
            node_or_obj["provider_name"] = detected
        elif not isinstance(node_or_obj, dict):
            node_or_obj.provider_name = detected
            node_or_obj.is_cloud = True
            await node_or_obj.save(update_fields=["provider_name", "is_cloud"])
    except Exception as exc:
        logging.debug("Unable to persist detected provider: %s", exc)
    return detected


def _render_node_billing_text(node_or_obj, lang: str, provider: str | None = None) -> str:
    if isinstance(node_or_obj, dict):
        name = node_or_obj.get("name") or "Unknown"
        resolved_provider = provider if provider is not None else node_or_obj.get("provider_name")
        amount = node_or_obj.get("billing_amount")
        currency = node_or_obj.get("currency") or "$"
        next_date = node_or_obj.get("next_payment_date")
        period_months = normalize_billing_period(node_or_obj.get("billing_period_months"))
    else:
        name = getattr(node_or_obj, "name", None) or "Unknown"
        resolved_provider = provider if provider is not None else getattr(node_or_obj, "provider_name", None)
        amount = getattr(node_or_obj, "billing_amount", None)
        currency = getattr(node_or_obj, "currency", None) or "$"
        next_date = getattr(node_or_obj, "next_payment_date", None)
        period_months = normalize_billing_period(getattr(node_or_obj, "billing_period_months", 1))
    return build_billing_card_text(
        name=name,
        provider=resolved_provider,
        amount=amount,
        currency=currency,
        next_payment_date=next_date,
        period_months=period_months,
        lang=lang,
    )


def _render_master_billing_text(master_billing: dict, lang: str, provider: str | None = None) -> str:
    resolved_provider = provider if provider is not None else master_billing.get("provider_name")
    return build_billing_card_text(
        name=format_master_display_name(lang),
        provider=resolved_provider,
        amount=master_billing.get("amount"),
        currency=master_billing.get("currency") or "$",
        next_payment_date=master_billing.get("next_payment_date"),
        period_months=normalize_billing_period(master_billing.get("billing_period_months")),
        lang=lang,
    )


def _gateway_agent_snapshot() -> tuple[str, str, str]:
    """The local agent can report its own network checks while Gateway is running."""
    name = os.getenv("ALERT_AGENT_NAME", "").strip()
    flag = shared_state.AGENT_FLAG
    if shared_state.IS_RESTARTING:
        status = "alert_node_status_restarting"
    elif shared_state.AGENT_AVAILABILITY.get("active_internet_down_since"):
        status = "alert_agent_network_issue"
    else:
        status = "alert_node_status_online"
    return name, flag, status


def _gateway_status_text(nodes, changes, subscriber, now, lang, agent):
    from modules.client_alerts import _node_muted

    agent_name, flag, agent_status = agent
    if not agent_name:
        prefix = f"{flag} " if flag and flag not in ("🏳️", "❓") else ""
        agent_name = prefix + _("alert_agent_name", lang)
    rows = [f"  • <b>{html.escape(agent_name)}</b> — {_(agent_status, lang)}"]
    groups = {"down": [], "up": []}
    for token, node in nodes.items():
        name = html.escape(node.get("name") or "Unknown")
        seen = node.get("last_seen") or 0
        if node.get("is_restarting"):
            status = "alert_node_status_restarting"
        elif seen > 0 and now - seen >= config.NODE_OFFLINE_TIMEOUT:
            status = "alert_node_status_offline"
        else:
            status = "alert_node_status_online"
        rows.append(f"  • <b>{name}</b> — {_(status, lang)}")

        event = changes.get(token)
        if not event or node.get("global_mute") or _node_muted(subscriber, token, node.get("id")):
            continue
        # A reversal during the cooldown cancels the original change.
        expected = "alert_node_status_offline" if event == "down" else "alert_node_status_online"
        if seen > 0 and status == expected:
            groups[event].append(name)

    count = len(groups["down"]) + len(groups["up"])
    if not count:
        return None
    summary = "\n".join(rows)
    if count == 1:
        event = "down" if groups["down"] else "up"
        return _(f"alert_node_broadcast_{event}", lang, node_name=groups[event][0], list=summary)

    lines = []
    for event, key in (("down", "alert_nodes_unavailable"), ("up", "alert_nodes_back")):
        if groups[event]:
            lines.append(_(key, lang, names=", ".join(groups[event])))
    return "\n".join([*lines, "", _("alert_nodes_summary", lang), summary])


async def _broadcast_node_status_to_clients(nodes, changes, now):
    """Use one completed monitor snapshot for both the headlines and the status list."""
    try:
        from modules.client_alerts import _load_subscribers, alert_bot

        if alert_bot is None:
            return
        agent = _gateway_agent_snapshot()
        for uid, subscriber in _load_subscribers().items():
            try:
                lang = subscriber.get("lang") or get_user_lang(uid)
                text = _gateway_status_text(nodes, changes, subscriber, now, lang, agent)
                if text:
                    await alert_bot.send_message(uid, text, parse_mode="HTML")
                    await asyncio.sleep(0.05)
            except Exception as exc:
                logging.warning("[nodes] Error sending server status to client %s: %s", uid, exc)
    except Exception as exc:
        logging.warning("[nodes] Error generating system alert: %s", exc)


def get_button() -> KeyboardButton:
    return KeyboardButton(text=_(BUTTON_KEY, config.DEFAULT_LANGUAGE))


def register_handlers(dp: Dispatcher):
    dp.message(I18nFilter(BUTTON_KEY))(nodes_handler)
    dp.message(I18nFilter("btn_billing"))(billing_handler)
    dp.callback_query(F.data == "nodes_list_refresh")(cq_nodes_list_refresh)
    dp.callback_query(F.data == "node_add_new")(cq_add_node_start)
    dp.message(StateFilter(AddNodeStates.waiting_for_name))(process_node_name)
    dp.callback_query(F.data == "node_delete_menu")(cq_node_delete_menu)
    dp.callback_query(F.data.startswith("node_delete_confirm_"))(cq_node_delete_confirm)
    dp.callback_query(F.data.startswith("node_select_"))(cq_node_select)
    dp.callback_query(F.data.startswith("node_page_"))(cq_node_page)
    dp.callback_query(F.data.startswith("node_rename_"))(cq_node_rename)
    dp.message(StateFilter(RenameNodeStates.waiting_for_new_name))(process_node_rename)
    dp.callback_query(F.data.startswith("node_stop_traffic_"))(cq_node_stop_traffic)
    dp.callback_query(F.data.startswith("node_services_"))(cq_node_services)
    dp.callback_query(F.data.startswith("nsd_"))(cq_node_service_detail)
    dp.callback_query(F.data.startswith("nsa_"))(cq_node_service_action)
    dp.callback_query(F.data.startswith("nsc_"))(cq_node_service_confirm)
    dp.callback_query(F.data.startswith("node_cmd_"))(cq_node_command)
    dp.callback_query(F.data.startswith("node_run_"))(cq_node_command_confirm)
    dp.callback_query(F.data.startswith("node_billing_"))(cq_node_billing)
    dp.callback_query(F.data.startswith("billing_forecast_"))(cq_billing_forecast)
    dp.callback_query(F.data.startswith("billing_change_amount_"))(cq_billing_change_amount)
    dp.callback_query(F.data.startswith("billing_change_currency_"))(cq_billing_change_currency)
    dp.callback_query(F.data.startswith("billing_set_cur_"))(cq_billing_set_currency)
    dp.callback_query(F.data.startswith("billing_change_period_"))(cq_billing_change_period)
    dp.callback_query(F.data.startswith("billing_set_period_"))(cq_billing_set_period)
    dp.callback_query(F.data.startswith("billing_shift_date_"))(cq_billing_shift_date)
    dp.callback_query(F.data.startswith("billing_toggle_reminder_"))(cq_billing_toggle_reminder)
    dp.message(StateFilter(NodeBillingStates.waiting_for_amount))(process_billing_amount)
    dp.message(StateFilter(NodeBillingStates.waiting_for_date_shift))(process_billing_date_shift)
    dp.callback_query(F.data == "master_billing_menu")(cq_master_billing_menu)
    dp.callback_query(F.data == "master_billing_forecast")(cq_master_billing_forecast)
    dp.callback_query(F.data == "master_billing_change_amount")(cq_master_billing_change_amount)
    dp.callback_query(F.data == "master_billing_change_currency")(cq_master_billing_change_currency)
    dp.callback_query(F.data.startswith("master_billing_set_cur_"))(cq_master_billing_set_currency)
    dp.callback_query(F.data == "master_billing_change_period")(cq_master_billing_change_period)
    dp.callback_query(F.data.startswith("master_billing_set_period_"))(cq_master_billing_set_period)
    dp.callback_query(F.data == "master_billing_shift_date")(cq_master_billing_shift_date)
    dp.callback_query(F.data == "master_billing_toggle_reminder")(cq_master_billing_toggle_reminder)
    dp.message(StateFilter(MasterBillingStates.waiting_for_amount))(process_master_billing_amount)
    dp.message(StateFilter(MasterBillingStates.waiting_for_date_shift))(process_master_billing_date_shift)
    dp.callback_query(F.data.startswith("node_global_mute_"))(cq_node_global_mute)


def start_background_tasks(bot: Bot) -> list[asyncio.Task]:
    task_monitor = asyncio.create_task(nodes_monitor(bot), name="NodesMonitor")
    task_traffic = asyncio.create_task(
        node_traffic_scheduler(bot), name="NodesTrafficScheduler"
    )
    task_speedtest = asyncio.create_task(
        node_speedtest_progress_task(bot), name="NodesSpeedtestScheduler"
    )
    task_billing = asyncio.create_task(
        billing_reminders_task(bot), name="NodesBillingReminders"
    )
    return [task_monitor, task_traffic, task_speedtest, task_billing]


async def _prepare_nodes_data():
    result = {}
    now = time.time()
    nodes = await nodes_db.get_all_nodes()
    for token, node in nodes.items():
        last_seen = node.get("last_seen", 0)
        is_restarting = node.get("is_restarting", False)
        if is_restarting:
            icon = "🔵"
        elif now - last_seen < config.NODE_OFFLINE_TIMEOUT:
            icon = "🟢"
        else:
            icon = "🔴"
        result[token] = {"name": node.get("name", "Unknown"), "status_icon": icon}
    return result


async def nodes_handler(message: types.Message):
    user_id = message.from_user.id
    lang = get_user_lang(user_id)
    command = "nodes"
    if not is_allowed(user_id, command):
        await send_access_denied_message(message.bot, user_id, message.chat.id, command)
        return
    await delete_previous_message(user_id, command, message.chat.id, message.bot)
    prepared_nodes = await _prepare_nodes_data()
    keyboard = get_nodes_list_keyboard(prepared_nodes, lang)
    sent_message = await message.answer(
        _("nodes_menu_header", lang), reply_markup=keyboard, parse_mode="HTML"
    )
    LAST_MESSAGE_IDS.setdefault(user_id, {})[command] = sent_message.message_id


async def billing_handler(message: types.Message):
    user_id = message.from_user.id
    lang = get_user_lang(user_id)
    if user_id != config.ADMIN_USER_ID:
        await send_access_denied_message(message.bot, user_id, message.chat.id, "billing")
        return
    await delete_previous_message(user_id, "billing", message.chat.id, message.bot)

    from core.config import get_bot_config
    master_billing = await get_bot_config("master_billing", {})
    provider = await resolve_master_provider(master_billing)
    text = _render_master_billing_text(master_billing, lang, provider=provider)

    keyboard = get_master_billing_keyboard(master_billing, lang)
    sent_message = await message.answer(text, reply_markup=keyboard, parse_mode="HTML")
    LAST_MESSAGE_IDS.setdefault(user_id, {})["billing"] = sent_message.message_id


async def cq_nodes_list_refresh(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not is_allowed(user_id, "nodes"):
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    prepared_nodes = await _prepare_nodes_data()
    keyboard = get_nodes_list_keyboard(prepared_nodes, lang)
    try:
        await callback.message.edit_text(
            _("nodes_menu_header", lang), reply_markup=keyboard, parse_mode="HTML"
        )
    except Exception as e:
        logging.debug(f"cq_nodes_list_refresh edit error: {e}")
    await callback.answer()


async def cq_node_select(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not is_allowed(user_id, "nodes"):
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    token = callback.data.split("_", 2)[2]
    node = await nodes_db.get_node_by_token(token)
    if not node:
        await callback.answer("Node not found", show_alert=True)
        return
    now = time.time()
    last_seen = node.get("last_seen", 0)
    is_restarting = node.get("is_restarting", False)
    node_name = html.escape(node.get("name", "Unknown"))
    if is_restarting:
        await callback.answer(
            _("node_restarting_alert", lang, name=node_name), show_alert=True
        )
        return
    if now - last_seen >= config.NODE_OFFLINE_TIMEOUT:
        stats = node.get("stats", {})
        fmt_time = (
            datetime.fromtimestamp(last_seen).strftime("%Y-%m-%d %H:%M:%S")
            if last_seen > 0
            else "Never"
        )
        text = _(
            "node_details_offline",
            lang,
            name=node_name,
            last_seen=fmt_time,
            ip=node.get("ip", "?"),
            cpu=stats.get("cpu", "?"),
            ram=stats.get("ram", "?"),
            disk=stats.get("disk", "?"),
            uptime_report=build_node_uptime_report(node, lang, config.NODE_OFFLINE_TIMEOUT),
        )
        await callback.message.edit_text(
            text,
            reply_markup=get_back_keyboard(lang, "nodes_list_refresh"),
            parse_mode="HTML",
        )
        return
    stats = node.get("stats", {})
    raw_uptime = stats.get("uptime", 0)
    formatted_uptime = format_uptime(raw_uptime, lang)
    text = _(
        "node_management_menu",
        lang,
        name=node_name,
        ip=node.get("ip", "?"),
        uptime=formatted_uptime,
    )
    keyboard = get_node_management_keyboard(token, lang, user_id, node.get("global_mute", False))
    await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")


async def cq_add_node_start(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not is_allowed(user_id, "nodes"):
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    await callback.message.edit_text(
        "Введите имя новой ноды:",
        reply_markup=get_back_keyboard(lang, "nodes_list_refresh"),
    )
    await state.set_state(AddNodeStates.waiting_for_name)
    await callback.answer()


async def process_node_name(message: types.Message, state: FSMContext):
    if not is_allowed(message.from_user.id, "nodes"):
        await state.clear()
        await send_access_denied_message(message.bot, message.from_user.id, message.chat.id, "nodes")
        return
    lang = get_user_lang(message.from_user.id)
    name = message.text.strip()
    agent_url = config.WEB_PUBLIC_URL.rstrip("/")
    if not agent_url.startswith("https://"):
        await message.answer(
            "Set WEB_PUBLIC_URL to the panel's HTTPS address before adding a node."
            if lang == "en"
            else "Перед добавлением ноды задайте WEB_PUBLIC_URL с HTTPS-адресом панели."
        )
        await state.clear()
        return

    token = await nodes_db.create_node(name)

    deploy_cmd = (
        "bash <(wget -qO- https://raw.githubusercontent.com/jatixs/tgbotvpscp/main/deploy.sh) "
        f"--agent={shlex.quote(agent_url)} --token={shlex.quote(token)}"
    )
    safe_command = html.escape(deploy_cmd)

    await message.answer(
        _("node_add_success_token", lang, name=html.escape(name), token=token, command=safe_command),
        parse_mode="HTML",
    )
    await state.clear()


async def cq_node_page(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not is_allowed(user_id, "nodes"):
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    # data format: node_page_{page}_{token}
    parts = callback.data.split("_", 3)
    if len(parts) < 4:
        return
    page = int(parts[2])
    token = parts[3]
    node = await nodes_db.get_node_by_token(token)
    if not node:
        await callback.answer("Node not found", show_alert=True)
        return
    from core.keyboards import get_node_management_keyboard
    is_globally_muted = node.get("global_mute", False)
    keyboard = get_node_management_keyboard(token, lang, user_id, is_globally_muted, page)
    try:
        await callback.message.edit_reply_markup(reply_markup=keyboard)
    except Exception as exc:
        logging.debug("Unable to refresh node management keyboard: %s", exc)
    await callback.answer()


async def cq_node_rename(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if user_id != config.ADMIN_USER_ID:
        await callback.answer(_("access_denied_no_rights", lang), show_alert=True)
        return
    token = callback.data.replace("node_rename_", "")
    node = await nodes_db.get_node_by_token(token)
    if not node:
        await callback.answer("Node not found", show_alert=True)
        return
    await state.update_data(rename_token=token)
    await state.set_state(RenameNodeStates.waiting_for_new_name)
    back_kb = get_back_keyboard(lang, f"node_select_{token}")
    node_name = html.escape(node.get("name", "Unknown"))
    await callback.message.answer(
        _("node_rename_prompt", lang, name=node_name),
        parse_mode="HTML",
        reply_markup=back_kb,
    )
    await callback.answer()


async def cq_node_global_mute(callback: types.CallbackQuery):
    if callback.from_user.id != config.ADMIN_USER_ID:
        from core.i18n import _, get_user_lang
        await callback.answer(_("access_denied_generic", get_user_lang(callback.from_user.id)), show_alert=True)
        return
    token = callback.data.replace("node_global_mute_", "")
    node = await nodes_db.get_node_by_token(token)
    if not node:
        await callback.answer("Node not found", show_alert=True)
        return
    current = node.get("global_mute", False)
    await nodes_db.update_node_extra(token, "global_mute", not current)

    node = await nodes_db.get_node_by_token(token)
    is_globally_muted = node.get("global_mute", False)
    user_id = callback.from_user.id
    from core.i18n import get_user_lang
    lang = get_user_lang(user_id)
    from core.keyboards import get_node_management_keyboard
    keyboard = get_node_management_keyboard(token, lang, user_id, is_globally_muted, page=2)
    try:
        await callback.message.edit_reply_markup(reply_markup=keyboard)
    except Exception as exc:
        logging.debug("Unable to update node mute keyboard: %s", exc)
    await callback.answer("Изменено")


async def process_node_rename(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    lang = get_user_lang(user_id)
    if user_id != config.ADMIN_USER_ID:
        await state.clear()
        await message.answer(_("access_denied_no_rights", lang))
        return
    data = await state.get_data()
    token = data.get("rename_token")
    if not token:
        await state.clear()
        await message.answer("Error: Token not found in state.")
        return
    new_name = message.text.strip()
    if not new_name:
        return
    success = await nodes_db.update_node_name(token, new_name)
    if success:
        await message.answer(
            _("node_rename_success", lang, name=html.escape(new_name)),
            parse_mode="HTML",
        )
    else:
        await message.answer("Error updating node name.")
    await state.clear()
    node = await nodes_db.get_node_by_token(token)
    if node:
        stats = node.get("stats", {})
        raw_uptime = stats.get("uptime", 0)
        formatted_uptime = format_uptime(raw_uptime, lang)
        node_name = html.escape(node.get("name", "Unknown"))
        text = _(
            "node_management_menu",
            lang,
            name=node_name,
            ip=node.get("ip", "?"),
            uptime=formatted_uptime,
        )
        keyboard = get_node_management_keyboard(token, lang, user_id, node.get("global_mute", False))
        await message.answer(text, reply_markup=keyboard, parse_mode="HTML")


async def cq_node_delete_menu(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not is_allowed(user_id, "nodes"):
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    nodes_data = await _prepare_nodes_data()
    keyboard = get_nodes_delete_keyboard(nodes_data, lang)
    await callback.message.edit_text(
        _("node_delete_select", lang), reply_markup=keyboard, parse_mode="HTML"
    )
    await callback.answer()


async def cq_node_delete_confirm(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not is_allowed(user_id, "nodes"):
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    token = callback.data.split("_", 3)[3]
    if not await nodes_db.get_node_by_token(token):
        await callback.answer("Node not found", show_alert=True)
        return
    await nodes_db.delete_node(token)
    await callback.answer(_("node_deleted", lang, name="Node"), show_alert=False)
    await cq_node_delete_menu(callback)


async def cq_node_command(callback: types.CallbackQuery):
    await _handle_node_command(callback, confirmed=False)


async def cq_node_command_confirm(callback: types.CallbackQuery):
    await _handle_node_command(callback, confirmed=True)


async def _start_node_traffic(callback, user_id, token, lang):
    stop_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=_("btn_stop_traffic", lang),
                    callback_data=f"node_stop_traffic_{token}",
                )
            ]
        ]
    )
    if user_id in NODE_TRAFFIC_MONITORS:
        if NODE_TRAFFIC_MONITORS[user_id]["token"] != token:
            del NODE_TRAFFIC_MONITORS[user_id]
    sent_msg = await callback.message.answer(
        _("traffic_start", lang, interval=config.TRAFFIC_INTERVAL),
        reply_markup=stop_kb,
        parse_mode="HTML",
    )
    monitor = {
        "token": token,
        "message_id": sent_msg.message_id,
        "last_update": 0,
        "session_id": uuid.uuid4().hex,
        "operation_id": None,
    }
    NODE_TRAFFIC_MONITORS[user_id] = monitor
    try:
        operation = await nodes_db.update_node_task(token, {
            "command": "traffic", "user_id": user_id, "traffic_session": monitor["session_id"],
        })
        if operation:
            monitor["operation_id"] = operation.id
        elif NODE_TRAFFIC_MONITORS.get(user_id) is monitor:
            del NODE_TRAFFIC_MONITORS[user_id]
    except Exception:
        if NODE_TRAFFIC_MONITORS.get(user_id) is monitor:
            del NODE_TRAFFIC_MONITORS[user_id]
        raise
    await callback.answer()


async def _show_node_uptime(callback, user_id, node, token, lang):
    avail = node.get("availability", {})
    total_downtime = float(avail.get("total_downtime_seconds", 0))

    inline_kb = []
    if total_downtime > 0 and user_id == config.ADMIN_USER_ID:
        inline_kb.append(
            [InlineKeyboardButton(text=_("btn_reset_uptime", lang), callback_data=f"node_cmd_{token}_resetuptime")]
        )
    inline_kb.append(
        [InlineKeyboardButton(text=_("btn_back", lang), callback_data=f"node_select_{token}", style="primary")]
    )

    await callback.message.edit_text(
        build_node_uptime_report(node, lang, config.NODE_OFFLINE_TIMEOUT),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=inline_kb),
        parse_mode="HTML",
    )
    await callback.answer()


async def _reset_node_uptime(callback, user_id, token, lang):
    if user_id != config.ADMIN_USER_ID:
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    await nodes_db.reset_node_availability(token)
    await callback.answer(_("uptime_reset_success", lang), show_alert=True)
    # Re-fetch node to get updated counters
    node = await nodes_db.get_node_by_token(token)
    inline_kb = [
        [InlineKeyboardButton(text=_("btn_back", lang), callback_data=f"node_select_{token}", style="primary")]
    ]
    await callback.message.edit_text(
        build_node_uptime_report(node, lang, config.NODE_OFFLINE_TIMEOUT),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=inline_kb),
        parse_mode="HTML",
    )


async def _handle_node_command(callback: types.CallbackQuery, *, confirmed: bool):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not is_allowed(user_id, "nodes"):
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    data = callback.data[9:]
    token = data[:32]
    cmd = data[33:]
    if cmd not in {"uptime", "traffic", "selftest", "top", "speedtest", "update", "reboot", "resetuptime"}:
        await callback.answer("Invalid command", show_alert=True)
        return
    if confirmed and cmd not in {"reboot", "update"}:
        await callback.answer("Invalid command", show_alert=True)
        return
    if cmd == "reboot" and user_id != config.ADMIN_USER_ID:
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    if cmd == "update" and user_id != config.ADMIN_USER_ID:
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    node = await nodes_db.get_node_by_token(token)
    if not node:
        await callback.answer("Error: Node not found", show_alert=True)
        return
    if cmd in {"reboot", "update"}:
        if not confirmed:
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text=_("btn_reboot_confirm" if cmd == "reboot" else "btn_confirm_update", lang),
                    callback_data=f"node_run_{token}_{cmd}",
                    style="success",
                )],
                [InlineKeyboardButton(
                    text=_("btn_cancel", lang),
                    callback_data=f"node_select_{token}",
                    style="danger",
                )],
            ])
            await callback.message.edit_text(
                _("node_reboot_confirm" if cmd == "reboot" else "node_update_confirm", lang,
                  name=html.escape(node.get("name", "Unknown"))),
                reply_markup=keyboard,
                parse_mode="HTML",
            )
            await callback.answer()
            return
        await callback.message.edit_reply_markup(reply_markup=None)
    if cmd == "uptime":
        return await _show_node_uptime(callback, user_id, node, token, lang)
    if cmd == "resetuptime":
        return await _reset_node_uptime(callback, user_id, token, lang)
    if cmd == "reboot":
        await nodes_db.update_node_extra(token, "is_restarting", True)
    if cmd == "traffic":
        return await _start_node_traffic(callback, user_id, token, lang)

    await nodes_db.update_node_task(token, {"command": cmd, "user_id": user_id})
    cmd_map = {
        "selftest": "btn_selftest",
        "uptime": "btn_uptime",
        "traffic": "btn_traffic",
        "top": "btn_top",
        "speedtest": "btn_speedtest",
        "update": "btn_node_update_system",
        "reboot": "btn_reboot",
    }
    cmd_name = _(cmd_map.get(cmd, cmd), lang)
    node_name = html.escape(node.get("name", "Unknown"))

    if cmd == "speedtest":
        msg = await callback.message.answer(
            _("speedtest_progress_node", lang, name=node_name, elapsed=0),
            parse_mode="HTML"
        )
        ACTIVE_NODE_SPEEDTESTS[f"{token}_{user_id}"] = {
            "chat_id": msg.chat.id,
            "message_id": msg.message_id,
            "start_time": time.time(),
            "node_name": node_name,
        }

    if confirmed:
        await callback.message.edit_text(
            _("node_cmd_sent", lang, cmd=cmd_name, name=node_name),
            reply_markup=get_back_keyboard(lang, "nodes_list_refresh"),
            parse_mode="HTML",
        )
    await callback.answer(
        _("node_cmd_sent", lang, cmd=cmd_name, name=node_name), show_alert=False
    )


async def cq_node_stop_traffic(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not is_allowed(user_id, "nodes"):
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    token = callback.data.replace("node_stop_traffic_", "")
    node = await nodes_db.get_node_by_token(token)
    node_name = html.escape(node.get("name", "Unknown")) if node else "Unknown"
    monitor = NODE_TRAFFIC_MONITORS.get(user_id)
    if monitor and monitor.get("token") == token and monitor.get("message_id") == callback.message.message_id:
        del NODE_TRAFFIC_MONITORS[user_id]
        try:
            await callback.message.delete()
            if node:
                stats = node.get("stats", {})
                raw_uptime = stats.get("uptime", 0)
                formatted_uptime = format_uptime(raw_uptime, lang)
                text = _(
                    "node_management_menu",
                    lang,
                    name=node_name,
                    ip=node.get("ip", "?"),
                    uptime=formatted_uptime,
                )
                keyboard = get_node_management_keyboard(token, lang, user_id, node.get("global_mute", False))
                await callback.message.answer(
                    text, reply_markup=keyboard, parse_mode="HTML"
                )
        except Exception as e:
            logging.debug(f"cq_node_stop_traffic delete/answer error: {e}")
    await callback.answer(
        _("node_traffic_stopped_alert", lang, name=node_name), show_alert=False
    )


async def node_speedtest_progress_task(bot: Bot):
    from aiogram.exceptions import TelegramRetryAfter
    while True:
        try:
            await asyncio.sleep(3)
            if not ACTIVE_NODE_SPEEDTESTS:
                continue
            now = time.time()
            for key, data in list(ACTIVE_NODE_SPEEDTESTS.items()):
                elapsed = int(now - data["start_time"])
                if elapsed > 150:  # Timeout 2.5 mins
                    ACTIVE_NODE_SPEEDTESTS.pop(key, None)
                    continue
                node_name_disp = data.get("node_name", "Node")
                # Determine lang from key (format: token_user_id)
                try:
                    user_id_from_key = int(key.split("_")[-1])
                    lang_for_notif = get_user_lang(user_id_from_key)
                except Exception:
                    lang_for_notif = "ru"
                try:
                    phase_cycle = (
                        "speedtest_progress_ping",
                        "speedtest_progress_downloading",
                        "speedtest_progress_uploading",
                    )
                    phase_index = min(len(phase_cycle) - 1, elapsed // 7)
                    await bot.edit_message_text(
                        _(
                            phase_cycle[phase_index],
                            lang_for_notif,
                            name=node_name_disp,
                            elapsed=elapsed,
                        ),
                        chat_id=data["chat_id"],
                        message_id=data["message_id"],
                        parse_mode="HTML"
                    )
                except TelegramRetryAfter as e:
                    await asyncio.sleep(e.retry_after)
                except Exception as exc:
                    logging.debug("Unable to update node speedtest progress: %s", exc)
        except asyncio.CancelledError:
            break
        except Exception as e:
            logging.error(f"node_speedtest_progress_task error: {e}")
            await asyncio.sleep(5)


async def node_traffic_scheduler(bot: Bot):
    while True:
        try:
            await asyncio.sleep(config.TRAFFIC_INTERVAL)
            if not NODE_TRAFFIC_MONITORS:
                continue
            for user_id, monitor_data in list(NODE_TRAFFIC_MONITORS.items()):
                if monitor_data.get("operation_id") is None:
                    continue  # The initial request is still being created.
                token = monitor_data.get("token")
                node = await nodes_db.get_node_by_token(token)
                if NODE_TRAFFIC_MONITORS.get(user_id) is not monitor_data:
                    continue
                if not node:
                    if user_id in NODE_TRAFFIC_MONITORS:
                        del NODE_TRAFFIC_MONITORS[user_id]
                    continue
                await nodes_db.update_node_task(
                    token, {"command": "traffic", "user_id": user_id,
                            "traffic_session": monitor_data["session_id"]},
                    traffic_operation_id=monitor_data["operation_id"],
                )
        except Exception as e:
            logging.error(f"Error in node_traffic_scheduler: {e}")
            await asyncio.sleep(5)


async def _check_node_resources(bot, node, alerts, now, name, token):
    stats = node.get("stats", {})

    async def check(metric, current, threshold, key_high, key_norm):
        state = alerts.get(metric, {"active": False, "last_time": 0})
        updated = False
        if current >= threshold:
            if (
                not state["active"]
                or now - state["last_time"]
                > config.RESOURCE_ALERT_COOLDOWN
            ):
                p_info = stats.get(f"process_{metric}", "n/a")
                await send_alert(
                    bot,
                    lambda lang: _(
                        key_high,
                        lang,
                        name=name,
                        usage=current,
                        threshold=threshold,
                        processes=p_info,
                    ),
                    "node_resources",
                    node_token=token,
                    web_data={"name": name, "node_id": node.get("id"), "metrics": [{
                        "metric": metric, "state": "high", "usage": current,
                        "threshold": threshold, "processes": p_info,
                    }]},
                    processes=p_info,
                )
                state["active"] = True
                state["last_time"] = now
                updated = True
        elif current < threshold and state["active"]:
            await send_alert(
                bot,
                lambda lang: _(
                    key_norm, lang, name=name, usage=current
                ),
                "node_resources",
                node_token=token,
                web_data={"name": name, "node_id": node.get("id"), "metrics": [
                    {"metric": metric, "state": "normal", "usage": current},
                ]},
            )
            state["active"] = False
            state["last_time"] = 0
            updated = True
        alerts[metric] = state
        return updated

    u1 = await check(
        "cpu",
        stats.get("cpu", 0),
        config.CPU_THRESHOLD,
        "alert_node_cpu_high",
        "alert_node_cpu_normal",
    )
    u2 = await check(
        "ram",
        stats.get("ram", 0),
        config.RAM_THRESHOLD,
        "alert_node_ram_high",
        "alert_node_ram_normal",
    )
    u3 = await check(
        "disk",
        stats.get("disk", 0),
        config.DISK_THRESHOLD,
        "alert_node_disk_high",
        "alert_node_disk_normal",
    )
    if u1 or u2 or u3:
        await nodes_db.update_node_extra(token, "alerts", alerts)


async def nodes_monitor(bot: Bot):
    logging.info(log_text("nodes_monitor_started"))
    pending = {}
    broadcasts = set()
    grace_period = config.NODE_OFFLINE_TIMEOUT + 15
    await asyncio.sleep(10)
    while True:
        try:
            now = time.time()
            is_startup_grace = (now - AGENT_START_TIME) < grace_period
            # Include the following poll so nearby transitions share a single notification.
            flush_after_poll = bool(pending)
            nodes = await nodes_db.get_all_nodes()
            for token, node in nodes.items():
                name = html.escape(node.get("name", "Unknown"))
                last_seen = node.get("last_seen", 0)
                is_restarting = node.get("is_restarting", False)
                alerts = node.get(
                    "alerts",
                    {
                        "cpu": {"active": False, "last_time": 0},
                        "ram": {"active": False, "last_time": 0},
                        "disk": {"active": False, "last_time": 0},
                    },
                )
                is_offline_alert_sent = node.get("is_offline_alert_sent", False)
                is_dead = (
                    now - last_seen >= config.NODE_OFFLINE_TIMEOUT and last_seen > 0
                )
                if is_dead:
                    await nodes_db.mark_node_offline(token, last_seen)
                if is_startup_grace:
                    if not is_dead and is_offline_alert_sent:
                        await nodes_db.update_node_extra(token, "is_offline_alert_sent", False)
                    continue
                if is_dead and (not is_offline_alert_sent) and (not is_restarting):
                    last_response = datetime.fromtimestamp(last_seen).strftime("%H:%M:%S")
                    await send_alert(
                        bot,
                        lambda lang: _(
                            "alert_node_down",
                            lang,
                            name=name,
                            last_seen=last_response,
                        ),
                        "downtime",
                        node_token=token,
                        web_data={"name": name, "node_id": node.get("id"), "last_seen": last_response},
                    )
                    await nodes_db.update_node_extra(
                        token, "is_offline_alert_sent", True
                    )
                    pending.setdefault(token, "down")
                elif not is_dead and is_offline_alert_sent:
                    await send_alert(
                        bot,
                        lambda lang: _("alert_node_up", lang, name=name),
                        "downtime",
                        node_token=token,
                        web_data={"name": name, "node_id": node.get("id")},
                    )
                    await nodes_db.update_node_extra(
                        token, "is_offline_alert_sent", False
                    )
                    pending.setdefault(token, "up")
                if not is_dead and is_restarting:
                    await nodes_db.update_node_extra(token, "is_restarting", False)
                    node["is_restarting"] = False
                if not is_dead and last_seen > 0:
                    await _check_node_resources(bot, node, alerts, now, name, token)
            if flush_after_poll:
                task = asyncio.create_task(_broadcast_node_status_to_clients(nodes, pending, now))
                broadcasts.add(task)
                task.add_done_callback(broadcasts.discard)
                pending = {}
        except Exception as e:
            logging.error(f"Error in nodes_monitor: {e}", exc_info=True)
        await asyncio.sleep(20)


async def cq_node_services(callback: types.CallbackQuery, node_token: str | None = None):
    """Show node services menu"""
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not is_allowed(user_id, "nodes"):
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    token = node_token if node_token is not None else callback.data.replace("node_services_", "")

    node = await nodes_db.get_node_by_token(token)
    if not node:
        await callback.answer("Node not found", show_alert=True)
        return

    node_name = html.escape(node.get("name", "Unknown"))
    services = node.get("services", [])

    if not services:
        # Request services from node
        await nodes_db.update_node_task(token, {"command": "services_list", "user_id": user_id})
        await callback.answer(_("node_services_loading", lang), show_alert=False)

        # Wait a bit and try to get services
        await asyncio.sleep(2)
        node = await nodes_db.get_node_by_token(token)
        services = node.get("services", [])

    if not services:
        await callback.message.edit_text(
            _("node_services_empty", lang, name=node_name),
            reply_markup=get_back_keyboard(lang, f"node_select_{token}"),
            parse_mode="HTML",
        )
        return

    keyboard = get_node_services_keyboard(token, services, lang)
    await callback.message.edit_text(
        _("node_services_menu", lang, name=node_name),
        reply_markup=keyboard,
        parse_mode="HTML",
    )
    await callback.answer()


async def cq_node_service_detail(callback: types.CallbackQuery):
    """Show service details with actions"""
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not is_allowed(user_id, "nodes"):
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return

    # Parse: nsd_{token}_{service}
    parts = callback.data.split("_", 2)
    if len(parts) < 3:
        await callback.answer("Invalid data", show_alert=True)
        return

    token = parts[1]
    service_name = parts[2]

    node = await nodes_db.get_node_by_token(token)
    if not node:
        await callback.answer("Node not found", show_alert=True)
        return

    services = node.get("services", [])
    service = next((s for s in services if s.get("name") == service_name), None)

    if not service:
        await callback.answer("Service not found", show_alert=True)
        return

    status = service.get("status", "unknown")
    svc_type = service.get("type", "systemd")
    status_text = (
        _("web_services_status_running", lang) if status == "running" else _("web_services_status_stopped", lang)
    )
    status_icon = "🟢" if status == "running" else "🔴"
    type_icon = "🐳 Docker" if svc_type == "docker" else "⚙️ Systemd"

    text = _(
        "node_service_detail",
        lang,
        service=service_name,
        status=f"{status_icon} {status_text}",
        type=type_icon,
        node=html.escape(node.get("name", "Unknown")),
    )

    keyboard = get_node_service_actions_keyboard(token, service_name, status, lang, svc_type)
    await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    await callback.answer()


async def cq_node_service_action(callback: types.CallbackQuery):
    await _handle_node_service_action(callback, confirmed=False)


async def cq_node_service_confirm(callback: types.CallbackQuery):
    await _handle_node_service_action(callback, confirmed=True)


async def _handle_node_service_action(callback: types.CallbackQuery, *, confirmed: bool):
    """Execute service action (start/stop/restart)"""
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if user_id != config.ADMIN_USER_ID:
        await callback.answer(_("access_denied_no_rights", lang), show_alert=True)
        return

    # Parse: nsa_{token}_{service}_{t}_{action} (t: d=docker, s=systemd)
    parts = callback.data.split("_", 2)
    if len(parts) == 3:
        parts = parts[:2] + parts[2].rsplit("_", 2)
    if len(parts) != 5:
        await callback.answer("Invalid data", show_alert=True)
        return

    token = parts[1]
    service_name = parts[2]
    t = parts[3]  # d=docker, s=systemd
    action = parts[4]
    svc_type = "docker" if t == "d" else "systemd"

    if action not in ["start", "stop", "restart"]:
        await callback.answer("Invalid action", show_alert=True)
        return
    if confirmed and action != "restart":
        await callback.answer("Invalid action", show_alert=True)
        return

    node = await nodes_db.get_node_by_token(token)
    if not node:
        await callback.answer("Node not found", show_alert=True)
        return

    if t not in ("s", "d") or not any(
        isinstance(service, dict) and service.get("name") == service_name and service.get("type", "systemd") == svc_type
        for service in node.get("services") or []
    ):
        await callback.answer("Service not found", show_alert=True)
        return

    if action == "restart":
        if not confirmed:
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text=_("btn_confirm", lang),
                    callback_data=f"nsc_{token}_{service_name}_{t}_restart",
                    style="success",
                )],
                [InlineKeyboardButton(
                    text=_("btn_cancel", lang),
                    callback_data=f"node_services_{token}",
                    style="danger",
                )],
            ])
            await callback.message.edit_text(
                _("node_service_restart_confirm", lang,
                  name=html.escape(node.get("name", "Unknown")),
                  service=html.escape(service_name)),
                reply_markup=keyboard,
                parse_mode="HTML",
            )
            await callback.answer()
            return
        await callback.message.edit_reply_markup(reply_markup=None)

    # Send service action task to node with type
    await nodes_db.update_node_task(token, {
        "command": "service_action",
        "service": service_name,
        "action": action,
        "type": svc_type,
        "user_id": user_id,
    })

    action_name = _(f"service_action_{action}", lang)
    await callback.answer(
        _("services_action_started", lang, action=action_name, name=service_name),
        show_alert=False,
    )

    # Wait a bit then refresh services list
    await asyncio.sleep(3)
    await cq_node_services(callback, node_token=token)


async def cq_node_billing(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    if user_id != config.ADMIN_USER_ID:
        await callback.answer(_("access_denied_generic", get_user_lang(user_id)), show_alert=True)
        return
    token = callback.data.split("_")[2]
    try:
        node = await nodes_db.get_node_by_token(token)
    except Exception:
        await callback.answer("Database schema is outdated. Please restart the bot.", show_alert=True)
        return
    if not node:
        await callback.answer("Node not found", show_alert=True)
        return

    lang = get_user_lang(user_id)
    keyboard = get_node_billing_keyboard(token, node, lang)
    provider = await _ensure_node_provider(node, token=token)
    text = _render_node_billing_text(node, lang, provider=provider)

    await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    await callback.answer()


async def cq_billing_forecast(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if user_id != config.ADMIN_USER_ID:
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    token = callback.data.split("_")[2]
    node = await nodes_db.get_node_by_token(token)
    if not node:
        await callback.answer("Node not found", show_alert=True)
        return
    popup_text = build_billing_forecast_alert(
        amount=node.get("billing_amount"),
        currency=node.get("currency") or "$",
        next_payment_date=node.get("next_payment_date"),
        period_months=normalize_billing_period(node.get("billing_period_months")),
        lang=lang,
    )
    await callback.answer(popup_text, show_alert=True)


async def cq_billing_change_amount(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if user_id != config.ADMIN_USER_ID:
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    token = callback.data.split("_")[3]
    await state.set_state(NodeBillingStates.waiting_for_amount)
    msg = await callback.message.answer(_("billing_prompt_amount", lang))
    await state.update_data(billing_token=token, menu_msg_id=callback.message.message_id, prompt_msg_id=msg.message_id)
    await callback.answer()


async def _clear_billing_input(message, data):
    try:
        await message.delete()
    except Exception as exc:
        logging.debug("Unable to delete billing input message: %s", exc)

    prompt_msg_id = data.get("prompt_msg_id")
    if prompt_msg_id:
        try:
            await message.bot.delete_message(chat_id=message.chat.id, message_id=prompt_msg_id)
        except Exception as exc:
            logging.debug("Unable to delete billing prompt message: %s", exc)


async def _delete_billing_notice(message):
    await asyncio.sleep(3)
    try:
        await message.delete()
    except Exception as exc:
        logging.debug("Unable to delete temporary billing message: %s", exc)


async def process_billing_amount(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    lang = get_user_lang(user_id)
    data = await state.get_data()
    token = data.get("billing_token")
    if not token:
        await state.clear()
        return

    await _clear_billing_input(message, data)

    import asyncio
    try:
        amount = _parse_billing_amount(message.text)
    except ValueError:
        temp = await message.answer(_("billing_invalid_amount", lang))

        asyncio.create_task(_delete_billing_notice(temp))
        return

    t_hash = nodes_db._get_token_hash(token)
    node_obj = await nodes_db.Node.get_or_none(token_hash=t_hash)
    if node_obj:
        from tortoise.exceptions import OperationalError
        try:
            node_obj.billing_amount = amount
            await node_obj.save(update_fields=["billing_amount"])

            menu_msg_id = data.get("menu_msg_id")
            if menu_msg_id:
                clean_text = _render_node_billing_text(node_obj, lang)
                toast_text = clean_text + "\n\n✅ <b>Данные обновлены!</b>"

                from core.keyboards import get_node_billing_keyboard
                keyboard = get_node_billing_keyboard(token, dict(node_obj), lang)

                await message.bot.edit_message_text(
                    toast_text,
                    chat_id=message.chat.id,
                    message_id=menu_msg_id,
                    reply_markup=keyboard,
                    parse_mode="HTML",
                )

                async def remove_toast(cid, mid, txt, kb):
                    await asyncio.sleep(3)
                    try:
                        await message.bot.edit_message_text(
                            txt, chat_id=cid, message_id=mid, reply_markup=kb, parse_mode="HTML"
                        )
                    except Exception as exc:
                        logging.debug("Unable to clear billing confirmation: %s", exc)
                asyncio.create_task(remove_toast(message.chat.id, menu_msg_id, clean_text, keyboard))
        except OperationalError as exc:
            logging.warning("Unable to save node billing amount: %s", exc)
    await state.clear()


async def cq_billing_shift_date(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if user_id != config.ADMIN_USER_ID:
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    token = callback.data.split("_")[3]
    await state.set_state(NodeBillingStates.waiting_for_date_shift)
    msg = await callback.message.answer(_("billing_prompt_date_shift", lang))
    await state.update_data(billing_token=token, menu_msg_id=callback.message.message_id, prompt_msg_id=msg.message_id)
    await callback.answer()


def _parse_billing_shift(text):
    import datetime

    target_date = None
    days = None

    if "." in text:
        parts = text.split(".")
        if len(parts) in (2, 3):
            try:
                day = int(parts[0])
                month = int(parts[1])
                now_utc = datetime.datetime.now(datetime.timezone.utc)
                year = now_utc.year
                if len(parts) == 3:
                    if len(parts[2]) == 2:
                        year = 2000 + int(parts[2])
                    else:
                        year = int(parts[2])
                target_date = datetime.datetime(year, month, day, tzinfo=datetime.timezone.utc)
            except ValueError:
                pass
    if target_date is None:
        days = int(text)
    return target_date, days


async def _read_billing_shift(message, lang):
    import datetime

    try:
        target_date, days = _parse_billing_shift((message.text or "").strip())
    except (ValueError, OverflowError):
        temp = await message.answer(_("billing_invalid_date", lang))
        asyncio.create_task(_delete_billing_notice(temp))
        return None

    today = datetime.datetime.now(datetime.timezone.utc).date()
    if target_date is not None and target_date.date() < today:
        temp = await message.answer(_("billing_date_past_error", lang))
        asyncio.create_task(_delete_billing_notice(temp))
        return None
    return target_date, days, today


async def process_billing_date_shift(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    lang = get_user_lang(user_id)
    data = await state.get_data()
    token = data.get("billing_token")
    if not token:
        await state.clear()
        return

    await _clear_billing_input(message, data)

    import asyncio
    import datetime
    shift = await _read_billing_shift(message, lang)
    if shift is None:
        return
    target_date, days, today = shift

    t_hash = nodes_db._get_token_hash(token)
    node_obj = await nodes_db.Node.get_or_none(token_hash=t_hash)
    if node_obj:
        from tortoise.exceptions import OperationalError
        try:
            if target_date:
                new_date = target_date
            else:
                current_date = getattr(node_obj, "next_payment_date", None) or datetime.datetime.now(
                    datetime.timezone.utc
                )
                try:
                    new_date = current_date + datetime.timedelta(days=days)
                except OverflowError:
                    temp = await message.answer(_("billing_invalid_date", lang))
                    asyncio.create_task(_delete_billing_notice(temp))
                    return
                if new_date.date() < today:
                    temp = await message.answer(_("billing_date_past_error", lang))

                    asyncio.create_task(_delete_billing_notice(temp))
                    await state.clear()
                    return
            node_obj.next_payment_date = new_date
            await node_obj.save(update_fields=["next_payment_date"])

            menu_msg_id = data.get("menu_msg_id")
            if menu_msg_id:
                clean_text = _render_node_billing_text(node_obj, lang)
                toast_text = clean_text + "\n\n✅ <b>Данные сохранены!</b>"

                from core.keyboards import get_node_billing_keyboard
                keyboard = get_node_billing_keyboard(token, dict(node_obj), lang)

                await message.bot.edit_message_text(
                    toast_text,
                    chat_id=message.chat.id,
                    message_id=menu_msg_id,
                    reply_markup=keyboard,
                    parse_mode="HTML",
                )

                async def remove_toast(cid, mid, txt, kb):
                    await asyncio.sleep(3)
                    try:
                        await message.bot.edit_message_text(
                            txt, chat_id=cid, message_id=mid, reply_markup=kb, parse_mode="HTML"
                        )
                    except Exception as exc:
                        logging.debug("Unable to clear billing confirmation: %s", exc)
                asyncio.create_task(remove_toast(message.chat.id, menu_msg_id, clean_text, keyboard))
        except OperationalError as exc:
            logging.warning("Unable to save node billing date: %s", exc)
    await state.clear()


async def cq_billing_toggle_reminder(callback: types.CallbackQuery):
    token = callback.data.split("_")[3]
    t_hash = nodes_db._get_token_hash(token)
    node_obj = await nodes_db.Node.get_or_none(token_hash=t_hash)
    if node_obj:
        from tortoise.exceptions import OperationalError
        try:
            current = getattr(node_obj, "reminder_enabled", False)
            node_obj.reminder_enabled = not current
            await node_obj.save(update_fields=["reminder_enabled"])

            from core.keyboards import get_notifications_node_settings_keyboard
            await callback.message.edit_reply_markup(
                reply_markup=get_notifications_node_settings_keyboard(
                    token, dict(node_obj), callback.from_user.id
                )
            )
            await callback.answer()
        except OperationalError:
            await callback.answer("Database schema is outdated. Please run aerich upgrade.", show_alert=True)
    else:
        await callback.answer("Node not found")


# --- MASTER BILLING HANDLERS ---

async def cq_master_billing_menu(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if user_id != config.ADMIN_USER_ID:
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    from core.config import get_bot_config
    master_billing = await get_bot_config("master_billing", {})
    provider = await resolve_master_provider(master_billing)
    text = _render_master_billing_text(master_billing, lang, provider=provider)

    keyboard = get_master_billing_keyboard(master_billing, lang)
    try:
        await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    except Exception as exc:
        logging.debug("Unable to refresh master billing menu: %s", exc)
    await callback.answer()


async def cq_master_billing_forecast(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if user_id != config.ADMIN_USER_ID:
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    from core.config import get_bot_config
    master_billing = await get_bot_config("master_billing", {})
    popup_text = build_billing_forecast_alert(
        amount=master_billing.get("amount"),
        currency=master_billing.get("currency") or "$",
        next_payment_date=master_billing.get("next_payment_date"),
        period_months=normalize_billing_period(master_billing.get("billing_period_months")),
        lang=lang,
    )
    await callback.answer(popup_text, show_alert=True)


async def cq_master_billing_change_amount(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if user_id != config.ADMIN_USER_ID:
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    await state.set_state(MasterBillingStates.waiting_for_amount)
    msg = await callback.message.answer(_("billing_prompt_amount", lang))
    await state.update_data(menu_msg_id=callback.message.message_id, prompt_msg_id=msg.message_id)
    await callback.answer()


async def process_master_billing_amount(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    lang = get_user_lang(user_id)
    data = await state.get_data()

    await _clear_billing_input(message, data)

    import asyncio
    try:
        amount = _parse_billing_amount(message.text)
    except ValueError:
        temp = await message.answer(_("billing_invalid_amount", lang))

        asyncio.create_task(_delete_billing_notice(temp))
        return

    from core.config import get_bot_config, set_bot_config
    master_billing = await get_bot_config("master_billing", {})
    master_billing["amount"] = amount
    await set_bot_config("master_billing", master_billing)

    menu_msg_id = data.get("menu_msg_id")
    if menu_msg_id:
        provider = await resolve_master_provider(master_billing)
        clean_text = _render_master_billing_text(master_billing, lang, provider=provider)
        toast_text = clean_text + "\n\n✅ <b>Данные обновлены!</b>"

        from core.keyboards import get_master_billing_keyboard
        keyboard = get_master_billing_keyboard(master_billing, lang)

        try:
            await message.bot.edit_message_text(
                toast_text, chat_id=message.chat.id, message_id=menu_msg_id, reply_markup=keyboard, parse_mode="HTML"
            )

            async def remove_toast(cid, mid, txt, kb):
                await asyncio.sleep(3)
                try:
                    await message.bot.edit_message_text(
                        txt, chat_id=cid, message_id=mid, reply_markup=kb, parse_mode="HTML"
                    )
                except Exception as exc:
                    logging.debug("Unable to clear master billing confirmation: %s", exc)
            asyncio.create_task(remove_toast(message.chat.id, menu_msg_id, clean_text, keyboard))
        except Exception as exc:
            logging.debug("Unable to refresh master billing amount: %s", exc)

    await state.clear()


async def cq_master_billing_shift_date(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if user_id != config.ADMIN_USER_ID:
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    await state.set_state(MasterBillingStates.waiting_for_date_shift)
    msg = await callback.message.answer(_("billing_prompt_date_shift", lang))
    await state.update_data(menu_msg_id=callback.message.message_id, prompt_msg_id=msg.message_id)
    await callback.answer()


async def process_master_billing_date_shift(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    lang = get_user_lang(user_id)
    data = await state.get_data()

    await _clear_billing_input(message, data)

    import asyncio
    import datetime
    shift = await _read_billing_shift(message, lang)
    if shift is None:
        return
    target_date, days, today = shift

    from core.config import get_bot_config, set_bot_config

    master_billing = await get_bot_config("master_billing", {})

    if target_date:
        new_date = target_date
    else:
        next_date_iso = master_billing.get("next_payment_date")
        if next_date_iso:
            current_date = datetime.datetime.fromisoformat(next_date_iso)
        else:
            current_date = datetime.datetime.now(datetime.timezone.utc)

        try:
            new_date = current_date + datetime.timedelta(days=days)
        except OverflowError:
            temp = await message.answer(_("billing_invalid_date", lang))
            asyncio.create_task(_delete_billing_notice(temp))
            return
        if new_date.date() < today:
            temp = await message.answer(_("billing_date_past_error", lang))

            asyncio.create_task(_delete_billing_notice(temp))
            await state.clear()
            return

    master_billing["next_payment_date"] = new_date.isoformat()
    await set_bot_config("master_billing", master_billing)

    menu_msg_id = data.get("menu_msg_id")
    if menu_msg_id:
        provider = await resolve_master_provider(master_billing)
        clean_text = _render_master_billing_text(master_billing, lang, provider=provider)
        toast_text = clean_text + "\n\n✅ <b>Данные сохранены!</b>"

        from core.keyboards import get_master_billing_keyboard
        keyboard = get_master_billing_keyboard(master_billing, lang)

        try:
            await message.bot.edit_message_text(
                toast_text, chat_id=message.chat.id, message_id=menu_msg_id, reply_markup=keyboard, parse_mode="HTML"
            )

            async def remove_toast(cid, mid, txt, kb):
                await asyncio.sleep(3)
                try:
                    await message.bot.edit_message_text(
                        txt, chat_id=cid, message_id=mid, reply_markup=kb, parse_mode="HTML"
                    )
                except Exception as exc:
                    logging.debug("Unable to clear master billing confirmation: %s", exc)
            asyncio.create_task(remove_toast(message.chat.id, menu_msg_id, clean_text, keyboard))
        except Exception as exc:
            logging.debug("Unable to refresh master billing date: %s", exc)

    await state.clear()


async def cq_master_billing_toggle_reminder(callback: types.CallbackQuery):
    from core.config import get_bot_config, set_bot_config
    master_billing = await get_bot_config("master_billing", {})
    current = master_billing.get("reminder_enabled", False)
    master_billing["reminder_enabled"] = not current
    await set_bot_config("master_billing", master_billing)

    from core.keyboards import get_notifications_global_keyboard
    await callback.message.edit_reply_markup(
        reply_markup=get_notifications_global_keyboard(callback.from_user.id, not current)
    )
    await callback.answer()


async def _notify_master_billing(bot):
    import datetime
    from core.config import get_bot_config, set_bot_config

    try:
        master_billing = await get_bot_config("master_billing", {})
        if master_billing.get("reminder_enabled", False):
            next_date_iso = master_billing.get("next_payment_date")
            if next_date_iso:
                next_date = datetime.datetime.fromisoformat(next_date_iso)
                if next_date.tzinfo is None:
                    next_date = next_date.replace(tzinfo=datetime.timezone.utc)
                now = datetime.datetime.now(datetime.timezone.utc)
                time_left = next_date - now
                if datetime.timedelta(days=0) < time_left <= datetime.timedelta(days=3):
                    # Ensure we don't spam. Check last notified
                    last_notified = master_billing.get("last_notified")
                    should_notify = True
                    if last_notified:
                        ln_dt = datetime.datetime.fromisoformat(last_notified)
                        if ln_dt.tzinfo is None:
                            ln_dt = ln_dt.replace(tzinfo=datetime.timezone.utc)
                        if now - ln_dt < datetime.timedelta(hours=24):
                            should_notify = False

                    if should_notify:
                        lang = get_user_lang(config.ADMIN_USER_ID)
                        amount = _fmt_billing_amount(
                            master_billing.get("amount"),
                            master_billing.get("currency") or "$",
                            lang,
                            period_months=normalize_billing_period(master_billing.get("billing_period_months")),
                        )
                        text = _("billing_payment_reminder", lang, name=_("master_server_name", lang),
                                 amount=amount, date=next_date.strftime("%d.%m.%Y"))
                        await bot.send_message(config.ADMIN_USER_ID, text, parse_mode="HTML")
                        master_billing["last_notified"] = now.isoformat()
                        await set_bot_config("master_billing", master_billing)
    except Exception as e:
        logging.error(f"Master Billing reminders task error: {e}")


async def billing_reminders_task(bot: Bot):
    await asyncio.sleep(10)

    while True:
        try:
            # Check master server billing & provider
            from core.config import get_bot_config
            await resolve_master_provider(await get_bot_config("master_billing", {}))
            await _notify_master_billing(bot)

            # Check nodes billing
            nodes = await nodes_db.Node.all()
            for node_obj in nodes:
                provider_name = getattr(node_obj, "provider_name", None)
                ip = getattr(node_obj, "ip", None)
                reminder_enabled = getattr(node_obj, "reminder_enabled", False)
                next_payment_date = getattr(node_obj, "next_payment_date", None)

                if not provider_name and ip and ip != "Unknown":
                    isp = await detect_provider_by_ip(ip)
                    if isp:
                        node_obj.provider_name = isp
                        node_obj.is_cloud = True
                        await node_obj.save(update_fields=["provider_name", "is_cloud"])
                        provider_name = isp

                if reminder_enabled and next_payment_date:
                    import datetime
                    now = datetime.datetime.now(datetime.timezone.utc)
                    if next_payment_date.tzinfo is None:
                        payment_date = next_payment_date.replace(tzinfo=datetime.timezone.utc)
                    else:
                        payment_date = next_payment_date
                    delta = payment_date - now
                    if datetime.timedelta(0) < delta <= datetime.timedelta(days=3):
                        lang = get_user_lang(config.ADMIN_USER_ID)
                        date_str = payment_date.strftime("%d.%m.%Y")
                        node_name = getattr(node_obj, "name", None) or "Unknown"
                        amount_str = _fmt_billing_amount(
                            getattr(node_obj, "billing_amount", None),
                            getattr(node_obj, "currency", None) or "$",
                            lang,
                            period_months=normalize_billing_period(getattr(node_obj, "billing_period_months", 1)),
                        )
                        node_title = f"{node_name} ({provider_name})" if provider_name else node_name
                        text = _("billing_payment_reminder", lang, name=html.escape(node_title),
                                 amount=amount_str, date=date_str)
                        await bot.send_message(config.ADMIN_USER_ID, text, parse_mode="HTML")
                        node_obj.reminder_enabled = False
                        await node_obj.save(update_fields=["reminder_enabled"])
        except Exception as e:
            logging.error(f"Billing reminders task error: {e}")

        await asyncio.sleep(86400)


async def cq_billing_change_currency(callback: types.CallbackQuery, state: FSMContext):
    from core.keyboards import get_billing_currency_keyboard
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if user_id != config.ADMIN_USER_ID:
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    token = callback.data.split("_")[3]
    keyboard = get_billing_currency_keyboard(token, is_master=False, lang=lang)
    await callback.message.edit_text(_("billing_change_currency", lang), reply_markup=keyboard)
    await callback.answer()


async def cq_master_billing_change_currency(callback: types.CallbackQuery, state: FSMContext):
    from core.keyboards import get_billing_currency_keyboard
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if user_id != config.ADMIN_USER_ID:
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    keyboard = get_billing_currency_keyboard(token="", is_master=True, lang=lang)
    await callback.message.edit_text(_("billing_change_currency", lang), reply_markup=keyboard)
    await callback.answer()


async def cq_billing_set_currency(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if user_id != config.ADMIN_USER_ID:
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    parts = callback.data.split("_")
    token = parts[3]
    currency = parts[4]

    t_hash = nodes_db._get_token_hash(token)
    node_obj = await nodes_db.Node.get_or_none(token_hash=t_hash)
    if node_obj:
        node_obj.currency = currency
        await node_obj.save(update_fields=["currency"])
        await callback.answer(_("billing_currency_success", lang, currency=currency))
        node = await nodes_db.get_node_by_token(token)
        if node:
            keyboard = get_node_billing_keyboard(token, node, lang)
            text = _render_node_billing_text(node, lang)
            await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
            return
    await callback.answer()


async def cq_master_billing_set_currency(callback: types.CallbackQuery, state: FSMContext):
    from core.config import get_bot_config, set_bot_config
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if user_id != config.ADMIN_USER_ID:
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    parts = callback.data.split("_")
    currency = parts[4]

    mb = await get_bot_config("master_billing") or {}
    mb["currency"] = currency
    await set_bot_config("master_billing", mb)

    await callback.answer(_("billing_currency_success", lang, currency=currency))

    keyboard = get_master_billing_keyboard(mb, lang)
    provider = await resolve_master_provider(mb)
    text = _render_master_billing_text(mb, lang, provider=provider)

    await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")


async def cq_billing_change_period(callback: types.CallbackQuery):
    from core.keyboards import get_billing_period_keyboard
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if user_id != config.ADMIN_USER_ID:
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    token = callback.data.split("_")[3]
    node = await nodes_db.get_node_by_token(token)
    if not node:
        await callback.answer("Node not found", show_alert=True)
        return
    current_period = normalize_billing_period(node.get("billing_period_months"))
    keyboard = get_billing_period_keyboard(token, is_master=False, current_period=current_period, lang=lang)
    await callback.message.edit_text(_("billing_select_period_prompt", lang), reply_markup=keyboard)
    await callback.answer()


async def cq_master_billing_change_period(callback: types.CallbackQuery):
    from core.config import get_bot_config
    from core.keyboards import get_billing_period_keyboard
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if user_id != config.ADMIN_USER_ID:
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    mb = await get_bot_config("master_billing") or {}
    current_period = normalize_billing_period(mb.get("billing_period_months"))
    keyboard = get_billing_period_keyboard(token="", is_master=True, current_period=current_period, lang=lang)
    await callback.message.edit_text(_("billing_select_period_prompt", lang), reply_markup=keyboard)
    await callback.answer()


async def cq_billing_set_period(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if user_id != config.ADMIN_USER_ID:
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    parts = callback.data.split("_")
    if len(parts) < 5:
        await callback.answer()
        return
    token = parts[3]
    try:
        months = int(parts[4])
    except ValueError:
        await callback.answer()
        return
    if months not in VALID_PERIOD_MONTHS:
        await callback.answer()
        return

    t_hash = nodes_db._get_token_hash(token)
    node_obj = await nodes_db.Node.get_or_none(token_hash=t_hash)
    if node_obj:
        node_obj.billing_period_months = months
        await node_obj.save(update_fields=["billing_period_months"])
        await callback.answer(_("billing_period_success", lang))
        node = await nodes_db.get_node_by_token(token)
        if node:
            keyboard = get_node_billing_keyboard(token, node, lang)
            text = _render_node_billing_text(node, lang)
            await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
            return
    await callback.answer()


async def cq_master_billing_set_period(callback: types.CallbackQuery):
    from core.config import get_bot_config, set_bot_config
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if user_id != config.ADMIN_USER_ID:
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    parts = callback.data.split("_")
    if len(parts) < 5:
        await callback.answer()
        return
    try:
        months = int(parts[4])
    except ValueError:
        await callback.answer()
        return
    if months not in VALID_PERIOD_MONTHS:
        await callback.answer()
        return

    mb = await get_bot_config("master_billing") or {}
    mb["billing_period_months"] = months
    await set_bot_config("master_billing", mb)

    await callback.answer(_("billing_period_success", lang))
    keyboard = get_master_billing_keyboard(mb, lang)
    provider = await resolve_master_provider(mb)
    text = _render_master_billing_text(mb, lang, provider=provider)
    await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
