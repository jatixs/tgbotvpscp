/**
 * Dashboard main page logic.
 * Node card handling, drag-and-drop sorting, and detail modal windows.
 */
/* /core/static/js/dashboard.js */

// Keyboard layout conversion (RU <-> EN)
const LAYOUT_RU = 'ёйцукенгшщзхъфывапролджэячсмитьбю.ЁЙЦУКЕНГШЩЗХЪФЫВАПРОЛДЖЭЯЧСМИТЬБЮ,';
const LAYOUT_EN = '`qwertyuiop[]asdfghjkl;\'zxcvbnm,./~QWERTYUIOP{}ASDFGHJKL:"ZXCVBNM<>?';

function convertLayout(text, fromLayout, toLayout) {
    let result = '';
    for (const char of text) {
        const idx = fromLayout.indexOf(char);
        if (idx !== -1) {
            result += toLayout[idx];
        } else {
            result += char;
        }
    }
    return result;
}

function ruToEn(text) {
    return convertLayout(text, LAYOUT_RU, LAYOUT_EN);
}

function enToRu(text) {
    return convertLayout(text, LAYOUT_EN, LAYOUT_RU);
}

function detectWrongLayout(text) {
    // Check if text contains Russian letters but looks like it should be English
    const hasRussian = /[а-яё]/i.test(text);
    const hasEnglish = /[a-z]/i.test(text);

    if (hasRussian && !hasEnglish) {
        return { detected: 'ru', converted: ruToEn(text) };
    } else if (hasEnglish && !hasRussian) {
        return { detected: 'en', converted: enToRu(text) };
    }
    return null;
}

let chartRes = null;
let chartNet = null;
let nodeSSESource = null;
let logSSESource = null;
let logSwitchTimer = null;
let pendingLogKey = null;
let activeLogKey = null;
let servicesSSESource = null;
let servicesReconnectTimer = null;
let servicesLoadRequest = null;
let servicesLoadContainer = null;
const pendingServiceControls = new Set();

let agentChart = null;
let agentRangeCtl = null;
let agentTrafficSnapshot = null;
let agentAddressData = null;
let agentIpRequest = null;
let agentInterfaceSpeeds = {};
let nodeResRangeCtl = null;
let nodeNetRangeCtl = null;
let quickCpuChart = null;
let quickRamChart = null;
let quickDiskChart = null;
const QUICK_STATS_HISTORY_MAX = 30;
const quickStatsHistory = { cpu: [], ram: [], disk: [] };
let allNodesData = [];
window.currentNodeId = null;
let currentRenderList = [];
let renderedCount = 0;
const NODES_BATCH_SIZE = 15;
let nodesFirstUpdateReceived = false;



window.addEventListener('themeChanged', () => {
    requestAnimationFrame(() => {
        updateChartsColors();
    });
});

window.rebindDashboardSSE = function () {
    if (window.sseSource) {
        window.sseSource.removeEventListener('agent_stats', handleSSEAgentStats);
        window.sseSource.removeEventListener('nodes_list', handleSSENodesList);

        window.sseSource.addEventListener('agent_stats', handleSSEAgentStats);
        window.sseSource.addEventListener('nodes_list', handleSSENodesList);
    }
};

window.addEventListener('sse:ready', () => {
    if (typeof window.rebindDashboardSSE === 'function') {
        window.rebindDashboardSSE();
    }
});

window.initDashboard = function () {
    cleanupDashboardSources();
    nodesFirstUpdateReceived = false;  // Reset flag on dashboard init

    window.initGlobalLazyLoad?.();

    if (typeof applyDashboardLayout === 'function') applyDashboardLayout();
    if (typeof initDashboardEditOverlays === 'function') initDashboardEditOverlays();
    if (typeof initNodeSortDropdown === 'function') initNodeSortDropdown();
    if (typeof initAgentIpBadge === 'function') initAgentIpBadge();
    if (typeof loadServices === 'function') loadServices();

    window.rebindDashboardSSE();

    initAgentChartRange();

    if (document.getElementById('nodesList')) {
        const searchInput = document.getElementById('nodeSearch');
        if (searchInput) {
            const newSearch = searchInput.cloneNode(true);
            searchInput.parentNode.replaceChild(newSearch, searchInput);
            newSearch.addEventListener('input', () => {
                filterAndRenderNodes();
            });
        }

        const listContainer = document.getElementById('nodesList');
        if (listContainer) {
            listContainer.onscroll = function () {
                if (listContainer.scrollTop + listContainer.clientHeight >= listContainer.scrollHeight - 100) {
                    renderNextNodeBatch();
                }
            };
        }
    }
    if (document.getElementById('logsContainer')) {
        renderServiceLogsTab();
        window.switchLogType('bot');
    }

    initDashboardUptimeTooltip();
    if (typeof window.renderDashboardBillingCard === 'function') window.renderDashboardBillingCard();
    if (typeof updateQuickStatCharts === 'function') updateQuickStatCharts();

    try {
        if (sessionStorage.getItem('openEditOnDashboard') === '1') {
            sessionStorage.removeItem('openEditOnDashboard');
            if (!isDashboardEditMode && typeof toggleDashboardEditMode === 'function') {
                setTimeout(() => toggleDashboardEditMode(), 80);
            }
        }
    } catch (_) {}
};

function cleanupDashboardSources() {
    clearTimeout(logSwitchTimer);
    logSwitchTimer = null;
    pendingLogKey = null;
    activeLogKey = null;
    clearTimeout(servicesReconnectTimer);
    servicesReconnectTimer = null;
    if (servicesSSESource) {
        servicesSSESource.close();
        servicesSSESource = null;
    }
    if (nodeSSESource) {
        nodeSSESource.close();
        nodeSSESource = null;
    }
    if (logSSESource) {
        logSSESource.close();
        logSSESource = null;
    }
    if (window.nodesPollInterval) clearInterval(window.nodesPollInterval);
    if (window.agentPollInterval) clearInterval(window.agentPollInterval);
}

window.destroyDashboard = function () {
    cleanupDashboardSources();
    isDashboardEditMode = false;
    if (dashboardSortable) {
        try { dashboardSortable.destroy(); } catch {}
        dashboardSortable = null;
    }
    const hiddenPanel = document.getElementById('hiddenBlocksPanel');
    if (hiddenPanel) {
        hiddenPanel.classList.add('hidden', 'opacity-0', 'translate-y-10');
        hiddenPanel.classList.remove('opacity-100', 'translate-y-0');
    }
    document.getElementById('btnEditDashboard')?.classList.remove('is-active');
    document.getElementById('mobileEditBtn')?.classList.remove('is-active');
    if (typeof window.closeHintModal === 'function') window.closeHintModal();
    if (typeof closeNodeModal === 'function') closeNodeModal();
    if (typeof window.closeVncModal === 'function') window.closeVncModal();
    if (agentRangeCtl) {
        agentRangeCtl.destroy?.();
        agentRangeCtl = null;
    }
    if (agentChart) {
        agentChart.destroy?.();
        agentChart = null;
    }
    [quickCpuChart, quickRamChart, quickDiskChart, chartRes, chartNet].forEach(chart => {
        try { chart?.destroy?.(); } catch {}
    });
    quickCpuChart = null;
    quickRamChart = null;
    quickDiskChart = null;
    chartRes = null;
    chartNet = null;
};

function initAgentChartRange() {
    const canvas = document.getElementById('agentChart');
    if (!canvas || typeof window.createChartRangeController !== 'function') return;

    // After SPA navigation the canvas is a fresh element: the old Chart instance is dead.
    if (agentChart && agentChart.canvas !== canvas) {
        agentChart.destroy();
        agentChart = null;
    }
    if (agentRangeCtl) agentRangeCtl.destroy();
    agentRangeCtl = window.createChartRangeController({
        key: 'agentChart',
        mount: '[data-chart-range="agentChart"]',
        canvasId: 'agentChart',
        getSource: () => ({ source: 'agent' }),
        network: true,
        onInterfaceChange: () => {
            window._agentPeakSpeed = 0;
            renderAgentTraffic();
        },
        getValues: point => [point.rx, point.tx, point.ping],
        render: renderAgentChart
    });
    agentRangeCtl.start();
    renderAgentTraffic();
}

function startNodeChartRanges() {
    if (typeof window.createChartRangeController !== 'function') return;
    if (nodeResRangeCtl) nodeResRangeCtl.destroy();
    if (nodeNetRangeCtl) nodeNetRangeCtl.destroy();
    const getSource = () => (window.currentNodeId ? { source: 'node', node_id: window.currentNodeId } : null);
    nodeResRangeCtl = window.createChartRangeController({
        key: 'nodeResChart',
        mount: '[data-chart-range="nodeResChart"]',
        canvasId: 'nodeResChart',
        getSource,
        getValues: point => [point.c, point.r],
        render: renderNodeResChart
    }).start();
    nodeNetRangeCtl = window.createChartRangeController({
        key: 'nodeNetChart',
        mount: '[data-chart-range="nodeNetChart"]',
        canvasId: 'nodeNetChart',
        getSource,
        network: true,
        onInterfaceChange: () => {
            renderNodeModalTraffic();
        },
        getValues: point => [point.rx, point.tx, point.ping],
        render: renderNodeNetChart
    }).start();
}

function stopNodeChartRanges() {
    if (nodeResRangeCtl) nodeResRangeCtl.stop();
    if (nodeNetRangeCtl) nodeNetRangeCtl.stop();
}
const handleSSEAgentStats = (e) => {
    if (!document.getElementById('agentChart')) return;
    try {
        const data = JSON.parse(e.data);
        updateAgentStatsUI(data);
    } catch (err) {
        console.error("Agent stats parse error", err);
    }
};

const handleSSENodesList = (e) => {
    if (!document.getElementById('nodesList')) return;
    try {
        const data = JSON.parse(e.data);
        updateNodesListUI(data);
    } catch (err) {
        console.error("Nodes list parse error", err);
    }
};

document.addEventListener("DOMContentLoaded", () => {
    if (document.getElementById('agentChart') || document.getElementById('nodesList')) {
        window.initDashboard();
    }
});

