import asyncio
import logging
import re
import shlex

from aiogram import Dispatcher, F, types
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton

from core import config
from core.auth import is_allowed, send_access_denied_message
from core.i18n import I18nFilter, _, get_user_lang
from core.messaging import delete_previous_message
from core.shared_state import LAST_MESSAGE_IDS
from core.utils import detect_xray_client, escape_html

BUTTON_KEY = "btn_xray"


def get_button() -> KeyboardButton:
    return KeyboardButton(text=_(BUTTON_KEY, config.DEFAULT_LANGUAGE))


def register_handlers(dp: Dispatcher):
    dp.message(I18nFilter(BUTTON_KEY))(updatexray_handler)
    dp.callback_query(F.data == "confirm_xray_update")(run_xray_update)


async def updatexray_handler(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    chat_id = message.chat.id
    lang = get_user_lang(user_id)
    if config.DEPLOY_MODE == "docker" and config.INSTALL_MODE == "secure":
        await message.answer(
            "Xray updates are unavailable in secure Docker mode."
            if lang == "en"
            else "Обновление Xray недоступно в безопасном режиме Docker."
        )
        return
    command = "updatexray"
    if not is_allowed(user_id, command):
        await send_access_denied_message(message.bot, user_id, chat_id, command)
        return
    await message.bot.send_chat_action(chat_id=chat_id, action="typing")
    await delete_previous_message(user_id, command, chat_id, message.bot)
    sent_msg = await message.answer(_("xray_detecting", lang))
    LAST_MESSAGE_IDS.setdefault(user_id, {})[command] = sent_msg.message_id
    try:
        client, container_name, setup_variant = await detect_xray_client()
        if not client:
            try:
                await message.bot.edit_message_text(
                    _("xray_detect_fail", lang),
                    chat_id=chat_id,
                    message_id=sent_msg.message_id,
                )
            except TelegramBadRequest:
                pass
            return
        client_name_display = client.capitalize()
        if client == "3x-ui":
            client_name_display = "3X-UI"
        if setup_variant == "akiyamov":
            client_name_display = f"{client.capitalize()} (Akiyamov)"
        container_display = escape_html(container_name) if container_name else None

        # Store detection results for the confirmation callback
        await state.update_data(
            xray_client=client,
            xray_container=container_name,
            xray_setup_variant=setup_variant,
            xray_client_display=client_name_display,
        )

        if container_display:
            detect_text = _(
                "xray_detected_start_update",
                lang,
                client=client_name_display,
                container=container_display,
            )
        else:
            detect_text = _(
                "xray_detected_start_update_native",
                lang,
                client=client_name_display,
            )

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=_("btn_confirm_xray_update", lang),
                        callback_data="confirm_xray_update",
                        style="success"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text=_("btn_cancel", lang), callback_data="back_to_menu", style="danger"
                    )
                ],
            ]
        )
        try:
            await message.bot.edit_message_text(
                detect_text,
                chat_id=chat_id,
                message_id=sent_msg.message_id,
                parse_mode="HTML",
                reply_markup=keyboard,
            )
        except TelegramBadRequest:
            pass
    except Exception as e:
        logging.error(f"Error in updatexray_handler: {e}")
        error_msg = _("xray_error_generic", lang, error=str(e))
        try:
            await message.bot.edit_message_text(
                error_msg,
                chat_id=chat_id,
                message_id=sent_msg.message_id,
                parse_mode="HTML",
            )
        except TelegramBadRequest:
            await message.answer(error_msg, parse_mode="HTML")


