"""
REST API controllers for node management.
Handles WebUI requests related to metrics, logs, and remote server configuration.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import shlex
import time
from typing import Any, Final

from aiogram.exceptions import TelegramRetryAfter
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiohttp import web

from modules.services import (
    add_managed_service,
    get_all_available_services,
    get_all_services_status,
    get_service_info,
    perform_service_action,
    remove_managed_service,
)

from .. import config as current_config
from .. import node_updates, nodes_db, operations, shared_state
from ..config import (
    ADMIN_USER_ID,
    DEFAULT_LANGUAGE,
    NODE_OFFLINE_TIMEOUT,
)
from ..i18n import STRINGS, get_user_lang
from ..i18n import get_text as _
from ..network_addresses import get_preferred_reverse_ptr, node_ip_addresses
from ..messaging import send_alert
from ..rbac import get_role_level as get_user_role_level
from ..rbac import is_admin as _is_admin
from ..utils import (
    decrypt_for_web,
    decrypt_request_payload,
    encrypt_for_web,
    encrypted_json_response,
    escape_html,
    format_traffic,
    format_uptime,
    get_country_flag,
    get_node_uptime_snapshot,
    get_server_timezone_label,
)
from .auth import COOKIE_NAME, SERVER_SESSIONS, _get_public_base_url, get_current_user
from .sse import prepare_event_stream

routes = web.RouteTableDef()

ALLOWED_NODE_COMMANDS: Final[set[str]] = {
    "selftest",
    "uptime",
    "traffic",
    "top",
    "speedtest",
    "update",
    "reboot",
    "services_list",
}
ALLOWED_SERVICE_ACTIONS: Final[set[str]] = {"start", "stop", "restart"}
SSE_ACCEPT_HEADER: Final[str] = "text/event-stream"
NODES_MONITOR_STREAM_INTERVAL: Final[float] = 10.0


def _mask_ip(ip: str) -> str:
    if not isinstance(ip, str) or len(ip) < 4:
        return "***"
    return ip[:4] + "*" * max(0, len(ip) - 4)


def _is_sse_request(request: web.Request) -> bool:
    accept_header = request.headers.get("Accept", "")
    return SSE_ACCEPT_HEADER in accept_header.lower()


def _build_plain_api_notice(path: str) -> web.Response:
    message = (
        f"Это обычный HTTP/HTTPS-запрос.\n"
        f"Маршрут {path} является внутренним SSE-endpoint и не предназначен для прямого открытия в браузере.\n"
        f"Используйте WebUI или специализированный клиент ({SSE_ACCEPT_HEADER})."
    )
    return web.Response(text=message, content_type="text/plain", status=406)


async def _write_sse(response: web.StreamResponse, event: str, data: Any) -> None:
    payload = json.dumps(data)
    await response.write(f"event: {event}\ndata: {payload}\n\n".encode())


def _session_expired(current_token: str | None) -> bool:
    return bool(current_token and current_token not in SERVER_SESSIONS)


def _get_alert_reporter_hash(all_nodes: dict[str, dict[str, Any]], *, now: float) -> str:
    online_tokens: list[str] = []
    fallback_tokens: list[str] = []

    for token, node in all_nodes.items():
        fallback_tokens.append(token)
        last_seen = float(node.get("last_seen", 0) or 0)
        if now - last_seen < NODE_OFFLINE_TIMEOUT:
            online_tokens.append(token)

    selected_tokens = sorted(online_tokens or fallback_tokens)
    if not selected_tokens:
        return ""

    return hashlib.sha256(selected_tokens[0].encode()).hexdigest()


def _build_nodes_monitor_payload(
    all_nodes: dict[str, dict[str, Any]], *, now: float, lang: str
) -> dict[str, list[dict[str, Any]]]:
    nodes_data: list[dict[str, Any]] = []

    for token, node in all_nodes.items():
        last_seen = node.get("last_seen", 0)
        is_restarting = node.get("is_restarting", False)
        status = "restarting" if is_restarting else "online" if now - last_seen < NODE_OFFLINE_TIMEOUT else "offline"
        stats = node.get("stats", {})
        ping = stats.get("ping")
        availability = get_node_uptime_snapshot(node, lang, NODE_OFFLINE_TIMEOUT, now)

        nodes_data.append(
            {
                "id": node["id"],
                "name": encrypt_for_web(node.get("name", "Unknown")),
                "ip": encrypt_for_web(node.get("ip", "Unknown")),
                "ipv4": encrypt_for_web(node_ip_addresses(node)["ipv4"]),
                "ipv6": encrypt_for_web(node_ip_addresses(node)["ipv6"]),
                "status": status,
                "cpu": stats.get("cpu", 0),
                "ram": stats.get("ram", 0),
                "disk": stats.get("disk", 0),
                "uptime": stats.get("uptime", 0),
                "ping": encrypt_for_web(ping) if ping is not None else "",
                **nodes_db.node_network_summary(stats),
                "last_seen": last_seen,
                "availability": availability,
            }
        )

    return {"nodes": nodes_data}


def _resolve_result_params(params, lang):
    resolved_params: dict[str, Any] = {}
    for param_key, param_value in params.items():
        if isinstance(param_value, dict) and "key" in param_value:
            resolved_params[param_key] = _(param_value["key"], lang, **param_value.get("params", {}))
        elif isinstance(param_value, dict) and "format" in param_value:
            fmt = param_value["format"]
            val = param_value.get("value", 0)
            if fmt == "traffic":
                resolved_params[param_key] = format_traffic(val, lang)
            elif fmt == "uptime":
                resolved_params[param_key] = format_uptime(val, lang)
            else:
                resolved_params[param_key] = str(val)
        else:
            resolved_params[param_key] = param_value
    return resolved_params


async def _format_node_result(text, cmd, lang):
    final_text = text
    if isinstance(text, dict) and text.get("type") == "i18n":
        try:
            key = text.get("key")
            params = text.get("params", {})
            resolved_params = _resolve_result_params(params, lang)
            final_text = _(key, lang, **resolved_params)
            if cmd == "selftest" and key == "node_selftest_results_body":
                ptr = await get_preferred_reverse_ptr(params.get("ipv4", ""), params.get("ipv6", ""))
                if ptr:
                    final_text += "\n" + _("selftest_reverse_ptr", lang, ptr=escape_html(ptr))
        except Exception as exc:
            logging.error("Error processing i18n node result: %s", exc)
            final_text = str(text)
    elif isinstance(text, dict):
        final_text = str(text)
    return final_text


async def _send_node_response(bot, user_id, lang, node_name, final_text):
    max_retries = 3
    for attempt in range(max_retries):
        try:
            await bot.send_message(
                chat_id=user_id,
                text=_("node_response_template", lang, name=node_name, text=final_text),
                parse_mode="HTML",
            )
            break
        except TelegramRetryAfter as e:
            # If we hit the rate limit, wait for the requested duration and retry
            await asyncio.sleep(e.retry_after)
        except Exception as exc:
            logging.error("Background send error: %s", exc)
            break


async def _update_traffic_message(bot, user_id, token, traffic_session, final_text):
    monitors = getattr(shared_state, "NODE_TRAFFIC_MONITORS", {})
    if user_id not in monitors:
        return True
    monitor = monitors[user_id]
    if traffic_session is not None and monitor.get("session_id") != traffic_session:
        return True
    if monitor.get("token") == token:
        msg_id = monitor.get("message_id")
        stop_kb = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="⏹ Stop", callback_data=f"node_stop_traffic_{token}")]]
        )
        try:
            await bot.edit_message_text(
                text=final_text,
                chat_id=user_id,
                message_id=msg_id,
                reply_markup=stop_kb,
                parse_mode="HTML",
            )
        except Exception as exc:
            logging.debug(
                "Could not update final traffic-monitor message for user %s: %s",
                user_id,
                exc,
            )
        return True
    return False


async def process_node_result_background(
    bot: Any,
    user_id: int | None,
    cmd: str,
    text: Any,
    token: str,
    node_name: str,
    traffic_session: str | None = None,
) -> None:
    if not user_id:
        return

    if isinstance(text, dict) and text.get("type") == "services_list":
        services = text.get("services", [])
        if services:
            await nodes_db.update_node_extra(token, "services", services)
        return

    # Retrieve user language once to avoid redundant database calls
    lang = get_user_lang(user_id)

    final_text = await _format_node_result(text, cmd, lang)

    if not final_text:
        return

    try:
        if cmd == "traffic":
            if await _update_traffic_message(bot, user_id, token, traffic_session, final_text):
                return

        if cmd == "speedtest":
            key = f"{token}_{user_id}"
            active_test = getattr(shared_state, "ACTIVE_NODE_SPEEDTESTS", {}).get(key)
            if active_test:
                try:
                    await bot.edit_message_text(
                        text=_("node_response_template", lang, name=node_name, text=final_text),
                        chat_id=active_test["chat_id"],
                        message_id=active_test["message_id"],
                        parse_mode="HTML"
                    )
                    getattr(shared_state, "ACTIVE_NODE_SPEEDTESTS", {}).pop(key, None)
                    return
                except Exception:
                    getattr(shared_state, "ACTIVE_NODE_SPEEDTESTS", {}).pop(key, None)
                    # Fallback to sending new message

        await _send_node_response(bot, user_id, lang, node_name, final_text)

    except Exception as exc:
        logging.error("Background send error: %s", exc)


async def _require_user(request: web.Request) -> dict[str, Any] | None:
    user = get_current_user(request)
    if not user:
        return None
    return user


@routes.get("/api/heartbeat")
async def handle_heartbeat_probe(request: web.Request) -> web.StreamResponse:
    return web.json_response({"status": "ok"})


@routes.get("/api/agent/https")
async def handle_agent_https_discovery(request: web.Request) -> web.StreamResponse:
    public_url = str(getattr(current_config, "WEB_PUBLIC_URL", "") or "")
    if not public_url.startswith("https://"):
        return web.json_response({"error": "HTTPS endpoint is not configured"}, status=503)
    return web.json_response({"agent_base_url": public_url})


@routes.get("/api/node/bootstrap")
async def handle_node_bootstrap(request: web.Request) -> web.StreamResponse:
    token = (request.headers.get("X-Node-Token") or "").strip()
    if not token:
        return web.json_response({"error": "Token missing"}, status=401)

    node = await nodes_db.get_node_by_token(token)
    if not node:
        return web.json_response({"error": "Auth fail"}, status=401)

    return web.json_response(
        {
            "status": "ok",
            "node_name": node.get("name", ""),
            "agent_base_url": current_config.WEB_PUBLIC_URL,
        }
    )


async def _notify_node_logins(data, bot, node, token):
    ssh_logins = data.get("ssh_logins", [])
    if ssh_logins and bot:
        server_tz = get_server_timezone_label()
        server_time = time.strftime("%H:%M")
        now = time.time()
        recent_ssh_logins = getattr(shared_state, "RECENT_SSH_LOGINS", {})
        for cache_key, cached_at in list(recent_ssh_logins.items()):
            if now - float(cached_at) > 600:
                recent_ssh_logins.pop(cache_key, None)
        if len(recent_ssh_logins) >= 1_000:
            oldest = sorted(recent_ssh_logins, key=recent_ssh_logins.get)[:250]
            for cache_key in oldest:
                recent_ssh_logins.pop(cache_key, None)

        for login in ssh_logins:
            user_ssh = login.get("user", "unknown")
            ip = login.get("ip", "unknown")
            method_raw = login.get("method", "unknown")
            node_time_str = login.get("node_time_str", "??:??")
            tz_label = login.get("tz_label", "")
            cache_key = f"{token}_{ip}"
            last_alert_time = recent_ssh_logins.get(cache_key, 0)
            if now - last_alert_time <= 10:
                continue

            recent_ssh_logins[cache_key] = now
            method_key = "auth_method_unknown"
            if "publickey" in str(method_raw).lower():
                method_key = "auth_method_key"
            elif "password" in str(method_raw).lower():
                method_key = "auth_method_password"

            flag = await get_country_flag(ip)
            await send_alert(
                bot,
                lambda lang: _(
                    "alert_ssh_login_node",
                    lang,
                    node_name=node.get("name", "Node"),
                    user=user_ssh,
                    method=_(method_key, lang),
                    ip_flag=flag,
                    ip=ip,
                    node_time=node_time_str,
                    node_tz=tz_label,
                    server_time=server_time,
                    server_tz=server_tz,
                ),
                "node_logins",
                node_token=token,
                web_data={
                    "node_id": node.get("id"),
                    "name": node.get("name", "Node"), "user": user_ssh,
                    "ip": ip, "flag": flag, "method_key": method_key,
                    "node_time": f"{node_time_str} {tz_label}",
                    "server_time": f"{server_time} {server_tz}",
                },
            )


async def _record_node_heartbeat(request, data, bot, token, node):
    stats = data.get("stats", {})
    client_report = node_updates.normalize_report(data.get("client_update"))
    stats["client_update"] = client_report
    if client_report.get("version"):
        stats["client_version"] = client_report["version"]
    results = data.get("results", [])
    if isinstance(data.get("agent_https"), bool):
        await nodes_db.update_node_extra(token, "agent_https", data["agent_https"])
    if bot and results:
        for result in results:
            asyncio.create_task(
                process_node_result_background(
                    bot,
                    result.get("user_id"),
                    result.get("command", ""),
                    result.get("result"),
                    token,
                    node.get("name", "Node"),
                )
            )

    if node.get("is_restarting"):
        await nodes_db.update_node_extra(token, "is_restarting", False)

    peer_ip = "127.0.0.1"
    if request.transport is not None:
        peer = request.transport.get_extra_info("peername")
        if isinstance(peer, tuple) and peer:
            peer_ip = str(peer[0])

    ip = str(stats.get("external_ip") or peer_ip)
    await nodes_db.update_node_heartbeat(token, ip, stats)

    services = data.get("services", [])
    if services:
        await nodes_db.update_node_extra(token, "services", services)
    return stats, client_report


@routes.post("/api/heartbeat")
async def handle_heartbeat(request: web.Request) -> web.StreamResponse:
    signature = request.headers.get("X-Signature")
    if not signature:
        return web.json_response({"error": "Signature missing"}, status=401)

    try:
        body_bytes = await request.read()
        data = json.loads(body_bytes)
    except Exception:
        return web.json_response({"error": "Invalid JSON"}, status=400)

    token = request.headers.get("X-Node-Token") or data.get("token")
    if not token:
        return web.json_response({"error": "Token missing"}, status=401)

    expected_signature = hmac.new(token.encode(), body_bytes, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_signature, signature):
        safe_ip = str(request.remote or "unknown").replace("\n", "").replace("\r", "")
        logging.warning("Invalid signature from %s", _mask_ip(safe_ip))
        return web.json_response({"error": "Invalid signature"}, status=403)

    node = await nodes_db.get_node_by_token(token)
    if not node:
        return web.json_response({"error": "Auth fail"}, status=401)

    bot = request.app.get("bot")
    await _notify_node_logins(data, bot, node, token)

    stats, client_report = await _record_node_heartbeat(request, data, bot, token, node)

    current_node = await nodes_db.get_node_by_token(token)
    reliable = data.get("operations_protocol") == 1
    reports = data.get("operations", [])
    if not isinstance(reports, list):
        reports = []
    tasks_to_send, operation_results, operations_ack = await operations.exchange(
        node["id"], reports, reliable=reliable,
        busy=bool(client_report.get("busy") or data.get("operations_paused")),
    )
    if bot:
        for result in operation_results:
            asyncio.create_task(process_node_result_background(
                bot, result["user_id"], result["command"], result["result"], token, node.get("name", "Node"),
                traffic_session=result.get("traffic_session"),
            ))

    client_task = None
    if client_report and not shared_state.IS_RESTARTING:
        client_task, outcome = await node_updates.heartbeat_task(node["id"], client_report)
        if outcome and bot:
            user_id, status = outcome
            asyncio.create_task(process_node_result_background(
                bot, user_id, "client_update",
                {"type": "i18n", "key": f"node_client_update_{status}", "params": {}},
                token, escape_html(node["name"]),
            ))

    all_nodes = await nodes_db.get_all_nodes()
    alert_reporter_hash = _get_alert_reporter_hash(all_nodes, now=time.time())

    alert_lang = get_user_lang(ADMIN_USER_ID)
    if alert_lang not in STRINGS:
        alert_lang = DEFAULT_LANGUAGE

    response_body = json.dumps(
        {
            "status": "ok",
            "tasks": tasks_to_send,
            "operations_ack": operations_ack,
            "client_update": client_task,
            "alert_lang": alert_lang,
            "agent_alert_reporter_hash": alert_reporter_hash,
            "node_name": (current_node or node).get("name", ""),
            "ping_interval": getattr(current_config, "PING_INTERVAL", 30),
            "ping_mode": getattr(current_config, "PING_MODE", "http"),
            "ping_target": getattr(current_config, "PING_TARGET", "google"),
            "agent_base_url": current_config.WEB_PUBLIC_URL,
        },
        sort_keys=True,
    ).encode("utf-8")
    response_signature = hmac.new(token.encode(), response_body, hashlib.sha256).hexdigest()
    return web.Response(
        body=response_body,
        content_type="application/json",
        headers={"X-Signature": response_signature, "Cache-Control": "no-store"},
    )


@routes.get("/api/nodes/list")
async def handle_nodes_list_json(request: web.Request) -> web.StreamResponse:
    user = await _require_user(request)
    if not user:
        return web.Response(status=401)

    lang = get_user_lang(int(user["id"]))

    response = await prepare_event_stream(request)

    all_nodes = await nodes_db.get_all_nodes()
    nodes_data: list[dict[str, Any]] = []
    now = time.time()

    for token, node in all_nodes.items():
        last_seen = node.get("last_seen", 0)
        is_restarting = node.get("is_restarting", False)
        status = "restarting" if is_restarting else "online" if now - last_seen < NODE_OFFLINE_TIMEOUT else "offline"
        stats = node.get("stats", {})
        availability = get_node_uptime_snapshot(node, lang, NODE_OFFLINE_TIMEOUT, now)

        nodes_data.append(
            {
                "id": node["id"],
                "name": encrypt_for_web(node.get("name", "Unknown")),
                "ip": encrypt_for_web(node.get("ip", "Unknown")),
                "ipv4": encrypt_for_web(node_ip_addresses(node)["ipv4"]),
                "ipv6": encrypt_for_web(node_ip_addresses(node)["ipv6"]),
                "status": status,
                "cpu": stats.get("cpu", 0),
                "ram": stats.get("ram", 0),
                "disk": stats.get("disk", 0),
                **nodes_db.node_network_summary(stats),
                "availability": availability,
            }
        )

    try:
        payload = {"nodes": nodes_data}
        json_data = json.dumps(payload)
        event_str = f"event: nodes_list\ndata: {json_data}\n\n"
        await response.write(event_str.encode("utf-8"))
    except Exception as e:
        logging.error(f"SSE API /api/nodes/list error: {e}")

    return response


@routes.post("/api/nodes/add")
async def handle_node_add(request: web.Request) -> web.StreamResponse:
    user = await _require_user(request)
    if not user or not _is_admin(user):
        return web.json_response({"error": "Admin required"}, status=403)

    try:
        public_base_url = _get_public_base_url()
        if not public_base_url or not public_base_url.startswith("https://"):
            return encrypted_json_response(
                {"error": "A valid HTTPS WEB_PUBLIC_URL must be configured before adding nodes"},
                status=503,
            )

        data = await decrypt_request_payload(request)
        name = str(data.get("name", "")).strip()
        if not name:
            return encrypted_json_response({"error": "Name required"}, status=400)

        token, node_id = await nodes_db.create_node_with_id(name)
        lang = get_user_lang(int(user["id"]))
        script = "deploy_en.sh" if lang == "en" else "deploy.sh"
        command = (
            f"bash <(wget -qO- https://raw.githubusercontent.com/jatixs/tgbotvpscp/main/{script}) "
            f"--lang={lang} --agent={shlex.quote(public_base_url)} --token={shlex.quote(token)}"
        )

        return encrypted_json_response(
            {
                "status": "ok",
                "id": node_id,
                "token": encrypt_for_web(token),
                "command": encrypt_for_web(command),
            }
        )
    except Exception:
        logging.exception("Failed to add node")
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.post("/api/nodes/delete")
async def handle_node_delete(request: web.Request) -> web.StreamResponse:
    user = await _require_user(request)
    if not user or not _is_admin(user):
        return web.json_response({"error": "Admin required"}, status=403)

    try:
        data = await decrypt_request_payload(request)
        try:
            node_id = int(data.get("node_id", 0))
        except (TypeError, ValueError):
            node_id = 0
        node = await nodes_db.get_node_by_id(node_id)
        if not node:
            return encrypted_json_response({"error": "Node not found"}, status=404)

        await nodes_db.delete_node(node["token"])
        return web.json_response({"status": "ok"})
    except Exception:
        logging.exception("Failed to delete node")
        return web.json_response({"error": "Internal Server Error"}, status=500)


@routes.post("/api/nodes/rename")
async def handle_node_rename(request: web.Request) -> web.StreamResponse:
    user = await _require_user(request)
    if not user or not _is_admin(user):
        return web.json_response({"error": "Admin required"}, status=403)

    try:
        data = await decrypt_request_payload(request)
        try:
            node_id = int(data.get("node_id", 0))
        except (TypeError, ValueError):
            node_id = 0
        new_name = str(data.get("name", "")).strip()
        if node_id <= 0 or not new_name:
            return encrypted_json_response({"error": "Node ID and name required"}, status=400)

        node = await nodes_db.get_node_by_id(node_id)
        if not node:
            return encrypted_json_response({"error": "Node not found"}, status=404)
        await nodes_db.update_node_name(node["token"], new_name)

        return encrypted_json_response({"status": "ok"})
    except Exception:
        logging.exception("Failed to rename node")
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


async def _monitor_disconnected(request, response, current_token):
    if shared_state.IS_RESTARTING:
        try:
            await response.write(b"event: shutdown\ndata: restarting\n\n")
        except Exception:
            logging.debug("Unable to send shutdown event", exc_info=True)
        return True

    try:
        if request.transport is None or request.transport.is_closing():
            return True
    except Exception:
        return True

    if _session_expired(current_token):
        try:
            await response.write(b"event: session_status\ndata: expired\n\n")
        except Exception:
            logging.debug("Unable to send session expiry event", exc_info=True)
        return True
    return False


async def _wait_for_monitor_shutdown(shutdown_event):
    if shutdown_event:
        try:
            if not shared_state.IS_RESTARTING:
                await asyncio.wait_for(shutdown_event.wait(), timeout=NODES_MONITOR_STREAM_INTERVAL)
                return True
        except asyncio.TimeoutError:
            pass
    else:
        await asyncio.sleep(NODES_MONITOR_STREAM_INTERVAL)
    return False


@routes.get("/api/nodes/monitor/list")
async def handle_nodes_monitor_list(request: web.Request) -> web.StreamResponse:
    """Stream extended node data for the monitoring page via SSE."""
    if not _is_sse_request(request):
        return _build_plain_api_notice(request.path)

    user = get_current_user(request)
    if not user:
        return web.Response(status=401)
    user_id = int(user["id"])
    lang = get_user_lang(user_id)

    current_token = request.cookies.get(COOKIE_NAME)
    response = web.StreamResponse(status=200, reason="OK")
    response.headers["Content-Type"] = "text/event-stream"
    response.headers["Cache-Control"] = "no-cache"
    response.headers["Connection"] = "keep-alive"
    response.headers["X-Accel-Buffering"] = "no"
    await response.prepare(request)

    shutdown_event = request.app.get("shutdown_event")

    try:
        while True:
            if await _monitor_disconnected(request, response, current_token):
                break

            try:
                all_nodes = await nodes_db.get_all_nodes()
                payload = _build_nodes_monitor_payload(all_nodes, now=time.time(), lang=lang)
                await _write_sse(response, "nodes_list", payload)
            except (ConnectionResetError, BrokenPipeError, ConnectionError):
                break
            except Exception as exc:
                logging.error("SSE nodes monitor list error: %s", exc)
                try:
                    await _write_sse(response, "error", {"error": "Internal Server Error"})
                except Exception:
                    logging.debug("Unable to send stream error", exc_info=True)

            if await _wait_for_monitor_shutdown(shutdown_event):
                break
    except asyncio.CancelledError:
        pass
    except Exception as exc:
        if "closing transport" not in str(exc) and "'NoneType' object" not in str(exc):
            logging.error("SSE nodes monitor stream error: %s", exc)

    return response


@routes.get("/api/nodes/monitor/detail")
async def handle_nodes_monitor_detail(request: web.Request) -> web.StreamResponse:
    """Return detailed information about one node."""
    user = await _require_user(request)
    if not user:
        return web.json_response({"error": "Unauthorized"}, status=401)

    try:
        node_id = int(request.query.get("node_id", "0"))
    except ValueError:
        node_id = 0
    if node_id <= 0:
        return web.json_response({"error": "Node ID required"}, status=400)

    node = await nodes_db.get_node_by_id(node_id)
    if not node:
        return web.json_response({"error": "Node not found"}, status=404)

    now = time.time()
    last_seen = node.get("last_seen", 0)
    is_restarting = node.get("is_restarting", False)
    status = "restarting" if is_restarting else "online" if now - last_seen < NODE_OFFLINE_TIMEOUT else "offline"
    lang = get_user_lang(int(user["id"]))

    return web.json_response(
        {
            "name": node.get("name"),
            "ip": node.get("ip"),
            "status": status,
            "stats": node.get("stats", {}),
            "history": node.get("history", []),
            "id": node["id"],
            "last_seen": last_seen,
            "services": node.get("services", []),
            "availability": get_node_uptime_snapshot(node, lang, NODE_OFFLINE_TIMEOUT, now),
        }
    )


@routes.get("/api/nodes/monitor/services")
async def handle_nodes_monitor_services(request: web.Request) -> web.StreamResponse:
    """Return the latest services snapshot for one node."""
    user = await _require_user(request)
    if not user:
        return web.json_response({"error": "Unauthorized"}, status=401)

    try:
        node_id = int(request.query.get("node_id", "0"))
    except ValueError:
        node_id = 0
    if node_id <= 0:
        return web.json_response({"error": "Node ID required"}, status=400)

    node = await nodes_db.get_node_by_id(node_id)
    if not node:
        return web.json_response({"error": "Node not found"}, status=404)

    return web.json_response({"services": node.get("services", [])})


@routes.post("/api/nodes/monitor/command")
async def handle_nodes_monitor_command(request: web.Request) -> web.StreamResponse:
    """Queue a command for a node agent."""
    user = await _require_user(request)
    if not user:
        return web.json_response({"error": "Unauthorized"}, status=401)
    if not _is_admin(user):
        return web.json_response({"error": "Admin required"}, status=403)

    try:
        data = await decrypt_request_payload(request)
        try:
            node_id = int(data.get("node_id", 0))
        except (TypeError, ValueError):
            node_id = 0
        raw_command = data.get("command")
        command = decrypt_for_web(raw_command).strip() if isinstance(raw_command, str) else ""

        if node_id <= 0 or not command:
            return encrypted_json_response({"error": "Node ID and command required"}, status=400)
        if command not in ALLOWED_NODE_COMMANDS:
            return encrypted_json_response({"error": "Invalid command"}, status=400)

        node = await nodes_db.get_node_by_id(node_id)
        if not node:
            return encrypted_json_response({"error": "Node not found"}, status=404)
        token = node["token"]

        if command == "reboot":
            await nodes_db.update_node_extra(token, "is_restarting", True)

        await nodes_db.update_node_task(token, {"command": command, "user_id": int(user["id"])})
        return encrypted_json_response({"status": "ok"})
    except Exception:
        logging.exception("Failed to queue node command")
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.post("/api/nodes/monitor/service_action")
async def handle_nodes_monitor_service_action(request: web.Request) -> web.StreamResponse:
    """Queue a service action for a remote node."""
    user = await _require_user(request)
    if not user:
        return web.json_response({"error": "Unauthorized"}, status=401)
    if not _is_admin(user):
        return web.json_response({"error": "Admin required"}, status=403)

    try:
        data = await decrypt_request_payload(request)
        try:
            node_id = int(data.get("node_id", 0))
        except (TypeError, ValueError):
            node_id = 0
        service = decrypt_for_web(data.get("service"))
        action = decrypt_for_web(data.get("action"))
        service_type = str(data.get("type", "systemd")).strip()

        if node_id <= 0 or not all([service, action]):
            return encrypted_json_response({"error": "Node ID, service and action required"}, status=400)
        if action not in ALLOWED_SERVICE_ACTIONS:
            return encrypted_json_response({"error": "Invalid action"}, status=400)
        if service_type not in ("systemd", "docker"):
            return encrypted_json_response({"error": "Invalid service type"}, status=400)

        node = await nodes_db.get_node_by_id(node_id)
        if not node:
            return encrypted_json_response({"error": "Node not found"}, status=404)
        if not any(
            isinstance(item, dict) and item.get("name") == service and item.get("type", "systemd") == service_type
            for item in node.get("services") or []
        ):
            return encrypted_json_response({"error": "Service not found"}, status=404)
        token = node["token"]

        await nodes_db.update_node_task(
            token,
            {
                "command": "service_action",
                "service": service,
                "action": action,
                "type": service_type,
                "user_id": int(user["id"]),
            },
        )
        return encrypted_json_response({"status": "ok"})
    except Exception:
        logging.exception("Failed to queue node service action")
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.get("/api/services")
async def handle_services_list(request: web.Request) -> web.StreamResponse:
    user = await _require_user(request)
    if not user:
        return web.Response(status=401)

    response = await prepare_event_stream(request)

    try:
        services = await asyncio.to_thread(get_all_services_status)
        payload = json.dumps(services)
        event_str = f"event: services_list\ndata: {payload}\n\n"
        await response.write(event_str.encode("utf-8"))
    except (ConnectionResetError, BrokenPipeError, ConnectionError):
        pass
    except Exception as exc:
        if "closing transport" not in str(exc).lower():
            logging.exception("Failed to fetch services list")

    return response


@routes.get("/api/services/available")
async def handle_available_services(request: web.Request) -> web.StreamResponse:
    user = await _require_user(request)
    if not user:
        return web.Response(status=401)

    response = await prepare_event_stream(request)

    try:
        services = await asyncio.to_thread(get_all_available_services)
        payload = json.dumps(services)
        event_str = f"event: available_services\ndata: {payload}\n\n"
        await response.write(event_str.encode("utf-8"))
    except (ConnectionResetError, BrokenPipeError, ConnectionError):
        pass
    except Exception as exc:
        if "closing transport" not in str(exc).lower():
            logging.exception("Failed to fetch available services")

    return response


@routes.get(r"/api/services/info/{name:.+}")
async def handle_service_info(request: web.Request) -> web.StreamResponse:
    user = await _require_user(request)
    if not user:
        return web.Response(status=401)

    response = await prepare_event_stream(request)

    try:
        name = request.match_info.get("name", "")
        service_type = str(request.query.get("type", "systemd")).strip()
        info = await get_service_info(name, service_type)
        payload = json.dumps(info)
        event_str = f"event: service_info\ndata: {payload}\n\n"
        await response.write(event_str.encode("utf-8"))
    except (ConnectionResetError, BrokenPipeError, ConnectionError):
        pass
    except Exception as exc:
        if "closing transport" not in str(exc).lower():
            logging.exception("Failed to fetch service info")

    return response


@routes.post("/api/services/{action}")
async def api_control_service(request: web.Request) -> web.StreamResponse:
    user = await _require_user(request)
    if not user:
        return web.json_response({"error": "Unauthorized"}, status=401)

    try:
        user_id = int(user["id"])
        level = get_user_role_level(user_id)
        action = request.match_info["action"]

        if level == 0:
            return web.json_response({"error": "Access Denied (View Only)"}, status=403)
        if action == "stop" and level < 2:
            return web.json_response({"error": "Access Denied (Stop not allowed)"}, status=403)
        data = await decrypt_request_payload(request)
        name = decrypt_for_web(data.get("name"))
        if not name:
            name = str(data.get("name", "")).strip()
        service_type = str(data.get("type", "systemd")).strip()

        if not name:
            return encrypted_json_response({"error": "Service name required"}, status=400)

        found = any(
            s.get("name") == name and s.get("type", "systemd") == service_type
            for s in current_config.MANAGED_SERVICES
        )
        if not found:
            return encrypted_json_response({"error": "Service not managed"}, status=403)

        success, message = await perform_service_action(name, service_type, action)
        if not success:
            return encrypted_json_response({"error": "Service action failed", "details": message}, status=400)
        return encrypted_json_response({"status": "ok", "message": message})
    except Exception:
        logging.exception(f"Failed to perform action {action} on service")
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.post("/api/services/manage")
async def api_services_manage(request: web.Request) -> web.StreamResponse:
    """Add or remove a service from the managed list."""
    user = await _require_user(request)
    if not user:
        return web.json_response({"error": "Unauthorized"}, status=401)

    try:
        user_id = int(user["id"])
        level = get_user_role_level(user_id)
        if level < 2:
            return web.json_response({"error": "Access Denied"}, status=403)

        data = await decrypt_request_payload(request)
        action = str(data.get("action", "")).strip()
        name = str(data.get("name", "")).strip()
        service_type = str(data.get("type", "systemd")).strip()

        if not name:
            return encrypted_json_response({"error": "Name required"}, status=400)

        if action == "add":
            success, message = await asyncio.to_thread(add_managed_service, name, service_type)
        elif action == "remove":
            success, message = await asyncio.to_thread(remove_managed_service, name)
        else:
            return encrypted_json_response({"error": "Invalid action"}, status=400)

        if success:
            return encrypted_json_response({"status": "ok", "message": message})
        return encrypted_json_response({"error": message}, status=400)
    except Exception:
        logging.exception("Failed to manage services list")
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.post("/api/nodes/reset-uptime")
async def api_reset_node_uptime(request: web.Request) -> web.StreamResponse:
    user = await _require_user(request)
    if not user or not _is_admin(user):
        return web.json_response({"error": "Admin required"}, status=403)

    try:
        data = await decrypt_request_payload(request)
        try:
            node_id = int(data.get("node_id", 0))
        except (TypeError, ValueError):
            node_id = 0
        if node_id <= 0:
            return encrypted_json_response({"error": "Node ID required"}, status=400)

        node = await nodes_db.get_node_by_id(node_id)
        if not node:
            return encrypted_json_response({"error": "Node not found"}, status=404)
        await nodes_db.reset_node_availability(node["token"])

        return encrypted_json_response({"status": "ok"})
    except Exception:
        logging.exception("Failed to reset node uptime")
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


__all__ = [
    "api_control_service",
    "api_reset_node_uptime",
    "api_services_manage",
    "handle_available_services",
    "handle_node_add",
    "handle_node_delete",
    "handle_node_rename",
    "handle_nodes_list_json",
    "handle_nodes_monitor_command",
    "handle_nodes_monitor_detail",
    "handle_nodes_monitor_list",
    "handle_nodes_monitor_service_action",
    "handle_nodes_monitor_services",
    "handle_service_info",
    "handle_services_list",
    "list_operations",
    "stream_operations",
    "routes",
]


@routes.get("/api/operations")
async def list_operations(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user or not _is_admin(user):
        return web.Response(status=403)
    try:
        filters = operations.parse_filters(request.query)
    except ValueError:
        return web.json_response({"error": "Invalid filter"}, status=400)
    rows, pagination = await operations.history(**filters)
    payload = {
        "operations": [
            {"id": row.id, "node_id": row.node_id, "command": row.command,
             "requested_by": row.requested_by, "status": row.status,
             "created_at": row.created_at, "updated_at": row.updated_at} for row in rows
        ],
        "next_before": pagination.get("next_before") if isinstance(pagination, dict) else pagination,
    }
    if isinstance(pagination, dict):
        payload["pagination"] = pagination
    response = encrypted_json_response(payload)
    response.headers["Cache-Control"] = "no-store"
    return response


@routes.get("/api/operations/stream")
async def stream_operations(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user or not _is_admin(user):
        return web.Response(status=403)
    try:
        ids = list(dict.fromkeys(int(value) for value in request.query.get("ids", "").split(",")))
        if not 1 <= len(ids) <= 50 or any(not 0 < value < 2**63 for value in ids):
            raise ValueError("Invalid operation IDs")
    except ValueError:
        return web.json_response({"error": "Invalid operation IDs"}, status=400)

    from ..models import NodeOperation
    from .operation_history import present

    response = web.StreamResponse(headers={
        "Content-Type": "text/event-stream", "Cache-Control": "no-store", "X-Accel-Buffering": "no",
    })
    await response.prepare(request)
    previous = None
    shutdown = request.app.get("shutdown_event")
    try:
        while not (shutdown and shutdown.is_set()):
            user = get_current_user(request)
            if not user or not _is_admin(user):
                await response.write(b"event: session_expired\ndata: {}\n\n")
                break
            lang = get_user_lang(int(user["id"]))
            rows = await NodeOperation.filter(id__in=ids).order_by("id")
            updates = []
            for row in rows:
                display = present(row, {}, lang)
                updates.append({key: display[key] for key in ("id", "status", "status_label", "result", "updated_at")})
            payload = json.dumps(updates, ensure_ascii=False)
            if payload != previous:
                encrypted = json.dumps({"d": encrypt_for_web(payload)})
                await response.write(f"event: operations\ndata: {encrypted}\n\n".encode("utf-8"))
                previous = payload
            else:
                await response.write(b": keepalive\n\n")
            if shutdown:
                try:
                    await asyncio.wait_for(shutdown.wait(), timeout=5)
                except asyncio.TimeoutError:
                    pass
            else:
                await asyncio.sleep(5)
    except (ConnectionResetError, BrokenPipeError):
        pass
    return response
