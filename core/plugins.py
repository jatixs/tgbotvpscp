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


def _humanize_plugin_stem(stem: str) -> str:
    """Convert a snake_case/kebab-case filename stem into a readable title."""
    parts = [part for part in stem.replace("-", "_").split("_") if part]
    if not parts:
        return stem
    words = [part.upper() if part.lower() in _UPPERCASE_ACRONYMS else part.capitalize() for part in parts]
    return " ".join(words)


def _extract_python_plugin_meta(file_path: Path, stem: str) -> dict[str, Any]:
    """Read optional plugin metadata safely via AST without executing module code."""
    readable = _humanize_plugin_stem(stem)
    meta: dict[str, Any] = {
        "title_ru": readable,
        "title_en": readable,
        "has_explicit_title": False,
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

    explicit_title: str | dict[str, Any] | None = None
    button_key: str | None = None
    custom_strings: dict[str, Any] = {}

    for stmt in tree.body:
        if not isinstance(stmt, ast.Assign):
            continue
        for target in stmt.targets:
            if not isinstance(target, ast.Name):
                continue
            name = target.id
            if name in ("PLUGIN_TITLE", "PLUGIN_NAME", "MODULE_NAME"):
                val_str = _extract_str_constant(stmt.value)
                if val_str:
                    explicit_title = val_str
                elif isinstance(stmt.value, ast.Dict):
                    parsed = _extract_str_dict(stmt.value)
                    if parsed:
                        explicit_title = parsed
            elif name == "PLUGIN_DESCRIPTION":
                val_str = _extract_str_constant(stmt.value)
                if val_str:
                    meta["description"] = val_str[:140]
            elif name == "BUTTON_KEY":
                val_str = _extract_str_constant(stmt.value)
                if val_str:
                    button_key = val_str
            elif name == "_CUSTOM_STRINGS":
                parsed = _extract_str_dict(stmt.value)
                if parsed:
                    custom_strings = parsed
            elif name == "MODULE_TIER":
                if isinstance(stmt.value, ast.Constant) and stmt.value.value == 0:
                    meta["tier"] = "always_on"
                elif isinstance(stmt.value, ast.Attribute) and stmt.value.attr == "ALWAYS_ON":
                    meta["tier"] = "always_on"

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

    return meta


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
    modules_dir = custom_root / "modules"
    if modules_dir.is_dir() and _is_safe_child(modules_dir, custom_root):
        for py_file in sorted(modules_dir.glob("*.py"), key=lambda p: p.stem.lower()):
            if not py_file.is_file() or not _is_safe_child(py_file, modules_dir):
                continue
            if py_file.name.startswith("__") or not py_file.stem.isidentifier():
                continue
            plugin_id = f"module:{py_file.stem}"
            meta = _extract_python_plugin_meta(py_file, py_file.stem)
            if meta.get("has_explicit_title"):
                bot_titles_by_stem[py_file.stem] = (meta["title_ru"], meta["title_en"])
            entry: dict[str, Any] = {
                "id": plugin_id,
                "token": plugin_callback_token(plugin_id),
                "name": py_file.stem,
                "title_ru": meta["title_ru"],
                "title_en": meta["title_en"],
                "description": meta["description"],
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
    if routes_dir.is_dir() and _is_safe_child(routes_dir, custom_root):
        for py_file in sorted(routes_dir.glob("*.py"), key=lambda p: p.stem.lower()):
            if not py_file.is_file() or not _is_safe_child(py_file, routes_dir):
                continue
            if py_file.name.startswith("__") or not py_file.stem.isidentifier():
                continue
            route_stems.add(py_file.stem)
            plugin_id = plugin_id_for_web_route(py_file.stem)
            meta = _extract_python_plugin_meta(py_file, py_file.stem)
            if not meta.get("has_explicit_title") and py_file.stem in bot_titles_by_stem:
                meta["title_ru"], meta["title_en"] = bot_titles_by_stem[py_file.stem]
            entry = {
                "id": plugin_id,
                "token": plugin_callback_token(plugin_id),
                "name": py_file.stem,
                "title_ru": meta["title_ru"],
                "title_en": meta["title_en"],
                "description": meta["description"],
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
            entry = {
                "id": plugin_id,
                "token": plugin_callback_token(plugin_id),
                "name": rel_tpl,
                "title_ru": rel_tpl,
                "title_en": rel_tpl,
                "description": "",
                "category": "web_templates",
                "rel_path": tpl_file.relative_to(root).as_posix(),
                "module_name": None,
                "tier": None,
            }
            if include_state:
                entry["enabled"] = is_plugin_enabled(plugin_id)
            plugins.append(entry)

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