def _xray_commands(client, container_name, setup_variant):
    update_cmd = ""
    version_cmd = ""
    safe_container = shlex.quote(container_name) if container_name else None
    if client == "amnezia":
        check_tools = "command -v wget >/dev/null && command -v unzip >/dev/null"
        try_apk = "command -v apk >/dev/null && apk add --no-cache wget unzip"
        try_apt = "command -v apt-get >/dev/null && (apt-get update && apt-get install -y wget unzip)"
        install_chain = f"({check_tools}) || ({try_apk}) || ({try_apt})"
        clean_apk = "command -v apk >/dev/null && apk del wget unzip"
        clean_apt = "command -v apt-get >/dev/null && apt-get remove -y wget unzip"
        clean_chain = f"({clean_apk}) || ({clean_apt}) || true"
        update_cmd = (
            f'docker exec {safe_container} /bin/sh -c "{install_chain} && rm -f Xray-linux-64.zip xray geoip.dat '
            'geosite.dat && wget -q -O Xray-linux-64.zip https://github.com/XTLS/Xray-core/releases/latest/'
            'download/Xray-linux-64.zip && wget -q -O geoip.dat https://github.com/v2fly/geoip/releases/latest/'
            'download/geoip.dat && wget -q -O geosite.dat https://github.com/v2fly/domain-list-community/'
            'releases/latest/download/dlc.dat && unzip -o Xray-linux-64.zip xray && cp xray /usr/bin/xray && cp '
            'geoip.dat /usr/bin/geoip.dat && cp geosite.dat /usr/bin/geosite.dat && rm Xray-linux-64.zip xray '
            f'geoip.dat geosite.dat && {clean_chain}" && docker restart {safe_container}'
        )
        version_cmd = f"docker exec {safe_container} /usr/bin/xray version"
    elif client == "3x-ui":
        if setup_variant == "native":
            update_cmd = "echo y | x-ui update"
            version_cmd = "/usr/local/x-ui/bin/xray-linux-* version"
        else:
            update_cmd = f"docker exec {safe_container} bash -c 'echo y | x-ui update'"
            version_cmd = f"docker exec {safe_container} bash -c '/usr/local/x-ui/bin/xray-linux-* version'"
    elif client == "marzban":
        check_deps = (
            "command -v unzip >/dev/null 2>&1 || (DEBIAN_FRONTEND=noninteractive apt-get update -y && apt-get "
            "install -y unzip wget)"
        )

        if setup_variant == "akiyamov":
            # Akiyamov's Marzban setup uses different paths
            xray_dir = "/opt/xray-vps-setup/marzban_lib/xray-core"
            env_path = "/opt/xray-vps-setup/.env"
            xray_path = f"{xray_dir}/xray"
            dl_cmd = (
                f"mkdir -p {xray_dir} && cd {xray_dir} && wget -q -O Xray-linux-64.zip https://github.com/XTLS/"
                "Xray-core/releases/latest/download/Xray-linux-64.zip && wget -q -O geoip.dat https://github.com/"
                "v2fly/geoip/releases/latest/download/geoip.dat && wget -q -O geosite.dat https://github.com/"
                "v2fly/domain-list-community/releases/latest/download/dlc.dat && unzip -o Xray-linux-64.zip xray "
                "&& chmod +x xray && rm Xray-linux-64.zip"
            )
            update_env = (
                f"if [ -f {env_path} ]; then sed -i 's|^#*XRAY_EXECUTABLE_PATH=.*|XRAY_EXECUTABLE_PATH="
                f"{xray_path}|' {env_path}; if ! grep -q '^XRAY_EXECUTABLE_PATH=' {env_path}; then echo "
                f"'XRAY_EXECUTABLE_PATH={xray_path}' >> {env_path}; fi; fi"
            )
            # Try to find docker-compose directory
            compose_dir = "/opt/xray-vps-setup"
            restart_cmd = (
                f"cd {compose_dir} && (docker compose down && docker compose up -d) || (docker-compose down && "
                "docker-compose up -d)"
            )
            update_cmd = f"{check_deps} && {dl_cmd} && {update_env} && {restart_cmd}"
            version_cmd = f"docker exec {safe_container} {xray_path} version"
        else:
            # Standard Marzban setup
            xray_dir = "/var/lib/marzban/xray-core"
            env_path = "/opt/marzban/.env"
            xray_path = f"{xray_dir}/xray"
            dl_cmd = (
                f"mkdir -p {xray_dir} && cd {xray_dir} && wget -q -O Xray-linux-64.zip https://github.com/XTLS/"
                "Xray-core/releases/latest/download/Xray-linux-64.zip && wget -q -O geoip.dat https://github.com/"
                "v2fly/geoip/releases/latest/download/geoip.dat && wget -q -O geosite.dat https://github.com/"
                "v2fly/domain-list-community/releases/latest/download/dlc.dat && unzip -o Xray-linux-64.zip xray "
                "&& rm Xray-linux-64.zip"
            )
            update_env = (
                f"if [ -f {env_path} ]; then if ! grep -q '^XRAY_EXECUTABLE_PATH=' {env_path}; then echo "
                f"'XRAY_EXECUTABLE_PATH={xray_path}' >> {env_path}; fi; fi"
            )
            restart_cmd = f"docker restart {safe_container}"
            update_cmd = f"{check_deps} && {dl_cmd} && {update_env} && {restart_cmd}"
            version_cmd = f"docker exec {safe_container} {xray_path} version"
    return update_cmd, version_cmd


