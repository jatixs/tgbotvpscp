"""
Initialization and startup of the aiohttp web server (WebUI).
Configures routing, CORS, Jinja2 template engine, and static file serving.
"""
from __future__ import annotations

import asyncio
import contextvars
import functools
import logging
import re
from pathlib import Path
from typing import Callable, Final

from aiogram import Bot
from aiohttp import web

from ..config import BASE_DIR, ENABLE_WEB_UI, WEB_SERVER_HOST, WEB_SERVER_PORT
from ..i18n import log_text
from ..plugins import is_plugin_enabled, plugin_id_for_web_route
from ..tasks import cleanup_server, start_background_tasks
from . import views as web_views
from .api_nodes import routes as node_routes
from .api_system import routes as system_routes
from .auth import routes as auth_routes
from .middlewares import (
    csrf_middleware,
    https_enforcement_middleware,
    rate_limit_middleware,
    security_headers_middleware,
    waf_middleware,
)
from .streaming import routes as streaming_routes
from .views import routes as view_routes
from .private_assets import protect_private_assets, register_private_assets

STATIC_DIR: Final[Path] = Path(BASE_DIR) / "core" / "static"
MAX_CLIENT_UPLOAD_SIZE: Final[int] = 5 * 1024 * 1024

try:
    from .routes import routes as extra_routes
except ImportError:
    extra_routes = web.RouteTableDef()


async def on_shutdown(app: web.Application) -> None:
    """Signal background tasks and SSE clients that shutdown has started."""
    shutdown_event = app.get("shutdown_event")
    if isinstance(shutdown_event, asyncio.Event):
        shutdown_event.set()


def create_web_app(bot_instance: Bot) -> web.Application:
    """Create and configure the aiohttp application instance."""
    app = web.Application(
        middlewares=[
            security_headers_middleware,
            https_enforcement_middleware,
            rate_limit_middleware,
            csrf_middleware,
            waf_middleware,
            protect_private_assets,
        ],
        client_max_size=MAX_CLIENT_UPLOAD_SIZE,
    )
    app["bot"] = bot_instance
    app["shutdown_event"] = asyncio.Event()
    app.on_startup.append(start_background_tasks)
    app.on_shutdown.append(on_shutdown)
    app.on_cleanup.append(cleanup_server)

    if ENABLE_WEB_UI and STATIC_DIR.exists():
        register_private_assets(app)
        app.router.add_static("/static", str(STATIC_DIR))

    custom_static_dir = Path(BASE_DIR) / "custom" / "web" / "static"
    if ENABLE_WEB_UI and custom_static_dir.is_dir():
        app.router.add_static("/static/custom", str(custom_static_dir))

    _register_routes(app)
    return app


