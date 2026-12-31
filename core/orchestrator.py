"""
Memory Orchestrator — Lazy Module Loader for VPS Manager Bot.

Manages the lifecycle of bot modules to minimize RAM usage on low-resource VPS.
Modules are divided into tiers:
  - ALWAYS_ON  (Tier 0): Loaded at startup, never unloaded (e.g., notifications).
  - ON_DEMAND  (Tier 1): Loaded when a user triggers them, unloaded after TTL.

The orchestrator registers lightweight proxy handlers at startup. When a user
triggers a command, the proxy loads the real module via importlib and delegates.
After a period of inactivity (TTL), the module is unloaded from sys.modules and
gc.collect() is called to free memory.
"""

import asyncio
import gc
import importlib
import importlib.util
import inspect
import logging
import os
import sys
import time
from dataclasses import dataclass, field
from enum import Enum
from functools import partial
from pathlib import Path

import psutil

from .i18n import log_text
from .plugins import is_plugin_enabled as _is_plugin_enabled
from .plugins import plugin_id_for_bot_module


def _filter_kwargs(func, kwargs: dict) -> dict:
    """Filters kwargs to only pass arguments that the target function actually accepts."""
    sig = inspect.signature(func)
    if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()):
        return kwargs
    valid_keys = {
        p.name for p in sig.parameters.values()
        if p.kind in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY)
    }
    return {k: v for k, v in kwargs.items() if k in valid_keys}


class ModuleTier(Enum):
    """Module loading tier."""
    ALWAYS_ON = 0
    ON_DEMAND = 1


class ModuleState(Enum):
    """Module lifecycle state."""
    UNLOADED = "unloaded"
    LOADING = "loading"
    LOADED = "loaded"
    DISABLED = "disabled"


@dataclass
class ModuleInfo:
    """Metadata for a registered module."""
    name: str
    tier: ModuleTier
    state: ModuleState = ModuleState.UNLOADED
    enabled: bool = True
    handlers_registered: bool = False
    last_used: float = 0.0
    load_count: int = 0
    last_load_time_ms: float = 0.0
    rss_delta_bytes: int = 0
    has_background_tasks: bool = False
    background_tasks: list = field(default_factory=list)
    # Snapshot of sys.modules keys BEFORE loading this module
    _pre_load_modules: set = field(default_factory=set, repr=False)


def _make_plugin_enabled_filter(plugin_id: str):
    """Create a lightweight aiogram-compatible filter checking live plugin state."""
    def _plugin_enabled_filter(*_args, **_kwargs) -> bool:
        return _is_plugin_enabled(plugin_id)

    _plugin_enabled_filter.__name__ = f"plugin_enabled_{plugin_id}"
    return _plugin_enabled_filter


def _wrap_keyboard_hook(plugin_id: str, plugin_fn, fallback_fn):
    """Guard a keyboard monkey-patch installed by a custom plugin."""
    def _guarded_keyboard_fn(*args, **kwargs):
        if _is_plugin_enabled(plugin_id):
            return plugin_fn(*args, **kwargs)
        return fallback_fn(*args, **kwargs)

    _guarded_keyboard_fn.__name__ = getattr(plugin_fn, "__name__", "guarded_keyboard_hook")
    return _guarded_keyboard_fn


def _attach_filter_to_router(router, enabled_filter) -> None:
    """Attach a live plugin-enabled filter to a router and any nested sub-routers."""
    for observer_name in ("message", "callback_query"):
        observer = getattr(router, observer_name, None)
        if observer is not None and hasattr(observer, "filter"):
            observer.filter(enabled_filter)
    for sub_router in getattr(router, "sub_routers", ()) or ():
        _attach_filter_to_router(sub_router, enabled_filter)


