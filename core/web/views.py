"""
Controllers (Views) for WebUI HTML pages.
Handles GET requests and renders templates for dashboard, settings, and node monitoring.
"""
from __future__ import annotations

import asyncio
import json
import logging
import secrets
import socket
import time
from pathlib import Path
from typing import Any, Final

from aiohttp import web
from jinja2 import Environment, FileSystemLoader, select_autoescape

from .. import config as current_config
from .. import nodes_db, shared_state
from ..network_addresses import collect_ipv6_addresses
from ..config import ADMIN_USER_ID, BASE_DIR, DEFAULT_LANGUAGE, TG_BOT_NAME
from ..i18n import get_text as _
from ..i18n import get_user_lang
from ..keyboards import BTN_CONFIG_MAP
from ..plugins import get_plugins_payload, is_plugin_enabled, plugin_id_for_template
from ..rbac import ROLE_USER, build_user_role_js, get_role_level
from ..rbac import is_admin as _is_admin
from ..rbac import is_root as _is_root
from ..utils import encrypt_for_web, generate_favicons, get_app_version, get_web_key

from . import auth as web_auth
from .agent_addresses import agent_address_response
# Lazy import traffic_module when needed
from .avatar import get_avatar_html as _get_avatar_html

routes = web.RouteTableDef()

_SHARED_UI_PREFS_I18N_KEYS: Final[tuple[str, ...]] = (
    "web_theme_label",
    "web_vibration_label",
    "web_agent_ping_label",
    "web_hidden_widgets",
    "web_hidden_widgets_empty",
    "web_save_layout",
    "web_chart_expand",
    "web_chart_collapse",
    "web_uptime_history_7d",
    "unit_kbps",
    "web_screenshot_mode",
    "web_screenshot_mode_hint",
    "web_screenshot_mode_enabled",
    "web_screenshot_mode_disabled",
    "web_haptics_unsupported",
)

_SHARED_PANEL_JS_KEYS: Final[tuple[str, ...]] = (
    "master_server_name",
    "web_on",
    "web_off",
    "web_json_parse_error",
)

_DASHBOARD_JS_KEYS: Final[tuple[str, ...]] = (
    "web_agent_ping_unit",
    "web_billing_title",
    "web_searching",
    "web_system_logs_title",
    "web_widget_hide",
    "web_widget_restore",
    "web_widget_size",
    "web_uptime_operational",
    "web_uptime_internet_outage",
    "web_uptime_physical_outage",
    "web_uptime_no_data",
    "web_uptime_no_data_desc",
    "web_uptime_no_outages",
    "web_uptime_net_downtime",
    "web_uptime_phys_downtime",
)

_SHARED_UPDATE_MODAL_I18N_KEYS: Final[tuple[str, ...]] = (
    "web_update_placeholder",
    "web_update_check_btn",
    "web_update_do_btn",
    "web_nodes_modal_title",
    "web_nodes_modal_search",
    "web_nodes_modal_all_updated",
    "web_nodes_modal_partial_update",
    "web_nodes_modal_none_updated",
    "web_nodes_all_updated_badge",
    "web_nodes_pending_badge",
    "web_nodes_failed_badge",
    "web_nodes_badge_tooltip",
    "web_nodes_modal_subtitle",
    "web_nodes_badge_updated",
    "web_nodes_badge_pending",
    "web_nodes_badge_failed",
    "web_nodes_client_synced",
    "web_nodes_client_pending",
    "web_nodes_client_failed",
    "web_nodes_status_btn",
    "web_nodes_modal_total",
    "web_nodes_modal_updated",
    "web_nodes_modal_pending",
    "web_nodes_modal_failed",
    "web_nodes_not_found",
    "btn_close",
    "web_notifications_title",
)


def _i18n_bundle(keys: tuple[str, ...], lang: str) -> dict[str, str]:
    return {key: _(key, lang) for key in keys}


@routes.get("/operations")
async def handle_operations_page(request: web.Request) -> web.StreamResponse:
    user = web_auth.get_current_user(request)
    if not user:
        raise web.HTTPFound("/login")
    if not _is_admin(user):
        raise web.HTTPForbidden()
    from .. import operations
    from ..models import Node
    from .operation_history import LABELS, present
    from ..utils import get_web_key

    lang = get_user_lang(int(user["id"]))
    try:
        filters = operations.parse_filters(request.query)
    except ValueError:
        raise web.HTTPBadRequest(text="Invalid filter")
    rows, pagination = await operations.history(**filters)
    node_objs = await Node.all()
    names = {node.id: node.name for node in node_objs}
    vnc_nodes = [{"name": _("web_notif_global_group_agent", lang), "ip": _agent_ip()}]
    for node in node_objs:
        ip = str(getattr(node, "ip", "") or "").strip()
        if ip and ip not in {"Unknown", "Loading...", "-"}:
            vnc_nodes.append({"name": str(getattr(node, "name", "Unknown") or "Unknown"), "ip": ip})
    labels = LABELS.get(lang, LABELS["en"])
    pagination_dict = pagination if isinstance(pagination, dict) else {}
    next_before = pagination.get("next_before") if isinstance(pagination, dict) else pagination
    response = _render_html_response("operations.html", {
        "lang": lang, "labels": labels, "filters": filters, "pagination": pagination_dict,
        "statuses": ["queued", "dispatched", "running", "finished", "failed", "unknown", "legacy_sent"],
        "rows": [_encrypt_operation_display(present(row, names, lang)) for row in rows], "next_before": next_before,
        "nodes": {node_id: encrypt_for_web(name) for node_id, name in names.items()},
        "vnc_nodes": vnc_nodes,
        "user_is_admin": True,
        "is_main_admin": _is_root(user),
        "user_name": user.get("first_name", "User"),
        "user_avatar": _get_avatar_html(user),
        "panel_web_key": get_web_key(), "panel_role": user.get("role", ROLE_USER),
        "panel_owner": "true" if _is_root(user) else "false", "user_role_level": get_role_level(int(user["id"])),
    }, request)
    response.headers["Cache-Control"] = "no-store"
    return response


def _encrypt_operation_display(row):
    return {key: encrypt_for_web(str(value)) if key in {"command", "node_name", "requested_by", "result"} else value
            for key, value in row.items()}


TEMPLATE_DIR: Final[Path] = Path(BASE_DIR) / "core" / "templates"
CUSTOM_TEMPLATE_DIR: Final[Path] = Path(BASE_DIR) / "custom" / "web" / "templates"


class _PluginAwareTemplateLoader(FileSystemLoader):
    """Jinja loader that skips disabled custom templates in custom/web/templates/."""

    def __init__(self, searchpath: list[str], core_dir: Path, custom_dir: Path) -> None:
        super().__init__(searchpath)
        self._core_loader = FileSystemLoader([str(core_dir)])
        self._custom_dir = custom_dir

    def get_source(self, environment: Environment, template: str):
        plugin_id = plugin_id_for_template(template)
        if plugin_id and not is_plugin_enabled(plugin_id):
            return self._core_loader.get_source(environment, template)
        return super().get_source(environment, template)


_template_paths: list[str] = (
    [str(CUSTOM_TEMPLATE_DIR), str(TEMPLATE_DIR)] if CUSTOM_TEMPLATE_DIR.is_dir() else [str(TEMPLATE_DIR)]
)

JINJA_ENV = Environment(
    loader=_PluginAwareTemplateLoader(_template_paths, TEMPLATE_DIR, CUSTOM_TEMPLATE_DIR),
    autoescape=select_autoescape(["html", "xml"]),
)
APP_VERSION: Final[str] = get_app_version()
CACHE_VER: Final[str] = str(int(time.time()))


def _compute_asset_version() -> str:
    """Version tag for static URLs: changes whenever any bundled JS/CSS file changes.

    The app version alone is not enough — hotfixes within the same release left
    browsers serving stale scripts from heuristic cache.
    """
    static_dir = Path(BASE_DIR) / "core" / "static"
    latest = 0
    for pattern in ("js/*.js", "css/*.css", "vendor/*.js", "vendor/*.css", "vendor/*.woff2"):
        for file in static_dir.glob(pattern):
            try:
                latest = max(latest, file.stat().st_mtime_ns)
            except OSError:
                continue
    return f"{APP_VERSION.lstrip('v')}.{latest or CACHE_VER}"


class _AssetVersion:
    """Lazily refreshed asset version.

    Jinja reloads templates on change, so a tag frozen at import time lets a
    fresh page reference stale cached JS/CSS until the process restarts.
    """

    _TTL_SECONDS: Final[float] = 2.0

    def __init__(self) -> None:
        self._value = _compute_asset_version()
        self._checked_at = time.monotonic()

    def __str__(self) -> str:
        now = time.monotonic()
        if now - self._checked_at >= self._TTL_SECONDS:
            self._value = _compute_asset_version()
            self._checked_at = now
        return self._value

    __html__ = __str__


ASSET_VER: Final[_AssetVersion] = _AssetVersion()
JINJA_ENV.globals["asset_ver"] = ASSET_VER


def _collect_raw_ipv4_addresses() -> list[str]:
    ips: list[str] = []

    try:
        import netifaces  # type: ignore

        for iface in netifaces.interfaces():
            try:
                addrs = netifaces.ifaddresses(iface)
                if netifaces.AF_INET in addrs:
                    for addr_info in addrs[netifaces.AF_INET]:
                        ip = str(addr_info.get("addr", "")).strip()
                        if (
                            ip
                            and ip != "127.0.0.1"
                            and not ip.startswith("169.254.")
                            and not ip.startswith("172.17.0.1")
                        ):
                            ips.append(ip)
            except Exception as exc:
                logging.debug("Could not collect interface addresses for %s: %s", iface, exc)
                continue
    except Exception as exc:
        logging.debug("Could not enumerate network interfaces: %s", exc)
        try:
            hostname = socket.gethostname()
            for addr in socket.getaddrinfo(hostname, None, socket.AF_INET):
                ip = str(addr[4][0]).strip()
                if ip and ip != "127.0.0.1" and not ip.startswith("169.254."):
                    ips.append(ip)
        except OSError as fallback_exc:
            logging.debug("Could not resolve local IPv4 addresses: %s", fallback_exc)

    return list(dict.fromkeys(ips))


def _agent_ip() -> str:
    cached = str(getattr(shared_state, "AGENT_IP_CACHE", "")).strip()
    if cached and cached not in {"Loading...", "Unknown", "-", "None"}:
        return cached
    local_ips = _collect_raw_ipv4_addresses()
    if local_ips:
        return local_ips[0]
    return "127.0.0.1"


def _collect_ipv4_addresses() -> list[str]:
    ips = _collect_raw_ipv4_addresses()
    primary_ip = _agent_ip()
    if primary_ip not in {"", "Loading...", "Unknown", "-", "None"}:
        ips.insert(0, primary_ip)

    return list(dict.fromkeys(ips))


async def _ensure_generated_favicons() -> None:
    fav_dir = Path(BASE_DIR) / "core" / "static" / "favicons"
    required_files = [
        fav_dir / "site.webmanifest",
        fav_dir / "favicon.ico",
        fav_dir / "favicon-16x16.png",
        fav_dir / "favicon-32x32.png",
    ]
    if all(path.exists() for path in required_files):
        return

    web_meta = getattr(current_config, "WEB_METADATA", {})
    favicon_source = str(web_meta.get("favicon", "")).strip()
    source: str | None = None

    if favicon_source.startswith(("http://", "https://", "data:image")):
        source = favicon_source
    else:
        fallback_candidates = [
            Path(BASE_DIR) / "assets" / "web_1.png",
            Path(BASE_DIR) / "assets" / "bot_1.png",
        ]
        for candidate in fallback_candidates:
            if candidate.exists():
                source = str(candidate)
                break

    if source:
        await asyncio.to_thread(generate_favicons, source, str(fav_dir))


def _resolve_login_logo_icon(web_meta: dict[str, Any]) -> str:
    """Return the PWA favicon URL when present, otherwise empty string for the default icon."""
    fav_dir = Path(BASE_DIR) / "core" / "static" / "favicons"
    for filename, url_path in (
        ("android-chrome-192x192.png", "/static/favicons/android-chrome-192x192.png"),
        ("apple-touch-icon.png", "/static/favicons/apple-touch-icon.png"),
        ("favicon-32x32.png", "/static/favicons/favicon-32x32.png"),
    ):
        if (fav_dir / filename).is_file():
            return f"{url_path}?v={CACHE_VER}"

    raw_favicon = str(web_meta.get("favicon", "")).strip()
    if raw_favicon and raw_favicon != "/static/favicon.ico" and raw_favicon.startswith(
        ("http://", "https://", "data:image/", "/")
    ):
        return raw_favicon
    return ""


