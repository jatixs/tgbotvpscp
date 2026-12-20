/* Read server-rendered page configuration without evaluating inline JavaScript. */
function readPanelJson(page, attribute, fallback = null) {
    const raw = page.getAttribute(attribute);
    if (raw === null) return fallback;
    try {
        let parsed = JSON.parse(raw);
        if (typeof parsed === 'string') {
            try { parsed = JSON.parse(parsed); } catch {}
        }
        return parsed;
    } catch {
        return fallback;
    }
}

window.applyPanelBootstrap = function (root = document) {
    const page = root.querySelector('main[data-panel-page]');
    if (!page) return;
    window.WEB_KEY = page.dataset.panelKey || '';
    window.USER_ROLE = page.dataset.panelRole || 'users';
    window.USER_ROLE_LEVEL = Number(page.dataset.panelRoleLevel || 0);
    window.IS_MAIN_ADMIN = page.dataset.panelOwner === 'true';
    try {
        const rawI18n = page.getAttribute('data-panel-i18n') || page.dataset.panelI18n || '{}';
        let parsed = typeof rawI18n === 'string' ? JSON.parse(rawI18n) : rawI18n;
        if (typeof parsed === 'string') {
            try { parsed = JSON.parse(parsed); } catch {}
        }
        if (parsed && typeof parsed === 'object' && Object.keys(parsed).length > 0) {
            window.I18N = Object.assign({}, window.I18N || {}, parsed);
        }
    } catch {
        if (!window.I18N) window.I18N = {};
    }
    if (typeof globalThis !== 'undefined' && window.I18N) {
        try { globalThis.I18N = window.I18N; } catch {}
    }
    window.i18n = window.i18n || {};
    // Every SPA target carries its own data; fetched <script> tags are not executed.
    // Rehydrate the globals that full page loads previously created inline.
    window.master_billing_json = readPanelJson(page, 'data-panel-billing');
    if (page.dataset.panelPage === 'settings') {
        window.USERS_DATA = readPanelJson(page, 'data-panel-users');
        window.NODES_DATA = readPanelJson(page, 'data-panel-nodes');
        window.KEYBOARD_CONFIG = readPanelJson(page, 'data-panel-keyboard', {});
        window.PLUGINS_LIST = readPanelJson(page, 'data-panel-plugins', []);
        window.PLUGINS_CONFIG = readPanelJson(page, 'data-panel-plugins-config', {});
        window.USER_ALERTS = readPanelJson(page, 'data-panel-user-alerts', {});
        window.HAS_ACTIVE_NODES = page.dataset.panelHasActiveNodes === 'true';
    } else if (page.dataset.panelPage === 'dashboard') {
        window.SYS_CONFIG = readPanelJson(page, 'data-panel-config', {});
        applyDashboardLayout();
    }
    if (page.dataset.panelPingMode) {
        window.GLOBAL_PING_MODE = page.dataset.panelPingMode;
    }
};

// Resolve grid geometry before charts, streams and deferred page scripts start.
const DASHBOARD_SIZES = {
    'small': 'col-span-12 sm:col-span-6 lg:col-span-3 lg:row-span-1',
    'medium': 'col-span-12 sm:col-span-6 lg:col-span-4 lg:row-span-1',
    'standard': 'col-span-12 lg:col-span-6 lg:row-span-2',
    'wide': 'col-span-12 lg:col-span-8 lg:row-span-2',
    'large': 'col-span-12 lg:row-span-2'
};

function syncKpiGridColumns() {
    const container = document.getElementById('dashboardBlocksContainer');
    if (!container) return;
    const billingCard = container.querySelector('[data-block-id="quick_stats_billing"]');
    const billingHidden = !billingCard || billingCard.classList.contains('hidden-block') || billingCard.classList.contains('billing-empty');
    container.classList.toggle('kpi-4-col', billingHidden);
}

function captureDefaultDashboardOrder(container) {
    if (!container || container.dataset.defaultOrder) return;
    const ids = Array.from(container.querySelectorAll('.dashboard-block'))
        .map(block => block.getAttribute('data-block-id'))
        .filter(Boolean);
    container.dataset.defaultOrder = JSON.stringify(ids);
}

function applyDashboardLayout() {
    const container = document.getElementById('dashboardBlocksContainer');
    if (!container) return;
    captureDefaultDashboardOrder(container);
    const blocks = new Map();
    for (const block of container.querySelectorAll('.dashboard-block')) {
        blocks.set(block.dataset.blockId, block);
        block.dataset.currentSize = block.dataset.defaultSize;
    }
    const billing = window.master_billing_json;
    const configured = billing?.amount != null || Boolean(billing?.next_payment_date);
    blocks.get('quick_stats_billing')?.classList.toggle('billing-empty', !configured);

    let layout;
    try {
        layout = JSON.parse(localStorage.getItem('dashboardLayout'));
    } catch { /* Use the template defaults if storage is unavailable or malformed. */ }
    const custom = Array.isArray(layout) && layout.some(item => blocks.has(item?.id));
    container.classList.toggle('has-custom-layout', custom);
    if (custom) {
        for (const item of layout) {
            const block = blocks.get(item?.id);
            if (!block) continue;
            const size = Object.hasOwn(DASHBOARD_SIZES, item.size) ? item.size : block.dataset.defaultSize;
            block.dataset.currentSize = size;
            for (const classes of Object.values(DASHBOARD_SIZES)) block.classList.remove(...classes.split(' '));
            block.classList.add(...DASHBOARD_SIZES[size].split(' '));
            block.classList.toggle('hidden-block', Boolean(item.hidden));
            container.appendChild(block);
        }
    }
    syncKpiGridColumns();
}

window.applyPanelBootstrap();
