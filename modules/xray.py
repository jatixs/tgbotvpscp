import asyncio
import logging
import re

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

        if client != "3x-ui":
            detect_text += "\nXray v26.12.31 · SHA-256"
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


# Static script for both host and container installs. No Telegram input is
# interpolated into shell commands. Release digests are reviewed with this file.
_XRAY_INSTALL = r"""
set -eu
dest=$1
env_file=$2
if ! command -v unzip >/dev/null || ! command -v wget >/dev/null; then
    if command -v apk >/dev/null; then
        apk add --no-cache wget unzip
    else
        apt-get update
        DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends wget unzip
    fi
fi
mkdir -p "$dest"
work=$(mktemp -d "$dest/.xray.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
cd "$work"
wget -q -O core.zip https://github.com/XTLS/Xray-core/releases/download/v26.12.31/Xray-linux-64.zip
wget -q -O geoip.dat https://github.com/v2fly/geoip/releases/download/202612300344/geoip.dat
wget -q -O geosite.dat https://github.com/v2fly/domain-list-community/releases/download/20261231063245/dlc.dat
sha256sum -c - <<'HASHES'
0bbcb82064445b3bac014f36769a5edb0450572648663980b37348c4ecd2b6dd  core.zip
abfb82e23d03573848fd58c2504813a95ad409abec6e2b234f287a69bae54579  geoip.dat
1348511b7f8711e7c6f533847884f62c48269d86950663f58126c8ff0053468b  geosite.dat
HASHES
unzip -o core.zip xray
chmod 755 xray
./xray version
mkdir old
for item in xray geoip.dat geosite.dat; do
    if [ -f "$dest/$item" ]; then cp -p "$dest/$item" "old/$item"; fi
done
if [ -f "$env_file" ]; then cp -p "$env_file" old/env; fi
rollback() {
    for item in xray geoip.dat geosite.dat; do
        if [ -f "old/$item" ]; then mv -f "old/$item" "$dest/$item"; else rm -f "$dest/$item"; fi
    done
    if [ -f old/env ]; then cp -p old/env "$env_file"; fi
    rm -rf "$work"
}
trap rollback EXIT
for item in geoip.dat geosite.dat xray; do mv -f "$item" "$dest/$item"; done
if [ -f "$env_file" ]; then
    if grep -q '^#*XRAY_EXECUTABLE_PATH=' "$env_file"; then
        sed -i "s|^#*XRAY_EXECUTABLE_PATH=.*|XRAY_EXECUTABLE_PATH=$dest/xray|" "$env_file"
    else
        printf '\nXRAY_EXECUTABLE_PATH=%s/xray\n' "$dest" >> "$env_file"
    fi
fi
"$dest/xray" version
rm -rf "$dest/.xray-previous"
mv old "$dest/.xray-previous"
trap - EXIT
rm -rf "$work"
"""


def _xray_commands(client, container, variant):
    if client == "3x-ui" and variant == "native":
        return [["x-ui", "update"]], ["sh", "-c", "/usr/local/x-ui/bin/xray-linux-* version"]
    if not container or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", container):
        raise ValueError("Invalid container")
    docker = ["docker", "exec", "-i", container]
    if client == "3x-ui":
        return [docker + ["x-ui", "update"]], docker + ["sh", "-c", "/usr/local/x-ui/bin/xray-linux-* version"]
    restart = ["docker", "restart", container]
    if client == "amnezia":
        dest, env_file, prefix = "/usr/bin", "", docker
    elif client == "marzban":
        prefix = []
        if variant == "akiyamov":
            dest = "/opt/xray-vps-setup/marzban_lib/xray-core"
            env_file = "/opt/xray-vps-setup/.env"
            restart = ["sh", "-ec", "cd /opt/xray-vps-setup && (docker compose up -d || docker-compose up -d)"]
        else:
            dest, env_file = "/var/lib/marzban/xray-core", "/opt/marzban/.env"
    else:
        raise ValueError("Unsupported Xray client")
    install = prefix + ["sh", "-ec", _XRAY_INSTALL, "xray-install", dest, env_file]
    return [install, restart], docker + [f"{dest}/xray", "version"]


async def _run_command(argv, input_data=None):
    process = await asyncio.create_subprocess_exec(
        *argv, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(input_data or b""), 300)
    except (asyncio.TimeoutError, asyncio.CancelledError):
        if process.returncode is None:
            process.kill()
        await process.wait()
        raise
    if process.returncode:
        logging.warning("Xray operation failed (%s): %s", process.returncode, stderr[-500:].decode(errors="replace"))
        raise RuntimeError("Xray update failed")
    return stdout.decode("utf-8", "ignore")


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
        commands, version_cmd = _xray_commands(client, container_name, setup_variant)
        for command in commands:
            await _run_command(command, b"y\n" if client == "3x-ui" else None)
        version_output = await _run_command(version_cmd)
        version_match = re.search(r"Xray\s+([\d.]+)", version_output)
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
