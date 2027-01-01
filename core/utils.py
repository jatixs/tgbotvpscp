"""
Project helper utilities.
Contains functions for networking, logging, encryption, and data formatting.
"""
import asyncio
import base64
import hashlib
import json
import logging
import os
import re
import time
import urllib.parse
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any

import aiohttp
from cryptography.fernet import Fernet
import requests
from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup

try:
    from PIL import Image
except ImportError:
    Image = None

from . import config, shared_state
from .config import (
    CIPHER_SUITE,
    DATA_ENCRYPTION_KEY,
    DEBUG_MODE,
    DEPLOY_MODE,
    INSTALL_MODE,
    REBOOT_FLAG_FILE,
    RESTART_FLAG_FILE,
    get_bot_config_sync,
    set_bot_config_sync,
)
from .i18n import get_text, get_user_lang, log_text


def anonymize_user(user_id: int, username: str = None) -> str:
    if DEBUG_MODE:
        user_str = f"User:{user_id}"
        if username:
            user_str += f" (@{username})"
        return user_str
    else:
        return "[USER]"


def encrypt_data(data: str) -> str:
    if not data:
        return ""
    try:
        return CIPHER_SUITE.encrypt(data.encode()).decode()
    except Exception as e:
        logging.error(f"Encryption error: {e}")
        return data


def decrypt_data(data: str) -> str:
    if not data:
        return ""
    try:
        return CIPHER_SUITE.decrypt(data.encode()).decode()
    except Exception:
        return data


def get_web_key() -> str:
    """Return a 64-character hex string (32 bytes) for AES-256."""
    return hashlib.sha256(DATA_ENCRYPTION_KEY).hexdigest()


# Web envelopes are transient. The browser receives this derived key, never the
# key used to encrypt persistent bot data.
_WEB_CIPHER = Fernet(base64.urlsafe_b64encode(bytes.fromhex(get_web_key())))
_WEB_PREFIX = "fw1:"


def encrypt_for_web(text: str) -> str:
    if not text:
        return ""
    return _WEB_PREFIX + _WEB_CIPHER.encrypt(str(text).encode()).decode("ascii")


def decrypt_for_web(text: str) -> str:
    if not text:
        return ""
    if text.startswith(_WEB_PREFIX):
        return _WEB_CIPHER.decrypt(text[len(_WEB_PREFIX):].encode("ascii")).decode()
    if re.fullmatch(r"[0-9a-fA-F]{32}:[A-Za-z0-9+/]+=*", text):
        raise ValueError("Obsolete encrypted value; reload the panel")
    return text


async def decrypt_request_payload(request) -> dict:
    """
    Decrypts the payload from a client POST request.
    Expects body format: {"d": "<encrypted>"} or unencrypted json.
    """
    from aiohttp import web
    from cryptography.fernet import InvalidToken

    try:
        data = await request.json()
        if isinstance(data, dict) and "d" in data:
            envelope = data["d"]
            if not isinstance(envelope, str) or not envelope.startswith(_WEB_PREFIX):
                raise ValueError("Invalid web envelope")
            data = json.loads(decrypt_for_web(envelope))
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object")
        return data
    except (InvalidToken, ValueError, TypeError) as exc:
        raise web.HTTPBadRequest(text="Invalid request payload") from exc


def encrypted_json_response(data: dict, status: int = 200):
    """
    Encrypts the entire JSON response and wraps it in {"d": "..."}.
    """
    from aiohttp import web
    try:
        json_str = json.dumps(data)
        encrypted_str = encrypt_for_web(json_str)
        return web.json_response({"d": encrypted_str}, status=status)
    except Exception as e:
        logging.error(f"Failed to encrypt response payload: {e}")
        return web.json_response({"error": "Response encryption failed"}, status=500)


def get_host_path(path: str) -> str:
    if DEPLOY_MODE == "docker":
        if INSTALL_MODE == "root":
            if not path.startswith("/"):
                path = "/" + path
            host_path = f"/host{path}"
            if os.path.exists(host_path):
                return host_path
            elif os.path.exists(path):
                return path
            else:
                return host_path
        elif INSTALL_MODE == "secure":
            if path.startswith("/proc/"):
                secure_path = path.replace("/proc/", "/proc_host/", 1)
                if os.path.exists(secure_path):
                    return secure_path
    return path


def _apply_alerts_config(loaded_data):
    if loaded_data:
        loaded_data_int_keys = {int(k): v for k, v in loaded_data.items()}
        shared_state.ALERTS_CONFIG.clear()
        shared_state.ALERTS_CONFIG.update(loaded_data_int_keys)
        logging.info(log_text("alerts_config_loaded"))
    else:
        shared_state.ALERTS_CONFIG.clear()
        logging.info("Alerts config empty or not found.")


def load_alerts_config():
    try:
        loaded_data = get_bot_config_sync("alerts_config", {})
        _apply_alerts_config(loaded_data)
    except Exception as e:
        logging.error(f"Error loading alerts config: {e}")
        shared_state.ALERTS_CONFIG.clear()


def save_alerts_config():
    try:
        config_to_save = {str(k): v for k, v in shared_state.ALERTS_CONFIG.items()}
        set_bot_config_sync("alerts_config", config_to_save)
    except Exception as e:
        logging.error(f"Error saving alerts config: {e}")


async def migrate_node_preferences():
    """Convert existing per-node alert keys once, after the node DB is ready."""
    from . import nodes_db
    nodes = await nodes_db.get_all_nodes()
    changed = False
    for settings in shared_state.ALERTS_CONFIG.values():
        for key in list(settings):
            parts = key.split("_", 2)
            if len(parts) != 3 or parts[0] != "node" or len(parts[1]) != 32:
                continue
            node = nodes.get(parts[1])
            value = settings.pop(key)
            if node:
                settings.setdefault(f"node_{node['id']}_{parts[2]}", value)
            changed = True
    if changed:
        await save_alerts_config_async()


async def load_alerts_config_async():
    try:
        loaded_data = await config.get_bot_config("alerts_config", {})
        _apply_alerts_config(loaded_data)
    except Exception as e:
        logging.error(f"Error loading alerts config: {e}")
        shared_state.ALERTS_CONFIG.clear()