class _CustomEventObserverProxy:
    """Wraps dp.message or dp.callback_query to prepend a live plugin-enabled filter."""

    def __init__(self, observer, enabled_filter, *, insert_before_fallback: bool = False):
        self._observer = observer
        self._enabled_filter = enabled_filter
        self._insert_before_fallback = insert_before_fallback

    def _move_before_fallback(self, before_count: int) -> None:
        if not self._insert_before_fallback:
            return
        handlers = getattr(self._observer, "handlers", None)
        if not isinstance(handlers, list) or len(handlers) <= before_count:
            return
        fallback_idx = None
        for idx, handler_obj in enumerate(handlers[:before_count]):
            cb = getattr(handler_obj, "callback", None)
            if getattr(cb, "__name__", "") == "unrecognized_message_handler":
                fallback_idx = idx
                break
        if fallback_idx is not None:
            added = handlers[before_count:]
            del handlers[before_count:]
            for offset, handler_obj in enumerate(added):
                handlers.insert(fallback_idx + offset, handler_obj)

    def __call__(self, *filters):
        def decorator(func):
            handlers = getattr(self._observer, "handlers", None)
            before_count = len(handlers) if isinstance(handlers, list) else 0
            result = self._observer(self._enabled_filter, *filters)(func)
            self._move_before_fallback(before_count)
            return result

        return decorator

    def register(self, callback, *filters):
        handlers = getattr(self._observer, "handlers", None)
        before_count = len(handlers) if isinstance(handlers, list) else 0
        result = self._observer.register(callback, self._enabled_filter, *filters)
        self._move_before_fallback(before_count)
        return result

    def __getattr__(self, attr):
        return getattr(self._observer, attr)


class _CustomPluginDispatcher:
    """Dispatcher wrapper that guards every handler/router of a custom plugin."""

    def __init__(self, real_dp, plugin_id: str):
        self._dp = real_dp
        self._plugin_id = plugin_id
        self._enabled_filter = _make_plugin_enabled_filter(plugin_id)
        self.message = _CustomEventObserverProxy(
            real_dp.message, self._enabled_filter, insert_before_fallback=True
        )
        self.callback_query = _CustomEventObserverProxy(
            real_dp.callback_query, self._enabled_filter, insert_before_fallback=False
        )

    def include_router(self, router):
        _attach_filter_to_router(router, self._enabled_filter)
        return self._dp.include_router(router)

    def __getattr__(self, attr):
        return getattr(self._dp, attr)


class HandlerCollector:
    """
    Mimics the Aiogram Dispatcher API to capture handler registrations.

    When a module calls register_handlers(collector), the collector records
    each handler's filters and function name without actually registering
    them on the real Dispatcher.
    """

    def __init__(self):
        self.message_handlers: list[tuple[tuple, str]] = []
        self.callback_handlers: list[tuple[tuple, str]] = []
        self._routers: list = []

    def message(self, *filters):
        """Capture message handler registration."""
        def decorator(func):
            self.message_handlers.append((filters, func.__name__))
            return func
        return decorator

    def callback_query(self, *filters):
        """Capture callback_query handler registration."""
        obj = _CallbackQueryCollector(self)
        return obj(*filters)

    def include_router(self, router):
        """Capture router inclusion — extract handlers from the router."""
        self._routers.append(router)


class _CallbackQueryCollector:
    """
    Helper that handles both decorator-style and .register() style
    callback_query registrations.
    """

    def __init__(self, collector: HandlerCollector):
        self._collector = collector

    def __call__(self, *filters):
        """decorator-style: dp.callback_query(F.data == "x")(handler)"""
        def decorator(func):
            self._collector.callback_handlers.append((filters, func.__name__))
            return func
        return decorator

    def register(self, handler, *filters):
        """register-style: dp.callback_query.register(handler, filter)"""
        self._collector.callback_handlers.append((filters, handler.__name__))


class _DispatcherProxy:
    """
    Wraps a HandlerCollector to present the same API as aiogram.Dispatcher.

    Modules call dp.message(...), dp.callback_query(...), dp.callback_query.register(...),
    and dp.include_router(...). This proxy captures all of them.
    """

    def __init__(self, collector: HandlerCollector):
        self._collector = collector
        self.callback_query = _CallbackQueryCollector(collector)

    def message(self, *filters):
        return self._collector.message(*filters)

    def include_router(self, router):
        self._collector.include_router(router)