_CUSTOM_WEB_RENDER_HOOKS: dict[str, Callable] = {}
_PROBE_HTML_RESPONSE: contextvars.ContextVar[web.Response | None] = contextvars.ContextVar(
    "custom_web_probe_html_response", default=None
)
_LINK_TAG_RE = re.compile(r"<link\b[^>]*>", re.IGNORECASE)
_SCRIPT_TAG_RE = re.compile(r"<script\b[^>]*>", re.IGNORECASE)
_HREF_ATTR_RE = re.compile(r"""\bhref\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
_SRC_ATTR_RE = re.compile(r"""\bsrc\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
_REL_STYLESHEET_RE = re.compile(r"""\brel\s*=\s*["']stylesheet["']""", re.IGNORECASE)


def _tag_custom_asset_tags(html_text: str, plugin_id: str) -> str:
    """Attach data-custom-plugin to /static/custom/ <link> and <script> tags."""
    if not html_text or "/static/custom/" not in html_text:
        return html_text

    def _tag_custom_only(match: re.Match[str]) -> str:
        tag = match.group(0)
        if "/static/custom/" not in tag or "data-custom-plugin=" in tag:
            return tag
        space_idx = tag.find(" ")
        if space_idx == -1:
            return tag
        return f'{tag[:space_idx]} data-custom-plugin="{plugin_id}"{tag[space_idx:]}'

    return _SCRIPT_TAG_RE.sub(_tag_custom_only, _LINK_TAG_RE.sub(_tag_custom_only, html_text))


def extract_custom_web_assets(
    request: web.Request,
    plugin_ids: list[str],
) -> dict[str, dict[str, list[str]]]:
    """Probe registered custom render hooks to return safe local assets for enabled web plugins."""
    assets: dict[str, dict[str, list[str]]] = {}
    base_html = "<html><head></head><body></body></html>"
    for plugin_id in plugin_ids:
        plugin_render = _CUSTOM_WEB_RENDER_HOOKS.get(plugin_id)
        if not plugin_render or not is_plugin_enabled(plugin_id):
            continue
        try:
            probe_resp = web.Response(text=base_html, content_type="text/html")
            token = _PROBE_HTML_RESPONSE.set(probe_resp)
            try:
                rendered = plugin_render("settings.html", {}, request)
            finally:
                _PROBE_HTML_RESPONSE.reset(token)
            text = getattr(rendered, "text", None) or ""
            if not text or text == base_html:
                continue
            stylesheets: list[str] = []
            scripts: list[str] = []
            for tag in _LINK_TAG_RE.findall(text):
                if not _REL_STYLESHEET_RE.search(tag):
                    continue
                href_match = _HREF_ATTR_RE.search(tag)
                if href_match:
                    href = href_match.group(1).strip()
                    if href.startswith("/static/") and href not in stylesheets:
                        stylesheets.append(href)
            for tag in _SCRIPT_TAG_RE.findall(text):
                src_match = _SRC_ATTR_RE.search(tag)
                if src_match:
                    src = src_match.group(1).strip()
                    if src.startswith("/static/") and src not in scripts:
                        scripts.append(src)
            if stylesheets or scripts:
                assets[plugin_id] = {"stylesheets": stylesheets, "scripts": scripts}
        except Exception as exc:
            logging.debug("Unable to probe custom web assets for %s: %s", plugin_id, exc)
    return assets


def _make_guarded_custom_route_handler(plugin_id: str, handler):
    """Wrap a custom WebUI route handler so disabling the plugin returns 404 immediately."""

    @functools.wraps(handler)
    async def _guarded_handler(request: web.Request):
        if not is_plugin_enabled(plugin_id):
            raise web.HTTPNotFound()
        return await handler(request)

    return _guarded_handler


def _make_guarded_render_hook(plugin_id: str, plugin_render, fallback_render):
    """Guard a custom plugin's _render_html_response monkey-patch with live plugin state."""

    def _guarded_render(template_name: str, context: dict, request: web.Request):
        if is_plugin_enabled(plugin_id):
            response = plugin_render(template_name, context, request)
            text = getattr(response, "text", None)
            if isinstance(text, str) and getattr(response, "content_type", "") == "text/html":
                tagged = _tag_custom_asset_tags(text, plugin_id)
                if tagged != text:
                    response.text = tagged
            return response
        return fallback_render(template_name, context, request)

    return _guarded_render


def _register_custom_routes(app: web.Application) -> None:
    """Discover and register custom WebUI routes from custom/web/routes/*.py."""
    custom_routes_dir = Path(BASE_DIR) / "custom" / "web" / "routes"
    if not custom_routes_dir.is_dir() or custom_routes_dir.is_symlink():
        return
    import importlib.util
    for route_file in sorted(custom_routes_dir.glob("*.py"), key=lambda p: p.stem.lower()):
        if (
            route_file.name.startswith("__")
            or route_file.is_symlink()
            or not route_file.is_file()
            or not route_file.stem.isidentifier()
        ):
            continue
        plugin_id = plugin_id_for_web_route(route_file.stem)
        prev_render = web_views._render_html_response

        def _make_probeable_prev(base_render):
            def _probeable_render(template_name: str, context: dict, request: web.Request):
                probe = _PROBE_HTML_RESPONSE.get()
                if probe is not None:
                    return probe
                return base_render(template_name, context, request)
            return _probeable_render

        probeable_prev = _make_probeable_prev(prev_render)
        web_views._render_html_response = probeable_prev
        try:
            mod_name = f"custom_web_route_{route_file.stem}"
            spec = importlib.util.spec_from_file_location(mod_name, str(route_file))
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                if web_views._render_html_response is not probeable_prev:
                    plugin_render = web_views._render_html_response
                    _CUSTOM_WEB_RENDER_HOOKS[plugin_id] = plugin_render
                    web_views._render_html_response = _make_guarded_render_hook(
                        plugin_id, plugin_render, prev_render
                    )
                else:
                    web_views._render_html_response = prev_render
                if hasattr(mod, "routes"):
                    guarded_routes = []
                    for item in mod.routes:
                        if isinstance(item, web.RouteDef):
                            guarded_routes.append(
                                web.RouteDef(
                                    item.method,
                                    item.path,
                                    _make_guarded_custom_route_handler(plugin_id, item.handler),
                                    item.kwargs,
                                )
                            )
                        else:
                            guarded_routes.append(item)
                    app.add_routes(guarded_routes)
                    logging.info(f"🧩 Registered custom WebUI route: {route_file.stem}")
        except Exception as e:
            if web_views._render_html_response is probeable_prev:
                web_views._render_html_response = prev_render
            logging.error(f"Failed to load custom web route {route_file}: {e}")


def _register_routes(app: web.Application) -> None:
    """Register route tables imported from the modular web layer."""
    try:
        app.add_routes(view_routes)
        app.add_routes(auth_routes)
        app.add_routes(node_routes)
        app.add_routes(system_routes)
        app.add_routes(streaming_routes)
        app.add_routes(extra_routes)
        _register_custom_routes(app)
        logging.info(log_text("web_routes_registered"))
    except Exception:
        logging.exception("Failed to register web route tables")
        raise


async def start_web_server(bot_instance: Bot) -> web.AppRunner | None:
    """Initialize and start the production aiohttp web server."""
    app = create_web_app(bot_instance)
    runner = web.AppRunner(app, access_log=None, shutdown_timeout=1.0)

    try:
        await runner.setup()
        site = web.TCPSite(runner, WEB_SERVER_HOST, WEB_SERVER_PORT)
        await site.start()
    except Exception:
        logging.exception(
            "Failed to start web server on %s:%s",
            WEB_SERVER_HOST,
            WEB_SERVER_PORT,
        )
        await runner.cleanup()
        return None

    logging.info(log_text("web_server_started", host=WEB_SERVER_HOST, port=WEB_SERVER_PORT))
    return runner


__all__ = ["create_web_app", "extract_custom_web_assets", "on_shutdown", "start_web_server"]