def prune_agent_availability_events(now: float | None = None) -> None:
    """Keep only downtime events within the rolling 7-day window."""
    if now is None:
        now = time.time()
    cutoff = now - 7 * 86400.0
    events = shared_state.AGENT_AVAILABILITY.get("events")
    if isinstance(events, list):
        shared_state.AGENT_AVAILABILITY["events"] = [
            e for e in events
            if isinstance(e, dict) and _coerce_float(e.get("end", e.get("start")), 0.0) >= cutoff
        ]


def get_agent_first_seen(now: float | None = None) -> float:
    """Return the earliest known start timestamp of server/agent monitoring."""
    if now is None:
        now = time.time()

    total_online = _coerce_float(shared_state.AGENT_AVAILABILITY.get("total_online_seconds"), 0.0)
    total_down = _coerce_float(shared_state.AGENT_AVAILABILITY.get("total_downtime_seconds"), 0.0)

    # If the system has accumulated online/downtime hours, it has been running at least that long
    earliest = now
    if total_online > 0:
        earliest = min(earliest, now - (total_online + total_down))

    last_reboot = _coerce_float(shared_state.AGENT_AVAILABILITY.get("last_reboot_at"), 0.0)
    if last_reboot > 0:
        earliest = min(earliest, last_reboot)

    try:
        import psutil as _psutil
        bt = _psutil.boot_time()
        if bt > 0:
            earliest = min(earliest, bt)
    except Exception:
        logging.debug("Unable to determine system boot time", exc_info=True)

    saved = _coerce_float(shared_state.AGENT_AVAILABILITY.get("first_seen_at"), 0.0)
    if 0 < saved < earliest:
        return saved
    return earliest


def ensure_agent_availability_events() -> list[dict]:
    """Ensure events list exists and backfills historical downtime if needed."""
    events = shared_state.AGENT_AVAILABILITY.setdefault("events", [])
    total_down = _coerce_float(shared_state.AGENT_AVAILABILITY.get("total_downtime_seconds"), 0.0)
    if not events and total_down > 0:
        now = time.time()
        first_seen = get_agent_first_seen(now)
        last_down = _coerce_float(shared_state.AGENT_AVAILABILITY.get("last_downtime_at"), 0.0)
        if last_down <= 0:
            last_down = _coerce_float(shared_state.AGENT_AVAILABILITY.get("last_reboot_at"), 0.0)
        if last_down <= 0:
            last_down = max(first_seen, now - total_down)

        is_phys = _coerce_float(shared_state.AGENT_AVAILABILITY.get("total_physical_downtime_seconds"), 0.0) > 0
        events.append({
            "start": last_down,
            "end": last_down + total_down,
            "type": "physical" if is_phys else "internet",
            "duration": total_down,
        })
    return events


async def load_agent_availability_async() -> None:
    """Load and initialize agent availability tracking from the DB."""
    try:
        import psutil as _psutil
        saved = await config.get_bot_config("agent_availability", {})
        if saved and isinstance(saved, dict):
            shared_state.AGENT_AVAILABILITY.update(saved)

        bot_start = shared_state.AGENT_BOT_START_TIME
        current_boot_time = _psutil.boot_time()

        # Initialize first_seen_at based on real historical uptime
        first_seen = get_agent_first_seen(bot_start)
        shared_state.AGENT_AVAILABILITY["first_seen_at"] = first_seen

        # Detect gap between last graceful shutdown and current startup
        session_end = _coerce_float(shared_state.AGENT_AVAILABILITY.get("session_end_time"), 0.0)
        last_reboot_at = _coerce_float(shared_state.AGENT_AVAILABILITY.get("last_reboot_at"), 0.0)
        reboot_detected = last_reboot_at > 0 and abs(current_boot_time - last_reboot_at) > 10.0

        if session_end > 0 and bot_start > session_end:
            gap = bot_start - session_end
            # Ignore short gaps (< 60s) if there was no OS reboot (i.e. simple bot restart)
            if gap >= 60.0 or reboot_detected:
                shared_state.AGENT_AVAILABILITY["total_downtime_seconds"] = (
                    _coerce_float(shared_state.AGENT_AVAILABILITY.get("total_downtime_seconds"), 0.0) + gap
                )
                shared_state.AGENT_AVAILABILITY["last_downtime_at"] = session_end
                event_type = "physical" if reboot_detected else "internet"
                if reboot_detected:
                    shared_state.AGENT_AVAILABILITY["total_physical_downtime_seconds"] = (
                        _coerce_float(shared_state.AGENT_AVAILABILITY.get("total_physical_downtime_seconds"), 0.0) + gap
                    )
                else:
                    shared_state.AGENT_AVAILABILITY["total_internet_downtime_seconds"] = (
                        _coerce_float(shared_state.AGENT_AVAILABILITY.get("total_internet_downtime_seconds"), 0.0) + gap
                    )
                events = shared_state.AGENT_AVAILABILITY.setdefault("events", [])
                events.append({
                    "start": session_end,
                    "end": bot_start,
                    "type": event_type,
                    "duration": gap,
                })

        # Backfill initial event if upgrading and downtime was recorded previously
        ensure_agent_availability_events()
        prune_agent_availability_events(bot_start)

        shared_state.AGENT_AVAILABILITY["last_reboot_at"] = current_boot_time
        shared_state.AGENT_AVAILABILITY["status_since"] = bot_start
        shared_state.AGENT_AVAILABILITY["session_end_time"] = 0.0

        await config.set_bot_config("agent_availability", dict(shared_state.AGENT_AVAILABILITY))
        logging.info(log_text("agent_availability_loaded"))
    except Exception as e:
        logging.error(f"Error loading agent availability: {e}")


async def save_agent_availability_async() -> None:
    """Save agent availability state before shutdown."""
    try:
        shared_state.AGENT_AVAILABILITY["session_end_time"] = time.time()
        prune_agent_availability_events()
        await config.set_bot_config("agent_availability", dict(shared_state.AGENT_AVAILABILITY))
        logging.info("Agent availability saved to bot.db.")
    except Exception as e:
        logging.error(f"Error saving agent availability: {e}")