_SHELL_TEMPLATES: Final[frozenset[str]] = frozenset({
    "dashboard.html",
    "nodes_monitor.html",
    "settings.html",
    "operations.html",
})


def _build_role_badge_html(user: dict[str, Any] | None, lang: str) -> str:
    if not user:
        return ""
    role = str(user.get("role", ROLE_USER))
    if _is_root(user):
        return (
            '<span class="role-badge-owner inline-flex px-2 py-0.5 rounded text-[10px] border uppercase font-bold">'
            f'{_("web_role_owner", lang)}</span>'
        )
    if role == "admins":
        return (
            '<span class="role-badge-admin inline-flex px-2 py-0.5 rounded text-[10px] border uppercase font-bold">'
            f'{_("web_role_admins", lang)}</span>'
        )
    return (
        '<span class="role-badge-user inline-flex px-2 py-0.5 rounded text-[10px] border uppercase font-bold">'
        f'{_("web_role_users", lang)}</span>'
    )


def _enrich_shell_context(template_name: str, context: dict[str, Any], request: web.Request) -> None:
    if template_name not in _SHELL_TEMPLATES:
        return
    lang = context.get("lang") or DEFAULT_LANGUAGE
    user: dict[str, Any] | None = None
    try:
        user = web_auth.get_current_user(request)
    except Exception:
        user = None

    clean_version = APP_VERSION.lstrip("v")
    display_version = f"v{clean_version}"

    context.setdefault("web_brand_name", TG_BOT_NAME)
    context.setdefault("web_version", display_version)
    context.setdefault("cache_ver", CACHE_VER)
    context.setdefault("pwa_version", getattr(current_config, "INSTALLED_VERSION", display_version) or display_version)
    context.setdefault("user_name", (user or {}).get("first_name", "User"))
    context.setdefault("user_avatar", _get_avatar_html(user) if user else "")
    context.setdefault("is_main_admin", _is_root(user) if user else (context.get("panel_owner") == "true"))
    context.setdefault("user_is_admin", _is_admin(user) if user else False)
    if "role_badge" not in context:
        context["role_badge"] = _build_role_badge_html(user, lang)

    shell_i18n_defaults = {
        "web_notifications_title": _("web_notifications_title", lang),
        "web_clear_notifications": _("web_clear_notifications", lang),
        "web_logout": _("web_logout", lang),
        "web_edit_ui": _("web_edit_ui", lang),
        "web_vnc_terminal_title": _("web_vnc_terminal_title", lang),
        "web_vnc_select_server": _("web_vnc_select_server", lang),
        "web_copy_ip": _("web_copy_ip", lang),
        "web_terminal_btn": _("web_terminal_btn", lang),
        "web_dashboard_title": _("web_dashboard_title", lang),
        "web_monitor_title": _("web_nodes_monitor_title", lang),
        "web_settings_page_title": _("web_settings_page_title", lang),
    }
    for key, val in shell_i18n_defaults.items():
        context.setdefault(key, val)

    is_ru = str(lang).lower().startswith("ru")
    context.setdefault("shell_nav_dashboard", "Дашборд" if is_ru else "Dashboard")
    context.setdefault("shell_nav_nodes", "Ноды" if is_ru else "Nodes")
    context.setdefault("shell_nav_operations", "Операции" if is_ru else "Operations")
    context.setdefault("shell_search_placeholder", "Поиск по панели..." if is_ru else "Search panel...")

    if template_name == "dashboard.html":
        context.setdefault("breadcrumb_section", "Дашборд" if is_ru else "Dashboard")
        context.setdefault("breadcrumb_sub", "Обзор" if is_ru else "Overview")
    elif template_name == "nodes_monitor.html":
        context.setdefault("breadcrumb_section", "Ноды" if is_ru else "Nodes")
        context.setdefault("breadcrumb_sub", "Мониторинг" if is_ru else "Monitoring")
    elif template_name == "settings.html":
        context.setdefault("breadcrumb_section", "Система" if is_ru else "System")
        context.setdefault("breadcrumb_sub", "Настройки" if is_ru else "Settings")
    elif template_name == "operations.html":
        context.setdefault("breadcrumb_section", "Ноды" if is_ru else "Nodes")
        context.setdefault("breadcrumb_sub", "Операции" if is_ru else "Operations")


def _render_html_response(template_name: str, context: dict[str, Any], request: web.Request) -> web.Response:
    lang = context.get("lang") or DEFAULT_LANGUAGE
    shared_defaults = {
        "web_theme_label": "web_theme_label",
        "web_vibration_label": "web_vibration_label",
        "web_screenshot_mode": "web_screenshot_mode",
        "web_screenshot_mode_hint": "web_screenshot_mode_hint",
        "web_screenshot_mode_enabled": "web_screenshot_mode_enabled",
        "web_screenshot_mode_disabled": "web_screenshot_mode_disabled",
        "web_haptics_unsupported": "web_haptics_unsupported",
        "web_toggle_perf_mode": "web_toggle_perf_mode",
        "web_toggle_a11y_mode": "web_toggle_a11y_mode",
        "web_toggle_holiday_mode": "web_toggle_holiday_mode",
    }
    for key, i18n_key in shared_defaults.items():
        if key not in context:
            context[key] = _(i18n_key, lang)

    _enrich_shell_context(template_name, context, request)

    template = JINJA_ENV.get_template(template_name)
    response = web.Response(text=template.render(**context), content_type="text/html")
    if hasattr(web_auth, "_set_csrf_cookie"):
        web_auth._set_csrf_cookie(response, request)
    return response


def _alerts_for_web(alerts: dict[str, Any], nodes: dict[str, dict[str, Any]]) -> dict[str, Any]:
    public_alerts = {
        key: value for key, value in alerts.items()
        if not key.startswith("node_") or key in {"node_resources", "node_logins"}
    }
    for node in nodes.values():
        for alert_type in ("downtime", "node_resources", "node_logins"):
            key = f"node_{node['id']}_{alert_type}"
            if key in alerts:
                public_alerts[key] = alerts[key]
    return public_alerts


def _build_api_root_notice() -> web.Response:
    return web.json_response(
        {
            "status": "info",
            "message": (
                "Это обычный HTTP/HTTPS-запрос. Базовый путь /api не отдает метрики или потоковые данные напрямую."
            ),
            "usage": "Используйте документированные endpoints из README.md и ARCHITECTURE.md.",
            "routes": {
                "auth": "/api/login/*, /api/auth/*, /api/sessions/*",
                "nodes": "/api/heartbeat, /api/nodes/*",
                "system": "/api/logs/*, /api/settings/*, /api/update/*, /api/notifications/*",
                "services": "/api/services*",
                "streaming": "/api/events*",
                "terminal": "/api/terminal/*",
            },
            "note": "SSE endpoints require Accept: text/event-stream. WebSocket endpoint requires Upgrade: websocket.",
        }
    )


@routes.get("/api")
async def handle_api_root_no_slash(request: web.Request) -> web.StreamResponse:
    return _build_api_root_notice()


@routes.get("/api/")
async def handle_api_root(request: web.Request) -> web.StreamResponse:
    return _build_api_root_notice()


@routes.get("/site.webmanifest")
async def handle_manifest(request: web.Request) -> web.StreamResponse:
    await _ensure_generated_favicons()

    manifest_path = Path(BASE_DIR) / "core" / "static" / "favicons" / "site.webmanifest"
    if manifest_path.exists():
        return web.FileResponse(manifest_path)

    manifest = {
        "name": TG_BOT_NAME,
        "short_name": TG_BOT_NAME,
        "start_url": "/",
        "display": "standalone",
        "background_color": "#0f172a",
        "theme_color": "#0f172a",
        "icons": [],
    }
    return web.json_response(manifest, content_type="application/manifest+json")


@routes.get("/sw.js")
async def handle_service_worker(request: web.Request) -> web.StreamResponse:
    sw_path = Path(BASE_DIR) / "core" / "static" / "js" / "sw.js"
    if sw_path.exists():
        response = web.FileResponse(sw_path)
        response.headers["Content-Type"] = "application/javascript; charset=utf-8"
        response.headers["Service-Worker-Allowed"] = "/"
        response.headers["Cache-Control"] = "no-cache"
        return response
    return web.Response(text="// Service Worker not found", status=404, content_type="application/javascript")


@routes.get("/api/agent/ipv4")
async def handle_agent_ipv4(request: web.Request) -> web.StreamResponse:
    return await agent_address_response(request, 4, _collect_ipv4_addresses, _agent_ip)


@routes.get("/api/agent/ipv6")
async def handle_agent_ipv6(request: web.Request) -> web.StreamResponse:
    return await agent_address_response(request, 6, collect_ipv6_addresses)


@routes.get("/terminal")
async def handle_terminal_page(request: web.Request) -> web.StreamResponse:
    user = web_auth.get_current_user(request)
    if not user:
        had_cookie = bool(request.cookies.get(web_auth.COOKIE_NAME))
        raise web.HTTPFound("/login?expired=1" if had_cookie else "/login")
    if not _is_admin(user):
        raise web.HTTPFound("/")

    lang = get_user_lang(int(user["id"]))
    prefill_ip = request.query.get("ip", "").strip()
    if not prefill_ip or prefill_ip in {"Loading...", "Unknown", "-", "None"}:
        prefill_ip = _agent_ip()
    custom_title = getattr(current_config, "WEB_METADATA", {}).get("title", "")
    page_title = custom_title if custom_title else f"{_('web_terminal_title', lang)} - {TG_BOT_NAME}"

    context = {
        "lang": lang,
        "web_title": page_title,
        "web_brand_name": TG_BOT_NAME,
        "web_version": APP_VERSION,
        "web_settings_button": _("web_settings_button", lang),
        "web_help_hotkeys": _("web_help_hotkeys", lang),
        "web_terminal_title": _("web_terminal_title", lang),
        "web_terminal_ip": _("web_terminal_ip", lang),
        "web_terminal_user": _("web_terminal_user", lang),
        "web_terminal_pass": _("web_terminal_pass", lang),
        "web_terminal_connect": _("web_terminal_connect", lang),
        "web_terminal_disconnect": _("web_terminal_disconnect", lang),
        "web_terminal_port": _("web_terminal_port", lang),
        "web_terminal_auth_method": _("web_terminal_auth_method", lang),
        "web_terminal_password_auth": _("web_terminal_password_auth", lang),
        "web_terminal_key_auth": _("web_terminal_key_auth", lang),
        "web_terminal_key": _("web_terminal_key", lang),
        "web_terminal_key_select": _("web_terminal_key_select", lang),
        "web_terminal_passphrase": _("web_terminal_passphrase", lang),
        "web_terminal_passphrase_title": _("web_terminal_passphrase_title", lang),
        "web_terminal_passphrase_desc": _("web_terminal_passphrase_desc", lang),
        "web_terminal_passphrase_submit": _("web_terminal_passphrase_submit", lang),
        "web_terminal_passphrase_set": _("web_terminal_passphrase_set", lang),
        "web_terminal_passphrase_clear": _("web_terminal_passphrase_clear", lang),
        "modal_btn_cancel": _("modal_btn_cancel", lang),
        "web_terminal_remember": _("web_terminal_remember", lang),
        "web_terminal_status_disconnected": _("web_terminal_status_disconnected", lang),
        "web_terminal_status_connecting": _("web_terminal_status_connecting", lang),
        "web_terminal_status_connected": _("web_terminal_status_connected", lang),
        "web_terminal_error": _("web_terminal_error", lang),
        "web_terminal_copy": _("web_terminal_copy", lang),
        "web_terminal_cut": _("web_terminal_cut", lang),
        "web_terminal_paste": _("web_terminal_paste", lang),
        "web_hotkey_rmb": _("web_hotkey_rmb", lang),
        "web_hotkey_context_menu": _("web_hotkey_context_menu", lang),
        "web_btn_got_it": _("web_btn_got_it", lang),
        "web_optional": _("web_optional", lang),
        "web_toggle_visibility": _("web_toggle_visibility", lang),
        "web_terminal_banner": _("web_terminal_banner", lang),
        "web_terminal_welcome_hint": _("web_terminal_welcome_hint", lang),
        "web_terminal_connecting_to": _("web_terminal_connecting_to", lang),
        "web_terminal_connection_closed": _("web_terminal_connection_closed", lang),
        "web_terminal_err_ws": _("web_terminal_err_ws", lang),
        "web_terminal_err_ws_short": _("web_terminal_err_ws_short", lang),
        "web_terminal_err_invalid_ip": _("web_terminal_err_invalid_ip", lang),
        "web_terminal_err_invalid_user": _("web_terminal_err_invalid_user", lang),
        "web_terminal_err_missing_host_user": _("web_terminal_err_missing_host_user", lang),
        "web_terminal_err_access_denied": _("web_terminal_err_access_denied", lang),
        "web_terminal_err_invalid_key": _("web_terminal_err_invalid_key", lang),
        "web_terminal_err_bcrypt_required": _("web_terminal_err_bcrypt_required", lang),
        "web_terminal_err_passphrase_required": _("web_terminal_err_passphrase_required", lang),
        "web_terminal_passphrase_placeholder": _("web_terminal_passphrase_placeholder", lang),
        "web_terminal_unit_hour": _("web_terminal_unit_hour", lang),
        "web_terminal_unit_min": _("web_terminal_unit_min", lang),
        "asset_ver": ASSET_VER,
        "prefill_ip": prefill_ip,
    }

    return _render_html_response("terminal.html", context, request)


