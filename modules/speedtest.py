import asyncio
import concurrent.futures
import ipaddress
import json
import logging
import os
import platform
import re
import shutil
import time
from typing import Any

import aiohttp
import yaml
from aiogram import Bot, Dispatcher, types
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import KeyboardButton

from core import config
from core.auth import is_allowed, send_access_denied_message
from core.i18n import I18nFilter, _, get_user_lang
from core.messaging import delete_previous_message
from core.shared_state import LAST_MESSAGE_IDS
from core.utils import escape_html
from network_validation import is_valid_iperf_server, resolve_public_host

BUTTON_KEY = "btn_speedtest"
SERVER_LIST_URL = "https://export.iperf3serverlist.net/listed_iperf3_servers.json"
RU_SERVER_LIST_URL = "https://raw.githubusercontent.com/itdoginfo/russian-iperf3-servers/refs/heads/main/list.yml"
LOCAL_CACHE_FILE = os.path.join(config.CONFIG_DIR, "iperf_servers_cache.json")
LOCAL_RU_CACHE_FILE = os.path.join(config.CONFIG_DIR, "iperf_servers_ru_cache.yml")
SPEEDTEST_MODE_FILE = os.path.join(config.CONFIG_DIR, ".speedtest_mode")
MAX_SERVERS_TO_PING = 100
PING_COUNT = 3
PING_TIMEOUT_SEC = 2
IPERF_TEST_DURATION = 8
IPERF_PROCESS_TIMEOUT = 30.0
MAX_TEST_ATTEMPTS = 3
MESSAGE_EDIT_THROTTLE = {}
MIN_UPDATE_INTERVAL = 1.5

# Cache for speedtest mode
_SPEEDTEST_MODE_CACHE = None


async def _probe_ookla_version() -> bool:
    proc = await asyncio.create_subprocess_exec(
        "speedtest",
        "--version",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout_b, _ = await asyncio.wait_for(proc.communicate(), timeout=5)
    except asyncio.TimeoutError:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
        raise
    return proc.returncode == 0 and b"Speedtest by Ookla" in stdout_b


def _is_ookla_cli_installed() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(_probe_ookla_version())
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, _probe_ookla_version()).result()


def get_speedtest_mode() -> str:
    """
    Detect speedtest mode: 'OOKLA', 'IPERF3', or 'AUTO' (need geo-detection)
    Priority: 1) config file, 2) check if ookla is installed, 3) check if iperf3 is installed, 4) AUTO
    """
    global _SPEEDTEST_MODE_CACHE
    if _SPEEDTEST_MODE_CACHE is not None:
        return _SPEEDTEST_MODE_CACHE
    
    if os.path.exists(SPEEDTEST_MODE_FILE):
        try:
            with open(SPEEDTEST_MODE_FILE, 'r') as f:
                mode = f.read().strip().upper()
                if mode in ('OOKLA', 'RU'):
                    _SPEEDTEST_MODE_CACHE = 'OOKLA' if mode == 'OOKLA' else 'IPERF3'
                    return _SPEEDTEST_MODE_CACHE
        except (OSError, UnicodeError) as exc:
            logging.debug("Unable to read speedtest mode file: %s", exc)
    
    try:
        if _is_ookla_cli_installed():
            _SPEEDTEST_MODE_CACHE = 'OOKLA'
            return _SPEEDTEST_MODE_CACHE
    except (OSError, asyncio.TimeoutError) as exc:
        logging.debug("Ookla speedtest is unavailable: %s", exc)
    
    if shutil.which('iperf3'):
        _SPEEDTEST_MODE_CACHE = 'IPERF3'
        return _SPEEDTEST_MODE_CACHE
    
    _SPEEDTEST_MODE_CACHE = 'AUTO'
    return _SPEEDTEST_MODE_CACHE


def reset_speedtest_mode_cache():
    """Reset the speedtest mode cache to force re-detection"""
    global _SPEEDTEST_MODE_CACHE
    _SPEEDTEST_MODE_CACHE = None


def get_button() -> KeyboardButton:
    return KeyboardButton(text=_(BUTTON_KEY, config.DEFAULT_LANGUAGE))


def register_handlers(dp: Dispatcher):
    dp.message(I18nFilter(BUTTON_KEY))(speedtest_handler)


