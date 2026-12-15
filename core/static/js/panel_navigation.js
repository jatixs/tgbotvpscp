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
        settings: 'settingsPageModals'
    };
    const allModalIds = Object.values(modalIdMap);
    let pending = null;
    let pendingTarget = null;
    let navigationTimer = null;
    let activeTransition = null;

    function scheduleNavigation(href) {
        clearTimeout(navigationTimer);
        navigationTimer = setTimeout(() => {
            navigationTimer = null;
            navigate(href);
        }, 120);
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
                    window.showToast?.(message);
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
                newMain.classList.remove('panel-page-enter');
                void newMain.offsetWidth;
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

/* Global Command Palette ("Поиск по панели...") & Sidebar Edit Mode helper */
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

        const monitorNodes = document.querySelectorAll('#nodesGrid [data-node-id]');
        monitorNodes.forEach((el) => {
            const nameEl = el.querySelector('h3, [data-ref="name"]');
            const name = (nameEl?.textContent || '').trim();
            const nodeId = el.getAttribute('data-node-id');
            if (name && nodeId) {
                items.push({
                    group: ru ? 'Ноды' : 'Nodes',
                    title: name,
                    meta: `#${nodeId}`,
                    run: () => el.click(),
                });
            }
        });

        return items;
    }

    function renderPaletteList(query) {
        const listEl = document.getElementById('commandPaletteList');
        if (!listEl) return;

        const q = (query || '').trim().toLowerCase();
        const all = collectItems();
        filteredItems = q
            ? all.filter((item) => (
                item.title.toLowerCase().includes(q)
                || item.group.toLowerCase().includes(q)
                || String(item.meta || '').toLowerCase().includes(q)
            ))
            : all;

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
