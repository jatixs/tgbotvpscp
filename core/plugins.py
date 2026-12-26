"""
Custom plugins discovery, metadata extraction, and synchronized runtime toggling.

Manages extensions located inside the isolated ``custom/`` directory:
  - ``custom/modules/*.py``        -> bot modules (``module:<stem>``)
  - ``custom/web/routes/*.py``     -> WebUI route plugins (``web:<stem>``)
  - ``custom/web/templates/*.html`` -> standalone template overrides (``tpl:<rel>``)

State is persisted in ``bot.db`` (``plugins_config``) and shared in-process
between the Telegram bot and WebUI so changes take effect immediately.
"""
from __future__ import annotations

import ast
import hashlib
import logging
import re
from pathlib import Path
from typing import Any

from . import config, shared_state

PLUGIN_CATEGORIES: tuple[str, ...] = ("bot_modules", "web_routes", "web_templates")
_CATEGORY_ORDER: dict[str, int] = {cat: idx for idx, cat in enumerate(PLUGIN_CATEGORIES)}


def plugin_callback_token(plugin_id: str) -> str:
    """Return a deterministic short ASCII token safe for Telegram callback_data."""
    return hashlib.sha256(plugin_id.encode("utf-8")).hexdigest()[:12]


def plugin_id_for_bot_module(module_name: str) -> str | None:
    """Map ``custom.modules.<stem>`` to its canonical plugin ID, or None for core modules."""
    if not isinstance(module_name, str):
        return None
    prefix = "custom.modules."
    if not module_name.startswith(prefix):
        return None
    stem = module_name[len(prefix):]
    if not stem or "." in stem or not stem.isidentifier():
        return None
    return f"module:{stem}"


def plugin_id_for_web_route(stem: str) -> str:
    """Map a ``custom/web/routes/<stem>.py`` stem to its canonical plugin ID."""
    return f"web:{stem}"


def is_plugin_enabled(plugin_id: str) -> bool:
    """Return True if the custom plugin is enabled (safe even with mocked core.config)."""
    if not plugin_id:
        return True
    checker = getattr(config, "is_plugin_enabled", None)
    if callable(checker):
        return bool(checker(plugin_id))
    cfg = getattr(config, "PLUGINS_CONFIG", None)
    if isinstance(cfg, dict):
        return bool(cfg.get(plugin_id, True))
    return True


def _resolve_root(repo_root: Path | str | None = None) -> Path:
    base = getattr(config, "BASE_DIR", Path(__file__).resolve().parent.parent)
    return Path(repo_root if repo_root is not None else base).resolve()


def _is_safe_child(path: Path, parent: Path) -> bool:
    try:
        resolved_parent = parent.resolve()
        resolved_path = path.resolve()
        resolved_path.relative_to(resolved_parent)
        return not path.is_symlink()
    except (OSError, ValueError):
        return False