@routes.get("/")
async def handle_dashboard(request: web.Request) -> web.StreamResponse:
    user = web_auth.get_current_user(request)
    if not user:
        had_cookie = bool(request.cookies.get(web_auth.COOKIE_NAME))
        raise web.HTTPFound("/login?expired=1" if had_cookie else "/login")

    if web_auth.is_default_password_active(int(user["id"])):
        token = secrets.token_urlsafe(32)
        web_auth.RESET_TOKENS[token] = {"ts": time.time(), "user_id": int(user["id"])}
        raise web.HTTPFound(f"/reset_password?token={token}")

    user_id = int(user["id"])
    lang = get_user_lang(user_id)
    web_meta = getattr(current_config, "WEB_METADATA", {})
    meta_locked = web_meta.get("locked", False)
    custom_title = web_meta.get("title", "")
    page_title = custom_title if custom_title else f"{_('web_dashboard_title', lang)} - {TG_BOT_NAME}"

    all_nodes = await nodes_db.get_all_nodes()
    nodes_count = len(all_nodes)
    active_nodes = sum(
        1 for node in all_nodes.values() if time.time() - node.get("last_seen", 0) < current_config.NODE_OFFLINE_TIMEOUT
    )

    role = str(user.get("role", ROLE_USER))
    is_main_admin = _is_root(user)
    is_admin = _is_admin(user)

    if is_main_admin:
        role_text = _("web_role_owner", lang)
        role_badge_html = (
            '<span class="role-badge-owner inline-flex px-2 py-0.5 rounded text-[10px] border uppercase font-bold">'
            f'{role_text}</span>'
        )
    elif role == "admins":
        role_text = _("web_role_admins", lang)
        role_badge_html = (
            '<span class="role-badge-admin inline-flex px-2 py-0.5 rounded text-[10px] border uppercase font-bold">'
            f'{role_text}</span>'
        )
    else:
        role_text = _("web_role_users", lang)
        role_badge_html = (
            '<span class="role-badge-user inline-flex px-2 py-0.5 rounded text-[10px] border uppercase font-bold">'
            f'{role_text}</span>'
        )

    node_action_btn = ""
    settings_btn = ""
    if is_main_admin:
        node_action_btn = (
            """<button onclick="openAddNodeModal()" class="inline-flex items-center gap-2 py-1.5 px-3 rounded-lg """
            """bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold transition shadow-lg shadow-blue-500/"""
            """20"><svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path """
            """stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 6v6m0 0v6m0-6h6m-6 0H6"></"""
            f"""path></svg>{_("web_add_node_section", lang)}</button>"""
        )

    if is_admin:
        settings_btn = (
            '<a href="/settings" rel="nofollow" class="flex items-center justify-center w-8 h-8 rounded-lg '
            'hover:bg-black/5 dark:hover:bg-white/10 transition text-gray-600 dark:text-gray-400" title="'
            f'{_("web_settings_button", lang)}"><svg xmlns="http://www.w3.org/2000/svg" class="h-5 w-5" fill="none" '
            'viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" '
            'stroke-width="2" d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 '
            '3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 '
            '2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 '
            '1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 '
            '00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 '
            '2.37-2.37.996.608 2.296.07 2.572-1.065z" /><path stroke-linecap="round" stroke-linejoin="round" '
            'stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" /></svg></a>'
        )

    clean_version = APP_VERSION.lstrip("v")
    display_version = f"v{clean_version}"

    vnc_nodes = [{"name": _("web_notif_global_group_agent", lang), "ip": _agent_ip()}]
    for node_token, node in all_nodes.items():
        ip = node.get("ip", "")
        if ip:
            vnc_nodes.append({"name": node.get("name", "Unknown"), "ip": ip})

    from modules import traffic as traffic_module
    can_reset = traffic_module.can_reset_traffic() and is_main_admin

    from core.config import get_bot_config
    mb_config = await get_bot_config("master_billing") or {}
    master_billing_json = json.dumps(mb_config)

    context = {
        "lang": lang,
        "master_billing_json": master_billing_json,
        "web_title": page_title,
        "web_favicon": web_meta.get("favicon", "/static/favicon.ico"),
        "web_meta_desc": web_meta.get("description", ""),
        "web_meta_keywords": web_meta.get("keywords", ""),
        "meta_locked": meta_locked,
        "web_toggle_perf_mode": _("web_toggle_perf_mode", lang),
        "web_toggle_a11y_mode": _("web_toggle_a11y_mode", lang),
        "web_toggle_holiday_mode": _("web_toggle_holiday_mode", lang),
        "web_edit_ui": _("web_edit_ui", lang),
        "web_terminal_btn": _("web_terminal_btn", lang),
        "web_vnc_terminal_title": _("web_vnc_terminal_title", lang),
        "web_brand_name": TG_BOT_NAME,
        "web_version": display_version,
        "pwa_version": getattr(current_config, "INSTALLED_VERSION", display_version) or display_version,
        "role_badge": role_badge_html,
        "vnc_nodes": vnc_nodes,
        "web_vnc_select_server": _("web_vnc_select_server", lang),
        "cache_ver": CACHE_VER,
        "web_dashboard_title": _("web_dashboard_title", lang),
        "user_avatar": _get_avatar_html(user),
        "user_name": user.get("first_name", "User"),
        "nodes_count": str(nodes_count),
        "active_nodes": str(active_nodes),
        "web_agent_stats_title": _("web_agent_stats_title", lang),
        "agent_ip": encrypt_for_web(_agent_ip()),
        "web_traffic_total": _("web_traffic_total", lang),
        "web_ips_title": _("web_ips_title", lang),
        "web_source_ip": _("web_source_ip", lang),
        "web_additional_ips": _("web_additional_ips", lang),
        "web_no_additional_ips": _("web_no_additional_ips", lang),
        "web_failed_to_load": _("web_failed_to_load", lang),
        "web_uptime": _("web_uptime", lang),
        "web_server_uptime": _("web_server_uptime", lang),
        "web_availability": _("web_availability", lang),
        "web_cpu": _("web_cpu", lang),
        "web_ram": _("web_ram", lang),
        "web_services_title": _("web_services_title", lang),
        "web_services_empty": _("web_services_empty", lang),
        "web_services_btn_start": _("web_services_btn_start", lang),
        "web_services_btn_stop": _("web_services_btn_stop", lang),
        "web_services_btn_restart": _("web_services_btn_restart", lang),
        "web_services_edit_title": _("web_services_edit_title", lang),
        "web_services_search": _("web_services_search", lang),
        "web_services_info_title": _("web_services_info_title", lang),
        "web_services_info_loading": _("web_services_info_loading", lang),
        "web_disk": _("web_disk", lang),
        "web_rx": _("web_rx", lang),
        "web_tx": _("web_tx", lang),
        "web_download": _("web_download", lang),
        "web_upload": _("web_upload", lang),
        "web_node_mgmt_title": _("web_node_mgmt_title", lang),
        "web_monitor_btn": _("web_monitor_btn", lang),
        "web_monitor_title": _("web_monitor_title", lang),
        **_i18n_bundle(_SHARED_UI_PREFS_I18N_KEYS, lang),
        "web_nodes_monitor_filter_sort_name": _("web_nodes_monitor_filter_sort_name", lang),
        "web_nodes_monitor_filter_sort_ping": _("web_nodes_monitor_filter_sort_ping", lang),
        "web_nodes_monitor_filter_sort_custom": _("web_nodes_monitor_filter_sort_custom", lang),
        "web_logs_title": _("web_logs_title", lang),
        "web_logs_footer": _("web_logs_footer", lang),
        "web_loading": _("web_loading", lang),
        "web_log_connecting": _("web_log_connecting", lang),
        "web_nodes_loading": _("web_nodes_loading", lang),
        "web_logs_btn_bot": _("web_logs_btn_bot", lang),
        "web_logs_btn_sys": _("web_logs_btn_sys", lang),
        "web_logs_btn_bot_short": _("web_logs_btn_bot_short", lang),
        "web_logs_btn_sys_short": _("web_logs_btn_sys_short", lang),
        "web_logs_add_service": _("web_logs_add_service", lang),
        "web_logs_close_service": _("web_logs_close_service", lang),
        "web_logs_sources_title": _("web_logs_sources_title", lang),
        "web_logs_tracked_services": _("web_logs_tracked_services", lang),
        "web_logs_search_placeholder": _("web_logs_search_placeholder", lang),
        "node_action_btn": node_action_btn,
        "settings_btn": settings_btn,
        "web_footer_powered": _("web_footer_powered", lang),
        "web_hint_cpu_usage": _("web_hint_cpu_usage", lang),
        "web_hint_ram_usage": _("web_hint_ram_usage", lang),
        "web_hint_disk_usage": _("web_hint_disk_usage", lang),
        "web_hint_traffic_in": _("web_hint_traffic_in", lang),
        "web_hint_traffic_out": _("web_hint_traffic_out", lang),
        "web_add_node_section": _("web_add_node_section", lang),
        "web_node_name_placeholder": _("web_node_name_placeholder", lang),
        "web_create_btn": _("web_create_btn", lang),
        "web_node_token": _("web_node_token", lang),
        "web_node_cmd": _("web_node_cmd", lang),
        "web_copied": _("web_copied", lang),
        "web_copy_ip": _("web_copy_ip", lang),
        "web_resources_chart": _("web_resources_chart", lang),
        "web_network_chart": _("web_network_chart", lang),
        "web_node_id_label": _("web_node_id_label", lang),
        "web_stats_total": _("web_stats_total", lang),
        "web_stats_active": _("web_stats_active", lang),
        "web_notifications_title": _("web_notifications_title", lang),
        "web_clear_notifications": _("web_clear_notifications", lang),
        "web_node_details_title": _("web_node_details_title", lang),
        "web_clear_logs_btn": _("web_clear_logs_btn", lang),
        "web_logout": _("web_logout", lang),
        "web_access_denied": _("web_access_denied", lang),
        "web_logs_protected_desc": _("web_logs_protected_desc", lang),
        "web_node_last_seen_label": _("web_node_last_seen", lang),
        "web_node_traffic": _("web_node_traffic", lang),
        "web_node_speed": _("web_node_speed", lang),
        "web_traffic_in": _("web_nodes_monitor_traffic_in", lang),
        "web_traffic_out": _("web_nodes_monitor_traffic_out", lang),
        "web_reset_traffic_btn": _("web_reset_traffic_btn", lang),
        "web_reset_uptime": _("web_reset_uptime", lang),
        "user_role_js": build_user_role_js(role, user_id),
        "user_role": role,
        "user_role_level": get_role_level(user_id),
        "is_main_admin": is_main_admin,
        "panel_web_key": get_web_key(),
        "panel_role": role,
        "panel_owner": "true" if is_main_admin else "false",
        "global_ping_mode": getattr(current_config, "PING_MODE", "http"),
        "user_is_admin": _is_admin(user),
        "reset_allowed": can_reset,
        "web_search_placeholder": _("web_search_placeholder", lang),
        "config_json": json.dumps({
            "cpu_threshold": float(current_config.CPU_THRESHOLD),
            "ram_threshold": float(current_config.RAM_THRESHOLD),
            "disk_threshold": float(current_config.DISK_THRESHOLD),
        }),
        "i18n_json": json.dumps({
            **_i18n_bundle(_SHARED_PANEL_JS_KEYS + _DASHBOARD_JS_KEYS, lang),
            "web_cpu": _("web_cpu", lang),
            "web_ram": _("web_ram", lang),
            "web_no_nodes": _("web_no_nodes", lang),
            "web_chart_range_title": _("web_chart_range_title", lang),
            "web_chart_range_minutes": _("web_chart_range_minutes", lang),
            "web_chart_range_hours": _("web_chart_range_hours", lang),
            "web_chart_range_days": _("web_chart_range_days", lang),
            "web_chart_range_live": _("web_chart_range_live", lang),
            "web_chart_range_no_data": _("web_chart_range_no_data", lang),
            "web_chart_range_step": _("web_chart_range_step", lang),
            "web_chart_interface": _("web_chart_interface", lang),
            "web_chart_all_interfaces": _("web_chart_all_interfaces", lang),
            "web_chart_interval_peak": _("web_chart_interval_peak", lang),
            "web_chart_expand": _("web_chart_expand", lang),
            "web_chart_collapse": _("web_chart_collapse", lang),
            "unit_minute_short": _("unit_minute_short", lang),
            "unit_hour_short": _("unit_hour_short", lang),
            "unit_day_short": _("unit_day_short", lang),
            "web_loading": _("web_loading", lang),
            "web_error": _("web_error", lang, error=""),
            "web_conn_error": _("web_conn_error", lang, error=""),
            "web_log_empty": _("web_log_empty", lang),
            "web_logs_add_service": _("web_logs_add_service", lang),
            "web_logs_close_service": _("web_logs_close_service", lang),
            "web_logs_select_service": _("web_logs_select_service", lang),
            "web_logs_no_tracked": _("web_logs_no_tracked", lang),
            "web_logs_search_empty": _("web_logs_search_empty", lang),
            "web_logs_did_you_mean": _("web_logs_did_you_mean", lang),
            "web_logs_no_running": _("web_logs_no_running", lang),
            "web_logs_no_services": _("web_logs_no_services", lang),
            "web_logs_loading_services": _("web_logs_loading_services", lang),
            "web_logs_services_error": _("web_logs_services_error", lang),
            "web_access_denied": _("web_access_denied", lang),
            "web_copied": _("web_copied", lang),
            "web_copy_ip": _("web_copy_ip", lang),
            "web_no_notifications": _("web_no_notifications", lang),
            "web_notif_source_agent": _("web_notif_source_agent", lang),
            "web_notif_source_node": _("web_notif_source_node", lang),
            "web_clear_notifications": _("web_clear_notifications", lang),
            "web_notifications_cleared": _("web_notifications_cleared", lang),
            "web_billing_modal_title": _("web_billing_modal_title", lang),
            "web_billing_amount": _("web_billing_amount", lang),
            "web_billing_date": _("web_billing_date", lang),
            "web_billing_days_left": _("web_billing_days_left", lang),
            "web_billing_expired": _("web_billing_expired", lang),
            "web_billing_not_set": _("web_billing_not_set", lang),
            "web_billing_bot_hint": _("web_billing_bot_hint", lang),
            "web_billing_badge_days": _("web_billing_badge_days", lang),
            "web_billing_badge_days_short": _("web_billing_badge_days_short", lang),
            "web_billing_active_days": _("web_billing_active_days", lang),
            "web_billing_status_expired": _("web_billing_status_expired", lang),
            "web_billing_status": _("web_billing_status", lang),
            "modal_title_alert": _("modal_title_alert", lang),
            "modal_title_confirm": _("modal_title_confirm", lang),
            "web_clear_notif_confirm": _("web_clear_notifications", lang) + "?",
            "modal_btn_ok": _("modal_btn_ok", lang),
            "modal_btn_cancel": _("modal_btn_cancel", lang),
            "web_time_d": _("unit_day_short", lang),
            "web_time_h": _("unit_hour_short", lang),
            "web_time_m": _("unit_minute_short", lang),
            "unit_bytes": _("unit_bytes", lang),
            "unit_kb": _("unit_kb", lang),
            "unit_mb": _("unit_mb", lang),
            "unit_gb": _("unit_gb", lang),
            "unit_tb": _("unit_tb", lang),
            "unit_pb": _("unit_pb", lang),
            "unit_kib": _("unit_kib", lang),
            "unit_mib": _("unit_mib", lang),
            "unit_gib": _("unit_gib", lang),
            "unit_tib": _("unit_tib", lang),
            "unit_pib": _("unit_pib", lang),
            "unit_kbps": _("unit_kbps", lang),
            "unit_mbps": _("unit_mbps", lang),
            "unit_gbps": _("unit_gbps", lang),
            "web_haptics_on": _("web_haptics_on", lang),
            "web_haptics_off": _("web_haptics_off", lang),
            "web_haptics_unsupported": _("web_haptics_unsupported", lang),
            "web_search_nothing_found": _("web_search_nothing_found", lang),
            "web_node_modal_loading": _("web_node_modal_loading", lang),
            "web_node_status_online": _("web_node_status_online", lang),
            "web_node_last_seen": _("web_node_last_seen", lang),
            "web_node_traffic": _("web_node_traffic", lang),
            "web_nodes_monitor_current_uptime": _("web_nodes_monitor_current_uptime", lang),
            "web_nodes_monitor_last_outage": _("web_nodes_monitor_last_outage", lang),
            "web_nodes_monitor_last_reboot": _("web_nodes_monitor_last_reboot", lang),
            "web_nodes_monitor_total_uptime": _("web_nodes_monitor_total_uptime", lang),
            "web_nodes_monitor_total_downtime": _("web_nodes_monitor_total_downtime", lang),
            "web_nodes_monitor_internet_downtime": _("web_nodes_monitor_internet_downtime", lang),
            "web_nodes_monitor_physical_downtime": _("web_nodes_monitor_physical_downtime", lang),
            "web_nodes_monitor_outage_pending": _("web_nodes_monitor_outage_pending", lang),
            "web_nodes_monitor_outage_rebooting": _("web_nodes_monitor_outage_rebooting", lang),
            "web_avail_header": _("web_avail_header", lang),
            "web_avail_status": _("web_avail_status", lang),
            "web_avail_online": _("web_avail_online", lang),
            "web_avail_offline": _("web_avail_offline", lang),
            "web_agent_uptime_os": _("web_agent_uptime_os", lang),
            "web_agent_downtime": _("web_agent_downtime", lang),
            "web_server_uptime": _("web_server_uptime", lang),
            "web_availability": _("web_availability", lang),
            "web_uptime_7d_ago": _("web_uptime_7d_ago", lang),
            "web_uptime_today": _("web_uptime_today", lang),
            "web_uptime_interval_6h": _("web_uptime_interval_6h", lang),
            "web_label_cpu": _("web_label_cpu", lang),
            "web_label_ram": _("web_label_ram", lang),
            "web_label_disk": _("web_label_disk", lang),
            "web_label_status": _("web_label_status", lang),
            "web_label_rx": _("web_label_rx", lang),
            "web_label_ping": _("web_label_ping", lang),
            "web_label_tx": _("web_label_tx", lang),
            "modal_title_info": _("web_node_details_title", lang),
            "web_click_copy": _("web_click_copy", lang),
            "web_top_cpu": _("web_top_cpu", lang),
            "web_top_ram": _("web_top_ram", lang),
            "web_top_disk": _("web_top_disk", lang),
            "web_uptime_since": _("web_uptime_since", lang),
            "web_uptime_pulse": _("web_uptime_pulse", lang),
            "web_unit_per_sec": _("web_unit_per_sec", lang),
            "web_hint_traffic_in": _("web_hint_traffic_in", lang),
            "web_hint_traffic_out": _("web_hint_traffic_out", lang),
            "web_hint_uptime_bot_uptime": _("web_hint_uptime_bot_uptime", lang),
            "web_hint_uptime_bot_started": _("web_hint_uptime_bot_started", lang),
            "web_log_connecting": _("web_log_connecting", lang),
            "web_status_restart": _("web_status_restart", lang),
            "web_session_expired": _("web_session_expired", lang),
            "web_session_expired_desc": _("web_session_expired_desc", lang),
            "web_please_relogin": _("web_please_relogin", lang),
            "web_login_btn": _("web_login_btn", lang),
            "web_weak_conn": _("web_weak_conn", lang),
            "web_conn_problem": _("web_conn_problem", lang),
            "web_refresh_stream": _("web_refresh_stream", lang),
            "web_fatal_conn": _("web_fatal_conn", lang),
            "web_server_rebooting": _("web_server_rebooting", lang),
            "web_server_rebooting_desc": _("web_server_rebooting_desc", lang),
            "web_server_restored": _("web_server_restored", lang),
            "web_panel_unreachable": _("web_panel_unreachable", lang),
            "web_panel_unreachable_desc": _("web_panel_unreachable_desc", lang),
            "web_client_offline": _("web_client_offline", lang),
            "web_client_offline_desc": _("web_client_offline_desc", lang),
            "web_client_online": _("web_client_online", lang),
            "web_slow_connection": _("web_slow_connection", lang),
            "web_slow_connection_desc": _("web_slow_connection_desc", lang),
            "web_check_again": _("web_check_again", lang),
            "web_reloading_page": _("web_reloading_page", lang),
            "web_perf_mode_on": _("web_perf_mode_on", lang),
            "web_perf_mode_off": _("web_perf_mode_off", lang),
            "web_a11y_mode_on": _("web_a11y_mode_on", lang),
            "web_a11y_mode_off": _("web_a11y_mode_off", lang),
            "web_toggle_holiday_mode": _("web_toggle_holiday_mode", lang),
            "web_holiday_mode_on": _("web_holiday_mode_on", lang),
            "web_holiday_mode_off": _("web_holiday_mode_off", lang),
            "web_node_rename_success": _("web_node_rename_success", lang),
            "web_node_rename_error": _("web_node_rename_error", lang),
            "web_traffic_reset_confirm": _("web_traffic_reset_confirm", lang),
            "traffic_reset_done": _("web_traffic_reset_no_emoji", lang),
            "web_logs_empty_title": _("web_logs_empty_title", lang),
            "web_logs_empty_desc": _("web_logs_empty_desc", lang),
            "web_services_confirm_start": _("web_services_confirm_start", lang),
            "web_services_confirm_stop": _("web_services_confirm_stop", lang),
            "web_services_confirm_restart": _("web_services_confirm_restart", lang),
            "web_services_error": _("web_services_error", lang),
            "web_services_request_failed": _("web_services_request_failed", lang),
            "web_services_btn_add": _("web_services_btn_add", lang),
            "web_services_btn_remove": _("web_services_btn_remove", lang),
            "web_services_none_found": _("web_services_none_found", lang),
            "web_did_you_mean": _("web_did_you_mean", lang),
            "web_results": _("web_results", lang),
            "web_services_global_results": _("web_services_global_results", lang),
            "web_services_info_title": _("web_services_info_title", lang),
            "web_services_info_name": _("web_services_info_name", lang),
            "web_services_info_type": _("web_services_info_type", lang),
            "web_services_info_status": _("web_services_info_status", lang),
            "web_services_info_desc": _("web_services_info_desc", lang),
            "web_services_info_loading": _("web_services_info_loading", lang),
            "web_services_info_no_desc": _("web_services_info_no_desc", lang),
            "web_services_status_running": _("web_services_status_running", lang),
            "web_services_status_stopped": _("web_services_status_stopped", lang),
            "web_services_status_unknown": _("web_services_status_unknown", lang),
            "modal_title_error": _("modal_title_error", lang),
            "web_reset_uptime": _("web_reset_uptime", lang),
            "web_reset_uptime_confirm": _("web_reset_uptime_confirm", lang),
            "uptime_reset_success": _("uptime_reset_success", lang),
            "web_error_short": _("web_error_short", lang),
        }, ensure_ascii=False),
    }

    context["dashboard_entry"] = web_auth.consume_dashboard_entry(request)
    return _render_html_response("dashboard.html", context, request)