async def reset_agent_availability_async() -> None:
    """Reset agent availability state to default system values."""
    try:
        import psutil as _psutil
        shared_state.AGENT_AVAILABILITY.clear()

        now = time.time()
        shared_state.AGENT_AVAILABILITY["last_reboot_at"] = _psutil.boot_time()
        shared_state.AGENT_AVAILABILITY["status_since"] = shared_state.AGENT_BOT_START_TIME
        shared_state.AGENT_AVAILABILITY["first_seen_at"] = now
        shared_state.AGENT_AVAILABILITY["session_end_time"] = 0.0
        shared_state.AGENT_AVAILABILITY["total_online_seconds"] = max(0.0, now - shared_state.AGENT_BOT_START_TIME)
        shared_state.AGENT_AVAILABILITY["total_downtime_seconds"] = 0.0
        shared_state.AGENT_AVAILABILITY["total_internet_downtime_seconds"] = 0.0
        shared_state.AGENT_AVAILABILITY["total_physical_downtime_seconds"] = 0.0
        shared_state.AGENT_AVAILABILITY["last_downtime_at"] = 0.0
        shared_state.AGENT_AVAILABILITY["last_downtime_recovered_at"] = 0.0
        shared_state.AGENT_AVAILABILITY["last_internet_downtime_at"] = 0.0
        shared_state.AGENT_AVAILABILITY["last_physical_downtime_at"] = 0.0
        shared_state.AGENT_AVAILABILITY["current_downtime_started_at"] = 0.0
        shared_state.AGENT_AVAILABILITY["events"] = []

        await config.set_bot_config("agent_availability", dict(shared_state.AGENT_AVAILABILITY))
        logging.info("Agent availability reset to default system values.")
    except Exception as e:
        logging.error(f"Error resetting agent availability: {e}")


def _availability_status(cgr, cr, cy):
    if cgr == 3:
        status = "nodata"
        title = "Нет данных"
    elif cr > 0:
        status = "physical"
        title = "Физический простой"
    elif cy > 0:
        status = "internet"
        title = "Сбой сети"
    else:
        status = "operational"
        title = "Доступен"
    return status, title


def get_agent_availability_pills(span_days: int = 7, slots_count: int = 28) -> list[dict]:
    """Calculate status capsules (pills) for the rolling window (default: 7 days, 28 slots of 6h)."""
    now = time.time()
    total_span = span_days * 86400.0
    window_start = now - total_span
    slot_dur = total_span / float(slots_count)  # 21600s = 6 hours per pill

    first_seen = get_agent_first_seen(now)
    events = ensure_agent_availability_events()
    active_net_down = _coerce_float(shared_state.AGENT_AVAILABILITY.get("active_internet_down_since"), 0.0)

    slots = []
    for i in range(slots_count):
        slot_start = window_start + i * slot_dur
        slot_end = slot_start + slot_dur

        # 3 sub-slices of 2 hours each (fills 1/3 of the capsule)
        sub_dur = slot_dur / 3.0
        sub_statuses = []
        slot_phys_sec = 0.0
        slot_net_sec = 0.0

        for s in range(3):
            sub_start = slot_start + s * sub_dur
            sub_end = sub_start + sub_dur

            # Check if before monitoring started
            if sub_end <= first_seen:
                sub_statuses.append("grey")
                continue
            elif sub_start < first_seen and (first_seen - sub_start) > (sub_dur * 0.5):
                sub_statuses.append("grey")
                continue

            phys_dur = 0.0
            net_dur = 0.0
            for e in events:
                if not isinstance(e, dict):
                    continue
                e_start = _coerce_float(e.get("start"), 0.0)
                e_end = _coerce_float(e.get("end"), 0.0)
                if e_end <= e_start:
                    continue
                overlap = max(0.0, min(sub_end, e_end) - max(sub_start, e_start))
                if overlap > 0:
                    if e.get("type") == "physical":
                        phys_dur += overlap
                    else:
                        net_dur += overlap

            if active_net_down > 0:
                overlap = max(0.0, min(sub_end, now) - max(sub_start, active_net_down))
                net_dur += overlap

            slot_phys_sec += phys_dur
            slot_net_sec += net_dur

            if phys_dur >= 30.0:
                sub_statuses.append("red")
            elif net_dur >= 30.0:
                sub_statuses.append("yellow")
            else:
                sub_statuses.append("green")

        # Count statuses and stack from top to bottom: green -> yellow -> red -> grey
        cg = sub_statuses.count("green")
        cy = sub_statuses.count("yellow")
        cr = sub_statuses.count("red")
        cgr = sub_statuses.count("grey")

        segments = (["green"] * cg) + (["yellow"] * cy) + (["red"] * cr) + (["grey"] * cgr)

        # Overall slot status
        status, title = _availability_status(cgr, cr, cy)

        monitored_dur = max(0.0, min(slot_end, now) - max(slot_start, first_seen))
        total_downtime = slot_phys_sec + slot_net_sec
        uptime_pct = None
        if monitored_dur > 60.0:
            uptime_pct = round(
                max(0.0, min(100.0, 100.0 * (1.0 - min(total_downtime, monitored_dur) / monitored_dur))), 1
            )

        slots.append({
            "index": i,
            "start": round(slot_start, 1),
            "end": round(slot_end, 1),
            "segments": segments,
            "status": status,
            "title": title,
            "uptime_pct": uptime_pct,
            "phys_seconds": round(slot_phys_sec),
            "net_seconds": round(slot_net_sec),
            "monitored_seconds": round(monitored_dur),
        })

    return slots


def calculate_rolling_uptime_pct(span_days: int = 7) -> float:
    """Calculate overall uptime percentage for the rolling 7-day period."""
    now = time.time()
    cutoff = now - span_days * 86400.0
    first_seen = get_agent_first_seen(now)
    monitored = max(0.0, now - max(cutoff, first_seen))
    if monitored < 60.0:
        return 100.0

    events = ensure_agent_availability_events()
    down_total = 0.0
    for e in events:
        if not isinstance(e, dict):
            continue
        e_start = _coerce_float(e.get("start"), 0.0)
        e_end = _coerce_float(e.get("end"), 0.0)
        overlap = max(0.0, min(now, e_end) - max(cutoff, e_start))
        if overlap > 0:
            down_total += overlap

    active_net_down = _coerce_float(shared_state.AGENT_AVAILABILITY.get("active_internet_down_since"), 0.0)
    if active_net_down > 0:
        down_total += max(0.0, now - max(cutoff, active_net_down))

    down_clamped = min(down_total, monitored)
    pct = max(0.0, min(100.0, 100.0 * (1.0 - down_clamped / monitored)))
    return round(pct, 1)


_UPTIME_CACHE: dict[str, Any] = {"ts": 0.0, "pills": [], "rolling_pct": 100.0}