def _extract_str_constant(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value.strip()
    return None


def _extract_str_dict(node: ast.AST) -> dict[str, Any]:
    if not isinstance(node, ast.Dict):
        return {}
    result: dict[str, Any] = {}
    for k_node, v_node in zip(node.keys, node.values):
        key = _extract_str_constant(k_node) if k_node is not None else None
        if not key:
            continue
        val_str = _extract_str_constant(v_node)
        if val_str is not None:
            result[key] = val_str
        elif isinstance(v_node, ast.Dict):
            nested = _extract_str_dict(v_node)
            if nested:
                result[key] = nested
    return result


_UPPERCASE_ACRONYMS: frozenset[str] = frozenset(
    {"ai", "api", "cpu", "dns", "http", "https", "ip", "ram", "ssh", "ssl", "tls", "ui", "url", "vpn", "vps"}
)

# Maps SVG icon slugs (defined in core/static/css/icons.css) to their default HEX colors.
PLUGIN_ICON_HEX: dict[str, str] = {
    "sparkles": "#a855f7",
    "puzzle": "#3b82f6",
    "globe": "#6366f1",
    "database": "#10b981",
    "shield": "#10b981",
    "lock": "#f87171",
    "docker": "#2496ed",
    "xray": "#06b6d4",
    "terminal": "#06b6d4",
    "chart-bar": "#06b6d4",
    "radar": "#6366f1",
    "satellite": "#60a5fa",
    "rocket": "#a855f7",
    "fire": "#f97316",
    "clock": "#22c55e",
    "bell": "#facc15",
    "megaphone": "#f97316",
    "chat": "#60a5fa",
    "credit-card": "#10b981",
    "user": "#6366f1",
    "folder": "#eab308",
    "cloud": "#38bdf8",
    "refresh": "#4ade80",
    "lightning": "#eab308",
    "wrench": "#3b82f6",
    "document": "#9ca3af",
    "link": "#60a5fa",
    "code": "#a855f7",
    "monitor": "#60a5fa",
    "gear": "#9ca3af",
    "heart": "#ef4444",
    "snowflake": "#38bdf8",
}

# Backwards-compatible map of icon slug -> CSS class name in core/static/css/icons.css.
PLUGIN_ICON_CLASSES: dict[str, str] = {slug: f"icon-{slug}" for slug in PLUGIN_ICON_HEX}

_HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_INLINE_HEX_RE = re.compile(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
_CSS_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_CSS_RULE_RE = re.compile(r"([^{}]+)\{([^{}]+)\}")
_SVG_COLOR_ATTR_RE = re.compile(
    r"""(?:fill|stroke|stop-color)\s*[:=]\s*["']?(#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?)""",
    re.IGNORECASE,
)


def _normalize_hex_color(raw: str | None) -> str | None:
    """Validate and normalize #RGB or #RRGGBB into lowercase #rrggbb."""
    if not isinstance(raw, str):
        return None
    val = raw.strip()
    if not _HEX_COLOR_RE.fullmatch(val):
        return None
    if len(val) == 4:
        val = "#" + "".join(ch * 2 for ch in val[1:])
    return val.lower()


def _is_vibrant_hex(hex_color: str) -> bool:
    """Return True if a normalized #rrggbb color has noticeable saturation (not black/white/gray)."""
    r = int(hex_color[1:3], 16)
    g = int(hex_color[3:5], 16)
    b = int(hex_color[5:7], 16)
    return (max(r, g, b) - min(r, g, b)) >= 28


def _stylesheet_colors(css_file, static_dir):
    if css_file.is_file() and _is_safe_child(css_file, static_dir):
        try:
            css_text = _CSS_COMMENT_RE.sub("", css_file.read_text(encoding="utf-8", errors="ignore")[:65536])
            light_hex: str | None = None
            dark_hex: str | None = None
            for match in _CSS_RULE_RE.finditer(css_text):
                selector = match.group(1).strip().lower()
                body = match.group(2)
                is_dark_rule = ".dark" in selector or ".amoled" in selector
                for hex_match in _INLINE_HEX_RE.finditer(body):
                    norm = _normalize_hex_color(hex_match.group(0))
                    if not norm or not _is_vibrant_hex(norm):
                        continue
                    if is_dark_rule:
                        if dark_hex is None:
                            dark_hex = norm
                    elif light_hex is None:
                        light_hex = norm
                    if light_hex and dark_hex:
                        return light_hex, dark_hex
            if light_hex or dark_hex:
                return light_hex or dark_hex, dark_hex or light_hex
        except OSError:
            pass
    return None


def _extract_hex_colors_from_assets(root: Path, stem: str) -> tuple[str | None, str | None]:
    """Extract (light_hex, dark_hex) accent colors from custom/web/static/<stem>.{svg,css} or template."""
    static_dir = root / "custom" / "web" / "static"
    templates_dir = root / "custom" / "web" / "templates"

    # 1. Dedicated SVG icon file: custom/web/static/<stem>.svg
    svg_file = static_dir / f"{stem}.svg"
    if svg_file.is_file() and _is_safe_child(svg_file, static_dir):
        try:
            svg_text = svg_file.read_text(encoding="utf-8", errors="ignore")[:32768]
            for match in _SVG_COLOR_ATTR_RE.finditer(svg_text):
                norm = _normalize_hex_color(match.group(1))
                if norm and _is_vibrant_hex(norm):
                    return norm, norm
        except OSError:
            pass

    # 2. Plugin stylesheet: custom/web/static/<stem>.css (supports light & dark selectors)
    css_file = static_dir / f"{stem}.css"
    colors = _stylesheet_colors(css_file, static_dir)
    if colors:
        return colors

    # 3. Inline SVG inside custom/web/templates/<stem>.html
    tpl_file = templates_dir / f"{stem}.html"
    if tpl_file.is_file() and _is_safe_child(tpl_file, templates_dir):
        try:
            tpl_text = tpl_file.read_text(encoding="utf-8", errors="ignore")[:32768]
            for match in _SVG_COLOR_ATTR_RE.finditer(tpl_text):
                norm = _normalize_hex_color(match.group(1))
                if norm and _is_vibrant_hex(norm):
                    return norm, norm
        except OSError:
            pass

    return None, None


_CATEGORY_DEFAULT_ICONS: dict[str, str] = {
    "bot_modules": "puzzle",
    "web_routes": "globe",
    "web_templates": "code",
}

_EMOJI_ICON_HINTS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("✨", "🤖", "🧠"), "sparkles"),
    (("🐳", "📦"), "docker"),
    (("🛡️", "🛡"), "shield"),
    (("🔒", "🔐", "🔑"), "lock"),
    (("📊", "📈", "📉"), "chart-bar"),
    (("📡",), "radar"),
    (("🛰️", "🛰"), "satellite"),
    (("🚀",), "rocket"),
    (("🔥",), "fire"),
    (("⏱️", "⏱", "🕒", "⏰"), "clock"),
    (("🔔", "🚨"), "bell"),
    (("📣", "📢"), "megaphone"),
    (("💬", "💭"), "chat"),
    (("💳", "💰", "💵"), "credit-card"),
    (("👤", "👥"), "user"),
    (("📁", "📂", "💾"), "folder"),
    (("☁️", "☁"), "cloud"),
    (("🔄", "♻️"), "refresh"),
    (("⚡", "⚡️"), "lightning"),
    (("🔧", "🛠", "🛠️"), "wrench"),
    (("📄", "📝", "📋"), "document"),
    (("🔗",), "link"),
    (("🌐", "🌍", "🌎"), "globe"),
    (("💻", "🖥", "🖥️"), "monitor"),
    (("⌨️", "⌨"), "terminal"),
    (("❤️", "❤", "💓"), "heart"),
    (("❄️", "❄"), "snowflake"),
)