async def edit_status_safe(
    bot: Bot,
    chat_id: int,
    message_id: int | None,
    text: str,
    lang: str,
    force: bool = False,
):
    if not message_id:
        return message_id
    now = time.time()
    last_update = MESSAGE_EDIT_THROTTLE.get(message_id, 0)
    if not force and now - last_update < MIN_UPDATE_INTERVAL:
        return message_id
    try:
        await bot.edit_message_text(
            text, chat_id=chat_id, message_id=message_id, parse_mode="HTML"
        )
        MESSAGE_EDIT_THROTTLE[message_id] = now
        return message_id
    except Exception as e:
        logging.debug(f"edit_status_safe failed: {e}")
        return None


async def speedtest_progress_updater(
    bot: Bot,
    chat_id: int,
    message_id: int,
    start_time: float,
    lang: str,
    key: str = "speedtest_progress_downloading",
    key_params: dict = None,
    phase_cycle: tuple[str, ...] | None = None,
    phase_interval: int = 6,
):
    from aiogram.exceptions import TelegramRetryAfter
    while True:
        await asyncio.sleep(3)
        elapsed = int(time.time() - start_time)
        params = dict(key_params or {})
        params["elapsed"] = elapsed
        progress_key = key
        if phase_cycle:
            phase_index = min(len(phase_cycle) - 1, elapsed // max(1, phase_interval))
            progress_key = phase_cycle[phase_index]
        try:
            await bot.edit_message_text(
                _(progress_key, lang, **params),
                chat_id=chat_id,
                message_id=message_id,
                parse_mode="HTML",
            )
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after)
        except Exception as exc:
            logging.debug("Unable to update speedtest progress: %s", exc)


