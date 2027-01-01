import asyncio
import http.client
import json
import logging
import os
import re
import sys
import time
from collections import deque
from collections.abc import Callable
from datetime import datetime, timedelta


def _exec_watchdog_cmd(
    proc_coro, timeout: float | None = None, check: bool = False
) -> tuple[int, str, str]:
    async def _run():
        proc = await proc_coro
        try:
            coro = proc.communicate()
            stdout_b, stderr_b = (
                await asyncio.wait_for(coro, timeout=timeout)
                if timeout is not None
                else await coro
            )
        except asyncio.TimeoutError:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
            raise
        returncode = 0 if proc.returncode is None else proc.returncode
        stdout_text = stdout_b.decode("utf-8", errors="replace")
        stderr_text = stderr_b.decode("utf-8", errors="replace")
        if check and returncode != 0:
            raise RuntimeError(stderr_text.strip() or f"Command exited with {returncode}")
        return returncode, stdout_text, stderr_text

    return asyncio.run(_run())


def _read_watchdog_env(base_dir):
    env_file = os.path.join(base_dir, ".env")
    env = {}
    if os.path.exists(env_file):
        try:
            with open(env_file, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        v = v.strip().strip("\"'")
                        env[k.strip()] = v
        except (OSError, UnicodeError):
            logging.warning("Unable to read watchdog environment file")
    return env


def _crash_log_tail(base_dir, bot_service):
    error_tail = ""
    bot_log_path = os.path.join(base_dir, "logs", "bot", "bot.log")
    if os.path.exists(bot_log_path):
        try:
            with open(bot_log_path, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()
                error_tail = "".join(lines[-20:]).strip()
        except OSError:
            logging.debug("Unable to read bot log for crash alert", exc_info=True)

    if not error_tail:
        try:
            _rc, stdout_text, _stderr = _exec_watchdog_cmd(
                asyncio.create_subprocess_exec(
                    "journalctl", "-u", bot_service, "-n", "15", "--no-pager",
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                ),
                timeout=5,
            )
            if stdout_text:
                error_tail = stdout_text.strip()
        except Exception as exc:
            logging.debug(f"Failed to read journalctl error tail: {exc}")

    safe_tail = (error_tail or "No log traceback available")[:1200]
    safe_tail = (
        safe_tail.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    return safe_tail


def run_crash_alert_oneshot():
    """
    Ultra-lightweight oneshot handler for systemd OnFailure=tg-watchdog.service.
    Uses only standard library (http.client, json, os, asyncio) for instant
    startup and near-zero memory footprint (~7MB for ~1s, then exits).
    """
    base_dir = os.path.dirname(os.path.abspath(__file__))
    env = _read_watchdog_env(base_dir)

    token = env.get("TG_BOT_TOKEN")
    admin_id = env.get("TG_ADMIN_ID")
    bot_name = env.get("TG_BOT_NAME", "VPS Bot")
    lang = env.get("DEFAULT_LANGUAGE", "ru").lower()
    raw_service = env.get("TG_BOT_SERVICE_NAME", "tg-bot.service").strip()
    bot_service = raw_service if re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", raw_service) else "tg-bot.service"

    if not token or not admin_id:
        sys.exit(0)

    config_dir = os.path.join(base_dir, "config")
    restart_flag = os.path.join(config_dir, "restart_flag.txt")
    reboot_flag = os.path.join(config_dir, "reboot_flag.txt")

    # If restart or reboot flag exists, this was an intentional restart, NOT an unexpected crash!
    if os.path.exists(restart_flag) or os.path.exists(reboot_flag):
        sys.exit(0)

    # Read error from logs/bot/bot.log or journalctl
    safe_tail = _crash_log_tail(base_dir, bot_service)

    if lang == "ru":
        text = (
            f"🚨 <b>[{bot_name}] Аварийная остановка бота!</b>\n\n"
            f"Служба <code>{bot_service}</code> неожиданно упала.\n"
            f"<i>Systemd выполняет автоматический перезапуск службы...</i>\n\n"
            f"📋 <b>Последние строки лога:</b>\n<pre>{safe_tail}</pre>"
        )
    else:
        text = (
            f"🚨 <b>[{bot_name}] Bot Service Crashed!</b>\n\n"
            f"Service <code>{bot_service}</code> stopped unexpectedly.\n"
            f"<i>Systemd is automatically restarting the service...</i>\n\n"
            f"📋 <b>Recent log output:</b>\n<pre>{safe_tail}</pre>"
        )

    try:
        payload = json.dumps({
            "chat_id": int(admin_id),
            "text": text,
            "parse_mode": "HTML",
            "reply_markup": {"inline_keyboard": []},
        }, ensure_ascii=False).encode("utf-8")
        conn = http.client.HTTPSConnection("api.telegram.org", timeout=10)
        conn.request(
            "POST",
            f"/bot{token}/sendMessage",
            body=payload,
            headers={
                "Content-Type": "application/json",
                "Content-Length": str(len(payload)),
            },
        )
        resp = conn.getresponse()
        resp.read()
        conn.close()
    except Exception as exc:
        print(f"Failed to send crash alert: {exc}", file=sys.stderr)

    try:
        watchdog_log_dir = os.path.join(base_dir, "logs", "watchdog")
        os.makedirs(watchdog_log_dir, exist_ok=True)
        with open(os.path.join(watchdog_log_dir, "watchdog.log"), "a", encoding="utf-8") as f:
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            f.write(f"{now_str} [CRASH_ALERT] Sent crash notification for {bot_service}\n")
    except Exception as exc:
        print(f"Failed to write watchdog crash log: {exc}", file=sys.stderr)

    sys.exit(0)


if __name__ == "__main__" and ("--crash-alert" in sys.argv or "--oneshot" in sys.argv):
    run_crash_alert_oneshot()


try:
    import docker
    import docker.errors
    from docker.client import DockerClient

    DOCKER_AVAILABLE = True
except ImportError:
    DOCKER_AVAILABLE = False
BASE_DIR_WATCHDOG = os.path.dirname(__file__)
CORE_DIR_WATCHDOG = os.path.join(BASE_DIR_WATCHDOG, "core")
if CORE_DIR_WATCHDOG not in sys.path:
    sys.path.insert(0, BASE_DIR_WATCHDOG)
try:
    from core import config
    from core.i18n import get_text, load_user_settings
    from core.utils import escape_html
except ImportError as e:
    print(f"FATAL: Could not import core modules: {e}")
    print(
        "Ensure watchdog.py is run from the correct directory (/opt-tg-bot) and venv."
    )
    sys.exit(1)
ALERT_BOT_TOKEN = config.TOKEN
ALERT_ADMIN_ID = config.ADMIN_USER_ID
DEPLOY_MODE = config.DEPLOY_MODE
env_vars = _read_watchdog_env(BASE_DIR_WATCHDOG)
BOT_NAME = os.getenv("TG_BOT_NAME") or env_vars.get("TG_BOT_NAME", "VPS Bot")
if DEPLOY_MODE == "docker":
    BOT_SERVICE_NAME = (
        os.getenv("TG_BOT_CONTAINER_NAME") or env_vars.get("TG_BOT_CONTAINER_NAME")
        or f"tg-bot-{config.INSTALL_MODE}"
    )
else:
    BOT_SERVICE_NAME = "tg-bot.service"
WATCHDOG_SERVICE_NAME = "tg-watchdog.service"
CONFIG_DIR = config.CONFIG_DIR
RESTART_FLAG_FILE = config.RESTART_FLAG_FILE
REBOOT_FLAG_FILE = config.REBOOT_FLAG_FILE
BOT_LOG_DIR = config.BOT_LOG_DIR
WATCHDOG_LOG_DIR = config.WATCHDOG_LOG_DIR
CHECK_INTERVAL_SECONDS = 5
ALERT_COOLDOWN_SECONDS = 300
config.setup_logging(WATCHDOG_LOG_DIR, "watchdog")
last_alert_times = {}
bot_service_was_down_or_activating = False
status_alert_message_id = None
current_reported_state = None
down_time_start = None
last_service_start_dt = None

class WatchdogBroker:
    """Narrow client used by Compose instead of exposing the Docker API."""
    url = "http://watchdog-broker:8765"

    def state(self):
        import requests
        response = requests.get(self.url + "/state", timeout=10)
        if response.status_code == 404:
            return {"Status": "not_found"}
        response.raise_for_status()
        return response.json()

    def restart(self):
        import requests
        requests.post(self.url + "/restart", timeout=20).raise_for_status()

    def events(self):
        import requests
        with requests.get(self.url + "/events", stream=True, timeout=(10, None)) as response:
            response.raise_for_status()
            for line in response.iter_lines(chunk_size=1):
                if line:
                    yield json.loads(line)


docker_client: DockerClient | WatchdogBroker | None = None
if DEPLOY_MODE == "docker" and os.getenv("WATCHDOG_BROKER") == "1":
    docker_client = WatchdogBroker()
elif DEPLOY_MODE == "docker":
    if DOCKER_AVAILABLE:
        try:
            docker_client = docker.from_env()
            docker_client.ping()
            logging.info("Successfully connected to Docker API.")
        except docker.errors.DockerException:
            logging.critical(
                "Failed to connect to Docker socket. Make sure /var/run/docker.sock is mounted."
            )
            docker_client = None
        except Exception as e:
            logging.critical(
                f"Unexpected error initializing Docker client: {e}"
            )
            docker_client = None
    else:
        logging.critical(
            "Docker mode is set, but the 'docker' library is not installed! Watchdog will not work."
        )


def get_system_uptime_seconds() -> int:
    """Gets system uptime in seconds from /proc/uptime"""
    try:
        with open("/proc/uptime", "r") as f:
            return int(float(f.readline().split()[0]))
    except Exception:
        return 0


def format_time_watchdog(seconds: int, lang_id: int) -> str:
    """Formats seconds into human readable string localized"""
    if seconds <= 0:
        return "N/A"

    lang = getattr(config, "DEFAULT_LANGUAGE", "ru")
    try:
        from core.i18n import get_user_lang
        lang = get_user_lang(lang_id)
    except Exception as exc:
        logging.debug("Could not resolve language for watchdog timing message: %s", exc)

    days = seconds // 86400
    hours = (seconds % 86400) // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60

    parts = []
    if lang == "ru":
        if days > 0:
            parts.append(f"{days} дн.")
        if hours > 0:
            parts.append(f"{hours} ч.")
        if minutes > 0:
            parts.append(f"{minutes} мин.")
        parts.append(f"{secs} сек.")
    else:
        if days > 0:
            parts.append(f"{days}d")
        if hours > 0:
            parts.append(f"{hours}h")
        if minutes > 0:
            parts.append(f"{minutes}m")
        parts.append(f"{secs}s")

    return " ".join(parts)


def process_startup_flags():
    """Checks reboot/restart flags and notifies users"""
    import requests

    load_user_settings()

    if os.path.exists(RESTART_FLAG_FILE):
        try:
            with open(RESTART_FLAG_FILE, "r") as f:
                content = f.read().strip()

            if ":" in content:
                chat_id_str, message_id_str = content.split(":", 1)
                chat_id = int(chat_id_str)
                message_id = int(message_id_str)
                text = f"✅ {get_text('utils_bot_restarted', chat_id)}"

                url = f"https://api.telegram.org/bot{ALERT_BOT_TOKEN}/editMessageText"
                payload = {
                    "chat_id": chat_id,
                    "message_id": message_id,
                    "text": text,
                    "reply_markup": json.dumps({"inline_keyboard": []})
                }
                requests.post(url, data=payload, timeout=5)
                logging.info(f"Processed restart flag for chat {chat_id}")
        except Exception as e:
            logging.error(f"Error processing restart flag: {e}")
        finally:
            try:
                os.remove(RESTART_FLAG_FILE)
            except Exception as exc:
                logging.debug(f"Failed to remove restart flag file: {exc}")

    if os.path.exists(REBOOT_FLAG_FILE):
        try:
            with open(REBOOT_FLAG_FILE, "r") as f:
                uid_str = f.read().strip()

            if uid_str.isdigit():
                chat_id = int(uid_str)
                text = f"✅ {get_text('utils_server_rebooted', chat_id)}"

                url = f"https://api.telegram.org/bot{ALERT_BOT_TOKEN}/sendMessage"
                payload = {
                    "chat_id": chat_id,
                    "text": text,
                    "parse_mode": "HTML"
                }
                requests.post(url, data=payload, timeout=5)
                logging.info(f"Processed reboot flag for chat {chat_id}")
        except Exception as e:
            logging.error(f"Error processing reboot flag: {e}")
        finally:
            try:
                os.remove(REBOOT_FLAG_FILE)
            except Exception as exc:
                logging.debug(f"Failed to remove reboot flag file: {exc}")


def _format_watchdog_alert(message_key, alert_type, alert_prefix, kwargs):
    if not message_key:
        logging.error(
            f"send_or_edit_telegram_alert called with empty message_key for alert_type '{alert_type}'"
        )
        message_body = get_text("error_internal", ALERT_ADMIN_ID)
    else:
        message_body = get_text(message_key, ALERT_ADMIN_ID, **kwargs)

    text_to_send = f"{alert_prefix}{message_body}"

    extra_info = []
    if kwargs.get("downtime") and kwargs.get("downtime") != "N/A":
        extra_info.append(get_text("wd_downtime", ALERT_ADMIN_ID, value=kwargs['downtime']))
    if kwargs.get("uptime") and kwargs.get("uptime") != "N/A":
        extra_info.append(get_text("wd_uptime", ALERT_ADMIN_ID, value=kwargs['uptime']))

    if extra_info:
        text_to_send += "\n\n" + "\n".join(extra_info)
    return text_to_send


def send_or_edit_telegram_alert(
    message_key: str, alert_type: str, message_id_to_edit=None, **kwargs
):
    import requests

    global status_alert_message_id
    load_user_settings()

    current_time = time.time()
    apply_cooldown = alert_type in [
        "bot_restart_fail",
        "watchdog_config_error",
        "watchdog_error",
        "bot_service_error_on_start",
    ]
    if (
        apply_cooldown
        and current_time - last_alert_times.get(alert_type, 0) < ALERT_COOLDOWN_SECONDS
    ):
        logging.warning(f"Cooldown active for '{alert_type}', skipping notification.")
        return message_id_to_edit

    if alert_type in ["bot_service_up_ok", "watchdog_start"]:
        alert_prefix = ""
    else:
        alert_prefix = get_text("watchdog_alert_prefix", ALERT_ADMIN_ID) + "\n\n"

    text_to_send = _format_watchdog_alert(message_key, alert_type, alert_prefix, kwargs)

    message_sent_or_edited = False
    new_message_id = message_id_to_edit
    empty_kb = json.dumps({"inline_keyboard": []})

    if message_id_to_edit:
        url = f"https://api.telegram.org/bot{ALERT_BOT_TOKEN}/editMessageText"
        payload = {
            "chat_id": ALERT_ADMIN_ID,
            "message_id": message_id_to_edit,
            "text": text_to_send,
            "parse_mode": "HTML",
            "reply_markup": empty_kb
        }
        try:
            response = requests.post(url, data=payload, timeout=10)
            if response.status_code == 200:
                logging.info(f"Telegram message ID {message_id_to_edit} edited ('{alert_type}').")
                message_sent_or_edited = True
                if apply_cooldown:
                    last_alert_times[alert_type] = current_time
            elif response.status_code == 400:
                logging.debug(f"Message ID {message_id_to_edit} not changed.")
                message_sent_or_edited = True
            else:
                logging.warning(f"Error editing {message_id_to_edit}: {response.text}")
                status_alert_message_id = None
                new_message_id = None
        except Exception as e:
            logging.error(f"Error while editing: {e}")
            status_alert_message_id = None
            new_message_id = None

    if not message_sent_or_edited:
        url = f"https://api.telegram.org/bot{ALERT_BOT_TOKEN}/sendMessage"
        payload = {
            "chat_id": ALERT_ADMIN_ID,
            "text": text_to_send,
            "parse_mode": "HTML",
            "reply_markup": empty_kb
        }
        try:
            response = requests.post(url, data=payload, timeout=10)
            if response.status_code == 200:
                sent_data = response.json()
                new_message_id = sent_data.get("result", {}).get("message_id")
                logging.info(f"Telegram alert '{alert_type}' sent (ID {new_message_id}).")
                if apply_cooldown:
                    last_alert_times[alert_type] = current_time
            else:
                logging.error(f"Error sending '{alert_type}': {response.text}")
                new_message_id = None
        except Exception as e:
            logging.error(f"Error while sending '{alert_type}': {e}")
            new_message_id = None

    return new_message_id


def check_bot_log_for_errors():
    current_bot_log_file = os.path.join(BOT_LOG_DIR, "bot.log")
    try:
        if not os.path.exists(current_bot_log_file):
            yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
            yesterday_log = os.path.join(BOT_LOG_DIR, f"bot.log.{yesterday}")
            if os.path.exists(yesterday_log):
                current_bot_log_file = yesterday_log
            else:
                return (None, {})
        try:
            with open(current_bot_log_file, "r", encoding="utf-8", errors="ignore") as f:
                log_content = "".join(deque(f, maxlen=20))
        except OSError as exc:
            return ("watchdog_log_read_error", {"error": str(exc)})
        if "critical" in log_content.lower() or "error" in log_content.lower():
            last_error_line = ""
            for line in log_content.splitlines():
                if "ERROR" in line or "CRITICAL" in line:
                    last_error_line = line
            if last_error_line:
                return ("watchdog_log_error_found_details", {"details": f"...{escape_html(last_error_line)[-150:]}"})
            return ("watchdog_log_error_found_generic", {})
        return ("OK", {})
    except Exception as e:
        return ("watchdog_log_exception", {"error": escape_html(str(e))})


def parse_docker_timestamp(ts_str):
    try:
        ts = ts_str.replace("Z", "")
        if "." in ts:
            main, frac = ts.split(".", 1)
            ts = f"{main}.{frac[:6]}"
        return datetime.fromisoformat(ts)
    except Exception:
        return None


def parse_systemd_timestamp(ts_str):
    try:
        parts = ts_str.split()
        date_part = next((p for p in parts if p.count("-") == 2), None)
        time_part = next((p for p in parts if p.count(":") == 2), None)
        if date_part and time_part:
            return datetime.strptime(f"{date_part} {time_part}", "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def check_bot_service_systemd():
    actual_state = "unknown"
    status_output_full = "N/A"
    current_start_dt = None
    is_utc = False

    try:
        _rc, stdout_text, _stderr = _exec_watchdog_cmd(
            asyncio.create_subprocess_exec(
                "systemctl", "show", BOT_SERVICE_NAME, "-p", "ActiveState,SubState,ActiveEnterTimestamp",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            ),
            check=True,
        )
        props = {}
        for line in stdout_text.splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                props[k] = v.strip()

        active_state = props.get("ActiveState", "unknown")
        sub_state = props.get("SubState", "unknown")
        timestamp_str = props.get("ActiveEnterTimestamp", "")

        if active_state == "active" and sub_state == "running":
            actual_state = "active"
            current_start_dt = parse_systemd_timestamp(timestamp_str)
        elif active_state == "activating":
            actual_state = "activating"
        elif active_state == "inactive" or active_state == "failed":
            actual_state = "inactive" if active_state == "inactive" else "failed"
            _status_rc, status_stdout, _status_stderr = _exec_watchdog_cmd(
                asyncio.create_subprocess_exec(
                    "systemctl", "status", BOT_SERVICE_NAME,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
            )
            status_output_full = status_stdout.strip()

    except Exception as e:
        logging.error(f"Systemd check error: {e}")
        time.sleep(CHECK_INTERVAL_SECONDS)
        return

    def restart_service_systemd():
        try:
            _exec_watchdog_cmd(
                asyncio.create_subprocess_exec(
                    "sudo", "systemctl", "restart", BOT_SERVICE_NAME,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                ),
                check=True,
            )
        except Exception as e:
            send_or_edit_telegram_alert(
                "watchdog_restart_fail", "bot_restart_fail", None, service_name=BOT_SERVICE_NAME, error=str(e)
            )

    process_service_state(actual_state, status_output_full, restart_service_systemd, current_start_dt, is_utc)


def check_bot_service_docker():
    if not docker_client:
        return
    actual_state = "unknown"
    container_status = "not_found"
    current_start_dt = None
    is_utc = True
    container = None

    try:
        if isinstance(docker_client, WatchdogBroker):
            state = docker_client.state()
        else:
            container = docker_client.containers.get(BOT_SERVICE_NAME)
            state = container.attrs["State"]
        container_status = state["Status"]
        if container_status == "running":
            actual_state = "active"
            ts_str = state["StartedAt"]
            current_start_dt = parse_docker_timestamp(ts_str)
        elif container_status == "restarting":
            actual_state = "activating"
        elif container_status in ["exited", "dead"]:
            actual_state = "failed"
        else:
            actual_state = "inactive"
    except docker.errors.NotFound:
        actual_state = "inactive"
    except Exception as e:
        logging.error(f"Docker check error: {e}")
        time.sleep(CHECK_INTERVAL_SECONDS)
        return

    def restart_service_docker():
        if container or isinstance(docker_client, WatchdogBroker):
            try:
                if isinstance(docker_client, WatchdogBroker):
                    docker_client.restart()
                else:
                    container.restart(timeout=10)
            except Exception as e:
                send_or_edit_telegram_alert(
                    "watchdog_restart_fail", "bot_restart_fail", None, service_name=BOT_SERVICE_NAME, error=str(e)
                )

    process_service_state(
        actual_state, f"Docker status: {container_status}", restart_service_docker, current_start_dt, is_utc
    )


def _detect_service_restart(actual_state, current_start_dt, is_utc):
    global last_service_start_dt, bot_service_was_down_or_activating, down_time_start
    is_restart_detected = False

    if actual_state == "active" and current_start_dt:
        if last_service_start_dt is None:
            last_service_start_dt = current_start_dt
            now = datetime.utcnow() if is_utc else datetime.now()
            try:
                if (now - current_start_dt).total_seconds() < 120:
                    logging.info("Fresh bot startup detected.")
                    is_restart_detected = True
            except Exception as e:
                logging.warning(f"Error comparing time: {e}")

        elif current_start_dt != last_service_start_dt:
            logging.info("Startup time change detected.")
            last_service_start_dt = current_start_dt
            is_restart_detected = True

    if is_restart_detected:
        bot_service_was_down_or_activating = True
        if down_time_start is None:
            down_time_start = time.time()


def _service_recovery(message_kwargs):
    global down_time_start, bot_service_was_down_or_activating
    time.sleep(2)
    log_status_key, log_kwargs = check_bot_log_for_errors()

    if log_status_key == "OK":
        state_to_report = "active_ok"
        alert_type = "bot_service_up_ok"
        message_key = "watchdog_status_active_ok"

        downtime_str = "N/A"
        if down_time_start:
            d_seconds = int(time.time() - down_time_start)
            downtime_str = format_time_watchdog(d_seconds, ALERT_ADMIN_ID)
            down_time_start = None

        message_kwargs["downtime"] = downtime_str
        message_kwargs["uptime"] = format_time_watchdog(get_system_uptime_seconds(), ALERT_ADMIN_ID)
        process_startup_flags()

    elif log_status_key:
        state_to_report = "active_error"
        alert_type = "bot_service_up_error"
        message_key = "watchdog_status_active_error"
        message_kwargs["details"] = get_text(log_status_key, ALERT_ADMIN_ID, **log_kwargs)
        process_startup_flags()
    else:
        state_to_report = "active_ok"
        alert_type = "bot_service_up_no_log_file"
        message_key = "watchdog_status_active_log_fail"
        process_startup_flags()

    bot_service_was_down_or_activating = False
    return state_to_report, alert_type, message_key


def _report_service_state(state_to_report, message_key, alert_type, message_kwargs):
    global status_alert_message_id, current_reported_state
    try:
        if state_to_report and state_to_report != current_reported_state:
            msg_id = status_alert_message_id if state_to_report not in ["down", "restarting"] else None
            new_id = send_or_edit_telegram_alert(message_key, alert_type, msg_id, **message_kwargs)
            if new_id:
                status_alert_message_id = new_id
                current_reported_state = state_to_report
    except Exception as e:
        logging.error(f"Alert error: {e}")


def process_service_state(
    actual_state: str,
    status_output_full: str,
    restart_function: Callable[[], None],
    current_start_dt: datetime | None = None,
    is_utc: bool = False
):
    global \
        bot_service_was_down_or_activating, \
        down_time_start
    state_to_report = None
    alert_type = None
    message_key = None
    message_kwargs = {"bot_name": BOT_NAME}

    _detect_service_restart(actual_state, current_start_dt, is_utc)

    restart_flag_exists = os.path.exists(RESTART_FLAG_FILE)

    if restart_flag_exists and actual_state != "active":
        state_to_report = "restarting"
        alert_type = "bot_service_restarting"
        message_key = "watchdog_status_restarting_bot"
        bot_service_was_down_or_activating = True
        if down_time_start is None:
            down_time_start = time.time()

    elif restart_flag_exists and actual_state == "active":
        pass

    elif actual_state == "active":
        if bot_service_was_down_or_activating:
            state_to_report, alert_type, message_key = _service_recovery(message_kwargs)

    elif actual_state == "activating" and (not restart_flag_exists):
        state_to_report = "activating"
        alert_type = "bot_service_activating"
        message_key = "watchdog_status_activating"
        bot_service_was_down_or_activating = True
        if down_time_start is None:
            down_time_start = time.time()

    elif actual_state in ["inactive", "failed", "unknown"] and (not restart_flag_exists):
        state_to_report = "down"
        alert_type = "bot_service_down"
        message_key = "watchdog_status_down"
        if down_time_start is None:
            down_time_start = time.time()

        if actual_state == "failed":
            message_kwargs["reason"] = f" ({get_text('watchdog_status_down_failed', ALERT_ADMIN_ID)})"
        else:
            message_kwargs["reason"] = ""

        if not bot_service_was_down_or_activating:
            restart_function()
        bot_service_was_down_or_activating = True

    _report_service_state(state_to_report, message_key, alert_type, message_kwargs)


def run_docker_events_listener():
    """
    Event-driven Docker monitor using Docker socket event stream.
    Replaces busy polling with blocking kernel event stream.
    Wakes up ONLY when the container dies or starts.
    """
    if not docker_client:
        return
    logging.info(f"Docker event-driven watchdog active. Listening for events on '{BOT_SERVICE_NAME}'...")
    try:
        check_bot_service_docker()
        event_stream = docker_client.events() if isinstance(docker_client, WatchdogBroker) else docker_client.events(
            filters={"container": BOT_SERVICE_NAME, "event": ["die", "start", "restart"]},
            decode=True,
        )
        for event in event_stream:
            action = event.get("Action") or event.get("status")
            attrs = event.get("Actor", {}).get("Attributes", {})
            exit_code = event.get("exitCode", attrs.get("exitCode", "0"))

            if action == "die":
                if os.path.exists(RESTART_FLAG_FILE) or os.path.exists(REBOOT_FLAG_FILE):
                    logging.info("Container died during planned restart/reboot. Ignoring.")
                    continue
                if exit_code == "0":
                    logging.info("Container stopped cleanly (exitCode=0). Ignoring.")
                    continue

                logging.warning(f"Container '{BOT_SERVICE_NAME}' died unexpectedly (exitCode={exit_code}).")
                send_or_edit_telegram_alert(
                    "watchdog_status_down",
                    "bot_service_down",
                    None,
                    bot_name=BOT_NAME,
                    reason=f" (Exit Code {exit_code})",
                )
                try:
                    if isinstance(docker_client, WatchdogBroker):
                        docker_client.restart()
                    else:
                        c = docker_client.containers.get(BOT_SERVICE_NAME)
                        if c.status != "running":
                            c.restart(timeout=10)
                except Exception as exc:
                    logging.error(f"Failed to restart container: {exc}")
            elif action in ("start", "restart"):
                logging.info(f"Container '{BOT_SERVICE_NAME}' event '{action}'. Validating...")
                time.sleep(2)
                check_bot_service_docker()
    except Exception as exc:
        logging.error(f"Docker event stream interrupted: {exc}. Reverting to standard check.")
        check_bot_service_docker()
        time.sleep(CHECK_INTERVAL_SECONDS)


if __name__ == "__main__":
    if not ALERT_BOT_TOKEN or not ALERT_ADMIN_ID:
        sys.exit(1)
    load_user_settings()

    logging.info(f"Watchdog started. Mode: {DEPLOY_MODE}. Service: {BOT_SERVICE_NAME}")
    send_or_edit_telegram_alert("watchdog_status_restarting_wd", "watchdog_start", None, bot_name=BOT_NAME)

    while True:
        if DEPLOY_MODE == "docker":
            if DOCKER_AVAILABLE and docker_client:
                run_docker_events_listener()
            else:
                time.sleep(60)
        else:
            check_bot_service_systemd()
            time.sleep(CHECK_INTERVAL_SECONDS)