function escapeHtml(text) {
    if (!text) return text;
    return text.replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

function formatProcessList(procList, title, colorClass = "text-gray-500") {
    if (!procList || procList.length === 0) return '';

    const rows = procList.map(procStr => {
        const match = procStr.match(/^(.*)\s\((.*)\)$/);
        let name = procStr;
        let value = "";
        let alt = "";

        if (match) {
            name = match[1];
            [value, alt = ""] = match[2].split('|');
        }

        const badgeBase = "text-[10px] font-mono font-bold bg-gray-100 dark:bg-white/10 px-1.5 py-0.5 rounded ml-2 text-gray-600 dark:text-gray-300 whitespace-nowrap";
        const valueAttrs = alt
            ? `class="proc-value-toggle cursor-pointer select-none ${badgeBase}" data-primary="${escapeHtml(value)}" data-alt="${escapeHtml(alt)}" data-showing="primary"`
            : `class="${badgeBase}"`;

        return `
        <div class="flex justify-between items-center py-1.5 border-b border-gray-500/10 last:border-0 group">
            <div class="flex items-center gap-2 overflow-hidden">
                <div class="w-1 h-1 rounded-full bg-gray-300 dark:bg-gray-600 group-hover:bg-blue-400 transition-colors"></div>
                <span class="text-xs font-medium text-gray-700 dark:text-gray-200 truncate" title="${escapeHtml(name)}">${escapeHtml(name)}</span>
            </div>
            <span ${valueAttrs}>${escapeHtml(value)}</span>
        </div>`;
    }).join('');

    return `
        <div class="min-w-[180px]">
            <div class="text-[10px] uppercase tracking-wider font-bold mb-2 pb-1 border-b border-gray-500/20 ${colorClass}">
                ${title}
            </div>
            <div class="flex flex-col">
                ${rows}
            </div>
        </div>
    `;
}

// Clicking a process value flips every value in the same modal between % and real size.
document.addEventListener('click', (e) => {
    const badge = e.target.closest?.('.proc-value-toggle');
    if (!badge) return;
    const root = badge.closest('#hintModalContent') || document;
    const showAlt = badge.dataset.showing !== 'alt';
    root.querySelectorAll('.proc-value-toggle').forEach((el) => {
        el.textContent = showAlt ? el.dataset.alt : el.dataset.primary;
        el.dataset.showing = showAlt ? 'alt' : 'primary';
    });
});

function formatInterfaceList(interfaces, type, title, colorClass = "text-gray-500") {
    if (!interfaces) return '';

    const keys = Object.keys(interfaces).sort();

    const rows = keys.map(name => {
        const val = type === 'rx' ? interfaces[name].bytes_recv : interfaces[name].bytes_sent;
        const hoverColor = colorClass.replace('text-', 'bg-');

        return `
        <div class="flex justify-between items-center py-1.5 border-b border-gray-500/10 last:border-0 group">
            <div class="flex items-center gap-2 overflow-hidden">
                <div class="w-1 h-1 rounded-full bg-gray-300 dark:bg-gray-600 group-hover:${hoverColor} transition-colors"></div>
                <span class="text-xs font-medium text-gray-700 dark:text-gray-200 truncate" title="${escapeHtml(name)}">${escapeHtml(name)}</span>
            </div>
            <span class="text-[10px] font-mono font-bold bg-gray-100 dark:bg-white/10 px-1.5 py-0.5 rounded ml-2 text-gray-600 dark:text-gray-300 whitespace-nowrap">${formatBytes(val)}</span>
        </div>`;
    }).join('');

    return `
        <div class="min-w-[180px]">
            <div class="text-[10px] uppercase tracking-wider font-bold mb-2 pb-1 border-b border-gray-500/20 ${colorClass}">
                ${title}
            </div>
            <div class="flex flex-col max-h-[200px] overflow-y-auto custom-scrollbar">
                ${rows}
            </div>
        </div>
    `;
}

function getNodeUiParams(node) {
    const statusColor = node.status === 'online' ? "bg-green-500" : (node.status === 'restarting' ? "bg-blue-500" : "bg-red-500");
    const statusText = node.status === 'restarting' ? (typeof window.I18N !== 'undefined' && window.I18N.web_status_restart ? window.I18N.web_status_restart : "RESTART") : node.status.toUpperCase();
    const statusTextClass = node.status === 'online' ? "text-green-500" : (node.status === 'restarting' ? "text-blue-500" : "text-red-500");
    const statusBg = node.status === 'online' ? "bg-green-500/10 text-green-600 dark:text-green-400" : (node.status === 'restarting' ? "bg-blue-500/10 text-blue-600 dark:text-blue-400" : "bg-red-500/10 text-red-600 dark:text-red-400");

    const cpu = Math.round(node.cpu || 0);
    const ram = Math.round(node.ram || 0);
    const disk = Math.round(node.disk || 0);

    const cpuColor = cpu > 80 ? 'text-red-500' : 'text-gray-600 dark:text-gray-300';
    const ramColor = ram > 80 ? 'text-red-500' : 'text-gray-600 dark:text-gray-300';
    const diskColor = disk > 90 ? 'text-red-500' : 'text-gray-600 dark:text-gray-300';

    return { statusColor, statusText, statusTextClass, statusBg, cpu, ram, disk, cpuColor, ramColor, diskColor };
}

function updateNodesListUI(data) {
    try {
        allNodesData = (data.nodes || []).map(node => {
            node.rxSpeed = node.net_rx_speed || 0;
            node.txSpeed = node.net_tx_speed || 0;
            const decryptedPing = typeof window.decryptData === 'function' ? window.decryptData(node.ping) : node.ping;
            node.ping = decryptedPing !== '' && decryptedPing != null && !Number.isNaN(Number(decryptedPing)) ? Number(decryptedPing) : null;
            return node;
        });
        const searchInput = document.getElementById('nodeSearch');
        const query = searchInput ? searchInput.value.trim().toLowerCase() : "";

        let newList = [];
        if (query) {
            newList = allNodesData.filter(node => {
                const name = (node.name || "").toLowerCase();
                const ip = (window.decryptData(node.ip) || "").toLowerCase();
                return name.includes(query) || ip.includes(query);
            });
        } else {
            newList = allNodesData;
        }

        const sortSelect = document.getElementById('nodeSortSelect');
        const sortMode = sortSelect ? sortSelect.value : (localStorage.getItem('dashboardSortMode') || 'custom');
        if (sortSelect && sortSelect.value !== sortMode) {
            sortSelect.value = sortMode;
        }

        if (sortMode === 'ping') {
            newList.sort((a, b) => {
                const pingA = (a.ping != null && a.ping !== '') ? parseFloat(a.ping) : Infinity;
                const pingB = (b.ping != null && b.ping !== '') ? parseFloat(b.ping) : Infinity;
                return pingA - pingB;
            });
        } else if (sortMode === 'name') {
            newList.sort((a, b) => (a.name || '').localeCompare(b.name || ''));
        } else {
            // custom
            const orderStr = localStorage.getItem('dashboardNodeOrder');
            if (orderStr) {
                try {
                    const order = JSON.parse(orderStr);
                    newList.sort((a, b) => {
                        const aDec = String(a.id);
                        const bDec = String(b.id);
                        let idxA = order.indexOf(aDec);
                        let idxB = order.indexOf(bDec);
                        if (idxA === -1) idxA = Infinity;
                        if (idxB === -1) idxB = Infinity;
                        return idxA - idxB;
                    });
                } catch(e){}
            }
        }

        const container = document.getElementById('nodesList');
        const currentElements = container ? Array.from(container.children).filter(el => el.hasAttribute('data-token')) : [];

        // Trigger render if: list length changed, first update with nodes, or first update with empty list (to show "no nodes" message)
        const needsRender = currentRenderList.length !== newList.length ||
            (currentElements.length === 0 && newList.length > 0) ||
            (!nodesFirstUpdateReceived && newList.length === 0);
        if (needsRender) {
            currentRenderList = newList;
            renderNodesList();
        } else {
            currentRenderList = newList;

            const success = updateVisibleNodes(currentElements, currentRenderList);
            if (!success) {
                renderNodesList();
            }
        }

        nodesFirstUpdateReceived = true;

        if (document.getElementById('nodesTotal')) {
            document.getElementById('nodesTotal').innerText = allNodesData.length;
        }
        if (document.getElementById('nodesActive')) {
            document.getElementById('nodesActive').innerText = allNodesData.filter(n => n.status === 'online').length;
        }
    } catch (e) {
        console.error("Nodes UI update error:", e);
    }
}

function updateVisibleNodes(elements, dataList) {
    for (let i = 0; i < elements.length; i++) {
        const el = elements[i];
        const nodeId = el.getAttribute('data-token');
        const nodeData = dataList[i];
        
        if (!nodeData) return false;
        
        const valA = nodeId;
        const valB = String(nodeData.id);
        if (valA !== valB) return false;
        
        if (nodeId !== valB) {
            el.setAttribute('data-token', valB);
        }
        const ui = getNodeUiParams(nodeData);
        const cpuEl = el.querySelector('[data-ref="cpu-val"]');
        if (cpuEl) {
            cpuEl.innerText = ui.cpu + '%';
            cpuEl.className = `text-xs font-mono font-bold ${ui.cpuColor}`;
        }
        const ramEl = el.querySelector('[data-ref="ram-val"]');
        if (ramEl) {
            ramEl.innerText = ui.ram + '%';
            ramEl.className = `text-xs font-mono font-bold ${ui.ramColor}`;
        }
        const diskEl = el.querySelector('[data-ref="disk-val"]');
        if (diskEl) {
            diskEl.innerText = ui.disk + '%';
            diskEl.className = `text-xs font-mono font-bold ${ui.diskColor}`;
        }
        
        const rxElVal = el.querySelector('[data-ref="rx-val"]');
        const rxElUnit = el.querySelector('[data-ref="rx-unit"]');
        if (rxElVal && rxElUnit) {
            const rxP = formatSpeed(nodeData.rxSpeed).split(' ');
            rxElVal.innerText = rxP[0] || '0.00';
            rxElUnit.innerText = rxP[1] || 'Kbps';
        }
        const txElVal = el.querySelector('[data-ref="tx-val"]');
        const txElUnit = el.querySelector('[data-ref="tx-unit"]');
        if (txElVal && txElUnit) {
            const txP = formatSpeed(nodeData.txSpeed).split(' ');
            txElVal.innerText = txP[0] || '0.00';
            txElUnit.innerText = txP[1] || 'Kbps';
        }

        const stDot = el.querySelector('[data-ref="status-dot"]');
        if (stDot) {
            stDot.className = `w-2.5 h-2.5 rounded-full ${ui.statusColor}`;
        }

        const pingBdg = el.querySelector('[data-ref="ping-badge"]');
        if (pingBdg) {
            const pingVal = nodeData.ping != null && nodeData.ping !== '' && !isNaN(nodeData.ping) ? parseFloat(nodeData.ping) : null;
            if (pingVal !== null) {
                let pingColor = 'bg-green-100 dark:bg-green-900/30 text-green-700 dark:text-green-400';
                if (pingVal >= 50 && pingVal < 150) pingColor = 'bg-yellow-100 dark:bg-yellow-900/30 text-yellow-700 dark:text-yellow-400';
                else if (pingVal >= 150) pingColor = 'bg-red-100 dark:bg-red-900/30 text-red-700 dark:text-red-400';
                pingBdg.className = `inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[10px] font-bold ${pingColor}`;
                pingBdg.innerText = pingVal + ((typeof window.I18N !== 'undefined' && window.I18N.web_agent_ping_unit) ? window.I18N.web_agent_ping_unit : 'ms');
            } else {
                pingBdg.className = 'hidden';
            }
        }

        const stPing = el.querySelector('[data-ref="status-ping"]');
        if (stPing) {
            if (nodeData.status === 'online') {
                stPing.className = `absolute w-2.5 h-2.5 rounded-full ${ui.statusColor} animate-ping opacity-75`;
                stPing.style.display = 'block';
            } else {
                stPing.style.display = 'none';
            }
        }
        el.setAttribute('onclick', `openNodeDetails('${valB}', '${ui.statusColor}')`);
    }
    return true;
}

function filterAndRenderNodes() {
    const searchInput = document.getElementById('nodeSearch');
    const query = searchInput ? searchInput.value.trim().toLowerCase() : "";

    let newList = [];
    if (query) {
        newList = allNodesData.filter(node => {
            const name = (node.name || "").toLowerCase();
            const ip = (window.decryptData(node.ip) || "").toLowerCase();
            return name.includes(query) || ip.includes(query);
        });
    } else {
        newList = allNodesData;
    }

    const sortSelect = document.getElementById('nodeSortSelect');
    const sortMode = sortSelect ? sortSelect.value : (localStorage.getItem('dashboardSortMode') || 'custom');
    if (sortMode === 'ping') {
        newList.sort((a, b) => {
            const pingA = (a.ping != null && a.ping !== '') ? parseFloat(a.ping) : Infinity;
            const pingB = (b.ping != null && b.ping !== '') ? parseFloat(b.ping) : Infinity;
            return pingA - pingB;
        });
    } else if (sortMode === 'name') {
        newList.sort((a, b) => (a.name || '').localeCompare(b.name || ''));
    } else {
        const orderStr = localStorage.getItem('dashboardNodeOrder');
        if (orderStr) {
            try {
                const order = JSON.parse(orderStr);
                newList.sort((a, b) => {
                    const aDec = String(a.id);
                    const bDec = String(b.id);
                    let idxA = order.indexOf(aDec);
                    let idxB = order.indexOf(bDec);
                    if (idxA === -1) idxA = Infinity;
                    if (idxB === -1) idxB = Infinity;
                    return idxA - idxB;
                });
            } catch(e){}
        }
    }
    
    currentRenderList = newList;
    renderNodesList();
}

window.isActivelySorting = false;

window.setDashboardSort = function(mode) {
    localStorage.setItem('dashboardSortMode', mode);
    window.isActivelySorting = (mode === 'custom');
    filterAndRenderNodes();
};

window.selectNodeSort = function(mode, text) {
    const menu = document.getElementById('nodeSortMenu');
    if (menu) menu.classList.add('hidden');
    
    const selectedTextEl = document.getElementById('nodeSortSelectedText');
    if (selectedTextEl) selectedTextEl.textContent = text;
    
    window.setDashboardSort(mode);
};

document.addEventListener('click', function(e) {
    const btn = document.getElementById('nodeSortBtn');
    const menu = document.getElementById('nodeSortMenu');
    if (btn && menu && !btn.contains(e.target) && !menu.contains(e.target)) {
        menu.classList.add('hidden');
    }
});

function initNodeSortDropdown() {
    const wrapper = document.getElementById('nodeSortDropdownWrapper');
    if (wrapper) {
        const sortMode = localStorage.getItem('dashboardSortMode') || 'custom';
        const selectedTextEl = document.getElementById('nodeSortSelectedText');
        if (selectedTextEl) {
            if (sortMode === 'ping') selectedTextEl.textContent = wrapper.dataset.txtPing;
            else if (sortMode === 'name') selectedTextEl.textContent = wrapper.dataset.txtName;
            else selectedTextEl.textContent = wrapper.dataset.txtCustom;
        }
    }
}

document.addEventListener('DOMContentLoaded', () => {
    initNodeSortDropdown();
});

function renderNodesList() {
    const container = document.getElementById('nodesList');
    if (!container) return;

    if (currentRenderList.length === 0) {
        let emptyText = (typeof window.I18N !== 'undefined' && window.I18N.web_no_nodes) ? window.I18N.web_no_nodes : "No nodes connected";
        const searchInput = document.getElementById('nodeSearch');
        if (searchInput && searchInput.value.trim().length > 0 && allNodesData.length > 0) {
            emptyText = (typeof window.I18N !== 'undefined' && window.I18N.web_search_nothing_found) ? window.I18N.web_search_nothing_found : "Nothing found";
        }
        container.innerHTML = window.DOMPurify.sanitize(`<div class="text-center py-8 text-gray-400 dark:text-gray-500 text-sm">${emptyText}</div>`);
        return;
    }

    container.innerHTML = window.DOMPurify.sanitize('');
    renderedCount = 0;
    renderNextNodeBatch();
    
    if (typeof window.Sortable !== 'undefined') {
        const sortMode = localStorage.getItem('dashboardSortMode') || 'custom';
        if (window.dashboardSortable) {
            window.dashboardSortable.destroy();
        }
        window.dashboardSortable = window.Sortable.create(container, {
            handle: '.drag-handle',
            animation: 150,
            disabled: sortMode !== 'custom',
            onEnd: function () {
                const newOrder = Array.from(container.querySelectorAll('[data-token]'))
                    .map(el => el.getAttribute('data-token'));
                localStorage.setItem('dashboardNodeOrder', JSON.stringify(newOrder));
                const orderMap = {};
                newOrder.forEach((t, i) => orderMap[t] = i);
                currentRenderList.sort((a, b) => {
                    const aDec = String(a.id);
                    const bDec = String(b.id);
                    let idxA = orderMap[aDec];
                    let idxB = orderMap[bDec];
                    if (idxA === undefined) idxA = Infinity;
                    if (idxB === undefined) idxB = Infinity;
                    return idxA - idxB;
                });
            }
        });
    }
}

function renderNextNodeBatch() {
    const container = document.getElementById('nodesList');
    if (!container) return;

    if (renderedCount >= currentRenderList.length) return;

    const batch = currentRenderList.slice(renderedCount, renderedCount + NODES_BATCH_SIZE);

    const lblCpu = (typeof window.I18N !== 'undefined' && window.I18N.web_label_cpu) ? window.I18N.web_label_cpu : "CPU";
    const lblRam = (typeof window.I18N !== 'undefined' && window.I18N.web_label_ram) ? window.I18N.web_label_ram : "RAM";
    const lblDisk = (typeof window.I18N !== 'undefined' && window.I18N.web_label_disk) ? window.I18N.web_label_disk : "DISK";
    const lblStatus = (typeof window.I18N !== 'undefined' && window.I18N.web_label_status) ? window.I18N.web_label_status : "STATUS";
    const lblRx = (typeof window.I18N !== 'undefined' && window.I18N.web_label_rx) ? window.I18N.web_label_rx : "ВХ";
    const lblTx = (typeof window.I18N !== 'undefined' && window.I18N.web_label_tx) ? window.I18N.web_label_tx : "ИСХ";

    const sortMode = localStorage.getItem('dashboardSortMode') || 'custom';
    const dragHandleClass = (sortMode === 'custom' && window.isActivelySorting) ? '' : 'hidden ';

    const html = batch.map(node => {
        const ui = getNodeUiParams(node);
        const rxP = formatSpeed(node.rxSpeed).split(' ');
        const rxVal = rxP[0] || '0.00';
        const rxUnit = rxP[1] || 'Kbps';
        const txP = formatSpeed(node.txSpeed).split(' ');
        const txVal = txP[0] || '0.00';
        const txUnit = txP[1] || 'Kbps';

        const pingVal = node.ping != null && node.ping !== '' && !isNaN(node.ping) ? parseFloat(node.ping) : null;
        let pingHtml = '';
        if (pingVal !== null) {
            let pingColor = 'bg-green-100 dark:bg-green-900/30 text-green-700 dark:text-green-400';
            if (pingVal >= 50 && pingVal < 150) pingColor = 'bg-yellow-100 dark:bg-yellow-900/30 text-yellow-700 dark:text-yellow-400';
            else if (pingVal >= 150) pingColor = 'bg-red-100 dark:bg-red-900/30 text-red-700 dark:text-red-400';
            pingHtml = `<span data-ref="ping-badge" class="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[10px] font-bold ${pingColor}">${pingVal}${(typeof window.I18N !== 'undefined' && window.I18N.web_agent_ping_unit) ? window.I18N.web_agent_ping_unit : 'ms'}</span>`;
        } else {
            pingHtml = `<span data-ref="ping-badge" class="hidden"></span>`;
        }

        return `
        <div data-token="${node.id}" class="bg-white dark:bg-white/5 hover:bg-gray-50 dark:hover:bg-white/10 transition-all duration-200 rounded-xl border border-gray-100 dark:border-white/5 cursor-pointer shadow-sm hover:shadow-md group animate-fade-in-up" data-action="open-node-details" data-color="${ui.statusColor}">
            
            <div class="node-row p-3 sm:p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 sm:gap-4">
                
                <div class="flex flex-1 items-center gap-3 min-w-0">
                    <div class="${dragHandleClass}drag-handle p-2 -ml-2 text-gray-300 hover:text-gray-500 dark:text-white/20 dark:hover:text-white/50 cursor-grab active:cursor-grabbing transition" data-action="stop-propagation">
                        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path stroke-linecap="round" stroke-linejoin="round" d="M8 9h8M8 15h8"/></svg>
                    </div>
                    <div class="relative shrink-0 flex items-center justify-center w-8 h-8 rounded-full bg-gray-100 dark:bg-black/20">
                        <div data-ref="status-dot" class="w-2.5 h-2.5 rounded-full ${ui.statusColor}"></div>
                        <div data-ref="status-ping" class="absolute w-2.5 h-2.5 rounded-full ${ui.statusColor} animate-ping opacity-75" style="${node.status === 'online' ? '' : 'display:none'}"></div>
                    </div>
                    <div class="min-w-0 flex-1">
                        <div class="flex items-center gap-2">
                            <div data-ref="name" class="font-bold text-sm text-gray-900 dark:text-white truncate group-hover:text-blue-600 dark:group-hover:text-blue-400 transition">${window.replaceEmojisWithFlagsHTML(escapeHtml(node.name))}</div>
                        </div>
                        <div class="flex items-center gap-2 mt-1 min-w-0">
                            ${window.renderNodeIpBadge(node)}
                            ${pingHtml}
                        </div>
                    </div>
                </div>

                <div class="node-stats flex flex-wrap sm:flex-nowrap items-center justify-between sm:justify-end gap-x-1 gap-y-5 sm:gap-4 mt-1 sm:mt-0 pt-3 sm:pt-0 border-t border-gray-100 dark:border-white/5 sm:border-0 pb-5 sm:pb-0 w-full sm:w-auto">
                    
                    <div class="node-stat-col text-center flex-1 sm:flex-none">
                        <div class="text-[9px] font-bold text-gray-400 uppercase tracking-wider mb-0.5">${lblCpu}</div>
                        <div data-ref="cpu-val" class="text-xs font-mono font-bold ${ui.cpuColor}" style="font-variant-numeric:tabular-nums">${ui.cpu}%</div>
                    </div>

                    <div class="node-stat-col text-center flex-1 sm:flex-none">
                        <div class="text-[9px] font-bold text-gray-400 uppercase tracking-wider mb-0.5">${lblRam}</div>
                        <div data-ref="ram-val" class="text-xs font-mono font-bold ${ui.ramColor}" style="font-variant-numeric:tabular-nums">${ui.ram}%</div>
                    </div>

                    <div class="node-stat-col text-center flex-1 sm:flex-none">
                        <div class="text-[9px] font-bold text-gray-400 uppercase tracking-wider mb-0.5">${lblDisk}</div>
                        <div data-ref="disk-val" class="text-xs font-mono font-bold ${ui.diskColor}" style="font-variant-numeric:tabular-nums">${ui.disk}%</div>
                    </div>

                    <div class="node-stat-col-wide text-center flex-1 sm:flex-none">
                        <div class="flex items-center justify-center gap-0.5 mb-0.5">
                            <svg class="w-3 h-3 text-green-500 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 14l-7 7m0 0l-7-7m7 7V3"/></svg>
                            <span data-ref="rx-unit" class="text-[9px] font-bold text-gray-400 uppercase tracking-wider">${rxUnit}</span>
                        </div>
                        <div data-ref="rx-val" class="text-xs font-mono font-bold text-green-500 dark:text-green-400" style="font-variant-numeric:tabular-nums">${rxVal}</div>
                    </div>

                    <div class="node-stat-col-wide text-center flex-1 sm:flex-none">
                        <div class="flex items-center justify-center gap-0.5 mb-0.5">
                            <svg class="w-3 h-3 text-blue-500 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 10l7-7m0 0l7 7m-7-7v18"/></svg>
                            <span data-ref="tx-unit" class="text-[9px] font-bold text-gray-400 uppercase tracking-wider">${txUnit}</span>
                        </div>
                        <div data-ref="tx-val" class="text-xs font-mono font-bold text-blue-500 dark:text-blue-400" style="font-variant-numeric:tabular-nums">${txVal}</div>
                    </div>
                </div>
            </div>
        </div>`;
    }).join('');

    container.insertAdjacentHTML('beforeend', html);
    window.initializeIpBadges(container);
    renderedCount += batch.length;
}

function applyAgentWarning(type, val, threshold, def) {
    const warnIcon = document.getElementById(`warn-${type}`);
    const statEl = document.getElementById(`stat_${type}`);
    const progEl = document.getElementById(`prog_${type}`);
    const iconContainer = document.getElementById(`icon-${type}`);
    if (!warnIcon || !statEl || !progEl) return;
    
    const isPeak = val >= Math.max(threshold, 95) || val >= threshold + 5;
    const isWarn = val >= threshold;

    if (isPeak) {
        warnIcon.classList.remove('hidden');
        statEl.className = `kpi-value text-red-600 dark:text-red-400`;
        progEl.className = `h-1.5 rounded-full transition-all duration-1000 ease-out bg-red-500`;
        if (iconContainer) iconContainer.className = `kpi-icon-box relative bg-red-100 dark:bg-red-500/20 text-red-600 dark:text-red-400`;
    } else if (isWarn) {
        warnIcon.classList.remove('hidden');
        statEl.className = `kpi-value text-orange-500 dark:text-orange-400`;
        progEl.className = `h-1.5 rounded-full transition-all duration-1000 ease-out bg-orange-500`;
        if (iconContainer) iconContainer.className = `kpi-icon-box relative bg-orange-100 dark:bg-orange-500/20 text-orange-600 dark:text-orange-400`;
    } else {
        warnIcon.classList.add('hidden');
        statEl.className = `kpi-value ${def.text}`;
        progEl.className = `h-1.5 rounded-full transition-all duration-1000 ease-out ${def.bg}`;
        if (iconContainer) iconContainer.className = `kpi-icon-box kpi-icon-${type} relative`;
    }
}

function renderAgentTraffic() {
    const name = agentRangeCtl?.getInterface() || '';
    const badge = document.getElementById('trafficInterfaceName');
    if (badge) badge.textContent = name || (typeof window.I18N !== 'undefined' && window.I18N.web_chart_all_interfaces) || 'All interfaces';

    const data = agentTrafficSnapshot;
    if (!data?.stats) return;
    let rxSpeed = 0,
        txSpeed = 0;
    if (data.history && data.history.length >= 2) {
        const last = data.history[data.history.length - 1];
        const prev = data.history[data.history.length - 2];
        const dt = last.t - prev.t;
        if (dt > 0) {
            rxSpeed = Math.max(0, (last.rx - prev.rx) * 8 / dt / 1024);
            txSpeed = Math.max(0, (last.tx - prev.tx) * 8 / dt / 1024);
        }
    }

    const selected = name ? data.stats.interfaces?.[name] : null;
    const rxTotal = name ? selected?.bytes_recv : data.stats.net_recv;
    const txTotal = name ? selected?.bytes_sent : data.stats.net_sent;
    if (name) {
        rxSpeed = agentInterfaceSpeeds[name]?.rx;
        txSpeed = agentInterfaceSpeeds[name]?.tx;
    }
    const interfaceStats = name ? (selected ? { [name]: selected } : {}) : data.stats.interfaces;
    const speedStyle = "text-xs text-gray-400 font-normal ml-2 pl-2 border-l border-gray-300 dark:border-white/20";
    const rxEl = document.getElementById('stat_net_recv');
    if (rxEl) rxEl.innerHTML = window.DOMPurify.sanitize(`${(rxTotal == null ? '—' : formatBytes(rxTotal))} <span class="${speedStyle}">${(rxSpeed == null ? '—' : formatSpeed(rxSpeed))}</span>`);

    const txEl = document.getElementById('stat_net_sent');
    if (txEl) txEl.innerHTML = window.DOMPurify.sanitize(`${(txTotal == null ? '—' : formatBytes(txTotal))} <span class="${speedStyle}">${(txSpeed == null ? '—' : formatSpeed(txSpeed))}</span>`);

    // Update S-size agent stats bars (TX/RX speed + progress)
    const barTxText = document.getElementById('agentStatsBarTxText');
    if (barTxText) barTxText.textContent = (txSpeed == null ? '—' : formatSpeed(txSpeed));
    const barRxText = document.getElementById('agentStatsBarRxText');
    if (barRxText) barRxText.textContent = (rxSpeed == null ? '—' : formatSpeed(rxSpeed));

    const peakSpeed = Math.max(rxSpeed || 0, txSpeed || 0, window._agentPeakSpeed || 0, 1);
    window._agentPeakSpeed = peakSpeed;
    const barTxProg = document.getElementById('agentStatsBarTxProg');
    if (barTxProg) barTxProg.style.width = Math.min(100, ((txSpeed || 0) / peakSpeed) * 100).toFixed(1) + '%';
    const barRxProg = document.getElementById('agentStatsBarRxProg');
    if (barRxProg) barRxProg.style.width = Math.min(100, ((rxSpeed || 0) / peakSpeed) * 100).toFixed(1) + '%';

    if (interfaceStats) {
        const hintRx = document.getElementById('hint-rx');
        if (hintRx) {
            const title = (typeof window.I18N !== 'undefined' && window.I18N.web_hint_traffic_in) ? window.I18N.web_hint_traffic_in : "Inbound Traffic";
            hintRx.innerHTML = window.DOMPurify.sanitize(formatInterfaceList(interfaceStats, 'rx', title, "text-green-500"));
        }
        const hintTx = document.getElementById('hint-tx');
        if (hintTx) {
            const title = (typeof window.I18N !== 'undefined' && window.I18N.web_hint_traffic_out) ? window.I18N.web_hint_traffic_out : "Outbound Traffic";
            hintTx.innerHTML = window.DOMPurify.sanitize(formatInterfaceList(interfaceStats, 'tx', title, "text-blue-500"));
        }
    }

    const totalNet = (rxTotal || 0) + (txTotal || 0);
    const rxPercent = totalNet > 0 ? rxTotal / totalNet * 100 : 0;
    const txPercent = totalNet > 0 ? txTotal / totalNet * 100 : 0;
    const barRx = document.getElementById('trafficBarRx');
    const barTx = document.getElementById('trafficBarTx');
    if (barRx) barRx.style.width = rxPercent + '%';
    if (barTx) barTx.style.width = txPercent + '%';

}

function updateAgentStatsUI(data) {
    try {
        const freeIcon = `<svg xmlns="http://www.w3.org/2000/svg" class="h-3 w-3 inline mb-0.5 opacity-60" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" /></svg>`;

        if (data.stats) {
            pushQuickStatHistory('cpu', data.stats.cpu);
            pushQuickStatHistory('ram', data.stats.ram);
            pushQuickStatHistory('disk', data.stats.disk);

            const cpuEl = document.getElementById('stat_cpu');
            const progCpu = document.getElementById('prog_cpu');
            if (cpuEl) {
                let html = `${Math.round(data.stats.cpu)}%`;
                if (data.stats.cpu_freq) {
                    html += ` <span class="text-xs font-normal opacity-60">/ ${formatHz(data.stats.cpu_freq)}</span>`;
                }
                cpuEl.innerHTML = window.DOMPurify.sanitize(html);
                const hintCpu = document.getElementById('hint-cpu');
                if (hintCpu) {
                    const title = (typeof window.I18N !== 'undefined' && window.I18N.web_top_cpu) ? window.I18N.web_top_cpu : "Top CPU Consumers";
                    hintCpu.innerHTML = window.DOMPurify.sanitize(formatProcessList(data.stats.process_cpu, title, "text-blue-500"));
                }
            }
            if (progCpu) {
                progCpu.style.width = data.stats.cpu + "%";
                if (typeof window.SYS_CONFIG !== 'undefined') {
                    applyAgentWarning('cpu', data.stats.cpu, window.SYS_CONFIG.cpu_threshold || 90, {
                        text: 'text-sky-500 dark:text-sky-400',
                        bg: 'bg-sky-500',
                        iconBg: 'bg-sky-100 dark:bg-sky-500/20'
                    });
                }
            }

            const ramEl = document.getElementById('stat_ram');
            const progRam = document.getElementById('prog_ram');
            if (ramEl) {
                let html = `${Math.round(data.stats.ram)}%`;
                if (data.stats.ram_used !== undefined) {
                    html += ` <span class="text-xs font-normal opacity-60">/ ${formatBytes(data.stats.ram_total - data.stats.ram_used)} ${freeIcon}</span>`;
                }
                ramEl.innerHTML = window.DOMPurify.sanitize(html);
                const hintRam = document.getElementById('hint-ram');
                if (hintRam) {
                    const title = (typeof window.I18N !== 'undefined' && window.I18N.web_top_ram) ? window.I18N.web_top_ram : "Top Memory Consumers";
                    hintRam.innerHTML = window.DOMPurify.sanitize(formatProcessList(data.stats.process_ram, title, "text-purple-500"));
                }
            }
            if (progRam) {
                progRam.style.width = data.stats.ram + "%";
                if (typeof window.SYS_CONFIG !== 'undefined') {
                    applyAgentWarning('ram', data.stats.ram, window.SYS_CONFIG.ram_threshold || 90, {
                        text: 'text-purple-600 dark:text-purple-400',
                        bg: 'bg-purple-500',
                        iconBg: 'bg-purple-100 dark:bg-purple-500/20'
                    });
                }
            }

            const diskEl = document.getElementById('stat_disk');
            const progDisk = document.getElementById('prog_disk');
            if (diskEl) {
                let html = `${Math.round(data.stats.disk)}%`;
                if (data.stats.disk_free) {
                    html += ` <span class="text-xs font-normal opacity-60">/ ${formatBytes(data.stats.disk_free)} ${freeIcon}</span>`;
                }
                diskEl.innerHTML = window.DOMPurify.sanitize(html);
                const hintDisk = document.getElementById('hint-disk');
                if (hintDisk) {
                    const title = (typeof window.I18N !== 'undefined' && window.I18N.web_top_disk) ? window.I18N.web_top_disk : "Top I/O Usage";
                    hintDisk.innerHTML = window.DOMPurify.sanitize(formatProcessList(data.stats.process_disk, title, "text-emerald-500"));
                }
            }
            if (progDisk) {
                progDisk.style.width = data.stats.disk + "%";
                if (typeof window.SYS_CONFIG !== 'undefined') {
                    applyAgentWarning('disk', data.stats.disk, window.SYS_CONFIG.disk_threshold || 95, {
                        text: 'text-green-600 dark:text-green-400',
                        bg: 'bg-green-500',
                        iconBg: 'bg-green-100 dark:bg-green-500/20'
                    });
                }
            }

            const previous = agentTrafficSnapshot;
            const dt = data.stats.network_sample_time - (previous?.stats.network_sample_time || 0);
            agentInterfaceSpeeds = {};
            if (previous && dt > 0 && dt <= 120) {
                for (const [name, counters] of Object.entries(data.stats.interfaces || {})) {
                    const old = previous.stats.interfaces?.[name];
                    if (old && counters.bytes_recv >= old.bytes_recv && counters.bytes_sent >= old.bytes_sent) {
                        agentInterfaceSpeeds[name] = {
                            rx: (counters.bytes_recv - old.bytes_recv) * 8 / dt / 1024,
                            tx: (counters.bytes_sent - old.bytes_sent) * 8 / dt / 1024
                        };
                    }
                }
            }
            agentTrafficSnapshot = data;
            renderAgentTraffic();

            const uptimeEl = document.getElementById('stat_uptime');
            if (uptimeEl) uptimeEl.innerText = formatUptime(data.stats.boot_time);

            const avail = data.stats.agent_availability || {};
            renderAgentUptimePills(avail);

            const hintUptime = document.getElementById('hint-uptime');
            if (hintUptime) {
                const fmtDt = (ts) => ts ? new Date(ts * 1000).toLocaleString() : '—';

                const mkRow = (label, value, valueClass) => `
                    <div class="flex items-center justify-between py-2">
                        <span class="text-[10px] text-gray-500 font-bold uppercase tracking-wider shrink-0 mr-3">${escapeHtml(label)}</span>
                        <span class="font-mono text-sm font-bold ${valueClass || 'text-gray-700 dark:text-gray-200'} text-right">${escapeHtml(String(value))}</span>
                    </div>`;

                hintUptime.innerHTML = window.DOMPurify.sanitize(`
                    <div class="flex flex-col divide-y divide-gray-100 dark:divide-white/5 mt-2">
                        ${mkRow(window.I18N?.web_agent_uptime_os || 'Current OS Uptime', data.stats.boot_time ? formatUptime(data.stats.boot_time) : '—')}
                        ${mkRow(window.I18N?.web_nodes_monitor_last_outage || 'Last outage', fmtDt(avail.last_downtime_at))}
                        ${mkRow(window.I18N?.web_nodes_monitor_last_reboot || 'Last reboot', fmtDt(avail.last_reboot_at))}
                        ${mkRow(window.I18N?.web_nodes_monitor_total_uptime || 'Total uptime', formatDuration(avail.total_online_secs))}
                        ${mkRow(window.I18N?.web_agent_downtime || 'Downtime', formatDuration(avail.total_downtime_secs), 'text-red-600 dark:text-red-400')}
                        ${mkRow(window.I18N?.web_nodes_monitor_internet_downtime || 'Internet downtime', formatDuration(avail.internet_downtime_secs), 'text-amber-600 dark:text-amber-400')}
                        ${mkRow(window.I18N?.web_nodes_monitor_physical_downtime || 'Physical downtime', formatDuration(avail.physical_downtime_secs), 'text-violet-600 dark:text-violet-400')}
                    </div>
                    <div class="mt-3 flex justify-end">
                        <button data-action="reset-agent-uptime" class="text-xs font-bold text-blue-600 hover:text-blue-500 bg-blue-100/50 hover:bg-blue-100 dark:bg-blue-900/30 dark:hover:bg-blue-900/50 px-3 py-1 rounded transition-colors hidden" id="agentHintResetBtn">
                            ${escapeHtml(window.I18N?.web_reset_uptime || 'Reset Uptime')}
                        </button>
                    </div>`);

                // Handle reset button visibility based on whether we are at system defaults
                const isDefault = (avail.total_downtime_secs || 0) === 0;
                if (!isDefault && typeof window.USER_ROLE !== 'undefined' && window.USER_ROLE === 'admins') {
                    document.getElementById('agentHintResetBtn')?.classList.remove('hidden');
                }
            }

            if (data.stats.ip) {
                const ipv4 = window.decryptData(data.stats.ip);
                const ipv6 = agentAddressData?.ipv6?.primary || '';
                window.updateIpBadge(document.getElementById('agentIpBadge'), window.ipBadgeState(ipv4, ipv6, 'agent'));
            }

            const pingEl = document.getElementById('agentPing');
            if (pingEl) {
                if (data.stats.ping) {
                    const pingValue = window.decryptData(data.stats.ping);
                    let pingText = pingValue || 'n/a';
                    if (pingValue && !isNaN(pingValue)) {
                        const unit = (typeof window.I18N !== 'undefined' && window.I18N.web_agent_ping_unit) ? window.I18N.web_agent_ping_unit : 'ms';
                        pingText = pingValue + ' ' + unit;
                    }
                    if (typeof window.animateDecryption === 'function') {
                        window.animateDecryption(pingEl, pingText, 800, 'agent_ping');
                    } else {
                        pingEl.innerText = pingText;
                    }
                } else {
                    pingEl.innerText = 'n/a';
                }
            }
        }
        updateQuickStatCharts();
    } catch (e) {
        console.error("Agent stats UI error:", e);
    }
}

function renderAgentUptimePills(avail) {
    const onlineSecs = avail.total_online_secs || 0;
    const downSecs = avail.total_downtime_secs || 0;
    const onlineLabel = document.getElementById('uptime_online_label');
    const downtimeLabel = document.getElementById('uptime_downtime_label');
    const pctLabel = document.getElementById('uptime_percent_label');

    const isEn = typeof document !== 'undefined' && document.documentElement?.lang === 'en';
    if (onlineLabel) {
        const defaultOnline = isEn ? 'Online' : 'В сети';
        onlineLabel.innerText = (window.I18N?.web_nodes_monitor_total_uptime || defaultOnline) + ': ' + formatDuration(onlineSecs);
    }
    if (downtimeLabel) {
        const defaultDown = isEn ? 'Downtime' : 'Простой';
        downtimeLabel.innerText = (window.I18N?.web_agent_downtime || defaultDown) + ': ' + formatDuration(downSecs);
    }
    if (pctLabel) {
        const rollingPct = avail.rolling_uptime_pct !== undefined ? avail.rolling_uptime_pct : 100;
        const defaultAvail = isEn ? 'Availability' : 'Доступность';
        pctLabel.innerText = `${rollingPct}% ${window.I18N?.web_availability || window.I18N?.web_uptime || defaultAvail}`;
    }

    const uptimeOnlineBar = document.getElementById('uptimeBarOnline');
    const uptimeDowntimeBar = document.getElementById('uptimeBarDowntime');
    if (uptimeOnlineBar && uptimeDowntimeBar) {
        const totalSecs = onlineSecs + downSecs;
        const onlinePct = totalSecs > 0 ? (onlineSecs / totalSecs) * 100 : 100;
        uptimeOnlineBar.style.width = onlinePct + '%';
        uptimeDowntimeBar.style.width = (100 - onlinePct) + '%';
    }

    const pillsContainer = document.getElementById('uptimePillsContainer');
    if (!pillsContainer) return;
    const pills = avail.pills;
    if (!Array.isArray(pills) || pills.length === 0) return;

    window._uptimePillsData = pills;

    let tooltip = document.getElementById('uptimePillTooltip');
    if (!tooltip) {
        tooltip = document.createElement('div');
        tooltip.id = 'uptimePillTooltip';
        tooltip.className = 'uptime-pill-tooltip';
        document.body.appendChild(tooltip);

        window.addEventListener('scroll', hidePillTooltip, { passive: true });
        document.addEventListener('click', (e) => {
            if (!e.target.closest('.uptime-pill')) {
                hidePillTooltip();
            }
        });
    }

    const existingPills = pillsContainer.children;
    if (existingPills.length !== pills.length) {
        pillsContainer.innerHTML = '';
        pills.forEach((p, idx) => {
            const pill = document.createElement('div');
            pill.className = 'uptime-pill';
            pill.setAttribute('data-idx', String(idx));
            pill.setAttribute('tabindex', '0');
            pill.setAttribute('aria-label', `${p.title || ''} ${p.uptime_pct !== null ? p.uptime_pct + '%' : ''}`);
            pill.style.background = getPillBackground(p.segments);

            pill.addEventListener('mouseenter', () => showPillTooltip(pill, idx));
            pill.addEventListener('mouseleave', () => hidePillTooltip());
            pill.addEventListener('focus', () => showPillTooltip(pill, idx));
            pill.addEventListener('blur', () => hidePillTooltip());
            pill.addEventListener('click', (e) => {
                e.stopPropagation();
                showPillTooltip(pill, idx);
            });

            pillsContainer.appendChild(pill);
        });
    } else {
        pills.forEach((p, idx) => {
            const pill = existingPills[idx];
            const targetBg = getPillBackground(p.segments);
            if (pill.style.background !== targetBg) {
                pill.style.background = targetBg;
            }
        });
    }
}

function getPillBackground(segments) {
    const isDark = document.documentElement.classList.contains('dark');
    const colorMap = {
        green: '#10b981',
        yellow: '#f59e0b',
        red: '#ef4444',
        grey: isDark ? 'rgba(75, 85, 99, 0.45)' : 'rgba(156, 163, 175, 0.35)'
    };

    const segs = Array.isArray(segments) && segments.length === 3
        ? segments
        : ['green', 'green', 'green'];

    const c0 = colorMap[segs[0]] || colorMap.green;
    const c1 = colorMap[segs[1]] || colorMap.green;
    const c2 = colorMap[segs[2]] || colorMap.green;

    // Solid color when all 3 match (eliminates any subpixel seam lines)
    if (c0 === c1 && c1 === c2) {
        return c0;
    }
    if (c0 === c1) {
        return `linear-gradient(to bottom, ${c0} 0%, ${c0} 66.67%, ${c2} 66.67%, ${c2} 100%)`;
    }
    if (c1 === c2) {
        return `linear-gradient(to bottom, ${c0} 0%, ${c0} 33.33%, ${c1} 33.33%, ${c1} 100%)`;
    }
    return `linear-gradient(to bottom, ${c0} 0%, ${c0} 33.33%, ${c1} 33.33%, ${c1} 66.67%, ${c2} 66.67%, ${c2} 100%)`;
}

function showPillTooltip(pill, idx) {
    const tooltip = document.getElementById('uptimePillTooltip');
    const pills = window._uptimePillsData;
    if (!tooltip || !pills || !pills[idx]) return;

    const p = pills[idx];
    const rect = pill.getBoundingClientRect();

    let dotClass = 'dot-green';
    let titleText = window.I18N?.web_uptime_operational || 'Доступен';
    if (p.status === 'nodata') {
        dotClass = 'dot-grey';
        titleText = window.I18N?.web_uptime_no_data || 'Нет информации';
    } else if (p.status === 'physical') {
        dotClass = 'dot-red';
        titleText = window.I18N?.web_uptime_physical_outage || 'Физический простой';
    } else if (p.status === 'internet') {
        dotClass = 'dot-yellow';
        titleText = window.I18N?.web_uptime_internet_outage || 'Сбой сети';
    }

    const pctStr = p.uptime_pct !== null && p.uptime_pct !== undefined ? ` (${p.uptime_pct}%)` : '';

    const startDate = new Date(p.start * 1000);
    const endDate = new Date(p.end * 1000);
    const startDayStr = startDate.toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
    const startTimeStr = startDate.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
    const endTimeStr = endDate.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
    const timeRangeStr = `${startDayStr}, ${startTimeStr} – ${endTimeStr}`;

    let detailsHtml = '';
    if (p.status === 'nodata') {
        detailsHtml = `<div class="text-[10px] text-gray-400 dark:text-gray-500">${window.I18N?.web_uptime_no_data_desc || 'Мониторинг еще не велся'}</div>`;
    } else if (p.phys_seconds > 0 || p.net_seconds > 0) {
        if (p.net_seconds > 0) {
            detailsHtml += `<div class="uptime-tooltip-row"><span>${window.I18N?.web_uptime_net_downtime || 'Простой сети'}:</span><span class="font-mono text-amber-500 font-bold">${formatDuration(p.net_seconds)}</span></div>`;
        }
        if (p.phys_seconds > 0) {
            detailsHtml += `<div class="uptime-tooltip-row"><span>${window.I18N?.web_uptime_phys_downtime || 'Физический простой'}:</span><span class="font-mono text-red-500 font-bold">${formatDuration(p.phys_seconds)}</span></div>`;
        }
    } else {
        detailsHtml = `<div class="text-[10px] text-emerald-500 font-medium">${window.I18N?.web_uptime_no_outages || 'Без сбоев (100%)'}</div>`;
    }

    tooltip.innerHTML = window.DOMPurify.sanitize(`
        <div class="uptime-tooltip-header">
            <span class="uptime-tooltip-dot ${dotClass}"></span>
            <span>${escapeHtml(titleText)}${escapeHtml(pctStr)}</span>
        </div>
        <div class="uptime-tooltip-time">${escapeHtml(timeRangeStr)}</div>
        ${detailsHtml}
    `);

    tooltip.style.left = `${Math.round(rect.left + rect.width / 2)}px`;
    tooltip.style.top = `${Math.round(rect.top - 8)}px`;
    tooltip.classList.add('active');
}

function hidePillTooltip() {
    const tooltip = document.getElementById('uptimePillTooltip');
    if (tooltip) {
        tooltip.classList.remove('active');
    }
}

function updateChartsColors() {
    const isDark = document.documentElement.classList.contains('dark');
    const gridColor = isDark ? 'rgba(255, 255, 255, 0.06)' : 'rgba(15, 23, 42, 0.06)';
    const tickColor = isDark ? '#94a3b8' : '#64748b';
    [agentChart, chartRes, chartNet].forEach(chart => {
        if (chart) {
            chart.options.scales.x.grid.color = 'transparent';
            chart.options.scales.x.ticks.color = tickColor;
            chart.options.scales.y.grid.color = gridColor;
            chart.options.scales.y.ticks.color = tickColor;
            if (chart.options.plugins.legend) chart.options.plugins.legend.labels.color = tickColor;
            chart.update('none');
        }
    });
}

function getGradient(ctx, colorBase) {
    const gradient = ctx.createLinearGradient(0, 0, 0, 400);
    gradient.addColorStop(0, colorBase.replace(')', ', 0.5)').replace('rgb', 'rgba'));
    gradient.addColorStop(1, colorBase.replace(')', ', 0.0)').replace('rgb', 'rgba'));
    return gradient;
}

function pushQuickStatHistory(key, value) {
    if (typeof value !== 'number' || Number.isNaN(value)) return;
    const hist = quickStatsHistory[key];
    hist.push(value);
    if (hist.length > QUICK_STATS_HISTORY_MAX) hist.shift();
}

function getQuickStatColor(key, defaultRgb) {
    const hist = quickStatsHistory[key];
    const val = hist && hist.length ? hist[hist.length - 1] : 0;
    if (typeof window.SYS_CONFIG !== 'undefined') {
        const threshold = (key === 'cpu' ? window.SYS_CONFIG.cpu_threshold : key === 'ram' ? window.SYS_CONFIG.ram_threshold : window.SYS_CONFIG.disk_threshold) || 90;
        const isPeak = val >= Math.max(threshold, 95) || val >= threshold + 5;
        const isWarn = val >= threshold;
        if (isPeak) return 'rgb(239, 68, 68)';
        if (isWarn) return 'rgb(249, 115, 22)';
    }
    return defaultRgb;
}

function renderQuickStatChart(canvasId, existingChart, colorRgb, historyKey) {
    const canvas = document.getElementById(canvasId);
    // Skip while the block is sized "small" (canvas hidden, width is 0) - it will be
    // picked up on the next data tick once the block is resized and becomes visible.
    if (!canvas || canvas.clientWidth === 0) return existingChart;

    if (existingChart && existingChart.canvas !== canvas) {
        try { existingChart.destroy(); } catch {}
        existingChart = null;
    }

    const rawData = quickStatsHistory[historyKey];
    if (!rawData || !rawData.length) return existingChart;
    const data = rawData.length === 1 ? [rawData[0], rawData[0]] : rawData;

    if (existingChart) {
        const nextData = data.slice();
        const previousData = existingChart.data.datasets[0].data || [];
        const colorChanged = existingChart.data.datasets[0].borderColor !== colorRgb;
        const dataChanged = previousData.length !== nextData.length || !previousData.every((value, index) => Object.is(value, nextData[index]));
        if (!dataChanged && !colorChanged) {
            return existingChart;
        }
        const ctx = canvas.getContext('2d');
        if (colorChanged) {
            existingChart.data.datasets[0].borderColor = colorRgb;
            existingChart.data.datasets[0].backgroundColor = getGradient(ctx, colorRgb);
        }
        existingChart.data.labels = nextData.map(() => '');
        existingChart.data.datasets[0].data = nextData;
        existingChart.update(document.documentElement.classList.contains('perf-mode') ? 'none' : undefined);
        return existingChart;
    }

    const ctx = canvas.getContext('2d');
    return new window.Chart(ctx, {
        type: 'line',
        data: {
            labels: data.map(() => ''),
            datasets: [{
                data: data.slice(),
                borderColor: colorRgb,
                borderWidth: 2,
                backgroundColor: getGradient(ctx, colorRgb),
                fill: true
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            animation: document.documentElement.classList.contains('perf-mode') ? false : undefined,
            scales: {
                x: { display: false },
                y: { display: false, min: 0, max: 100 }
            },
            plugins: { legend: { display: false }, tooltip: { enabled: false } },
            elements: { line: { tension: 0.4 }, point: { radius: 0 } }
        }
    });
}

function updateQuickStatCharts() {
    quickCpuChart = renderQuickStatChart('quickCpuChart', quickCpuChart, getQuickStatColor('cpu', 'rgb(56, 189, 248)'), 'cpu');
    quickRamChart = renderQuickStatChart('quickRamChart', quickRamChart, getQuickStatColor('ram', 'rgb(192, 132, 252)'), 'ram');
    quickDiskChart = renderQuickStatChart('quickDiskChart', quickDiskChart, getQuickStatColor('disk', 'rgb(52, 211, 153)'), 'disk');
}

// Chart.js normally interpolates by array index. After a rolling snapshot,
// start each point at the previous coordinates of the same measurement.
const agentStreamPlugin = {
    id: 'agentStream',
    beforeDatasetsUpdate(chart, { mode }) {
        const previous = chart.__streamPositions;
        if (mode !== 'stream' || !previous) return;
        chart.data.datasets.forEach((dataset, index) => {
            const meta = chart.getDatasetMeta(index);
            const positions = previous[index];
            meta.data.forEach((point, i) => {
                const time = chart.__sampleTimes[i];
                if (time == null || dataset.data[i] == null) return;
                // Grow a new segment out of the last visible sample. Never
                // bridge a missing measurement or a break in the time axis.
                const old = positions.get(time) ?? positions.get(chart.__sampleTimes[i - 1]);
                point.x = old?.x ?? chart.chartArea.right;
                point.y = old?.y ?? meta.yScale.getPixelForValue(dataset.data[i]);
            });
        });
    }
};

function renderAgentChart(series, animate = true) {
    const canvas = document.getElementById('agentChart');
    if (!canvas) return;
    const labels = series.labels;
    const netRx = series.rx;
    const netTx = series.tx;
    if (!series.labels.length) {
        if (agentChart) {
            agentChart.__sampleTimes = [];
            agentChart.data.labels = [];
            agentChart.data.datasets.forEach(ds => { ds.data = []; });
            agentChart.update(animate && !document.documentElement.classList.contains('perf-mode') ? undefined : 'none');
        }
        return;
    }
    const ctx = canvas.getContext('2d');

    const isDark = document.documentElement.classList.contains('dark');
    const gridColor = isDark ? 'rgba(255, 255, 255, 0.06)' : 'rgba(15, 23, 42, 0.06)';
    const tickColor = isDark ? '#94a3b8' : '#64748b';
    const isMobile = window.innerWidth < 640;
    const maxTicks = isMobile ? 3 : 8;

    const optsBase = {
        responsive: true,
        maintainAspectRatio: false,
        interaction: {
            mode: 'index',
            intersect: false
        },
        scales: {
            ping: window.createPingScale(tickColor),
            x: {
                min: series.minIndex,
                max: series.maxIndex,
                grid: {
                    display: false
                },
                // Evenly spaced ticks that always include the last point, so the rotated
                // labels reach the right edge instead of leaving an empty corner.
                afterBuildTicks: (scale) => {
                    const ticks = scale.ticks;
                    if (!ticks || ticks.length <= maxTicks) return;
                    const last = ticks.length - 1;
                    const picked = [];
                    for (let i = 0; i < maxTicks; i++) {
                        picked.push(ticks[Math.round(i * last / (maxTicks - 1))]);
                    }
                    scale.ticks = picked;
                },
                ticks: {
                    color: tickColor,
                    autoSkip: false,
                    minRotation: 45,
                    maxRotation: 45,
                    padding: 4,
                    font: {
                        size: isMobile ? 10 : 11
                    }
                }
            },
            y: {
                position: 'right',
                grid: {
                    color: gridColor
                },
                ticks: {
                    color: tickColor,
                    callback: (v) => formatSpeed(v)
                },
                beginAtZero: true
            }
        },
        plugins: {
            legend: {
                labels: {
                    color: tickColor,
                    usePointStyle: true
                }
            },
            tooltip: {
                mode: 'index',
                intersect: false,
                callbacks: {
                    label: (c) => c.dataset.label + ': ' + (c.dataset.yAxisID === 'ping' ? c.raw + ' ms' : formatSpeed(c.raw))
                }
            }
        },
        elements: {
            line: {
                tension: 0.35
            },
            point: {
                radius: window.networkHistoryPointRadius,
                hitRadius: 20,
                hoverRadius: 4
            }
        }
    };
    if (agentChart) {
        const times = agentChart.__sampleTimes;
        const last = times?.at(-1);
        const advance = series.timestamps.at(-1) - last;
        const streaming = series.isLive && advance > 0 && series.timestamps.includes(last);
        const motion = !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        const applyAgentChartData = () => {
            agentChart.__sampleTimes = series.timestamps;
            agentChart.data.labels = labels;
            agentChart.data.datasets[0].data = netRx;
            agentChart.data.datasets[1].data = netTx;
            agentChart.data.datasets[2].data = series.ping;
            agentChart.__chartTimeWindow = { min: series.minIndex, max: series.maxIndex };
            Object.assign(agentChart.options.scales.x.ticks, optsBase.scales.x.ticks);
            agentChart.options.scales.y.grid.color = gridColor;
            agentChart.options.scales.y.ticks.color = tickColor;
            agentChart.options.scales.ping.ticks.color = tickColor;
            agentChart.options.scales.ping.title.color = tickColor;
            agentChart.options.plugins.legend.labels.color = tickColor;
        };

        if (window.updateChartWithLiveData) {
            const slide = streaming && motion && !document.documentElement.classList.contains('perf-mode');
            if (slide) {
                agentChart.__streamPositions = agentChart.data.datasets.map((_, index) => {
                    const positions = new Map();
                    agentChart.getDatasetMeta(index).data.forEach(({ x, y, skip }, i) => {
                        if (!skip && times[i] != null) positions.set(times[i], { x, y });
                    });
                    return positions;
                });
                agentChart.options.transitions.stream.animation.duration = Math.min(1900, advance * 950);
            }
            try {
                window.updateChartWithLiveData(agentChart, applyAgentChartData, 'agentChart',
                    motion && (animate || slide), slide ? 'stream' : undefined);
            } finally {
                delete agentChart.__streamPositions;
            }
        } else {
            applyAgentChartData();
            agentChart.update(animate && !document.documentElement.classList.contains('perf-mode') ? undefined : 'none');
            if (window.attachChartInteractions) window.attachChartInteractions(agentChart, 'agentChart');
        }
    } else {
        const opts = window.buildInteractiveChartOptions ? window.buildInteractiveChartOptions(optsBase) : optsBase;
        const rxGrad = getGradient(ctx, 'rgb(34, 211, 238)');
        const txGrad = getGradient(ctx, 'rgb(168, 85, 247)');
        const pingGrad = ctx.createLinearGradient(0, 0, 0, 260);
        pingGrad.addColorStop(0, 'rgba(244, 63, 94, 0.24)');
        pingGrad.addColorStop(1, 'rgba(244, 63, 94, 0.0)');
        const pingDataset = Object.assign(window.createPingDataset(series.ping), {
            borderColor: '#f43f5e',
            backgroundColor: pingGrad,
            pointBackgroundColor: '#ef4444',
            fill: true,
            tension: 0.35
        });

        agentChart = new window.Chart(ctx, {
            type: 'line',
            plugins: [agentStreamPlugin],
            data: {
                labels,
                datasets: [{
                    label: (typeof window.I18N !== 'undefined' && window.I18N.web_label_rx) ? window.I18N.web_label_rx : 'ВХ',
                    data: netRx, yAxisID: 'y',
                    borderColor: '#22d3ee',
                    borderWidth: 2,
                    backgroundColor: rxGrad,
                    tension: 0.38,
                    fill: true
                }, {
                    label: (typeof window.I18N !== 'undefined' && window.I18N.web_label_tx) ? window.I18N.web_label_tx : 'ИСХ',
                    data: netTx, yAxisID: 'y',
                    borderColor: '#a855f7',
                    borderWidth: 2,
                    backgroundColor: txGrad,
                    tension: 0.38,
                    fill: true
                }, pingDataset]
            },
            options: {
                ...opts,
                transitions: {
                    ...opts.transitions,
                    stream: { animation: { duration: 950, easing: 'linear' } }
                }
            }
        });
        agentChart.__sampleTimes = series.timestamps;
        agentChart.__chartTimeWindow = { min: series.minIndex, max: series.maxIndex };
        if (window.attachChartInteractions) window.attachChartInteractions(agentChart, 'agentChart');
    }
}

function formatSpeed(v) {
    const sKbps = (typeof window.I18N !== 'undefined' && window.I18N.unit_kbps) ? window.I18N.unit_kbps : 'Kbps';
    const sMbps = (typeof window.I18N !== 'undefined' && window.I18N.unit_mbps) ? window.I18N.unit_mbps : 'Mbps';
    const sGbps = (typeof window.I18N !== 'undefined' && window.I18N.unit_gbps) ? window.I18N.unit_gbps : 'Gbps';
    if (v === null || v === undefined) return '0 ' + sKbps;
    return v >= 1024 * 1024 ? (v / 1048576).toFixed(2) + ' ' + sGbps : (v >= 1024 ? (v / 1024).toFixed(2) + ' ' + sMbps : v.toFixed(2) + ' ' + sKbps);
}

function formatBytes(b) {
    const s = [
        (typeof window.I18N !== 'undefined' && window.I18N.unit_bytes) ? window.I18N.unit_bytes : 'B',
        (typeof window.I18N !== 'undefined' && window.I18N.unit_kb) ? window.I18N.unit_kb : 'KB',
        (typeof window.I18N !== 'undefined' && window.I18N.unit_mb) ? window.I18N.unit_mb : 'MB',
        (typeof window.I18N !== 'undefined' && window.I18N.unit_gb) ? window.I18N.unit_gb : 'GB',
        (typeof window.I18N !== 'undefined' && window.I18N.unit_tb) ? window.I18N.unit_tb : 'TB',
        (typeof window.I18N !== 'undefined' && window.I18N.unit_pb) ? window.I18N.unit_pb : 'PB'
    ];
    if (!+b) return '0 ' + s[0];
    const i = Math.floor(Math.log(b) / Math.log(1024));
    return `${parseFloat((b / Math.pow(1024, i)).toFixed(2))} ${s[i]}`;
}

function formatHz(mhz) {
    if (!mhz) return '';
    if (mhz >= 1000) return (mhz / 1000).toFixed(2) + ' GHz';
    return mhz.toFixed(0) + ' MHz';
}

function formatUptime(bt) {
    if (!bt) return "...";
    const now = Date.now() / 1000;
    const seconds = Math.floor(now - bt);
    const d = Math.floor(seconds / 86400);
    const h = Math.floor((seconds % 86400) / 3600);
    const m = Math.floor((seconds % 3600) / 60);
    const isEn = typeof document !== 'undefined' && document.documentElement?.lang === 'en';
    const unitD = (typeof window.I18N !== 'undefined' && window.I18N.web_time_d) ? window.I18N.web_time_d : (isEn ? 'd' : 'д');
    const unitH = (typeof window.I18N !== 'undefined' && window.I18N.web_time_h) ? window.I18N.web_time_h : (isEn ? 'h' : 'ч');
    const unitM = (typeof window.I18N !== 'undefined' && window.I18N.web_time_m) ? window.I18N.web_time_m : (isEn ? 'm' : 'м');
    if (d > 0) return `${d}${unitD} ${h}${unitH}`;
    if (h > 0) return `${h}${unitH} ${m}${unitM}`;
    return `${m}${unitM}`;
}

function formatDuration(seconds) {
    const isEn = typeof document !== 'undefined' && document.documentElement?.lang === 'en';
    const unitD = (typeof window.I18N !== 'undefined' && window.I18N.web_time_d) ? window.I18N.web_time_d : (isEn ? 'd' : 'д');
    const unitH = (typeof window.I18N !== 'undefined' && window.I18N.web_time_h) ? window.I18N.web_time_h : (isEn ? 'h' : 'ч');
    const unitM = (typeof window.I18N !== 'undefined' && window.I18N.web_time_m) ? window.I18N.web_time_m : (isEn ? 'm' : 'м');
    if (!seconds) return `0${unitM}`;
    const s = Math.floor(seconds);
    const d = Math.floor(s / 86400);
    const h = Math.floor((s % 86400) / 3600);
    const m = Math.floor((s % 3600) / 60);
    if (d > 0) return `${d}${unitD} ${h}${unitH}`;
    if (h > 0) return `${h}${unitH} ${m}${unitM}`;
    return `${m}${unitM}`;
}

function setLogLoading() {
    const container = document.getElementById('logsContainer');
    if (!container) return;
    container.classList.add('overflow-hidden');
    if (!container.classList.contains('relative')) container.classList.add('relative');

    const loadingText = (typeof window.I18N !== 'undefined' && window.I18N.web_log_connecting) ? window.I18N.web_log_connecting : "Connecting...";
    const existing = document.getElementById('log-loader');
    if (existing) existing.remove();

    const loader = document.createElement('div');
    loader.id = 'log-loader';
    loader.className = 'absolute inset-0 z-50 flex flex-col items-center justify-center transition-opacity duration-300 opacity-0';
    loader.setAttribute('role', 'status');

    loader.innerHTML = window.DOMPurify.sanitize(`
        <svg class="animate-spin h-10 w-10 mb-3" aria-hidden="true" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
            <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
            <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
        </svg>
        <span class="text-sm font-medium">${escapeHtml(loadingText)}</span>
    `);

    container.appendChild(loader);
    void loader.offsetWidth;
    loader.classList.remove('opacity-0');
}

function removeLogLoading() {
    const loader = document.getElementById('log-loader');
    if (!loader) return;

    loader.classList.add('opacity-0');
    setTimeout(() => {
        if (loader.parentElement) loader.remove();
    }, 300);
}

function updateLogEmptyState() {
    const container = document.getElementById('logsContainer');
    if (!container) return;
    const level = ['INFO', 'WARN', 'ERROR'].find(value => container.classList.contains('filter-' + value));
    const selector = level ? '.log-line[data-level="' + level + '"]' : '.log-line';
    const emptyState = document.getElementById('empty-logs-state');
    if (container.querySelector(selector)) {
        if (emptyState) emptyState.remove();
        return;
    }
    if (emptyState) return;

    const emptyTitle = (typeof window.I18N !== 'undefined' && window.I18N.web_logs_empty_title) ? window.I18N.web_logs_empty_title : "Logs are empty";
    const emptyDesc = (typeof window.I18N !== 'undefined' && window.I18N.web_logs_empty_desc) ? window.I18N.web_logs_empty_desc : "No new entries found";

    const emptyHtml = `
    <div id="empty-logs-state" class="flex flex-col items-center justify-center h-full min-h-[200px] text-gray-400 dark:text-gray-600 animate-fade-in-up select-none opacity-80">
        <div class="bg-gray-100 dark:bg-white/5 p-4 rounded-full mb-3">
            <svg xmlns="http://www.w3.org/2000/svg" class="h-8 w-8 text-gray-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M20 13V6a2 2 0 00-2-2H6a2 2 0 00-2 2v7m16 0v5a2 2 0 01-2 2H6a2 2 0 01-2-2v-5m16 0h-2.586a1 1 0 00-.707.293l-2.414 2.414a1 1 0 01-.707.293h-3.172a1 1 0 01-.707-.293l-2.414-2.414A1 1 0 006.586 13H4" />
            </svg>
        </div>
        <span class="text-sm font-bold text-gray-500 dark:text-gray-400">${escapeHtml(emptyTitle)}</span>
        <span class="text-[10px] uppercase tracking-wider opacity-60 mt-1">${escapeHtml(emptyDesc)}</span>
    </div>`;
    container.insertAdjacentHTML('beforeend', emptyHtml);
}

window.selectLogFilter = function (level) {
    const container = document.getElementById('logsContainer');
    const label = document.getElementById('logFilterSelectedText');
    const menu = document.getElementById('logFilterMenu');
    // Remove all existing filter classes
    container.classList.remove('filter-ALL', 'filter-INFO', 'filter-WARN', 'filter-ERROR');
    if (level !== 'ALL') {
        container.classList.add('filter-' + level);
    }
    if (label) label.textContent = level;
    if (menu) menu.classList.add('hidden');
    const loader = document.getElementById('log-loader');
    if (!loader || loader.classList.contains('opacity-0')) updateLogEmptyState();
};

const SERVICE_LOGS_KEY = 'dashboardServiceLogs';
const SELECTED_SERVICE_LOG_KEY = 'dashboardSelectedServiceLog';
let trackedServiceLogs = [];
let selectedServiceLog = null;
let activeLogSourceType = 'bot';
let serviceLogsRequestId = 0;

try {
    const savedServiceLogs = JSON.parse(localStorage.getItem(SERVICE_LOGS_KEY) || '[]');
    if (Array.isArray(savedServiceLogs)) {
        const services = savedServiceLogs.map(service => typeof service === 'string'
            ? { name: service, type: 'systemd' }
            : service
        ).filter(service =>
            service && typeof service.name === 'string' && ['systemd', 'docker'].includes(service.type)
        );
        trackedServiceLogs = services.filter((service, index) =>
            services.findIndex(item => item.name === service.name && item.type === service.type) === index
        );
    }
    const savedSelection = localStorage.getItem(SELECTED_SERVICE_LOG_KEY);
    selectedServiceLog = trackedServiceLogs.find(service =>
        savedSelection === `${service.type}:${service.name}` || savedSelection === service.name
    ) || trackedServiceLogs[0] || null;
} catch (error) {
    console.error('Failed to load tracked service logs', error);
}

function isSameService(a, b) {
    return Boolean(a && b) && a.name === b.name && a.type === b.type;
}

function persistTrackedServiceLogs() {
    localStorage.setItem(SERVICE_LOGS_KEY, JSON.stringify(trackedServiceLogs));
    localStorage.setItem(
        SELECTED_SERVICE_LOG_KEY,
        selectedServiceLog ? `${selectedServiceLog.type}:${selectedServiceLog.name}` : ''
    );
}

function selectServiceLog(service) {
    selectedServiceLog = service;
    persistTrackedServiceLogs();
    renderServiceLogsTab();
    window.switchLogType('service', service.name, service.type);
}

function buildServiceRow(service, { onSelect, onRemove = null, active = false } = {}) {
    const row = document.createElement('div');
    row.className = 'flex items-center gap-2 bg-gray-50 dark:bg-black/20 border rounded-xl transition-colors '
        + (active
            ? 'border-blue-400/60 dark:border-blue-400/40'
            : 'border-gray-200 dark:border-white/5 hover:bg-gray-100 dark:hover:bg-white/10');

    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'flex-1 min-w-0 text-left p-3 flex items-center gap-2';
    const dot = document.createElement('span');
    dot.className = 'shrink-0 w-2 h-2 rounded-full ' + (isRunningService(service) ? 'bg-emerald-500' : 'bg-gray-400');
    dot.title = service.status || '';
    const name = document.createElement('span');
    name.className = 'font-bold text-sm text-gray-900 dark:text-white truncate';
    name.textContent = service.name;
    const badge = document.createElement('span');
    badge.className = 'shrink-0 text-[10px] font-bold uppercase px-1.5 py-0.5 rounded-md '
        + (service.type === 'docker'
            ? 'bg-sky-100 text-sky-700 dark:bg-sky-500/20 dark:text-sky-300'
            : 'bg-gray-200 text-gray-600 dark:bg-white/10 dark:text-gray-300');
    badge.textContent = service.type;
    button.append(dot, name, badge);
    button.addEventListener('click', onSelect);
    row.appendChild(button);

    if (onRemove) {
        const remove = document.createElement('button');
        remove.type = 'button';
        remove.className = 'shrink-0 p-2 mr-1 rounded-lg text-gray-400 hover:text-red-500 hover:bg-red-50 dark:hover:bg-red-900/20 transition';
        remove.title = window.I18N.web_logs_close_service || 'Remove';
        remove.setAttribute('aria-label', remove.title);
        remove.innerHTML = '<svg class="h-4 w-4" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/></svg>';
        remove.addEventListener('click', event => {
            event.stopPropagation();
            onRemove();
        });
        row.appendChild(remove);
    }
    return row;
}

function renderServiceLogsTrackedList() {
    const list = document.getElementById('serviceLogsTrackedList');
    if (!list) return;
    list.replaceChildren();
    if (!trackedServiceLogs.length) {
        const empty = document.createElement('div');
        empty.className = 'text-xs text-gray-500 dark:text-gray-400 px-1';
        empty.textContent = window.I18N.web_logs_no_tracked || 'No services selected yet';
        list.appendChild(empty);
        return;
    }
    trackedServiceLogs.forEach(service => {
        list.appendChild(buildServiceRow(service, {
            active: isSameService(service, selectedServiceLog) && activeLogSourceType === 'service',
            onSelect: () => {
                selectServiceLog(service);
                window.closeServiceLogsModal();
            },
            onRemove: () => removeTrackedServiceLog(service)
        }));
    });
}

let lastAvailableServices = [];

function isRunningService(service) {
    return service.status === 'running' || service.status === 'active';
}

// Russian ЙЦУКЕН → US QWERTY, same physical keys. Lets "тпштч" match "nginx".
const RU_TO_EN_LAYOUT = {
    'й': 'q', 'ц': 'w', 'у': 'e', 'к': 'r', 'е': 't', 'н': 'y', 'г': 'u', 'ш': 'i', 'щ': 'o', 'з': 'p', 'х': '[', 'ъ': ']',
    'ф': 'a', 'ы': 's', 'в': 'd', 'а': 'f', 'п': 'g', 'р': 'h', 'о': 'j', 'л': 'k', 'д': 'l', 'ж': ';', 'э': '\'',
    'я': 'z', 'ч': 'x', 'с': 'c', 'м': 'v', 'и': 'b', 'т': 'n', 'ь': 'm', 'б': ',', 'ю': '.', 'ё': '`',
};
const EN_TO_RU_LAYOUT = Object.fromEntries(Object.entries(RU_TO_EN_LAYOUT).map(([ru, en]) => [en, ru]));

function switchKeyboardLayout(text) {
    return text.split('').map(ch => RU_TO_EN_LAYOUT[ch] || EN_TO_RU_LAYOUT[ch] || ch).join('');
}

function damerauLevenshtein(a, b) {
    const rows = a.length + 1;
    const cols = b.length + 1;
    const d = Array.from({ length: rows }, (_, i) => {
        const row = new Array(cols).fill(0);
        row[0] = i;
        return row;
    });
    for (let j = 0; j < cols; j++) d[0][j] = j;
    for (let i = 1; i < rows; i++) {
        for (let j = 1; j < cols; j++) {
            const cost = a[i - 1] === b[j - 1] ? 0 : 1;
            d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost);
            if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) {
                d[i][j] = Math.min(d[i][j], d[i - 2][j - 2] + 1);
            }
        }
    }
    return d[a.length][b.length];
}

// Best fuzzy score of `query` against `name`: substring or layout-switched substring wins outright,
// otherwise the edit distance between the query and the closest same-length window of the name.
function fuzzyServiceScore(query, name) {
    const lowerName = name.toLowerCase();
    const switched = switchKeyboardLayout(query);
    if (lowerName.includes(switched)) return 0;

    const tolerance = query.length <= 4 ? 1 : 2;
    let best = Infinity;
    for (const probe of [query, switched]) {
        if (probe.length > lowerName.length + tolerance) continue;
        const windowLength = Math.min(lowerName.length, probe.length);
        for (let start = 0; start + windowLength <= lowerName.length; start++) {
            best = Math.min(best, damerauLevenshtein(probe, lowerName.slice(start, start + windowLength)));
            if (best === 0) return 0;
        }
        best = Math.min(best, damerauLevenshtein(probe, lowerName));
    }
    return best <= tolerance ? best : Infinity;
}

function renderServiceLogsAvailableList({ availableServices = null, loading = false, error = false } = {}) {
    const list = document.getElementById('serviceLogsAvailableList');
    if (!list) return;
    list.replaceChildren();

    if (loading || error) {
        const state = document.createElement('div');
        state.className = loading ? 'service-logs-loading' : 'px-1 text-xs text-red-500';
        if (loading) {
            const spinner = document.createElement('span');
            spinner.className = 'service-logs-spinner';
            spinner.setAttribute('aria-hidden', 'true');
            state.appendChild(spinner);
        }
        const message = document.createElement('span');
        message.textContent = loading
            ? (window.I18N.web_logs_loading_services || 'Loading services…')
            : (window.I18N.web_logs_services_error || 'Unable to load services');
        state.appendChild(message);
        list.appendChild(state);
        return;
    }

    if (availableServices) lastAvailableServices = availableServices;
    const query = (document.getElementById('serviceLogsSearch')?.value || '').trim().toLowerCase();

    const pool = lastAvailableServices.filter(service =>
        ['systemd', 'docker'].includes(service.type)
        && !trackedServiceLogs.some(tracked => isSameService(tracked, service))
    );
    const byRunningThenName = (a, b) => {
        if (isRunningService(a) !== isRunningService(b)) return isRunningService(a) ? -1 : 1;
        return a.name.localeCompare(b.name);
    };

    // Default view shows only running units; a search query widens it to everything.
    let candidates = pool.filter(service => (query ? service.name.toLowerCase().includes(query) : isRunningService(service)));
    candidates.sort(byRunningThenName);

    let isSuggestion = false;
    if (!candidates.length && query.length >= 2) {
        candidates = pool
            .map(service => ({ service, score: fuzzyServiceScore(query, service.name) }))
            .filter(item => item.score !== Infinity)
            .sort((a, b) => a.score - b.score || byRunningThenName(a.service, b.service))
            .slice(0, 8)
            .map(item => item.service);
        isSuggestion = candidates.length > 0;
    }

    if (!candidates.length) {
        const empty = document.createElement('div');
        empty.className = 'px-1 text-xs text-gray-500 dark:text-gray-400';
        empty.textContent = query
            ? (window.I18N.web_logs_search_empty || 'Nothing found')
            : (window.I18N.web_logs_no_running || 'No running services. Use search to find stopped ones.');
        list.appendChild(empty);
        return;
    }
    if (isSuggestion) {
        const hint = document.createElement('div');
        hint.className = 'px-1 text-xs text-gray-500 dark:text-gray-400';
        hint.textContent = window.I18N.web_logs_did_you_mean || 'Did you mean:';
        list.appendChild(hint);
    }
    candidates.forEach(service => {
        list.appendChild(buildServiceRow(service, {
            onSelect: () => {
                trackedServiceLogs.push({ name: service.name, type: service.type });
                selectServiceLog(trackedServiceLogs[trackedServiceLogs.length - 1]);
                window.closeServiceLogsModal();
            }
        }));
    });
}

window.filterServiceLogsAvailable = function () {
    if (!lastAvailableServices.length) return;
    renderServiceLogsAvailableList();
};

function renderServiceLogsTab() {
    const tab = document.getElementById('btnLogService');
    const label = document.getElementById('serviceLogsSelectedName');
    const chevron = document.getElementById('serviceLogsChevron');
    const closeIcon = document.getElementById('serviceLogsCloseIcon');
    const actionButton = document.getElementById('serviceLogsActionBtn');
    const serviceTab = document.getElementById('serviceLogsTab');
    if (!tab || !label || !serviceTab || !actionButton) return;

    const isAvailable = selectedServiceLog && trackedServiceLogs.some(service => isSameService(service, selectedServiceLog));
    serviceTab.classList.toggle('is-active', Boolean(isAvailable && activeLogSourceType === 'service'));
    label.textContent = isAvailable ? selectedServiceLog.name : '';

    const hasMultiple = trackedServiceLogs.length > 1;
    chevron?.classList.toggle('hidden', !hasMultiple);
    closeIcon?.classList.toggle('hidden', hasMultiple);
    actionButton.setAttribute(
        'aria-label',
        hasMultiple
            ? (window.I18N.web_logs_select_service || 'Select service')
            : (window.I18N.web_logs_close_service || 'Close service logs')
    );
    actionButton.title = actionButton.getAttribute('aria-label');
}

function removeTrackedServiceLog(removedService) {
    const wasViewingService = activeLogSourceType === 'service';
    trackedServiceLogs = trackedServiceLogs.filter(service => !isSameService(service, removedService));

    if (isSameService(selectedServiceLog, removedService)) {
        selectedServiceLog = trackedServiceLogs[0] || null;
        persistTrackedServiceLogs();
        if (wasViewingService) {
            if (selectedServiceLog) {
                window.switchLogType('service', selectedServiceLog.name, selectedServiceLog.type);
            } else {
                window.switchLogType('bot');
            }
        }
    } else {
        persistTrackedServiceLogs();
    }

    renderServiceLogsTab();
    const modal = document.getElementById('serviceLogsModal');
    if (modal && !modal.classList.contains('hidden')) {
        renderServiceLogsTrackedList();
        // Re-render available list so the removed service becomes addable again.
        loadAvailableServicesIntoModal();
    }
    const dropdown = document.getElementById('serviceLogsDropdown');
    if (dropdown && !dropdown.classList.contains('hidden')) {
        if (trackedServiceLogs.length > 1) {
            renderServiceLogsDropdown();
        } else {
            closeServiceLogsDropdown();
        }
    }
}

function renderServiceLogsDropdown() {
    const dropdown = document.getElementById('serviceLogsDropdown');
    if (!dropdown) return;
    dropdown.replaceChildren();
    trackedServiceLogs.forEach((service, index) => {
        const isActive = isSameService(service, selectedServiceLog) && activeLogSourceType === 'service';
        const row = document.createElement('div');
        row.className = 'flex items-center'
            + (index ? ' border-t border-gray-50 dark:border-white/5' : '');

        const pick = document.createElement('button');
        pick.type = 'button';
        pick.className = 'flex-1 min-w-0 text-left px-3 py-2 text-xs font-bold flex items-center gap-2 transition-colors '
            + (isActive
                ? 'text-gray-900 dark:text-white bg-gray-50 dark:bg-white/5'
                : 'text-gray-600 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-white/5');
        const dot = document.createElement('span');
        dot.className = 'w-2 h-2 rounded-full shrink-0 ' + (isActive ? 'bg-blue-500' : 'bg-gray-300 dark:bg-gray-600');
        const name = document.createElement('span');
        name.className = 'truncate';
        name.textContent = service.name;
        pick.append(dot, name);
        pick.addEventListener('click', () => {
            selectServiceLog(service);
            closeServiceLogsDropdown();
        });

        const remove = document.createElement('button');
        remove.type = 'button';
        remove.className = 'shrink-0 p-2 text-gray-400 hover:text-red-500 transition-colors';
        remove.title = window.I18N.web_logs_close_service || 'Remove';
        remove.setAttribute('aria-label', remove.title);
        remove.innerHTML = '<svg class="h-3 w-3" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/></svg>';
        remove.addEventListener('click', event => {
            event.stopPropagation();
            removeTrackedServiceLog(service);
        });

        row.append(pick, remove);
        dropdown.appendChild(row);
    });
}

function openServiceLogsDropdown() {
    const dropdown = document.getElementById('serviceLogsDropdown');
    const tab = document.getElementById('serviceLogsTab');
    if (!dropdown || !tab) return;
    renderServiceLogsDropdown();
    tab.classList.add('has-dropdown');
    dropdown.classList.remove('hidden');
}

function closeServiceLogsDropdown() {
    const dropdown = document.getElementById('serviceLogsDropdown');
    const tab = document.getElementById('serviceLogsTab');
    if (dropdown) dropdown.classList.add('hidden');
    if (tab) tab.classList.remove('has-dropdown');
}

window.handleServiceLogAction = function (event) {
    event.stopPropagation();
    if (!selectedServiceLog) return;
    if (trackedServiceLogs.length < 2) {
        removeTrackedServiceLog(selectedServiceLog);
        return;
    }
    const dropdown = document.getElementById('serviceLogsDropdown');
    if (dropdown && !dropdown.classList.contains('hidden')) {
        closeServiceLogsDropdown();
    } else {
        openServiceLogsDropdown();
    }
};

const AVAILABLE_SERVICES_CACHE_KEY = 'dashboardAvailableServices';
const AVAILABLE_SERVICES_CACHE_TTL = 5 * 60 * 1000;

function readAvailableServicesCache() {
    try {
        const raw = sessionStorage.getItem(AVAILABLE_SERVICES_CACHE_KEY);
        if (!raw) return null;
        const parsed = JSON.parse(raw);
        if (!parsed || !Array.isArray(parsed.services) || typeof parsed.savedAt !== 'number') return null;
        return parsed;
    } catch {
        return null;
    }
}

function writeAvailableServicesCache(services) {
    try {
        sessionStorage.setItem(AVAILABLE_SERVICES_CACHE_KEY, JSON.stringify({ savedAt: Date.now(), services }));
    } catch {
        // Quota or privacy mode — cache is a nicety, not a requirement.
    }
}

async function loadAvailableServicesIntoModal() {
    const requestId = ++serviceLogsRequestId;
    const cached = readAvailableServicesCache();
    const cacheFresh = cached && Date.now() - cached.savedAt < AVAILABLE_SERVICES_CACHE_TTL;

    // Show the cached list immediately; refresh in the background unless it is still fresh.
    if (cached) {
        renderServiceLogsAvailableList({ availableServices: cached.services });
        if (cacheFresh) return;
    } else {
        renderServiceLogsAvailableList({ loading: true });
    }

    try {
        const services = await window.sseRequest('/api/services/available?search=1', 'available_services');
        const list = Array.isArray(services) ? services : [];
        writeAvailableServicesCache(list);
        if (requestId !== serviceLogsRequestId) return;
        renderServiceLogsAvailableList({ availableServices: list });
    } catch (error) {
        if (requestId !== serviceLogsRequestId) return;
        console.error('Failed to load services for log tracking', error);
        if (!cached) renderServiceLogsAvailableList({ error: true });
    }
}

window.openServiceLogsModal = function (event) {
    if (event) event.stopPropagation();
    const modal = document.getElementById('serviceLogsModal');
    if (!modal) return;
    const search = document.getElementById('serviceLogsSearch');
    if (search) search.value = '';
    renderServiceLogsTrackedList();
    if (typeof window.animateModalOpen === 'function') {
        window.animateModalOpen(modal);
    } else {
        modal.classList.remove('hidden');
        modal.classList.add('flex');
    }
    loadAvailableServicesIntoModal();
};

window.closeServiceLogsModal = function () {
    const modal = document.getElementById('serviceLogsModal');
    if (!modal) return;
    serviceLogsRequestId += 1;
    if (typeof window.animateModalClose === 'function') {
        window.animateModalClose(modal);
    } else {
        modal.classList.add('hidden');
        modal.classList.remove('flex');
    }
};

// Close log filter dropdown when clicking outside
document.addEventListener('click', function (e) {
    const wrapper = document.getElementById('logFilterDropdownWrapper');
    const menu = document.getElementById('logFilterMenu');
    if (wrapper && menu && !wrapper.contains(e.target)) {
        menu.classList.add('hidden');
    }
    const serviceTab = document.getElementById('serviceLogsTab');
    if (serviceTab && !serviceTab.contains(e.target)) {
        closeServiceLogsDropdown();
    }
});

function generateDummyLogs() {
    const lines = [
        "INFO:system:Starting background service monitoring...",
        "DEBUG:core.utils:Connection established with remote node",
        "INFO:modules.traffic:Traffic metrics updated successfully",
        "WARNING:network:Latency spike detected (150ms)",
        "INFO:auth:User session verified securely",
        "DEBUG:database:Query executed in 0.02s",
        "INFO:system:System resources check passed",
        "INFO:bot:Webhook set successfully",
        "DEBUG:asyncio:Event loop running...",
        "INFO:server:Web server listening on port 8080"
    ];
    let dummyHtml = '';
    const getRandomVal = () => {
        if (typeof window !== 'undefined' && window.crypto && window.crypto.getRandomValues) {
            const arr = new Uint32Array(1);
            window.crypto.getRandomValues(arr);
            return arr[0] / 4294967296;
        }
        return Math.random();
    };
    for (let i = 0; i < 30; i++) {
        const line = lines[Math.floor(getRandomVal() * lines.length)];
        dummyHtml += `<div class="text-gray-400 dark:text-gray-600 select-none filter blur-[3px] opacity-50">${line}</div>`;
    }
    return dummyHtml;
}

window.switchLogType = function (
    type,
    serviceName = selectedServiceLog?.name,
    serviceType = selectedServiceLog?.type
) {
    if (!document.getElementById('logsContainer')) return;
    const key = JSON.stringify([type, type === 'service' ? serviceName : null, type === 'service' ? serviceType : null]);
    if (pendingLogKey === key) return;
    clearTimeout(logSwitchTimer);
    logSwitchTimer = null;
    pendingLogKey = null;
    if (activeLogKey === key && logSSESource && logSSESource.readyState !== 2) return;
    pendingLogKey = key;
    logSwitchTimer = setTimeout(() => {
        logSwitchTimer = null;
        pendingLogKey = null;
        if (!document.getElementById('logsContainer')) return;
        startLogStream(type, serviceName, serviceType, key);
    }, 150);
};

function startLogStream(type, serviceName, serviceType, key) {
    if (type === 'service' && !trackedServiceLogs.some(service =>
        service.name === serviceName && service.type === serviceType
    )) return;
    activeLogSourceType = type;
    closeServiceLogsDropdown();
    renderServiceLogsTab();
    // Reset log level filter to ALL
    window.selectLogFilter('ALL');
    ['btnLogBot', 'btnLogSys', 'btnLogService'].forEach(id => {
        const el = document.getElementById(id);
        if (!el) return;
        const isActive = (id === 'btnLogBot' && type === 'bot')
            || (id === 'btnLogSys' && type === 'sys')
            || (id === 'btnLogService' && type === 'service');
        el.classList.toggle('bg-white', isActive);
        el.classList.toggle('dark:bg-gray-700', isActive);
        el.classList.toggle('text-gray-900', isActive);
        el.classList.toggle('text-gray-500', !isActive);
    });
    if (logSSESource) {
        logSSESource.close();
        logSSESource = null;
    }

    const container = document.getElementById('logsContainer');
    const overlay = document.getElementById('logsOverlay');
    if (typeof window.USER_ROLE !== 'undefined' && window.USER_ROLE !== 'admins') {
        if (overlay) overlay.classList.remove('hidden');
        if (!container.innerHTML.includes('blur')) {
            container.innerHTML = window.DOMPurify.sanitize(generateDummyLogs());
            container.scrollTop = 0;
        }
        return;
    }
    container.style.minHeight = container.offsetHeight + 'px';
    container.innerHTML = window.DOMPurify.sanitize('');

    const oldEmpty = document.getElementById('empty-logs-state');
    if (oldEmpty) oldEmpty.remove();

    setLogLoading();
    const serviceQuery = type === 'service'
        ? `&service=${encodeURIComponent(serviceName)}&service_type=${encodeURIComponent(serviceType)}`
        : '';
    logSSESource = new EventSource(`/api/events/logs?type=${encodeURIComponent(type)}${serviceQuery}`);
    activeLogKey = key;
    const source = logSSESource;

    logSSESource.addEventListener('logs', (e) => {
        if (logSSESource !== source || document.getElementById('logsContainer') !== container) return;
        if (overlay) overlay.classList.add('hidden');

        try {
            const data = JSON.parse(e.data);
            const logs = (data.logs || []).filter(line => typeof line === 'string' && line.trim().length > 0);
            const container = document.getElementById('logsContainer');

            const html = logs.map(line => {
                let cls = "text-gray-500";
                let level = "ALL";
                if (line.includes("INFO")) { cls = "text-blue-400"; level = "INFO"; }
                else if (line.includes("WARNING")) { cls = "text-yellow-400"; level = "WARN"; }
                else if (line.includes("ERROR") || line.includes("CRITICAL")) { cls = "text-red-500 font-bold"; level = "ERROR"; }
                return `<div data-level="${level}" class="log-line ${cls} font-mono text-xs break-all py-[1px]">${escapeHtml(line)}</div>`;
            }).join('');

            const loader = document.getElementById('log-loader');
            const isInitialLoad = loader && !loader.classList.contains('opacity-0');
            const isAtBottom = (container.scrollHeight - container.scrollTop) <= (container.clientHeight + 5);

            container.insertAdjacentHTML('beforeend', html);

            if (container.children.length > 1000) {
                while (container.children.length > 1000) {
                    const first = container.firstChild;
                    if (first && first.id !== 'log-loader' && first.id !== 'empty-logs-state') {
                        first.remove();
                    } else {
                        if (container.children[1]) container.children[1].remove();
                        else break;
                    }
                }
            }

            updateLogEmptyState();
            container.classList.remove('overflow-hidden');
            container.style.minHeight = '';
            if (isInitialLoad) {
                container.scrollTo({
                    top: container.scrollHeight,
                    behavior: 'auto'
                });
            } else if (isAtBottom) {
                container.scrollTo({
                    top: container.scrollHeight,
                    behavior: 'smooth'
                });
            }

            if (loader) {
                removeLogLoading();
            }

        } catch (err) {
            console.error("Logs parse error", err);
            container.classList.remove('overflow-hidden');
            container.style.minHeight = '';
            removeLogLoading();
        }
    });

    logSSESource.onerror = () => {
        if (logSSESource !== source) return;
        if (overlay) overlay.classList.add('hidden');
    };
};

function setModalLoading() {
    const modal = document.getElementById('nodeModal');
    if (!modal) return;

    const fields = ['modalNodeName', 'modalNodeIp', 'modalNodeId', 'modalNodeUptime', 'modalNodeRam', 'modalNodeDisk', 'modalNodeTraffic', 'dashboardAvailabilityCurrentUptime', 'dashboardAvailabilityLastOutage', 'dashboardAvailabilityLastReboot', 'dashboardAvailabilityTotalUptime', 'dashboardAvailabilityTotalDowntime', 'dashboardAvailabilityInternetDowntime', 'dashboardAvailabilityPhysicalDowntime', 'dashboardAvailabilityNote'];
    fields.forEach(id => {
        const el = document.getElementById(id);
        if (el) el.innerText = '...';
    });
    window.renderNodeModalTitle(document.getElementById('modalNodeName'), '...');
    const lastSeen = document.getElementById('modalNodeLastSeen');
    if (lastSeen) {
        lastSeen.innerText = '...';
        lastSeen.className = 'text-gray-400 text-xs';
    }
    const card = modal.firstElementChild;
    if (!card) return;
    if (!card.classList.contains('relative')) card.classList.add('relative');
    const existing = document.getElementById('node-modal-loader');
    if (existing) existing.remove();

    const loadingText = (typeof window.I18N !== 'undefined' && window.I18N.web_node_modal_loading) ? window.I18N.web_node_modal_loading : "Loading node data...";

    const loader = document.createElement('div');
    loader.id = 'node-modal-loader';
    loader.className = 'absolute inset-0 z-50 flex flex-col items-center justify-center bg-white/60 dark:bg-gray-900/60 backdrop-blur-md rounded-2xl transition-opacity duration-300 opacity-0';
    loader.innerHTML = window.DOMPurify.sanitize(`
        <svg class="animate-spin h-10 w-10 text-blue-600 dark:text-blue-400 mb-3" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
            <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
            <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
        </svg>
        <span class="text-sm font-medium text-gray-600 dark:text-gray-300 animate-pulse">${escapeHtml(loadingText)}</span>
    `);

    card.appendChild(loader);
    void loader.offsetWidth;
    loader.classList.remove('opacity-0');
}

function initDashboardUptimeTooltip() {
    const trigger = document.getElementById('dashboardModalUptimeTrigger');
    const popover = document.getElementById('dashboardAvailabilityPopover');
    if (!trigger || !popover || trigger.dataset.tooltipInit) return;
    trigger.dataset.tooltipInit = '1';

    let leaveTimeout = null;

    function isVisible() {
        return !popover.classList.contains('hidden');
    }

    function positionAndShow() {
        const rect = trigger.getBoundingClientRect();
        const popW = 288;
        const vpW = window.innerWidth;
        const vpH = window.innerHeight;

        popover.classList.remove('hidden');
        popover.style.opacity = '0';

        let left = rect.left;
        if (left + popW > vpW - 16) left = vpW - popW - 16;
        if (left < 8) left = 8;

        const spaceBelow = vpH - rect.bottom - 8;
        const spaceAbove = rect.top - 8;
        let top;
        if (spaceBelow >= 260 || spaceBelow >= spaceAbove) {
            top = rect.bottom + 8;
        } else {
            top = rect.top - 260;
        }
        popover.style.top = top + 'px';
        popover.style.left = left + 'px';

        trigger.setAttribute('aria-expanded', 'true');
        requestAnimationFrame(() => { popover.style.opacity = '1'; });
    }

    function hidePopover() {
        popover.style.opacity = '0';
        trigger.setAttribute('aria-expanded', 'false');
        setTimeout(() => {
            if (popover.style.opacity === '0') popover.classList.add('hidden');
        }, 150);
    }

    trigger.addEventListener('mouseenter', () => { clearTimeout(leaveTimeout); positionAndShow(); });
    trigger.addEventListener('mouseleave', () => { leaveTimeout = setTimeout(hidePopover, 100); });
    popover.addEventListener('mouseenter', () => { clearTimeout(leaveTimeout); });
    popover.addEventListener('mouseleave', () => { leaveTimeout = setTimeout(hidePopover, 100); });

    trigger.addEventListener('click', (e) => {
        if (isVisible()) hidePopover(); else positionAndShow();
        e.stopPropagation();
    });
    trigger.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); if (isVisible()) hidePopover(); else positionAndShow(); }
        if (e.key === 'Escape') hidePopover();
    });
    document.addEventListener('click', (e) => {
        if (!trigger.contains(e.target) && !popover.contains(e.target)) { if (isVisible()) hidePopover(); }
    });
    window.addEventListener('resize', () => { if (isVisible()) positionAndShow(); });

    window.hideDashboardAvailabilityPopover = hidePopover;
}

