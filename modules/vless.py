import io
import json
import logging

import qrcode
from aiogram import Dispatcher, F, types
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
)

from core import config
from core.auth import is_allowed
from core.i18n import I18nFilter, _, get_user_lang
from core.keyboards import get_back_keyboard, get_main_reply_keyboard
from core.messaging import delete_previous_message
from core.shared_state import LAST_MESSAGE_IDS
from core.utils import convert_json_to_vless, convert_vless_to_json, escape_html

BUTTON_KEY = "btn_vless"


MAX_UPLOAD = 10 * 1024 * 1024


class LimitedUpload(io.BytesIO):
    def write(self, data):
        if self.tell() + len(data) > MAX_UPLOAD:
            raise ValueError("File exceeds 10 MiB")
        return super().write(data)


class GenerateVlessStates(StatesGroup):
    waiting_for_file = State()
    waiting_for_name = State()


def get_button() -> KeyboardButton:
    return KeyboardButton(text=_(BUTTON_KEY, config.DEFAULT_LANGUAGE))


def register_handlers(dp: Dispatcher):
    dp.message(I18nFilter(BUTTON_KEY))(generate_vless_handler)
    dp.message(StateFilter(GenerateVlessStates.waiting_for_file), F.document)(
        process_vless_file
    )
    dp.message(StateFilter(GenerateVlessStates.waiting_for_file), F.text.startswith("vless://"))(
        process_vless_link
    )
    dp.message(StateFilter(GenerateVlessStates.waiting_for_name), F.text)(
        process_vless_name
    )
    dp.message(StateFilter(GenerateVlessStates.waiting_for_file))(
        process_vless_file_invalid
    )
    dp.message(StateFilter(GenerateVlessStates.waiting_for_name))(
        process_vless_name_invalid
    )


async def generate_vless_handler(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    lang = get_user_lang(user_id)
    command = "generate_vless"
    if not is_allowed(user_id, command):
        await message.bot.send_message(
            message.chat.id, _("access_denied_no_rights", lang)
        )
        return
    await delete_previous_message(user_id, command, message.chat.id, message.bot)
    cancel_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=_("btn_cancel", lang), callback_data="back_to_menu", style="danger"
                )
            ]
        ]
    )
    sent_message = await message.answer(
        _("vless_prompt_file", lang), reply_markup=cancel_keyboard, parse_mode="HTML"
    )
    LAST_MESSAGE_IDS.setdefault(user_id, {})[command] = sent_message.message_id
    await state.set_state(GenerateVlessStates.waiting_for_file)