# (icon_slug, exact_tokens, prefix_tokens)
_CONTEXT_ICON_RULES: tuple[tuple[str, frozenset[str], tuple[str, ...]], ...] = (
    (
        "sparkles",
        frozenset(
            {
                "ai",
                "ии",
                "gpt",
                "chatgpt",
                "gemini",
                "openai",
                "claude",
                "llm",
                "copilot",
                "smart",
                "agent",
                "агент",
                "assistant",
                "ассистент",
            }
        ),
        ("нейро", "интеллект", "assist"),
    ),
    (
        "xray",
        frozenset(
            {
                "xray",
                "v2ray",
                "vless",
                "vmess",
                "trojan",
                "singbox",
                "marzban",
                "hysteria",
                "wireguard",
                "wg",
                "vpn",
                "proxy",
                "прокси",
            }
        ),
        ("tun", "xray", "vless"),
    ),
    (
        "docker",
        frozenset({"docker", "compose", "k8s", "kubernetes", "podman", "container", "containers"}),
        ("контейнер", "docker"),
    ),
    (
        "database",
        frozenset(
            {"db", "sql", "sqlite", "postgres", "postgresql", "mysql", "mariadb", "redis", "mongo", "mongodb", "бд"}
        ),
        ("баз", "databas", "storage"),
    ),
    (
        "shield",
        frozenset({"security", "firewall", "ufw", "iptables", "waf", "antivirus", "audit", "защита", "щит"}),
        ("безопасн", "аудит", "защит"),
    ),
    (
        "lock",
        frozenset(
            {"fail2ban", "ban", "auth", "oauth", "ssl", "tls", "cert", "certbot", "password", "secret", "key", "jwt"}
        ),
        ("парол", "сертификат", "ключ", "авториз"),
    ),
    (
        "terminal",
        frozenset({"ssh", "terminal", "shell", "bash", "console", "cmd", "cli", "tty", "vnc"}),
        ("терминал", "консол"),
    ),
    (
        "chart-bar",
        frozenset(
            {
                "stats",
                "stat",
                "metric",
                "metrics",
                "chart",
                "charts",
                "graph",
                "analytics",
                "telemetry",
                "grafana",
                "prometheus",
            }
        ),
        ("статист", "метрик", "график", "аналитик"),
    ),
    (
        "radar",
        frozenset(
            {
                "network",
                "net",
                "traffic",
                "ping",
                "dns",
                "ip",
                "ipv6",
                "port",
                "ports",
                "bandwidth",
                "сеть",
                "трафик",
                "пинг",
            }
        ),
        ("сетев", "трафик"),
    ),
    (
        "rocket",
        frozenset({"speedtest", "speed", "benchmark", "deploy", "boost"}),
        ("скорост", "бенчмарк", "деплой"),
    ),
    (
        "fire",
        frozenset({"top", "cpu", "load", "process", "processes", "stress", "temp", "thermal"}),
        ("нагрузк", "процесс", "температур"),
    ),
    (
        "clock",
        frozenset({"uptime", "cron", "schedule", "scheduler", "timer", "interval", "history", "аптайм", "таймер"}),
        ("расписан", "истори"),
    ),
    (
        "bell",
        frozenset({"alert", "alerts", "notif", "notification", "notifications", "alarm", "remind", "reminder", "push"}),
        ("уведомлен", "алерт", "напоминан"),
    ),
    (
        "megaphone",
        frozenset({"broadcast", "announce", "announcement", "news", "channel", "campaign"}),
        ("рассылк", "объявлен", "новост"),
    ),
    (
        "chat",
        frozenset({"chat", "helpdesk", "support", "ticket", "tickets", "feedback", "dialog", "чат"}),
        ("поддержк", "тикет", "сообщен"),
    ),
    (
        "credit-card",
        frozenset(
            {"billing", "pay", "payment", "payments", "invoice", "price", "tariff", "subscription", "биллинг", "тариф"}
        ),
        ("оплат", "платеж", "подписк"),
    ),
    (
        "user",
        frozenset({"user", "users", "account", "accounts", "profile", "member", "rbac", "role", "roles"}),
        ("пользовател", "аккаунт", "профил"),
    ),
    (
        "folder",
        frozenset({"backup", "backups", "archive", "file", "files", "disk", "sftp", "ftp", "бэкап"}),
        ("резерв", "файл", "архив", "диск"),
    ),
    (
        "cloud",
        frozenset({"cloud", "s3", "gdrive", "dropbox", "sync", "cdn", "cloudflare"}),
        ("облак", "синхрониз"),
    ),
    (
        "refresh",
        frozenset({"update", "updates", "upgrade", "restart", "reboot", "reload", "watchdog", "рестарт"}),
        ("обновлен", "перезагруз"),
    ),
    (
        "lightning",
        frozenset({"optimize", "tune", "cache", "turbo", "auto", "webhook", "trigger"}),
        ("оптимиз", "ускор", "автомат"),
    ),
    (
        "wrench",
        frozenset({"selftest", "diag", "diagnostic", "doctor", "fix", "repair", "tool", "tools"}),
        ("утилит", "диагност", "инструмент"),
    ),
    (
        "document",
        frozenset(
            {"log", "logs", "journal", "report", "reports", "export", "doc", "docs", "note", "notes", "лог", "журнал"}
        ),
        ("отчет", "отчёт", "заметк"),
    ),
    (
        "link",
        frozenset({"link", "links", "url", "shortener", "redirect", "invite"}),
        ("ссылк", "редирект"),
    ),
    (
        "code",
        frozenset({"template", "templates", "html", "css", "script", "code", "api", "json", "widget"}),
        ("шаблон", "виджет", "скрипт"),
    ),
    (
        "globe",
        frozenset({"web", "site", "domain", "http", "https", "nginx", "caddy", "apache", "geo", "сайт", "домен"}),
        ("веб",),
    ),
    (
        "heart",
        frozenset({"health", "healthcheck", "heartbeat", "alive", "status", "пульс"}),
        ("здоров",),
    ),
    (
        "snowflake",
        frozenset({"holiday", "snow", "winter", "festive", "снег", "зима"}),
        ("праздник",),
    ),
    (
        "monitor",
        frozenset(
            {"node", "nodes", "server", "servers", "host", "vps", "monitor", "monitoring", "нода", "ноды", "сервер"}
        ),
        ("монитор", "сервер"),
    ),
)