function getDashboardAvailabilityNote(availability) {
    if (!availability || !availability.has_ongoing_outage) return '';
    if (availability.ongoing_outage_kind === 'physical') {
        return `${window.I18N?.web_nodes_monitor_outage_rebooting || 'Current outage is caused by a reboot'}: ${availability.current_downtime}`;
    }
    return `${window.I18N?.web_nodes_monitor_outage_pending || 'The reason will be determined after the node reconnects'}: ${availability.current_downtime}`;
}

function removeModalLoading() {
    const loader = document.getElementById('node-modal-loader');
    if (!loader) return;

    loader.classList.add('opacity-0');
    setTimeout(() => {
        if (loader.parentElement) loader.remove();
    }, 300);
}

async function openNodeDetails(nodeId, color) {
    lastNodeDetailsData = null;
    const modal = document.getElementById('nodeModal');
    if (modal) {
        setModalLoading();
        window.animateModalOpen(modal);
        window.currentNodeId = nodeId;
        window.cancelNodeRename();
    }

    if (chartRes) chartRes.destroy();
    if (chartNet) chartNet.destroy();
    chartRes = null;
    chartNet = null;
    if (nodeSSESource) {
        nodeSSESource.close();
        nodeSSESource = null;
    }
    startNodeChartRanges();
    nodeSSESource = new EventSource(`/api/events/node?node_id=${encodeURIComponent(nodeId)}`);

    nodeSSESource.addEventListener('node_details', (e) => {
        try {
            const data = JSON.parse(e.data);
            updateNodeDetailsUI(data);
        } catch (err) {
            console.error("Node details parse error", err);
        }
    });

    nodeSSESource.addEventListener('error', (e) => {
        try {
            if (e.data) {
                const errData = JSON.parse(e.data);
                if (errData.error) {
                    console.warn("Node SSE Error:", errData.error);
                }
            }
        } catch (ex) { }
    });
}