async def process_vless_file(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    lang = get_user_lang(user_id)
    command = "generate_vless"

    # Initialize cancel keyboard at the start of function
    cancel_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=_("btn_cancel", lang), callback_data="back_to_menu", style="danger"
                )
            ]
        ]
    )

    original_question_msg_id = None
    if user_id in LAST_MESSAGE_IDS and command in LAST_MESSAGE_IDS[user_id]:
        original_question_msg_id = LAST_MESSAGE_IDS[user_id].pop(command)
        try:
            await message.bot.delete_message(
                chat_id=message.chat.id, message_id=original_question_msg_id
            )
        except TelegramBadRequest:
            pass
    try:
        await message.delete()
    except TelegramBadRequest:
        pass
    document = message.document
    if not document.file_name or not document.file_name.lower().endswith(".json"):
        sent_message = await message.answer(
            _("vless_error_not_json", lang),
            parse_mode="HTML",
            reply_markup=cancel_keyboard,
        )
        LAST_MESSAGE_IDS.setdefault(user_id, {})[command] = sent_message.message_id
        return
    try:
        if (document.file_size or 0) > MAX_UPLOAD:
            sent_message = await message.answer(
                "File is too large (max 10MB)",
                parse_mode="HTML",
                reply_markup=cancel_keyboard,
            )
            LAST_MESSAGE_IDS.setdefault(user_id, {})[command] = sent_message.message_id
            return

        file = await message.bot.get_file(document.file_id)
        if (file.file_size or 0) > MAX_UPLOAD:
            raise ValueError("File exceeds 10 MiB")
        with LimitedUpload() as buffer:
            await message.bot.download_file(file.file_path, destination=buffer)
            json_data = buffer.getvalue().decode("utf-8")

        # Security: Validate JSON safely with size limit
        if len(json_data) > 10 * 1024 * 1024:
            sent_message = await message.answer(
                "JSON data too large",
                parse_mode="HTML",
                reply_markup=cancel_keyboard,
            )
            LAST_MESSAGE_IDS.setdefault(user_id, {})[command] = sent_message.message_id
            return

        # Parse JSON safely
        try:
            json.loads(json_data)  # Validate it's valid JSON
        except json.JSONDecodeError:
            sent_message = await message.answer(
                _("vless_error_not_json", lang),
                parse_mode="HTML",
                reply_markup=cancel_keyboard,
            )
            LAST_MESSAGE_IDS.setdefault(user_id, {})[command] = sent_message.message_id
            return

        await state.update_data(json_data=json_data)
        cancel_keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=_("btn_cancel", lang), callback_data="back_to_menu", style="danger"
                    )
                ]
            ]
        )
        sent_message = await message.answer(
            _("vless_prompt_name", lang),
            parse_mode="HTML",
            reply_markup=cancel_keyboard,
        )
        LAST_MESSAGE_IDS.setdefault(user_id, {})[command] = sent_message.message_id
        await state.set_state(GenerateVlessStates.waiting_for_name)
    except Exception as e:
        logging.error(f"Error loading or reading VLESS JSON: {e}")
        await message.answer(_("vless_error_file_processing", lang, error=e))
        await state.clear()