async def run_xray_update(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    lang = get_user_lang(user_id)
    if config.DEPLOY_MODE == "docker" and config.INSTALL_MODE == "secure":
        await callback.answer(
            "Xray updates are unavailable in secure Docker mode."
            if lang == "en"
            else "Обновление Xray недоступно в безопасном режиме Docker.",
            show_alert=True,
        )
        return
    if not is_allowed(user_id, "updatexray"):
        await callback.answer(_("access_denied_generic", lang), show_alert=True)
        return
    data = await state.get_data()
    client = data.get("xray_client")
    container_name = data.get("xray_container")
    setup_variant = data.get("xray_setup_variant")
    client_name_display = data.get("xray_client_display", "Unknown")

    if not client:
        await callback.message.edit_text(_("xray_detect_fail", lang))
        await state.clear()
        return

    await callback.message.edit_text(
        _("xray_updating", lang, client=client_name_display), parse_mode="HTML"
    )

    try:
        version = _("xray_version_unknown", lang)
        update_cmd, version_cmd = _xray_commands(client, container_name, setup_variant)
        process_update = await asyncio.create_subprocess_shell(
            update_cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout_update, stderr_update = await process_update.communicate()
        if process_update.returncode != 0:
            error_output = stderr_update.decode(
                "utf-8", "ignore"
            ) or stdout_update.decode("utf-8", "ignore")
            raise Exception(
                _(
                    "xray_update_error",
                    lang,
                    client=client_name_display,
                    error=escape_html(error_output),
                )
            )
        # For 3x-ui, try to parse panel version from update output first
        if client == "3x-ui":
            update_output = stdout_update.decode("utf-8", "ignore")
            panel_match = re.search(r"x-ui\s+v?([\d\.]+)\s+updating finished", update_output)
            if panel_match:
                version = panel_match.group(1)
        process_version = await asyncio.create_subprocess_shell(
            version_cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout_version, stderr_dummy = await process_version.communicate()
        version_output = stdout_version.decode("utf-8", "ignore")
        version_match = re.search("Xray\\s+([\\d\\.]+)", version_output)
        if version_match:
            version = version_match.group(1)
        final_message = _(
            "xray_update_success", lang, client=client_name_display, version=version
        )
        try:
            await callback.message.edit_text(
                final_message, parse_mode="HTML"
            )
        except TelegramBadRequest:
            await callback.message.answer(final_message, parse_mode="HTML")
    except Exception as e:
        logging.error(f"Error in run_xray_update: {e}")
        error_msg = _("xray_error_generic", lang, error=str(e))
        try:
            await callback.message.edit_text(
                error_msg, parse_mode="HTML"
            )
        except TelegramBadRequest:
            await callback.message.answer(error_msg, parse_mode="HTML")
    finally:
        await state.clear()