@routes.get("/nodes")
async def handle_nodes_monitor_page(request: web.Request) -> web.StreamResponse:
    from ..utils import get_web_key
    user = web_auth.get_current_user(request)
    if not user:
        had_cookie = bool(request.cookies.get(web_auth.COOKIE_NAME))
        raise web.HTTPFound("/login?expired=1" if had_cookie else "/login")

    user_id = int(user["id"])
    lang = get_user_lang(user_id)
    role = str(user.get("role", ROLE_USER))
    is_admin = _is_admin(user)
    is_main_admin = _is_root(user)

    if is_main_admin:
        role_text = _("web_role_owner", lang)
        role_badge_html = (
            '<span class="role-badge-owner inline-flex px-2 py-0.5 rounded text-[10px] border uppercase font-bold">'
            f'{role_text}</span>'
        )
    elif role == "admins":
        role_text = _("web_role_admins", lang)
        role_badge_html = (
            '<span class="role-badge-admin inline-flex px-2 py-0.5 rounded text-[10px] border uppercase font-bold">'
            f'{role_text}</span>'
        )
    else:
        role_text = _("web_role_users", lang)
        role_badge_html = (
            '<span class="role-badge-user inline-flex px-2 py-0.5 rounded text-[10px] border uppercase font-bold">'
            f'{role_text}</span>'
        )

    web_meta = getattr(current_config, "WEB_METADATA", {})
    custom_title = web_meta.get("title", "")
    page_title = f"{_('web_nodes_monitor_title', lang)} - {TG_BOT_NAME}"
    if custom_title:
        page_title = f"{_('web_nodes_monitor_title', lang)} - {custom_title}"

    clean_version = APP_VERSION.lstrip("v")
    display_version = f"v{clean_version}"

    from core.config import get_bot_config
    mb_config = await get_bot_config("master_billing") or {}

    all_nodes = await nodes_db.get_all_nodes()
    vnc_nodes = [{"name": _("web_notif_global_group_agent", lang), "ip": _agent_ip()}]
    for node_token, node in all_nodes.items():
        ip = str(node.get("ip", "")).strip()
        if ip and ip not in {"Unknown", "Loading...", "-"}:
            vnc_nodes.append({"name": node.get("name", "Unknown"), "ip": ip})

    settings_btn = ""
    if is_admin:
        settings_btn = (
            '<a href="/settings?return_to=/nodes" rel="nofollow" class="flex items-center justify-center w-8 h-8 '
            'rounded-lg hover:bg-black/5 dark:hover:bg-white/10 transition text-gray-600 dark:text-gray-400" title="'
            f'{_("web_settings_button", lang)}"><svg xmlns="http://www.w3.org/2000/svg" class="h-5 w-5" fill="none" '
            'viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" '
            'stroke-width="2" d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 '
            '3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 '
            '2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 '
            '1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 '
            '00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 '
            '2.37-2.37.996.608 2.296.07 2.572-1.065z" /><path stroke-linecap="round" stroke-linejoin="round" '
            'stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" /></svg></a>'
        )

    context = {
        "lang": lang,
        "web_title": page_title,
        "web_version": display_version,
        "pwa_version": getattr(current_config, "INSTALLED_VERSION", display_version) or display_version,
        "cache_ver": CACHE_VER,
        "user_avatar": _get_avatar_html(user),
        "user_name": user.get("first_name", "User"),
        "user_role_js": build_user_role_js(role, user_id),
        "user_role_level": get_role_level(user_id),
        "user_is_admin": is_admin,
        "panel_web_key": get_web_key(), "panel_role": role,
        "panel_owner": "true" if is_main_admin else "false",
        "role_badge": role_badge_html,
        "vnc_nodes": vnc_nodes,
        "web_vnc_select_server": _("web_vnc_select_server", lang),
        "web_terminal_btn": _("web_terminal_btn", lang),
        "web_vnc_terminal_title": _("web_vnc_terminal_title", lang),
        "web_monitor_title": _("web_nodes_monitor_title", lang),
        "web_mass_actions": _("web_nodes_monitor_mass_actions", lang),
        "web_select_all": _("web_nodes_monitor_select_all", lang),
        "web_mass_selftest": _("web_nodes_monitor_mass_selftest", lang),
        "web_mass_reboot": _("web_nodes_monitor_mass_reboot", lang),
        "val_ping_mode": getattr(current_config, "PING_MODE", "http"),
        "val_ping_target": getattr(current_config, "PING_TARGET", "google"),
        "master_billing_json": json.dumps(mb_config),
        "web_refresh": _("web_refresh", lang),
        "web_search_placeholder": _("web_nodes_monitor_search", lang),
        "web_filter_all": _("web_nodes_monitor_filter_all", lang),
        "web_filter_online": _("web_nodes_monitor_filter_online", lang),
        "web_filter_offline": _("web_nodes_monitor_filter_offline", lang),
        "web_filter_restarting": _("web_nodes_monitor_filter_restarting", lang),
        "web_filter_btn": _("web_nodes_monitor_filter_btn", lang),
        "web_filter_title": _("web_nodes_monitor_filter_title", lang),
        **_i18n_bundle(_SHARED_UI_PREFS_I18N_KEYS, lang),
        "web_filter_status": _("web_nodes_monitor_filter_status", lang),
        "web_filter_cpu_load": _("web_nodes_monitor_filter_cpu_load", lang),
        "web_filter_high": _("web_nodes_monitor_filter_high", lang),
        "web_filter_medium": _("web_nodes_monitor_filter_medium", lang),
        "web_filter_low": _("web_nodes_monitor_filter_low", lang),
        "web_nodes_monitor_filter_sort_by": _("web_nodes_monitor_filter_sort_by", lang),
        "web_nodes_monitor_filter_sort_name": _("web_nodes_monitor_filter_sort_name", lang),
        "web_nodes_monitor_filter_sort_cpu": _("web_nodes_monitor_filter_sort_cpu", lang),
        "web_nodes_monitor_filter_sort_ram": _("web_nodes_monitor_filter_sort_ram", lang),
        "web_nodes_monitor_filter_sort_ping": _("web_nodes_monitor_filter_sort_ping", lang),
        "web_nodes_monitor_filter_sort_custom": _("web_nodes_monitor_filter_sort_custom", lang),
        "web_filter_reset": _("web_nodes_monitor_filter_reset", lang),
        "web_filter_apply": _("web_nodes_monitor_filter_apply", lang),
        "web_loading": _("web_loading", lang),
        "web_stats_total": _("web_stats_total", lang),
        "web_uptime": _("web_nodes_monitor_uptime", lang),
        "web_server_uptime": _("web_server_uptime", lang),
        "web_availability": _("web_availability", lang),
        "web_notifications_title": _("web_notifications_title", lang),
        "web_clear_notifications": _("web_clear_notifications", lang),
        "web_resources_chart": _("web_nodes_monitor_resources_chart", lang),
        "web_network_chart": _("web_nodes_monitor_network_chart", lang),
        "web_services_title": _("web_nodes_monitor_tab_services", lang),
        "web_live": _("web_live", lang),
        "settings_btn": settings_btn,
        "web_cpu": _("web_nodes_monitor_cpu", lang),
        "web_ram": _("web_nodes_monitor_ram", lang),
        "web_disk": _("web_nodes_monitor_disk", lang),
        "web_copy_ip": _("web_copy_ip", lang),
        "web_show_more": _("web_show_more", lang),
        "web_show_less": _("web_show_less", lang),
        "web_node_details": _("web_nodes_monitor_details", lang),
        "btn_selftest": _("web_nodes_monitor_btn_selftest", lang),
        "btn_speedtest": _("web_nodes_monitor_btn_speedtest", lang),
        "btn_reboot": _("web_nodes_monitor_btn_reboot", lang),
        "modal_btn_cancel": _("modal_btn_cancel", lang),
        "modal_btn_ok": _("modal_btn_ok", lang),
        "i18n_json": json.dumps({
            **_i18n_bundle(_SHARED_PANEL_JS_KEYS, lang),
            "web_no_nodes": _("web_nodes_monitor_no_nodes", lang),
            "web_no_nodes_desc": _("web_nodes_monitor_no_nodes_desc", lang),
            "web_chart_range_title": _("web_chart_range_title", lang),
            "web_chart_range_minutes": _("web_chart_range_minutes", lang),
            "web_chart_range_hours": _("web_chart_range_hours", lang),
            "web_chart_range_days": _("web_chart_range_days", lang),
            "web_chart_range_live": _("web_chart_range_live", lang),
            "web_chart_range_no_data": _("web_chart_range_no_data", lang),
            "web_chart_range_step": _("web_chart_range_step", lang),
            "web_chart_interface": _("web_chart_interface", lang),
            "web_chart_all_interfaces": _("web_chart_all_interfaces", lang),
            "web_chart_interval_peak": _("web_chart_interval_peak", lang),
            "web_chart_expand": _("web_chart_expand", lang),
            "web_chart_collapse": _("web_chart_collapse", lang),
            "unit_minute_short": _("unit_minute_short", lang),
            "unit_hour_short": _("unit_hour_short", lang),
            "unit_day_short": _("unit_day_short", lang),
            "web_loading": _("web_loading", lang),
            "web_error": _("web_nodes_monitor_error", lang),
            "web_services_empty": _("web_nodes_monitor_no_services", lang),
            "web_services_loading": _("web_nodes_monitor_services_loading", lang),
            "modal_title_alert": _("modal_title_alert", lang),
            "modal_title_confirm": _("modal_title_confirm", lang),
            "modal_title_error": _("modal_title_error", lang),
            "modal_title_info": _("web_nodes_monitor_detail_title", lang),
            "web_time_d": _("unit_day_short", lang),
            "web_time_h": _("unit_hour_short", lang),
            "web_time_m": _("unit_minute_short", lang),
            "web_node_status_online": _("web_nodes_monitor_online", lang),
            "web_perf_mode_on": _("web_perf_mode_on", lang),
            "web_perf_mode_off": _("web_perf_mode_off", lang),
            "web_a11y_mode_on": _("web_a11y_mode_on", lang),
            "web_a11y_mode_off": _("web_a11y_mode_off", lang),
            "web_node_status_offline": _("web_nodes_monitor_offline", lang),
            "web_node_status_restarting": _("web_node_restarting", lang),
            "web_nodes_monitor_select_nodes": _("web_nodes_monitor_select_nodes", lang),
            "web_notifications_title": _("web_notifications_title", lang),
            "web_clear_notifications": _("web_clear_notifications", lang),
            "web_no_notifications": _("web_no_notifications", lang),
            "web_notifications_cleared": _("web_notifications_cleared", lang),
            "web_notif_source_agent": _("web_notif_source_agent", lang),
            "web_notif_source_node": _("web_notif_source_node", lang),
            "web_clear_notif_confirm": _("web_clear_notifications", lang) + "?",
            "web_nodes_monitor_confirm_mass_reboot": _("web_nodes_monitor_confirm_mass_reboot", lang),
            "web_nodes_monitor_confirm_mass_command": _("web_nodes_monitor_confirm_mass_command", lang),
            "web_reboot_node_confirm": _("web_nodes_monitor_confirm_reboot", lang),
            "web_command_sent": _("web_nodes_monitor_command_sent", lang),
            "web_service_start": _("web_nodes_monitor_service_start", lang),
            "web_service_stop": _("web_nodes_monitor_service_stop", lang),
            "web_service_restart": _("web_nodes_monitor_service_restart", lang),
            "web_service_confirm": _("web_nodes_monitor_confirm_service", lang),
            "web_details": _("web_nodes_monitor_details", lang),
            "web_node_details": _("web_nodes_monitor_details", lang),
            "web_cpu": _("web_nodes_monitor_cpu", lang),
            "web_ram": _("web_nodes_monitor_ram", lang),
            "web_disk": _("web_nodes_monitor_disk", lang),
            "web_traffic_in": _("web_nodes_monitor_traffic_in", lang),
            "web_traffic_out": _("web_nodes_monitor_traffic_out", lang),
            "web_label_rx": _("web_label_rx", lang),
            "web_label_ping": _("web_label_ping", lang),
            "web_label_tx": _("web_label_tx", lang),
            "web_show_more": _("web_show_more", lang),
            "web_show_less": _("web_show_less", lang),
            "web_nodes_monitor_btn_reboot": _("web_nodes_monitor_btn_reboot", lang),
            "web_nodes_monitor_btn_selftest": _("web_nodes_monitor_btn_selftest", lang),
            "web_nodes_monitor_btn_speedtest": _("web_nodes_monitor_btn_speedtest", lang),
            "web_nodes_monitor_btn_traffic": _("web_nodes_monitor_btn_traffic", lang),
            "web_commands_sent": _("web_commands_sent", lang),
            "web_reboot_sent": _("web_reboot_sent", lang),
            "web_node_modal_loading": _("web_node_modal_loading", lang),
            "unit_bytes": _("unit_bytes", lang),
            "unit_kb": _("unit_kb", lang),
            "unit_mb": _("unit_mb", lang),
            "unit_gb": _("unit_gb", lang),
            "unit_tb": _("unit_tb", lang),
            "unit_pb": _("unit_pb", lang),
            "unit_kib": _("unit_kib", lang),
            "unit_mib": _("unit_mib", lang),
            "unit_gib": _("unit_gib", lang),
            "unit_tib": _("unit_tib", lang),
            "unit_pib": _("unit_pib", lang),
            "web_nodes_monitor_current_uptime": _("web_nodes_monitor_current_uptime", lang),
            "web_nodes_monitor_last_outage": _("web_nodes_monitor_last_outage", lang),
            "web_nodes_monitor_last_reboot": _("web_nodes_monitor_last_reboot", lang),
            "web_nodes_monitor_total_uptime": _("web_nodes_monitor_total_uptime", lang),
            "web_nodes_monitor_total_downtime": _("web_nodes_monitor_total_downtime", lang),
            "web_nodes_monitor_internet_downtime": _("web_nodes_monitor_internet_downtime", lang),
            "web_nodes_monitor_physical_downtime": _("web_nodes_monitor_physical_downtime", lang),
            "web_nodes_monitor_outage_pending": _("web_nodes_monitor_outage_pending", lang),
            "web_nodes_monitor_outage_rebooting": _("web_nodes_monitor_outage_rebooting", lang),
            "web_avail_header": _("web_avail_header", lang),
            "web_avail_status": _("web_avail_status", lang),
            "web_avail_online": _("web_avail_online", lang),
            "web_avail_offline": _("web_avail_offline", lang),
            "unit_kbps": _("unit_kbps", lang),
            "unit_mbps": _("unit_mbps", lang),
            "unit_gbps": _("unit_gbps", lang),
            "web_haptics_on": _("web_haptics_on", lang),
            "web_haptics_off": _("web_haptics_off", lang),
            "web_haptics_unsupported": _("web_haptics_unsupported", lang),
            "web_copied": _("web_copied", lang),
            "web_copy_ip": _("web_copy_ip", lang),
            "web_error_short": _("web_error_short", lang),
            "web_weak_conn": _("web_weak_conn", lang),
            "web_session_expired": _("web_session_expired", lang),
            "web_session_expired_desc": _("web_session_expired_desc", lang),
            "web_please_relogin": _("web_please_relogin", lang),
            "web_login_btn": _("web_login_btn", lang),
            "web_conn_problem": _("web_conn_problem", lang),
            "web_refresh_stream": _("web_refresh_stream", lang),
            "web_fatal_conn": _("web_fatal_conn", lang),
            "web_reloading_page": _("web_reloading_page", lang),
            "web_server_rebooting": _("web_server_rebooting", lang),
            "web_server_rebooting_desc": _("web_server_rebooting_desc", lang),
            "web_server_restored": _("web_server_restored", lang),
            "web_panel_unreachable": _("web_panel_unreachable", lang),
            "web_panel_unreachable_desc": _("web_panel_unreachable_desc", lang),
            "web_client_offline": _("web_client_offline", lang),
            "web_client_offline_desc": _("web_client_offline_desc", lang),
            "web_client_online": _("web_client_online", lang),
            "web_slow_connection": _("web_slow_connection", lang),
            "web_slow_connection_desc": _("web_slow_connection_desc", lang),
            "web_check_again": _("web_check_again", lang),
            "web_nodes_monitor_filter_reset": _("web_nodes_monitor_filter_reset", lang),
            "modal_btn_ok": _("modal_btn_ok", lang),
            "modal_btn_cancel": _("modal_btn_cancel", lang),
            "web_billing_modal_title": _("web_billing_modal_title", lang),
            "web_billing_amount": _("web_billing_amount", lang),
            "web_billing_date": _("web_billing_date", lang),
            "web_billing_days_left": _("web_billing_days_left", lang),
            "web_billing_expired": _("web_billing_expired", lang),
            "web_billing_not_set": _("web_billing_not_set", lang),
            "web_billing_bot_hint": _("web_billing_bot_hint", lang),
            "web_billing_badge_days": _("web_billing_badge_days", lang),
            "web_billing_badge_days_short": _("web_billing_badge_days_short", lang),
            "web_billing_active_days": _("web_billing_active_days", lang),
            "web_billing_status_expired": _("web_billing_status_expired", lang),
            "web_billing_status": _("web_billing_status", lang),
        }, ensure_ascii=False),
    }

    return _render_html_response("nodes_monitor.html", context, request)