def get_cached_agent_availability_pills() -> tuple[list[dict], float]:
    """Return cached 7-day pills and rolling percentage with 10s TTL."""
    now = time.time()
    if now - _UPTIME_CACHE["ts"] < 10.0 and _UPTIME_CACHE["pills"]:
        return _UPTIME_CACHE["pills"], _UPTIME_CACHE["rolling_pct"]
    pills = get_agent_availability_pills()
    pct = calculate_rolling_uptime_pct()
    _UPTIME_CACHE["ts"] = now
    _UPTIME_CACHE["pills"] = pills
    _UPTIME_CACHE["rolling_pct"] = pct
    return pills, pct


async def save_alerts_config_async():
    try:
        config_to_save = {str(k): v for k, v in shared_state.ALERTS_CONFIG.items()}
        await config.set_bot_config("alerts_config", config_to_save)
    except Exception as e:
        logging.error(f"Error saving alerts config: {e}")


def load_services_config():
    """Load managed services from encrypted config file"""
    from core import config as config_module

    # Critical services that must always be present
    CRITICAL_SERVICES = [
        {"name": "sshd", "type": "systemd"},
        {"name": "ssh", "type": "systemd"},
        {"name": "fail2ban", "type": "systemd"}
    ]

    try:
        loaded_data = config_module.get_bot_config_sync("services", [])
        if loaded_data and isinstance(loaded_data, list):
            # Replace MANAGED_SERVICES with loaded data
            config_module.MANAGED_SERVICES.clear()
            config_module.MANAGED_SERVICES.extend(loaded_data)
            logging.info(log_text("services_config_loaded", count=len(loaded_data)))
        else:
            logging.info("Services config empty or not found, using defaults.")
    except Exception as e:
        logging.error(f"Error loading services config: {e}")

    # Ensure critical services are always present
    existing_names = {s.get("name") for s in config_module.MANAGED_SERVICES}
    for critical_service in CRITICAL_SERVICES:
        if critical_service["name"] not in existing_names:
            config_module.MANAGED_SERVICES.insert(0, critical_service)
            logging.info(log_text("critical_service_readded", name=critical_service['name']))


def save_services_config():
    """Save managed services to encrypted config file"""
    from core import config as config_module
    try:
        config_module.set_bot_config_sync("services", config_module.MANAGED_SERVICES)
        logging.info(f"Services config saved to bot.db: {len(config_module.MANAGED_SERVICES)} services.")
        return True
    except Exception as e:
        logging.error(f"Error saving services config: {e}")
        return False


async def load_services_config_async():
    """Load managed services from encrypted config file."""
    from core import config as config_module

    critical_services = [
        {"name": "sshd", "type": "systemd"},
        {"name": "ssh", "type": "systemd"},
        {"name": "fail2ban", "type": "systemd"},
    ]

    try:
        loaded_data = await config_module.get_bot_config("services", [])
        if loaded_data and isinstance(loaded_data, list):
            config_module.MANAGED_SERVICES.clear()
            config_module.MANAGED_SERVICES.extend(loaded_data)
            logging.info(log_text("services_config_loaded", count=len(loaded_data)))
        else:
            logging.info("Services config empty or not found, using defaults.")
    except Exception as e:
        logging.error(f"Error loading services config: {e}")

    existing_names = {service.get("name") for service in config_module.MANAGED_SERVICES}
    for critical_service in critical_services:
        if critical_service["name"] not in existing_names:
            config_module.MANAGED_SERVICES.insert(0, critical_service)
            logging.info(log_text("critical_service_readded", name=critical_service['name']))


async def save_services_config_async():
    """Save managed services to encrypted config file."""
    from core import config as config_module

    try:
        await config_module.set_bot_config("services", config_module.MANAGED_SERVICES)
        logging.info(f"Services config saved to bot.db: {len(config_module.MANAGED_SERVICES)} services.")
        return True
    except Exception as e:
        logging.error(f"Error saving services config: {e}")
        return False


async def get_country_flag(ip_or_code: str) -> str:
    if not ip_or_code or ip_or_code in ["localhost", "127.0.0.1", "::1"]:
        return "🏠"
    input_str = ip_or_code.strip().upper()
    if len(input_str) == 2 and input_str.isalpha():
        return "".join(chr(ord(char) - 65 + 127462) for char in input_str)
    try:
        async with aiohttp.ClientSession() as session, session.get(
            f"http://ip-api.com/json/{ip_or_code}?fields=countryCode,status",
            timeout=2,
        ) as response:
            if response.status == 200:
                data = await response.json()
                if data.get("status") == "success":
                    country_code = data.get("countryCode")
                    if country_code and len(country_code) == 2:
                        return "".join(

                            chr(ord(char.upper()) - 65 + 127462)
                            for char in country_code

                        )
    except Exception as e:
        logging.warning(f"Error getting flag for {ip_or_code}: {e}")
    return "❓"


async def get_country_details(ip_or_code: str):
    flag = await get_country_flag(ip_or_code)
    country_name = None
    identifier = ip_or_code.strip().upper()
    if not identifier or identifier in ["localhost", "127.0.0.1", "::1"]:
        return ("🏠", None)
    try:
        async with aiohttp.ClientSession() as session, session.get(
            f"http://ip-api.com/json/{identifier}?fields=country,status", timeout=2
        ) as response:
            if response.status == 200:
                data = await response.json()
                if data.get("status") == "success":
                    country_name = data.get("country")
    except Exception as e:
        logging.warning(f"Error getting country details for {identifier}: {e}")
    return (flag, country_name)


def escape_html(text):
    if text is None:
        return ""
    text = str(text)
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def filter_zalgo(text: str) -> str:
    """Removes Zalgo text (excessive combining characters)."""
    if not text:
        return ""
    zalgo_pattern = re.compile(r'([\u0300-\u036f\u0483-\u0489\u1dc0-\u1dff\u20d0-\u20ff\ufe20-\ufe2f]{2,})')
    return zalgo_pattern.sub('', str(text))


