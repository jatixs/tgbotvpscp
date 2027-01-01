import logging

from aiogram import Dispatcher, F, types
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import KeyboardButton

from core import config, shared_state
from core.auth import (
    get_user_name,
    is_allowed,
    save_users_async,
    send_access_denied_message,
)
from core.config import ADMIN_USER_ID
from core.i18n import I18nFilter, _, get_user_lang
from core.keyboards import (
    get_back_keyboard,
    get_change_group_keyboard,
    get_delete_users_keyboard,
    get_group_selection_keyboard,
    get_manage_users_keyboard,
    get_self_delete_confirmation_keyboard,
)
from core.messaging import delete_previous_message
from core.telegram_security import revoke_context
from core.shared_state import ALERTS_CONFIG, ALLOWED_USERS, LAST_MESSAGE_IDS, USER_NAMES
from core.utils import AuditEvent, log_audit_event

BUTTON_KEY = "btn_users"


class ManageUsersStates(StatesGroup):
    waiting_for_user_id = State()
    waiting_for_group = State()


def get_button() -> KeyboardButton:
    return KeyboardButton(text=_(BUTTON_KEY, config.DEFAULT_LANGUAGE))


def register_handlers(dp: Dispatcher):
    dp.message(I18nFilter(BUTTON_KEY))(manage_users_handler)
    dp.message(I18nFilter("btn_my_id"))(text_get_id_handler)
    dp.message(StateFilter(ManageUsersStates.waiting_for_user_id))(process_add_user_id)
    dp.callback_query(
        StateFilter(ManageUsersStates.waiting_for_group),
        F.data.startswith("set_group_new_"),
    )(process_add_user_group)
    dp.callback_query(F.data == "back_to_manage_users")(cq_back_to_manage_users)
    dp.callback_query(F.data == "get_id_inline")(cq_get_id_inline)
    dp.callback_query(F.data == "add_user")(cq_add_user_start)
    dp.callback_query(F.data == "delete_user")(cq_delete_user_list)
    dp.callback_query(F.data.startswith("delete_user_"))(cq_delete_user_confirm)
    dp.callback_query(F.data.startswith("request_self_delete_"))(cq_request_self_delete)
    dp.callback_query(F.data.startswith("confirm_self_delete_"))(cq_confirm_self_delete)
    dp.callback_query(F.data == "back_to_delete_users")(cq_back_to_delete_users)
    dp.callback_query(F.data == "change_group")(cq_change_group_list)
    dp.callback_query(F.data.startswith("select_user_change_group_"))(
        cq_select_user_for_group_change
    )
    dp.callback_query(StateFilter(None), F.data.startswith("set_group_"))(
        cq_set_group_existing
    )


async def manage_users_handler(message: types.Message):
    user_id = message.from_user.id
    lang = get_user_lang(user_id)
    command = "manage_users"
    if not is_allowed(user_id, command):
        await message.bot.send_message(
            message.chat.id, _("access_denied_no_rights", lang)
        )
        return
    await delete_previous_message(user_id, command, message.chat.id, message.bot)
    user_list_items = []
    sorted_users = sorted(
        ALLOWED_USERS.items(),
        key=lambda item: USER_NAMES.get(str(item[0]), f"ID: {item[0]}").lower(),
    )
    for uid, group_key in sorted_users:
        if uid == ADMIN_USER_ID:
            continue
        group_display = (
            _("group_admins", lang) if is_allowed(uid, "manage_users") else _("group_users", lang)
        )
        user_name = USER_NAMES.get(str(uid), f"ID: {uid}")
        user_list_items.append(f" • {user_name} (<b>{group_display}</b>)")
    user_list = "\n".join(user_list_items)
    if not user_list:
        user_list = _("users_list_empty", lang)
    sent_message = await message.answer(
        _("users_menu_header", lang, user_list=user_list),
        reply_markup=get_manage_users_keyboard(lang, owner=user_id == ADMIN_USER_ID),
        parse_mode="HTML",
    )
    LAST_MESSAGE_IDS.setdefault(user_id, {})[command] = sent_message.message_id