function updateNodeDetailsUI(data) {
    if (data.error) return;
    removeModalLoading();
    const inputContainer = document.getElementById('nodeNameInputContainer');
    if (inputContainer && inputContainer.classList.contains('hidden')) {
        window.renderNodeModalTitle(document.getElementById('modalNodeName'), window.decryptData(data.name));

        const nameContainer = document.getElementById('nodeNameContainer');
        if (nameContainer) {
            let badgeEl = document.getElementById('nodeBillingBadge');
            if (!badgeEl) {
                badgeEl = document.createElement('div');
                badgeEl.id = 'nodeBillingBadge';
                nameContainer.appendChild(badgeEl);
            }
            const isSet = data.billing_amount !== null && data.billing_amount !== undefined;
            if (isSet || data.next_payment_date) {
                const daysLeft = window.calculateDaysLeft ? window.calculateDaysLeft(data.next_payment_date) : null;
                const billingIconColor = daysLeft === null ? 'text-gray-400' : daysLeft < 0 ? 'text-red-500 dark:text-red-400' : daysLeft <= 6 ? 'text-yellow-500 dark:text-yellow-400' : 'text-green-500 dark:text-green-400';
                badgeEl.innerHTML = window.DOMPurify.sanitize(`
                    <button class="flex items-center justify-center h-6 px-1.5 sm:px-2 rounded-lg hover:bg-black/5 dark:hover:bg-white/10 transition text-gray-600 dark:text-gray-400 font-medium text-[10px] sm:text-xs gap-1 whitespace-nowrap group ml-2">
                        <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4 ${billingIconColor} transition-colors" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 10h18M7 15h1m4 0h1m-7 4h12a3 3 0 003-3V8a3 3 0 00-3-3H6a3 3 0 00-3 3v8a3 3 0 003 3z" />
                        </svg>
                        ${window.getBillingBadgeHtml ? window.getBillingBadgeHtml(daysLeft) : ''}
                    </button>
                `);
                const badgeBtn = badgeEl.querySelector('button');
                if (badgeBtn) {
                    badgeBtn.onclick = () => {
                        window.showBillingModal(
                            window.decryptData(data.name),
                            data.billing_amount !== null && data.billing_amount !== undefined ? data.billing_amount : null,
                            data.currency || '$',
                            data.next_payment_date || null,
                            daysLeft
                        );
                    };
                }
                badgeEl.style.display = 'block';
            } else {
                badgeEl.style.display = 'none';
            }
        }
    }

    window.updateIpBadge(document.getElementById('modalNodeIpContainer'), window.nodeIpBadgeState(data));

    const nodeIdEl = document.getElementById('modalNodeId');
    if (nodeIdEl) {
        nodeIdEl.textContent = String(data.id ?? '-');
    }

    const stats = data.stats || {};
    const availability = data.availability || {};

    document.getElementById('modalNodeUptime').innerText = availability.current_uptime || (stats.uptime ? formatUptime((Date.now() / 1000) - stats.uptime) : '-');

    if (stats.ram_total) {
        const ramUsed = stats.ram_used || 0;
        document.getElementById('modalNodeRam').innerText = `${formatBytes(ramUsed)} / ${formatBytes(stats.ram_total)}`;
    } else {
        document.getElementById('modalNodeRam').innerText = "-";
    }

    if (stats.disk_total) {
        const diskUsed = stats.disk_total - (stats.disk_free || 0);
        document.getElementById('modalNodeDisk').innerText = `${formatBytes(diskUsed)} / ${formatBytes(stats.disk_total)}`;
    } else {
        document.getElementById('modalNodeDisk').innerText = "-";
    }

    lastNodeDetailsData = data;
    renderNodeModalTraffic(data);

    document.getElementById('dashboardAvailabilityLabelCurrentUptime').innerText = window.I18N?.web_nodes_monitor_current_uptime || 'Current uptime';
    document.getElementById('dashboardAvailabilityLabelLastOutage').innerText = window.I18N?.web_nodes_monitor_last_outage || 'Last outage';
    document.getElementById('dashboardAvailabilityLabelLastReboot').innerText = window.I18N?.web_nodes_monitor_last_reboot || 'Last reboot';
    document.getElementById('dashboardAvailabilityLabelTotalUptime').innerText = window.I18N?.web_nodes_monitor_total_uptime || 'Total uptime';
    document.getElementById('dashboardAvailabilityLabelTotalDowntime').innerText = window.I18N?.web_nodes_monitor_total_downtime || 'Total downtime';
    document.getElementById('dashboardAvailabilityLabelInternetDowntime').innerText = window.I18N?.web_nodes_monitor_internet_downtime || 'Internet downtime';
    document.getElementById('dashboardAvailabilityLabelPhysicalDowntime').innerText = window.I18N?.web_nodes_monitor_physical_downtime || 'Physical downtime';

    document.getElementById('dashboardAvailabilityCurrentUptime').innerText = availability.current_uptime || '-';
    document.getElementById('dashboardAvailabilityLastOutage').innerText = availability.last_downtime || '-';
    document.getElementById('dashboardAvailabilityLastReboot').innerText = availability.last_reboot || '-';
    document.getElementById('dashboardAvailabilityTotalUptime').innerText = availability.total_uptime || '-';
    document.getElementById('dashboardAvailabilityTotalDowntime').innerText = availability.total_downtime || '-';
    document.getElementById('dashboardAvailabilityInternetDowntime').innerText = availability.internet_downtime || '-';
    document.getElementById('dashboardAvailabilityPhysicalDowntime').innerText = availability.physical_downtime || '-';
    document.getElementById('dashboardAvailabilityNote').innerText = getDashboardAvailabilityNote(availability);

    // Handle reset button visibility based on whether we are at system defaults
    const isDefault = (availability.total_downtime_secs || 0) === 0;
    const resetBtn = document.getElementById('dashboardAvailabilityResetBtn');
    if (resetBtn) {
        if (!isDefault) resetBtn.classList.remove('hidden');
        else resetBtn.classList.add('hidden');
    }

    const lastSeen = data.last_seen || 0;
    const now = Math.floor(Date.now() / 1000);
    const diff = now - lastSeen;
    const lsEl = document.getElementById('modalNodeLastSeen');

    const statusOnline = (typeof window.I18N !== 'undefined' && window.I18N.web_node_status_online) ? window.I18N.web_node_status_online : "Online";
    const statusLastSeen = (typeof window.I18N !== 'undefined' && window.I18N.web_node_last_seen) ? window.I18N.web_node_last_seen : "Last seen: ";

    if (lsEl) {
        lsEl.innerText = diff < 60 ? statusOnline : `${statusLastSeen}${new Date(lastSeen * 1000).toLocaleString()}`;
        lsEl.className = diff < 60 ? "text-green-500 font-bold text-xs" : "text-red-500 font-bold text-xs";
    }
}