@routes.get("/settings")
async def handle_settings_page(request: web.Request) -> web.StreamResponse:
    user = web_auth.get_current_user(request)
    if not user:
        had_cookie = bool(request.cookies.get(web_auth.COOKIE_NAME))
        raise web.HTTPFound("/login?expired=1" if had_cookie else "/login")

    user_id = int(user["id"])
    role = str(user.get("role", ROLE_USER))
    is_main_admin = _is_root(user)
    is_admin = _is_admin(user)
    lang = get_user_lang(user_id)
    all_nodes = await nodes_db.get_all_nodes()
    user_alerts = _alerts_for_web(shared_state.ALERTS_CONFIG.get(user_id, {}), all_nodes)
    web_meta = getattr(current_config, "WEB_METADATA", {})
    meta_locked = web_meta.get("locked", False)
    users_json = "null"
    nodes_json = "null"

    from core.config import get_bot_config
    mb_config = await get_bot_config("master_billing") or {}
    master_billing_enabled = mb_config.get("reminder_enabled", False)

    if is_admin:
        ulist = [
            {
                "id": uid,
                "name": shared_state.USER_NAMES.get(str(uid), f"ID: {uid}"),
                "role": (
                    shared_state.ALLOWED_USERS[uid].get("group", "users")
                    if isinstance(shared_state.ALLOWED_USERS[uid], dict)
                    else shared_state.ALLOWED_USERS[uid]
                ),
            }
            for uid in shared_state.ALLOWED_USERS
            if uid != ADMIN_USER_ID
        ]
        users_json = json.dumps(ulist)
        nlist = [
            {
                "id": node["id"],
                "name": node.get("name", "Unknown"),
                "ip": encrypt_for_web(node.get("ip", "Unknown")),
                "reminder_enabled": node.get("reminder_enabled", False),
                "billing_amount": node.get("billing_amount"),
                "currency": node.get("currency", "$"),
                "next_payment_date": node.get("next_payment_date").isoformat()
                if hasattr(node.get("next_payment_date"), "isoformat")
                else str(node.get("next_payment_date"))
                if node.get("next_payment_date")
                else None,
                "provider_name": node.get("provider_name", "Unknown"),
            }
            for token, node in all_nodes.items()
        ]
        nodes_json = json.dumps(nlist)

    can_reset = True
    keyboard_config_json = json.dumps(current_config.KEYBOARD_CONFIG)
    if is_admin:
        plugins_list, plugins_state_map = get_plugins_payload(lang)
        plugins_list_json = json.dumps(plugins_list, ensure_ascii=False)
        plugins_config_json = json.dumps(plugins_state_map, ensure_ascii=False)
    else:
        plugins_list_json = "[]"
        plugins_config_json = "{}"

    i18n_data = {
        **_i18n_bundle(_SHARED_PANEL_JS_KEYS, lang),
        "web_access_denied": _("web_access_denied", lang),
        "access_denied_no_rights": _("access_denied_no_rights", lang),
        "web_error_empty_field": _("pass_is_empty", lang),
        "web_access_denied_desc": _("web_access_denied_desc", lang),
        "web_back": _("web_back", lang),
        "web_saving_btn": _("web_saving_btn", lang),
        "web_saved_btn": _("web_saved_btn", lang),
        "web_haptics_on": _("web_haptics_on", lang),
        "web_haptics_off": _("web_haptics_off", lang),
        "web_haptics_unsupported": _("web_haptics_unsupported", lang),
        "web_save_btn": _("web_save_btn", lang),
        "web_change_btn": _("web_change_btn", lang),
        "notifications_alert_name_res": _("notifications_alert_name_res", lang),
        "notifications_alert_name_logins": _("notifications_alert_name_logins", lang),
        "notifications_alert_name_downtime": _("notifications_alert_name_downtime", lang),
        "web_notif_downtime_desc": _("web_notif_downtime_desc", lang),
        "web_notif_resources_desc": _("web_notif_resources_desc", lang),
        "web_notif_logins_desc": _("web_notif_logins_desc", lang),
        "billing_toggle_reminder": _("billing_toggle_reminder", lang),
        "web_error": _("web_error", lang, error=""),
        "web_conn_error": _("web_conn_error", lang, error=""),
        "web_confirm_delete_user": _("web_confirm_delete_user", lang),
        "web_no_users": _("web_no_users", lang),
        "web_clear_logs_confirm": _("web_clear_logs_confirm", lang),
        "web_logs_cleared": _("web_logs_cleared", lang),
        "error_traffic_interval_low": _("error_traffic_interval_low", lang),
        "error_traffic_interval_high": _("error_traffic_interval_high", lang),
        "error_services_interval_low": _("error_services_interval_low", lang),
        "error_ping_interval_low": _("error_ping_interval_low", lang),
        "web_logs_clearing": _("web_logs_clearing", lang),
        "web_pass_changed": _("web_pass_changed", lang),
        "web_pass_mismatch": _("web_pass_mismatch", lang),
        "web_telegram_only_enabled": _("web_telegram_only_enabled", lang),
        "web_telegram_only_disabled": _("web_telegram_only_disabled", lang),
        "web_clear_bot_confirm": _("web_clear_bot_confirm", lang),
        "web_clear_node_confirm": _("web_clear_node_confirm", lang),
        "web_clear_all_confirm": _("web_clear_all_confirm", lang),
        "web_logs_cleared_bot": _("web_logs_cleared_bot", lang),
        "web_logs_cleared_node": _("web_logs_cleared_node", lang),
        "web_logs_cleared_all": _("web_logs_cleared_all", lang),
        "modal_title_alert": _("modal_title_alert", lang),
        "modal_title_confirm": _("modal_title_confirm", lang),
        "modal_title_prompt": _("modal_title_prompt", lang),
        "modal_btn_ok": _("modal_btn_ok", lang),
        "modal_btn_cancel": _("modal_btn_cancel", lang),
        "web_kb_active": _("web_kb_active", lang),
        "web_kb_all_on_alert": _("web_kb_all_on_alert", lang),
        "web_kb_all_off_alert": _("web_kb_all_off_alert", lang),
        "web_plugins_active": _("web_plugins_active", lang),
        "web_plugins_enable_all": _("web_plugins_enable_all", lang),
        "web_plugins_disable_all": _("web_plugins_disable_all", lang),
        "web_plugins_empty": _("web_plugins_empty", lang),
        "web_plugins_all_on_alert": _("web_plugins_all_on_alert", lang),
        "web_plugins_all_off_alert": _("web_plugins_all_off_alert", lang),
        "web_plugins_none_alert": _("web_plugins_none_alert", lang),
        "plugins_cat_bot_modules": _("plugins_cat_bot_modules", lang),
        "plugins_cat_web_routes": _("plugins_cat_web_routes", lang),
        "plugins_cat_web_templates": _("plugins_cat_web_templates", lang),
        "web_no_nodes": _("web_no_nodes", lang),
        "web_copied": _("web_copied", lang),
        "web_kb_cat_monitoring": _("web_kb_cat_monitoring", lang),
        "web_kb_cat_security": _("web_kb_cat_security", lang),
        "web_kb_cat_management": _("web_kb_cat_management", lang),
        "web_kb_cat_system": _("web_kb_cat_system", lang),
        "web_kb_cat_tools": _("web_kb_cat_tools", lang),
        "web_update_checking": _("web_update_checking", lang),
        "web_update_available_title": _("web_update_available_title", lang),
        "web_update_info": _("web_update_info", lang),
        "web_update_uptodate": _("web_update_uptodate", lang),
        "web_update_started": _("web_update_started", lang),
        "web_update_confirm": _("web_update_confirm", lang),
        "web_node_client_update_cancel": _("web_node_client_update_cancel", lang),
        **{
            f"node_client_update_{key}": _(f"node_client_update_{key}", lang)
            for key in (
                "confirm",
                "skipped",
                "queued",
                "pending",
                "current",
                "updated",
                "failed",
                "expired",
                "superseded",
            )
        },
        "web_update_error": _("web_update_error", lang),
        "web_no_notifications": _("web_no_notifications", lang),
        "web_notif_source_agent": _("web_notif_source_agent", lang),
        "web_notif_source_node": _("web_notif_source_node", lang),
        "web_clear_notifications": _("web_clear_notifications", lang),
        "web_clear_notif_confirm": _("web_clear_notifications", lang) + "?",
        "web_sessions_title": _("web_sessions_title", lang),
        "web_session_current": _("web_session_current", lang),
        "web_session_revoke": _("web_session_revoke", lang),
        "web_logout": _("web_logout", lang),
        "web_ip": _("web_ip", lang),
        "web_device": _("web_device", lang),
        "web_last_active": _("web_last_active", lang),
        "web_sessions_revoked_alert": _("web_sessions_revoked_alert", lang),
        "web_session_current_label": _("web_session_current_label", lang),
        "web_sessions_revoke_all": _("web_sessions_revoke_all", lang),
        **_i18n_bundle(_SHARED_UPDATE_MODAL_I18N_KEYS, lang),
        "web_fill_field": _("web_fill_field", lang),
        "web_conn_error_short": _("web_conn_error_short", lang),
        "web_error_short": _("web_error_short", lang),
        "web_success": _("web_success", lang),
        "web_no_sessions": _("web_no_sessions", lang),
        "web_error_loading_sessions": _("web_error_loading_sessions", lang),
        "web_kb_enable_all": _("web_kb_enable_all", lang),
        "web_kb_disable_all": _("web_kb_disable_all", lang),
        "web_click_copy": _("web_click_copy", lang),
        "web_server_name_placeholder": _("web_server_name_placeholder", lang),
        "web_session_expired": _("web_session_expired", lang),
        "web_session_expired_desc": _("web_session_expired_desc", lang),
        "web_please_relogin": _("web_please_relogin", lang),
        "web_login_btn": _("web_login_btn", lang),
        "web_add_user_prompt": _("web_add_user_prompt", lang),
        "web_weak_conn": _("web_weak_conn", lang),
        "web_conn_problem": _("web_conn_problem", lang),
        "web_refresh_stream": _("web_refresh_stream", lang),
        "web_fatal_conn": _("web_fatal_conn", lang),
        "web_server_rebooting": _("web_server_rebooting", lang),
        "web_server_rebooting_desc": _("web_server_rebooting_desc", lang),
        "web_server_restored": _("web_server_restored", lang),
        "web_panel_unreachable": _("web_panel_unreachable", lang),
        "web_panel_unreachable_desc": _("web_panel_unreachable_desc", lang),
        "web_client_offline": _("web_client_offline", lang),
        "web_client_offline_desc": _("web_client_offline_desc", lang),
        "web_client_online": _("web_client_online", lang),
        "web_slow_connection": _("web_slow_connection", lang),
        "web_slow_connection_desc": _("web_slow_connection_desc", lang),
        "web_check_again": _("web_check_again", lang),
        "web_reloading_page": _("web_reloading_page", lang),
        "web_perf_mode_on": _("web_perf_mode_on", lang),
        "web_perf_mode_off": _("web_perf_mode_off", lang),
        "web_a11y_mode_on": _("web_a11y_mode_on", lang),
        "web_a11y_mode_off": _("web_a11y_mode_off", lang),
        "web_node_rename_success": _("web_node_rename_success", lang),
        "web_node_rename_error": _("web_node_rename_error", lang),
        "web_traffic_reset_confirm": _("web_traffic_reset_confirm", lang),
        "web_traffic_reset_no_emoji": _("web_traffic_reset_no_emoji", lang),
        "web_update_started_alert": _("web_update_started_alert", lang),
        "web_logs_cleared_alert": _("web_logs_cleared_alert", lang),
        "web_meta_lock_confirm": _("web_meta_lock_confirm", lang),
        "web_seo_btn_default": _("web_seo_btn_default", lang),
        "web_seo_paste_help": _("web_seo_paste_help", lang),
        "web_image_pasted": _("web_image_pasted", lang),
        "web_image_uploaded": _("web_image_uploaded", lang),
        "web_meta_success": _("web_meta_success", lang),
        "web_meta_locked_alert": _("web_meta_locked_alert", lang),
        "web_notifications_cleared": _("web_notifications_cleared", lang),
        "web_node_delete_confirm": _("web_node_delete_confirm", lang),
        "modal_title_info": _("modal_title_info", lang),
        "notif_node_settings_title": _("web_notif_node_settings_title", lang),
        "web_billing_modal_title": _("web_billing_modal_title", lang),
        "web_billing_amount": _("web_billing_amount", lang),
        "web_billing_date": _("web_billing_date", lang),
        "web_billing_days_left": _("web_billing_days_left", lang),
        "web_billing_expired": _("web_billing_expired", lang),
        "web_billing_not_set": _("web_billing_not_set", lang),
        "web_billing_bot_hint": _("web_billing_bot_hint", lang),
        "web_billing_badge_days": _("web_billing_badge_days", lang),
        "web_billing_badge_days_short": _("web_billing_badge_days_short", lang),
        "web_billing_active_days": _("web_billing_active_days", lang),
        "web_billing_status_expired": _("web_billing_status_expired", lang),
        "web_billing_status": _("web_billing_status", lang),
        "web_ping_target_internal": _("web_ping_target_internal", lang),
        "web_ping_target_internal_short": _("web_ping_target_internal_short", lang),
        "web_ping_target_title": _("web_ping_target_title", lang),
        "web_ping_target_internal_desc": _("web_ping_target_internal_desc", lang),
        "web_apply": _("web_apply", lang),
        "web_ping_target_no_nodes": _("web_ping_target_no_nodes", lang),
        "web_push_title": _("web_push_title", lang),
        "web_push_desc": _("web_push_desc", lang),
        "web_push_status_active": _("web_push_status_active", lang),
        "web_push_status_inactive": _("web_push_status_inactive", lang),
        "web_push_status_waiting": _("web_push_status_waiting", lang),
        "web_push_status_blocked": _("web_push_status_blocked", lang),
        "web_push_status_unsupported": _("web_push_status_unsupported", lang),
        "web_push_btn_test": _("web_push_btn_test", lang),
        "web_push_btn_revoke": _("web_push_btn_revoke", lang),
        "web_push_revoke_confirm": _("web_push_revoke_confirm", lang),
        "web_push_revoked_success": _("web_push_revoked_success", lang),
        "web_push_test_success": _("web_push_test_success", lang),
        "web_push_test_fail": _("web_push_test_fail", lang),
        "web_push_test_disabled_hint": _("web_push_test_disabled_hint", lang),
        "web_push_subscribed": _("web_push_subscribed", lang),
        "web_push_unsubscribed": _("web_push_unsubscribed", lang),
        "web_push_permission_denied": _("web_push_permission_denied", lang),
    }
    for btn_key, conf_key in BTN_CONFIG_MAP.items():
        i18n_data[f"lbl_{conf_key}"] = _(btn_key, lang)

    custom_title = web_meta.get("title", "")
    page_title = f"{_('web_settings_page_title', lang)} - {TG_BOT_NAME}"
    if custom_title:
        page_title = f"{_('web_settings_page_title', lang)} - {custom_title}"

    has_active_nodes = False
    vnc_nodes = [{"name": _("web_notif_global_group_agent", lang), "ip": _agent_ip()}]
    try:
        all_nodes = await nodes_db.get_all_nodes()
        timeout_sec = getattr(current_config, "NODE_OFFLINE_TIMEOUT", 120)
        now = __import__('time').time()
        for n in all_nodes.values():
            if now - n.get("last_seen", 0) < timeout_sec and not n.get("is_restarting"):
                has_active_nodes = True
            ip = str(n.get("ip", "")).strip()
            if ip and ip not in {"Unknown", "Loading...", "-"}:
                vnc_nodes.append({"name": n.get("name", "Unknown"), "ip": ip})
    except Exception:
        logging.debug("Unable to determine active nodes", exc_info=True)

    context = {
        "back_url": "/nodes" if request.query.get("return_to") == "/nodes" else "/",
        "lang": lang,
        "web_title": page_title,
        "web_favicon": web_meta.get("favicon", "/static/favicon.ico"),
        "web_custom_title": web_meta.get("title", ""),
        "vnc_nodes": vnc_nodes,
        "web_meta_desc": web_meta.get("description", ""),
        "web_meta_keywords": web_meta.get("keywords", ""),
        "meta_locked": meta_locked,
        "val_has_active_nodes": "true" if has_active_nodes else "false",
        "web_seo_btn_short": _("web_seo_btn_short", lang),
        "web_seo_btn_long": _("web_seo_btn_long", lang),
        "web_seo_modal_title": _("web_seo_modal_title", lang),
        "web_seo_favicon_label": _("web_seo_favicon_label", lang),
        "web_seo_title_label": _("web_seo_title_label", lang),
        "web_seo_desc_label": _("web_seo_desc_label", lang),
        "web_seo_keywords_label": _("web_seo_keywords_label", lang),
        "web_seo_lock_label": _("web_seo_lock_label", lang),
        "web_seo_lock_desc": _("web_seo_lock_desc", lang),
        "txt_seo_default": _("web_seo_btn_default", lang),
        "txt_seo_paste": _("web_seo_paste_help", lang),
        "web_brand_name": TG_BOT_NAME,
        "user_name": user.get("first_name"),
        "user_avatar": _get_avatar_html(user),
        "users_data_json": users_json,
        "nodes_data_json": nodes_json,
        "master_billing_json": json.dumps(mb_config),
        "keyboard_config_json": keyboard_config_json,
        "plugins_list_json": plugins_list_json,
        "plugins_config_json": plugins_config_json,
        "val_cpu": str(current_config.CPU_THRESHOLD),
        "val_ram": str(current_config.RAM_THRESHOLD),
        "val_disk": str(current_config.DISK_THRESHOLD),
        "val_traffic": str(current_config.TRAFFIC_INTERVAL),
        "val_services": str(getattr(current_config, "SERVICES_INTERVAL", 5)),
        "val_ping": str(getattr(current_config, "PING_INTERVAL", 30)),
        "val_ping_mode": getattr(current_config, "PING_MODE", "http"),
        "val_ping_target": getattr(current_config, "PING_TARGET", "google"),
        "web_ping_target_internal": _("web_ping_target_internal", lang),
        "web_ping_target_internal_short": _("web_ping_target_internal_short", lang),
        "web_ping_target_title": _("web_ping_target_title", lang),
        "web_ping_target_internal_desc": _("web_ping_target_internal_desc", lang),
        "web_apply": _("web_apply", lang),
        "val_timeout": str(current_config.NODE_OFFLINE_TIMEOUT),
        "web_settings_page_title": _("web_settings_page_title", lang),
        "web_back": _("web_back", lang),
        "web_notif_section": _("web_notif_section", lang),
        "web_notif_downtime_desc": _("web_notif_downtime_desc", lang),
        "web_notif_resources_desc": _("web_notif_resources_desc", lang),
        "web_notif_logins_desc": _("web_notif_logins_desc", lang),
        "notifications_alert_name_res": _("notifications_alert_name_res", lang),
        "notifications_alert_name_logins": _("notifications_alert_name_logins", lang),
        "notifications_alert_name_bans": _("notifications_alert_name_bans", lang),
        "notifications_alert_name_downtime": _("notifications_alert_name_downtime", lang),
        "web_notif_btn_global": _("web_notif_btn_global", lang),
        "web_notif_btn_global_subtitle": _("web_notif_btn_global_subtitle", lang),
        "web_notif_btn_nodes": _("web_notif_btn_nodes", lang),
        "web_notif_btn_nodes_subtitle": _("web_notif_btn_nodes_subtitle", lang),
        "web_notif_node_label": _("web_notif_node_label", lang),
        "web_notif_global_group_agent": _("web_notif_global_group_agent", lang),
        "web_notif_global_group_nodes": _("web_notif_global_group_nodes", lang),
        "web_notif_nodes_list_title": _("web_notif_nodes_list_title", lang),
        "web_notif_node_settings_title": _("web_notif_node_settings_title", lang),
        "web_notif_menu_desc": _("web_notif_menu_desc", lang),
        "web_save_btn": _("web_save_btn", lang),
        "web_users_section": _("web_users_section", lang),
        "web_add_user_btn": _("web_add_user_btn", lang),
        **_i18n_bundle(_SHARED_UI_PREFS_I18N_KEYS, lang),
        "web_user_id": _("web_user_id", lang),
        "web_user_name": _("web_user_name", lang),
        "web_user_role": _("web_user_role", lang),
        "web_user_action": _("web_user_action", lang),
        "web_add_node_section": _("web_add_node_section", lang),
        "web_node_name_placeholder": _("web_node_name_placeholder", lang),
        "web_no_users": _("web_no_users", lang),
        "web_create_btn": _("web_create_btn", lang),
        "web_node_token": _("web_node_token", lang),
        "web_node_cmd": _("web_node_cmd", lang),
        "web_sys_settings_section": _("web_sys_settings_section", lang),
        "web_thresholds_title": _("web_thresholds_title", lang),
        "web_intervals_title": _("web_intervals_title", lang),
        "web_logs_mgmt_title": _("web_logs_mgmt_title", lang),
        "web_cpu_threshold": _("web_cpu_threshold", lang),
        "web_ram_threshold": _("web_ram_threshold", lang),
        "web_disk_threshold": _("web_disk_threshold", lang),
        "web_traffic_interval": _("web_traffic_interval", lang),
        "web_services_interval": _("web_services_interval", lang),
        "web_ping_interval": _("web_ping_interval", lang),
        "web_node_timeout": _("web_node_timeout", lang),
        "web_clear_logs_btn": _("web_clear_logs_btn", lang),
        "web_reset_traffic_btn": _("web_reset_traffic_btn", lang),
        "web_security_section": _("web_security_section", lang),
        "web_telegram_only_tooltip": _("web_telegram_only_tooltip", lang),
        "web_telegram_only_notice": _("web_telegram_only_notice", lang),
        "web_change_password_title": _("web_change_password_title", lang),
        "web_current_password": _("web_current_password", lang),
        "web_new_password": _("web_new_password", lang),
        "web_confirm_password": _("web_confirm_password", lang),
        "web_change_btn": _("web_change_btn", lang),
        "web_hint_cpu_threshold": _("web_hint_cpu_threshold", lang),
        "web_hint_ram_threshold": _("web_hint_ram_threshold", lang),
        "web_hint_disk_threshold": _("web_hint_disk_threshold", lang),
        "web_hint_traffic_interval": _("web_hint_traffic_interval", lang),
        "web_hint_services_interval": _("web_hint_services_interval", lang),
        "web_hint_ping_interval": _("web_hint_ping_interval", lang),
        "web_hint_node_timeout": _("web_hint_node_timeout", lang),
        "web_keyboard_title": _("web_keyboard_title", lang),
        "web_node_mgmt_title": _("web_node_mgmt_title", lang),
        "web_kb_desc": _("web_kb_desc", lang),
        "web_kb_btn_config": _("web_kb_btn_config", lang),
        "web_kb_enable_all": _("web_kb_enable_all", lang),
        "web_kb_disable_all": _("web_kb_disable_all", lang),
        "web_kb_modal_title": _("web_kb_modal_title", lang),
        "web_kb_done": _("web_kb_done", lang),
        "web_plugins_title": _("web_plugins_title", lang),
        "web_plugins_desc": _("web_plugins_desc", lang),
        "web_plugins_btn_config": _("web_plugins_btn_config", lang),
        "web_plugins_enable_all": _("web_plugins_enable_all", lang),
        "web_plugins_disable_all": _("web_plugins_disable_all", lang),
        "web_plugins_modal_title": _("web_plugins_modal_title", lang),
        "web_version": APP_VERSION.lstrip("v"),
        "cache_ver": CACHE_VER,
        "web_update_section": _("web_update_section", lang),
        **_i18n_bundle(_SHARED_UPDATE_MODAL_I18N_KEYS, lang),
        "web_clear_notifications": _("web_clear_notifications", lang),
        "web_notifications_cleared": _("web_notifications_cleared", lang),
        "web_logout": _("web_logout", lang),
        "web_sessions_title": _("web_sessions_title", lang),
        "web_sessions_view_all": _("web_sessions_view_all", lang),
        "web_sessions_revoke_all": _("web_sessions_revoke_all", lang),
        "web_sessions_modal_title": _("web_sessions_modal_title", lang),
        "user_role_js": build_user_role_js(role, user_id),
        "user_role": role,
        "user_role_level": get_role_level(user_id),
        "is_main_admin": is_main_admin,
        "panel_web_key": get_web_key(),
        "panel_role": role,
        "panel_owner": "true" if is_main_admin else "false",
        "user_is_admin": is_admin,
        "reset_allowed": can_reset,
        "check_resources": "checked" if user_alerts.get("resources", False) else "",
        "check_logins": "checked" if user_alerts.get("logins", False) else "",
        "check_bans": "checked" if user_alerts.get("bans", False) else "",
        "check_downtime": "checked" if user_alerts.get("downtime", False) else "",
        "check_node_resources": "checked" if user_alerts.get("node_resources", False) else "",
        "check_node_logins": "checked" if user_alerts.get("node_logins", False) else "",
        "check_master_billing": "checked" if master_billing_enabled else "",
        "billing_toggle_reminder": _("billing_toggle_reminder", lang),
        "user_alerts": user_alerts,
        "user_alerts_json": json.dumps(user_alerts),
        "web_push_title": _("web_push_title", lang),
        "web_push_desc": _("web_push_desc", lang),
        "web_push_btn_test": _("web_push_btn_test", lang),
        "web_push_btn_revoke": _("web_push_btn_revoke", lang),
        "i18n_json": json.dumps(i18n_data, ensure_ascii=False),
    }

    return _render_html_response("settings.html", context, request)