def convert_json_to_vless(json_data, custom_name):
    try:
        config_data = json.loads(json_data)
        outbounds = config_data.get("outbounds")
        if not outbounds:
            raise ValueError("No outbounds")
        outbound = next((ob for ob in outbounds if ob.get("protocol") == "vless"), None)
        if not outbound:
            raise ValueError("No vless outbound")
        settings = outbound.get("settings")
        vnext = settings.get("vnext")
        if not vnext:
            raise ValueError("No vnext")
        server_info = vnext[0]
        user = server_info.get("users")[0]
        stream_settings = outbound.get("streamSettings")
        reality_settings = stream_settings.get("realitySettings")
        uuid = user["id"]
        address = server_info["address"]
        port = server_info["port"]
        host = reality_settings["serverName"]
        pbk = reality_settings["publicKey"]
        sid = reality_settings["shortId"]
        net_type = stream_settings["network"]
        params = {
            "security": "reality",
            "pbk": pbk,
            "host": host,
            "sni": host,
            "sid": sid,
            "type": net_type,
        }
        if "flow" in user:
            params["flow"] = user["flow"]
        if "fingerprint" in reality_settings:
            params["fp"] = reality_settings["fingerprint"]
        base = f"vless://{uuid}@{address}:{port}"
        encoded_params = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
        encoded_name = urllib.parse.quote(custom_name)
        return f"{base}?{encoded_params}#{encoded_name}"
    except Exception as e:
        logging.error(f"VLESS convert error: {e}")
        return f"Error: {e}"


def _configure_vless_transport(json_template, net_type, params):
    if net_type == "xhttp":
        xhttp_settings = {
            "path": params.get("path", "/"),
            "host": params.get("host", ""),
            "mode": params.get("mode", "auto")
        }
        if "extra" in params:
            try:
                xhttp_settings["extra"] = json.loads(params["extra"])
            except (TypeError, json.JSONDecodeError) as exc:
                logging.warning("Ignoring invalid XHTTP extra settings: %s", exc)
        json_template["outbounds"][0]["streamSettings"]["xhttpSettings"] = xhttp_settings
    elif net_type == "ws":
        json_template["outbounds"][0]["streamSettings"]["wsSettings"] = {
            "path": params.get("path", "/"),
            "headers": {
                "Host": params.get("host", "")
            }
        }
    elif net_type == "grpc":
        json_template["outbounds"][0]["streamSettings"]["grpcSettings"] = {
            "serviceName": params.get("serviceName", params.get("path", ""))
        }
    elif net_type == "tcp" and params.get("headerType") == "http":
        json_template["outbounds"][0]["streamSettings"]["tcpSettings"] = {
            "header": {
                "type": "http",
                "request": {
                    "path": [params.get("path", "/")],
                    "headers": {
                        "Host": [params.get("host", "")]
                    }
                }
            }
        }


def convert_vless_to_json(vless_link):
    try:
        parsed = urllib.parse.urlparse(vless_link)
        if parsed.scheme != "vless":
            raise ValueError("Invalid scheme")
        uuid = parsed.username
        address = parsed.hostname
        port = parsed.port
        params = dict(urllib.parse.parse_qsl(parsed.query))
        name = urllib.parse.unquote(parsed.fragment)

        net_type = params.get("type", "tcp")
        json_template = {
            "outbounds": [
                {
                    "protocol": "vless",
                    "settings": {
                        "vnext": [
                            {
                                "address": address,
                                "port": port,
                                "users": [
                                    {
                                        "id": uuid,
                                        "encryption": "none"
                                    }
                                ]
                            }
                        ]
                    },
                    "streamSettings": {
                        "network": net_type,
                        "security": params.get("security", "reality"),
                    }
                }
            ]
        }

        # Security settings
        if params.get("security") == "reality":
            reality_settings = {
                "serverName": params.get("sni", params.get("host", "")),
                "publicKey": params.get("pbk", ""),
                "shortId": params.get("sid", ""),
                "fingerprint": params.get("fp", "chrome")
            }
            if "spx" in params:
                reality_settings["spiderX"] = params["spx"]
            if "pqv" in params:
                reality_settings["pqv"] = params["pqv"]
            json_template["outbounds"][0]["streamSettings"]["realitySettings"] = reality_settings
        elif params.get("security") == "tls":
            json_template["outbounds"][0]["streamSettings"]["tlsSettings"] = {
                "serverName": params.get("sni", params.get("host", "")),
                "fingerprint": params.get("fp", "chrome")
            }

        # Network settings
        _configure_vless_transport(json_template, net_type, params)

        if "flow" in params:
            json_template["outbounds"][0]["settings"]["vnext"][0]["users"][0]["flow"] = params["flow"]

        return json.dumps(json_template, indent=2), name
    except Exception as e:
        logging.error(f"VLESS parse error: {e}")
        raise ValueError(f"Failed to parse VLESS link: {e}")


def format_traffic(bytes_value, lang: str):
    units = [
        get_text("unit_bytes", lang),
        get_text("unit_kb", lang),
        get_text("unit_mb", lang),
        get_text("unit_gb", lang),
        get_text("unit_tb", lang),
        get_text("unit_pb", lang),
    ]
    try:
        value = float(bytes_value)
    except (ValueError, TypeError):
        return f"0 {units[0]}"
    unit_index = 0
    while value >= 1000 and unit_index < len(units) - 1:
        value /= 1000
        unit_index += 1
    return f"{value:.2f} {units[unit_index]}"


def format_uptime(seconds, lang: str):
    try:
        seconds = int(seconds)
    except (ValueError, TypeError):
        return f"0{get_text('unit_second_short', lang)}"
    days = seconds // (24 * 3600)
    seconds %= 24 * 3600
    hours = seconds // 3600
    seconds %= 3600
    minutes = seconds // 60
    day_unit = get_text("unit_day_short", lang)
    hour_unit = get_text("unit_hour_short", lang)
    min_unit = get_text("unit_minute_short", lang)
    parts = []
    if days > 0:
        parts.append(f"{days}{day_unit}")
    if hours > 0:
        parts.append(f"{hours}{hour_unit}")
    parts.append(f"{minutes}{min_unit}")
    return " ".join(parts)


def _coerce_float(value, default: float = 0.0) -> float:
    try:
        return float(value or 0)
    except (ValueError, TypeError):
        return default


def format_node_event_time(timestamp: float, lang: str) -> str:
    if _coerce_float(timestamp, 0.0) <= 0:
        return get_text("node_uptime_not_recorded", lang)
    try:
        return datetime.fromtimestamp(float(timestamp)).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return get_text("node_uptime_not_recorded", lang)


