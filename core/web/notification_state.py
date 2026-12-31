"""Common user-scoped WebUI notification operations used by API and SSE."""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from .. import shared_state

HISTORY_KEY = "web_notification_history_v1"
RETENTION_SECONDS = 30 * 86400
_write_lock = asyncio.Lock()
_dirty = False


def _prune(now: float) -> bool:
    cutoff = now - RETENTION_SECONDS
    queue = shared_state.WEB_NOTIFICATIONS
    remaining = [item for item in queue if item["time"] > cutoff]
    changed = len(remaining) != len(queue)
    if changed:
        queue.clear()
        queue.extend(remaining)

    live = {item["id"] for item in queue}
    for uid, ids in list(shared_state.WEB_USER_DISMISSED.items()):
        changed |= not ids.issubset(live)
        ids.intersection_update(live)
        if not ids:
            del shared_state.WEB_USER_DISMISSED[uid]
    for state in (shared_state.WEB_USER_LAST_READ, shared_state.WEB_USER_CLEARED_AT):
        for uid, timestamp in list(state.items()):
            if not queue or timestamp <= cutoff:
                del state[uid]
                changed = True
    return changed


async def restore_notification_history() -> None:
    """Load the encrypted, bounded snapshot before starting producers and SSE."""
    from .. import config

    snapshot = await config.get_bot_config(HISTORY_KEY, {})
    if not snapshot:
        return
    try:
        queue = shared_state.WEB_NOTIFICATIONS
        items = snapshot["events"][:queue.maxlen]
        if not all(isinstance(item.get("id"), str) and isinstance(item["time"], (int, float))
                   and isinstance(item["type"], str) and isinstance(item["recipients"], list)
                   for item in items):
            raise ValueError("Invalid history record")
        read = {int(uid): float(ts) for uid, ts in snapshot["read"].items()}
        cleared = {int(uid): float(ts) for uid, ts in snapshot["cleared"].items()}
        dismissed = {int(uid): set(ids) for uid, ids in snapshot["dismissed"].items()}
    except (AttributeError, KeyError, TypeError, ValueError):
        logging.exception("Invalid WebUI notification history")
        return
    queue.clear()
    queue.extend(items)
    for target, values in ((shared_state.WEB_USER_LAST_READ, read),
                           (shared_state.WEB_USER_CLEARED_AT, cleared),
                           (shared_state.WEB_USER_DISMISSED, dismissed)):
        target.clear()
        target.update(values)
    await save_notification_history(maintenance=True)


async def save_notification_history(*, maintenance: bool = False) -> bool:
    """Serialize snapshots in mutation order. Retry failed writes during maintenance."""
    from .. import config

    global _dirty
    async with _write_lock:
        changed = _prune(time.time())
        if maintenance and not changed and not _dirty:
            return True
        _dirty = True
        try:
            await config.set_bot_config(HISTORY_KEY, {
                "events": list(shared_state.WEB_NOTIFICATIONS),
                "read": dict(shared_state.WEB_USER_LAST_READ),
                "cleared": dict(shared_state.WEB_USER_CLEARED_AT),
                "dismissed": {uid: sorted(ids) for uid, ids in shared_state.WEB_USER_DISMISSED.items()},
            })
        except Exception:
            logging.exception("Failed to persist WebUI notifications; will retry")
            return False
        _dirty = False
        return True


async def maintain_notification_history() -> None:
    """Expire idle history even when the web server is disabled."""
    while True:
        await asyncio.sleep(600)
        await save_notification_history(maintenance=True)


def get_user_notifications(user_id: int, language: str, default_language: str) -> dict[str, Any]:
    """Return notifications visible to this user, honoring per-user clear/read state."""
    alert_settings = shared_state.ALERTS_CONFIG.get(user_id, {})
    cleared_at = shared_state.WEB_USER_CLEARED_AT.get(user_id, 0)
    filtered: list[dict[str, Any]] = []
    dismissed = shared_state.WEB_USER_DISMISSED.get(user_id, set())

    for item in list(shared_state.WEB_NOTIFICATIONS):
        if item.get("id") in dismissed or item["time"] <= cleared_at or not alert_settings.get(item["type"], False):
            continue
        notification = item.copy()
        recipients = notification.pop("recipients", None)
        if recipients is not None and user_id not in recipients:
            continue
        if item["type"] == "update" and item.get("data"):
            data = notification["data"] = item["data"].copy()
            logs = data.pop("logs", {})
            data["log"] = logs.get(language) or logs.get(default_language, "")
        text_map = notification.pop("text_map", None)
        if isinstance(text_map, dict):
            localized = text_map.get(language) or text_map.get(default_language)
            if localized:
                notification["text"] = localized
        filtered.append(notification)

    last_read = shared_state.WEB_USER_LAST_READ.get(user_id, 0)
    unread_count = sum(1 for item in filtered if item["time"] > last_read)
    return {"notifications": filtered, "unread_count": unread_count}


def dismiss_user_notification(user_id: int, notification_id: str) -> None:
    """Keep only IDs still in the bounded queue. Never mutate the shared events."""
    live = {item.get("id") for item in shared_state.WEB_NOTIFICATIONS}
    if notification_id in live:
        dismissed = shared_state.WEB_USER_DISMISSED.setdefault(user_id, set())
        dismissed.intersection_update(live)
        dismissed.add(notification_id)


def clear_user_notifications(user_id: int, *, now: float | None = None) -> None:
    """Hide existing notifications only for the requesting user."""
    cleared_at = time.time() if now is None else now
    shared_state.WEB_USER_CLEARED_AT[user_id] = cleared_at
    shared_state.WEB_USER_DISMISSED.pop(user_id, None)
    shared_state.WEB_USER_LAST_READ[user_id] = cleared_at