@routes.get("/login")
async def handle_login_page(request: web.Request) -> web.StreamResponse:
    user = web_auth.get_current_user(request)
    welcome = None
    if user:
        session = web_auth.SERVER_SESSIONS.get(request.cookies.get(web_auth.COOKIE_NAME), {})
        if request.query.get("welcome") != "1" or not session.get("dashboard_entry"):
            raise web.HTTPFound("/")
        welcome = web_auth.welcome_profile(user["id"], user.get("photo_url"))

    if web_auth.BOT_USERNAME_CACHE is None:
        try:
            bot = request.app.get("bot")
            if bot:
                me = await bot.get_me()
                web_auth.BOT_USERNAME_CACHE = me.username or ""
        except Exception:
            web_auth.BOT_USERNAME_CACHE = ""

    lang_cookie = request.cookies.get("guest_lang", DEFAULT_LANGUAGE)
    lang = lang_cookie if lang_cookie in ["ru", "en"] else DEFAULT_LANGUAGE
    web_meta = getattr(current_config, "WEB_METADATA", {})
    custom_title = web_meta.get("title", "")
    page_title = custom_title if custom_title else TG_BOT_NAME
    keys = [
        "web_error",
        "web_conn_error",
        "modal_title_alert",
        "modal_title_confirm",
        "modal_title_prompt",
        "modal_btn_ok",
        "modal_btn_cancel",
        "login_cookie_title",
        "login_cookie_text",
        "login_cookie_btn",
        "login_support_title",
        "login_support_desc",
        "login_github_tooltip",
        "login_support_tooltip",
        "web_title",
        "web_current_password",
        "web_login_btn",
        "login_forgot_pass",
        "login_secure_gateway",
        "login_pass_btn",
        "login_back_magic",
        "login_or",
        "login_reset_title",
        "login_reset_desc",
        "login_btn_send_link",
        "login_btn_back",
        "btn_back",
        "login_support_btn_pay",
        "login_link_sent_title",
        "login_link_sent_desc",
        "reset_success_title",
        "reset_success_desc",
        "login_error_user_not_found",
        "login_password_label",
        "login_invalid_id",
        "login_missing_password",
        "login_invalid_credentials",
        "login_rate_limited",
        "login_telegram_only",
        "login_unavailable",
        "web_default_pass_alert",
        "web_brand_name",
        "login_insecure_gateway",
        "login_telegram_id_label",
        "login_via_telegram_btn",
        "login_or_id_link",
        "web_save_btn",
        "web_saving_btn",
        "web_logging_in",
        "web_conn_error_short",
        "web_error_short",
        "login_access_denied",
        "login_unauthorized",
        "login_go_to_bot",
        "pass_req_length",
        "pass_match_error",
        "login_webapp_auth_failed",
        "login_webapp_auth_error",
        "web_perf_mode_on",
        "web_perf_mode_off",
        "web_a11y_mode_on",
        "web_a11y_mode_off",
        "web_session_expired",
        "web_session_expired_desc",
        "web_please_relogin",
        "web_server_rebooting",
        "web_server_rebooting_desc",
        "web_server_restored",
        "web_client_offline",
        "web_client_offline_desc",
        "web_client_online",
    ]
    i18n_all: dict[str, dict[str, str]] = {}
    for locale in ["ru", "en"]:
        localized = {key: _(key, locale) for key in keys}
        localized["web_error"] = _("web_error", locale, error="")
        localized["web_conn_error"] = _("web_conn_error", locale, error="")
        i18n_all[locale] = localized

    current_data = i18n_all.get(lang, i18n_all["en"])
    is_default_pass = web_auth.is_default_password_active(ADMIN_USER_ID)

    security_settings = await current_config.get_bot_config("security_settings", {})
    telegram_only_mode = bool(security_settings.get("telegram_only_mode", False))

    context = {
        "web_title": page_title,
        "web_favicon": web_meta.get("favicon", "/static/favicon.ico"),
        "login_logo_icon": _resolve_login_logo_icon(web_meta),
        "web_meta_desc": web_meta.get("description", ""),
        "web_meta_keywords": web_meta.get("keywords", ""),
        "is_default_pass": is_default_pass,
        "web_default_pass_alert": _("web_default_pass_alert", lang),
        "error_block": "",
        "bot_username": web_auth.BOT_USERNAME_CACHE or "",
        "tg_client_id": current_config.get_telegram_client_id(),
        "telegram_only_mode": telegram_only_mode,
        "web_version": CACHE_VER,
        "current_lang": lang,
        "i18n_json": json.dumps(current_data, ensure_ascii=False),
        "all_locales": i18n_all,
        "login_telegram_id_label": _("login_telegram_id_label", lang),
        "login_via_telegram_btn": _("login_via_telegram_btn", lang),
        "login_or_id_link": _("login_or_id_link", lang),
        "web_toggle_perf_mode": _("web_toggle_perf_mode", lang),
        "web_toggle_a11y_mode": _("web_toggle_a11y_mode", lang),
    }

    context["welcome"] = welcome
    template = JINJA_ENV.get_template("login.html")
    response = web.Response(text=template.render(**context), content_type="text/html")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    if hasattr(web_auth, "_set_csrf_cookie"):
        web_auth._set_csrf_cookie(response, request)
    return response