def get_node_runtime_status(node: dict, offline_timeout: float, now: float | None = None) -> str:
    if now is None:
        now = time.time()
    last_seen = _coerce_float((node or {}).get("last_seen"), 0.0)
    if (node or {}).get("is_restarting"):
        return "restarting"
    if last_seen <= 0 or now - last_seen >= offline_timeout:
        return "offline"
    return "online"


def get_node_uptime_snapshot(node: dict, lang: str, offline_timeout: float, now: float | None = None) -> dict[str, Any]:
    if now is None:
        now = time.time()

    node = node or {}
    stats = node.get("stats", {}) or {}
    availability = node.get("availability", {}) or {}
    status = get_node_runtime_status(node, offline_timeout, now)

    total_online = _coerce_float(availability.get("total_online_seconds"), 0.0)
    total_downtime = _coerce_float(availability.get("total_downtime_seconds"), 0.0)
    internet_downtime = _coerce_float(availability.get("total_internet_downtime_seconds"), 0.0)
    physical_downtime = _coerce_float(availability.get("total_physical_downtime_seconds"), 0.0)
    status_since = _coerce_float(availability.get("status_since"), 0.0)
    current_downtime_started_at = _coerce_float(availability.get("current_downtime_started_at"), 0.0)

    if status == "online" and status_since > 0:
        total_online += max(0.0, now - status_since)

    ongoing_downtime = 0.0
    ongoing_outage_kind = ""
    if status in {"offline", "restarting"}:
        ongoing_downtime = max(
            0.0,
            now
            - (
                current_downtime_started_at
                or status_since
                or _coerce_float(node.get("last_seen"), 0.0)
                or now
            ),
        )
        total_downtime += ongoing_downtime
        if status == "restarting":
            physical_downtime += ongoing_downtime
            ongoing_outage_kind = "physical"
        else:
            ongoing_outage_kind = "pending"

    return {
        "status": status,
        "current_uptime": format_uptime(stats.get("uptime", 0), lang),
        "last_downtime": format_node_event_time(availability.get("last_downtime_at"), lang),
        "last_reboot": format_node_event_time(availability.get("last_reboot_at"), lang),
        "total_uptime": format_uptime(total_online, lang),
        "total_downtime": format_uptime(total_downtime, lang),
        "internet_downtime": format_uptime(internet_downtime, lang),
        "physical_downtime": format_uptime(physical_downtime, lang),
        "current_downtime": format_uptime(ongoing_downtime, lang),
        "has_ongoing_outage": ongoing_downtime > 0,
        "ongoing_outage_kind": ongoing_outage_kind,
    }


def build_node_uptime_report(node: dict, lang: str, offline_timeout: float) -> str:
    snapshot = get_node_uptime_snapshot(node, lang, offline_timeout)
    extra = ""
    if snapshot["has_ongoing_outage"]:
        if snapshot["ongoing_outage_kind"] == "physical":
            extra = "\n\n" + get_text(
                "node_uptime_rebooting_now",
                lang,
                current_downtime=snapshot["current_downtime"],
            )
        else:
            extra = "\n\n" + get_text(
                "node_uptime_pending_reason",
                lang,
                current_downtime=snapshot["current_downtime"],
            )

    status_key = {
        "online": "node_uptime_status_online",
        "offline": "node_uptime_status_offline",
        "restarting": "node_uptime_status_restarting",
    }[snapshot["status"]]

    return get_text(
        "node_uptime_report",
        lang,
        name=escape_html(node.get("name", "Unknown")),
        status=get_text(status_key, lang),
        current_uptime=snapshot["current_uptime"],
        last_downtime=snapshot["last_downtime"],
        last_reboot=snapshot["last_reboot"],
        total_uptime=snapshot["total_uptime"],
        total_downtime=snapshot["total_downtime"],
        internet_downtime=snapshot["internet_downtime"],
        physical_downtime=snapshot["physical_downtime"],
        extra=extra,
    )


def get_server_timezone_label():
    try:
        is_dst = time.daylight and time.localtime().tm_isdst > 0
        offset_seconds = -time.altzone if is_dst else -time.timezone
        offset_hours = offset_seconds // 3600
        return f" (GMT{('+' if offset_hours >= 0 else '')}{offset_hours})"
    except Exception:
        return ""


