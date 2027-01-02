from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import os
import time
from collections import deque
from datetime import datetime
from typing import Any, Final
from urllib.parse import urlsplit

import aiohttp
from aiohttp import web

from .. import config as current_config
from .. import metrics_history, nodes_db, shared_state
from ..config import BASE_DIR, DEFAULT_LANGUAGE, DEPLOY_MODE
from ..i18n import get_user_lang, _
from ..network_addresses import node_ip_addresses
from ..rbac import is_admin as _is_admin
from ..utils import (
    decrypt_data,
    encrypt_data,
    encrypt_for_web,
    get_host_path,
    get_node_uptime_snapshot,
)
from .auth import COOKIE_NAME, SERVER_SESSIONS, _get_public_base_url, get_current_user
from .notification_state import get_user_notifications

# Lazy imports: traffic_module and services are loaded on-demand
# from modules import traffic as traffic_module
# from modules.services import get_all_services_status

routes = web.RouteTableDef()

KEEPALIVE_INTERVAL: Final[int] = 25
SSE_ACCEPT_HEADER: Final[str] = "text/event-stream"


def _build_plain_api_notice(path: str, stream_kind: str = "SSE") -> web.Response:
    message = (
        f"Это обычный HTTP/HTTPS-запрос.\n"
        f"Маршрут {path} является внутренним {stream_kind}-endpoint и не предназначен для прямого открытия в "
        "браузере.\n"
        f"Используйте WebUI или специализированный клиент ({SSE_ACCEPT_HEADER})."
    )
    return web.Response(text=message, content_type="text/plain", status=406)


def _is_sse_request(request: web.Request) -> bool:
    accept_header = request.headers.get("Accept", "")
    return SSE_ACCEPT_HEADER in accept_header.lower()


async def _prepare_sse(response: web.StreamResponse, request: web.Request) -> bool:
    """Send SSE headers; return False if the client already went away.

    Browsers tear down an EventSource and open a new one on every source switch,
    so the old request often reaches prepare() after its transport is closing.
    """
    try:
        await response.prepare(request)
        return True
    except (aiohttp.ClientConnectionResetError, ConnectionResetError, ConnectionError):
        return False


async def _open_sse_stream(request: web.Request) -> tuple[web.StreamResponse, bool]:
    """Create, configure headers on, and prepare an EventSource response."""
    response = web.StreamResponse(status=200, reason="OK")
    response.headers["Content-Type"] = "text/event-stream"
    response.headers["Cache-Control"] = "no-cache"
    response.headers["Connection"] = "keep-alive"
    response.headers["X-Accel-Buffering"] = "no"
    prepared = await _prepare_sse(response, request)
    return response, prepared


async def _sse_should_stop(
    request: web.Request,
    response: web.StreamResponse,
    current_token: str | None,
) -> bool:
    """Handle shutdown/disconnect/session expiry and return True when the SSE loop should stop."""
    if shared_state.IS_RESTARTING:
        try:
            await response.write(b"event: shutdown\ndata: restarting\n\n")
        except Exception as exc:
            logging.debug(f"SSE shutdown write aborted: {exc}")
        return True

    try:
        if request.transport is None or request.transport.is_closing():
            return True
    except Exception:
        return True

    if _session_expired(current_token):
        try:
            await response.write(b"event: session_status\ndata: expired\n\n")
            await response.drain()
        except Exception as exc:
            logging.debug(f"SSE session expired write aborted: {exc}")
        return True

    return False


async def _run_sse_loop(
    request: web.Request,
    interval_getter,
    tick,
    *,
    error_label: str,
) -> web.StreamResponse:
    """Run an authenticated EventSource loop until disconnect, shutdown, or expiry."""
    current_token = request.cookies.get(COOKIE_NAME)
    response, prepared = await _open_sse_stream(request)
    if not prepared:
        return response

    shutdown_event = request.app.get("shutdown_event")
    try:
        while True:
            if await _sse_should_stop(request, response, current_token):
                break
            if not await tick(response):
                break
            sleep_time = float(interval_getter())
            if shutdown_event:
                try:
                    if not shared_state.IS_RESTARTING:
                        await asyncio.wait_for(shutdown_event.wait(), timeout=sleep_time)
                        break
                except asyncio.TimeoutError:
                    pass
            else:
                await asyncio.sleep(sleep_time)
    except asyncio.CancelledError:
        pass
    except Exception as exc:
        if "closing transport" not in str(exc) and "'NoneType' object" not in str(exc):
            logging.error("%s: %s", error_label, exc)

    return response


def _build_websocket_notice(path: str) -> web.Response:
    message = (
        f"Это обычный HTTP/HTTPS-запрос.\n"
        f"Маршрут {path} является внутренним WebSocket-endpoint и не предназначен для прямого открытия в браузере.\n"
        "Используйте WebUI или WebSocket-клиент с Upgrade: websocket."
    )
    return web.Response(text=message, content_type="text/plain", status=426)


def _session_expired(current_token: str | None) -> bool:
    return bool(current_token and current_token not in SERVER_SESSIONS)


def _encrypt_node_stats_for_web(stats: dict[str, Any] | None) -> dict[str, Any]:
    payload = dict(stats or {})
    for key in ("ipv4", "ipv6", "external_ip"):
        if key in payload:
            payload[key] = encrypt_for_web(payload[key] or "")
    ping = payload.get("ping")
    payload["ping"] = encrypt_for_web(ping) if ping is not None else ""
    return payload