_TOKEN_RE = re.compile(r"[a-zA-Zа-яА-ЯёЁ0-9]+")


def _normalize_icon_slug(raw_icon: str | None) -> str | None:
    if not isinstance(raw_icon, str):
        return None
    slug = raw_icon.strip().lower()
    if slug.startswith("icon-"):
        slug = slug[5:]
    return slug if slug in PLUGIN_ICON_CLASSES else None


def _tokenize_context(text: str) -> list[str]:
    if not text:
        return []
    return [tok.lower() for tok in _TOKEN_RE.findall(text.replace("_", " ").replace("-", " "))]


def resolve_plugin_icon(
    name: str,
    title_ru: str,
    title_en: str,
    description: str,
    category: str,
    *,
    explicit_icon: str | None = None,
) -> tuple[str, str]:
    """Select an SVG icon slug and CSS class from icons.css based on plugin context."""
    explicit = _normalize_icon_slug(explicit_icon)
    if explicit:
        return explicit, PLUGIN_ICON_CLASSES[explicit]

    scores: dict[str, int] = {}

    title_blob = f"{title_ru} {title_en}"
    for emojis, slug in _EMOJI_ICON_HINTS:
        if any(emoji in title_blob for emoji in emojis):
            scores[slug] = scores.get(slug, 0) + 5

    weighted_sources = (
        (_tokenize_context(name), 6),
        (_tokenize_context(title_ru), 5),
        (_tokenize_context(title_en), 5),
        (_tokenize_context(description), 2),
    )

    for tokens, weight in weighted_sources:
        if not tokens:
            continue
        unique_tokens = set(tokens)
        for slug, exact_set, prefixes in _CONTEXT_ICON_RULES:
            for tok in unique_tokens:
                if tok in exact_set or (len(tok) >= 4 and any(tok.startswith(pref) for pref in prefixes)):
                    scores[slug] = scores.get(slug, 0) + weight

    if scores:
        best_slug = max(scores.items(), key=lambda item: item[1])[0]
        return best_slug, PLUGIN_ICON_CLASSES[best_slug]

    fallback = _CATEGORY_DEFAULT_ICONS.get(category, "puzzle")
    return fallback, PLUGIN_ICON_CLASSES[fallback]


