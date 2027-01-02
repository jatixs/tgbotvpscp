"""
REST API controllers for system settings.
Handles panel configuration changes, session management, and authentication.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from collections import deque

from aiohttp import web

from .. import config as current_config
from .. import node_updates, nodes_db

# Lazy imports for modules
from .. import shared_state
from ..auth import build_user_record, get_user_name, save_users_async
from ..config import (
    ADMIN_USER_ID,
    BOT_LOG_DIR,
    DEPLOY_MODE,
    NODE_LOG_DIR,
    WATCHDOG_LOG_DIR,
    save_keyboard_config_async,
    save_system_config_async,
)
from ..i18n import get_text as _
from ..i18n import get_user_lang, set_user_lang_async
from ..plugins import apply_plugins_config_async, get_plugins_payload
from ..rbac import is_admin as _is_admin
from ..shared_state import ALERTS_CONFIG, ALLOWED_USERS, USER_NAMES
from ..utils import (
    decrypt_request_payload,
    encrypt_for_web,
    encrypted_json_response,
    generate_favicons,
    reset_agent_availability_async,
    save_alerts_config_async,
)
from .auth import get_current_user
from .notification_state import (
    clear_user_notifications, dismiss_user_notification, get_user_notifications, save_notification_history,
)
from .sse import prepare_event_stream

routes = web.RouteTableDef()


def _read_log_tail_sync(log_path: str, limit: int = 300) -> list[str]:
    with open(log_path, "r", encoding="utf-8", errors="ignore") as file_obj:
        lines = list(deque(file_obj, limit))
    import re

    emoji_pattern = re.compile(
        r"[\u2600-\u27bf\u2b50\u2b55\u23e9-\u23f3\u23f8-\u23fa\u25b6\u25c0\u2328\U00010000-\U0010ffff]"
    )
    return [emoji_pattern.sub('', line).replace('\ufe0f', '') for line in lines]


def _clear_logs_sync(target: str) -> None:
    if target == "bot":
        dirs_to_clear = [BOT_LOG_DIR, WATCHDOG_LOG_DIR]
    elif target == "node":
        dirs_to_clear = [NODE_LOG_DIR]
    else:
        dirs_to_clear = [BOT_LOG_DIR, WATCHDOG_LOG_DIR, NODE_LOG_DIR]

    for directory in dirs_to_clear:
        if not os.path.exists(directory):
            continue
        for file_name in os.listdir(directory):
            if not file_name.endswith(".log"):
                continue
            file_path = os.path.join(directory, file_name)
            if os.path.islink(file_path):
                continue
            if os.path.isfile(file_path):
                with open(file_path, "w", encoding="utf-8") as file_obj:
                    file_obj.truncate(0)


@routes.get("/api/logs")
async def handle_get_logs(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user or not _is_admin(user):
        return web.Response(status=403)

    response = await prepare_event_stream(request)

    lang = get_user_lang(int(user["id"]))
    log_path = os.path.join(current_config.BASE_DIR, "logs", "bot", "bot.log")

    try:
        if not os.path.exists(log_path):
            logs = [
                _("web_logs_empty_title", lang),
                _("web_logs_empty_desc", lang),
            ]
        else:
            logs = await asyncio.to_thread(_read_log_tail_sync, log_path, 300)

        payload = json.dumps({"logs": [encrypt_for_web(line) for line in logs]})
        event_str = f"event: logs\ndata: {payload}\n\n"
        await response.write(event_str.encode("utf-8"))
    except Exception as exc:
        logging.error("Internal API error: %s", exc)

    return response


@routes.get("/api/logs/system")
async def handle_get_sys_logs(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user or not _is_admin(user):
        return web.Response(status=403)

    response = await prepare_event_stream(request)

    try:
        cmd = ["journalctl", "-n", "100", "--no-pager"]
        if DEPLOY_MODE == "docker" and current_config.INSTALL_MODE == "root":
            if os.path.exists("/host/usr/bin/journalctl"):
                cmd = ["chroot", "/host", "/usr/bin/journalctl", "-n", "100", "--no-pager"]

        # nosemgrep: python.lang.security.audit.dangerous-asyncio-create-exec-audit.dangerous-asyncio-create-exec-audit
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        if proc.returncode == 0:
            logs = stdout.decode("utf-8", errors="ignore").strip().split("\n")
            payload = json.dumps({"logs": [encrypt_for_web(line) for line in logs]})
            event_str = f"event: system_logs\ndata: {payload}\n\n"
            await response.write(event_str.encode("utf-8"))
    except Exception as exc:
        logging.error("Internal API error: %s", exc)

    return response


@routes.post("/api/logs/clear")
async def handle_clear_logs(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user or not _is_admin(user):
        return encrypted_json_response({"error": "Admin required"}, status=403)

    try:
        data = await decrypt_request_payload(request) if request.can_read_body else {}

        target = str(data.get("type", "all"))
        await asyncio.to_thread(_clear_logs_sync, target)
        return encrypted_json_response({"status": "ok", "target": target})
    except Exception as exc:
        logging.error("Internal API error: %s", exc)
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


async def _apply_notification_preferences(data, user, uid):
    for key, value in data.items():
        if key == "master_billing":
            if not _is_admin(user):
                continue
            from core.config import get_bot_config, set_bot_config
            mb = await get_bot_config("master_billing") or {}
            mb["reminder_enabled"] = bool(value)
            await set_bot_config("master_billing", mb)
        elif key in {"node_resources", "node_logins"}:
            ALERTS_CONFIG[uid][key] = bool(value)
        elif key.startswith("node_"):
            parts = key.split("_", 2)
            if len(parts) != 3 or not parts[1].isdigit():
                continue
            node_id = int(parts[1])
            setting = parts[2]
            node = await nodes_db.get_node_by_id(node_id)
            if not node:
                continue
            if setting == "billing":
                if not _is_admin(user):
                    continue
                node_obj = await nodes_db.Node.get_or_none(id=node_id)
                if node_obj:
                    node_obj.reminder_enabled = bool(value)
                    await node_obj.save(update_fields=["reminder_enabled"])
            elif setting in {"downtime", "node_resources", "node_logins"}:
                ALERTS_CONFIG[uid][f"node_{node_id}_{setting}"] = bool(value)
        else:
            ALERTS_CONFIG[uid][key] = bool(value)


@routes.post("/api/settings/save")
async def handle_save_notifications(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user:
        return web.json_response({"error": "Auth required"}, status=401)

    try:
        data = await decrypt_request_payload(request)
        uid = int(user["id"])
        if uid not in ALERTS_CONFIG:
            ALERTS_CONFIG[uid] = {}

        await _apply_notification_preferences(data, user, uid)

        await save_alerts_config_async()
        return encrypted_json_response({"status": "ok"})
    except Exception as exc:
        logging.error("Internal API error: %s", exc)
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.get("/api/billing/status")
async def handle_get_billing_status(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user:
        return web.json_response({"error": "Auth required"}, status=401)

    try:
        from ..billing import get_master_brand_name, normalize_billing_period
        from ..config import get_bot_config

        target = str(request.query.get("target") or "master").strip().lower()
        if target == "node":
            raw_id = request.query.get("node_id")
            try:
                node_id = int(raw_id)
            except (TypeError, ValueError):
                return encrypted_json_response({"error": "Invalid node_id"}, status=400)
            node = await nodes_db.get_node_by_id(node_id)
            if not node:
                return encrypted_json_response({"error": "Node not found"}, status=404)
            next_dt = node.get("next_payment_date")
            return encrypted_json_response({
                "status": "ok",
                "target": "node",
                "node_id": node_id,
                "amount": node.get("billing_amount"),
                "currency": node.get("currency") or "$",
                "billing_period_months": normalize_billing_period(node.get("billing_period_months")),
                "provider_name": node.get("provider_name"),
                "next_payment_date": next_dt.isoformat() if hasattr(next_dt, "isoformat") else (
                    str(next_dt) if next_dt else None
                ),
            })

        mb = await get_bot_config("master_billing") or {}
        provider = (mb.get("provider_name") or getattr(shared_state, "AGENT_PROVIDER_CACHE", "") or "").strip() or None
        flag = (getattr(shared_state, "AGENT_FLAG", "") or "").strip()
        return encrypted_json_response({
            "status": "ok",
            "target": "master",
            "name": get_master_brand_name() or None,
            "amount": mb.get("amount"),
            "currency": mb.get("currency") or "$",
            "billing_period_months": normalize_billing_period(mb.get("billing_period_months")),
            "provider_name": provider,
            "flag": flag if flag and flag != "🏳️" else None,
            "next_payment_date": mb.get("next_payment_date"),
        })
    except Exception as exc:
        logging.error("Billing status API error: %s", exc)
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.post("/api/settings/system")
async def handle_save_system_config(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user or not _is_admin(user):
        return web.json_response({"error": "Admin required"}, status=403)

    try:
        data = await decrypt_request_payload(request)
        await save_system_config_async(data)
        return encrypted_json_response({"status": "ok"})
    except Exception as exc:
        logging.error("Internal API error: %s", exc)
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.post("/api/settings/keyboard")
async def handle_save_keyboard_config(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user or not _is_admin(user):
        return web.json_response({"error": "Admin required"}, status=403)

    try:
        data = await decrypt_request_payload(request)
        await save_keyboard_config_async(data)
        return encrypted_json_response({"status": "ok"})
    except Exception as exc:
        logging.error("Internal API error: %s", exc)
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.get("/api/settings/plugins")
async def handle_get_plugins_config(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user:
        return web.json_response({"error": "Unauthorized"}, status=401)
    if not _is_admin(user):
        return web.json_response({"error": "Admin required"}, status=403)

    try:
        lang = get_user_lang(int(user["id"]))
        items, state_map = get_plugins_payload(lang)
        from .app import extract_custom_web_assets
        enabled_web_ids = [p["id"] for p in items if p["category"] == "web_routes" and p["enabled"]]
        web_assets = extract_custom_web_assets(request, enabled_web_ids)
        return encrypted_json_response(
            {"status": "ok", "plugins": items, "config": state_map, "web_assets": web_assets}
        )
    except Exception as exc:
        logging.error("Internal API error: %s", exc)
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.post("/api/settings/plugins")
async def handle_save_plugins_config(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user:
        return web.json_response({"error": "Unauthorized"}, status=401)
    if int(user["id"]) != ADMIN_USER_ID:
        return web.json_response({"error": "Admin required"}, status=403)

    try:
        data = await decrypt_request_payload(request)
        if not isinstance(data, dict):
            return encrypted_json_response({"error": "Invalid payload"}, status=400)
        lang = get_user_lang(int(user["id"]))
        items, state_map = await apply_plugins_config_async(data, lang=lang)
        from .app import extract_custom_web_assets
        enabled_web_ids = [p["id"] for p in items if p["category"] == "web_routes" and p["enabled"]]
        web_assets = extract_custom_web_assets(request, enabled_web_ids)
        return encrypted_json_response(
            {"status": "ok", "plugins": items, "config": state_map, "web_assets": web_assets}
        )
    except Exception as exc:
        logging.error("Internal API error: %s", exc)
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.post("/api/settings/metadata")
async def handle_save_metadata(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user or not _is_admin(user):
        return web.json_response({"error": "Admin required"}, status=403)

    try:
        data = await decrypt_request_payload(request)
        current_meta = getattr(current_config, "WEB_METADATA", {})
        if current_meta.get("locked", False):
            return encrypted_json_response({"error": "Metadata is permanently locked"}, status=403)

        new_favicon_url = str(data.get("favicon", "")).strip()
        if new_favicon_url and not new_favicon_url.startswith(("http://", "https://", "/", "data:image")):
            return encrypted_json_response(
                {"error": "Favicon URL must start with http://, https://, / or data:image"}, status=400
            )

        new_meta = {
            "favicon": new_favicon_url,
            "title": str(data.get("title", "")).strip(),
            "description": str(data.get("description", "")).strip(),
            "keywords": str(data.get("keywords", "")).strip(),
            "locked": bool(data.get("locked", False)),
        }

        if new_favicon_url.startswith(("http://", "https://", "data:image")):
            static_fav_dir = os.path.join(current_config.BASE_DIR, "core", "static", "favicons")
            await asyncio.to_thread(generate_favicons, new_favicon_url, static_fav_dir)

        current_config.WEB_METADATA = new_meta
        await save_system_config_async({"WEB_METADATA": new_meta})
        return web.json_response({"status": "ok"})
    except Exception as exc:
        logging.error("Internal API error: %s", exc)
        return web.json_response({"error": "Internal Server Error"}, status=500)


@routes.post("/api/settings/language")
async def handle_set_language(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user:
        return web.json_response({"error": "Unauthorized"}, status=401)

    try:
        data = await decrypt_request_payload(request)
        lang = data.get("lang")
        if lang in ["ru", "en"]:
            await set_user_lang_async(int(user["id"]), lang)
            return encrypted_json_response({"status": "ok"})
        return encrypted_json_response({"error": "Invalid language"}, status=400)
    except Exception as exc:
        logging.error("Internal API error: %s", exc)
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.post("/api/users/action")
async def handle_user_action(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user or not _is_admin(user):
        return encrypted_json_response({"error": "Admin required"}, status=403)

    try:
        data = await decrypt_request_payload(request)
        action = data.get("action")
        target_id = int(data.get("id", 0))
        if target_id <= 0 or target_id == ADMIN_USER_ID:
            return encrypted_json_response({"error": "Invalid ID"}, status=400)

        owner = int(user["id"]) == ADMIN_USER_ID
        if action == "delete":
            if target_id in ALLOWED_USERS:
                from ..telegram_security import revoke_context
                record = ALLOWED_USERS[target_id]
                group = record.get("group") if isinstance(record, dict) else record
                if group == "admins" and not owner:
                    return encrypted_json_response({"error": "Owner required"}, status=403)
                del ALLOWED_USERS[target_id]
                USER_NAMES.pop(str(target_id), None)
                ALERTS_CONFIG.pop(target_id, None)
                await revoke_context(target_id, request.app.get("bot"))
                await save_users_async()
                await save_alerts_config_async()
                return encrypted_json_response({"status": "ok"})
            return encrypted_json_response({"error": "Not found"}, status=404)

        if action == "add":
            if target_id in ALLOWED_USERS:
                return encrypted_json_response({"error": "Exists"}, status=400)

            role = data.get("role", "users")
            if role not in ("admins", "users") or (role == "admins" and not owner):
                return encrypted_json_response({"error": "Role not allowed"}, status=403)
            ALLOWED_USERS[target_id] = build_user_record(role)
            try:
                await save_users_async()
            except Exception:
                ALLOWED_USERS.pop(target_id, None)
                raise
            bot = request.app.get("bot")
            if bot:
                await get_user_name(bot, target_id)
            else:
                USER_NAMES[str(target_id)] = f"User {target_id}"

            return encrypted_json_response({"status": "ok", "name": USER_NAMES.get(str(target_id))})

        return encrypted_json_response({"error": "Unknown"}, status=400)
    except Exception as exc:
        logging.error("Internal API error: %s", exc)
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.get("/api/update/check")
async def api_check_update(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user:
        return web.Response(status=401)

    response = await prepare_event_stream(request)

    try:
        from modules import update as update_module
        info = await update_module.get_update_info()
        if len(info) == 4:
            local_ver, remote_ver, target_branch, update_available = info
        elif len(info) == 3:
            local_ver, remote_ver, target_branch = info
            update_available = target_branch is not None
        else:
            return response

        user_id = int(user["id"])
        plan = None
        if update_available and user_id == ADMIN_USER_ID:
            plan = await node_updates.prepare(user_id, update_module.validate_branch_name(target_branch))
        payload = json.dumps({
            "local_version": local_ver,
            "remote_version": remote_ver,
            "target_branch": target_branch,
            "update_available": update_available,
            "node_plan": plan,
            "node_updates": await node_updates.latest_results(user_id) if user_id == ADMIN_USER_ID else [],
        })
        event_str = f"event: update_check\ndata: {payload}\n\n"
        await response.write(event_str.encode("utf-8"))
    except Exception as exc:
        logging.error("Internal API error: %s", exc)

    return response


@routes.post("/api/update/run")
async def api_run_update(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user or int(user["id"]) != ADMIN_USER_ID:
        return encrypted_json_response({"error": "Owner required"}, status=403)

    try:
        data = await decrypt_request_payload(request)
        branch = str(data.get("branch", "")).strip()
        if not branch:
            return encrypted_json_response({"error": "No branch specified"}, status=400)

        from modules import update as update_module
        branch = update_module.validate_branch_name(branch.removeprefix("origin/"))
        user_id = int(user["id"])
        if update_module.DEPLOY_MODE == "docker":
            return web.json_response({"error": update_module.docker_update_notice(get_user_lang(user_id))}, status=409)
        node_ids = ()
        confirmation = data.get("node_confirmation")
        if confirmation is not None:
            plan = node_updates.consume(confirmation, user_id, branch) if isinstance(confirmation, str) else None
            if not plan:
                return web.json_response(
                    {"error": _("node_client_update_plan_expired", get_user_lang(user_id))}, status=409
                )
            node_ids = plan.nodes
        queued = await update_module.execute_bot_update(
            branch, restart_source="web:admin", node_ids=node_ids, user_id=user_id,
        )
        return encrypted_json_response({
            "status": "Update started, server restarting...",
            "nodes_queued": queued,
            "nodes_confirmed": len(node_ids),
        })
    except Exception as exc:
        logging.error("Internal API error: %s", exc)
        return web.json_response({"error": "Internal Server Error"}, status=500)


@routes.get("/api/notifications/list")
async def api_get_notifications(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user:
        return web.Response(status=401)

    response = await prepare_event_stream(request)

    uid = int(user["id"])
    lang = get_user_lang(uid)
    payload = json.dumps(get_user_notifications(uid, lang, current_config.DEFAULT_LANGUAGE))
    event_str = f"event: notifications\ndata: {payload}\n\n"
    await response.write(event_str.encode("utf-8"))

    return response


async def _save_notification_changes() -> web.StreamResponse:
    if not await save_notification_history():
        return encrypted_json_response({"error": "Notification storage unavailable"}, status=503)
    return encrypted_json_response({"status": "ok"})


@routes.post("/api/notifications/read")
async def api_read_notifications(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user:
        return encrypted_json_response({"error": "Unauthorized"}, status=401)

    uid = int(user["id"])
    shared_state.WEB_USER_LAST_READ[uid] = time.time()
    return await _save_notification_changes()


@routes.post("/api/notifications/dismiss/{notification_id}")
async def api_dismiss_notification(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user:
        return encrypted_json_response({"error": "Unauthorized"}, status=401)
    dismiss_user_notification(int(user["id"]), request.match_info["notification_id"])
    return await _save_notification_changes()


@routes.post("/api/notifications/clear")
async def api_clear_notifications(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user:
        return encrypted_json_response({"error": "Unauthorized"}, status=401)

    uid = int(user["id"])
    clear_user_notifications(uid)
    return await _save_notification_changes()


@routes.post("/api/traffic/reset")
async def handle_reset_traffic(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user or not _is_admin(user):
        return encrypted_json_response({"error": "Admin required"}, status=403)

    try:
        from modules import traffic as traffic_module
        traffic_module.TRAFFIC_OFFSET["rx"] = 0
        traffic_module.TRAFFIC_OFFSET["tx"] = 0

        try:
            import glob

            files = glob.glob(os.path.join(traffic_module.config.TRAFFIC_BACKUP_DIR, "traffic_backup_*.json"))
            for file_path in files:
                os.remove(file_path)
        except Exception:
            logging.exception("Failed to remove traffic backup files")

        return encrypted_json_response({"status": "ok"})
    except Exception as exc:
        logging.error("Internal API error: %s", exc)
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.post("/api/system/reset-uptime")
async def api_reset_agent_uptime(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user or not _is_admin(user):
        return encrypted_json_response({"error": "Admin required"}, status=403)

    try:
        await reset_agent_availability_async()
        return encrypted_json_response({"status": "ok"})
    except Exception as exc:
        logging.error("Internal API error: %s", exc)
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.get("/api/push/vapid-key")
async def api_get_vapid_key(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user:
        return encrypted_json_response({"error": "Unauthorized"}, status=401)

    try:
        from .webpush import get_vapid_public_key
        public_key = await get_vapid_public_key()
        return encrypted_json_response({"status": "ok", "publicKey": public_key})
    except Exception as exc:
        logging.error("Failed to get VAPID key: %s", exc)
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.post("/api/push/subscribe")
async def api_push_subscribe(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user:
        return encrypted_json_response({"error": "Unauthorized"}, status=401)

    try:
        data = await decrypt_request_payload(request)
        endpoint = (data.get("endpoint") or "").strip()
        keys = data.get("keys") or {}
        p256dh = (keys.get("p256dh") or "").strip()
        auth = (keys.get("auth") or "").strip()

        if not endpoint or not p256dh or not auth:
            return encrypted_json_response({"error": "Missing subscription parameters"}, status=400)

        user_id = int(user["id"])
        ua = request.headers.get("User-Agent", "")[:250]

        from ..models import WebPushSubscription
        await WebPushSubscription.update_or_create(
            endpoint=endpoint,
            defaults={
                "user_id": user_id,
                "p256dh": p256dh,
                "auth": auth,
                "user_agent": ua,
                "created_at": time.time(),
            },
        )
        return encrypted_json_response({"status": "ok"})
    except Exception as exc:
        logging.error("Failed to subscribe push: %s", exc)
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.post("/api/push/unsubscribe")
async def api_push_unsubscribe(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user:
        return encrypted_json_response({"error": "Unauthorized"}, status=401)

    try:
        data = await decrypt_request_payload(request)
        endpoint = (data.get("endpoint") or "").strip()
        if endpoint:
            user_id = int(user["id"])
            from ..models import WebPushSubscription
            await WebPushSubscription.filter(endpoint=endpoint, user_id=user_id).delete()

        return encrypted_json_response({"status": "ok"})
    except Exception as exc:
        logging.error("Failed to unsubscribe push: %s", exc)
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.post("/api/push/revoke-all")
async def api_push_revoke_all(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user:
        return encrypted_json_response({"error": "Unauthorized"}, status=401)

    try:
        user_id = int(user["id"])
        from ..models import WebPushSubscription
        deleted_count = await WebPushSubscription.filter(user_id=user_id).delete()
        logging.info("Revoked all %d push subscriptions for user %d", deleted_count, user_id)
        return encrypted_json_response({"status": "ok", "deleted": deleted_count})
    except Exception as exc:
        logging.error("Failed to revoke push subscriptions: %s", exc)
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.post("/api/push/test")
async def api_push_test(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user:
        return encrypted_json_response({"error": "Unauthorized"}, status=401)

    try:
        user_id = int(user["id"])
        from .webpush import send_test_push_to_user
        sent, total = await send_test_push_to_user(user_id)
        if total == 0:
            return encrypted_json_response({"status": "no_subscriptions", "sent": 0, "total": 0})
        return encrypted_json_response({"status": "ok", "sent": sent, "total": total})
    except Exception as exc:
        logging.error("Failed to send test push: %s", exc)
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


@routes.get("/api/push/status")
async def api_push_status(request: web.Request) -> web.StreamResponse:
    user = get_current_user(request)
    if not user:
        return encrypted_json_response({"error": "Unauthorized"}, status=401)

    try:
        user_id = int(user["id"])
        from ..models import WebPushSubscription
        count = await WebPushSubscription.filter(user_id=user_id).count()
        return encrypted_json_response({"status": "ok", "enabled": count > 0, "count": count})
    except Exception as exc:
        logging.error("Failed to check push status: %s", exc)
        return encrypted_json_response({"error": "Internal Server Error"}, status=500)


__all__ = [
    "api_check_update",
    "api_clear_notifications",
    "api_get_notifications",
    "api_read_notifications",
    "api_run_update",
    "handle_clear_logs",
    "handle_get_logs",
    "handle_get_plugins_config",
    "handle_get_sys_logs",
    "handle_save_keyboard_config",
    "handle_save_metadata",
    "handle_save_notifications",
    "handle_save_plugins_config",
    "handle_save_system_config",
    "handle_set_language",
    "handle_user_action",
    "routes",
]