def _encrypt_node_services_for_web(services: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    return [
        {
            "name": encrypt_for_web(service.get("name", "")),
            "type": encrypt_for_web(service.get("type", "systemd")),
            "status": encrypt_for_web(service.get("status", "")),
        }
        for service in (services or [])
    ]


def _collect_local_ips() -> list[str]:
    ips: list[str] = ["127.0.0.1", "localhost", "::1"]
    try:
        import netifaces  # type: ignore

        for iface in netifaces.interfaces():
            try:
                addrs = netifaces.ifaddresses(iface)
                if netifaces.AF_INET in addrs:
                    for addr_info in addrs[netifaces.AF_INET]:
                        ip = str(addr_info.get("addr", "")).strip()
                        if ip and not ip.startswith("169.254."):
                            ips.append(ip)
            except Exception as exc:
                logging.debug("Could not collect interface addresses for %s: %s", iface, exc)
                continue
    except Exception as exc:
        logging.debug("Could not enumerate local network interfaces: %s", exc)
        try:
            import socket

            hostname = socket.gethostname()
            for addr in socket.getaddrinfo(hostname, None, socket.AF_INET):
                ip = str(addr[4][0]).strip()
                if ip and not ip.startswith("169.254."):
                    ips.append(ip)
        except OSError as fallback_exc:
            logging.debug("Could not resolve local IPv4 addresses: %s", fallback_exc)
    return list(dict.fromkeys(ips))


def _safe_agent_ip() -> str:
    cached = str(getattr(shared_state, "AGENT_IP_CACHE", "")).strip()
    if cached and cached not in {"Loading...", "Unknown", "-", "None"}:
        return cached
    local_ips = [ip for ip in _collect_local_ips() if ip not in {"127.0.0.1", "localhost", "::1"}]
    if local_ips:
        return local_ips[0]
    return "127.0.0.1"


def _safe_agent_ping() -> str:
    return getattr(shared_state, "AGENT_PING_CACHE", "n/a")


def _normalize_host(host: str) -> str:
    raw_host = host.strip().strip("[]")
    try:
        return str(ipaddress.ip_address(raw_host))
    except ValueError:
        return raw_host


def _is_local_terminal_stats_target(host: str, agent_ip: str) -> bool:
    normalized_host = _normalize_host(host)
    if normalized_host in {_normalize_host(agent_ip), "127.0.0.1", "localhost", "::1"}:
        return True

    try:
        ip = ipaddress.ip_address(normalized_host)
        if ip.is_loopback or ip.is_unspecified:
            return True
    except ValueError:
        pass

    local_ips = {_normalize_host(ip) for ip in _collect_local_ips()}
    return normalized_host in local_ips


async def _is_allowed_terminal_host(host: str) -> bool:
    normalized_host = _normalize_host(host)
    if normalized_host in {"127.0.0.1", "localhost", "::1"}:
        return True

    try:
        ip = ipaddress.ip_address(normalized_host)
        if ip.is_loopback or ip.is_unspecified:
            return True
    except ValueError:
        pass

    local_ips = {_normalize_host(ip) for ip in _collect_local_ips()}
    if normalized_host in local_ips:
        return True

    agent_ip = _safe_agent_ip()
    if agent_ip not in {"", "Loading...", "Unknown", "-"} and normalized_host == _normalize_host(agent_ip):
        return True

    all_nodes = await nodes_db.get_all_nodes()
    allowed_node_ips = {
        _normalize_host(str(node.get("ip", "")).strip())
        for node in all_nodes.values()
        if str(node.get("ip", "")).strip() and str(node.get("ip", "")).strip() not in {"Unknown", "Loading...", "-"}
    }
    return normalized_host in allowed_node_ips


_cached_top_folders: list[str] = []
_last_folder_check: float = 0.0

_SAVED_AUTH_PH = "*** SAVED " + "PASSWORD ***"
_SAVED_PASSPHRASE_PLACEHOLDER = "*** SAVED " + "PASSPHRASE ***"
_SAVED_KEY_PLACEHOLDER = "*** SAVED SECURE KEY ***"


async def _get_top_folders() -> list[str]:
    global _cached_top_folders, _last_folder_check
    import sys

    import psutil

    if sys.platform == 'win32':
        return []

    now = time.time()
    if now - _last_folder_check < 300:  # cache for 5 mins
        return _cached_top_folders

    try:
        total_disk_mb = float(psutil.disk_usage(get_host_path("/")).total) / (1024 * 1024)
        if total_disk_mb <= 0:
            total_disk_mb = 1.0

        paths = sorted(
            entry.path for entry in os.scandir("/")
            if not entry.name.startswith(".") and entry.name not in {"proc", "sys", "dev", "run"}
        )
        if not paths:
            return []
        # GNU du reads NUL-delimited filenames on stdin. Its executable and options are fixed.
        proc = await asyncio.create_subprocess_exec(
            "/usr/bin/du", "-sm", "--null", "--files0-from=-",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        payload = b"".join(os.fsencode(path) + b"\0" for path in paths)
        try:
            stdout_b, _stderr_b = await asyncio.wait_for(proc.communicate(input=payload), timeout=15)
        except asyncio.TimeoutError:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
            raise
        if stdout_b:
            records = (line.partition("\t") for line in stdout_b.decode(errors="replace").split("\0") if line)
            largest = sorted(
                ((int(size), path) for size, sep, path in records if sep and size.isdecimal()),
                reverse=True,
            )[:5]
            folders = []
            for size_mb, path in largest:
                size_fmt = f"{size_mb / 1024:.1f} GiB" if size_mb >= 1024 else f"{size_mb} MiB"
                percent = (size_mb / total_disk_mb) * 100
                folders.append({"name": path[:15], "fmt": size_fmt, "percent": percent})

            if folders:
                _cached_top_folders = [f"{f['name']} ({f['fmt']}|{f['percent']:.2f}%)" for f in folders]
            _last_folder_check = now
    except Exception as e:
        import logging
        logging.error(f"Error getting top folders: {e}")

    return _cached_top_folders


def _top_disk_usage(psutil, sizeof_fmt):
    partitions = psutil.disk_partitions(all=False)
    disk_info = []
    for part in partitions:
        if part.fstype and part.fstype not in (
            "squashfs",
            "tmpfs",
            "devtmpfs",
            "overlay",
            "shm",
            "sysfs",
            "proc",
            "devpts",
            "cgroup",
            "cgroup2",
        ):
            try:
                usage = psutil.disk_usage(get_host_path(part.mountpoint))
                disk_info.append({
                    "name": part.mountpoint[:15] if len(part.mountpoint) > 1 else "/",
                    "used": usage.used,
                    "percent": usage.percent
                })
            except OSError as exc:
                logging.debug("Could not read disk usage for %s: %s", part.mountpoint, exc)

    if not disk_info:
        try:
            usage = psutil.disk_usage(get_host_path("/"))
            disk_info.append({"name": "/", "used": usage.used, "percent": usage.percent})
        except OSError as exc:
            logging.debug("Could not read disk usage for host root: %s", exc)

    sorted_disks = sorted(disk_info, key=lambda d: d["used"], reverse=True)[:5]
    return [
        f"{d['name']} ({sizeof_fmt(d['used'])}|{d['percent']:.2f}%)"
        for d in sorted_disks
    ]


def _list_processes(psutil):
    attrs = ["pid", "name", "cmdline", "cpu_percent", "memory_percent", "memory_info"]

    processes: list[dict[str, Any]] = []
    for proc in psutil.process_iter(attrs):
        try:
            info = proc.info
            name = str(info.get("name", ""))

            if "python" in name.lower():
                cmdline = info.get("cmdline", [])
                if cmdline:
                    cmd_str = " ".join(cmdline).lower()
                    if "watchdog.py" in cmd_str:
                        name = "tg-watchdog"
                    elif "bot.py" in cmd_str or "main.py" in cmd_str:
                        name = "tg-bot"

            info["name"] = name[:15]
            processes.append(info)
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return processes


def _get_top_processes(metric: str) -> list[str]:
    import psutil

    def sizeof_fmt(num: float) -> str:
        for unit in ["B", "KiB", "MiB", "GiB", "TiB"]:
            if abs(num) < 1024.0:
                return f"{num:3.1f} {unit}"
            num /= 1024.0
        return f"{num:.1f} PiB"

    try:
        processes = _list_processes(psutil)

        def get_rss(proc: dict[str, Any]) -> str:
            mem = proc.get("memory_info")
            return sizeof_fmt(mem.rss) if mem else "n/a"

        def get_cpu_freq(proc: dict[str, Any], mhz: float) -> str:
            used = float(proc.get("cpu_percent", 0)) / 100 * mhz
            return f"{used / 1000:.2f} GHz" if used >= 1000 else f"{used:.0f} MHz"

        # "name (primary|alt)": the dashboard toggles between the two values on click.
        if metric == "cpu":
            cpu_count = psutil.cpu_count() or 1
            freq = psutil.cpu_freq()
            mhz = freq.current if freq else 0
            sorted_processes = sorted(processes, key=lambda p: p.get("cpu_percent", 0), reverse=True)[:5]
            return [
                f"{p['name']} ({p.get('cpu_percent', 0) / cpu_count:.1f}%"
                + (f"|{get_cpu_freq(p, mhz)}" if mhz else "")
                + ")"
                for p in sorted_processes
            ]

        if metric == "ram":
            sorted_processes = sorted(processes, key=lambda p: p.get("memory_percent", 0), reverse=True)[:5]
            return [f"{p['name']} ({p.get('memory_percent', 0):.1f}%|{get_rss(p)})" for p in sorted_processes]

        if metric == "disk":
            return _top_disk_usage(psutil, sizeof_fmt)

        return []
    except Exception:
        logging.exception("Failed to gather top processes")
        return []


async def _write_sse(response: web.StreamResponse, event: str, data: Any) -> None:
    payload = json.dumps(data)
    await response.write(f"event: {event}\ndata: {payload}\n\n".encode())


async def _stream_agent_snapshot(response, psutil):
    from core.utils import get_cached_agent_availability_pills
    cached_pills, rolling_pct = get_cached_agent_availability_pills()

    current_stats: dict[str, Any] = {
        "cpu": 0,
        "ram": 0,
        "disk": 0,
        "ip": encrypt_for_web(_safe_agent_ip()),
        "ping": encrypt_for_web(_safe_agent_ping()),
        "net_sent": 0,
        "net_recv": 0,
        "boot_time": 0,
        "bot_start_time": shared_state.AGENT_BOT_START_TIME,
        "agent_availability": {
            "current_uptime_since": shared_state.AGENT_AVAILABILITY.get(
                "status_since", shared_state.AGENT_BOT_START_TIME
            ),
            "last_downtime_at": shared_state.AGENT_AVAILABILITY.get("last_downtime_at", 0),
            "last_reboot_at": shared_state.AGENT_AVAILABILITY.get("last_reboot_at", 0),
            "total_online_secs": shared_state.AGENT_AVAILABILITY.get("total_online_seconds", 0),
            "total_downtime_secs": shared_state.AGENT_AVAILABILITY.get("total_downtime_seconds", 0),
            "internet_downtime_secs": shared_state.AGENT_AVAILABILITY.get("total_internet_downtime_seconds", 0),
            "physical_downtime_secs": max(
                0.0,
                float(shared_state.AGENT_AVAILABILITY.get("total_downtime_seconds", 0))
                - float(shared_state.AGENT_AVAILABILITY.get("total_internet_downtime_seconds", 0)),
            ),
            "pills": cached_pills,
            "rolling_uptime_pct": rolling_pct,
        },
    }

    try:
        from modules import traffic as traffic_module
        rx_total, tx_total = traffic_module.get_current_traffic_total()
        net_if = psutil.net_io_counters(pernic=True)
        network_sample_time = time.time()
        mem = psutil.virtual_memory()
        disk = psutil.disk_usage(get_host_path("/"))
        freq = psutil.cpu_freq()
        try:
            disk_io = psutil.disk_io_counters()
        except Exception:
            disk_io = None
        proc_cpu = await asyncio.to_thread(_get_top_processes, "cpu")
        proc_ram = await asyncio.to_thread(_get_top_processes, "ram")
        proc_disk = await _get_top_folders() or await asyncio.to_thread(_get_top_processes, "disk")
        current_stats.update(
            {
                "net_sent": tx_total,
                "net_recv": rx_total,
                "boot_time": psutil.boot_time(),
                "ram_total": mem.total,
                "ram_used": mem.total - mem.available,
                "disk_total": disk.total,
                "disk_free": disk.free,
                "disk_read": disk_io.read_bytes if disk_io else None,
                "disk_write": disk_io.write_bytes if disk_io else None,
                "disk_sample_time": time.time(),
                "cpu_freq": freq.current if freq else 0,
                "process_cpu": proc_cpu,
                "process_ram": proc_ram,
                "process_disk": proc_disk,
                "interfaces": {key: value._asdict() for key, value in net_if.items()},
                "network_sample_time": network_sample_time,
            }
        )
    except Exception:
        logging.debug("Agent stats collection skipped", exc_info=True)

    if shared_state.AGENT_HISTORY:
        latest = shared_state.AGENT_HISTORY[-1]
        current_stats.update({"cpu": latest["c"], "ram": latest["r"], "swap": latest.get("swap")})
        try:
            current_stats["disk"] = psutil.disk_usage(get_host_path("/")).percent
        except OSError:
            logging.debug("Unable to refresh agent disk usage", exc_info=True)

    await _write_sse(
        response,
        "agent_stats",
        {"stats": current_stats, "history": list(shared_state.AGENT_HISTORY)},
    )


async def _wait_for_shutdown(shutdown_event, interval):
    if not shutdown_event:
        await asyncio.sleep(interval)
    elif not shared_state.IS_RESTARTING:
        try:
            await asyncio.wait_for(shutdown_event.wait(), timeout=interval)
            return True
        except asyncio.TimeoutError:
            pass
    return False


@routes.get("/api/events")
async def handle_sse_stream(request: web.Request) -> web.StreamResponse:
    if not _is_sse_request(request):
        return _build_plain_api_notice(request.path)

    user = get_current_user(request)
    if not user:
        return web.Response(status=401)

    current_token = request.cookies.get(COOKIE_NAME)
    response = web.StreamResponse(status=200, reason="OK")
    response.headers["Content-Type"] = "text/event-stream"
    response.headers["Cache-Control"] = "no-cache"
    response.headers["Connection"] = "keep-alive"
    response.headers["X-Accel-Buffering"] = "no"
    response.enable_compression(False)
    if not await _prepare_sse(response, request):
        return response

    shutdown_event = request.app.get("shutdown_event")
    user_id = int(user["id"])

    import psutil

    try:
        while True:
            if await _sse_should_stop(request, response, current_token):
                break

            await _stream_agent_snapshot(response, psutil)

            all_nodes = await nodes_db.get_all_nodes()
            nodes_data: list[dict[str, Any]] = []
            now = time.time()
            for token, node in all_nodes.items():
                last_seen = node.get("last_seen", 0)
                is_restarting = node.get("is_restarting", False)
                status = (
                    "restarting"
                    if is_restarting
                    else "online"
                    if now - last_seen < current_config.NODE_OFFLINE_TIMEOUT
                    else "offline"
                )
                stats = node.get("stats", {})
                nodes_data.append(
                    {
                        "id": node["id"],
                        "name": node.get("name", "Unknown"),
                        "ip": encrypt_for_web(node.get("ip", "Unknown")),
                        "ipv4": encrypt_for_web(node_ip_addresses(node)["ipv4"]),
                        "ipv6": encrypt_for_web(node_ip_addresses(node)["ipv6"]),
                        "status": status,
                        "cpu": stats.get("cpu", 0),
                        "ram": stats.get("ram", 0),
                        "disk": stats.get("disk", 0),
                        "ping": encrypt_for_web(stats.get("ping", "")),
                        **nodes_db.node_network_summary(stats),
                    }
                )
            await _write_sse(response, "nodes_list", {"nodes": nodes_data})

            await _write_sse(
                response,
                "notifications",
                get_user_notifications(user_id, get_user_lang(user_id), DEFAULT_LANGUAGE),
            )

            if await _wait_for_shutdown(shutdown_event, 3.0):
                break
    except asyncio.CancelledError:
        pass
    except Exception as exc:
        if "closing transport" not in str(exc) and "'NoneType' object" not in str(exc):
            logging.error("SSE stream error: %s", exc)

    return response


async def _spawn_journalctl(
    unit_name: str | None,
    range_flag: str,
    range_value: str,
):
    host_journalctl: str | None = None
    if DEPLOY_MODE == "docker" and current_config.INSTALL_MODE == "root":
        if os.path.exists("/host/usr/bin/journalctl"):
            host_journalctl = "/usr/bin/journalctl"
        elif os.path.exists("/host/bin/journalctl"):
            host_journalctl = "/bin/journalctl"
    if host_journalctl and unit_name:
        return await asyncio.create_subprocess_exec(
            "chroot",
            "/host",
            host_journalctl,
            "--no-pager",
            "--show-cursor",
            "-u",
            unit_name,
            range_flag,
            range_value,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    if host_journalctl:
        return await asyncio.create_subprocess_exec(
            "chroot",
            "/host",
            host_journalctl,
            "--no-pager",
            "--show-cursor",
            range_flag,
            range_value,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    if unit_name:
        return await asyncio.create_subprocess_exec(
            "journalctl",
            "--no-pager",
            "--show-cursor",
            "-u",
            unit_name,
            range_flag,
            range_value,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    return await asyncio.create_subprocess_exec(
        "journalctl",
        "--no-pager",
        "--show-cursor",
        range_flag,
        range_value,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )


async def _fetch_sys_logs(
    cursor: str | None = None,
    lines: int | None = None,
    unit: str | None = None,
) -> tuple[list[str], str | None]:
    unit_name = f"{unit}.service" if unit else None
    if cursor:
        range_flag, range_value = "--after-cursor", cursor
    elif lines:
        range_flag, range_value = "-n", str(lines)
    else:
        range_flag, range_value = "-n", "300"

    try:
        proc = await _spawn_journalctl(unit_name, range_flag, range_value)
        stdout, stderr = await proc.communicate()
        if proc.returncode != 0:
            logging.error("Journalctl error: %s", stderr.decode("utf-8", errors="ignore"))
            return (["Error: Failed to fetch system logs"], cursor)

        raw_output = stdout.decode("utf-8", errors="ignore").strip().split("\n")
        log_lines: list[str] = []
        new_cursor = cursor
        for line in raw_output:
            if line.startswith("__CURSOR="):
                new_cursor = line.split("=", 1)[1]
            elif line.strip().startswith("-- cursor:"):
                continue
            elif line:
                log_lines.append(line)
        return (log_lines, new_cursor)
    except Exception as exc:
        logging.error("Exception in _fetch_sys_logs: %s", exc)
        return (["Error: Failed to execute log retrieval"], cursor)


def _bot_log_history(bot_log_path) -> tuple[list[str], int]:
    with open(bot_log_path, "r", encoding="utf-8", errors="ignore") as handle:
        lines = list(deque(handle, 300))
        handle.seek(0, 2)
        return (lines, handle.tell())


def _bot_log_updates(bot_log_path, cursor: int) -> tuple[list[str], int]:
    new_data: list[str] = []
    new_cursor = cursor
    try:
        current_size = os.path.getsize(bot_log_path)
        if current_size < cursor:
            cursor = 0
        if current_size > cursor:
            with open(bot_log_path, "r", encoding="utf-8", errors="ignore") as handle:
                handle.seek(cursor)
                new_data = handle.readlines()
                new_cursor = handle.tell()
    except Exception as exc:
        logging.debug(f"Failed to read bot log updates: {exc}")
    return (new_data, new_cursor)


class _DockerLogReader:
    def __init__(self, container):
        self.container = container
        self.since = 0
        self.seen = set()
        self.order = deque()

    def read(self, *, tail: int | None = None, since: int | None = None) -> list[str]:
        kwargs: dict[str, Any] = {"timestamps": True, "stdout": True, "stderr": True}
        if tail is not None:
            kwargs["tail"] = tail
        if since is not None:
            kwargs["since"] = since
        output = self.container.logs(**kwargs)
        if isinstance(output, bytes):
            output = output.decode("utf-8", errors="replace")
        return [line for line in output.splitlines() if line]

    def new_lines(self, lines: list[str]) -> list[str]:
        previously_seen = set(self.seen)
        new_lines: list[str] = []
        for line in lines:
            if line not in previously_seen:
                new_lines.append(line)
                if line not in self.seen:
                    self.seen.add(line)
                    self.order.append(line)
                    if len(self.order) > 1000:
                        self.seen.discard(self.order.popleft())
            timestamp_text = line.split(" ", 1)[0].replace("Z", "+00:00")
            try:
                timestamp = datetime.fromisoformat(timestamp_text).timestamp()
                self.since = max(self.since, int(timestamp))
            except ValueError:
                pass
        return new_lines

    async def poll(self, history=False):
        try:
            opts = {"tail": 300} if history else {"since": max(0, self.since - 1)}
            return self.new_lines(await asyncio.to_thread(self.read, **opts))
        except Exception as exc:
            logging.error("Error reading Docker service logs: %s", exc)
            if history:
                return ["Error: Docker service logs are unavailable"]
            return ["Error: Connection to Docker service logs lost"]


class _JournalLogReader:
    def __init__(self, unit):
        self.unit = unit
        self.cursor = None
        self.last_hash = None

    async def poll(self, history=False):
        try:
            count = 300 if history else 10
            lines, self.cursor = await _fetch_sys_logs(cursor=self.cursor, lines=count, unit=self.unit)
        except Exception as exc:
            logging.error("Error fetching system logs: %s", exc)
            if history:
                return ["Error: System logs temporarily unavailable"]
            return ["Error: Connection to system logs lost"]
        if not history and not self.cursor and lines and "Error:" not in lines[0]:
            current_hash = hash(tuple(lines))
            if current_hash == self.last_hash:
                return []
            self.last_hash = current_hash
        return lines or []


class _BotLogReader:
    def __init__(self):
        self.path = os.path.join(BASE_DIR, "logs", "bot", "bot.log")
        self.position = 0

    async def poll(self, history=False):
        if not os.path.exists(self.path):
            return []
        if history:
            try:
                lines, self.position = await asyncio.to_thread(_bot_log_history, self.path)
            except Exception as exc:
                logging.error("Error reading bot history: %s", exc)
                return []
        else:
            lines, self.position = await asyncio.to_thread(_bot_log_updates, self.path, self.position)
        return [line.rstrip() for line in lines]


async def _stream_log_updates(request, response, reader):
    shutdown_event = request.app.get("shutdown_event")
    current_token = request.cookies.get(COOKIE_NAME)
    try:
        history = await reader.poll(history=True)
        await _write_sse(response, "logs", {"logs": history})
        await response.drain()
        last_activity = time.time()
        while not await _sse_should_stop(request, response, current_token):
            lines = await reader.poll()
            if lines:
                await _write_sse(response, "logs", {"logs": lines})
                await response.drain()
                last_activity = time.time()
            elif time.time() - last_activity > KEEPALIVE_INTERVAL:
                await response.write(b": keepalive\n\n")
                await response.drain()
                last_activity = time.time()
            if await _wait_for_shutdown(shutdown_event, 1.0):
                break
    except (asyncio.CancelledError, ConnectionError):
        pass
    except Exception as exc:
        if "closing transport" not in str(exc) and "'NoneType' object" not in str(exc):
            logging.error("SSE logs error: %s", exc)
            try:
                await _write_sse(response, "error", {"error": "Internal Server Error"})
            except Exception as write_exc:
                logging.debug("Failed to write SSE logs error event: %s", write_exc)


async def _open_log_reader(log_type, service_name, service_type):
    docker_client = None
    docker_container = None
    if log_type == "service":
        if not service_name or len(service_name) > 256 or service_type not in {"systemd", "docker"}:
            return None, web.Response(status=400, text="Invalid service")
        try:
            from modules.services import get_all_available_services

            available_services = await asyncio.to_thread(get_all_available_services)
        except Exception:
            logging.exception("Failed to load services for log stream")
            return None, web.Response(status=500)
        if not any(
            service.get("type") == service_type and service.get("name") == service_name
            for service in available_services
        ):
            return None, web.Response(status=404, text="Service not found")
        if service_type == "docker":
            try:
                import docker

                docker_client = docker.from_env()
                docker_container = await asyncio.to_thread(
                    docker_client.containers.get,
                    service_name,
                )
            except Exception:
                logging.exception("Failed to connect to Docker service log stream")
                if docker_client:
                    docker_client.close()
                return None, web.Response(status=503, text="Docker logs unavailable")
    elif log_type not in {"bot", "sys"}:
        return None, web.Response(status=400, text="Invalid log type")
    if log_type == "bot":
        return None, _BotLogReader()
    if docker_container is not None:
        return docker_client, _DockerLogReader(docker_container)
    return None, _JournalLogReader(service_name if log_type == "service" else None)


@routes.get("/api/events/logs")
async def handle_sse_logs(request: web.Request) -> web.StreamResponse:
    if not _is_sse_request(request):
        return _build_plain_api_notice(request.path)

    user = get_current_user(request)
    if not user or not _is_admin(user):
        return web.Response(status=403)

    log_type = request.query.get("type", "bot")
    service_name = request.query.get("service", "").strip()
    service_type = request.query.get("service_type", "systemd").strip()
    docker_client, reader = await _open_log_reader(log_type, service_name, service_type)
    if isinstance(reader, web.Response):
        return reader

    response = web.StreamResponse(status=200, reason="OK")
    response.headers["Content-Type"] = "text/event-stream"
    response.headers["Cache-Control"] = "no-cache"
    response.headers["Connection"] = "keep-alive"
    response.headers["X-Accel-Buffering"] = "no"
    response.enable_compression(False)
    try:
        if await _prepare_sse(response, request):
            await _stream_log_updates(request, response, reader)
    finally:
        if docker_client:
            await asyncio.to_thread(docker_client.close)
    return response


async def _resolve_sse_node_request(
    request: web.Request,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, web.StreamResponse | None]:
    if not _is_sse_request(request):
        return None, None, _build_plain_api_notice(request.path)

    user = get_current_user(request)
    if not user:
        return None, None, web.Response(status=401)

    try:
        node_id = int(request.query.get("node_id", "0"))
    except ValueError:
        node_id = 0
    if node_id <= 0:
        return None, None, web.Response(status=400)
    node = await nodes_db.get_node_by_id(node_id)
    if not node:
        return None, None, web.Response(status=404)
    return user, node, None


async def _get_sse_node_or_notify_missing(
    response: web.StreamResponse,
    token: str,
) -> dict[str, Any] | None:
    latest = await nodes_db.get_node_by_token(token)
    if latest:
        return latest
    try:
        await _write_sse(response, "error", {"error": "Node not found"})
    except (ConnectionResetError, BrokenPipeError, ConnectionError):
        pass
    return None


@routes.get("/api/events/node")
async def handle_sse_node_details(request: web.Request) -> web.StreamResponse:
    user, node, err_resp = await _resolve_sse_node_request(request)
    if err_resp is not None or user is None or node is None:
        return err_resp or web.Response(status=400)
    token = node["token"]

    lang = get_user_lang(int(user["id"]))

    async def tick(response: web.StreamResponse) -> bool:
        latest = await _get_sse_node_or_notify_missing(response, token)
        if not latest:
            return False
        last_seen = latest.get("last_seen", 0)
        is_restarting = latest.get("is_restarting", False)
        status = (
            "restarting"
            if is_restarting
            else "online"
            if time.time() - last_seen < current_config.NODE_OFFLINE_TIMEOUT
            else "offline"
        )
        payload = {
            "name": encrypt_for_web(latest.get("name")),
            "ip": encrypt_for_web(latest.get("ip")),
            "ipv4": encrypt_for_web(node_ip_addresses(latest)["ipv4"]),
            "ipv6": encrypt_for_web(node_ip_addresses(latest)["ipv6"]),
            "stats": _encrypt_node_stats_for_web(latest.get("stats")),
            "history": latest.get("history", []),
            "id": latest["id"],
            "last_seen": last_seen,
            "is_restarting": is_restarting,
            "status": status,
            "availability": get_node_uptime_snapshot(latest, lang, current_config.NODE_OFFLINE_TIMEOUT, time.time()),
            "billing_amount": latest.get("billing_amount"),
            "billing_period_months": latest.get("billing_period_months") or 1,
            "currency": latest.get("currency", "$"),
            "provider_name": latest.get("provider_name"),
            "next_payment_date": latest.get("next_payment_date").isoformat()
            if hasattr(latest.get("next_payment_date"), "isoformat")
            else str(latest.get("next_payment_date"))
            if latest.get("next_payment_date")
            else None,
        }
        try:
            await _write_sse(response, "node_details", payload)
            return True
        except (ConnectionResetError, BrokenPipeError, ConnectionError):
            return False

    return await _run_sse_loop(request, lambda: 3.0, tick, error_label="SSE node details error")


@routes.get("/api/events/node/services")
async def handle_sse_node_services(request: web.Request) -> web.StreamResponse:
    _user, node, err_resp = await _resolve_sse_node_request(request)
    if err_resp is not None or node is None:
        return err_resp or web.Response(status=400)
    token = node["token"]

    async def tick(response: web.StreamResponse) -> bool:
        latest = await _get_sse_node_or_notify_missing(response, token)
        if not latest:
            return False

        try:
            payload = {"services": _encrypt_node_services_for_web(latest.get("services", []))}
            await _write_sse(response, "node_services", payload)
            return True
        except (ConnectionResetError, BrokenPipeError, ConnectionError):
            return False
        except Exception as exc:
            logging.error("SSE node services fetch error: %s", exc)
            return True

    return await _run_sse_loop(request, lambda: 3.0, tick, error_label="SSE node services error")


@routes.get("/api/events/services")
async def handle_sse_services(request: web.Request) -> web.StreamResponse:
    """SSE endpoint for services status updates."""
    if not _is_sse_request(request):
        return _build_plain_api_notice(request.path)

    user = get_current_user(request)
    if not user:
        return web.Response(status=401)

    async def tick(response: web.StreamResponse) -> bool:
        try:
            from modules.services import get_all_services_status
            services = await asyncio.to_thread(get_all_services_status)
            encrypted_services = [
                {
                    "name": encrypt_for_web(svc.get("name", "")),
                    "type": encrypt_for_web(svc.get("type", "")),
                    "status": encrypt_for_web(svc.get("status", "")),
                }
                for svc in services
            ]
            await _write_sse(response, "services", {"services": encrypted_services})
            return True
        except (ConnectionResetError, BrokenPipeError, ConnectionError):
            return False
        except Exception as exc:
            logging.error("SSE services fetch error: %s", exc)
            return True

    return await _run_sse_loop(
        request,
        lambda: getattr(current_config, "SERVICES_INTERVAL", 5),
        tick,
        error_label="SSE services error",
    )


async def _forward_ws_stream(stream: Any, ws_client: web.WebSocketResponse) -> None:
    try:
        while True:
            data = await stream.read(4096)
            if not data:
                break
            if isinstance(data, bytes):
                await ws_client.send_str(data.decode("utf-8", errors="ignore"))
            else:
                await ws_client.send_str(str(data))
    except Exception as exc:
        logging.debug("WebSocket stream forwarding ended: %s", exc)


@routes.get("/api/terminal/creds")
async def handle_get_terminal_creds(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user or not _is_admin(user):
        return web.json_response({"status": "error", "error": "Admin required"}, status=403)

    ip = str(request.query.get("ip", "")).strip()
    if not ip or ip in {"Loading...", "Unknown", "-", "None"}:
        return web.json_response({"status": "ok", "saved": False})

    try:
        creds = await current_config.get_bot_config("terminal_creds", {})
        uid_str = str(user["id"])
        if isinstance(creds, dict) and uid_str in creds and ip in creds[uid_str]:
            saved = creds[uid_str][ip]
            return web.json_response(
                {
                    "status": "ok",
                    "saved": True,
                    "type": str(saved.get("type", "password")),
                    "user": str(saved.get("user", "root")),
                    "port": int(saved.get("port", 22)),
                    "has_key": bool(saved.get("private_key")),
                    "has_passphrase": bool(saved.get("passphrase")),
                    "has_password": bool(saved.get("password")),
                }
            )
        return web.json_response({"status": "ok", "saved": False})
    except Exception as exc:
        logging.error("Terminal creds load failed: %s", exc)
        return web.json_response({"status": "error", "error": "Internal Server Error"}, status=500)


@routes.post("/api/terminal/creds")
async def handle_save_terminal_creds(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user or not _is_admin(user):
        return web.json_response({"status": "error", "error": "Admin required"}, status=403)

    try:
        data = await request.json()
        ip = str(data.get("ip", "")).strip()
        if not ip or ip in {"Loading...", "Unknown", "-", "None"}:
            return web.json_response({"status": "error", "error": "Missing IP"}, status=400)

        creds = await current_config.get_bot_config("terminal_creds", {})
        if not isinstance(creds, dict):
            creds = {}

        uid_str = str(user["id"])
        if uid_str not in creds or not isinstance(creds.get(uid_str), dict):
            creds[uid_str] = {}

        # If remember is explicitly False, securely remove saved credentials for this IP
        if data.get("remember") is False:
            if ip in creds[uid_str]:
                del creds[uid_str][ip]
                await current_config.set_bot_config("terminal_creds", creds)
            return web.json_response({"status": "ok", "deleted": True})

        existing = creds[uid_str].get(ip, {})
        auth_type = str(data.get("type", "password"))

        # Securely encrypt password with Fernet (DATA_ENCRYPTION_KEY)
        raw_password = str(data.get("password", ""))
        if raw_password and raw_password != _SAVED_AUTH_PH:
            enc_password = encrypt_data(raw_password)
        else:
            enc_password = existing.get("password", "") if isinstance(existing, dict) else ""

        # Securely encrypt private key with Fernet (DATA_ENCRYPTION_KEY)
        raw_key = str(data.get("private_key", ""))
        if raw_key and raw_key != _SAVED_KEY_PLACEHOLDER:
            enc_key = encrypt_data(raw_key)
        else:
            enc_key = existing.get("private_key", "") if isinstance(existing, dict) else ""

        # Securely encrypt passphrase with Fernet (DATA_ENCRYPTION_KEY)
        raw_passphrase = str(data.get("passphrase", ""))
        if raw_passphrase and raw_passphrase != _SAVED_PASSPHRASE_PLACEHOLDER:  # nosec B105
            enc_passphrase = encrypt_data(raw_passphrase)
        elif not raw_passphrase:
            enc_passphrase = str()  # nosec B105
        else:
            enc_passphrase = existing.get("passphrase", "") if isinstance(existing, dict) else ""

        creds[uid_str][ip] = {
            "type": auth_type,
            "user": str(data.get("user", "root")),
            "port": int(data.get("port", 22)),
            "password": enc_password,
            "private_key": enc_key,
            "passphrase": enc_passphrase,
        }
        await current_config.set_bot_config("terminal_creds", creds)
        return web.json_response({"status": "ok"})
    except Exception as exc:
        logging.error("Terminal creds save failed: %s", exc)
        return web.json_response({"status": "error", "error": "Internal Server Error"}, status=500)


@routes.get("/api/terminal/stats")
async def handle_terminal_stats(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user or not _is_admin(user):
        return web.json_response({"error": "Admin required"}, status=403)

    ip = str(request.query.get("ip", "")).strip()
    if not ip or ip in {"Loading...", "Unknown", "-", "None"}:
        return web.json_response({"error": "Missing IP"}, status=400)

    try:
        safe_agent_ip = _safe_agent_ip()
        if _is_local_terminal_stats_target(ip, safe_agent_ip):
            import psutil

            cpu = psutil.cpu_percent(interval=0.1)
            mem = psutil.virtual_memory()
            disk = psutil.disk_usage(get_host_path("/"))
            uptime = int(time.time() - psutil.boot_time())
            ram_used = mem.total - mem.available
            ram_pct = round(ram_used / mem.total * 100, 1) if mem.total > 0 else 0
            ping_raw = _safe_agent_ping()
            try:
                ping_value = float(str(ping_raw).replace("ms", "").strip())
            except Exception:
                ping_value = 0.0

            return web.json_response(
                {
                    "cpu": float(cpu),
                    "ram": float(ram_pct),
                    "rom": float(disk.percent),
                    "uptime": uptime,
                    "ping": ping_value,
                }
            )

        all_nodes = await nodes_db.get_all_nodes()
        for node_data in all_nodes.values():
            if str(node_data.get("ip", "")).strip() == ip:
                stats = node_data.get("stats", {}) or {}
                ping_raw = stats.get("ping", 0)
                try:
                    ping_value = float(str(ping_raw).replace("ms", "").strip())
                except Exception:
                    ping_value = 0.0
                return web.json_response(
                    {
                        "cpu": float(stats.get("cpu", 0) or 0),
                        "ram": float(stats.get("ram", 0) or 0),
                        "rom": float(stats.get("disk", 0) or 0),
                        "uptime": int(stats.get("uptime", 0) or 0),
                        "ping": ping_value,
                    }
                )

        return web.json_response({"error": "No stats"}, status=404)
    except Exception as exc:
        logging.error("Terminal stats failed: %s", exc)
        return web.json_response({"error": "Internal Server Error"}, status=500)


def _terminal_origin_error(request):
    origin = request.headers.get("Origin", "")
    if origin:
        try:
            request_origin = urlsplit(origin)
        except ValueError:
            return web.Response(status=403, text="Invalid Origin")

        public_base_url = _get_public_base_url()
        expected_origin = urlsplit(public_base_url) if public_base_url else None

        allowed_netlocs = {request.host.lower()}
        host_hdr = request.headers.get("Host", "").strip()
        if host_hdr:
            allowed_netlocs.add(host_hdr.lower())
        if expected_origin and expected_origin.netloc:
            allowed_netlocs.add(expected_origin.netloc.lower())

        if request_origin.netloc.lower() not in allowed_netlocs:
            logging.warning("Terminal WS origin mismatch: %s not in %s", request_origin.netloc, allowed_netlocs)
            return web.Response(status=403, text="Invalid Origin")
    return None


async def _terminal_parameters(message, user):
    host = str(message.get("host", "")).strip()
    username = str(message.get("user", "")).strip()
    port = int(message.get("port", 22))
    use_saved = bool(message.get("use_saved", False))
    auth_type = str(message.get("auth_type", "password")).strip()
    password = str(message.get("password", ""))
    passphrase = str(message.get("passphrase", "")).strip() or (password if auth_type == "key" else "")
    private_key = str(message.get("private_key", ""))
    cols = int(message.get("cols", 80))
    rows = int(message.get("rows", 24))

    if use_saved and host:
        creds = await current_config.get_bot_config("terminal_creds", {})
        uid_str = str(user["id"])
        if isinstance(creds, dict) and uid_str in creds and host in creds[uid_str]:
            saved_cred = creds[uid_str][host]
            username = username or str(saved_cred.get("user", "root"))
            port = int(saved_cred.get("port", port))
            auth_type = str(saved_cred.get("type", auth_type))
            if auth_type == "password":
                if not password or password == _SAVED_AUTH_PH:
                    password = decrypt_data(str(saved_cred.get("password", "")))
            else:
                if not private_key or private_key == _SAVED_KEY_PLACEHOLDER:
                    private_key = decrypt_data(str(saved_cred.get("private_key", "")))
                if not passphrase or passphrase == _SAVED_PASSPHRASE_PLACEHOLDER:  # nosec B105
                    saved_passphrase = decrypt_data(str(saved_cred.get("passphrase", "")))
                    if saved_passphrase:
                        passphrase = saved_passphrase
    return host, username, port, auth_type, password, passphrase, private_key, cols, rows


async def _configure_terminal_auth(connect_kwargs, auth_type, private_key, passphrase, password, ws_client, lang):
    import asyncssh

    if auth_type == "key" and private_key:
        try:
            key = asyncssh.import_private_key(private_key, passphrase=passphrase if passphrase else None)
            connect_kwargs["client_keys"] = [key]
        except Exception as exc:
            exc_str = str(exc)
            if "bcrypt" in exc_str.lower():
                await ws_client.send_json({
                    "type": "error",
                    "message": _("web_terminal_err_bcrypt_required", lang)
                })
            else:
                is_passphrase_needed = (
                    "passphrase" in exc_str.lower()
                    or "encrypted" in exc_str.lower()
                    or "encryption" in exc_str.lower()
                    or "cipher" in exc_str.lower()
                )
                if is_passphrase_needed:
                    await ws_client.send_json({
                        "type": "error",
                        "code": "passphrase_required",
                        "message": _("web_terminal_err_passphrase_required", lang)
                    })
                else:
                    await ws_client.send_json(
                        {"type": "error", "message": f"{_('web_terminal_err_invalid_key', lang)}: {exc}"}
                    )
            await ws_client.close()
            return False
    else:
        connect_kwargs["password"] = password
    return True


async def _relay_terminal_input(ws_client, process):
    async for ws_msg in ws_client:
        if ws_msg.type == aiohttp.WSMsgType.TEXT:
            try:
                payload = json.loads(ws_msg.data)
            except json.JSONDecodeError as exc:
                logging.debug("Ignoring malformed terminal websocket message: %s", exc)
                continue

            if payload.get("type") == "data":
                process.stdin.write(str(payload.get("data", "")))
            elif payload.get("type") == "resize":
                process.change_terminal_size(int(payload.get("cols", 80)), int(payload.get("rows", 24)))
        elif ws_msg.type in {aiohttp.WSMsgType.ERROR, aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED}:
            break


async def _report_terminal_error(ws_client, exc, lang):
    if not ws_client.closed:
        try:
            exc_str = str(exc)
            if any(k in exc_str.lower() for k in ("passphrase", "encrypted", "cipher", "bad decrypt")):
                await ws_client.send_json({
                    "type": "error",
                    "code": "passphrase_required",
                    "message": _("web_terminal_err_passphrase_required", lang)
                })
            else:
                await ws_client.send_json({"type": "error", "message": str(exc)})
        except Exception as send_exc:
            logging.debug("Failed to send WebSocket error message: %s", send_exc)


def _terminal_ssh_options(host, port, username):
    return {
        "host": host,
        "port": port,
        "username": username,
        "known_hosts": os.path.join(current_config.CONFIG_DIR, "ssh_known_hosts"),
        "config": None,
        "agent_path": None,
        "client_keys": [],
    }


@routes.get("/api/terminal/ws")
async def handle_terminal_ws(request: web.Request) -> web.StreamResponse:
    ws_probe = web.WebSocketResponse()
    ws_ready = ws_probe.can_prepare(request)
    if not ws_ready.ok:
        return _build_websocket_notice(request.path)

    error = _terminal_origin_error(request)
    if error is not None:
        return error

    user = get_current_user(request)
    if not user or not _is_admin(user):
        return web.Response(status=403)

    lang = get_user_lang(int(user["id"]))
    ws_client = web.WebSocketResponse(heartbeat=30.0, autoping=True, autoclose=True)
    await ws_client.prepare(request)

    conn: Any = None
    process: Any = None
    forward_tasks: list[asyncio.Task[Any]] = []

    try:
        try:
            message = await ws_client.receive_json()
        except Exception:
            await ws_client.close()
            return ws_client

        if message.get("type") != "auth":
            await ws_client.close()
            return ws_client

        host, username, port, auth_type, password, passphrase, private_key, cols, rows = await _terminal_parameters(
            message, user
        )

        lang = get_user_lang(int(user["id"]))

        if not host or not username:
            await ws_client.send_json({"type": "error", "message": _("web_terminal_err_missing_host_user", lang)})
            await ws_client.close()
            return ws_client

        if not await _is_allowed_terminal_host(host):
            await ws_client.send_json({"type": "error", "message": _("web_terminal_err_access_denied", lang)})
            await ws_client.close()
            return ws_client

        import asyncssh

        connect_kwargs = _terminal_ssh_options(host, port, username)

        if not await _configure_terminal_auth(
            connect_kwargs, auth_type, private_key, passphrase, password, ws_client, lang
        ):
            return ws_client

        try:
            conn = await asyncssh.connect(**connect_kwargs)
        except (FileNotFoundError, asyncssh.HostKeyNotVerifiable):
            message = ("Проверьте ключ сервера в config/ssh_known_hosts" if lang == "ru"
                       else "Verify the host key in config/ssh_known_hosts")
            await ws_client.send_json({"type": "error", "message": message})
            return ws_client
        process = await conn.create_process(term_type="xterm", term_size=(cols, rows))
        await ws_client.send_json({"type": "connected"})

        forward_tasks = [
            asyncio.create_task(_forward_ws_stream(process.stdout, ws_client)),
            asyncio.create_task(_forward_ws_stream(process.stderr, ws_client)),
        ]

        await _relay_terminal_input(ws_client, process)
    except Exception as exc:
        logging.error("Terminal websocket error: %s", exc)
        await _report_terminal_error(ws_client, exc, lang)
    finally:
        for task in forward_tasks:
            task.cancel()
        if process is not None:
            try:
                process.close()
            except Exception as close_exc:
                logging.debug("Failed to close SSH terminal process: %s", close_exc)
        if conn is not None:
            try:
                conn.close()
            except Exception as close_exc:
                logging.debug("Failed to close SSH terminal connection: %s", close_exc)
        if not ws_client.closed:
            await ws_client.close()

    return ws_client


async def _metrics_frame(network, source, source_kind, range_key, interface, last_t):
    await metrics_history.flush_pending()
    if network:
        # Revisit the previous bucket in case a late sample changed its peak.
        tier = metrics_history.RANGES[range_key][1]
        since = last_t - tier if last_t is not None else None
        series = await metrics_history.query_network_series(source, range_key, interface, since)
    else:
        series = await metrics_history.query_series(source, range_key, last_t)
    points = series["points"]
    data = {"points": points, "interfaces": series["interfaces"]} if network else points
    payload = {
        "source": source_kind,
        "range": series["range"],
        "step": series["step"],
        "span": series["span"],
        "now": series["now"],
        "full": last_t is None,
        # The last bucket is re-sent on the next tick because it may still be filling up.
        "data": encrypt_for_web(json.dumps(data, separators=(",", ":"))),
    }
    if points:
        last_t = int(points[-1]["t"])
    elif last_t is None:
        last_t = series["now"] - series["span"]
    return payload, last_t


async def _resolve_metrics_source(request, source_kind):
    if source_kind == "agent":
        source = metrics_history.AGENT_SOURCE
    elif source_kind == "node":
        try:
            node_id = int(request.query.get("node_id", "0"))
        except ValueError:
            node_id = 0
        if node_id <= 0:
            return web.Response(status=400)
        if not await nodes_db.get_node_by_id(node_id):
            return web.Response(status=404)
        source = metrics_history.node_source(node_id)
    else:
        return web.Response(status=400)
    return source


async def _write_metrics_frame(response, payload):
    try:
        await _write_sse(response, "metrics_history", payload)
    except (ConnectionResetError, BrokenPipeError, ConnectionError):
        return False
    return True


@routes.get("/api/events/metrics")
async def handle_sse_metrics(request: web.Request) -> web.StreamResponse:
    """Send independent snapshots and updates for up to two agent resource periods."""
    if not _is_sse_request(request):
        return _build_plain_api_notice(request.path)

    user = get_current_user(request)
    if not user:
        return web.Response(status=401)

    range_key = request.query.get("range", metrics_history.DEFAULT_RANGE)
    if range_key not in metrics_history.RANGES:
        return web.Response(status=400)

    network = request.query.get("metric") == "network"
    extra_range = request.query.get("extra_range")
    if extra_range is not None and (
        network or request.query.get("source", "agent") != "agent"
        or extra_range not in metrics_history.RANGES
    ):
        return web.Response(status=400)
    interface = request.query.get("interface", "")
    if network and (len(interface) > 128 or "\0" in interface):
        return web.Response(status=400)

    source_kind = request.query.get("source", "agent")
    source = await _resolve_metrics_source(request, source_kind)
    if isinstance(source, web.Response):
        return source

    current_token = request.cookies.get(COOKIE_NAME)
    response, prepared = await _open_sse_stream(request)
    if not prepared:
        return response

    shutdown_event = request.app.get("shutdown_event")
    periods = [range_key]
    if extra_range and extra_range != range_key:
        periods.append(extra_range)
    last_t: dict[str, int | None] = dict.fromkeys(periods)
    due = dict.fromkeys(periods, 0.0)
    try:
        while True:
            if await _sse_should_stop(request, response, current_token):
                break

            for period in periods:
                if time.monotonic() < due[period]:
                    continue
                payload, last_t[period] = await _metrics_frame(
                    network, source, source_kind, period, interface, last_t[period]
                )
                if not await _write_metrics_frame(response, payload):
                    return response
                due[period] = time.monotonic() + metrics_history.STREAM_INTERVALS.get(period, 10)

            if await _wait_for_shutdown(shutdown_event, max(0.0, min(due.values()) - time.monotonic())):
                break
    except asyncio.CancelledError:
        pass
    except Exception as exc:
        if "closing transport" not in str(exc) and "'NoneType' object" not in str(exc):
            logging.error("SSE metrics error: %s", exc)

    return response


__all__ = [
    "handle_sse_logs",
    "handle_sse_metrics",
    "handle_sse_node_details",
    "handle_sse_node_services",
    "handle_sse_services",
    "handle_sse_stream",
    "handle_terminal_ws",
    "routes",
]