let lastNodeDetailsData = null;

function renderNodeModalTraffic(data) {
    data = data || lastNodeDetailsData;
    if (!data?.stats) return;
    const stats = data.stats;
    const name = nodeNetRangeCtl?.getInterface() || '';

    let rx = stats.net_rx;
    let tx = stats.net_tx;

    if (name) {
        const counters = stats.interfaces?.[name] || stats.interface_counters?.[name];
        if (Array.isArray(counters)) {
            rx = counters[0];
            tx = counters[1];
        } else if (counters && typeof counters === 'object') {
            rx = counters.bytes_recv ?? counters.rx;
            tx = counters.bytes_sent ?? counters.tx;
        } else {
            rx = undefined;
            tx = undefined;
        }
    }

    const badgeEl = document.getElementById('modalNodeTrafficInterface');
    if (badgeEl) {
        if (name) {
            badgeEl.textContent = name;
            badgeEl.classList.remove('hidden');
        } else {
            badgeEl.classList.add('hidden');
        }
    }

    const trafficEl = document.getElementById('modalNodeTraffic');
    if (trafficEl) {
        if (rx !== undefined && tx !== undefined && rx !== null && tx !== null) {
            trafficEl.innerText = `↓ ${formatBytes(rx)}  ↑ ${formatBytes(tx)}`;
        } else if (stats.net_rx !== undefined) {
            trafficEl.innerText = `↓ ${formatBytes(stats.net_rx)}  ↑ ${formatBytes(stats.net_tx)}`;
        } else {
            trafficEl.innerText = "-";
        }
    }
}

function closeNodeModal() {
    if (typeof window.collapseChartModal === 'function') window.collapseChartModal();
    const modal = document.getElementById('nodeModal');
    if (modal) {
        window.animateModalClose(modal);
    }
    removeModalLoading();
    stopNodeChartRanges();
    lastNodeDetailsData = null;
    const badgeEl = document.getElementById('modalNodeTrafficInterface');
    if (badgeEl) badgeEl.classList.add('hidden');
    if (typeof window.hideDashboardAvailabilityPopover === 'function') window.hideDashboardAvailabilityPopover();
    if (nodeSSESource) {
        nodeSSESource.close();
        nodeSSESource = null;
    }
}

window.startNodeRename = function () {
    const nameDisplay = document.getElementById('nodeNameContainer');
    const nameInputContainer = document.getElementById('nodeNameInputContainer');
    const nameInput = document.getElementById('modalNodeNameInput');
    const titleEl = document.getElementById('modalNodeName');
    const currentName = titleEl.dataset.rawName || titleEl.innerText;

    if (nameDisplay && nameInputContainer && nameInput) {
        nameDisplay.classList.add('hidden');
        nameInputContainer.classList.remove('hidden');
        nameInput.value = currentName;
        nameInput.focus({ preventScroll: true });
    }
};

window.cancelNodeRename = function (token) {
    if (token) {
        const el = document.getElementById(`edit_name_${token}`);
        if (el) el.classList.add('hidden');
        return;
    }
    const nameDisplay = document.getElementById('nodeNameContainer');
    const nameInputContainer = document.getElementById('nodeNameInputContainer');

    if (nameDisplay && nameInputContainer) {
        nameDisplay.classList.remove('hidden');
        nameInputContainer.classList.add('hidden');
    }
};