def _humanize_plugin_stem(stem: str) -> str:
    """Convert a snake_case/kebab-case filename stem into a readable title."""
    parts = [part for part in stem.replace("-", "_").split("_") if part]
    if not parts:
        return stem
    words = [part.upper() if part.lower() in _UPPERCASE_ACRONYMS else part.capitalize() for part in parts]
    return " ".join(words)


def resolve_plugin_icon_colors(
    icon_slug: str,
    *,
    explicit_color: str | dict[str, Any] | None = None,
    asset_colors: tuple[str | None, str | None] = (None, None),
) -> tuple[str, str]:
    """Resolve (light_hex, dark_hex) for a plugin icon: explicit HEX -> plugin SVG/CSS HEX -> SVG base HEX."""
    if isinstance(explicit_color, dict):
        light = _normalize_hex_color(explicit_color.get("light") or explicit_color.get("default"))
        dark = _normalize_hex_color(explicit_color.get("dark"))
        if light or dark:
            fallback = PLUGIN_ICON_HEX.get(icon_slug, "#3b82f6")
            return light or dark or fallback, dark or light or fallback
    else:
        single = _normalize_hex_color(explicit_color)
        if single:
            return single, single

    asset_light, asset_dark = asset_colors
    if asset_light or asset_dark:
        return asset_light or asset_dark, asset_dark or asset_light

    default_hex = PLUGIN_ICON_HEX.get(icon_slug, "#3b82f6")
    return default_hex, default_hex


def _assign_plugin_title(meta, readable, explicit_title, button_key, custom_strings):
    if isinstance(explicit_title, dict):
        meta["title_ru"] = str(explicit_title.get("ru") or explicit_title.get("en") or readable)
        meta["title_en"] = str(explicit_title.get("en") or explicit_title.get("ru") or readable)
        meta["has_explicit_title"] = True
    elif isinstance(explicit_title, str) and explicit_title:
        meta["title_ru"] = explicit_title
        meta["title_en"] = explicit_title
        meta["has_explicit_title"] = True
    elif button_key and custom_strings:
        ru_map = custom_strings.get("ru") if isinstance(custom_strings.get("ru"), dict) else {}
        en_map = custom_strings.get("en") if isinstance(custom_strings.get("en"), dict) else {}
        ru_label = ru_map.get(button_key)
        en_label = en_map.get(button_key)
        if isinstance(ru_label, str) and ru_label.strip():
            meta["title_ru"] = ru_label.strip()
            meta["has_explicit_title"] = True
        if isinstance(en_label, str) and en_label.strip():
            meta["title_en"] = en_label.strip()
            meta["has_explicit_title"] = True


def _plugin_literal(value):
    if isinstance(value, ast.Dict):
        return _extract_str_dict(value)
    return _extract_str_constant(value)


def _read_plugin_assignments(tree, meta):
    fields = {}
    names = {"PLUGIN_TITLE", "PLUGIN_NAME", "MODULE_NAME", "PLUGIN_DESCRIPTION", "PLUGIN_ICON",
             "PLUGIN_COLOR", "PLUGIN_ICON_COLOR", "BUTTON_KEY", "_CUSTOM_STRINGS"}
    for stmt in tree.body:
        if not isinstance(stmt, ast.Assign):
            continue
        for target in stmt.targets:
            if not isinstance(target, ast.Name):
                continue
            name = target.id
            if name == "MODULE_TIER":
                if isinstance(stmt.value, ast.Constant) and stmt.value.value == 0:
                    meta["tier"] = "always_on"
                elif isinstance(stmt.value, ast.Attribute) and stmt.value.attr == "ALWAYS_ON":
                    meta["tier"] = "always_on"
            elif name in names:
                _read_plugin_field(name, stmt.value, meta, fields)
    return fields