class ModuleOrchestrator:
    """
    Central orchestrator for lazy module loading/unloading.

    Usage:
        orchestrator = ModuleOrchestrator(dp, bot, module_config, unload_ttl=300)
        await orchestrator.setup()
        await orchestrator.start_gc()
        ...
        await orchestrator.shutdown()
    """

    def __init__(self, dp, bot, module_config: dict[str, dict], unload_ttl: int = 300):
        """
        Args:
            dp: The real aiogram Dispatcher.
            bot: The aiogram Bot instance.
            module_config: Dict mapping module name to config dict with keys:
                - "tier": ModuleTier
                - "admin_only": bool (optional)
                - "root_only": bool (optional)
            unload_ttl: Seconds of inactivity before unloading ON_DEMAND modules.
        """
        self._dp = dp
        self._bot = bot
        self._config = module_config
        self._module_imports = {}
        root = Path(__file__).resolve().parent.parent
        for namespace in ("modules", "modules.custom", "custom.modules"):
            directory = root.joinpath(*namespace.split("."))
            if directory.resolve() != directory:
                continue
            for source in directory.glob("*.py"):
                name = f"{namespace}.{source.stem}"
                if source.is_symlink() or not source.is_file():
                    continue
                if name in module_config and source.stem.isidentifier() and not source.stem.startswith("__"):
                    # Bind lazy imports to names discovered in the installation, once at startup.
                    self._module_imports[name] = (source, partial(importlib.import_module, name))
        self._unload_ttl = unload_ttl
        self._modules: dict[str, ModuleInfo] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._gc_task: asyncio.Task | None = None
        self._background_tasks: set[asyncio.Task] = set()
        self._setup_done = False

    @property
    def background_tasks(self) -> set[asyncio.Task]:
        """All background tasks started by modules."""
        return self._background_tasks

    async def setup(self):
        """
        Initialize the orchestrator:
          1. For custom plugins in custom/modules/: load with live enable/disable guards when enabled.
          2. For ALWAYS_ON core modules: import, register handlers, start tasks.
          3. For ON_DEMAND core modules: collect handlers via proxy, register proxies.
        """
        logging.info(log_text("orchestrator_setup_start"))

        for module_name, mod_config in self._config.items():
            tier = mod_config["tier"]
            plugin_id = plugin_id_for_bot_module(module_name)
            is_enabled = _is_plugin_enabled(plugin_id) if plugin_id else True
            info = ModuleInfo(name=module_name, tier=tier, enabled=is_enabled)
            self._modules[module_name] = info
            self._locks[module_name] = asyncio.Lock()

            if plugin_id is not None:
                if is_enabled:
                    await self._load_custom_module(module_name, info, plugin_id)
                else:
                    info.state = ModuleState.DISABLED
                    logging.info("🧩 Custom plugin %s is disabled; skipped at startup.", module_name)
            elif tier == ModuleTier.ALWAYS_ON:
                await self._load_always_on(module_name, info)
            else:
                self._register_lazy_handlers(module_name, info)

        self._setup_done = True
        loaded = sum(1 for m in self._modules.values() if m.state == ModuleState.LOADED)
        total = len(self._modules)
        logging.info(log_text("orchestrator_setup_complete", loaded=loaded, total=total))

    def _ensure_custom_module_import_registered(self, module_name: str) -> bool:
        """Dynamically bind a newly added custom/modules/<stem>.py file if safe."""
        if module_name in self._module_imports:
            return True
        plugin_id = plugin_id_for_bot_module(module_name)
        if not plugin_id:
            return False
        stem = module_name.split(".", 2)[2]
        root = Path(__file__).resolve().parent.parent
        custom_dir = root / "custom" / "modules"
        source = custom_dir / f"{stem}.py"
        if (
            custom_dir.resolve() != custom_dir
            or not custom_dir.is_dir()
            or source.is_symlink()
            or not source.is_file()
            or source.resolve() != source
        ):
            return False
        for pkg_dir in (root / "custom", custom_dir):
            init_file = pkg_dir / "__init__.py"
            if not init_file.exists() and not init_file.is_symlink():
                try:
                    init_file.write_text("# Auto-generated package marker\n", encoding="utf-8")
                except OSError:
                    pass
        self._module_imports[module_name] = (source, partial(importlib.import_module, module_name))
        return True

    def _start_module_background_tasks(self, module, info: ModuleInfo) -> None:
        if not hasattr(module, "start_background_tasks"):
            return
        info.has_background_tasks = True
        if any(task and not task.done() for task in info.background_tasks):
            return
        info.background_tasks.clear()
        tasks = module.start_background_tasks(self._bot)
        if tasks:
            for task in tasks:
                self._background_tasks.add(task)
                task.add_done_callback(self._background_tasks.discard)
                info.background_tasks.append(task)

    async def _stop_module_background_tasks(self, info: ModuleInfo) -> None:
        for task in info.background_tasks:
            if task and not task.done():
                task.cancel()
                try:
                    await asyncio.wait_for(asyncio.shield(task), timeout=2.0)
                except (asyncio.CancelledError, asyncio.TimeoutError):
                    pass
            self._background_tasks.discard(task)
        info.background_tasks.clear()

    async def _load_custom_module(self, module_name: str, info: ModuleInfo, plugin_id: str) -> None:
        """Load a custom plugin module with live handler and keyboard hook guards."""
        from . import keyboards as core_keyboards

        kb_attrs = (
            "get_main_reply_keyboard",
            "get_subcategory_keyboard",
            "_category_has_visible_buttons",
        )
        prev_kb_hooks = {attr: getattr(core_keyboards, attr, None) for attr in kb_attrs}
        start_time = time.time()
        rss_before = self._get_process_rss()
        try:
            module = self._import_configured_module(module_name)
            if not info.handlers_registered:
                if hasattr(module, "register_handlers"):
                    guarded_dp = _CustomPluginDispatcher(self._dp, plugin_id)
                    module.register_handlers(guarded_dp)
                info.handlers_registered = True

            for attr, prev_fn in prev_kb_hooks.items():
                current_fn = getattr(core_keyboards, attr, None)
                if prev_fn is not None and current_fn is not None and current_fn is not prev_fn:
                    setattr(core_keyboards, attr, _wrap_keyboard_hook(plugin_id, current_fn, prev_fn))

            self._start_module_background_tasks(module, info)
            info.state = ModuleState.LOADED
            info.enabled = True
            info.last_used = time.time()
            info.load_count += 1
            info.last_load_time_ms = (time.time() - start_time) * 1000
            info.rss_delta_bytes = self._get_process_rss() - rss_before
            logging.info("🧩 Custom plugin %s loaded and enabled.", module_name)
        except Exception as e:
            info.state = ModuleState.UNLOADED
            logging.error(f"  ❌ Failed to load custom plugin {module_name}: {e}", exc_info=True)

    async def set_module_enabled(self, module_name: str, enabled: bool) -> bool:
        """Enable or disable a custom bot module at runtime without restarting."""
        plugin_id = plugin_id_for_bot_module(module_name)
        if not plugin_id:
            return False

        if module_name not in self._modules:
            if not self._ensure_custom_module_import_registered(module_name):
                return False
            self._modules[module_name] = ModuleInfo(
                name=module_name,
                tier=ModuleTier.ON_DEMAND,
                state=ModuleState.DISABLED if not enabled else ModuleState.UNLOADED,
                enabled=bool(enabled),
            )
            self._locks[module_name] = asyncio.Lock()

        info = self._modules[module_name]
        async with self._locks[module_name]:
            info.enabled = bool(enabled)
            if enabled:
                if not info.handlers_registered:
                    await self._load_custom_module(module_name, info, plugin_id)
                else:
                    module = sys.modules.get(module_name)
                    if module is None:
                        module = self._import_configured_module(module_name)
                    self._start_module_background_tasks(module, info)
                    info.state = ModuleState.LOADED
                    info.last_used = time.time()
                logging.info("🧩 Custom plugin %s enabled.", module_name)
            else:
                await self._stop_module_background_tasks(info)
                info.state = ModuleState.DISABLED
                logging.info("🧩 Custom plugin %s disabled.", module_name)
        return True

    def _import_configured_module(self, module_name):
        if module_name not in self._module_imports:
            raise ValueError("Unregistered module")
        source, load = self._module_imports[module_name]
        # Finding a child spec imports its parent. Check each package before that can happen.
        parts = module_name.split(".")
        for depth in range(1, len(parts)):
            package = ".".join(parts[:depth])
            directory = source.parents[len(parts) - depth - 1]
            spec = importlib.util.find_spec(package)
            if not spec or not spec.submodule_search_locations:
                raise ImportError(f"Missing plugin package: {package}")
            if spec.origin and Path(spec.origin).resolve() != directory / "__init__.py":
                raise ImportError(f"Unexpected package origin: {package}")
        spec = importlib.util.find_spec(module_name)
        if not spec or not spec.origin or Path(spec.origin).resolve() != source or source.resolve() != source:
            raise ImportError(f"Module does not resolve to its registered file: {module_name}")
        return load()

    async def _load_always_on(self, module_name: str, info: ModuleInfo):
        """Load an ALWAYS_ON module immediately."""
        try:
            module = self._import_configured_module(module_name)
            info.state = ModuleState.LOADED
            info.last_used = time.time()
            info.load_count = 1

            if hasattr(module, "register_handlers"):
                module.register_handlers(self._dp)

            if hasattr(module, "start_background_tasks"):
                info.has_background_tasks = True
                tasks = module.start_background_tasks(self._bot)
                if tasks:
                    for task in tasks:
                        self._background_tasks.add(task)
                        task.add_done_callback(self._background_tasks.discard)
                        info.background_tasks.append(task)

            logging.info(log_text("orchestrator_module_always_on", module=module_name))
        except Exception as e:
            logging.error(f"  ❌ Failed to load {module_name}: {e}", exc_info=True)

    def _register_lazy_handlers(self, module_name: str, info: ModuleInfo):
        """
        Temporarily import the module to collect its handler registrations,
        then unload it and register proxy handlers on the real dispatcher.
        """
        try:
            # Snapshot sys.modules before import
            pre_modules = set(sys.modules.keys())

            # Import module to collect handlers
            module = self._import_configured_module(module_name)

            # Collect handlers via proxy dispatcher
            collector = HandlerCollector()
            proxy_dp = _DispatcherProxy(collector)

            if hasattr(module, "register_handlers"):
                module.register_handlers(proxy_dp)

            # Check if module has background tasks
            info.has_background_tasks = hasattr(module, "start_background_tasks")

            # Save the set of new modules introduced by this import
            info._pre_load_modules = pre_modules

            # Unload the module and its unique dependencies
            self._unload_module_from_sys(module_name, pre_modules)
            del module
            gc.collect()

            # Register proxy handlers on the real dispatcher
            self._register_proxies_from_collector(module_name, collector)

            logging.info(
                log_text(
                    "orchestrator_module_on_demand",
                    module=module_name,
                    msg=len(collector.message_handlers),
                    cb=len(collector.callback_handlers),
                )
            )
        except Exception as e:
            logging.error(f"  ❌ Failed to setup lazy handlers for {module_name}: {e}", exc_info=True)
            # Fallback: load normally
            try:
                module = self._import_configured_module(module_name)
                info.state = ModuleState.LOADED
                if hasattr(module, "register_handlers"):
                    module.register_handlers(self._dp)
                logging.warning(f"  ⚠️  {module_name} loaded as fallback (no lazy loading).")
            except Exception as e2:
                logging.error(f"  ❌ Fallback load also failed for {module_name}: {e2}")

    def _register_proxies_from_collector(self, module_name: str, collector: HandlerCollector):
        """Register proxy handlers on the real dispatcher from collected handler info."""

        # Register message handler proxies
        for filters, func_name in collector.message_handlers:
            proxy = self._create_proxy_handler(module_name, func_name, is_callback=False)
            self._dp.message(*filters)(proxy)

        # Register callback handler proxies
        for filters, func_name in collector.callback_handlers:
            proxy = self._create_proxy_handler(module_name, func_name, is_callback=True)
            # Use the decorator-style registration
            self._dp.callback_query(*filters)(proxy)

        # Handle routers (e.g., logs.py uses dp.include_router(router))
        for router in collector._routers:
            self._dp.include_router(router)

    def _create_proxy_handler(self, module_name: str, func_name: str, is_callback: bool):
        """
        Create a lightweight proxy handler that loads the module on first call
        and delegates to the real handler.
        """
        orchestrator = self  # capture reference

        if is_callback:
            async def proxy_callback_handler(callback, *args, **kwargs):
                module = await orchestrator.ensure_loaded(module_name)
                real_handler = getattr(module, func_name)
                filtered_kwargs = _filter_kwargs(real_handler, kwargs)
                return await real_handler(callback, *args, **filtered_kwargs)
            proxy_callback_handler.__name__ = f"proxy_{module_name}_{func_name}"
            proxy_callback_handler.__qualname__ = f"proxy_{module_name}_{func_name}"
            return proxy_callback_handler
        else:
            async def proxy_message_handler(message, *args, **kwargs):
                module = await orchestrator.ensure_loaded(module_name)
                real_handler = getattr(module, func_name)
                filtered_kwargs = _filter_kwargs(real_handler, kwargs)
                return await real_handler(message, *args, **filtered_kwargs)
            proxy_message_handler.__name__ = f"proxy_{module_name}_{func_name}"
            proxy_message_handler.__qualname__ = f"proxy_{module_name}_{func_name}"
            return proxy_message_handler

    async def ensure_loaded(self, module_name: str):
        """
        Ensure a module is loaded and return the module object.
        Thread-safe via per-module asyncio.Lock.
        """
        info = self._modules.get(module_name)
        if not info:
            raise ValueError(f"Unknown module: {module_name}")

        # Fast path: already loaded
        if info.state == ModuleState.LOADED and module_name in sys.modules:
            info.last_used = time.time()
            return sys.modules[module_name]

        async with self._locks[module_name]:
            # Double-check after acquiring lock
            if info.state == ModuleState.LOADED and module_name in sys.modules:
                info.last_used = time.time()
                return sys.modules[module_name]

            info.state = ModuleState.LOADING
            start_time = time.time()
            rss_before = self._get_process_rss()

            try:
                module = self._import_configured_module(module_name)
                info.state = ModuleState.LOADED
                info.last_used = time.time()
                info.load_count += 1
                info.last_load_time_ms = (time.time() - start_time) * 1000
                info.rss_delta_bytes = self._get_process_rss() - rss_before

                # Start background tasks if the module has them
                if info.has_background_tasks and hasattr(module, "start_background_tasks"):
                    tasks = module.start_background_tasks(self._bot)
                    if tasks:
                        for task in tasks:
                            self._background_tasks.add(task)
                            task.add_done_callback(self._background_tasks.discard)
                            info.background_tasks.append(task)

                logging.info(
                    f"🧠 Loaded {module_name} in {info.last_load_time_ms:.0f}ms "
                    f"(+{info.rss_delta_bytes // 1024}KB RSS)"
                )
                return module

            except Exception as e:
                info.state = ModuleState.UNLOADED
                logging.error(f"🧠 Failed to load {module_name}: {e}", exc_info=True)
                raise

    async def unload_module(self, module_name: str):
        """Unload an ON_DEMAND module from memory."""
        info = self._modules.get(module_name)
        if not info or info.tier == ModuleTier.ALWAYS_ON:
            return

        async with self._locks[module_name]:
            if info.state != ModuleState.LOADED:
                return

            # Cancel background tasks
            for task in info.background_tasks:
                if task and not task.done():
                    task.cancel()
                    try:
                        await asyncio.wait_for(asyncio.shield(task), timeout=2.0)
                    except (asyncio.CancelledError, asyncio.TimeoutError):
                        pass
                self._background_tasks.discard(task)
            info.background_tasks.clear()

            # Unload from sys.modules
            rss_before = self._get_process_rss()
            self._unload_module_from_sys(module_name, info._pre_load_modules)
            gc.collect()
            rss_after = self._get_process_rss()
            freed = rss_before - rss_after

            info.state = ModuleState.UNLOADED
            logging.info(f"🧠 Unloaded {module_name} (freed ~{max(0, freed) // 1024}KB)")

    def _unload_module_from_sys(self, module_name: str, pre_modules: set):
        """
        Remove the module and its exclusive dependencies from sys.modules.

        Only removes modules that were NOT in sys.modules before the target
        module was imported, to avoid breaking shared dependencies.
        """
        # Remove the module itself
        sys.modules.pop(module_name, None)

        # Remove submodules of the module (e.g., modules.services.xyz)
        prefix = module_name + "."
        to_remove = [key for key in sys.modules if key.startswith(prefix)]
        for key in to_remove:
            sys.modules.pop(key, None)

        # We intentionally do NOT remove shared dependencies (e.g., psutil, aiohttp)
        # because they are likely used by other parts of the system. Removing only
        # the module itself is safe and sufficient to free its code objects and caches.

    async def start_gc(self):
        """Start the background garbage collection loop."""
        self._gc_task = asyncio.create_task(self._gc_loop(), name="OrchestratorGC")
        self._background_tasks.add(self._gc_task)
        logging.info(log_text("orchestrator_gc_started"))

    async def _gc_loop(self):
        """Periodically check and unload inactive ON_DEMAND modules."""
        while True:
            try:
                await asyncio.sleep(60)  # Check every 60 seconds
                now = time.time()
                for module_name, info in self._modules.items():
                    if plugin_id_for_bot_module(module_name) is not None:
                        continue
                    if (
                        info.tier == ModuleTier.ON_DEMAND
                        and info.state == ModuleState.LOADED
                        and (now - info.last_used) > self._unload_ttl
                    ):
                        await self.unload_module(module_name)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logging.error(f"🧠 GC loop error: {e}", exc_info=True)

    async def shutdown(self):
        """Gracefully stop the orchestrator."""
        if self._gc_task and not self._gc_task.done():
            self._gc_task.cancel()
        logging.info("🧠 Memory Orchestrator shut down.")

    def get_stats(self) -> dict:
        """Get current memory orchestrator statistics."""
        process = psutil.Process(os.getpid())
        rss = process.memory_info().rss

        modules_stats = []
        for name, info in self._modules.items():
            modules_stats.append({
                "name": name,
                "tier": info.tier.name.lower(),
                "state": info.state.value,
                "last_used": info.last_used,
                "load_count": info.load_count,
                "last_load_time_ms": info.last_load_time_ms,
                "rss_delta_bytes": info.rss_delta_bytes,
                "has_bg_tasks": info.has_background_tasks,
            })

        loaded = sum(1 for m in self._modules.values() if m.state == ModuleState.LOADED)
        total = len(self._modules)

        return {
            "total_rss_bytes": rss,
            "loaded_count": loaded,
            "total_count": total,
            "unload_ttl_sec": self._unload_ttl,
            "modules": modules_stats,
        }

    def format_stats(self, lang: str = "ru") -> str:
        """Format stats as a human-readable Telegram message."""
        stats = self.get_stats()
        rss_mb = stats["total_rss_bytes"] / (1024 * 1024)

        lines = [
            "🧠 <b>Memory Orchestrator</b>",
            "━━━━━━━━━━━━━━━━━━━━━━━",
            f"📊 Total RSS: <b>{rss_mb:.1f} MiB</b>",
            f"📦 Modules: <b>{stats['loaded_count']}/{stats['total_count']}</b> loaded",
            f"🗑️ Unload TTL: <b>{stats['unload_ttl_sec'] // 60} min</b>",
            "",
        ]

        for mod in stats["modules"]:
            name_short = mod["name"].replace("modules.", "")
            if mod["state"] == "disabled":
                lines.append(f"  ⛔ {name_short} (disabled)")
            elif mod["state"] == "loaded":
                if mod["tier"] == "always_on":
                    icon = "🟢"
                    tier_label = "always-on"
                else:
                    ago = time.time() - mod["last_used"]
                    if ago < 60:
                        ago_str = f"{int(ago)}s ago"
                    else:
                        ago_str = f"{int(ago // 60)}m ago"
                    icon = "🔵"
                    tier_label = f"on-demand, {ago_str}"
                delta_kb = mod["rss_delta_bytes"] // 1024
                delta_str = f" +{delta_kb}KB" if delta_kb > 0 else ""
                lines.append(f"  {icon} <b>{name_short}</b> ({tier_label}){delta_str}")
            else:
                lines.append(f"  ⏸️ {name_short}")

        return "\n".join(lines)

    @staticmethod
    def _get_process_rss() -> int:
        """Get current process RSS in bytes."""
        try:
            return psutil.Process(os.getpid()).memory_info().rss
        except Exception:
            return 0