window.saveNodeRename = async function () {
    const nameInput = document.getElementById('modalNodeNameInput');
    const newName = nameInput.value.trim();
    if (!newName || !window.currentNodeId) return;
    window.renderNodeModalTitle(document.getElementById('modalNodeName'), newName);
    window.cancelNodeRename();

    try {
        const res = await fetch('/api/nodes/rename', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                node_id: window.currentNodeId,
                name: newName
            })
        });

        if (res.ok) {
            if (window.showToast) {
                const msg = (typeof window.I18N !== 'undefined' && window.I18N.web_node_rename_success) ? window.I18N.web_node_rename_success : "Name updated";
                window.showToast(msg);
            }
        } else {
            const data = await res.json();
            const errorMsg = (typeof window.I18N !== 'undefined' && window.I18N.web_node_rename_error) ? window.I18N.web_node_rename_error : "Error updating name";
            const errTitle = (typeof window.I18N !== 'undefined' && window.I18N.web_error_short) ? window.I18N.web_error_short : "Error";
            if (window.showModalAlert) await window.showModalAlert(data.error || errorMsg, errTitle);
        }
    } catch (e) {
        console.error(e);
        const errTitle = (typeof window.I18N !== 'undefined' && window.I18N.web_error_short) ? window.I18N.web_error_short : "Error";
        if (window.showModalAlert) await window.showModalAlert(String(e), errTitle);
    }
};

window.handleRenameKeydown = function (event) {
    if (event.key === 'Enter') {
        window.saveNodeRename();
    } else if (event.key === 'Escape') {
        window.cancelNodeRename();
    }
};

function clearChartData(chart, animate = true) {
    if (!chart) return;
    chart.data.labels = [];
    chart.data.datasets.forEach(ds => { ds.data = []; });
    chart.update(animate && !document.documentElement.classList.contains('perf-mode') ? undefined : 'none');
}

function buildNodeChartOptions(series) {
    const isDark = document.documentElement.classList.contains('dark');
    const gridColor = isDark ? 'rgba(255, 255, 255, 0.05)' : 'rgba(0, 0, 0, 0.05)';
    const tickColor = isDark ? '#9ca3af' : '#6b7280';
    const isMobile = window.innerWidth < 640;

    const commonOptionsBase = {
        responsive: true,
        maintainAspectRatio: false,
        interaction: {
            mode: 'index',
            intersect: false
        },
        scales: {
            y: {
                beginAtZero: true,
                grid: {
                    color: gridColor
                },
                ticks: {
                    color: tickColor,
                    font: {
                        size: 10
                    }
                }
            },
            x: {
                min: series.minIndex,
                max: series.maxIndex,
                grid: {
                    display: false
                },
                ticks: {
                    display: !isMobile,
                    maxTicksLimit: isMobile ? 3 : 6
                }
            }
        },
        plugins: {
            legend: {
                labels: {
                    color: tickColor,
                    boxWidth: 10,
                    usePointStyle: true
                }
            }
        },
        elements: {
            line: {
                tension: 0.4
            },
            point: {
                radius: 0,
                hitRadius: 10
            }
        }
    };
    return window.buildInteractiveChartOptions ? window.buildInteractiveChartOptions(commonOptionsBase) : commonOptionsBase;
}

function renderNodeResChart(series, animate = true) {
    const canvas = document.getElementById('nodeResChart');
    if (!canvas) return;
    if (series.points.length < 2) {
        clearChartData(chartRes, animate);
        return;
    }
    const ctxRes = canvas.getContext('2d');
    const labels = series.labels;
    const cpuData = series.cpu;
    const ramData = series.ram;
    const commonOptions = buildNodeChartOptions(series);
    const lblCpu = (typeof window.I18N !== 'undefined' && window.I18N.web_label_cpu) ? window.I18N.web_label_cpu : "CPU";
    const lblRam = (typeof window.I18N !== 'undefined' && window.I18N.web_label_ram) ? window.I18N.web_label_ram : "RAM";

    if (chartRes) {
        const applyResChartData = () => {
            chartRes.data.labels = labels;
            chartRes.data.datasets[0].data = cpuData;
            chartRes.data.datasets[1].data = ramData;
            chartRes.__chartTimeWindow = { min: series.minIndex, max: series.maxIndex };
        };

        if (window.updateChartWithLiveData) {
            window.updateChartWithLiveData(chartRes, applyResChartData, 'nodeResChart', animate);
        } else {
            applyResChartData();
            chartRes.update(document.documentElement.classList.contains('perf-mode') ? 'none' : undefined);
            if (window.attachChartInteractions) window.attachChartInteractions(chartRes, 'nodeResChart');
        }
    } else {
        const cpuGrad = getGradient(ctxRes, 'rgb(59, 130, 246)');
        const ramGrad = getGradient(ctxRes, 'rgb(168, 85, 247)');
        chartRes = new window.Chart(ctxRes, {
            type: 'line',
            data: {
                labels,
                datasets: [{
                    label: `${lblCpu} (%)`,
                    data: cpuData,
                    borderColor: '#3b82f6',
                    borderWidth: 2,
                    backgroundColor: cpuGrad,
                    fill: true
                }, {
                    label: `${lblRam} (%)`,
                    data: ramData,
                    borderColor: '#a855f7',
                    borderWidth: 2,
                    backgroundColor: ramGrad,
                    fill: true
                }]
            },
            options: {
                ...commonOptions,
                scales: {
                    ...commonOptions.scales,
                    y: {
                        ...commonOptions.scales.y,
                        max: 100
                    }
                }
            }
        });
        chartRes.__chartTimeWindow = { min: series.minIndex, max: series.maxIndex };
        window.__chartRegistry = window.__chartRegistry || {};
        window.__chartRegistry['nodeResChart'] = chartRes;
        if (window.attachChartInteractions) window.attachChartInteractions(chartRes, 'nodeResChart');
    }
}

function renderNodeNetChart(series, animate = true) {
    const canvas = document.getElementById('nodeNetChart');
    if (!canvas) return;
    if (!series.labels.length) {
        clearChartData(chartNet, animate);
        return;
    }
    const ctxNet = canvas.getContext('2d');
    const labels = series.labels;
    const netRx = series.rx;
    const netTx = series.tx;
    const commonOptions = buildNodeChartOptions(series);

    if (chartNet) {
        const applyNetChartData = () => {
            chartNet.data.labels = labels;
            chartNet.data.datasets[0].data = netRx;
            chartNet.data.datasets[1].data = netTx;
            chartNet.data.datasets[2].data = series.ping;
            chartNet.__chartTimeWindow = { min: series.minIndex, max: series.maxIndex };
        };

        if (window.updateChartWithLiveData) {
            window.updateChartWithLiveData(chartNet, applyNetChartData, 'nodeNetChart', animate);
        } else {
            applyNetChartData();
            chartNet.update(animate && !document.documentElement.classList.contains('perf-mode') ? undefined : 'none');
            if (window.attachChartInteractions) window.attachChartInteractions(chartNet, 'nodeNetChart');
        }
    } else {
        const netOpts = {
            ...commonOptions,
            elements: {
                line: { tension: 0.35 },
                point: { ...commonOptions.elements.point, radius: window.networkHistoryPointRadius }
            },
            scales: {
                ...commonOptions.scales,
                ping: window.createPingScale(commonOptions.scales.y.ticks?.color),
                y: {
                    ...commonOptions.scales.y,
                    position: 'right',
                    ticks: {
                        ...commonOptions.scales.y.ticks,
                        callback: (v) => formatSpeed(v)
                    }
                }
            },
            plugins: {
                ...commonOptions.plugins,
                tooltip: {
                    mode: 'index',
                    intersect: false,
                    callbacks: {
                        label: (c) => c.dataset.label + ': ' + (c.dataset.yAxisID === 'ping' ? c.raw + ' ms' : formatSpeed(c.raw))
                    }
                }
            }
        };
        const rxGrad = getGradient(ctxNet, 'rgb(34, 197, 94)');
        const txGrad = getGradient(ctxNet, 'rgb(59, 130, 246)');
        chartNet = new window.Chart(ctxNet, {
            type: 'line',
            data: {
                labels,
                datasets: [{
                    label: (typeof window.I18N !== 'undefined' && window.I18N.web_label_rx) ? window.I18N.web_label_rx : 'ВХ',
                    data: netRx, yAxisID: 'y',
                    borderColor: '#22c55e',
                    borderWidth: 2,
                    backgroundColor: rxGrad,
                    fill: true
                }, {
                    label: (typeof window.I18N !== 'undefined' && window.I18N.web_label_tx) ? window.I18N.web_label_tx : 'ИСХ',
                    data: netTx, yAxisID: 'y',
                    borderColor: '#3b82f6',
                    borderWidth: 2,
                    backgroundColor: txGrad,
                    fill: true
                }, window.createPingDataset(series.ping)]
            },
            options: netOpts
        });
        chartNet.__chartTimeWindow = { min: series.minIndex, max: series.maxIndex };
        window.__chartRegistry = window.__chartRegistry || {};
        window.__chartRegistry['nodeNetChart'] = chartNet;
        if (window.attachChartInteractions) window.attachChartInteractions(chartNet, 'nodeNetChart');
    }
}

window.resetTrafficDashboard = async function () {
    if (!await window.showModalConfirm(window.I18N.web_traffic_reset_confirm, window.I18N.modal_title_confirm)) return;

    try {
        const res = await fetch('/api/traffic/reset', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            }
        });
        if (res.ok) {
            if (window.showToast) window.showToast(window.I18N.traffic_reset_done);
        } else {
            const data = await res.json();
            const errorShort = (typeof window.I18N !== 'undefined' && window.I18N.web_error_short) ? window.I18N.web_error_short : "Error";
            await window.showModalAlert(data.error || "Failed", errorShort);
        }
    } catch (e) {
        const errorShort = (typeof window.I18N !== 'undefined' && window.I18N.web_conn_error_short) ? window.I18N.web_conn_error_short : "Conn Error";
        await window.showModalAlert(String(e), errorShort);
    }
};

// --- Services Manager ---

// Initialize SSE connection for services
function initServicesSSE() {
    const container = document.getElementById('services-container');
    if (!container) return;

    if (servicesSSESource && servicesSSESource.readyState !== 2) return;
    clearTimeout(servicesReconnectTimer);
    servicesReconnectTimer = null;
    // Close a terminal connection before opening a replacement.
    if (servicesSSESource) {
        servicesSSESource.close();
        servicesSSESource = null;
    }

    servicesSSESource = new EventSource('/api/events/services');
    const source = servicesSSESource;

    servicesSSESource.addEventListener('services', (e) => {
        if (servicesSSESource !== source || document.getElementById('services-container') !== container) return;
        try {
            const data = JSON.parse(e.data);
            const encryptedServices = data.services || [];

            // Decrypt each service
            const services = encryptedServices.map(svc => ({
                name: window.decryptData(svc.name),
                type: window.decryptData(svc.type),
                status: window.decryptData(svc.status)
            }));

            renderServices(services);
        } catch (err) {
            console.error('SSE Services parse error:', err);
        }
    });

    servicesSSESource.addEventListener('session_status', (e) => {
        if (servicesSSESource !== source) return;
        if (e.data === 'expired') {
            servicesSSESource.close();
            window.location.reload();
        }
    });

    servicesSSESource.addEventListener('shutdown', () => {
        if (servicesSSESource !== source) return;
        servicesSSESource.close();
    });

    servicesSSESource.onerror = (err) => {
        if (servicesSSESource !== source) return;
        console.error('SSE Services error:', err);
        // Try to reconnect after 5 seconds
        servicesSSESource.close();
        servicesSSESource = null;
        servicesReconnectTimer = setTimeout(() => {
            servicesReconnectTimer = null;
            if (document.getElementById('services-container') === container) {
                initServicesSSE();
            }
        }, 5000);
    };
}

// Load services via fetch (used for initial load and manual refresh)
function loadServices() {
    const container = document.getElementById('services-container');
    if (!container) return;
    if (servicesLoadContainer === container && servicesLoadRequest) return servicesLoadRequest;
    servicesLoadContainer = container;

    const request = window.sseRequest('/api/services', 'services_list')
        .then(data => {
            if (document.getElementById('services-container') !== container) return;
            if (!data) {
                container.innerHTML = window.DOMPurify.sanitize(`<div class="col-span-full text-center text-gray-400 py-4">${window.i18n.services_empty || 'Services not available'}</div>`);
                return;
            }
            if (data.error) {
                throw new Error(data.error);
            }
            renderServices(data);

            // Reuse an existing live connection after manual refresh.
            initServicesSSE();
        })
        .catch(err => {
            if (document.getElementById('services-container') !== container) return;
            console.error('Error loading services:', err);
            container.innerHTML = window.DOMPurify.sanitize(`<div class="col-span-full text-center text-gray-400 py-4">${window.i18n.services_empty || 'Services not available'}</div>`);
        })
        .finally(() => {
            if (servicesLoadRequest === request) {
                servicesLoadRequest = null;
                servicesLoadContainer = null;
            }
        });
    servicesLoadRequest = request;
    return request;
}

function renderServices(services, forceRender = false) {
    const container = document.getElementById('services-container');

    // Skip if services container doesn't exist on this page
    if (!container) return;

    // Don't re-render if user is actively searching (unless forceRender is true)
    const searchInput = document.getElementById('servicesSearchInput');
    if (!forceRender && searchInput && searchInput.value.trim()) {
        // Just update data cache - don't re-apply filter to avoid flicker
        window._servicesData = services;
        // Update only status of visible cards without re-rendering
        const cards = container.querySelectorAll('.service-card');
        services.forEach(svc => {
            const card = Array.from(cards).find(c => c.dataset.name === svc.name);
            if (card) {
                const isRunning = svc.status === 'running' || svc.status === 'active';
                const dot = card.querySelector('.rounded-full');
                if (dot) {
                    dot.className = `w-2.5 h-2.5 rounded-full bg-${isRunning ? 'green' : 'red'}-500 shadow-[0_0_6px_rgba(var(--color-${isRunning ? 'green' : 'red'}-500),0.6)] flex-shrink-0`;
                }
            }
        });
        return;
    }

    container.innerHTML = window.DOMPurify.sanitize('');

    // Store services for filtering
    window._servicesData = services;

    if (!Array.isArray(services)) {
        console.error("Services is not array:", services);
        return;
    }

    if (services.length === 0) {
        container.innerHTML = window.DOMPurify.sanitize(`<div class="col-span-full text-center text-gray-500 py-4">${window.i18n.services_empty}</div>`);
        return;
    }

    const roleLevel = window.USER_ROLE_LEVEL || 0;

    services.forEach(item => {
        const isRunning = item.status === 'running' || item.status === 'active';
        const colorClass = isRunning ? 'green' : 'red';

        // Buttons Logic based on User Role Level
        // Level 0: View Only (No buttons)
        // Level 1: Start/Restart (Admins)
        // Level 2: All (Main Admin)

        let buttonsHtml = '';
        if (roleLevel >= 1) {
            // Show Start only if NOT running
            if (!isRunning) {
                buttonsHtml += `
                    <button type="button" data-action="control-service" data-name="${item.name}" data-type="${item.type}" data-cmd="start" class="service-action-btn service-action-btn--start" title="${window.i18n.btn_start}" aria-label="${window.i18n.btn_start}">
                        <svg xmlns="http://www.w3.org/2000/svg" class="service-action-icon" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M8 6.82v10.36c0 .79.87 1.27 1.54.84l8.14-5.18a1 1 0 000-1.68L9.54 5.98A1 1 0 008 6.82z"/></svg>
                    </button>
                `;
            }
            // Show Restart only if running
            if (isRunning) {
                buttonsHtml += `
                    <button type="button" data-action="control-service" data-name="${item.name}" data-type="${item.type}" data-cmd="restart" class="service-action-btn service-action-btn--restart" title="${window.i18n.btn_restart}" aria-label="${window.i18n.btn_restart}">
                        <svg xmlns="http://www.w3.org/2000/svg" class="service-action-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a9 9 0 00-9-9 9.75 9.75 0 00-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M3 12a9 9 0 009 9 9.75 9.75 0 006.74-2.74L21 16"/><path d="M16 16h5v5"/></svg>
                    </button>
                `;
            }
        }
        if (roleLevel >= 2 && isRunning) {
            // Show Stop only if running
            buttonsHtml += `
                <button type="button" data-action="control-service" data-name="${item.name}" data-type="${item.type}" data-cmd="stop" class="service-action-btn service-action-btn--stop" title="${window.i18n.btn_stop}" aria-label="${window.i18n.btn_stop}">
                    <svg xmlns="http://www.w3.org/2000/svg" class="service-action-icon" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><rect x="5.5" y="5.5" width="13" height="13" rx="3"/></svg>
                </button>
            `;
        }

        // Full-width sleek inner card for service - clickable for info
        const card = document.createElement('div');
        card.className = 'service-card neo-service-card w-full bg-gray-50 dark:bg-black/20 rounded-xl px-4 py-3 flex items-center justify-between gap-3 transition hover:bg-gray-100 dark:hover:bg-white/5 cursor-pointer';
        card.dataset.name = item.name;
        card.dataset.type = item.type;
        card.onclick = (e) => {
            if (!e.target.closest('button')) {
                openServiceInfoModal(item.name, item.type);
            }
        };

        card.innerHTML = window.DOMPurify.sanitize(`
            <div class="flex items-center gap-3 min-w-0">
                <div class="w-2.5 h-2.5 rounded-full bg-${colorClass}-500 shadow-[0_0_6px_rgba(var(--color-${colorClass}-500),0.6)] flex-shrink-0"></div>
                <div class="min-w-0">
                    <h4 class="font-semibold text-sm text-gray-900 dark:text-white leading-tight truncate">${item.name}</h4>
                    <span class="text-[10px] text-gray-500 dark:text-gray-400 uppercase tracking-wider">${item.type}</span>
                </div>
            </div>
            <div class="service-action-group flex items-center gap-2 flex-shrink-0">
                ${buttonsHtml}
            </div>
        `);
        container.appendChild(card);
    });
    
    if (typeof window.parsePageEmojis === 'function') {
        setTimeout(() => window.parsePageEmojis(container), 850);
    }
}

// --- Services Search Filtering ---

let _globalSearchTimeout = null;
let _globalServicesCache = null;

function filterServices(query) {
    const container = document.getElementById('services-container');
    const cards = container.querySelectorAll('.service-card');
    const q = query.toLowerCase().trim();

    // Remove blur from all cards
    cards.forEach(card => {
        card.classList.remove('opacity-30', 'pointer-events-none');
    });

    // If empty query, show all managed services and remove global results
    if (!q) {
        cards.forEach(card => card.style.display = '');
        const noResults = container.querySelector('.no-search-results');
        if (noResults) noResults.remove();
        const globalResults = container.querySelectorAll('.global-search-result-card');
        globalResults.forEach(card => card.remove());
        const loadingEl = container.querySelector('.search-loading');
        if (loadingEl) loadingEl.remove();
        return;
    }

    // Filter managed services (exclude global search result cards)
    let visibleCount = 0;
    cards.forEach(card => {
        // Skip global search result cards
        if (card.classList.contains('global-search-result-card')) return;

        const name = card.dataset.name?.toLowerCase() || '';
        const type = card.dataset.type?.toLowerCase() || '';
        if (name.includes(q) || type.includes(q)) {
            card.style.display = '';
            visibleCount++;
        } else {
            card.style.display = 'none';
        }
    });

    // Remove old "no results" message and layout suggestion
    const noResults = container.querySelector('.no-search-results');
    if (noResults) noResults.remove();
    const oldSuggestion = container.querySelector('.layout-suggestion-main');
    if (oldSuggestion) oldSuggestion.remove();

    // Search globally with debounce - only for main admin (level 2) who can add services
    const roleLevel = window.USER_ROLE_LEVEL || 0;
    if (q.length >= 1 && roleLevel >= 2) {
        // Remove old global results
        const oldGlobalResults = container.querySelectorAll('.global-search-result-card');
        oldGlobalResults.forEach(card => card.remove());

        // Show loading spinner
        let loadingEl = container.querySelector('.search-loading');
        if (!loadingEl) {
            loadingEl = document.createElement('div');
            loadingEl.className = 'search-loading col-span-full flex items-center justify-center gap-2 py-4 text-gray-400';
            loadingEl.innerHTML = window.DOMPurify.sanitize(`
                <svg class="animate-spin h-5 w-5" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                    <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
                    <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                </svg>
                <span>${window.I18N.web_searching || 'Searching...'}</span>
            `);
            container.appendChild(loadingEl);
        }

        clearTimeout(_globalSearchTimeout);
        _globalSearchTimeout = setTimeout(() => {
            searchGlobalServices(q, visibleCount);
        }, 300);
    } else if (visibleCount === 0 && q) {
        // Show "no results" for non-admins with layout suggestion
        const globalResults = container.querySelectorAll('.global-search-result-card');
        globalResults.forEach(card => card.remove());

        // Check for wrong keyboard layout
        const layoutCheck = detectWrongLayout(q);
        let suggestionHtml = '';

        if (layoutCheck) {
            const converted = layoutCheck.converted.toLowerCase();
            // Check if converted query would find results in managed services
            let convertedCount = 0;
            cards.forEach(card => {
                if (card.classList.contains('global-search-result-card')) return;
                const name = card.dataset.name?.toLowerCase() || '';
                if (name.includes(converted)) convertedCount++;
            });

            if (convertedCount > 0) {
                const suggestionText = window.I18N.web_did_you_mean || 'Did you mean';
                suggestionHtml = `
                    <div class="layout-suggestion-main text-center py-2 col-span-full">
                        <span class="text-gray-400">${suggestionText}: </span>
                        <button data-action="apply-layout-suggestion-main" data-layout="${layoutCheck.converted}" 
                                class="text-blue-500 hover:text-blue-400 font-medium hover:underline">
                            "${layoutCheck.converted}"
                        </button>
                    </div>
                `;
                container.insertAdjacentHTML('beforeend', suggestionHtml);
            }
        }

        const msg = document.createElement('div');
        msg.className = 'no-search-results col-span-full text-center text-gray-400 py-4';
        msg.textContent = window.I18N.web_services_none_found || 'No services found';
        container.appendChild(msg);
    }
}

// Apply layout suggestion to main search input  
function applyLayoutSuggestionMain(suggestion) {
    const input = document.getElementById('servicesSearchInput');
    if (input) {
        input.value = suggestion;
        input.dispatchEvent(new Event('input'));
    }
}

