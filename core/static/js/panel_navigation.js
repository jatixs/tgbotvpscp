/* Navigation between dashboard, server monitoring, operations history, and settings. Bundles load once. */
(() => {
    const ALLOWED_ROUTES = new Map([
        ['/', '/'],
        ['/nodes', '/nodes'],
        ['/operations', '/operations'],
        ['/settings', '/settings']
    ]);
    const pages = new Set(ALLOWED_ROUTES.keys());
    const pageKeyMap = {
        '/': 'dashboard',
        '/nodes': 'nodes',
        '/operations': 'operations',
        '/settings': 'settings'
    };
    const modalIdMap = {
        dashboard: 'dashboardPageModals',
        nodes: 'nodesPageModals',
        operations: 'operationsPageModals',
        settings: 'settingsPageModals'
    };
    const allModalIds = Object.values(modalIdMap);
    let pending = null;
    let pendingTarget = null;
    let navigationTimer = null;
    let activeTransition = null;

    let scrollAnchor = 0;
    let contrastFrame = 0;
    let dockObserver;

    // Choose one color per control, so the SVG and its caption
    // always share one foreground, even where the glass crosses a card edge.
    function updateDockContrast() {
        contrastFrame = 0;
        const dock = document.querySelector('.app-mobile-dock');
        if (!dock || !dock.offsetWidth || dock.classList.contains('is-scrolled-away')) return;
        const layers = new Map();
        function parseColor(color) {
            if (!color.startsWith('rgb')) return { brightness: 0, alpha: 0 };
            const [r, g, b, alpha = 1] = color.match(/[\d.]+/g).map(Number);
            return { brightness: 0.2126 * r + 0.7152 * g + 0.0722 * b, alpha };
        }
        function surfaceAt(x, y) {
            let brightness = 0;
            let remaining = 1;
            for (const el of document.elementsFromPoint(x, y)) {
                if (el.closest('#appNav')) continue;
                if (!layers.has(el)) {
                    const style = getComputedStyle(el);
                    const color = parseColor(style.backgroundColor);
                    color.alpha *= Number(style.opacity);
                    layers.set(el, color);
                }
                const color = layers.get(el);
                brightness += remaining * color.alpha * color.brightness;
                remaining *= 1 - color.alpha;
                if (remaining < 0.01) break;
            }
            return brightness + remaining * (document.documentElement.classList.contains('dark') ? 0 : 255);
        }
        const items = dock.querySelectorAll('.dock-item');
        const overlay = getComputedStyle(dock, '::after');
        if (overlay.display === 'none') {
            // Opaque modes already have matching theme foregrounds.
            items.forEach(item => item.removeAttribute('data-ink'));
            return;
        }
        const glass = parseColor(overlay.backgroundColor);
        const inks = Array.from(items, item => {
            const rect = item.getBoundingClientRect();
            const x = rect.left + rect.width / 2;
            const y = rect.top + rect.height / 2;
            const offset = rect.height / 4;
            const background = (surfaceAt(x, y - offset) + surfaceAt(x, y) + surfaceAt(x, y + offset)) / 3;
            const brightness = background * (1 - glass.alpha) + glass.brightness * glass.alpha;
            // A small dead band prevents flicker while scrolling over similar shades.
            if (brightness < 120) return 'light';
            if (brightness > 140) return 'dark';
            return item.dataset.ink || (brightness < 130 ? 'light' : 'dark');
        });
        items.forEach((item, i) => {
            if (item.dataset.ink !== inks[i]) item.dataset.ink = inks[i];
        });
    }

    function scheduleDockContrast() {
        if (!contrastFrame && window.innerWidth < 1024) {
            contrastFrame = requestAnimationFrame(updateDockContrast);
        }
    }

    window.addEventListener('scroll', scheduleDockContrast, { passive: true });
    window.addEventListener('resize', scheduleDockContrast);
    window.addEventListener('themeChanged', scheduleDockContrast);

    function initNavigationModes() {
        const toggle = document.getElementById('sidebarMode');
        if (!toggle) return;
        const root = document.documentElement;
        const sidebar = toggle.closest('.app-sidebar');
        const dock = document.querySelector('.app-mobile-dock');
        const ru = root.lang.startsWith('ru');
        const modes = ['expanded', 'hover', 'icons'];
        const labels = ru ? ['Меню раскрыто', 'При наведении', 'Только значки']
            : ['Expanded menu', 'Expand on hover', 'Icons only'];
        root.dataset.sidebar ||= 'expanded';
        root.dataset.dock ||= 'fixed';

        function setMode(key, value) {
            root.dataset[key] = value;
            try { localStorage.setItem('panel_' + key, value); } catch { /* Session only. */ }
        }

        function updateSidebar() {
            const index = modes.indexOf(root.dataset.sidebar);
            toggle.querySelector('span').textContent = labels[index];
            toggle.title = labels[index] + (ru ? '. Переключить на «' : '. Switch to “')
                + labels[(index + 1) % modes.length] + (ru ? '»' : '”');
            toggle.setAttribute('aria-label', toggle.title);
        }
        for (const link of sidebar.querySelectorAll('.sidebar-link, .sidebar-brand-row')) {
            if (!link.title) link.title = link.textContent.trim();
        }
        toggle.addEventListener('click', () => {
            const next = modes[(modes.indexOf(root.dataset.sidebar) + 1) % modes.length];
            sidebar.classList.toggle('wait-for-leave', next === 'hover' && sidebar.matches(':hover'));
            setMode('sidebar', next);
            updateSidebar();
            window.refreshLiquidGlass?.();
        });
        sidebar.addEventListener('pointerleave', () => sidebar.classList.remove('wait-for-leave'));
        updateSidebar();

        for (const link of dock.querySelectorAll('.dock-item')) {
            if (!link.title) link.title = link.querySelector('.dock-label').textContent.trim();
        }
        dock.addEventListener('transitionend', event => {
            if (event.propertyName === 'translate') scheduleDockContrast();
        });
        if (!dockObserver) {
            window.matchMedia('(prefers-reduced-transparency: reduce)').addEventListener('change', scheduleDockContrast);
            new MutationObserver(scheduleDockContrast).observe(root, {
                attributes: true, attributeFilter: ['class']
            });
            document.addEventListener('transitionend', event => {
                if (event.propertyName === 'background-color' && !event.target.closest('#appNav')) {
                    scheduleDockContrast();
                }
            });
            dockObserver = new ResizeObserver(scheduleDockContrast);
        }
        dockObserver.disconnect();
        dockObserver.observe(dock);
        dockObserver.observe(document.body);
        const choices = document.querySelectorAll('[data-dock-choice]');
        function updateDock() {
            scrollAnchor = window.scrollY;
            dock.classList.remove('is-scrolled-away');
            scheduleDockContrast();
            for (const button of choices) {
                const active = button.dataset.dockChoice === root.dataset.dock;
                button.setAttribute('aria-pressed', String(active));
                if (active) document.getElementById('dockModeHint').textContent = button.title;
            }
        }
        for (const button of choices) {
            button.setAttribute('aria-label', button.title);
            button.addEventListener('click', () => {
                setMode('dock', button.dataset.dockChoice);
                updateDock();
            });
        }
        updateDock();
    }

    window.addEventListener('scroll', () => {
        if (document.documentElement.dataset.dock !== 'auto' || window.innerWidth >= 1024) return;
        const y = Math.max(0, window.scrollY);
        const delta = y - scrollAnchor;
        if (y > 12 && Math.abs(delta) < 8) return;
        scrollAnchor = y;
        const dock = document.querySelector('.app-mobile-dock');
        if (!dock) return;
        const pinned = document.querySelector('#mobileSettingsDropdown.is-open, #notifDropdown.show, #panelCommandPalette:not(.hidden)');
        dock.classList.toggle('is-scrolled-away', !pinned && y > 12 && delta > 0);
    }, { passive: true });

    initNavigationModes();

    function scheduleNavigation(href) {
        clearTimeout(navigationTimer);
        // Coalesce taps in the same task without delaying the mobile request.
        navigationTimer = setTimeout(() => {
            navigationTimer = null;
            navigate(href);
        }, window.innerWidth < 1024 ? 0 : 120);
    }

    function normalizePath(pathname) {
        if (!pathname) return '';
        const trimmed = pathname.replace(/\/+$/, '');
        return trimmed || '/';
    }

    function sanitizeQueryParams(searchParams) {
        const clean = new URLSearchParams();
        for (const [key, val] of searchParams.entries()) {
            if (key === 'return_to' && val === '/nodes') {
                clean.set(key, val);
            } else if (key === 'node_id' && /^\d+$/.test(val)) {
                clean.set(key, val);
            } else if (key === 'status' && /^[a-z_]{1,20}$/.test(val)) {
                clean.set(key, val);
            } else if (key === 'per_page' && /^(10|25|50|100)$/.test(val)) {
                clean.set(key, val);
            } else if ((key === 'page' || key === 'before') && /^\d+$/.test(val)) {
                clean.set(key, val);
            } else if (key === 'tab' && /^[a-zA-Z0-9_-]{1,32}$/.test(val)) {
                clean.set(key, val);
            }
        }
        const searchStr = clean.toString();
        return searchStr ? ('?' + searchStr) : '';
    }

    window.panelNavigationHandles = window.operationNavigationHandles = href => {
        try {
            const url = new URL(href, location.href);
            return url.origin === location.origin && pages.has(normalizePath(location.pathname)) && pages.has(normalizePath(url.pathname));
        } catch {
            return false;
        }
    };

    async function navigate(href, { history = true } = {}) {
        const url = new URL(href, location.href);
        const normPath = normalizePath(url.pathname);
        if (url.origin !== location.origin || !pages.has(normPath)) return;
        const currentMain = document.querySelector('main[data-panel-page]');
        const currentDomPage = currentMain ? currentMain.dataset.panelPage : null;
        const expectedPage = Reflect.get(pageKeyMap, normPath);
        if (history && currentDomPage === expectedPage && url.search === location.search) {
            if (pending) {
                pending.abort();
                pending = null;
                pendingTarget = null;
                document.querySelector('main')?.removeAttribute('aria-busy');
            }
            if (url.hash) return;
            window.scrollTo({ top: 0, behavior: 'smooth' });
            return;
        }

        const baseRoute = ALLOWED_ROUTES.get(normPath) || null;
        if (!baseRoute) return;
        const safeQuery = sanitizeQueryParams(url.searchParams);
        const targetUrl = baseRoute + safeQuery;

        if (pending && pendingTarget === targetUrl) return;
        if (pending) pending.abort();
        const controller = new AbortController();
        pending = controller;
        pendingTarget = targetUrl;
        const mainEl = document.querySelector('main');
        if (mainEl) mainEl.setAttribute('aria-busy', 'true');

        function finishTransition(transition) {
            if (activeTransition !== transition) return;
            activeTransition = null;
            if (document.documentElement?.dataset) delete document.documentElement.dataset.panelNavigating;
        }

        try {
            const options = {
                credentials: 'same-origin',
                cache: 'no-store',
                signal: controller.signal,
            };
            const requestClient = (typeof window !== 'undefined' && typeof window.secureFetch === 'function')
                ? window.secureFetch
                : (typeof window.secureFetch === 'function' ? window.secureFetch : null);
            if (!requestClient) throw new Error('Secure transport unavailable');
            let response = await requestClient(targetUrl, options);
            // A transient gateway failure must not send the user to an error document.
            if ([502, 503, 504].includes(response.status) && !controller.signal.aborted) {
                const retryAfter = response.headers?.get('Retry-After');
                if (!retryAfter) {
                    response = await requestClient(targetUrl, options);
                }
            }
            if ([502, 503, 504].includes(response.status)) {
                if (!controller.signal.aborted) {
                    const message = document.documentElement.lang === 'ru'
                        ? 'Сервер временно недоступен. Попробуйте перейти ещё раз позже.'
                        : 'The server is temporarily unavailable. Please try again later.';
                    window.showToast?.(message, 'error');
                }
                return;
            }

            if (!response.ok) throw new Error('Navigation unavailable');
            const responsePath = normalizePath(new URL(response.url, location.href).pathname);
            if (responsePath !== normPath) throw new Error('Navigation unavailable');

            const doc = new DOMParser().parseFromString(await response.text(), 'text/html');
            const main = doc.querySelector('main[data-panel-page]');
            const nav = doc.querySelector('nav');
            const expectedPage = Reflect.get(pageKeyMap, normPath);
            if (!main || !nav || main.dataset.panelPage !== expectedPage) throw new Error('Unexpected page');
            if (controller.signal.aborted) return;

            // Reveal cards with the page, before the browser captures the new frame.
            if (window.innerWidth < 1024) {
                main.querySelectorAll('.lazy-block').forEach(block => block.classList.add('is-visible'));
            }

            const targetModalId = expectedPage ? Reflect.get(modalIdMap, expectedPage) : undefined;
            const sections = [main, nav, targetModalId ? doc.getElementById(targetModalId) : null].filter(Boolean);
            sections.forEach(section => {
                section.querySelectorAll?.('script')?.forEach(script => {
                    script.remove();
                });
            });

            const updateDOM = function updateDOM() {
                // A newer request may supersede us while the browser captures the old frame.
                if (controller.signal.aborted) return;
                window.destroyDashboard?.();
                window.destroyNodesMonitor?.();
                window.destroyOperations?.();
                window.destroySettings?.();
                window.scrollTo(0, 0);
                document.querySelector('main')?.replaceWith(document.importNode(main, true));
                document.querySelector('nav')?.replaceWith(document.importNode(nav, true));
                allModalIds.forEach(id => {
                    document.getElementById(id)?.remove();
                });
                if (targetModalId) {
                    const modals = doc.getElementById(targetModalId);
                    if (modals) document.body.appendChild(document.importNode(modals, true));
                }
                document.title = doc.title;
                if (doc.documentElement?.lang) document.documentElement.lang = doc.documentElement.lang;
                if (doc.body) document.body.className = doc.body.className;
                initNavigationModes();
                window.refreshLiquidGlass?.();
                document.body.style.overflow = '';
                if (history) window.history.pushState({ panelRoute: true }, '', targetUrl);
                window.applyPanelBootstrap?.();
                if (typeof window.applyThemeUI === 'function') {
                    const curTheme = typeof window.getResolvedTheme === 'function' ? window.getResolvedTheme() : (localStorage.getItem('theme') || 'dark');
                    window.applyThemeUI(curTheme);
                }
                // Rebind shared header controls before page-specific initialization.
                // A settings/dashboard error must not leave the replaced nav inert.
                if (typeof window.initNotifications === 'function') window.initNotifications();
                if (typeof window.renderHeaderBilling === 'function') window.renderHeaderBilling();
                if (typeof window.renderDashboardBillingCard === 'function') window.renderDashboardBillingCard();
                if (typeof window.updatePanelOnlineStatus === 'function') window.updatePanelOnlineStatus(window._panelOnlineState || 'online');
                if (typeof window.initHolidayMood === 'function') window.initHolidayMood();
                if (typeof window.closePanelCommandPalette === 'function') window.closePanelCommandPalette();

                if (expectedPage === 'dashboard') {
                    window.initDashboard?.();
                } else if (expectedPage === 'nodes') {
                    window.initNodesMonitor?.();
                } else if (expectedPage === 'operations') {
                    window.initOperations?.();
                } else if (expectedPage === 'settings') {
                    window.initSettings?.();
                }
                if (typeof window.initNodeModalScaling === 'function') window.initNodeModalScaling();
                if (typeof window.initHapticsToggle === 'function') window.initHapticsToggle();
                if (typeof window.initGlobalLazyLoad === 'function') window.initGlobalLazyLoad();
                if (typeof window.parsePageEmojis === 'function') window.parsePageEmojis();
            };

            const isPerfMode = Boolean(document.documentElement?.classList?.contains?.('perf-mode'))
                || Boolean(window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches);
            const isDocumentHidden = typeof document !== 'undefined' && Boolean(document.hidden);

            activeTransition?.skipTransition?.();
            let hasViewTransitions = false;
            let domUpdated = false;

            if (!isPerfMode && !isDocumentHidden && typeof document.startViewTransition === 'function') {
                hasViewTransitions = true;
                if (document.documentElement?.dataset) {
                    document.documentElement.dataset.panelNavigating = 'true';
                }
                try {
                    const transition = document.startViewTransition(() => {
                        domUpdated = true;
                        updateDOM();
                    });
                    activeTransition = transition;
                    if (transition && typeof transition.ready?.catch === 'function') {
                        transition.ready.catch(() => {});
                    }
                    if (transition && typeof transition.finished?.catch === 'function') {
                        transition.finished.catch(() => {});
                    }
                    // Keep navigation styles until the visual animation has actually finished.
                    const onTransitionEnd = finishTransition.bind(null, transition);
                    Promise.resolve(transition.finished).then(onTransitionEnd, onTransitionEnd);
                    await (transition.updateCallbackDone || transition.finished || Promise.resolve());
                } catch {
                    if (!domUpdated) {
                        hasViewTransitions = false;
                        updateDOM();
                    }
                    if (!activeTransition && document.documentElement?.dataset) delete document.documentElement.dataset.panelNavigating;
                }
            } else {
                updateDOM();
            }

            if (controller.signal.aborted) return;
            const newMain = document.querySelector('main');
            if (newMain && !hasViewTransitions && !isPerfMode) {
                newMain.classList.add('panel-page-enter');
            }
        } catch (error) {
            if (!controller.signal.aborted && error.name !== 'AbortError') {
                console.error('[Panel Navigation]', error);
                window.location.assign(url.href);
            }
        } finally {
            if (pending === controller) {
                pending = null;
                pendingTarget = null;
                document.querySelector('main')?.removeAttribute('aria-busy');
            }
        }
    }

    window.navigatePanelPage = navigate;
    document.addEventListener('click', event => {
        const link = event.target.closest('a');
        if (!link || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey
            || link.hasAttribute('download') || (link.target && link.target !== '_self')
            || !window.panelNavigationHandles(link.href)) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        scheduleNavigation(link.href);
    }, true);

    document.addEventListener('submit', event => {
        const form = event.target;
        if (form.matches('form.operations-filters') && normalizePath(location.pathname) === '/operations') {
            event.preventDefault();
            event.stopImmediatePropagation();
            const params = new URLSearchParams(new FormData(form)).toString();
            scheduleNavigation('/operations' + (params ? ('?' + params) : ''));
        }
    }, true);

    window.addEventListener('popstate', event => {
        if (event.state?.panelRoute && pages.has(normalizePath(location.pathname)) && document.querySelector('main[data-panel-page]')) {
            event.stopImmediatePropagation();
            clearTimeout(navigationTimer);
            navigate(location.href, { history: false });
        }
    }, true);

    if (pages.has(normalizePath(location.pathname))) {
        window.history.replaceState({ ...window.history.state, panelRoute: true }, '', location.href);
    }
})();