@routes.get("/reset_password")
async def handle_reset_page_render(request: web.Request) -> web.StreamResponse:
    token = request.query.get("token")
    if not token or token not in web_auth.RESET_TOKENS:
        return web.Response(text="Expired", status=403)
    if time.time() - web_auth.RESET_TOKENS[token]["ts"] > web_auth.RESET_TOKEN_TTL:
        del web_auth.RESET_TOKENS[token]
        return web.Response(text="Expired", status=403)

    lang_cookie = request.cookies.get("guest_lang", DEFAULT_LANGUAGE)
    lang = lang_cookie if lang_cookie in ("ru", "en") else DEFAULT_LANGUAGE
    web_meta = getattr(current_config, "WEB_METADATA", {})
    custom_title = web_meta.get("title", "")
    page_title = custom_title if custom_title else f"{_('login_reset_title', lang)} - {TG_BOT_NAME}"
    i18n_data = {
        "web_error": _("web_error", lang, error=""),
        "web_conn_error": _("web_conn_error", lang, error=""),
        "modal_title_alert": _("modal_title_alert", lang),
        "modal_title_confirm": _("modal_title_confirm", lang),
        "modal_title_prompt": _("modal_title_prompt", lang),
        "modal_btn_ok": _("modal_btn_ok", lang),
        "modal_btn_cancel": _("modal_btn_cancel", lang),
        "web_brand_name": _("web_brand_name", lang),
        "reset_page_title": _("login_reset_title", lang),
        "web_new_password": _("web_new_password", lang),
        "web_confirm_password": _("web_confirm_password", lang),
        "web_save_btn": _("web_save_btn", lang),
        "pass_strength_weak": _("pass_strength_weak", lang),
        "pass_strength_fair": _("pass_strength_fair", lang),
        "pass_strength_good": _("pass_strength_good", lang),
        "pass_strength_strong": _("pass_strength_strong", lang),
        "pass_hint_title": _("pass_hint_title", lang),
        "pass_req_length": _("pass_req_length", lang),
        "pass_req_num": _("pass_req_num", lang),
        "pass_match_error": _("pass_match_error", lang),
        "pass_is_empty": _("pass_is_empty", lang),
        "web_redirecting": _("web_redirecting", lang),
        "web_logging_in": _("web_logging_in", lang),
        "web_saving_btn": _("web_saving_btn", lang),
        "web_perf_mode_on": _("web_perf_mode_on", lang),
        "web_perf_mode_off": _("web_perf_mode_off", lang),
        "web_a11y_mode_on": _("web_a11y_mode_on", lang),
        "web_a11y_mode_off": _("web_a11y_mode_off", lang),
    }
    context = {
        "lang": lang,
        "web_title": page_title,
        "web_favicon": web_meta.get("favicon", "/static/favicon.ico"),
        "web_meta_desc": web_meta.get("description", ""),
        "web_meta_keywords": web_meta.get("keywords", ""),
        "web_version": CACHE_VER,
        "token": token,
        "i18n_json": json.dumps(i18n_data, ensure_ascii=False),
        "web_toggle_perf_mode": _("web_toggle_perf_mode", lang),
        "web_toggle_a11y_mode": _("web_toggle_a11y_mode", lang),
    }
    template = JINJA_ENV.get_template("reset_password.html")
    response = web.Response(text=template.render(**context), content_type="text/html")
    if hasattr(web_auth, "_set_csrf_cookie"):
        web_auth._set_csrf_cookie(response, request)
    return response


__all__ = [
    "JINJA_ENV",
    "TEMPLATE_DIR",
    "handle_dashboard",
    "handle_login_page",
    "handle_nodes_monitor_page",
    "handle_reset_page_render",
    "handle_settings_page",
    "handle_terminal_page",
    "routes",
]