async function searchGlobalServices(query, managedMatchCount) {
    const container = document.getElementById('services-container');
    const cards = container.querySelectorAll('.service-card:not(.global-search-result-card)');

    // Remove loading spinner
    const loadingEl = container.querySelector('.search-loading');
    if (loadingEl) loadingEl.remove();

    // Get managed service names to exclude from results
    const managedNames = new Set();
    cards.forEach(card => {
        if (card.dataset.name) managedNames.add(card.dataset.name.toLowerCase());
    });

    try {
        // Use cache or fetch (with search=1 param for read-only access)
        if (!_globalServicesCache) {
            try {
                _globalServicesCache = await window.sseRequest('/api/services/available?search=1', 'available_services');
            } catch (_err) {
                return;
            }
            // Cache expires after 30 seconds
            setTimeout(() => { _globalServicesCache = null; }, 30000);
        }

        const q = query.toLowerCase();

        // Filter global services that match and are NOT already managed
        const matches = _globalServicesCache.filter(s => {
            const name = s.name.toLowerCase();
            const isMatch = name.includes(q);
            const isNotManaged = !managedNames.has(name);
            return isMatch && isNotManaged && !s.managed;
        }).slice(0, 6); // Limit to 6 results

        // Remove previous global results (already handled at the top of this section)

        if (matches.length === 0) {
            // Remove blur if no global matches
            cards.forEach(card => {
                card.classList.remove('opacity-30', 'pointer-events-none');
            });
            // No global matches either
            if (managedMatchCount === 0) {
                const existingNoResults = container.querySelector('.no-search-results');
                if (!existingNoResults) {
                    const msg = document.createElement('div');
                    msg.className = 'no-search-results col-span-full text-center text-gray-400 py-4';
                    msg.textContent = window.I18N.web_services_none_found || 'No services found';
                    container.appendChild(msg);
                }
            }
            return;
        }

        // Blur existing managed cards to focus on global results
        cards.forEach(card => {
            if (card.style.display !== 'none') {
                card.classList.add('opacity-30', 'pointer-events-none');
            }
        });

        // Remove old global results first
        const oldResults = container.querySelectorAll('.global-search-result-card');
        oldResults.forEach(card => card.remove());

        matches.forEach(item => {
            const isRunning = item.status === 'running' || item.status === 'active';
            const colorClass = isRunning ? 'green' : 'red';
            const typeIcon = item.type === 'docker' ? '<i class="icon icon-docker icon-sm text-blue-500 mr-1"></i>' : '<i class="icon icon-gear icon-sm text-gray-500 mr-1"></i>';
            const roleLevel = window.USER_ROLE_LEVEL || 0;

            // Card in same style as managed services but with Add button
            const card = document.createElement('div');
            card.className = 'global-search-result-card service-card w-fit bg-gray-50 dark:bg-black/20 rounded-xl px-4 py-3 flex items-center justify-between gap-3 transition hover:bg-gray-100 dark:hover:bg-white/5';

            // Build add button only for main admin
            let addButtonHtml = '';
            if (roleLevel >= 2) {
                addButtonHtml = `
                    <button data-action="add-service-search" data-name="${item.name}" data-type="${item.type}" 
                            class="w-8 h-8 flex items-center justify-center rounded-lg bg-green-500/20 hover:bg-green-600 transition-all duration-200 hover:scale-110 active:scale-95"
                            title="${window.I18N.web_services_btn_add || 'Add'}">
                        <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4 text-green-500 hover:text-white transition-colors" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2.5">
                            <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4" />
                        </svg>
                    </button>
                `;
            }

            card.innerHTML = window.DOMPurify.sanitize(`
                <div class="flex items-center gap-3 min-w-0">
                    <div class="w-2.5 h-2.5 rounded-full bg-${colorClass}-500 shadow-[0_0_6px_rgba(var(--color-${colorClass}-500),0.6)] flex-shrink-0"></div>
                    <div class="min-w-0">
                        <h4 class="font-semibold text-sm text-gray-900 dark:text-white leading-tight truncate">${item.name}</h4>
                        <span class="text-[10px] text-gray-500 dark:text-gray-400 uppercase tracking-wider">${item.type}</span>
                    </div>
                </div>
                <div class="flex items-center gap-1.5 flex-shrink-0">
                    ${addButtonHtml}
                </div>
            `);
            container.appendChild(card);
        });

    } catch (err) {
        console.error('Error searching global services:', err);
    }
}

async function addServiceFromSearch(name, type) {
    try {
        const res = await fetch('/api/services/manage', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action: 'add', name, type })
        });

        if (res.ok) {
            // Clear search field
            const searchInput = document.getElementById('servicesSearchInput');
            if (searchInput) searchInput.value = '';

            // Clear global results and caches
            _globalServicesCache = null;
            const container = document.getElementById('services-container');
            const globalResults = container.querySelectorAll('.global-search-result-card');
            globalResults.forEach(card => card.remove());

            // Remove blur from managed cards
            container.querySelectorAll('.service-card').forEach(card => {
                card.classList.remove('opacity-30', 'pointer-events-none');
            });

            // Force full reload
            loadServices();
        } else {
            const data = await res.json();
            window.showModalAlert((window.I18N.web_services_error || 'Error') + ': ' + (data.error || 'Unknown'), window.I18N.modal_title_error);
        }
    } catch (err) {
        console.error('Error adding service:', err);
        window.showModalAlert(window.I18N.web_services_request_failed || 'Request failed', window.I18N.modal_title_error);
    }
}

// --- Service Info Modal ---

function openServiceInfoModal(name, type) {
    const modal = document.getElementById('serviceInfoModal');
    const content = document.getElementById('serviceInfoContent');
    const title = document.getElementById('serviceInfoModalTitle');

    // Set title to service name
    if (title) title.innerText = name;

    // Show loading
    content.innerHTML = window.DOMPurify.sanitize(`<div class="text-center py-4 text-gray-400">
        <svg class="animate-spin h-6 w-6 mx-auto mb-2 text-blue-500" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
            <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
            <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
        </svg>
        ${window.I18N.web_services_info_loading || 'Loading...'}
    </div>`);

    // Open modal with animation
    if (typeof window.animateModalOpen === 'function') {
        window.animateModalOpen(modal, false);
    } else {
        modal.classList.remove('hidden');
        modal.classList.add('flex');
        document.body.style.overflow = 'hidden';
    }

    // Fetch service info
    window.sseRequest(`/api/services/info/${encodeURIComponent(name)}?type=${type}`, 'service_info')
        .then(info => {
            renderServiceInfo(info);
        })
        .catch(err => {
            console.error('Error fetching service info:', err);
            content.innerHTML = window.DOMPurify.sanitize(`<div class="text-center py-4 text-red-500">${err.message}</div>`);
        });
}

function closeServiceInfoModal() {
    const modal = document.getElementById('serviceInfoModal');
    if (typeof window.animateModalClose === 'function') {
        window.animateModalClose(modal);
    } else {
        modal.classList.add('hidden');
        modal.classList.remove('flex');
        document.body.style.overflow = '';
    }
}

function renderServiceInfo(info) {
    const content = document.getElementById('serviceInfoContent');

    const statusColor = info.status === 'running' ? 'green' : info.status === 'stopped' ? 'red' : 'gray';
    const statusText = info.status === 'running'
        ? (window.I18N.web_services_status_running || 'Running')
        : info.status === 'stopped'
            ? (window.I18N.web_services_status_stopped || 'Stopped')
            : (window.I18N.web_services_status_unknown || 'Unknown');

    const typeIcon = info.type === 'docker' ? '<i class="icon icon-docker icon-sm text-blue-500 mr-1"></i>' : '<i class="icon icon-gear icon-sm text-gray-500 mr-1"></i>';
    const typeLabel = info.type === 'docker' ? 'Docker' : 'Systemd';
    const description = info.description || (window.I18N.web_services_info_no_desc || 'No description');

    // Build info items
    let infoItems = [];

    // Status
    infoItems.push(`<div class="flex items-center gap-2">
        <span class="w-2 h-2 rounded-full bg-${statusColor}-500"></span>
        <span class="text-${statusColor}-600 dark:text-${statusColor}-400 font-medium">${statusText}</span>
    </div>`);

    // Type
    infoItems.push(`<div class="flex items-center gap-1.5 text-gray-500 dark:text-gray-400">
        <span>${typeIcon}</span>
        <span class="uppercase text-xs">${typeLabel}</span>
    </div>`);

    // Extra info items
    let extraItems = [];

    // Docker specific
    if (info.type === 'docker') {
        if (info.image) {
            extraItems.push(`<div class="flex justify-between py-1.5 border-b border-gray-100 dark:border-white/5">
                <span class="text-gray-500 dark:text-gray-400">Image</span>
                <span class="font-mono text-xs truncate max-w-[200px]" title="${info.image}">${info.image}</span>
            </div>`);
        }
        if (info.ports) {
            extraItems.push(`<div class="flex justify-between py-1.5 border-b border-gray-100 dark:border-white/5">
                <span class="text-gray-500 dark:text-gray-400">Ports</span>
                <span class="font-mono text-xs">${info.ports}</span>
            </div>`);
        }
    }

    // Systemd specific
    if (info.type === 'systemd') {
        if (info.main_pid) {
            extraItems.push(`<div class="flex justify-between py-1.5 border-b border-gray-100 dark:border-white/5">
                <span class="text-gray-500 dark:text-gray-400">PID</span>
                <span class="font-mono text-xs">${info.main_pid}</span>
            </div>`);
        }
        if (info.memory) {
            extraItems.push(`<div class="flex justify-between py-1.5 border-b border-gray-100 dark:border-white/5">
                <span class="text-gray-500 dark:text-gray-400">Memory</span>
                <span class="font-mono text-xs">${info.memory}</span>
            </div>`);
        }
    }

    if (info.uptime) {
        extraItems.push(`<div class="flex justify-between py-1.5">
            <span class="text-gray-500 dark:text-gray-400">Uptime</span>
            <span class="text-xs">${info.uptime}</span>
        </div>`);
    }

    content.innerHTML = window.DOMPurify.sanitize(`
        <div class="space-y-3">
            <!-- Status row -->
            <div class="flex items-center justify-between">
                ${infoItems.join('')}
            </div>
            
            <!-- Description -->
            <p class="text-gray-600 dark:text-gray-300 leading-relaxed">${description}</p>
            
            ${extraItems.length > 0 ? `
            <!-- Extra info -->
            <div class="pt-2 border-t border-gray-100 dark:border-white/5 text-sm">
                ${extraItems.join('')}
            </div>
            ` : ''}
        </div>
    `);
}

async function controlService(name, type, action) {
    const key = JSON.stringify([name, type]);
    if (pendingServiceControls.has(key)) return;
    pendingServiceControls.add(key);
    try {
        const confirmKey = 'web_services_confirm_' + action;
        const confirmMsg = (window.I18N[confirmKey] || 'Are you sure you want to {action} {name}?').replace('{name}', name).replace('{action}', action);

        if (!await window.showModalConfirm(confirmMsg, window.I18N.modal_title_confirm)) return;

        const res = await fetch('/api/services/' + action, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ name: name, type: type })
        });
        const data = await res.json();
        if (data.status === 'ok') {
            loadServices(); // refresh
        } else {
            window.showModalAlert((window.I18N.web_services_error || 'Error') + ': ' + (data.error || 'Unknown error'), window.I18N.modal_title_error || 'Error');
        }
    } catch (err) {
        console.error('Error:', err);
        window.showModalAlert(window.I18N.web_services_request_failed || 'Request failed', window.I18N.modal_title_error || 'Error');
    } finally {
        pendingServiceControls.delete(key);
    }
}

// --- Services Edit Modal ---

function openServicesEditModal() {
    const modal = document.getElementById('servicesEditModal');
    modal.classList.remove('hidden');
    modal.classList.add('flex');
    document.body.style.overflow = 'hidden';
    // Clear search inputs
    const searchInputDesktop = document.getElementById('servicesEditSearchInputDesktop');
    const searchInputMobile = document.getElementById('servicesEditSearchInputMobile');
    if (searchInputDesktop) searchInputDesktop.value = '';
    if (searchInputMobile) searchInputMobile.value = '';
    loadAvailableServices();
}

function closeServicesEditModal() {
    const modal = document.getElementById('servicesEditModal');
    modal.classList.add('hidden');
    modal.classList.remove('flex');
    document.body.style.overflow = '';
}

async function loadAvailableServices() {
    const container = document.getElementById('servicesEditList');
    container.innerHTML = window.DOMPurify.sanitize(`
        <div class="flex items-center justify-center gap-2 py-8 text-gray-400">
            <svg class="animate-spin h-5 w-5" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
                <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
            </svg>
            <span>${window.I18N.web_loading || 'Loading...'}</span>
        </div>`);

    try {
        const data = await window.sseRequest('/api/services/available', 'available_services');

        renderServicesEditList(data);
    } catch (err) {
        console.error('Error loading available services:', err);
        container.innerHTML = window.DOMPurify.sanitize(`<div class="text-center py-8 text-red-500">${err.message}</div>`);
    }
}

function renderServicesEditList(services) {
    const container = document.getElementById('servicesEditList');

    if (!services || services.length === 0) {
        container.innerHTML = window.DOMPurify.sanitize(`<div class="text-center py-8 text-gray-400">${window.I18N.web_services_none_found || 'No services found'}</div>`);
        return;
    }

    // Grid: 1 col mobile, 2 cols sm, 3 cols md, 4 cols lg
    let html = '<div id="servicesEditGrid" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-2">';

    for (const s of services) {
        const isManaged = s.managed;
        const statusIcon = s.status === 'running' ? '<i class="icon icon-dot icon-dot-green icon-xs mr-1"></i>' : '<i class="icon icon-dot icon-dot-red icon-xs mr-1"></i>';
        const typeLabel = s.type === 'docker' ? '<i class="icon icon-docker icon-sm text-blue-500 mr-1"></i>' : '<i class="icon icon-gear icon-sm text-gray-500 mr-1"></i>';
        const safeId = s.name.replace(/[^a-zA-Z0-9]/g, '_');

        const buttonClasses = isManaged
            ? 'bg-red-500/20 text-red-600 dark:text-red-400 hover:bg-red-500/30'
            : 'bg-green-500/20 text-green-600 dark:text-green-400 hover:bg-green-500/30';

        html += `
            <div class="service-edit-card flex items-center justify-between p-2.5 bg-gray-50 dark:bg-black/20 rounded-xl gap-2" data-name="${s.name}" data-type="${s.type}">
                <div class="flex items-center gap-2 min-w-0 flex-1">
                    <span class="text-base flex-shrink-0">${typeLabel}</span>
                    <div class="min-w-0 flex-1">
                        <div class="font-medium text-sm text-gray-900 dark:text-white truncate" title="${s.name}">${s.name}</div>
                        <div class="text-[10px] text-gray-500">${statusIcon} ${s.status}</div>
                    </div>
                </div>
                <button id="srv-btn-${safeId}" 
                        data-type="${s.type}"
                        data-action="toggle-service-managed" data-name="${s.name}" data-type="${s.type}" data-managed="${isManaged}" 
                        class="srv-manage-btn px-2 py-1 rounded-lg text-xs font-medium transition min-w-[60px] flex items-center justify-center gap-1 flex-shrink-0 ${buttonClasses}">
                    <span class="btn-text">${isManaged ? (window.I18N.web_services_btn_remove || 'Remove') : (window.I18N.web_services_btn_add || 'Add')}</span>
                    <svg class="btn-spinner hidden animate-spin h-3 w-3" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                        <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
                        <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                    </svg>
                </button>
            </div>
        `;
    }

    html += '</div>';
    container.innerHTML = window.DOMPurify.sanitize(html);
}

// Filter services in Edit modal
function filterServicesEditList(query) {
    const grid = document.getElementById('servicesEditGrid');
    if (!grid) return;

    const cards = grid.querySelectorAll('.service-edit-card');
    const q = (query || '').toLowerCase().trim();

    let visibleCount = 0;
    cards.forEach(card => {
        const name = (card.dataset.name || '').toLowerCase();
        const type = (card.dataset.type || '').toLowerCase();
        if (!q || name.includes(q) || type.includes(q)) {
            card.classList.remove('hidden');
            visibleCount++;
        } else {
            card.classList.add('hidden');
        }
    });

    // Remove old messages
    const oldNoResults = grid.parentElement.querySelector('.no-search-results-edit');
    if (oldNoResults) oldNoResults.remove();
    const oldSuggestion = grid.parentElement.querySelector('.layout-suggestion');
    if (oldSuggestion) oldSuggestion.remove();

    // Show "no results" if nothing visible
    if (visibleCount === 0 && q) {
        // Check if wrong keyboard layout
        const layoutCheck = detectWrongLayout(q);
        let suggestionHtml = '';

        if (layoutCheck) {
            const converted = layoutCheck.converted.toLowerCase();
            // Check if converted query would find results
            let convertedCount = 0;
            cards.forEach(card => {
                const name = (card.dataset.name || '').toLowerCase();
                if (name.includes(converted)) convertedCount++;
            });

            if (convertedCount > 0) {
                const suggestionText = window.I18N.web_did_you_mean || 'Did you mean';
                suggestionHtml = `
                    <div class="layout-suggestion text-center py-2">
                        <span class="text-gray-400">${suggestionText}: </span>
                        <button data-action="apply-layout-suggestion" data-layout="${layoutCheck.converted}" 
                                class="text-blue-500 hover:text-blue-400 font-medium hover:underline">
                            "${layoutCheck.converted}"
                        </button>
                        <span class="text-gray-500 text-xs ml-2">(${convertedCount} ${window.I18N.web_results || 'results'})</span>
                    </div>
                `;
            }
        }

        const msg = document.createElement('div');
        msg.className = 'no-search-results-edit text-center text-gray-400 py-4';
        msg.innerHTML = window.DOMPurify.sanitize(`
            ${suggestionHtml}
            <div class="mt-1">${window.I18N.web_services_none_found || 'No services found'}</div>
        `);
        grid.parentElement.appendChild(msg);
    }
}

// Apply layout suggestion to search input
function applyLayoutSuggestion(suggestion) {
    // Try desktop input first, then mobile
    const inputDesktop = document.getElementById('servicesEditSearchInputDesktop');
    const inputMobile = document.getElementById('servicesEditSearchInputMobile');
    const inputMain = document.getElementById('servicesSearchInput');

    if (inputDesktop && inputDesktop.offsetParent !== null) {
        inputDesktop.value = suggestion;
        inputDesktop.dispatchEvent(new Event('input'));
    } else if (inputMobile && inputMobile.offsetParent !== null) {
        inputMobile.value = suggestion;
        inputMobile.dispatchEvent(new Event('input'));
    } else if (inputMain) {
        inputMain.value = suggestion;
        inputMain.dispatchEvent(new Event('input'));
    }
}

function agentHasAdditionalAddresses(addresses) {
    return Number(addresses?.ipv4?.count || 0) >= 2 || Number(addresses?.ipv6?.count || 0) >= 2;
}

async function openAgentIpsModal() {
    if (!agentHasAdditionalAddresses(agentAddressData)) return;
    const m = document.getElementById('agentIpsModal');
    if (!m) return;
    window.animateModalOpen(m, false);
    await loadAgentIpv4();
}

function closeAgentIpsModal() {
    const m = document.getElementById('agentIpsModal');
    if (!m) return;
    window.animateModalClose(m);
}

async function loadAgentIpv4() {
    const elPrimary = document.getElementById('agentIpsPrimary');
    const elList = document.getElementById('agentIpsList');
    const elEmpty = document.getElementById('agentIpsEmpty');
    const elLoading = document.getElementById('agentIpsLoading');
    const elError = document.getElementById('agentIpsError');
    elError?.classList.add('hidden');
    elEmpty?.classList.add('hidden');
    if (elList) elList.innerHTML = window.DOMPurify.sanitize('');
    if (elLoading) elLoading.classList.remove('hidden');

    try {
        const addresses = await fetchAgentAddressPair();
        const primary = window.ipBadgeState(addresses.ipv4.primary, addresses.ipv6.primary, 'agent').ip;
        const ips = [...(addresses.ipv4.ips || []), ...(addresses.ipv6.ips || [])];

        if (elPrimary) {
            elPrimary.textContent = primary;
            const container = document.getElementById('agentIpsPrimaryContainer');
            if (container) container.setAttribute('data-copy-ip', primary);
            const copyBtn = document.getElementById('agentIpsPrimaryCopyBtn');
            if (copyBtn) copyBtn.setAttribute('data-ip', primary);
        }

        const secondary = ips.filter(ip => ip && ip !== primary);

        if (!secondary.length) {
            elEmpty?.classList.remove('hidden');
        } else if (elList) {
            const rawHtml = secondary.map(ip => `
        <li class="bg-gray-50 dark:bg-black/20 border border-gray-200 dark:border-white/10 rounded-xl px-3 py-2 font-mono text-xs select-all flex items-center justify-between group/ip ip-copy-container" data-copy-ip="${escapeHtml(ip)}">
          <span class="ip-copy-text">${escapeHtml(ip)}</span>
          <button type="button" class="ip-copy-btn p-1 text-gray-400 hover:text-blue-500 dark:hover:text-blue-400 rounded transition opacity-70 group-hover/ip:opacity-100 flex-shrink-0" data-action="copy-ip" data-ip="${escapeHtml(ip)}" title="${(typeof window.I18N !== 'undefined' && window.I18N.web_copy_ip) ? window.I18N.web_copy_ip : 'Copy IP'}">
            <svg class="w-3.5 h-3.5 ip-copy-icon" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
            </svg>
          </button>
        </li>
      `).join('');
            const safeHtml = window.DOMPurify.sanitize('<ul>' + rawHtml + '</ul>');
            elList.innerHTML = safeHtml.replace(/<\/?ul[^>]*>/ig, '');
        }
    } catch (e) {
        console.error('Error loading IPs:', e);
        elError?.classList.remove('hidden');
    } finally {
        elLoading?.classList.add('hidden');
    }
}

async function fetchAgentAddressPair() {
    if (agentIpRequest) return agentIpRequest;
    const request = Promise.all([4, 6].map(async version => {
        const response = await window.secureFetch('/api/agent/ipv' + version, { credentials: 'same-origin', cache: 'no-store' });
        if (!response.ok) throw new Error('HTTP ' + response.status);
        return response.json();
    })).then(([ipv4, ipv6]) => {
        agentAddressData = { ipv4, ipv6 };
        return agentAddressData;
    }).finally(() => { if (agentIpRequest === request) agentIpRequest = null; });
    agentIpRequest = request;
    return request;
}

async function initAgentIpBadge() {
    const badge = document.getElementById('agentIpBadge');
    if (!badge) return;
    try {
        const addresses = await fetchAgentAddressPair();
        if (document.getElementById('agentIpBadge') !== badge) return;
        window.updateIpBadge(badge, window.ipBadgeState(addresses.ipv4.primary, addresses.ipv6.primary, 'agent'));
        const details = document.getElementById('agentIpInfoIcon');
        if (details) details.classList.toggle('hidden', !agentHasAdditionalAddresses(addresses));
    } catch (error) {
        console.error('Could not load agent addresses:', error);
    }
}

document.addEventListener('DOMContentLoaded', async () => {
    await initAgentIpBadge();
});


async function toggleServiceManaged(name, type, isCurrentlyManaged, btnElement) {
    const action = isCurrentlyManaged ? 'remove' : 'add';

    // Show spinner on button
    if (btnElement) {
        btnElement.disabled = true;
        btnElement.classList.add('opacity-70', 'cursor-wait');
        const textEl = btnElement.querySelector('.btn-text');
        const spinnerEl = btnElement.querySelector('.btn-spinner');
        if (textEl) textEl.classList.add('hidden');
        if (spinnerEl) spinnerEl.classList.remove('hidden');
    }

    try {
        const res = await fetch('/api/services/manage', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action, name, type })
        });

        const data = await res.json();

        if (data.status === 'ok') {
            // Update just this item instead of reloading all
            updateServiceItemState(name, !isCurrentlyManaged);
            loadServices();
        } else {
            // Restore button state on error
            restoreButtonState(btnElement, isCurrentlyManaged);
            window.showModalAlert(data.error || 'Error', window.I18N.modal_title_error || 'Error');
        }
    } catch (err) {
        console.error('Error toggling service:', err);
        restoreButtonState(btnElement, isCurrentlyManaged);
        window.showModalAlert(window.I18N.web_services_request_failed || 'Request failed', window.I18N.modal_title_error || 'Error');
    }
}

function restoreButtonState(btnElement, isManaged) {
    if (!btnElement) return;
    btnElement.disabled = false;
    btnElement.classList.remove('opacity-70', 'cursor-wait');
    const textEl = btnElement.querySelector('.btn-text');
    const spinnerEl = btnElement.querySelector('.btn-spinner');
    if (textEl) textEl.classList.remove('hidden');
    if (spinnerEl) spinnerEl.classList.add('hidden');
}

function updateServiceItemState(name, isNowManaged) {
    // Find the button by sanitized name
    const btnId = 'srv-btn-' + name.replace(/[^a-zA-Z0-9]/g, '_');
    const btn = document.getElementById(btnId);
    if (!btn) return;

    // Update button appearance
    btn.disabled = false;
    btn.classList.remove('opacity-70', 'cursor-wait');

    const textEl = btn.querySelector('.btn-text');
    const spinnerEl = btn.querySelector('.btn-spinner');

    if (textEl) {
        textEl.classList.remove('hidden');
        textEl.textContent = isNowManaged
            ? (window.I18N.web_services_btn_remove || 'Remove')
            : (window.I18N.web_services_btn_add || 'Add');
    }
    if (spinnerEl) spinnerEl.classList.add('hidden');

    // Update button colors
    if (isNowManaged) {
        btn.classList.remove('bg-green-500/20', 'text-green-600', 'dark:text-green-400', 'hover:bg-green-500/30');
        btn.classList.add('bg-red-500/20', 'text-red-600', 'dark:text-red-400', 'hover:bg-red-500/30');
    } else {
        btn.classList.remove('bg-red-500/20', 'text-red-600', 'dark:text-red-400', 'hover:bg-red-500/30');
        btn.classList.add('bg-green-500/20', 'text-green-600', 'dark:text-green-400', 'hover:bg-green-500/30');
    }

    // Update onclick handler
    btn.onclick = function () { toggleServiceManaged(name, btn.dataset.type || 'systemd', isNowManaged, this); };
}