async def detect_xray_client():
    """
    Detect Xray client installation.
    Returns: (client_type, container_name, setup_variant)
    - client_type: "amnezia", "marzban", "3x-ui", or None
    - container_name: Docker container name or None for native install
    - setup_variant: "standard", "akiyamov", "native", or None
    """
    # Check native 3x-ui first
    try:
        proc = await asyncio.create_subprocess_exec(
            "which", "x-ui",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await proc.communicate()
        if proc.returncode == 0 and stdout.decode().strip():
            return ("3x-ui", None, "native")
    except Exception:
        logging.debug("Native panel probe unavailable", exc_info=True)

    # Fallback: check Docker containers
    try:
        proc = await asyncio.create_subprocess_exec(
            "docker", "ps", "--format", "{{.Names}} {{.Image}}",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await proc.communicate()
        output = stdout.decode().strip()

        if output:
            # Check for Akiyamov setup directory
            akiyamov_path = "/opt/xray-vps-setup"
            is_akiyamov = os.path.isdir(akiyamov_path)

            for line in output.split("\n"):
                parts = line.split()
                if len(parts) >= 2:
                    name, image = (parts[0], parts[1])
                    if (
                        "amnezia" in image.lower()
                        and "xray" in image.lower()
                        or name == "amnezia-xray"
                    ):
                        return ("amnezia", name, "standard")
                    if "marzban" in image.lower() or "marzban" in name:
                        variant = "akiyamov" if is_akiyamov else "standard"
                        return ("marzban", name, variant)
                    if "3x-ui" in name.lower() or "3x-ui" in image.lower() or "x-ui" in image.lower():
                        return ("3x-ui", name, "standard")
    except Exception:
        logging.debug("Container panel probe unavailable", exc_info=True)

    return (None, None, None)


async def initial_restart_check(bot: Bot):
    from .restart_notification import notify_and_clear_restart_flag

    await notify_and_clear_restart_flag(
        bot, RESTART_FLAG_FILE, get_user_lang, get_text, InlineKeyboardMarkup,
    )


async def initial_reboot_check(bot: Bot):
    if os.path.exists(REBOOT_FLAG_FILE):
        try:
            with open(REBOOT_FLAG_FILE, "r") as f:
                uid = int(f.read().strip())
            lang = get_user_lang(uid)
            await bot.send_message(
                chat_id=uid,
                text=f"✅ {get_text('utils_server_rebooted', lang)}",
                parse_mode="HTML",
            )
        except Exception as e:
            logging.error(f"Reboot check error: {e}")
        finally:
            if os.path.exists(REBOOT_FLAG_FILE):
                os.remove(REBOOT_FLAG_FILE)


def get_app_version() -> str:
    if config.INSTALLED_VERSION:
        ver = config.INSTALLED_VERSION.strip()
        return ver if ver.startswith("v") else f"v{ver}"
    try:
        changelog_path = os.path.join(config.BASE_DIR, "CHANGELOG.md")
        if not os.path.exists(changelog_path):
            changelog_path = os.path.join(config.BASE_DIR, "docs", "CHANGELOG.md")
        if os.path.exists(changelog_path):
            with open(changelog_path, "r", encoding="utf-8") as f:
                content = f.read()
                match = re.search("## \\[(\\d+\\.\\d+\\.\\d+)\\]", content)
                if match:
                    return f"v{match.group(1)}"
    except Exception:
        logging.debug("Unable to read application version", exc_info=True)
    return "v1.0.0"


def update_env_variable(key: str, value: str, env_path: str = None):
    if env_path is None:
        env_path = os.path.join(config.BASE_DIR, ".env")
    if not os.path.exists(env_path):
        return
    try:
        with open(env_path, "r") as f:
            lines = f.readlines()
        new_lines = []
        found = False
        value_str = str(value).replace('"', '\\"')
        for line in lines:
            if line.strip().startswith(f"{key}="):
                new_lines.append(f'{key}="{value_str}"\n')
                found = True
            else:
                new_lines.append(line)
        if not found:
            new_lines.append(f'{key}="{value_str}"\n')
        fd = os.open(env_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 384)
        with os.fdopen(fd, "w") as f:
            f.writelines(new_lines)
    except Exception as e:
        logging.error(f"Error updating env variable {key}: {e}")


def _load_favicon_image(source_url_or_path):
    img = None

    # 1. Load image (Base64 / URL / Path)
    if source_url_or_path.startswith('data:image'):
        try:
            # Handle Base64 (data:image/png;base64,...)
            if "," in source_url_or_path:
                header, encoded = source_url_or_path.split(",", 1)
            else:
                encoded = source_url_or_path
            img_data = base64.b64decode(encoded)
            img = Image.open(BytesIO(img_data))
        except Exception as e:
            logging.error(f"Failed to decode base64 image: {e}")
            return False

    elif source_url_or_path.startswith('http'):
        try:
            response = requests.get(source_url_or_path, timeout=10)
            if response.status_code == 200:
                img = Image.open(BytesIO(response.content))
        except Exception as e:
            logging.error(f"Failed to download image: {e}")

    elif os.path.exists(source_url_or_path):
        img = Image.open(source_url_or_path)
    return img


def generate_favicons(source_url_or_path: str, output_dir: str):
    """
    Generates a set of favicons and a manifest from the source image.
    Supports: URL (http), Local path, Base64 (data:image).
    Completely overwrites the target directory content.
    """
    if not Image:
        logging.error("Pillow not installed. Cannot generate favicons.")
        return False

    # 0. Clean directory before generation
    if os.path.exists(output_dir):
        try:
            for filename in os.listdir(output_dir):
                file_path = os.path.join(output_dir, filename)
                if os.path.isfile(file_path):
                    os.unlink(file_path)
            logging.info(f"Favicon directory {output_dir} cleaned.")
        except Exception as e:
            logging.error(f"Error cleaning favicon directory: {e}")
    else:
        os.makedirs(output_dir, exist_ok=True)

    try:
        img = _load_favicon_image(source_url_or_path)

        if not img:
            log_source = source_url_or_path[:50] + "..." if len(source_url_or_path) > 50 else source_url_or_path
            logging.error(f"Failed to load source image for favicon: {log_source}")
            return False

        # Convert to RGBA to preserve transparency
        img = img.convert("RGBA")

        # Default theme for manifest (white)
        theme_color_hex = "#ffffff"

        # 2. Slice and save PNG (with transparency)
        icons_config = [
            ("favicon-16x16.png", (16, 16)),
            ("favicon-32x32.png", (32, 32)),
            ("apple-touch-icon.png", (180, 180)),
            ("android-chrome-192x192.png", (192, 192)),
            ("android-chrome-512x512.png", (512, 512))
        ]

        for filename, size in icons_config:
            resized_img = img.resize(size, Image.Resampling.LANCZOS)
            resized_img.save(os.path.join(output_dir, filename), format="PNG")

        # 3. Save ICO (multi-size, supports transparency)
        img.save(os.path.join(output_dir, "favicon.ico"), format="ICO", sizes=[(16, 16), (32, 32), (48, 48)])

        # 4. Generate site.webmanifest
        manifest_content = {
            "name": "TG Bot Panel",
            "short_name": "BotPanel",
            "icons": [
                {
                    "src": "/static/favicons/android-chrome-192x192.png",
                    "sizes": "192x192",
                    "type": "image/png"
                },
                {
                    "src": "/static/favicons/android-chrome-512x512.png",
                    "sizes": "512x512",
                    "type": "image/png"
                }
            ],
            "theme_color": theme_color_hex,
            "background_color": theme_color_hex,
            "display": "standalone"
        }

        with open(os.path.join(output_dir, "site.webmanifest"), "w", encoding="utf-8") as f:
            json.dump(manifest_content, f, indent=2)

        logging.info(f"Favicons generated successfully in {output_dir}. Theme: {theme_color_hex}")
        return True

    except Exception as e:
        logging.error(f"Error generating favicons: {e}")
        return False


# --- Audit Logging ---

# Path to the audit log file (using config.BASE_DIR)
AUDIT_LOG_DIR = os.path.join(config.BASE_DIR, "logs", "audit")
AUDIT_LOG_FILE = os.path.join(AUDIT_LOG_DIR, "audit.log")

# Audit event types


class AuditEvent:
    # User actions
    USER_ADDED = "USER_ADDED"
    USER_DELETED = "USER_DELETED"
    USER_ROLE_CHANGED = "USER_ROLE_CHANGED"

    # Node actions
    NODE_ADDED = "NODE_ADDED"
    NODE_DELETED = "NODE_DELETED"
    NODE_RENAMED = "NODE_RENAMED"

    # System actions
    SYSTEM_UPDATE_STARTED = "SYSTEM_UPDATE_STARTED"
    SYSTEM_UPDATE_COMPLETED = "SYSTEM_UPDATE_COMPLETED"
    SYSTEM_REBOOT = "SYSTEM_REBOOT"
    SYSTEM_RESTART = "SYSTEM_RESTART"
    SYSTEM_OPTIMIZE = "SYSTEM_OPTIMIZE"

    # Security settings
    CRED_UPDATED = "CRED_UPDATED"
    CRED_RESET = "CRED_RESET"
    CONFIG_CHANGED = "CONFIG_CHANGED"
    KEYBOARD_CHANGED = "KEYBOARD_CHANGED"

    # Data actions
    LOGS_CLEARED = "LOGS_CLEARED"
    TRAFFIC_RESET = "TRAFFIC_RESET"
    BACKUP_CREATED = "BACKUP_CREATED"
    BACKUP_RESTORED = "BACKUP_RESTORED"

    # Service actions
    SERVICE_STARTED = "SERVICE_STARTED"
    SERVICE_STOPPED = "SERVICE_STOPPED"
    SERVICE_RESTARTED = "SERVICE_RESTARTED"

    # Authentication
    LOGIN_SUCCESS = "LOGIN_SUCCESS"
    LOGIN_FAILED = "LOGIN_FAILED"
    LOGOUT = "LOGOUT"
    SESSION_EXPIRED = "SESSION_EXPIRED"
    SESSION_REVOKED = "SESSION_REVOKED"

    # Dangerous actions
    SHELL_COMMAND_EXECUTED = "SHELL_COMMAND_EXECUTED"
    FILE_UPLOADED = "FILE_UPLOADED"
    FILE_DELETED = "FILE_DELETED"


def init_audit_log():
    """Initialize audit log directory"""
    try:
        Path(AUDIT_LOG_DIR).mkdir(parents=True, exist_ok=True)
        if not os.path.exists(AUDIT_LOG_FILE):
            with open(AUDIT_LOG_FILE, 'w', encoding='utf-8') as f:
                f.write(f"# Audit Log Started: {datetime.utcnow().isoformat()}Z\n")
    except Exception as e:
        logging.error(f"Failed to initialize audit log: {e}")


def log_audit_event(
    event_type: str,
    user_id: int,
    details: dict[str, Any] | None = None,
    severity: str = "INFO",
    ip_address: str | None = None
):
    """
    Records an audit event to the log

    Args:
        event_type: Event type (from AuditEvent)
        user_id: Telegram User ID
        details: Additional event details (will be serialized to JSON)
        severity: Severity level (INFO, WARNING, CRITICAL)
        ip_address: User IP address (if available)
    """
    try:
        # Create directory if it doesn't exist
        if not os.path.exists(AUDIT_LOG_DIR):
            init_audit_log()

        # Format the entry
        timestamp = datetime.utcnow().isoformat() + "Z"
        is_admin = user_id == config.ADMIN_USER_ID
        role = "ADMIN" if is_admin else "USER"

        log_entry = {
            "timestamp": timestamp,
            "event": event_type,
            "user_id": user_id,
            "role": role,
            "severity": severity,
            "ip_address": ip_address or "N/A",
            "details": details or {}
        }

        # Write to file
        with open(AUDIT_LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(json.dumps(log_entry, ensure_ascii=False) + "\n")

        # Duplicate to main log for critical events
        if severity == "CRITICAL":
            logging.critical(f"AUDIT: {event_type} by user {user_id} | {details}")
        elif severity == "WARNING":
            logging.warning(f"AUDIT: {event_type} by user {user_id}")
        else:
            logging.info(f"AUDIT: {event_type} by user {user_id}")

    except Exception as e:
        logging.error(f"Failed to write audit log: {e}")


def get_audit_logs(limit: int = 100, event_filter: str | None = None) -> list:
    """
    Retrieves the latest entries from the audit log

    Args:
        limit: Maximum number of entries
        event_filter: Filter by event type

    Returns:
        List of audit entries
    """
    try:
        if not os.path.exists(AUDIT_LOG_FILE):
            return []

        logs = []
        with open(AUDIT_LOG_FILE, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                try:
                    entry = json.loads(line)
                    if event_filter and entry.get('event') != event_filter:
                        continue
                    logs.append(entry)
                except json.JSONDecodeError:
                    continue

        # Return last N entries
        return logs[-limit:] if len(logs) > limit else logs

    except Exception as e:
        logging.error(f"Failed to read audit logs: {e}")
        return []


def clear_old_audit_logs(days_to_keep: int = 90):
    """
    Removes audit entries older than the specified number of days

    Args:
        days_to_keep: How many days to keep logs
    """
    try:
        if not os.path.exists(AUDIT_LOG_FILE):
            return

        cutoff_time = time.time() - (days_to_keep * 86400)
        temp_file = AUDIT_LOG_FILE + ".tmp"
        kept_count = 0
        removed_count = 0

        with open(AUDIT_LOG_FILE, 'r', encoding='utf-8') as f_in:
            with open(temp_file, 'w', encoding='utf-8') as f_out:
                for line in f_in:
                    if line.startswith('#'):
                        f_out.write(line)
                        continue

                    try:
                        entry = json.loads(line.strip())
                        entry_time = datetime.fromisoformat(entry['timestamp'].replace('Z', '+00:00')).timestamp()

                        if entry_time >= cutoff_time:
                            f_out.write(line)
                            kept_count += 1
                        else:
                            removed_count += 1
                    except (json.JSONDecodeError, KeyError, ValueError):
                        # Keep corrupted entries
                        f_out.write(line)

        # Replace original file
        os.replace(temp_file, AUDIT_LOG_FILE)
        logging.info(f"Audit log cleanup: kept {kept_count}, removed {removed_count} entries")

    except Exception as e:
        logging.error(f"Failed to clean audit logs: {e}")
        # Remove temporary file in case of error
        if os.path.exists(temp_file):
            try:
                os.remove(temp_file)
            except Exception:
                logging.debug("Unable to remove temporary file", exc_info=True)


# Initialize on successful load
init_audit_log()