def _read_plugin_field(name, expr, meta, fields):
    if name in ("PLUGIN_TITLE", "PLUGIN_NAME", "MODULE_NAME"):
        if title := _plugin_literal(expr):
            fields["title"] = title
    elif name in ("PLUGIN_COLOR", "PLUGIN_ICON_COLOR"):
        if color := _plugin_literal(expr):
            meta["icon_color"] = color
    elif name == "_CUSTOM_STRINGS":
        if strings := _extract_str_dict(expr):
            fields["strings"] = strings
    elif value := _extract_str_constant(expr):
        if name == "PLUGIN_DESCRIPTION":
            meta["description"] = value[:140]
        elif name == "PLUGIN_ICON":
            meta["icon"] = value
        elif name == "BUTTON_KEY":
            fields["button"] = value


def _extract_python_plugin_meta(file_path: Path, stem: str) -> dict[str, Any]:
    """Read optional plugin metadata safely via AST without executing module code."""
    readable = _humanize_plugin_stem(stem)
    meta: dict[str, Any] = {
        "title_ru": readable,
        "title_en": readable,
        "has_explicit_title": False,
        "icon": None,
        "icon_color": None,
        "description": "",
        "tier": "on_demand",
    }
    try:
        source = file_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return meta

    try:
        tree = ast.parse(source)
    except SyntaxError:
        if "MODULE_TIER = 0" in source or "ModuleTier.ALWAYS_ON" in source:
            meta["tier"] = "always_on"
        return meta

    docstring = ast.get_docstring(tree) or ""
    for line in docstring.splitlines():
        cleaned = line.strip()
        if cleaned:
            meta["description"] = cleaned[:140]
            break

    fields = _read_plugin_assignments(tree, meta)
    explicit_title = fields.get("title")
    button_key = fields.get("button")
    custom_strings = fields.get("strings", {})
    _assign_plugin_title(meta, readable, explicit_title, button_key, custom_strings)

    return meta


def _collect_template_plugins(root, custom_root, route_stems, include_state, plugins):
    templates_dir = custom_root / "web" / "templates"
    if templates_dir.is_dir() and _is_safe_child(templates_dir, custom_root):
        for tpl_file in sorted(templates_dir.rglob("*.html"), key=lambda p: p.as_posix().lower()):
            if not tpl_file.is_file() or not _is_safe_child(tpl_file, templates_dir):
                continue
            if tpl_file.name.startswith("__"):
                continue
            if tpl_file.parent == templates_dir and tpl_file.stem in route_stems:
                continue
            rel_tpl = tpl_file.relative_to(templates_dir).as_posix()
            plugin_id = f"tpl:{rel_tpl}"
            tpl_title = _humanize_plugin_stem(tpl_file.stem)
            icon_slug, icon_class = resolve_plugin_icon(
                tpl_file.stem,
                tpl_title,
                tpl_title,
                "",
                "web_templates",
            )
            asset_colors = _extract_hex_colors_from_assets(root, tpl_file.stem)
            icon_color, icon_color_dark = resolve_plugin_icon_colors(
                icon_slug,
                asset_colors=asset_colors,
            )
            entry = {
                "id": plugin_id,
                "token": plugin_callback_token(plugin_id),
                "name": rel_tpl,
                "title_ru": tpl_title,
                "title_en": tpl_title,
                "description": "",
                "icon": icon_slug,
                "icon_class": icon_class,
                "icon_color": icon_color,
                "icon_color_dark": icon_color_dark,
                "category": "web_templates",
                "rel_path": tpl_file.relative_to(root).as_posix(),
                "module_name": None,
                "tier": None,
            }
            if include_state:
                entry["enabled"] = is_plugin_enabled(plugin_id)
            plugins.append(entry)


def _python_plugin_files(directory, custom_root):
    if not directory.is_dir() or not _is_safe_child(directory, custom_root):
        return
    for path in sorted(directory.glob("*.py"), key=lambda p: p.stem.lower()):
        if not path.is_file() or not _is_safe_child(path, directory):
            continue
        if path.name.startswith("__") or not path.stem.isidentifier():
            continue
        yield path