async def process_vless_link(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    lang = get_user_lang(user_id)
    command = "generate_vless"

    if user_id in LAST_MESSAGE_IDS and command in LAST_MESSAGE_IDS[user_id]:
        try:
            await message.bot.delete_message(
                chat_id=message.chat.id, message_id=LAST_MESSAGE_IDS[user_id].pop(command)
            )
        except TelegramBadRequest:
            pass
    try:
        await message.delete()
    except TelegramBadRequest:
        pass

    try:
        json_data, custom_name = convert_vless_to_json(message.text.strip())

        # We need to send the json as a file and a QR code of the link
        # The user provided the link, but let's provide the JSON as a file back
        json_bytes = json_data.encode("utf-8")
        json_file = BufferedInputFile(json_bytes, filename=f"{custom_name or 'vless_config'}.json")

        qr_file = None
        try:
            qr = qrcode.QRCode(
                version=None,
                error_correction=qrcode.constants.ERROR_CORRECT_L,
                box_size=10,
                border=4,
            )
            qr.add_data(message.text.strip())
            qr.make(fit=True)
            img = qr.make_image(fill_color="black", back_color="white")
            img_buffer = io.BytesIO()
            img.save(img_buffer, format="PNG")
            img_buffer.seek(0)
            qr_file = BufferedInputFile(img_buffer.read(), filename="vless_qr.png")
        except Exception as qr_e:
            logging.warning(f"Could not generate QR code: {qr_e}")

        caption_text = _(
            "vless_success_json_caption",
            lang,
            name=escape_html(custom_name)
        )

        if qr_file:
            await message.bot.send_photo(
                chat_id=message.chat.id,
                photo=qr_file,
                caption=caption_text,
                parse_mode="HTML",
            )
        else:
            await message.bot.send_message(
                chat_id=message.chat.id,
                text=caption_text,
                parse_mode="HTML",
                disable_web_page_preview=True
            )

        await message.bot.send_document(
            chat_id=message.chat.id,
            document=json_file,
            caption="JSON Configuration File"
        )

        sent_message = await message.answer(
            _("vless_menu_return", lang), reply_markup=get_main_reply_keyboard(user_id)
        )
        LAST_MESSAGE_IDS.setdefault(user_id, {})["menu"] = sent_message.message_id

    except Exception as e:
        logging.error(f"Error parsing VLESS link: {e}")
        await message.answer(
            f"{_('error_unexpected', lang)}: {escape_html(str(e))}",
            reply_markup=get_back_keyboard(lang, "back_to_menu"),
        )
    finally:
        await state.clear()


async def process_vless_name(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    lang = get_user_lang(user_id)
    command = "generate_vless"
    if user_id in LAST_MESSAGE_IDS and command in LAST_MESSAGE_IDS[user_id]:
        try:
            await message.bot.delete_message(
                chat_id=message.chat.id,
                message_id=LAST_MESSAGE_IDS[user_id].pop(command),
            )
        except TelegramBadRequest:
            pass
    try:
        await message.delete()
    except TelegramBadRequest:
        pass
    try:
        custom_name = message.text.strip()
        user_data = await state.get_data()
        json_data = user_data.get("json_data")
        if not json_data:
            await message.answer(
                _("vless_error_no_json_session", lang),
                reply_markup=get_back_keyboard(lang, "back_to_menu"),
            )
            await state.clear()
            return
        vless_url = convert_json_to_vless(json_data, custom_name)
        if vless_url.startswith("⚠️"):
            await message.answer(
                vless_url, reply_markup=get_back_keyboard(lang, "back_to_menu")
            )
            await state.clear()
            return
        qr_file = None
        try:
            qr = qrcode.QRCode(
                version=None,
                error_correction=qrcode.constants.ERROR_CORRECT_L,
                box_size=10,
                border=4,
            )
            qr.add_data(vless_url)
            qr.make(fit=True)
            img = qr.make_image(fill_color="black", back_color="white")
            img_buffer = io.BytesIO()
            img.save(img_buffer, format="PNG")
            img_buffer.seek(0)
            qr_file = BufferedInputFile(img_buffer.read(), filename="vless_qr.png")
        except Exception as qr_e:
            logging.warning(f"Could not generate QR code: {qr_e}")

        caption_text = _(
            "vless_success_caption",
            lang,
            name=escape_html(custom_name),
            url=escape_html(vless_url),
        )

        if qr_file:
            await message.bot.send_photo(
                chat_id=message.chat.id,
                photo=qr_file,
                caption=caption_text,
                parse_mode="HTML",
            )
        else:
            await message.bot.send_message(
                chat_id=message.chat.id,
                text=caption_text,
                parse_mode="HTML",
                disable_web_page_preview=True
            )
        sent_message = await message.answer(
            _("vless_menu_return", lang), reply_markup=get_main_reply_keyboard(user_id)
        )
        LAST_MESSAGE_IDS.setdefault(user_id, {})["menu"] = sent_message.message_id
    except Exception as e:
        logging.error(f"Error generating VLESS or QR: {e}")
        await message.answer(
            f"{_('error_unexpected', lang)}: {escape_html(str(e))}",
            reply_markup=get_back_keyboard(lang, "back_to_menu"),
        )
    finally:
        await state.clear()


async def process_vless_file_invalid(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    lang = get_user_lang(user_id)
    command = "generate_vless"
    cancel_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=_("btn_cancel", lang), callback_data="back_to_menu", style="danger"
                )
            ]
        ]
    )
    sent_message = await message.reply(
        _("vless_error_not_file", lang), parse_mode="HTML", reply_markup=cancel_keyboard
    )
    LAST_MESSAGE_IDS.setdefault(user_id, {})[command] = sent_message.message_id


async def process_vless_name_invalid(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    lang = get_user_lang(user_id)
    command = "generate_vless"
    cancel_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=_("btn_cancel", lang), callback_data="back_to_menu", style="danger"
                )
            ]
        ]
    )
    sent_message = await message.reply(
        _("vless_error_not_text", lang), parse_mode="HTML", reply_markup=cancel_keyboard
    )
    LAST_MESSAGE_IDS.setdefault(user_id, {})[command] = sent_message.message_id