async def text_get_id_handler(message: types.Message):
    user_id = message.from_user.id
    chat_id = message.chat.id
    lang = get_user_lang(user_id)
    command = "get_id"
    if not is_allowed(user_id, command):
        await send_access_denied_message(message.bot, user_id, chat_id, command)
        return
    await delete_previous_message(user_id, command, message.chat.id, message.bot)
    sent_message = await message.answer(
        _("my_id_text", lang, user_id=user_id), parse_mode="HTML"
    )
    LAST_MESSAGE_IDS.setdefault(user_id, {})[command] = sent_message.message_id


async def cq_get_id_inline(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    command = "get_id_inline"
    if not is_allowed(user_id, command):
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    try:
        await callback.message.edit_text(
            _("my_id_inline_text", lang, user_id=user_id),
            parse_mode="HTML",
            reply_markup=get_back_keyboard(lang, "back_to_manage_users"),
        )
        await callback.answer(f"Your ID: {user_id}")
    except TelegramBadRequest as e:
        if "message is not modified" in str(e):
            await callback.answer(_("users_already_here", lang))
        else:
            logging.error(f"Error in cq_get_id_inline (edit): {e}")
            await callback.answer(_("error_unexpected", lang), show_alert=True)
    except Exception as e:
        logging.error(f"Error in cq_get_id_inline: {e}")
        await callback.answer(_("error_unexpected", lang), show_alert=True)


async def cq_back_to_manage_users(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    command = "back_to_manage_users"
    if not is_allowed(user_id, command):
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    try:
        await state.clear()
        user_list_items = []
        sorted_users = sorted(
            ALLOWED_USERS.items(),
            key=lambda item: USER_NAMES.get(str(item[0]), f"ID: {item[0]}").lower(),
        )
        for uid, group_key in sorted_users:
            if uid == ADMIN_USER_ID:
                continue
            group_display = (
                _("group_admins", lang)
                if (group_key.get("group") if isinstance(group_key, dict) else group_key) == "admins"
                else _("group_users", lang)
            )
            user_name = USER_NAMES.get(str(uid), f"ID: {uid}")
            user_list_items.append(f" • {user_name} (<b>{group_display}</b>)")
        user_list = "\n".join(user_list_items)
        if not user_list:
            user_list = _("users_list_empty", lang)
        await callback.message.edit_text(
            _("users_menu_header", lang, user_list=user_list),
            reply_markup=get_manage_users_keyboard(lang, owner=user_id == ADMIN_USER_ID),
            parse_mode="HTML",
        )
        await callback.answer()
    except TelegramBadRequest as e:
        if "message is not modified" in str(e):
            await callback.answer(_("users_already_here", lang))
        else:
            logging.error(f"Error in cq_back_to_manage_users (edit): {e}")
            await callback.answer(_("error_unexpected", lang), show_alert=True)
    except Exception as e:
        logging.error(f"Error in cq_back_to_manage_users: {e}")
        await callback.answer(_("error_unexpected", lang), show_alert=True)


async def cq_add_user_start(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not is_allowed(user_id, "add_user"):
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    await callback.message.edit_text(
        _("users_add_title", lang),
        reply_markup=get_back_keyboard(lang, "back_to_manage_users"),
        parse_mode="HTML",
    )
    await state.set_state(ManageUsersStates.waiting_for_user_id)
    await callback.answer()


async def process_add_user_id(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    lang = get_user_lang(user_id)
    original_question_msg_id = None
    if user_id in LAST_MESSAGE_IDS and "manage_users" in LAST_MESSAGE_IDS[user_id]:
        original_question_msg_id = LAST_MESSAGE_IDS[user_id].get("manage_users")
    elif message.reply_to_message and message.reply_to_message.from_user.is_bot:
        original_question_msg_id = message.reply_to_message.message_id
    try:
        new_user_id = int(message.text.strip())
        if new_user_id in ALLOWED_USERS:
            await message.reply(_("users_add_exists", lang))
            return
        await state.update_data(new_user_id=new_user_id)
        prompt_text = _("users_add_group_prompt", lang)
        keyboard = get_group_selection_keyboard(lang, allow_admin=user_id == ADMIN_USER_ID)
        if original_question_msg_id:
            try:
                await message.bot.edit_message_text(
                    prompt_text,
                    chat_id=message.chat.id,
                    message_id=original_question_msg_id,
                    reply_markup=keyboard,
                )
                await message.delete()
            except TelegramBadRequest as edit_err:
                logging.warning(
                    f"Failed to edit message {original_question_msg_id} for group selection: {edit_err}. Sending a "
                    "new one."
                )
                await message.reply(prompt_text, reply_markup=keyboard)
        else:
            await message.reply(prompt_text, reply_markup=keyboard)
        await state.set_state(ManageUsersStates.waiting_for_group)
    except ValueError:
        await message.reply(_("users_add_invalid_id", lang))
    except Exception as e:
        logging.error(f"Error in process_add_user_id: {e}")
        await message.reply(_("error_unexpected", lang))


async def process_add_user_group(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not is_allowed(user_id, "add_user"):
        await state.clear()
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    try:
        group_key = callback.data.split("_")[-1]
        if group_key not in ["admins", "users"]:
            raise ValueError(f"Неверный ключ группы в callback_data: {group_key}")
        user_data = await state.get_data()
        new_user_id = user_data.get("new_user_id")
        if not new_user_id:
            raise ValueError(_("users_add_fsm_error", lang))
        if (new_user_id <= 0 or new_user_id in ALLOWED_USERS
                or (group_key == "admins" and user_id != ADMIN_USER_ID)):
            await state.clear()
            await callback.answer(_("access_denied_generic", lang), show_alert=True)
            return
        ALLOWED_USERS[new_user_id] = {"group": group_key, "password_hash": None}
        try:
            await save_users_async()
        except Exception:
            ALLOWED_USERS.pop(new_user_id, None)
            raise
        new_user_name = await get_user_name(callback.bot, new_user_id)
        logging.info(
            f"Admin {user_id} added user {new_user_name} ({new_user_id}) to group '{group_key}'"
        )
        # Audit logging
        log_audit_event(
            AuditEvent.USER_ADDED,
            user_id,
            details={"target_user_id": new_user_id, "username": new_user_name, "role": group_key},
            severity="WARNING"
        )
        group_display = (
            _("group_admins", lang) if group_key == "admins" else _("group_users", lang)
        )
        await callback.message.edit_text(
            _(
                "users_add_success",
                lang,
                user_name=new_user_name,
                user_id=new_user_id,
                group=group_display,
            ),
            parse_mode="HTML",
            reply_markup=get_back_keyboard(lang, "back_to_manage_users"),
        )
        await state.clear()
    except Exception as e:
        logging.error(f"Error in process_add_user_group: {e}")
        await callback.message.edit_text(
            f"{_('error_unexpected', lang)}: {e}",
            reply_markup=get_back_keyboard(lang, "back_to_manage_users"),
        )
    finally:
        await callback.answer()


async def cq_delete_user_list(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not is_allowed(user_id, "delete_user"):
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    keyboard = get_delete_users_keyboard(user_id)
    await callback.message.edit_text(
        _("users_delete_title", lang), reply_markup=keyboard, parse_mode="HTML"
    )
    await callback.answer()


async def cq_delete_user_confirm(callback: types.CallbackQuery):
    admin_id = callback.from_user.id
    lang = get_user_lang(admin_id)
    if not is_allowed(admin_id, callback.data):
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    try:
        user_id_to_delete = int(callback.data.split("_")[-1])
        if user_id_to_delete == ADMIN_USER_ID:
            await callback.answer(_("users_delete_cant_admin", lang), show_alert=True)
            return
        if admin_id != ADMIN_USER_ID and is_allowed(user_id_to_delete, "manage_users"):
            await callback.answer(_("access_denied_generic", lang), show_alert=True)
            return
        if user_id_to_delete not in ALLOWED_USERS:
            await callback.answer(_("users_delete_not_found", lang), show_alert=True)
            keyboard = get_delete_users_keyboard(admin_id)
            await callback.message.edit_reply_markup(reply_markup=keyboard)
            return
        deleted_user_name = USER_NAMES.get(
            str(user_id_to_delete), f"ID: {user_id_to_delete}"
        )
        deleted_group_key = ALLOWED_USERS.pop(user_id_to_delete, "unknown")
        USER_NAMES.pop(str(user_id_to_delete), None)
        ALERTS_CONFIG.pop(user_id_to_delete, None)
        shared_state.USER_SETTINGS.pop(user_id_to_delete, None)
        await revoke_context(user_id_to_delete, callback.bot)
        await save_users_async()
        from core.utils import save_alerts_config_async

        await save_alerts_config_async()
        from core.i18n import save_user_settings_async

        await save_user_settings_async()
        logging.info(
            f"Admin {admin_id} deleted user {deleted_user_name} ({user_id_to_delete}) from group '{deleted_group_key}'"
        )
        # Audit logging
        log_audit_event(
            AuditEvent.USER_DELETED,
            admin_id,
            details={"target_user_id": user_id_to_delete, "username": deleted_user_name, "role": deleted_group_key},
            severity="WARNING"
        )
        keyboard = get_delete_users_keyboard(admin_id)
        await callback.message.edit_text(
            _("users_delete_success_text", lang, user_name=deleted_user_name),
            reply_markup=keyboard,
            parse_mode="HTML",
        )
        await callback.answer(
            _("users_delete_success_alert", lang, user_name=deleted_user_name),
            show_alert=False,
        )
    except Exception as e:
        logging.error(f"Error in cq_delete_user_confirm: {e}")
        await callback.answer(_("error_unexpected", lang), show_alert=True)


async def cq_request_self_delete(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not is_allowed(user_id, callback.data):
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    try:
        user_id_to_delete = int(callback.data.split("_")[-1])
        if user_id != user_id_to_delete:
            await callback.answer(
                _("users_delete_self_id_mismatch", lang), show_alert=True
            )
            return
        if user_id_to_delete == ADMIN_USER_ID:
            await callback.answer(_("users_delete_cant_admin", lang), show_alert=True)
            return
        keyboard = get_self_delete_confirmation_keyboard(user_id)
        await callback.message.edit_text(
            _("users_delete_self_prompt", lang),
            reply_markup=keyboard,
            parse_mode="HTML",
        )
        await callback.answer()
    except Exception as e:
        logging.error(f"Error in cq_request_self_delete: {e}")
        await callback.answer(_("error_unexpected", lang), show_alert=True)


async def cq_confirm_self_delete(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not is_allowed(user_id, callback.data):
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    try:
        user_id_to_delete = int(callback.data.split("_")[-1])
        if user_id != user_id_to_delete:
            await callback.answer(
                _("users_delete_self_id_mismatch", lang), show_alert=True
            )
            return
        if user_id_to_delete == ADMIN_USER_ID:
            await callback.answer(_("users_delete_cant_admin", lang), show_alert=True)
            return
        deleted_user_name = USER_NAMES.get(
            str(user_id_to_delete), f"ID: {user_id_to_delete}"
        )
        deleted_group_key = ALLOWED_USERS.pop(user_id_to_delete, "unknown")
        USER_NAMES.pop(str(user_id_to_delete), None)
        ALERTS_CONFIG.pop(user_id_to_delete, None)
        shared_state.USER_SETTINGS.pop(user_id_to_delete, None)
        await revoke_context(user_id_to_delete, callback.bot)
        await save_users_async()
        from core.utils import save_alerts_config_async

        await save_alerts_config_async()
        from core.i18n import save_user_settings_async

        await save_user_settings_async()
        logging.info(
            f"User {deleted_user_name} ({user_id_to_delete}) removed themselves from group '{deleted_group_key}'"
        )
        await callback.message.delete()
        await callback.answer(_("users_delete_self_success", lang), show_alert=True)
    except Exception as e:
        logging.error(f"Error in cq_confirm_self_delete: {e}")
        await callback.answer(_("error_unexpected", lang), show_alert=True)


async def cq_back_to_delete_users(callback: types.CallbackQuery):
    await cq_delete_user_list(callback)


async def cq_change_group_list(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not is_allowed(user_id, "change_group"):
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    keyboard = get_change_group_keyboard(user_id)
    await callback.message.edit_text(
        _("users_change_group_title", lang), reply_markup=keyboard, parse_mode="HTML"
    )
    await callback.answer()


async def cq_select_user_for_group_change(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if not is_allowed(user_id, callback.data):
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    try:
        user_id_to_change = int(callback.data.split("_")[-1])
        if user_id_to_change not in ALLOWED_USERS or user_id_to_change == ADMIN_USER_ID:
            await callback.answer(
                _("users_change_group_invalid", lang), show_alert=True
            )
            return
        user_name = USER_NAMES.get(str(user_id_to_change), f"ID: {user_id_to_change}")
        current_group_key = ALLOWED_USERS[user_id_to_change]
        if isinstance(current_group_key, dict):
            current_group_key = current_group_key["group"]
        current_group_display = (
            _("group_admins", lang)
            if current_group_key == "admins"
            else _("group_users", lang)
        )
        keyboard = get_group_selection_keyboard(lang, user_id_to_change)
        await callback.message.edit_text(
            _(
                "users_change_group_prompt",
                lang,
                user_name=user_name,
                group=current_group_display,
            ),
            reply_markup=keyboard,
            parse_mode="HTML",
        )
        await callback.answer()
    except Exception as e:
        logging.error(f"Error in cq_select_user_for_group_change: {e}")
        await callback.answer(_("error_unexpected", lang), show_alert=True)


async def cq_set_group_existing(callback: types.CallbackQuery, state: FSMContext):
    admin_id = callback.from_user.id
    lang = get_user_lang(admin_id)
    if not is_allowed(admin_id, callback.data):
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    try:
        parts = callback.data.split("_")
        if parts[2] == "new":
            logging.warning(
                f"cq_set_group_existing received callback for a new user: {callback.data}"
            )
            await callback.answer(
                _("error_internal", lang) + " (wrong handler)", show_alert=True
            )
            return
        user_id_to_change = int(parts[2])
        new_group_key = parts[3]
        if new_group_key not in ["admins", "users"]:
            raise ValueError(f"Invalid group key in callback_data: {new_group_key}")
        if user_id_to_change not in ALLOWED_USERS or user_id_to_change == ADMIN_USER_ID:
            await callback.answer(
                _("users_change_group_invalid", lang), show_alert=True
            )
            return
        old_group_key = ALLOWED_USERS[user_id_to_change]
        previous = old_group_key if isinstance(old_group_key, dict) else {}
        ALLOWED_USERS[user_id_to_change] = {**previous, "group": new_group_key}
        try:
            await save_users_async()
        except Exception:
            ALLOWED_USERS[user_id_to_change] = old_group_key
            raise
        await revoke_context(user_id_to_change, callback.bot)
        user_name = USER_NAMES.get(str(user_id_to_change), f"ID: {user_id_to_change}")
        logging.info(
            f"Admin {admin_id} changed group for {user_name} ({user_id_to_change}) from '{old_group_key}' to '"
            f"{new_group_key}'"
        )
        keyboard = get_change_group_keyboard(admin_id)
        new_group_display = (
            _("group_admins", lang)
            if new_group_key == "admins"
            else _("group_users", lang)
        )
        await callback.message.edit_text(
            _(
                "users_change_group_success_text",
                lang,
                user_name=user_name,
                group=new_group_display,
            ),
            reply_markup=keyboard,
            parse_mode="HTML",
        )
        await callback.answer(
            _("users_change_group_success_alert", lang, user_name=user_name)
        )
    except (IndexError, ValueError) as e:
        logging.error(
            f"Error parsing callback_data in cq_set_group_existing: {e} (data: {callback.data})"
        )
        await callback.answer(_("error_internal", lang), show_alert=True)
    except Exception as e:
        logging.error(f"Error in cq_set_group_existing: {e}")
        await callback.answer(_("error_unexpected", lang), show_alert=True)