def discover_custom_plugins(
    repo_root: Path | str | None = None,
    *,
    include_state: bool = True,
) -> list[dict[str, Any]]:
    """Discover all toggleable plugins inside ``custom/``."""
    root = _resolve_root(repo_root)
    custom_root = root / "custom"
    if not custom_root.is_dir() or custom_root.is_symlink():
        return []

    plugins: list[dict[str, Any]] = []

    # 1. Bot modules: custom/modules/*.py
    bot_titles_by_stem: dict[str, tuple[str, str]] = {}
    bot_icons_by_stem: dict[str, tuple[str, str]] = {}
    bot_colors_by_stem: dict[str, tuple[str, str]] = {}
    modules_dir = custom_root / "modules"
    for py_file in _python_plugin_files(modules_dir, custom_root):
        plugin_id = f"module:{py_file.stem}"
        meta = _extract_python_plugin_meta(py_file, py_file.stem)
        if meta.get("has_explicit_title"):
            bot_titles_by_stem[py_file.stem] = (meta["title_ru"], meta["title_en"])
        icon_slug, icon_class = resolve_plugin_icon(
            py_file.stem,
            meta["title_ru"],
            meta["title_en"],
            meta["description"],
            "bot_modules",
            explicit_icon=meta.get("icon"),
        )
        asset_colors = _extract_hex_colors_from_assets(root, py_file.stem)
        icon_color, icon_color_dark = resolve_plugin_icon_colors(
            icon_slug,
            explicit_color=meta.get("icon_color"),
            asset_colors=asset_colors,
        )
        bot_icons_by_stem[py_file.stem] = (icon_slug, icon_class)
        bot_colors_by_stem[py_file.stem] = (icon_color, icon_color_dark)
        entry: dict[str, Any] = {
            "id": plugin_id,
            "token": plugin_callback_token(plugin_id),
            "name": py_file.stem,
            "title_ru": meta["title_ru"],
            "title_en": meta["title_en"],
            "description": meta["description"],
            "icon": icon_slug,
            "icon_class": icon_class,
            "icon_color": icon_color,
            "icon_color_dark": icon_color_dark,
            "category": "bot_modules",
            "rel_path": py_file.relative_to(root).as_posix(),
            "module_name": f"custom.modules.{py_file.stem}",
            "tier": meta["tier"],
        }
        if include_state:
            entry["enabled"] = is_plugin_enabled(plugin_id)
        plugins.append(entry)

    # 2. WebUI route plugins: custom/web/routes/*.py
    route_stems: set[str] = set()
    routes_dir = custom_root / "web" / "routes"
    for py_file in _python_plugin_files(routes_dir, custom_root):
        route_stems.add(py_file.stem)
        plugin_id = plugin_id_for_web_route(py_file.stem)
        meta = _extract_python_plugin_meta(py_file, py_file.stem)
        if not meta.get("has_explicit_title") and py_file.stem in bot_titles_by_stem:
            meta["title_ru"], meta["title_en"] = bot_titles_by_stem[py_file.stem]
        if not meta.get("icon") and py_file.stem in bot_icons_by_stem:
            icon_slug, icon_class = bot_icons_by_stem[py_file.stem]
        else:
            icon_slug, icon_class = resolve_plugin_icon(
                py_file.stem,
                meta["title_ru"],
                meta["title_en"],
                meta["description"],
                "web_routes",
                explicit_icon=meta.get("icon"),
            )
        if (
            not meta.get("icon_color")
            and py_file.stem in bot_colors_by_stem
            and bot_icons_by_stem.get(py_file.stem, (None,))[0] == icon_slug
        ):
            icon_color, icon_color_dark = bot_colors_by_stem[py_file.stem]
        else:
            asset_colors = _extract_hex_colors_from_assets(root, py_file.stem)
            icon_color, icon_color_dark = resolve_plugin_icon_colors(
                icon_slug,
                explicit_color=meta.get("icon_color"),
                asset_colors=asset_colors,
            )
        entry = {
            "id": plugin_id,
            "token": plugin_callback_token(plugin_id),
            "name": py_file.stem,
            "title_ru": meta["title_ru"],
            "title_en": meta["title_en"],
            "description": meta["description"],
            "icon": icon_slug,
            "icon_class": icon_class,
            "icon_color": icon_color,
            "icon_color_dark": icon_color_dark,
            "category": "web_routes",
            "rel_path": py_file.relative_to(root).as_posix(),
            "module_name": None,
            "tier": None,
        }
        if include_state:
            entry["enabled"] = is_plugin_enabled(plugin_id)
        plugins.append(entry)

    # 3. Standalone WebUI template overrides: custom/web/templates/**/*.html
    # Templates paired with a custom route (same stem) are controlled by that web route plugin.
    _collect_template_plugins(root, custom_root, route_stems, include_state, plugins)

    plugins.sort(key=lambda item: (_CATEGORY_ORDER.get(item["category"], 99), item["name"].lower()))
    return plugins