async def get_ping_async(host: str) -> float | None:
    host = await asyncio.to_thread(resolve_public_host, host)
    if host is None:
        logging.debug("Ignoring speedtest host without a public address")
        return None
    os_type = platform.system().lower()

    try:
        if os_type == "windows":
            regex = r"Average = ([\d.]+)ms"
            proc = await asyncio.create_subprocess_exec(
                "ping",
                "-n",
                str(PING_COUNT),
                "-w",
                str(PING_TIMEOUT_SEC * 1000),
                host,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        elif os_type == "linux":
            regex = r"rtt min/avg/max/mdev = [\d.]+/([\d.]+)/"
            proc = await asyncio.create_subprocess_exec(
                "ping",
                "-c",
                str(PING_COUNT),
                "-W",
                str(PING_TIMEOUT_SEC),
                host,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        else:
            regex = r"round-trip min/avg/max/stddev = [\d.]+/([\d.]+)/"
            proc = await asyncio.create_subprocess_exec(
                "ping",
                "-c",
                str(PING_COUNT),
                "-t",
                str(PING_TIMEOUT_SEC),
                host,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        stdout, _ = await proc.communicate()
        output = stdout.decode("utf-8", "ignore")
        match = re.search(regex, output)
        if match:
            return float(match.group(1))
    except Exception as e:
        logging.debug(f"Ping failed for {host}: {e}")
    
    # HTTP fallback if ICMP failed
    try:
        t1 = time.time()
        async with aiohttp.ClientSession() as session:
            url_host = f"[{host}]" if ":" in host else host
            async with session.get(f"https://{url_host}", timeout=aiohttp.ClientTimeout(total=3), allow_redirects=False) as resp:
                if resp.status in (200, 301, 302, 403, 204):
                    return (time.time() - t1) * 1000
    except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
        logging.debug("HTTP ping fallback failed for %s: %s", host, exc)
    
    return None


async def get_vps_location() -> tuple[str | None, str | None, str | None]:
    ip, country_code, continent = (None, None, None)
    try:
        async with aiohttp.ClientSession() as session:
            try:
                async with session.get("https://api.ipify.org?format=json", timeout=5) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        ip = data.get("ip")
            except Exception as e:
                logging.debug(f"IP fetch failed (ipify): {e}")
                
            if not ip:
                try:
                    async with session.get("https://ipinfo.io/ip", timeout=5) as resp:
                        if resp.status == 200:
                            ip = (await resp.text()).strip()
                except Exception as e:
                    logging.debug(f"IP fetch failed (ipinfo): {e}")
                    
            if ip:
                try:
                    async with session.get(
                        f"http://ip-api.com/json/{ip}?fields=status,countryCode,continent",
                        timeout=5,
                    ) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            if data.get("status") == "success":
                                country_code = data.get("countryCode")
                                continent = data.get("continent")
                                logging.info(f"Detected VPS Location: {country_code} ({continent})")
                except Exception as e:
                    logging.debug(f"Geo fetch failed: {e}")
    except Exception as e:
        logging.debug(f"VPS Location check failed: {e}")
    return (ip, country_code, continent)


def is_ip_address(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False

def _write_cache_file(path: str, content: str):
    """Synchronous file write for execution via to_thread"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)

async def fetch_servers_async(vps_country_code: str | None) -> list[dict[str, Any]]:
    servers_list = []
    use_ru = vps_country_code == "RU"
    async with aiohttp.ClientSession() as session:
        if use_ru:
            logging.info("VPS in RU, trying to fetch RU server list...")
            content = None
            try:
                async with session.get(RU_SERVER_LIST_URL, timeout=10) as resp:
                    if resp.status == 200:
                        content = await resp.text()
                        await asyncio.to_thread(_write_cache_file, LOCAL_RU_CACHE_FILE, content)
            except Exception as e:
                logging.debug(f"Failed to fetch RU list: {e}")
                if os.path.exists(LOCAL_RU_CACHE_FILE):
                    with open(LOCAL_RU_CACHE_FILE, "r", encoding="utf-8") as f:
                        content = f.read()
            if content:
                try:
                    data = yaml.safe_load(content)
                    for s in data:
                        if "address" in s and "port" in s:
                            port = int(str(s["port"]).split("-")[0].strip())
                            servers_list.append(
                                {
                                    "host": s["address"],
                                    "port": port,
                                    "city": s.get("City"),
                                    "country": "RU",
                                    "provider": s.get("Name"),
                                    "continent": "EU",
                                }
                            )
                    logging.info(f"Loaded {len(servers_list)} RU servers.")
                    return servers_list
                except Exception as e:
                    logging.error(f"Error parsing RU list: {e}")
                    
        try:
            async with session.get(SERVER_LIST_URL, timeout=10) as resp:
                if resp.status == 200:
                    content = await resp.text()
                    await asyncio.to_thread(_write_cache_file, LOCAL_CACHE_FILE, content)
        except Exception as e:
            logging.debug(f"Failed to fetch global list: {e}")
            
        if os.path.exists(LOCAL_CACHE_FILE):
            try:
                with open(LOCAL_CACHE_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                for s in data:
                    host, port_str = (s.get("IP/HOST"), s.get("PORT"))
                    if not host or not port_str:
                        continue
                    try:
                        port = int(str(port_str).split("-")[0].strip())
                    except ValueError as exc:
                        logging.debug("Ignoring speedtest server with invalid port %r: %s", port_str, exc)
                        continue
                    servers_list.append(
                        {
                            "host": host,
                            "port": port,
                            "city": s.get("SITE", "N/A"),
                            "country": s.get("COUNTRY"),
                            "continent": s.get("CONTINENT"),
                            "provider": s.get("PROVIDER", "N/A"),
                        }
                    )
            except Exception as e:
                logging.error(f"Error reading local cache: {e}")
    return servers_list


async def find_best_servers_async(
    servers: list, vps_country_code: str | None, vps_continent: str | None
) -> list[tuple[float, dict[str, Any]]]:
    to_check = servers[:MAX_SERVERS_TO_PING]
    
    sem = asyncio.Semaphore(15)
    
    async def bounded_ping(server_data):
        async with sem:
            ping_val = await get_ping_async(server_data["host"])
            return ping_val, server_data
            
    tasks = [bounded_ping(s) for s in to_check]
    completed_pings = await asyncio.gather(*tasks)
    
    results = []
    for ping, server_data in completed_pings:
        if ping is not None:
            continent_match_key = 0 if server_data.get("continent") == vps_continent else 1
            country_match_key = 0 if server_data.get("country") == vps_country_code else 1
            is_ip_key = is_ip_address(server_data["host"])
            results.append((continent_match_key, country_match_key, is_ip_key, ping, server_data))
            
    results.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
    final_results = [(item[3], item[4]) for item in results]
    
    if final_results:
        logging.info(f"Best server found: {final_results[0][1]['host']} ({final_results[0][0]:.2f} ms)")
    return final_results


def _handle_iperf_error_output(
    out_bytes: bytes, err_bytes: bytes, returncode: int, direction: str
) -> str | None:
    output = (err_bytes or out_bytes).decode("utf-8", "ignore")
    if returncode == 0:
        return None
    specific_error = "Connection or Timeout Error"
    try:
        error_data = json.loads(output)
        if "error" in error_data:
            specific_error = error_data["error"]
        elif "end" in error_data and "error" in error_data["end"]:
            specific_error = error_data["end"]["error"]
    except json.JSONDecodeError:
        specific_error = output[-100:] if len(output) > 100 else output
    log_prefix = "DL" if direction == "download" else "UL"
    logging.error(f"{log_prefix} Test failed (Code {returncode}): {specific_error}")
    return f"{log_prefix}_FAIL:{specific_error[:200]}"


async def run_iperf_test_async(
    bot: Bot, chat_id: int, message_id: int, server: dict, ping: float, lang: str
) -> str:
    if not is_valid_iperf_server({"IP/HOST": server.get("host"), "PORT": server.get("port")}):
        return "Invalid speedtest server address or port"
    host = await asyncio.to_thread(resolve_public_host, server["host"])
    if host is None:
        return "Speedtest server must resolve to a public address"
    port = str(int(server["port"]))
    logging.info(f"Starting iperf3 test on {host}:{port}...")
    await edit_status_safe(
        bot,
        chat_id,
        message_id,
        _("speedtest_status_testing", lang, host=escape_html(host), ping=f"{ping:.2f}"),
        lang,
    )
    
    async def _run_phase(direction: str) -> tuple[float | None, str | None]:
        summary_key = "sum_received" if direction == "download" else "sum_sent"
        fail_prefix = "DOWNLOAD_FAIL" if direction == "download" else "UPLOAD_FAIL"
        log_label = "Download" if direction == "download" else "Upload"
        short_label = "DL" if direction == "download" else "UL"
        try:
            if direction == "download":
                proc = await asyncio.create_subprocess_exec(
                    "iperf3", "-c", host, "-p", port, "-J", "-t", str(IPERF_TEST_DURATION), "-R", "-4",
                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                )
            else:
                proc = await asyncio.create_subprocess_exec(
                    "iperf3", "-c", host, "-p", port, "-J", "-t", str(IPERF_TEST_DURATION), "-4",
                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                )
            out, err = await asyncio.wait_for(proc.communicate(), timeout=IPERF_PROCESS_TIMEOUT)
            if proc.returncode != 0:
                return None, _handle_iperf_error_output(out, err, proc.returncode, direction)
            try:
                data = json.loads(out)
                if summary_key not in data["end"]:
                    return None, f"{fail_prefix}: No {summary_key} in final report"
                speed = data["end"][summary_key]["bits_per_second"] / 1000000
                logging.info(f"{log_label} speed: {speed:.2f} Mbps")
                return speed, None
            except json.JSONDecodeError:
                return None, f"{fail_prefix}: JSON Decode Error"
        except Exception as e:
            logging.error(f"{short_label} Error: {e}")
            return None, str(e)

    results = {"download": 0.0, "upload": 0.0, "ping": ping}
    await edit_status_safe(
        bot,
        chat_id,
        message_id,
        _("speedtest_status_downloading", lang, host=escape_html(host), ping=f"{ping:.2f}"),
        lang,
    )
    dl_updater = asyncio.create_task(speedtest_progress_updater(bot, chat_id, message_id, time.time(), lang, "speedtest_progress_downloading"))
    try:
        dl_speed, dl_err = await _run_phase("download")
        if dl_err is not None or dl_speed is None:
            return dl_err or "DOWNLOAD_FAIL"
        results["download"] = dl_speed
    finally:
        dl_updater.cancel()

    await edit_status_safe(
        bot,
        chat_id,
        message_id,
        _("speedtest_status_uploading", lang, host=escape_html(host), ping=f"{ping:.2f}"),
        lang,
    )
    ul_updater = asyncio.create_task(speedtest_progress_updater(bot, chat_id, message_id, time.time(), lang, "speedtest_progress_uploading"))
    try:
        ul_speed, ul_err = await _run_phase("upload")
        if ul_err is not None or ul_speed is None:
            return ul_err or "UPLOAD_FAIL"
        results["upload"] = ul_speed
    finally:
        ul_updater.cancel()
        
    loc = f"{server.get('country')} {server.get('city')}"
    return _(
        "speedtest_results",
        lang,
        dl=results["download"],
        ul=results["upload"],
        ping=ping,
        server=escape_html(loc),
        provider=escape_html(server.get("provider")),
    )


async def run_ookla_speedtest(bot: Bot, chat_id: int, message_id: int, lang: str) -> str:
    """Run Ookla Speedtest CLI and return formatted result"""
    updater = asyncio.create_task(
        speedtest_progress_updater(
            bot,
            chat_id,
            message_id,
            time.time(),
            lang,
            "speedtest_progress_ookla",
            phase_cycle=(
                "speedtest_progress_ping",
                "speedtest_progress_downloading",
                "speedtest_progress_uploading",
            ),
            phase_interval=7,
        )
    )
    
    try:
        proc = await asyncio.create_subprocess_exec(
            "speedtest",
            "--accept-license",
            "--accept-gdpr",
            "--format=json",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=120)
        
        if proc.returncode == 0:
            output = stdout.decode('utf-8', errors='ignore')
            try:
                data = json.loads(output)
                download_speed = data.get("download", {}).get("bandwidth", 0) / 125000
                upload_speed = data.get("upload", {}).get("bandwidth", 0) / 125000
                ping_latency = data.get("ping", {}).get("latency", 0)
                server_name = data.get("server", {}).get("name", "N/A")
                server_location = data.get("server", {}).get("location", "N/A")
                result_url = data.get("result", {}).get("url", "")
                
                return _(
                    "speedtest_ookla_results",
                    lang,
                    dl=download_speed,
                    ul=upload_speed,
                    ping=ping_latency,
                    server=escape_html(server_name),
                    location=escape_html(server_location),
                    url=result_url
                )
            except json.JSONDecodeError as e:
                logging.error(f"Ookla JSON parse error: {e}\nOutput: {output[:500]}")
                return _("speedtest_ookla_parse_error", lang)
            except Exception as e:
                logging.error(f"Ookla processing error: {e}")
                return _("speedtest_fail", lang, error=str(e))
        else:
            error_output = stderr.decode('utf-8', errors='ignore') or stdout.decode('utf-8', errors='ignore')
            logging.error(f"Ookla speedtest failed. Code: {proc.returncode}. Output: {error_output}")
            return _("speedtest_fail", lang, error=escape_html(error_output[:500]))
    except asyncio.TimeoutError:
        return _("speedtest_fail", lang, error="Timeout (120s)")
    except Exception as e:
        logging.error(f"Ookla speedtest error: {e}")
        return _("speedtest_fail", lang, error=str(e))
    finally:
        updater.cancel()


async def speedtest_handler(message: types.Message):
    user_id = message.from_user.id
    lang = get_user_lang(user_id)
    if not is_allowed(user_id, "speedtest"):
        await send_access_denied_message(
            message.bot, user_id, message.chat.id, "speedtest"
        )
        return
    await delete_previous_message(user_id, "speedtest", message.chat.id, message.bot)
    
    # Detect speedtest mode
    mode = get_speedtest_mode()
    
    # If mode is AUTO, we need to determine based on geo-location
    if mode == 'AUTO':
        msg = await message.answer(_("speedtest_status_geo", lang), parse_mode="HTML")
        LAST_MESSAGE_IDS.setdefault(user_id, {})["speedtest"] = msg.message_id
        try:
            ip, country_code, continent = await get_vps_location()
            if country_code == 'RU':
                # For Russia, iperf3 is required but not installed
                await message.bot.edit_message_text(
                    _("speedtest_not_installed", lang, tool="iperf3"),
                    chat_id=message.chat.id,
                    message_id=msg.message_id,
                    parse_mode="HTML",
                )
            else:
                # For other countries, Ookla is required but not installed
                await message.bot.edit_message_text(
                    _("speedtest_not_installed", lang, tool="Ookla Speedtest CLI"),
                    chat_id=message.chat.id,
                    message_id=msg.message_id,
                    parse_mode="HTML",
                )
        except Exception as e:
            await message.bot.edit_message_text(
                _("speedtest_fail", lang, error=str(e)),
                chat_id=message.chat.id,
                message_id=msg.message_id,
                parse_mode="HTML",
            )
        return
    
    if mode == 'OOKLA':
        # Use Ookla Speedtest CLI
        msg = await message.answer(_("speedtest_ookla_starting", lang), parse_mode="HTML")
        LAST_MESSAGE_IDS.setdefault(user_id, {})["speedtest"] = msg.message_id
        
        try:
            result = await run_ookla_speedtest(message.bot, message.chat.id, msg.message_id, lang)
            try:
                await message.bot.edit_message_text(
                    result,
                    chat_id=message.chat.id,
                    message_id=msg.message_id,
                    parse_mode="HTML",
                    disable_web_page_preview=True,
                )
            except TelegramBadRequest:
                logging.warning("Speedtest finished, but message was deleted.")
        except Exception as e:
            logging.error(f"Ookla speedtest fatal: {e}", exc_info=True)
            try:
                await message.bot.edit_message_text(
                    _("speedtest_fail", lang, error=str(e)),
                    chat_id=message.chat.id,
                    message_id=msg.message_id,
                )
            except TelegramBadRequest:
                pass
    else:
        # Use iperf3 (for RU and fallback)
        await speedtest_iperf3_handler(message)


async def speedtest_iperf3_handler(message: types.Message):
    """Original iperf3-based speedtest handler"""
    user_id = message.from_user.id
    lang = get_user_lang(user_id)
    
    msg = await message.answer(_("speedtest_status_geo", lang), parse_mode="HTML")
    LAST_MESSAGE_IDS.setdefault(user_id, {})["speedtest"] = msg.message_id
    try:
        ip, cc, continent = await get_vps_location()
        fetch_key = (
            "speedtest_status_fetch_ru" if cc == "RU" else "speedtest_status_fetch"
        )
        await edit_status_safe(
            message.bot,
            message.chat.id,
            msg.message_id,
            _(fetch_key, lang),
            lang,
            force=True,
        )
        all_servers = await fetch_servers_async(cc)
        if not all_servers:
            try:
                await message.bot.edit_message_text(
                    _("iperf_fetch_error", lang),
                    chat_id=message.chat.id,
                    message_id=msg.message_id,
                )
            except TelegramBadRequest:
                pass
            return
        await edit_status_safe(
            message.bot,
            message.chat.id,
            msg.message_id,
            _(
                "speedtest_status_ping",
                lang,
                count=min(len(all_servers), MAX_SERVERS_TO_PING),
            ),
            lang,
            force=True,
        )
        ping_updater = asyncio.create_task(
            speedtest_progress_updater(message.bot, message.chat.id, msg.message_id, time.time(), lang, "speedtest_progress_ping")
        )
        try:
            best_servers = await find_best_servers_async(all_servers, cc, continent)
        finally:
            ping_updater.cancel()
        if not best_servers:
            try:
                await message.bot.edit_message_text(
                    _("iperf_no_servers", lang),
                    chat_id=message.chat.id,
                    message_id=msg.message_id,
                )
            except TelegramBadRequest:
                pass
            return
        final_text = ""
        for ping, server in best_servers[:MAX_TEST_ATTEMPTS]:
            logging.info(f"Attempting test on server: {server['host']} ({ping:.2f} ms)")
            res = await run_iperf_test_async(
                message.bot, message.chat.id, msg.message_id, server, ping, lang
            )
            if (
                not res.startswith("DL_FAIL:")
                and (not res.startswith("UL_FAIL:"))
                and (not res.startswith("DOWNLOAD_FAIL:"))
                and (not res.startswith("UPLOAD_FAIL:"))
            ):
                final_text = res
                break
            logging.warning(f"Test failed on {server['host']}. Retrying...")
            await asyncio.sleep(1)
        if not final_text:
            final_text = _(
                "iperf_all_attempts_failed", lang, attempts=MAX_TEST_ATTEMPTS
            )
        try:
            await message.bot.edit_message_text(
                final_text,
                chat_id=message.chat.id,
                message_id=msg.message_id,
                parse_mode="HTML",
            )
        except TelegramBadRequest:
            logging.warning("Speedtest finished, but message was deleted.")
    except Exception as e:
        logging.error(f"Speedtest fatal: {e}", exc_info=True)
        try:
            await message.bot.edit_message_text(
                _("speedtest_fail", lang, error=str(e)),
                chat_id=message.chat.id,
                message_id=msg.message_id,
            )
        except TelegramBadRequest:
            pass