window.resetAgentUptime = async function() {
    if (!await window.showModalConfirm(window.I18N.web_reset_uptime_confirm, window.I18N.modal_title_confirm)) return;

    try {
        const res = await fetch('/api/system/reset-uptime', { method: 'POST' });
        if (res.ok) {
            if (window.showToast) window.showToast(window.I18N.uptime_reset_success);
        } else {
            const data = await res.json();
            const errorShort = (typeof window.I18N !== 'undefined' && window.I18N.web_error_short) ? window.I18N.web_error_short : "Error";
            await window.showModalAlert(data.error || "Failed", errorShort);
        }
    } catch (e) {
        const errorShort = (typeof window.I18N !== 'undefined' && window.I18N.web_error_short) ? window.I18N.web_error_short : "Error";
        await window.showModalAlert(String(e), errorShort);
    }
};

window.resetNodeUptime = async function() {
    if (!window.currentNodeId) return;
    if (!await window.showModalConfirm(window.I18N.web_reset_uptime_confirm, window.I18N.modal_title_confirm)) return;

    try {
        const res = await fetch('/api/nodes/reset-uptime', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ node_id: window.currentNodeId })
        });
        if (res.ok) {
            if (window.showToast) window.showToast(window.I18N.uptime_reset_success);
            if (typeof window.hideDashboardAvailabilityPopover === 'function') window.hideDashboardAvailabilityPopover();
        } else {
            const data = await res.json();
            const errorShort = (typeof window.I18N !== 'undefined' && window.I18N.web_error_short) ? window.I18N.web_error_short : "Error";
            await window.showModalAlert(data.error || "Failed", errorShort);
        }
    } catch (e) {
        const errorShort = (typeof window.I18N !== 'undefined' && window.I18N.web_error_short) ? window.I18N.web_error_short : "Error";
        await window.showModalAlert(String(e), errorShort);
    }
};
// Init when DOM loaded
document.addEventListener('DOMContentLoaded', () => {
    // Initial load via fetch, then SSE will be started automatically
    loadServices();
});

// Global CustomEvent delegation for dashboard.js
document.addEventListener('app:action:open-node-details', e => {
    openNodeDetails(e.detail.target.getAttribute('data-token'), e.detail.target.getAttribute('data-color'));
});
document.addEventListener('app:action:reset-agent-uptime', e => {
    window.resetAgentUptime();
});
document.addEventListener('app:action:control-service', e => {
    e.detail.originalEvent.stopPropagation();
    controlService(e.detail.target.getAttribute('data-name'), e.detail.target.getAttribute('data-type'), e.detail.target.getAttribute('data-cmd'));
});
document.addEventListener('app:action:apply-layout-suggestion-main', e => {
    applyLayoutSuggestionMain(e.detail.target.getAttribute('data-layout'));
});
document.addEventListener('app:action:apply-layout-suggestion', e => {
    applyLayoutSuggestion(e.detail.target.getAttribute('data-layout'));
});
document.addEventListener('app:action:add-service-search', e => {
    addServiceFromSearch(e.detail.target.getAttribute('data-name'), e.detail.target.getAttribute('data-type'));
});
document.addEventListener('app:action:toggle-service-managed', e => {
    const isManaged = e.detail.target.getAttribute('data-managed') === 'true';
    toggleServiceManaged(e.detail.target.getAttribute('data-name'), e.detail.target.getAttribute('data-type'), isManaged, e.detail.target);
});
const DASHBOARD_SIZES = {
    'small': 'col-span-12 sm:col-span-6 lg:col-span-3 lg:row-span-1',
    'medium': 'col-span-12 sm:col-span-6 lg:col-span-4 lg:row-span-1',
    'standard': 'col-span-12 lg:col-span-6 lg:row-span-2',
    'wide': 'col-span-12 lg:col-span-8 lg:row-span-2',
    'large': 'col-span-12 lg:row-span-2'
};
const SIZES_ORDER = ['small', 'medium', 'standard', 'wide', 'large'];

let isDashboardEditMode = false;
let dashboardSortable = null;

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
    const blocks = document.querySelectorAll('.dashboard-block');
    captureDefaultDashboardOrder(container);

    const saved = localStorage.getItem('dashboardLayout');
    if (container) container.classList.toggle('has-custom-layout', Boolean(saved));

    if (!saved) {
        // Fallback: apply default sizes
        blocks.forEach(block => {
            if (!block.getAttribute('data-current-size')) {
                const defSize = block.getAttribute('data-default-size');
                if (defSize) block.setAttribute('data-current-size', defSize);
            }
        });
        syncKpiGridColumns();
        return;
    }
    
    try {
        const layout = JSON.parse(saved);
        if (!container) return;
        
        layout.forEach(item => {
            const block = document.querySelector(`[data-block-id="${item.id}"]`);
            if (block) {
                container.appendChild(block);
                
                const targetSize = item.size || block.getAttribute('data-default-size');
                if (targetSize) {
                    block.setAttribute('data-current-size', targetSize);
                    Object.values(DASHBOARD_SIZES).forEach(cls => {
                        cls.split(' ').forEach(c => block.classList.remove(c));
                    });
                    if (DASHBOARD_SIZES[targetSize]) {
                        DASHBOARD_SIZES[targetSize].split(' ').forEach(c => block.classList.add(c));
                    }
                }
                if (item.hidden) {
                    block.classList.add('hidden-block');
                }
            }
        });
        syncKpiGridColumns();
    } catch(e) {}
}

document.addEventListener('DOMContentLoaded', () => {
    applyDashboardLayout();
});

function initDashboardEditOverlays() {
    const blocks = document.querySelectorAll('.dashboard-block');
    blocks.forEach(block => {
        if (!block.querySelector('.edit-overlay')) {
            const overlay = document.createElement('div');
            overlay.className = 'edit-overlay';
            overlay.innerHTML = `
                <div class="flex gap-2">
                    <button onclick="showSizePickerOverlay(event, this)" class="size-btn-desktop hidden sm:inline-flex bg-blue-500 hover:bg-blue-600 text-white text-xs px-3 py-1.5 rounded-lg font-bold transition items-center gap-1 shadow-lg">
                        <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 8V4m0 0h4M4 4l5 5m11-1V4m0 0h-4m4 0l-5 5M4 16v4m0 0h4m-4 0l5-5m11 5l-5-5m5 5v-4m0 4h-4" /></svg>
                        ${(typeof window.I18N !== 'undefined' && window.I18N.web_widget_size) ? window.I18N.web_widget_size : 'Размер'}
                    </button>
                    <button onclick="hideDashboardBlock(event, this)" class="bg-red-500 hover:bg-red-600 text-white text-xs px-3 py-1.5 rounded-lg font-bold transition flex items-center gap-1 shadow-lg">
                        <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13.875 18.825A10.05 10.05 0 0112 19c-4.478 0-8.268-2.943-9.543-7a9.97 9.97 0 011.563-3.029m5.858.908a3 3 0 114.243 4.243M9.878 9.878l4.242 4.242M9.88 9.88l-3.29-3.29m7.532 7.532l3.29 3.29M3 3l3.59 3.59m0 0A9.953 9.953 0 0112 5c4.478 0 8.268 2.943 9.543 7a10.025 10.025 0 01-4.132 5.411m0 0L21 21" /></svg>
                        ${(typeof window.I18N !== 'undefined' && window.I18N.web_widget_hide) ? window.I18N.web_widget_hide : 'Скрыть'}
                    </button>
                </div>
            `;
            block.appendChild(overlay);
        }
        // Add resize handle (tablet/desktop only)
        if (!block.querySelector('.resize-handle')) {
            const handle = document.createElement('div');
            handle.className = 'resize-handle';
            handle.innerHTML = '<div class="resize-handle-bar"></div>';
            block.appendChild(handle);
            initResizeHandle(handle, block);
        }
    });
}

function saveDashboardLayout() {
    const container = document.getElementById('dashboardBlocksContainer');
    const blocks = document.querySelectorAll('.dashboard-block');
    const layout = [];
    blocks.forEach(block => {
        layout.push({
            id: block.getAttribute('data-block-id'),
            size: block.getAttribute('data-current-size'),
            hidden: block.classList.contains('hidden-block')
        });
    });
    localStorage.setItem('dashboardLayout', JSON.stringify(layout));
    if (container) container.classList.add('has-custom-layout');
}

function autoSizeMovedBlock(item) {
    const blocks = Array.from(document.querySelectorAll('.dashboard-block:not(.hidden-block)'));
    const spanOf = (size) => size === 'small' ? 3 : size === 'medium' ? 4 : size === 'standard' ? 6 : size === 'wide' ? 8 : 12;

    const currentSize = item.getAttribute('data-current-size');
    const currentSpan = spanOf(currentSize);

    // Walk only the blocks preceding the dropped item (in its new position) to find
    // how much of its actual row is already occupied, mirroring CSS grid auto-flow.
    let rowSpace = 0;
    let smallsInRow = 0;
    for (const b of blocks) {
        if (b === item) break;
        const span = spanOf(b.getAttribute('data-current-size'));
        if (rowSpace + span > 12) {
            // This block wraps to a new row — reset counters
            rowSpace = span;
            smallsInRow = (b.getAttribute('data-current-size') === 'small') ? 1 : 0;
        } else {
            rowSpace += span;
            if (b.getAttribute('data-current-size') === 'small') smallsInRow++;
        }
    }

    // If preceding blocks fill the row exactly, the dropped item starts a new row
    if (rowSpace >= 12) {
        rowSpace = 0;
        smallsInRow = 0;
    }

    const remaining = 12 - rowSpace;

    // If the block already fits in the remaining space, keep its size
    if (currentSpan <= remaining) return;

    // Don't resize small blocks if the row already has 4 smalls (full row of smalls)
    if (currentSize === 'small' && smallsInRow >= 4) return;

    // Block doesn't fit — resize to the remaining space
    let newSize = 'standard';
    if (remaining <= 3) newSize = 'small';
    else if (remaining <= 4) newSize = 'medium';
    else if (remaining <= 6) newSize = 'standard';
    else if (remaining <= 8) newSize = 'wide';
    else newSize = 'large';
    
    item.setAttribute('data-current-size', newSize);
    Object.values(DASHBOARD_SIZES).forEach(cls => {
        cls.split(' ').forEach(c => item.classList.remove(c));
    });
    DASHBOARD_SIZES[newSize].split(' ').forEach(c => item.classList.add(c));
    setTimeout(() => updateQuickStatCharts(), 160);
}

function toggleDashboardEditMode() {
    const container = document.getElementById('dashboardBlocksContainer');
    const panel = document.getElementById('hiddenBlocksPanel');
    const btn = document.getElementById('btnEditDashboard');
    const mobileBtn = document.getElementById('mobileEditBtn');
    if (!container) return;

    isDashboardEditMode = !isDashboardEditMode;

    if (isDashboardEditMode) {
        initDashboardEditOverlays();
        container.classList.add('edit-mode');
        if (panel) {
            panel.classList.remove('hidden');
            setTimeout(() => {
                panel.classList.remove('opacity-0', 'translate-y-10');
                panel.classList.add('opacity-100', 'translate-y-0');
            }, 10);
        }

        if (btn) btn.classList.add('is-active');
        if (mobileBtn) mobileBtn.classList.add('is-active');

        if (dashboardSortable && dashboardSortable.el !== container) {
            try { dashboardSortable.destroy(); } catch {}
            dashboardSortable = null;
        }
        if (!dashboardSortable && typeof window.Sortable !== 'undefined') {
            dashboardSortable = window.Sortable.create(container, {
                animation: 300,
                easing: "cubic-bezier(0.25, 1, 0.5, 1)",
                handle: '.edit-overlay',
                filter: 'button',
                preventOnFilter: false,
                ghostClass: 'opacity-50',
                onEnd: function(evt) {
                    if (window.innerWidth >= 640) {
                        autoSizeMovedBlock(evt.item);
                    }
                    saveDashboardLayout();
                    applyDashboardLayout();
                }
            });
        } else if (dashboardSortable) {
            dashboardSortable.option('disabled', false);
        }

        updateHiddenBlocksPanel();
    } else {
        container.classList.remove('edit-mode');
        if (dashboardSortable) {
            dashboardSortable.option('disabled', true);
        }
        // Close any open size pickers
        document.querySelectorAll('.size-picker').forEach(p => p.remove());
        if (panel) {
            panel.classList.remove('opacity-100', 'translate-y-0');
            panel.classList.add('opacity-0', 'translate-y-10');
            setTimeout(() => panel.classList.add('hidden'), 300);
        }

        if (btn) btn.classList.remove('is-active');
        if (mobileBtn) mobileBtn.classList.remove('is-active');

        saveDashboardLayout();
    }
}

function showSizePickerOverlay(e, btn) {
    e.stopPropagation();
    const block = btn.closest('.dashboard-block');
    const container = document.getElementById('dashboardBlocksContainer');
    const isDefaultFullUptime = window.innerWidth < 1024
        && block.dataset.blockId === 'quick_stats_uptime'
        && (!container || !container.classList.contains('has-custom-layout'));
    if (window.innerWidth < 640 && block.classList.contains('kpi-card')) {
        applyPickedSize(e, (isDefaultFullUptime || block.dataset.currentSize !== 'small') ? 'small' : 'large');
        return;
    }
    const overlay = block.querySelector('.edit-overlay');
    if (!overlay) return;

    // Close any other open pickers first
    document.querySelectorAll('.size-picker').forEach(p => p.remove());

    const currentSize = isDefaultFullUptime ? 'large' : (block.getAttribute('data-current-size') || 'standard');
    const lblSize = (typeof window.I18N !== 'undefined' && window.I18N.web_widget_size) ? window.I18N.web_widget_size : 'Размер';

    const sizeLabels = { small: 'S', medium: 'M', standard: 'STD', wide: 'W', large: 'L' };
    const sizeFractions = { small: '3/12', medium: '4/12', standard: '6/12', wide: '8/12', large: '12/12' };
    const sizeWidths = { small: '25%', medium: '33.3%', standard: '50%', wide: '66.6%', large: '100%' };

    let itemsHtml = SIZES_ORDER.map(size => {
        const isActive = size === currentSize;
        const activeClass = isActive ? 'size-picker-item--active' : '';
        return `
            <button class="size-picker-item ${activeClass}" onclick="applyPickedSize(event, '${size}')" title="${sizeFractions[size]}">
                <div class="size-picker-preview">
                    <div class="size-picker-bar" style="width: ${sizeWidths[size]}"></div>
                </div>
                <span class="size-picker-label">${sizeLabels[size]}</span>
                <span class="size-picker-fraction">${sizeFractions[size]}</span>
                ${isActive ? '<svg class="size-picker-check" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor"><path fill-rule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clip-rule="evenodd" /></svg>' : ''}
            </button>
        `;
    }).join('');

    const picker = document.createElement('div');
    picker.className = 'size-picker';
    picker.innerHTML = `
        <div class="size-picker-header">
            <span>${lblSize}</span>
            <button class="size-picker-close" onclick="closeSizePicker(event)">
                <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" /></svg>
            </button>
        </div>
        <div class="size-picker-items">${itemsHtml}</div>
    `;
    picker.addEventListener('click', e => e.stopPropagation());
    overlay.appendChild(picker);
    requestAnimationFrame(() => picker.classList.add('size-picker--visible'));
}

function applyPickedSize(e, size) {
    e.stopPropagation();
    const picker = e.target.closest('.size-picker');
    const block = e.target.closest('.dashboard-block');
    if (!block) return;

    block.setAttribute('data-current-size', size);
    Object.values(DASHBOARD_SIZES).forEach(classes => {
        classes.split(' ').forEach(cls => block.classList.remove(cls));
    });
    DASHBOARD_SIZES[size].split(' ').forEach(cls => block.classList.add(cls));

    block.style.transform = 'scale(0.98)';
    setTimeout(() => block.style.transform = '', 150);
    setTimeout(() => updateQuickStatCharts(), 160);

    saveDashboardLayout();
    if (picker) picker.remove();
}

function closeSizePicker(e) {
    e.stopPropagation();
    const picker = e.target.closest('.size-picker');
    if (picker) {
        picker.classList.remove('size-picker--visible');
        setTimeout(() => picker.remove(), 200);
    }
}

// --- Resize Handles (drag-to-resize) ---
function initResizeHandle(handle, block) {
    let startX = 0;
    let startWidth = 0;
    let containerWidth = 0;

    function onPointerDown(e) {
        if (window.innerWidth < 640) return;
        e.preventDefault();
        e.stopPropagation();
        const container = document.getElementById('dashboardBlocksContainer');
        if (!container) return;
        containerWidth = container.getBoundingClientRect().width;
        startX = e.clientX;
        startWidth = block.getBoundingClientRect().width;
        document.body.style.cursor = 'col-resize';
        document.body.style.userSelect = 'none';
        block.classList.add('is-resizing');
        document.addEventListener('pointermove', onPointerMove);
        document.addEventListener('pointerup', onPointerUp);
    }

    function onPointerMove(e) {
        const delta = e.clientX - startX;
        const newWidth = startWidth + delta;
        const ratio = newWidth / containerWidth;
        const cols = Math.round(ratio * 12);

        let snappedSize = 'standard';
        if (cols <= 3) snappedSize = 'small';
        else if (cols <= 4) snappedSize = 'medium';
        else if (cols <= 6) snappedSize = 'standard';
        else if (cols <= 9) snappedSize = 'wide';
        else snappedSize = 'large';

        const current = block.getAttribute('data-current-size');
        if (snappedSize !== current) {
            block.setAttribute('data-current-size', snappedSize);
            Object.values(DASHBOARD_SIZES).forEach(classes => {
                classes.split(' ').forEach(cls => block.classList.remove(cls));
            });
            DASHBOARD_SIZES[snappedSize].split(' ').forEach(cls => block.classList.add(cls));
        }
    }

    function onPointerUp() {
        document.body.style.cursor = '';
        document.body.style.userSelect = '';
        block.classList.remove('is-resizing');
        document.removeEventListener('pointermove', onPointerMove);
        document.removeEventListener('pointerup', onPointerUp);
        setTimeout(() => updateQuickStatCharts(), 160);
        saveDashboardLayout();
    }

    handle.addEventListener('pointerdown', onPointerDown);
}

function hideDashboardBlock(e, btn) {
    e.stopPropagation();
    const block = btn.closest('.dashboard-block');
    
    block.style.opacity = '0';
    block.style.transform = 'scale(0.9)';
    
    setTimeout(() => {
        block.classList.add('hidden-block');
        block.style.opacity = '';
        block.style.transform = '';
        syncKpiGridColumns();
        saveDashboardLayout();
        updateHiddenBlocksPanel();
    }, 300);
}

function restoreDashboardBlock(blockId) {
    const block = document.querySelector(`[data-block-id="${blockId}"]`);
    if (block) {
        block.classList.remove('hidden-block');
        syncKpiGridColumns();
        block.style.opacity = '0';
        block.style.transform = 'scale(0.9)';
        
        void block.offsetWidth;
        
        block.style.opacity = '1';
        block.style.transform = 'scale(1)';
        setTimeout(() => {
            block.style.opacity = '';
            block.style.transform = '';
        }, 300);
        
        saveDashboardLayout();
        updateHiddenBlocksPanel();
    }
}

function updateHiddenBlocksPanel() {
    const hiddenBlocks = document.querySelectorAll('.dashboard-block.hidden-block');
    const list = document.getElementById('hiddenBlocksList');
    if (!list) return;
    
    const existingRows = list.querySelectorAll('.hidden-widget-row');
    existingRows.forEach(row => row.remove());
    
    let emptyMsg = document.getElementById('hiddenBlocksEmpty');
    if (!emptyMsg) {
        emptyMsg = document.createElement('div');
        emptyMsg.id = 'hiddenBlocksEmpty';
        emptyMsg.className = 'text-xs text-gray-400 italic text-center py-2';
        list.appendChild(emptyMsg);
    }
    emptyMsg.innerText = (typeof window.I18N !== 'undefined' && window.I18N.web_hidden_widgets_empty) ? window.I18N.web_hidden_widgets_empty : 'Нет скрытых виджетов';
    
    if (hiddenBlocks.length === 0) {
        emptyMsg.style.display = 'block';
    } else {
        emptyMsg.style.display = 'none';
        hiddenBlocks.forEach(block => {
            const blockId = block.getAttribute('data-block-id');
            const namesMap = {
                'quick_stats_billing': (typeof window.I18N !== 'undefined' && window.I18N.web_billing_title) ? window.I18N.web_billing_title : 'Срок аренды',
                'quick_stats_uptime': (typeof window.I18N !== 'undefined' && window.I18N.web_uptime) ? window.I18N.web_uptime : 'Аптайм',
                'quick_stats_cpu': 'CPU',
                'quick_stats_ram': 'RAM',
                'quick_stats_disk': 'SSD',
                'agent_stats': (typeof window.I18N !== 'undefined' && window.I18N.web_agent_stats_title) ? window.I18N.web_agent_stats_title : 'График Агента',
                'traffic_stats': (typeof window.I18N !== 'undefined' && window.I18N.web_traffic_total) ? window.I18N.web_traffic_total : 'Трафик',
                'services_manager': (typeof window.I18N !== 'undefined' && window.I18N.web_services_title) ? window.I18N.web_services_title : 'Менеджер сервисов',
                'nodes_manager': (typeof window.I18N !== 'undefined' && window.I18N.web_node_mgmt_title) ? window.I18N.web_node_mgmt_title : 'Менеджер Нод',
                'system_logs': (typeof window.I18N !== 'undefined' && window.I18N.web_system_logs_title) ? window.I18N.web_system_logs_title : 'Системные логи'
            };
            const blockName = namesMap[blockId] || blockId;
            
            const div = document.createElement('div');
            div.className = 'hidden-widget-row flex justify-between items-center bg-gray-50 dark:bg-white/5 p-2 rounded-xl border border-gray-100 dark:border-white/5';

            const nameSpan = document.createElement('span');
            nameSpan.className = 'text-sm font-medium text-gray-700 dark:text-gray-300';
            nameSpan.textContent = blockName;

            const restoreBtn = document.createElement('button');
            restoreBtn.className = 'p-1.5 bg-green-500/20 text-green-600 dark:text-green-400 rounded-lg hover:bg-green-500 hover:text-white transition';
            restoreBtn.title = (typeof window.I18N !== 'undefined' && window.I18N.web_widget_restore) ? window.I18N.web_widget_restore : 'Восстановить';
            restoreBtn.addEventListener('click', () => restoreDashboardBlock(blockId));
            restoreBtn.innerHTML = '<svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4" /></svg>';

            div.appendChild(nameSpan);
            div.appendChild(restoreBtn);
            list.appendChild(div);
        });
    }
}

window.resetDashboardLayout = function () {
    const container = document.getElementById('dashboardBlocksContainer');
    if (!container) return;

    localStorage.removeItem('dashboardLayout');
    container.classList.remove('has-custom-layout');

    try {
        const order = JSON.parse(container.dataset.defaultOrder || '[]');
        order.forEach(id => {
            const block = container.querySelector(`[data-block-id="${id}"]`);
            if (block) container.appendChild(block);
        });
    } catch (_) {}

    container.querySelectorAll('.dashboard-block').forEach(block => {
        block.classList.remove('hidden-block');
        const defSize = block.getAttribute('data-default-size');
        Object.values(DASHBOARD_SIZES).forEach(cls => {
            cls.split(' ').forEach(c => block.classList.remove(c));
        });
        if (defSize) {
            block.setAttribute('data-current-size', defSize);
            if (DASHBOARD_SIZES[defSize]) {
                DASHBOARD_SIZES[defSize].split(' ').forEach(c => block.classList.add(c));
            }
        } else {
            block.removeAttribute('data-current-size');
        }
    });

    syncKpiGridColumns();
    updateHiddenBlocksPanel();
    if (typeof updateQuickStatCharts === 'function') updateQuickStatCharts();
};