def get_plugin_display_title(plugin: dict[str, Any], lang: str = "ru") -> str:
    """Return the localized display title for a discovered plugin."""
    key = "title_ru" if lang == "ru" else "title_en"
    return str(plugin.get(key) or plugin.get("name") or plugin.get("id") or "")


def plugin_id_for_template(
    template_name: str,
    repo_root: Path | str | None = None,
) -> str | None:
    """Return the controlling plugin ID for a template inside ``custom/web/templates/``."""
    if not isinstance(template_name, str) or not template_name.strip():
        return None
    normalized = template_name.replace("\\", "/").lstrip("/")
    if not normalized or ".." in normalized.split("/"):
        return None

    root = _resolve_root(repo_root)
    templates_dir = root / "custom" / "web" / "templates"
    candidate = templates_dir / normalized
    if not candidate.is_file() or not _is_safe_child(candidate, templates_dir):
        return None

    routes_dir = root / "custom" / "web" / "routes"
    if candidate.parent == templates_dir:
        paired_route = routes_dir / f"{candidate.stem}.py"
        if paired_route.is_file() and _is_safe_child(paired_route, routes_dir):
            return plugin_id_for_web_route(candidate.stem)

    return f"tpl:{normalized}"


def find_plugin_by_token(
    token: str,
    repo_root: Path | str | None = None,
) -> dict[str, Any] | None:
    """Look up a discovered custom plugin by its short callback token."""
    if not token:
        return None
    for plugin in discover_custom_plugins(repo_root=repo_root):
        if plugin["token"] == token:
            return plugin
    return None


def get_plugins_payload(
    lang: str = "ru",
    repo_root: Path | str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, bool]]:
    """Build JSON-ready plugin metadata list and ``{plugin_id: enabled}`` state map."""
    discovered = discover_custom_plugins(repo_root=repo_root, include_state=True)
    items: list[dict[str, Any]] = []
    state_map: dict[str, bool] = {}
    for plugin in discovered:
        enabled = bool(plugin.get("enabled", True))
        state_map[plugin["id"]] = enabled
        items.append(
            {
                "id": plugin["id"],
                "name": plugin["name"],
                "title": get_plugin_display_title(plugin, lang),
                "description": plugin["description"],
                "icon": plugin.get("icon"),
                "icon_class": plugin.get("icon_class"),
                "icon_color": plugin.get("icon_color"),
                "icon_color_dark": plugin.get("icon_color_dark"),
                "category": plugin["category"],
                "rel_path": plugin["rel_path"],
                "tier": plugin["tier"],
                "enabled": enabled,
            }
        )
    return items, state_map


async def apply_plugins_config_async(
    updates: dict[str, Any],
    *,
    lang: str = "ru",
    repo_root: Path | str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, bool]]:
    """
    Validate, persist, and immediately apply custom plugin enable/disable states.

    Synchronizes both ``bot.db`` (``plugins_config``) and the live ``ModuleOrchestrator``
    instance so changes made from either WebUI or Telegram take effect immediately.
    """
    discovered = discover_custom_plugins(repo_root=repo_root, include_state=True)
    discovered_by_id = {p["id"]: p for p in discovered}

    sanitized: dict[str, bool] = {}
    if isinstance(updates, dict):
        for plugin_id, raw_value in updates.items():
            if plugin_id in discovered_by_id:
                sanitized[plugin_id] = bool(raw_value)

    if sanitized:
        await config.save_plugins_config_async(sanitized)

    orchestrator = getattr(shared_state, "ORCHESTRATOR", None)
    if orchestrator is not None and hasattr(orchestrator, "set_module_enabled"):
        for plugin_id, enabled in sanitized.items():
            plugin = discovered_by_id.get(plugin_id)
            module_name = plugin.get("module_name") if plugin else None
            if module_name:
                try:
                    await orchestrator.set_module_enabled(module_name, enabled)
                except Exception as exc:
                    logging.error("Failed to apply runtime state for plugin %s: %s", plugin_id, exc, exc_info=True)

    return get_plugins_payload(lang=lang, repo_root=repo_root)
