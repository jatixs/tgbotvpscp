import asyncio
import logging
import os

from aiogram import Dispatcher, types
from aiogram.fsm.context import FSMContext
from aiogram.types import KeyboardButton

from core.config import DEFAULT_LANGUAGE, DEPLOY_MODE, INSTALL_MODE
from core.auth import is_allowed, send_access_denied_message
from core.i18n import I18nFilter
from core.i18n import get_text as _
from core.keyboards import get_main_reply_keyboard
from core.utils import escape_html

BUTTON_KEY = "btn_logs"


def get_button() -> KeyboardButton:
    return KeyboardButton(text=_(BUTTON_KEY, DEFAULT_LANGUAGE))


def register_handlers(dp: Dispatcher):
    dp.message(I18nFilter(BUTTON_KEY))(logs_handler)


async def logs_handler(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    if not is_allowed(user_id, "logs"):
        await send_access_denied_message(message.bot, user_id, message.chat.id, "logs")
        return
    await state.clear()
    main_keyboard = get_main_reply_keyboard(user_id)
    if DEPLOY_MODE == "docker" and INSTALL_MODE == "secure":
        await message.answer(
            _("logs_docker_secure_not_available", user_id), reply_markup=main_keyboard
        )
        return
    host_journalctl = None
    if DEPLOY_MODE == "docker" and INSTALL_MODE == "root":
        if os.path.exists("/host/usr/bin/journalctl"):
            host_journalctl = "/usr/bin/journalctl"
        elif os.path.exists("/host/bin/journalctl"):
            host_journalctl = "/bin/journalctl"
        else:
            await message.answer(
                _("logs_journalctl_not_found_in_host", user_id),
                reply_markup=main_keyboard,
            )
            return
    try:
        if host_journalctl:
            process = await asyncio.create_subprocess_exec(
                "chroot",
                "/host",
                host_journalctl,
                "-n",
                "20",
                "--no-pager",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        else:
            process = await asyncio.create_subprocess_exec(
                "journalctl",
                "-n",
                "20",
                "--no-pager",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        stdout, stderr = await process.communicate()
        if process.returncode == 0:
            log_output = stdout.decode().strip()
            escaped_output = escape_html(log_output)
            MAX_LENGTH = 3900
            if len(escaped_output) > MAX_LENGTH:
                escaped_output = escaped_output[:MAX_LENGTH] + "\n...(обрезано)"
            response_text = _("logs_header", user_id, log_output=escaped_output)
        else:
            error_message = escape_html(stderr.decode().strip())
            logging.error(f"Error reading logs: {error_message}")
            response_text = _("logs_read_error", user_id, error=error_message)
        await message.answer(
            response_text, reply_markup=main_keyboard, parse_mode="HTML"
        )
    except FileNotFoundError:
        binary_name = "chroot" if host_journalctl else "journalctl"
        logging.error(f"Command '{binary_name}' not found.")
        await message.answer(
            _("logs_journalctl_not_found", user_id), reply_markup=main_keyboard
        )
    except Exception as e:
        logging.error(f"Error running logs_handler: {e}")
        await message.answer(_("error_unexpected", user_id), reply_markup=main_keyboard)