/* Global Command Palette & Sidebar Edit Mode helper */
(() => {
    let selectedIndex = 0;
    let filteredItems = [];

    function isRu() {
        return (document.documentElement.lang || '').toLowerCase().startsWith('ru');
    }

    function navigateSpa(href) {
        if (!href) return;
        const a = document.createElement('a');
        a.href = href;
        a.style.display = 'none';
        document.body.appendChild(a);
        a.click();
        a.remove();
    }

    function collectItems() {
        const ru = isRu();
        const items = [];
        const isAdmin = Number(window.USER_ROLE_LEVEL || 0) >= 1 || Boolean(window.IS_MAIN_ADMIN);
        const isRoot = Boolean(window.IS_MAIN_ADMIN);

        items.push({
            group: ru ? 'Навигация' : 'Navigation',
            title: ru ? 'Дашборд — Обзор' : 'Dashboard — Overview',
            meta: '/',
            run: () => navigateSpa('/'),
        });
        items.push({
            group: ru ? 'Навигация' : 'Navigation',
            title: ru ? 'Ноды — Мониторинг серверов' : 'Nodes — Server monitoring',
            meta: '/nodes',
            run: () => navigateSpa('/nodes'),
        });
        if (isAdmin) {
            items.push({
                group: ru ? 'Навигация' : 'Navigation',
                title: ru ? 'Операции — Журнал команд' : 'Operations — Command history',
                meta: '/operations',
                run: () => navigateSpa('/operations'),
            });
            items.push({
                group: ru ? 'Навигация' : 'Navigation',
                title: ru ? 'Настройки панели' : 'Panel settings',
                meta: '/settings',
                run: () => navigateSpa('/settings'),
            });
            items.push({
                group: ru ? 'Инструменты' : 'Tools',
                title: ru ? 'Веб-терминал (SSH)' : 'Web Terminal (SSH)',
                meta: 'Modal',
                run: () => window.openVncModal?.(),
            });
        }
        if (isRoot) {
            items.push({
                group: ru ? 'Инструменты' : 'Tools',
                title: ru ? 'Редактор виджетов дашборда' : 'Dashboard Widget Editor',
                meta: 'Edit',
                run: () => window.handleSidebarEditClick?.(),
            });
        }

        const aiFab = document.getElementById('aiAgentFab');
        if (aiFab) {
            items.push({
                group: ru ? 'Инструменты' : 'Tools',
                title: ru ? 'ИИ Ассистент' : 'AI Agent Assistant',
                meta: 'AI',
                run: () => aiFab.click(),
            });
        }

        items.push(
            {
                group: ru ? 'Оформление и режимы' : 'Appearance & Modes',
                title: ru ? 'Тема: Тёмная (Neon Dark)' : 'Theme: Neon Dark',
                meta: 'Dark',
                run: () => window.setThemeDirect?.('dark'),
            },
            {
                group: ru ? 'Оформление и режимы' : 'Appearance & Modes',
                title: ru ? 'Тема: AMOLED (Чёрная)' : 'Theme: AMOLED Black',
                meta: 'AMOLED',
                run: () => window.setThemeDirect?.('amoled'),
            },
            {
                group: ru ? 'Оформление и режимы' : 'Appearance & Modes',
                title: ru ? 'Тема: Светлая' : 'Theme: Light',
                meta: 'Light',
                run: () => window.setThemeDirect?.('light'),
            },
            {
                group: ru ? 'Оформление и режимы' : 'Appearance & Modes',
                title: ru ? 'Переключить режим производительности' : 'Toggle Performance Mode',
                meta: 'Perf',
                run: () => window.togglePerfMode?.(),
            },
            {
                group: ru ? 'Оформление и режимы' : 'Appearance & Modes',
                title: ru ? 'Переключить режим для слабовидящих' : 'Toggle Accessibility Mode',
                meta: 'A11y',
                run: () => window.toggleA11yMode?.(),
            },
            {
                group: ru ? 'Оформление и режимы' : 'Appearance & Modes',
                title: ru ? 'Язык: Русский' : 'Language: Russian',
                meta: 'RU',
                run: () => window.setLanguage?.('ru'),
            },
            {
                group: ru ? 'Оформление и режимы' : 'Appearance & Modes',
                title: ru ? 'Язык: English' : 'Language: English',
                meta: 'EN',
                run: () => window.setLanguage?.('en'),
            }
        );

        if (Array.isArray(window._servicesData)) {
            window._servicesData.forEach((svc) => {
                if (!svc || !svc.name) return;
                items.push({
                    group: ru ? 'Сервисы' : 'Services',
                    title: `${svc.name}`,
                    meta: `${svc.type || 'service'} • ${svc.status || ''}`,
                    run: () => {
                        if (typeof window.openServiceInfoModal === 'function') {
                            window.openServiceInfoModal(svc.name, svc.type);
                        } else {
                            navigateSpa('/');
                        }
                    },
                });
            });
        }

        const dashNodes = document.querySelectorAll('#nodesList [data-token]');
        dashNodes.forEach((el) => {
            const nameEl = el.querySelector('[data-ref="name"], h4, h3');
            const name = (nameEl?.textContent || '').trim();
            const token = el.getAttribute('data-token');
            const color = el.getAttribute('data-color') || '';
            if (name && token) {
                items.push({
                    group: ru ? 'Ноды' : 'Nodes',
                    title: name,
                    meta: ru ? 'Подробнее' : 'Details',
                    run: () => {
                        if (typeof window.openNodeDetails === 'function') {
                            window.openNodeDetails(token, color);
                        } else {
                            navigateSpa('/nodes');
                        }
                    },
                });
            }
        });

        const monitorNodes = document.querySelectorAll('#nodesGrid .node-card[data-token]');
        monitorNodes.forEach((el) => {
            const nameEl = el.querySelector('h3, [data-ref="name"]');
            const name = (nameEl?.textContent || '').trim();
            const nodeId = el.getAttribute('data-token');
            if (name && nodeId) {
                items.push({
                    group: ru ? 'Ноды' : 'Nodes',
                    title: name,
                    meta: `#${nodeId}`,
                    run: () => window.openNodeDetail?.(nodeId),
                });
            }
        });

        return items;
    }

    // Russian letters in Unicode order. searchTerms normalizes Cyrillic yo to ye.
    const latinLetters = [
        'a', 'b', 'v', 'g', 'd', 'e', 'zh', 'z', 'i', 'y', 'k', 'l', 'm', 'n', 'o', 'p',
        'r', 's', 't', 'u', 'f', 'kh', 'ts', 'ch', 'sh', 'shch', '', 'y', '', 'e', 'yu', 'ya',
    ];

    function transliterate(text) {
        return text.replace(/[а-я]/g, ch => latinLetters[ch.charCodeAt(0) - 0x430]);
    }

    function phoneticKey(text) {
        return text.replace(/shch|sch/g, 'sh').replace(/kh/g, 'h')
            .replace(/^endzhin/, 'ngin').replace(/c(?=[aou])/g, 'k')
            .replace(/ph/g, 'f').replace(/ks/g, 'x').replace(/ck/g, 'k')
            .replace(/[jy]/g, 'i').replace(/o/g, 'a').replace(/z/g, 's')
            .replace(/([a-z])\1+/g, '$1');
    }

    function searchTerms(text) {
        return text.toLowerCase().replace(/ё/g, 'е').match(/[\p{L}\p{N}]+/gu) || [];
    }

    function wordScore(term, word, secondary = false) {
        if (word === term.raw) return 0;
        if (word.startsWith(term.raw)) return 1;
        if (secondary && term.raw.length < 4) {
            return term.latin.length >= 2 && transliterate(word).startsWith(term.latin) ? 3 : Infinity;
        }
        if (word.includes(term.raw)) return 2;
        if (term.raw.length < 2) return Infinity;
        if (word.includes(term.switched)) return 3;
        if (term.latin.length < 2) return Infinity;
        const latin = transliterate(word);
        if (latin.includes(term.latin)) return 3;
        if (secondary || /\d/.test(term.raw) || /\d/.test(word)) return Infinity;
        if (term.raw.length < 3 || word.length < 3) return Infinity;
        if (term.sound.length >= 3 && phoneticKey(latin).startsWith(term.sound)) return 4;

        // Bound the edit matrix even for pasted text and long service identifiers.
        const limit = term.raw.length >= 7 ? 2 : 1;
        if (term.latin.length > 48 || latin.length < term.latin.length - limit) return Infinity;
        const prefix = latin.slice(0, term.latin.length);
        if (term.raw.length === 3 && latin.length > 3 && prefix[0] !== term.latin[0]) return Infinity;
        const distance = damerauLevenshtein(term.latin, prefix);
        if (distance <= limit) return 4 + distance;
        // A missing letter shifts the end of a partially typed word by one.
        if (latin.length > prefix.length) {
            const longer = damerauLevenshtein(term.latin, latin.slice(0, prefix.length + 1));
            if (longer <= limit) return 4 + longer;
        }
        return Infinity;
    }

    function searchPalette(items, query) {
        const raw = query.trim().toLowerCase();
        if (raw.length < 2 && raw !== '/') return items;
        const terms = searchTerms(raw).map(word => {
            const latin = transliterate(word);
            return { raw: word, latin, sound: phoneticKey(latin), switched: switchKeyboardLayout(word) };
        });
        const groups = new Map();
        for (const item of items) {
            const title = item.title.toLowerCase();
            const meta = String(item.meta || '').toLowerCase();
            let score = Infinity;
            if (title === raw || meta === raw) score = -2;
            else if (title.startsWith(raw)) score = -1;
            else if (terms.length) {
                const words = searchTerms(title);
                const extra = searchTerms(item.group + ' ' + meta);
                if (meta.startsWith('/') && raw.length >= 4) words.push(...searchTerms(meta));
                score = 0;
                for (const term of terms) {
                    let best = Infinity;
                    for (const word of words) {
                        best = Math.min(best, wordScore(term, word));
                        if (best === 0) break;
                    }
                    if (best > 2) {
                        for (const word of extra) best = Math.min(best, 2 + wordScore(term, word, true));
                    }
                    score += best;
                    if (!Number.isFinite(score)) break;
                }
            }
            if (!Number.isFinite(score)) continue;
            if (!groups.has(item.group)) groups.set(item.group, []);
            groups.get(item.group).push({ item, score });
        }
        // Keep each heading together and put the strongest match under the cursor.
        const byScore = (a, b) => a.score - b.score;
        return Array.from(groups.values(), group => group.sort(byScore))
            .sort((a, b) => byScore(a[0], b[0])).flat().map(entry => entry.item);
    }

    function renderPaletteList(query) {
        const listEl = document.getElementById('commandPaletteList');
        if (!listEl) return;

        filteredItems = searchPalette(collectItems(), query);
        listEl.scrollTop = 0;

        if (selectedIndex >= filteredItems.length) selectedIndex = 0;
        if (selectedIndex < 0) selectedIndex = 0;

        listEl.textContent = '';

        if (!filteredItems.length) {
            const empty = document.createElement('div');
            empty.className = 'py-8 text-center text-sm text-gray-400';
            empty.textContent = isRu() ? 'Ничего не найдено' : 'No matching items';
            listEl.appendChild(empty);
            return;
        }

        let lastGroup = null;
        filteredItems.forEach((item, idx) => {
            if (item.group !== lastGroup) {
                lastGroup = item.group;
                const grp = document.createElement('div');
                grp.className = 'command-palette-group';
                grp.textContent = item.group;
                listEl.appendChild(grp);
            }
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = `command-palette-item${idx === selectedIndex ? ' is-selected' : ''}`;
            btn.dataset.index = String(idx);

            const titleSpan = document.createElement('span');
            titleSpan.className = 'truncate font-semibold';
            titleSpan.textContent = item.title;

            const metaSpan = document.createElement('span');
            metaSpan.className = 'command-palette-item-meta';
            metaSpan.textContent = item.meta || '';

            btn.appendChild(titleSpan);
            btn.appendChild(metaSpan);
            btn.addEventListener('click', () => executeItem(idx));
            listEl.appendChild(btn);
        });
    }

    function executeItem(index) {
        const item = filteredItems[index];
        if (!item) return;
        closePanelCommandPalette();
        try {
            item.run();
        } catch (err) {
            console.error('Command palette action failed:', err);
        }
    }

    function updateSelectedHighlight() {
        const listEl = document.getElementById('commandPaletteList');
        if (!listEl) return;
        const buttons = listEl.querySelectorAll('.command-palette-item');
        buttons.forEach((btn) => {
            const idx = Number(btn.dataset.index);
            const active = idx === selectedIndex;
            btn.classList.toggle('is-selected', active);
            if (active) btn.scrollIntoView({ block: 'nearest' });
        });
    }

    window.openPanelCommandPalette = function () {
        const backdrop = document.getElementById('panelCommandPalette');
        const input = document.getElementById('commandPaletteInput');
        if (!backdrop || !input) return;
        selectedIndex = 0;
        input.value = '';
        renderPaletteList('');
        backdrop.classList.remove('hidden');
        requestAnimationFrame(() => input.focus());
    };

    window.closePanelCommandPalette = function () {
        const backdrop = document.getElementById('panelCommandPalette');
        if (backdrop) backdrop.classList.add('hidden');
    };

    window.handleSidebarEditClick = function () {
        const page = document.querySelector('main[data-panel-page]')?.dataset?.panelPage;
        if (page === 'settings') {
            window.toggleSettingsEditMode?.();
            return;
        }
        if (page === 'dashboard' && typeof window.toggleDashboardEditMode === 'function') {
            window.toggleDashboardEditMode();
            return;
        }
        try {
            sessionStorage.setItem('openEditOnDashboard', '1');
        } catch (_) {}
        navigateSpa('/');
    };

    document.addEventListener('input', (e) => {
        if (e.target && e.target.id === 'commandPaletteInput') {
            selectedIndex = 0;
            renderPaletteList(e.target.value);
        }
    });

    document.addEventListener('keydown', (e) => {
        const backdrop = document.getElementById('panelCommandPalette');
        const isOpen = backdrop && !backdrop.classList.contains('hidden');

        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
            if (!backdrop) return;
            e.preventDefault();
            if (isOpen) window.closePanelCommandPalette();
            else window.openPanelCommandPalette();
            return;
        }

        if (!isOpen) {
            const tag = (document.activeElement?.tagName || '').toLowerCase();
            const isEditable = tag === 'input' || tag === 'textarea' || tag === 'select' || document.activeElement?.isContentEditable;
            if (!isEditable && e.key === '/' && backdrop) {
                e.preventDefault();
                window.openPanelCommandPalette();
            }
            return;
        }

        if (e.key === 'Escape') {
            e.preventDefault();
            window.closePanelCommandPalette();
        } else if (e.key === 'ArrowDown') {
            e.preventDefault();
            if (filteredItems.length) {
                selectedIndex = (selectedIndex + 1) % filteredItems.length;
                updateSelectedHighlight();
            }
        } else if (e.key === 'ArrowUp') {
            e.preventDefault();
            if (filteredItems.length) {
                selectedIndex = (selectedIndex - 1 + filteredItems.length) % filteredItems.length;
                updateSelectedHighlight();
            }
        } else if (e.key === 'Enter') {
            e.preventDefault();
            executeItem(selectedIndex);
        }
    });
})();
