/**
 * Common JavaScript utilities and components for the web panel.
 * Includes notification (toast) logic, basic animations, sidebar and network error interception.
 */
/* /core/static/js/common.js */

if (window.Chart) {
    if (document.documentElement.classList.contains('perf-mode')) {
        window.Chart.defaults.animation = false;
    } else {
        window.Chart.defaults.animation.duration = 420;
        window.Chart.defaults.animation.easing = 'easeOutQuart';
        window.Chart.defaults.animations.colors.properties = ['color', 'borderColor'];
    }

    function resolveDatasetColor(dataset) {
        if (!dataset) return '#38bdf8';
        for (const candidate of [dataset.borderColor, dataset.pointBackgroundColor, dataset.backgroundColor]) {
            if (typeof candidate === 'string' && candidate.trim()) {
                return candidate.trim();
            }
        }
        return '#38bdf8';
    }

    function ensureLegendContainer(chart) {
        if (chart.$htmlLegendEl && chart.$htmlLegendEl.isConnected) {
            return chart.$htmlLegendEl;
        }
        const wrapper = chart.canvas?.parentElement;
        const host = wrapper?.parentElement;
        if (!wrapper || !host) return null;

        const canvasKey = chart.canvas.id || ('chart-' + chart.id);
        const prev = wrapper.previousElementSibling;
        let legendEl;
        if (prev && prev.classList?.contains('chart-legend') && prev.dataset?.chartLegendFor === canvasKey) {
            legendEl = prev;
        } else {
            legendEl = document.createElement('div');
            legendEl.className = 'chart-legend';
            legendEl.setAttribute('role', 'group');
            legendEl.setAttribute('aria-label', 'Chart legend');
            legendEl.dataset.chartLegendFor = canvasKey;
            host.insertBefore(legendEl, wrapper);
        }
        chart.$htmlLegendEl = legendEl;
        return legendEl;
    }

    function syncHtmlLegend(chart) {
        if (!chart?.$useHtmlLegend) return;
        const legendEl = ensureLegendContainer(chart);
        if (!legendEl) return;

        const datasets = chart.data?.datasets || [];
        const entries = [];
        datasets.forEach((ds, index) => {
            if (ds?.$optional && !ds.data.some(Number.isFinite)) return;
            if (ds && ds.label != null && String(ds.label).trim() !== '') {
                entries.push({
                    index,
                    label: String(ds.label),
                    color: resolveDatasetColor(ds)
                });
            }
        });

        if (!entries.length) {
            legendEl.hidden = true;
            return;
        }
        legendEl.hidden = false;

        const signature = entries.map(e => `${e.index}|${e.label}|${e.color}`).join(';;');
        if (legendEl.dataset.legendSig !== signature) {
            legendEl.dataset.legendSig = signature;
            const buttons = entries.map(entry => {
                const btn = document.createElement('button');
                btn.type = 'button';
                btn.className = 'chart-legend-item';
                btn.dataset.datasetIndex = String(entry.index);
                btn.style.setProperty('--legend-color', entry.color);

                const dot = document.createElement('span');
                dot.className = 'chart-legend-dot';
                dot.setAttribute('aria-hidden', 'true');

                const labelSpan = document.createElement('span');
                labelSpan.className = 'chart-legend-label';
                labelSpan.textContent = entry.label;

                btn.append(dot, labelSpan);
                btn.addEventListener('click', () => toggleChartDatasetWithFade(chart, entry.index));
                return btn;
            });
            if (chart.$resetZoomBtn) buttons.push(chart.$resetZoomBtn);
            legendEl.replaceChildren(...buttons);
        }

        for (const btn of legendEl.children) {
            const idx = Number(btn.dataset.datasetIndex);
            if (!Number.isInteger(idx)) continue;
            const fade = chart.$legendDatasetFades?.get(idx);
            const isVisible = fade ? fade.targetVisible : chart.isDatasetVisible(idx) && !datasets[idx].$legendHidden;
            btn.classList.toggle('is-hidden', !isVisible);
            btn.setAttribute('aria-pressed', String(isVisible));
        }
    }

    function toggleChartDatasetWithFade(chart, datasetIndex) {
        if (!chart || !Number.isInteger(datasetIndex)) return;
        const keepScale = chart.options.plugins.htmlLegend?.keepScale;
        const dataset = chart.data.datasets[datasetIndex];
        const previous = chart.$legendDatasetFades?.get(datasetIndex);
        if (previous && !keepScale) return;
        const wasVisible = previous?.targetVisible ?? (chart.isDatasetVisible(datasetIndex) && !dataset.$legendHidden);
        const targetVisible = !wasVisible;
        // Keep live series in the axis limits and stream animation even when
        // hidden. A full update here would snap the remaining lines into place.
        if (keepScale) dataset.$legendHidden = !targetVisible;
        if (document.documentElement.classList.contains('perf-mode') || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
            chart.$legendDatasetFades?.delete(datasetIndex);
            if (keepScale) chart.draw();
            else {
                chart.setDatasetVisibility(datasetIndex, targetVisible);
                chart.update('none');
            }
            syncHtmlLegend(chart);
            return;
        }

        if (!keepScale && !wasVisible) chart.setDatasetVisibility(datasetIndex, true);
        chart.$legendDatasetFades = chart.$legendDatasetFades || new Map();
        const initial = previous?.opacity ?? (wasVisible ? 1 : 0);
        chart.$legendDatasetFades.set(datasetIndex, { opacity: initial, targetVisible });
        const fade = chart.$legendDatasetFades.get(datasetIndex);
        syncHtmlLegend(chart);
        if (!keepScale && !wasVisible) chart.update('none');

        const startedAt = performance.now();
        const duration = Math.max(1, 700 * Math.abs(Number(targetVisible) - initial));
        function animateFade(now) {
            if (chart.$legendDatasetFades.get(datasetIndex) !== fade) return;
            if (!chart.canvas) {
                chart.$legendDatasetFades.delete(datasetIndex);
                return;
            }
            const progress = Math.max(0, Math.min(1, (now - startedAt) / duration));
            const eased = progress < 0.5
                ? 4 * progress * progress * progress
                : 1 - Math.pow(-2 * progress + 2, 3) / 2;
            fade.opacity = initial + (Number(targetVisible) - initial) * eased;
            chart.draw();

            if (progress < 1) {
                requestAnimationFrame(animateFade);
                return;
            }

            chart.$legendDatasetFades.delete(datasetIndex);
            if (keepScale) return;
            if (wasVisible) chart.setDatasetVisibility(datasetIndex, false);
            chart.update('none');
            syncHtmlLegend(chart);
        }
        requestAnimationFrame(animateFade);
    }

    const htmlPillLegendPlugin = {
        id: 'html-pill-legend',
        beforeInit(chart) {
            const legendOpts = chart.options?.plugins?.legend;
            const htmlOpts = chart.options?.plugins?.htmlLegend;
            if (legendOpts?.display !== false && htmlOpts?.enabled !== false) {
                chart.$useHtmlLegend = true;
                if (legendOpts) legendOpts.display = false;
            }
        },
        afterUpdate(chart) {
            syncHtmlLegend(chart);
        },
        beforeDestroy(chart) {
            if (chart.$htmlLegendEl) {
                chart.$htmlLegendEl.remove();
                chart.$htmlLegendEl = null;
            }
        }
    };

    const legendDatasetFadePlugin = {
        id: 'legend-dataset-fade',
        beforeDatasetDraw(chart, args) {
            const fade = chart.$legendDatasetFades?.get(args.index);
            if (!fade && chart.data.datasets[args.index].$legendHidden) return false;
            if (!fade) return;
            chart.ctx.save();
            chart.ctx.globalAlpha *= fade.opacity;
        },
        afterDatasetDraw(chart, args) {
            if (chart.$legendDatasetFades?.get(args.index)) chart.ctx.restore();
        }
    };
    // The built-in filler draws area fills in its own beforeDatasetDraw hook; it must run
    // after ours so the gradient fill fades together with the line instead of snapping off.
    const fillerPlugin = window.Chart.registry.plugins.get('filler');
    if (fillerPlugin) window.Chart.unregister(fillerPlugin);
    window.Chart.register(legendDatasetFadePlugin, htmlPillLegendPlugin);
    if (fillerPlugin) window.Chart.register(fillerPlugin);

    window.Chart.defaults.plugins.legend.onClick = (event, item, legend) => {
        toggleChartDatasetWithFade(legend.chart, item.datasetIndex);
    };
    window.syncChartHtmlLegend = syncHtmlLegend;
}

// Export globally to resolve linter unused warnings
window.secureFetch = secureFetch;
window.sseRequest = sseRequest;

// Global Event Delegation setup
document.addEventListener('click', e => {
    const actionEl = e.target.closest('[data-action]');
    if (!actionEl) return;
    const action = actionEl.getAttribute('data-action');
    const event = new CustomEvent(`app:action:${action}`, { bubbles: true, detail: { target: actionEl, originalEvent: e } });
    actionEl.dispatchEvent(event);
});

document.addEventListener('change', e => {
    const actionEl = e.target.closest('[data-action]');
    if (!actionEl) return;
    const action = actionEl.getAttribute('data-action');
    const event = new CustomEvent(`app:change:${action}`, { bubbles: true, detail: { target: actionEl, originalEvent: e } });
    actionEl.dispatchEvent(event);
});

document.addEventListener('keydown', e => {
    const actionEl = e.target.closest('[data-action]');
    if (!actionEl) return;
    
    const action = actionEl.getAttribute('data-action');
    
    // Pass explicit keydown actions
    if (!action.endsWith('-keydown')) {
        // Let native buttons/links handle their own Enter/Space to 'click'
        if (actionEl.tagName === 'BUTTON' || actionEl.tagName === 'A') {
            return;
        }
        // For generic elements acting as buttons, only activate on Enter/Space
        if (actionEl.tagName !== 'INPUT' && actionEl.tagName !== 'TEXTAREA') {
            if (e.key !== 'Enter' && e.key !== ' ') {
                return;
            }
            if (e.key === ' ') e.preventDefault();
        }
    }

    const event = new CustomEvent(`app:action:${action}`, { bubbles: true, detail: { target: actionEl, originalEvent: e } });
    actionEl.dispatchEvent(event);
});


function loadingSkeleton(label = window.I18N?.web_loading || 'Loading') {
    return `<div class="skeleton-lines" role="status" aria-label="${escapeHtml(label)}"></div>`;
}

function escapeHtml(text) {
    const entities = new Map([
        ['&', '&amp;'], ['<', '&lt;'], ['>', '&gt;'], ['\"', '&quot;'], ["'", '&#039;']
    ]);
    return String(text).replace(/[&<>"']/g, character => entities.get(character));
}

function setSafeText(element, text) {
    if (!element) return;
    element.textContent = text;
}

function randomInteger(limit) {
    const UINT32_RANGE = 2 ** 32;
    if (!Number.isSafeInteger(limit) || limit < 1 || limit > UINT32_RANGE) {
        throw new RangeError('Random integer limit must be between 1 and 2^32');
    }
    const values = new Uint32Array(1);
    const cutoff = UINT32_RANGE - (UINT32_RANGE % limit);
    do {
        globalThis.crypto.getRandomValues(values);
    } while (values[0] >= cutoff);
    return values[0] % limit;
}

function randomAnimationFraction() {
    const UINT32_RANGE = 2 ** 32;
    return randomInteger(UINT32_RANGE) / UINT32_RANGE;
}

window.startScrambleAnimation = function(element) {
    if (!element) return;
    if (element.dataset.isScrambling === 'true') return;
    element.dataset.isScrambling = 'true';
    const chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789@#$%&*+?';
    
    let len = parseInt(element.dataset.scrambleLen);
    if (isNaN(len) || len <= 0) {
        len = element.innerText.length > 20 ? 20 : Math.max(element.innerText.length, 5);
    }
    
    element.scrambleInterval = setInterval(() => {
        let currentText = '';
        for (let i = 0; i < len; i++) {
            currentText += chars.charAt(randomInteger(chars.length));
        }
        element.innerText = currentText;
    }, 50);
};

window.animateDecryption = function(element, decryptedContent, duration = 800, uniqueId = null) {
    if (!element) return;
    
    window._animatedDecryptions = window._animatedDecryptions || new Set();
    
    if ((uniqueId && window._animatedDecryptions.has(uniqueId)) || 
        element.dataset.decryptedValue === decryptedContent) {
        window.setSafeHTML(element, decryptedContent);
        if (uniqueId) window._animatedDecryptions.add(uniqueId);
        element.dataset.decryptedValue = decryptedContent;
        return;
    }
    
    if (uniqueId) window._animatedDecryptions.add(uniqueId);
    element.dataset.decryptedValue = decryptedContent;
    
    if (element.scrambleInterval) {
        clearInterval(element.scrambleInterval);
        element.scrambleInterval = null;
        element.dataset.isScrambling = 'false';
    }

    if (element.decryptionInterval) {
        clearInterval(element.decryptionInterval);
    }
    
    const tempDiv = document.createElement('div');
    window.setSafeHTML(tempDiv, decryptedContent);
    const finalText = tempDiv.textContent || '';
    
    if (!finalText) {
        window.setSafeHTML(element, decryptedContent);
        return;
    }
    
    const chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789@#$%&*+?';
    let iterations = 0;
    const maxIterations = 20;
    const frameTime = duration / maxIterations;
    
    element.decryptionInterval = setInterval(() => {
        let currentText = '';
        for (let i = 0; i < finalText.length; i++) {
            if (i < (iterations / maxIterations) * finalText.length) {
                currentText += finalText.charAt(i);
            } else {
                currentText += chars.charAt(randomInteger(chars.length));
            }
        }
        element.innerText = currentText;
        
        iterations++;
        if (iterations > maxIterations) {
            clearInterval(element.decryptionInterval);
            element.decryptionInterval = null;
            window.setSafeHTML(element, decryptedContent);
        }
    }, frameTime);
};

function encryptRequestPayload(dataObj) {
    if (typeof window.WEB_KEY === 'undefined' || !window.WEB_KEY) return dataObj;
    return { d: window.encryptData(JSON.stringify(dataObj)) };
}

function decryptApiResponse(dataObj) {
    if (dataObj && Object.hasOwn(dataObj, 'd')) {
        if (typeof dataObj.d !== 'string' || !dataObj.d.startsWith('fw1:')) {
            throw new Error('Invalid encrypted API response');
        }
        return JSON.parse(window.decryptData(dataObj.d));
    }
    return dataObj;
}

async function secureFetch(url, options = {}) {
    const parsedUrl = new URL(url, window.location.origin);
    if (parsedUrl.origin !== window.location.origin ||
        !['http:', 'https:'].includes(parsedUrl.protocol) ||
        parsedUrl.username || parsedUrl.password) {
        throw new TypeError('secureFetch only supports same-origin HTTP requests without URL credentials.');
    }
    const request = new Request(parsedUrl.href);
    // Keep body/options visible to the panel's CSRF and encryption middleware.
    const response = await window.fetch(request, { ...options, mode: 'same-origin', redirect: 'error' });
    if (response.status === 401 || response.status === 403) {
        if (typeof handleSessionExpired === 'function') {
            handleSessionExpired();
        }
    }
    const originalJson = response.json.bind(response);
    
    response.json = async function() {
        const data = await originalJson();
        return decryptApiResponse(data);
    };
    
    return response;
}

const pendingSSERequests = new Map();

function sseRequest(url, eventName) {
    const key = JSON.stringify([url, eventName]);
    if (pendingSSERequests.has(key)) return pendingSSERequests.get(key);
    const request = new Promise((resolve, reject) => {
        const source = new EventSource(url);
        const timeout = setTimeout(() => {
            source.close();
            reject(new Error('SSE request timed out'));
        }, 15000);
        source.addEventListener(eventName, function(e) {
            clearTimeout(timeout);
            try {
                const data = JSON.parse(e.data);
                const decrypted = decryptApiResponse(data);
                source.close();
                resolve(decrypted);
            } catch (err) {
                console.error(`SSE parse error on ${eventName}:`, err);
                source.close();
                reject(err);
            }
        });
        source.addEventListener('error', function(e) {
            clearTimeout(timeout);
            source.close();
            reject(new Error("SSE Error"));
        });
    }).finally(() => {
        if (pendingSSERequests.get(key) === request) pendingSSERequests.delete(key);
    });
    pendingSSERequests.set(key, request);
    return request;
}

window.__chartRegistry = window.__chartRegistry || {};

function ensureChartZoomRegistered() {
    if (typeof window.Chart === 'undefined' || window.__chartZoomRegistered) return;

    const candidates = [
        window.ChartZoom,
        window.chartjsPluginZoom,
        window['chartjs-plugin-zoom'],
        window.zoomPlugin
    ];

    for (const plugin of candidates) {
        if (!plugin) continue;
        try {
            window.Chart.register(plugin);
            window.__chartZoomRegistered = true;
            break;
        } catch (error) {
            console.debug('Chart zoom plugin registration skipped:', error);
        }
    }
}

function getChartResetLabel() {
    if (typeof window.I18N !== 'undefined') {
        return window.I18N.web_nodes_monitor_filter_reset || window.I18N.web_traffic_reset_no_emoji || 'Сбросить';
    }
    return 'Сбросить';
}

function getChartHintText() {
    return 'Колесо — масштаб, выделение мышью — увеличить область, Shift + перетаскивание — панорама, двойной клик — сброс';
}

function refreshChartZoomState(chart) {
    if (!chart) return { isZoomed: false, freezeUpdates: false, atLiveEdge: true };

    chart.__liveZoomState = chart.__liveZoomState || {};
    const state = chart.__liveZoomState;
    const total = Array.isArray(chart.data?.labels) ? chart.data.labels.length : 0;
    const maxIndex = Math.max(0, total - 1);
    const xScale = chart.scales?.x;

    let min = 0;
    let max = maxIndex;

    if (xScale) {
        const rawMin = Number(xScale.min);
        const rawMax = Number(xScale.max);
        if (Number.isFinite(rawMin)) min = Math.max(0, Math.round(rawMin));
        if (Number.isFinite(rawMax)) max = Math.min(maxIndex, Math.round(rawMax));
    }

    const hasZoom = total > 1 && (min > 0 || max < maxIndex);
    const timeWindow = chart.__chartTimeWindow;
    const isTimeWindow = timeWindow
        && Math.abs(min - timeWindow.min) < 0.01
        && Math.abs(max - timeWindow.max) < 0.01;
    const userZoomed = hasZoom && !isTimeWindow;
    const atLiveEdge = total <= 1 || max >= (maxIndex - 1);
    const visibleRange = Math.max(1, max - min);

    // Remember the visible width only while zoomed; an unzoomed chart must follow the full data range.
    if (!userZoomed) {
        state.liveRangeSize = 0;
    } else if (!state.liveRangeSize || !state.freezeUpdates) {
        state.liveRangeSize = visibleRange;
    }

    state.isZoomed = userZoomed;
    state.atLiveEdge = atLiveEdge;
    state.freezeUpdates = userZoomed && !atLiveEdge;

    const resetBtn = chart.$resetZoomBtn;
    if (resetBtn) {
        resetBtn.classList.toggle('hidden', !userZoomed);
    }

    return state;
}
window.refreshChartZoomState = refreshChartZoomState;

function alignChartToLiveWindow(chart) {
    if (!chart?.options?.scales?.x) return;

    chart.__liveZoomState = chart.__liveZoomState || {};
    const state = chart.__liveZoomState;
    const total = Array.isArray(chart.data?.labels) ? chart.data.labels.length : 0;
    const timeWindow = chart.__chartTimeWindow;
    const zoomLimits = chart.options.plugins?.zoom?.limits?.x;

    if (zoomLimits && total > 1) {
        zoomLimits.min = 0;
        zoomLimits.max = total - 1;
    }

    if (timeWindow && total > 1 && !state.isZoomed) {
        chart.options.scales.x.min = Math.max(0, Math.min(total - 1, timeWindow.min));
        chart.options.scales.x.max = Math.max(chart.options.scales.x.min + 1, Math.min(total - 1, timeWindow.max));
        state.freezeUpdates = false;
        state.atLiveEdge = true;
        return;
    }

    if (!state.liveRangeSize || total <= 1) {
        delete chart.options.scales.x.min;
        delete chart.options.scales.x.max;
        state.freezeUpdates = false;
        state.atLiveEdge = true;
        return;
    }

    const maxIndex = total - 1;
    const liveRangeSize = Math.max(1, Math.min(maxIndex, state.liveRangeSize));

    chart.options.scales.x.min = Math.max(0, maxIndex - liveRangeSize);
    chart.options.scales.x.max = maxIndex;
    state.freezeUpdates = false;
    state.atLiveEdge = true;
}
window.alignChartToLiveWindow = alignChartToLiveWindow;

function chartDataMatchesSnapshot(chart, labels, datasets) {
    const currentLabels = chart.data.labels || [];
    if (currentLabels.length !== labels.length || chart.data.datasets.length !== datasets.length) return false;
    for (let i = 0; i < labels.length; i++) {
        if (!Object.is(currentLabels.at(i), labels.at(i))) return false;
    }
    for (let i = 0; i < datasets.length; i++) {
        const currentData = chart.data.datasets.at(i).data || [];
        const previousData = datasets.at(i);
        if (currentData.length !== previousData.length) return false;
        for (let j = 0; j < previousData.length; j++) {
            if (!Object.is(currentData.at(j), previousData.at(j))) return false;
        }
    }
    return true;
}

// Chart.js normally interpolates by array index. After a rolling snapshot,
// start each point at the previous coordinates of the same measurement.
window.liveSeriesPlugin = {
    id: 'liveSeries',
    beforeUpdate(chart, { mode }) {
        if (mode === 'zoom') {
            chart.stop();
            chart.__zooming = true;
        }
    },
    afterRender(chart) {
        if (!chart.__zooming) return;
        chart.__zooming = false;
        const resume = chart.__resumeStream;
        delete chart.__resumeStream;
        if (resume) queueMicrotask(() => { if (chart.canvas) resume(); });
    },
    resize(chart) {
        // A running stream animation still targets pixels in the old plot.
        // Cancel it before Chart.js lays out the new axes and points.
        chart.stop();
    },
    beforeDatasetsUpdate(chart, { mode }) {
        const previous = chart.__streamPositions;
        if (!previous || (mode !== 'stream' && mode !== 'zoom')) return;
        chart.data.datasets.forEach((dataset, index) => {
            const meta = chart.getDatasetMeta(index);
            const positions = previous[index];
            meta.data.forEach((point, i) => {
                const time = chart.__chartTimeWindow.timestamps[i];
                if (time == null || dataset.data[i] == null) return;
                // Grow a new segment out of the last visible sample. Never
                // bridge a missing measurement or a break in the time axis.
                const old = positions.get(time) ?? positions.get(chart.__chartTimeWindow.timestamps[i - 1]);
                // Chart.js skips points outside the viewport. Never animate a
                // discarded left-hand point across the plot from the right.
                point.x = old?.x ?? meta.xScale.getPixelForValue(i);
                point.y = old?.y ?? meta.yScale.getPixelForValue(dataset.data[i]);
            });
        });
    }
};

function captureSeriesPositions(chart, times) {
    return chart.data.datasets.map((_, index) => {
        const positions = new Map();
        chart.getDatasetMeta(index).data.forEach(({ x, y, skip }, i) => {
            if (!skip && times[i] != null) positions.set(times[i], { x, y });
        });
        return positions;
    });
}

function updateChartWithLiveData(chart, applyData, canvasOrId, animate = true) {
    if (!chart || typeof applyData !== 'function') return false;
    // Let zoom finish before a stream animation can retarget its points.
    if (chart.__zooming) {
        chart.__resumeStream = () => updateChartWithLiveData(chart, applyData, canvasOrId, animate);
        return false;
    }

    chart.__liveZoomState = chart.__liveZoomState || {};
    const state = chart.__liveZoomState;
    state.pendingUpdate = applyData;

    refreshChartZoomState(chart, canvasOrId);
    if (state.freezeUpdates) {
        return false;
    }

    const previousLabels = (chart.data.labels || []).slice();
    const previousDatasets = chart.data.datasets.map(dataset => (dataset.data || []).slice());
    const times = chart.__chartTimeWindow?.timestamps;
    applyData();
    alignChartToLiveWindow(chart);
    const next = chart.__chartTimeWindow?.timestamps;
    const last = times?.at(-1);
    const advance = next?.at(-1) - last;
    const changed = advance > 0 || !chartDataMatchesSnapshot(chart, previousLabels, previousDatasets);
    const motion = !document.documentElement.classList.contains('perf-mode')
        && !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    const slide = motion && advance > 0 && next.includes(last);
    if (slide) {
        chart.__streamPositions = captureSeriesPositions(chart, times);
        chart.options.transitions.stream.animation.duration = Math.min(1900, advance * 950);
        try {
            chart.update('stream');
        } finally {
            delete chart.__streamPositions;
        }
    } else if (changed) {
        chart.update(motion && animate ? undefined : 'none');
    }
    refreshChartZoomState(chart, canvasOrId);
    if (changed) window.syncActiveExpandedChart?.(chart, animate);
    return changed;
}
window.updateChartWithLiveData = updateChartWithLiveData;

function buildInteractiveChartOptions(baseOptions = {}) {
    ensureChartZoomRegistered();
    const perfMode = document.documentElement.classList.contains('perf-mode');

    return {
        ...baseOptions,
        animation: perfMode ? false : baseOptions.animation === false ? {
            duration: 420,
            easing: 'easeOutQuart'
        } : baseOptions.animation,
        transitions: {
            ...(baseOptions.transitions || {}),
            stream: { animation: { duration: 950, easing: 'linear' } },
            zoom: {
                ...(baseOptions.transitions?.zoom || {}),
                animation: {
                    duration: perfMode || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 0 : 360,
                    easing: 'easeOutCubic',
                    ...(baseOptions.transitions?.zoom?.animation || {})
                }
            }
        },
        plugins: {
            ...(baseOptions.plugins || {}),
            zoom: {
                pan: {
                    enabled: true,
                    mode: 'x',
                    modifierKey: 'shift',
                    onPanComplete: ({ chart }) => {
                        window.refreshChartZoomState?.(chart);
                    }
                },
                zoom: {
                    wheel: { enabled: true },
                    pinch: { enabled: true },
                    drag: {
                        enabled: true,
                        backgroundColor: 'rgba(59, 130, 246, 0.10)',
                        borderColor: 'rgba(59, 130, 246, 0.45)',
                        borderWidth: 1
                    },
                    mode: 'x',
                    onZoomComplete: ({ chart }) => {
                        window.refreshChartZoomState?.(chart);
                    }
                },
                limits: {
                    x: { min: 'original', max: 'original', minRange: 2 },
                    y: { min: 'original', max: 'original' }
                }
            }
        }
    };
}
window.buildInteractiveChartOptions = buildInteractiveChartOptions;

function attachChartInteractions(chart, canvasOrId) {
    if (!chart) return;

    const canvas = typeof canvasOrId === 'string' ? document.getElementById(canvasOrId) : canvasOrId;
    if (!canvas) return;

    ensureChartZoomRegistered();

    if (canvas.id) {
        window.__chartRegistry[canvas.id] = chart;
    }

    canvas.title = getChartHintText();

    function applyPendingAndReset() {
        const activeChart = canvas.id ? window.__chartRegistry[canvas.id] : chart;
        if (!activeChart) return;

        const state = activeChart.__liveZoomState || {};
        const times = activeChart.__chartTimeWindow?.timestamps;
        const motion = !document.documentElement.classList.contains('perf-mode')
            && !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
        activeChart.stop();
        try {
            if (times && motion) activeChart.__streamPositions = captureSeriesPositions(activeChart, times);
            if (state.freezeUpdates) state.pendingUpdate?.();
            activeChart.__liveZoomState = {};
            // The original zoom bounds refer to the first snapshot. Resolve
            // the current window before Chart.js parses its scales instead.
            alignChartToLiveWindow(activeChart);
            activeChart.update(motion ? 'zoom' : 'none');
        } finally {
            delete activeChart.__streamPositions;
        }
        window.refreshChartZoomState?.(activeChart, canvas);
    };

    chart.$resetLiveZoom = applyPendingAndReset;
    if (!canvas.dataset.zoomResetBound) {
        canvas.addEventListener('dblclick', () => {
            applyPendingAndReset();
        });

        ['wheel', 'mouseup', 'touchend'].forEach(eventName => {
            canvas.addEventListener(eventName, () => {
                setTimeout(() => {
                    const activeChart = canvas.id ? window.__chartRegistry[canvas.id] : chart;
                    window.refreshChartZoomState?.(activeChart, canvas);
                }, 60);
            }, { passive: true });
        });

        canvas.dataset.zoomResetBound = 'true';
    }

    if (chart.$htmlLegendEl && !chart.$resetZoomBtn) {
        const resetBtn = document.createElement('button');
        resetBtn.type = 'button';
        resetBtn.className = 'chart-legend-item chart-reset-zoom-btn hidden';
        resetBtn.title = getChartResetLabel();
        resetBtn.setAttribute('aria-label', resetBtn.title);
        const icon = createStrokeIcon('M3 11a9 9 0 1 1 2.4 7M3 4v7h7', 'reset-zoom-icon');
        icon.setAttribute('aria-hidden', 'true');
        const label = document.createElement('span');
        label.textContent = resetBtn.title;
        resetBtn.append(icon, label);
        resetBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            applyPendingAndReset();
        });
        chart.$resetZoomBtn = resetBtn;
        chart.$htmlLegendEl.appendChild(resetBtn);
    }

    refreshChartZoomState(chart, canvas);
}
window.attachChartInteractions = attachChartInteractions;

(function patchFetchWithCsrf() {
    if (typeof window.fetch !== 'function' || window.__csrfFetchPatched) return;

    const originalFetch = window.fetch.bind(window);
    window.fetch = function(resource, options = {}) {
        const requestUrl = typeof resource === 'string' ? resource : (resource && resource.url) ? resource.url : '';
        const method = String(options.method || (resource && resource.method) || 'GET').toUpperCase();
        const isMutating = ['POST', 'PUT', 'DELETE'].includes(method);

        if (isMutating && requestUrl) {
            let url = null;
            try {
                url = new URL(requestUrl, window.location.origin);
            } catch {
                url = null;
            }

            if (url && url.origin === window.location.origin && url.pathname.startsWith('/api/')) {
                const headers = new Headers(options.headers || (resource instanceof Request ? resource.headers : undefined));
                const csrfToken = window.getCsrfToken();
                if (csrfToken && !headers.has('X-CSRF-Token')) {
                    headers.set('X-CSRF-Token', csrfToken);
                }
                
                if (options.body && typeof options.body === 'string') {
                    try {
                        const parsedBody = JSON.parse(options.body);
                        options = { ...options, body: JSON.stringify(encryptRequestPayload(parsedBody)) };
                        headers.set('Content-Type', 'application/json');
                    } catch (error) {
                        if (!(error instanceof SyntaxError)) throw error;
                    }
                }
                
                options = { ...options, headers, redirect: 'error' };
                if (!options.credentials) {
                    options.credentials = 'same-origin';
                }
            }
        }

        return originalFetch(resource, options);
    };

    window.__csrfFetchPatched = true;
})();

(function patchResponseJson() {
    if (typeof Response === 'undefined' || window.__jsonParsePatched) return;
    const originalJson = Response.prototype.json;
    Response.prototype.json = async function() {
        try {
            const data = await originalJson.call(this);
            return decryptApiResponse(data);
        } catch (e) {
            if (e instanceof SyntaxError && e.message.includes("Unexpected token")) {
                const friendlyMessage = (typeof window.I18N !== 'undefined' && window.I18N.web_json_parse_error) ? window.I18N.web_json_parse_error : "Ошибка сервера: неверный формат ответа (возможно, сессия истекла или сервер недоступен).";
                const err = new Error(friendlyMessage);
                err.original = e;
                throw err;
            }
            throw e;
        }
    };
    window.__jsonParsePatched = true;
})();

function getResolvedTheme() {
    let t = localStorage.getItem('theme');
    if (!t || t === 'system') {
        return (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) ? 'dark' : 'light';
    }
    return t;
}
window.getResolvedTheme = getResolvedTheme;

let currentTheme = getResolvedTheme();
let latestNotificationTime = Math.floor(Date.now() / 1000);

let sseSource = null;

let connectionTimer = null;
let isSseConnected = false;

let modalCloseTimer = null;
let activeMobileModal = null;
let bodyScrollTop = 0;
let openModalStackCount = 0;
const openModalSet = new Set();

let lazyLoadObserver = null;
let lazyLoadResizeScheduled = false;

function initGlobalLazyLoad() {
    const blocks = document.querySelectorAll('.lazy-block:not(.is-visible)');
    if (window.innerWidth >= 1024) {
        lazyLoadObserver?.disconnect();
        lazyLoadObserver = null;
        return;
    }

    if (!('IntersectionObserver' in window)) {
        blocks.forEach(block => {
            block.classList.add('is-visible');
        });
        return;
    }

    if (!lazyLoadObserver) {
        lazyLoadObserver = new IntersectionObserver((entries, observer) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    entry.target.classList.add('is-visible');
                    observer.unobserve(entry.target);
                }
            });
        }, {
            root: null,
            rootMargin: '0px',
            threshold: 0.1
        });
    }

    blocks.forEach(block => {
        lazyLoadObserver.observe(block);
    });
}
window.initGlobalLazyLoad = initGlobalLazyLoad;

window.addEventListener('resize', () => {
    if (lazyLoadResizeScheduled) return;
    lazyLoadResizeScheduled = true;
    requestAnimationFrame(() => {
        lazyLoadResizeScheduled = false;
        initGlobalLazyLoad();
    });
});

document.addEventListener("DOMContentLoaded", () => {
    initHapticsFeedback();
    initHapticsToggle();
    applyThemeUI(currentTheme);
    if (typeof window.parsePageEmojis === 'function') {
        window.parsePageEmojis();
    } else {
        parsePageEmojis();
    }
    initGlobalLazyLoad();
    initNotifications();
    initSSE();
    initSessionSync();
    initHolidayMood();
    initAddNodeLogic();
    initBrandEasterEgg();
    if (document.getElementById('logsContainer')) {
        if (typeof window.switchLogType === 'function') {
            window.switchLogType('bot');
        }
    }


});

const HAPTIC_RANGE_INTERVAL_MS = 45;
const HAPTIC_LEVELS = ['off', 'light', 'normal', 'strong'];
// Browser durations in ms. Telegram devices use their native impact styles.
const HAPTIC_DURATIONS = {
    press: [0, 9, 18, 32],
    dock: [0, 7, 12, 24],
    toggle: [0, 10, 20, 36],
    release: [0, 6, 12, 24],
    range: [0, 5, 10, 16],
    edge: [0, 9, 16, 28]
};

const HAPTIC_CONTROL_SELECTOR = 'button, a[href], [role="button"], [role="switch"], .ip-copy-btn, input[type="checkbox"], input[type="radio"], input[type="range"]';

function initHapticsFeedback() {
    let active = null;
    let pending = null;
    let lastPointerWasTouch = false;
    let lastRangeControl = null;
    const rangeState = new WeakMap();
    const dockReleases = new WeakMap();
    const options = { capture: true, passive: true };

    function resolve(target) {
        if (!(target instanceof Element)) return null;
        const row = target.closest('[data-haptics-toggle], [data-action="click-alert-toggle"]');
        const label = target.closest('label');
        const control = row?.querySelector('input[type="checkbox"]') ||
            label?.control || target.closest(HAPTIC_CONTROL_SELECTOR);
        if (!control || !control.matches(HAPTIC_CONTROL_SELECTOR) ||
            control.closest(':disabled, [aria-disabled="true"], [inert]')) return null;
        const kind = control.matches('input[type="range"]') ? 'range' :
            control.matches('input[type="checkbox"], input[type="radio"], [role="switch"]') ? 'toggle' : 'button';
        return { control, kind, visual: row || (control.matches('input') ? (label || control) : control) };
    }

    function state(control) {
        return control.matches('input') ? control.checked : control.getAttribute('aria-checked');
    }

    function clear(completed = false) {
        if (!active) return;
        const { visual, dockPressStart } = active;
        active.control.classList.remove('is-control-pressed');
        // Let even a quick tap register visually without delaying the action.
        const remaining = completed && dockPressStart != null ? 80 - (performance.now() - dockPressStart) : 0;
        if (remaining > 0) {
            dockReleases.set(visual, setTimeout(() => {
                visual.classList.remove('is-haptic-pressed');
                dockReleases.delete(visual);
            }, remaining));
        } else {
            visual.classList.remove('is-haptic-pressed');
        }
        active.visual.removeEventListener('pointerleave', active.leave);
        active = null;
    }

    function inside(e) {
        const r = active.bounds;
        return e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom;
    }

    function handlePointerLeave(ev) {
        if (active?.id === ev.pointerId && active.kind !== 'range') clear();
    }

    document.addEventListener('pointerdown', e => {
        pending = null;
        if (!e.isPrimary) return;
        lastPointerWasTouch = e.pointerType === 'touch';
        clear();
        if (e.button !== 0) return;
        const dock = e.target.closest('.app-mobile-dock .dock-item');
        if (!dock && e.pointerType !== 'touch') return;
        const item = resolve(e.target);
        if (!item) return;
        active = { ...item, id: e.pointerId, bounds: item.visual.getBoundingClientRect(),
            before: state(item.control), value: item.control.valueAsNumber, time: -Infinity, leave: handlePointerLeave };
        if (dock) {
            clearTimeout(dockReleases.get(dock));
            active.dockPressStart = performance.now();
        }
        if (item.kind === 'range') {
            lastRangeControl = item.control;
            rangeState.set(item.control, { value: item.control.valueAsNumber, time: -Infinity, pendingHaptic: false });
        }
        item.visual.addEventListener('pointerleave', handlePointerLeave);
        if (item.kind === 'button') item.visual.classList.add('is-haptic-pressed');
        else item.control.classList.add('is-control-pressed');
    }, options);

    document.addEventListener('touchstart', e => {
        lastPointerWasTouch = true;
        const item = resolve(e.target);
        if (item?.kind === 'range') {
            lastRangeControl = item.control;
            if (!rangeState.has(item.control)) {
                rangeState.set(item.control, { value: item.control.valueAsNumber, time: -Infinity, pendingHaptic: false });
            }
        }
    }, options);

    document.addEventListener('pointermove', e => {
        if (active?.id === e.pointerId && active.kind !== 'range' && !inside(e)) clear();
    }, options);
    document.addEventListener('pointerup', e => {
        if (lastRangeControl) {
            const entry = rangeState.get(lastRangeControl);
            if (entry) entry.time = -Infinity;
        }
        if (active?.id !== e.pointerId) return;
        if (active.kind !== 'range' && inside(e) && !e.target.closest('.liquid-switch[data-dragging]')) {
            if (active.dockPressStart != null) {
                // SPA links consume the click before the generic haptic handler.
                clear(true);
                if (e.isTrusted && e.pointerType === 'touch') playHaptic('dock');
                return;
            }
            pending = active;
            const pressEntry = active;
            setTimeout(() => { if (Object.is(pending, pressEntry)) pending = null; }, 700);
        }
        clear();
    }, options);
    document.addEventListener('touchend', () => {
        if (lastRangeControl) {
            const entry = rangeState.get(lastRangeControl);
            if (entry) entry.time = -Infinity;
        }
    }, options);
    document.addEventListener('pointercancel', e => {
        if (active?.id === e.pointerId) clear();
    }, options);
    window.addEventListener('blur', () => { clear(); pending = null; });
    document.addEventListener('visibilitychange', () => {
        if (document.hidden) { clear(); pending = null; }
    });
    document.addEventListener('keydown', () => { pending = null; lastPointerWasTouch = false; }, options);

    document.addEventListener('input', e => {
        if (!e.isTrusted) return;
        const control = e.target;
        if (!(control instanceof Element) || !control.matches('input[type="range"]')) return;
        if (control.closest(':disabled, [aria-disabled="true"], [inert]')) return;
        if (!lastPointerWasTouch && active?.control !== control) return;
        const value = control.valueAsNumber;
        if (Number.isNaN(value)) return;
        const prev = rangeState.get(control);
        if (prev && prev.value === value) return;
        const now = performance.now();
        const edge = value === Number(control.min || 0) || value === Number(control.max || 100);
        if (!edge && prev && now - prev.time < HAPTIC_RANGE_INTERVAL_MS) return;
        lastRangeControl = control;
        const vibrated = playHaptic(edge ? 'edge' : 'range');
        rangeState.set(control, {
            value,
            time: vibrated ? now : (prev ? prev.time : -Infinity),
            pendingHaptic: !vibrated
        });
    }, options);

    document.addEventListener('change', e => {
        const control = e.target;
        if (e.isTrusted && control.matches?.('[data-haptic-level]')) {
            const group = control.dataset.hapticLevel;
            if (!['press', 'toggle', 'range'].includes(group) || !HAPTIC_LEVELS.includes(control.value)) return;
            localStorage.setItem('haptics_' + group, control.value);
            playHaptic(group);
            return;
        }
        if (e.isTrusted && control instanceof Element && control.matches('input[type="range"]')) {
            const prev = rangeState.get(control);
            if (lastPointerWasTouch && prev?.pendingHaptic && !control.closest(':disabled, [aria-disabled="true"], [inert]')) {
                const value = control.valueAsNumber;
                const edge = value === Number(control.min || 0) || value === Number(control.max || 100);
                const vibrated = playHaptic(edge ? 'edge' : 'range');
                prev.pendingHaptic = !vibrated;
                if (vibrated) prev.time = performance.now();
            }
            return;
        }
        if (pending?.kind !== 'toggle' || pending.control !== control ||
            state(control) === pending.before) return;
        pending = null;
        // The master checkbox updates storage in its own change handler.
        setTimeout(() => playToggleHaptic(control), 0);
    }, options);

    document.addEventListener('click', e => {
        const pressEntry = pending;
        if (!pressEntry || !e.isTrusted || e.detail === 0) return;
        const item = resolve(e.target);
        if (!item || item.control !== pressEntry.control) return;
        if (pressEntry.kind === 'button') {
            pending = null;
            setTimeout(() => { if (!e.defaultPrevented) playHaptic('press'); }, 0);
        } else {
            // Run after inline and delegated click handlers, including preventDefault switches.
            setTimeout(() => {
                if (!Object.is(pending, pressEntry)) return;
                if (state(pressEntry.control) !== pressEntry.before) {
                    pending = null;
                    playToggleHaptic(pressEntry.control);
                }
            }, 0);
        }
    }, options);
}

function hapticLevel(group) {
    const value = localStorage.getItem('haptics_' + group);
    return HAPTIC_LEVELS.includes(value) ? value : 'normal';
}

function telegramHaptics() {
    const app = window.Telegram?.WebApp;
    return app?.initData && app.isVersionAtLeast?.('6.1') ? app.HapticFeedback : null;
}

function hapticsSupported() {
    return Boolean(telegramHaptics()) || typeof navigator.vibrate === 'function';
}

function playToggleHaptic(control) {
    playHaptic(control.matches(':checked, [aria-checked="true"]') ? 'toggle' : 'release');
}

function playHaptic(kind) {
    const group = { dock: 'press', release: 'toggle', edge: 'range' }[kind] || kind;
    try {
        if (localStorage.getItem('haptics_enabled') === 'false') return false;
        const level = HAPTIC_LEVELS.indexOf(hapticLevel(group));
        if (!level) return false;
        const native = telegramHaptics();
        if (native) {
            const subtle = kind === 'release' || kind === 'dock' || kind === 'range';
            const styles = subtle ? ['soft', 'light', 'medium'] : ['light', 'medium', 'heavy'];
            native.impactOccurred(styles[level - 1]);
            return true;
        }
        return typeof navigator.vibrate === 'function' && navigator.vibrate(HAPTIC_DURATIONS[kind][level]) !== false;
    } catch (error) {
        console.debug('Haptic feedback unavailable:', error);
        return false;
    }
}

function initHapticsToggle() {
    updateHapticsUI();
    // The login page loads the SDK. Restore it after navigation inside a Mini App only.
    if (window.Telegram?.WebApp || document.querySelector('script[src*="telegram-web-app.js"]')) return;
    try {
        const params = JSON.parse(sessionStorage.getItem('__telegram__initParams'));
        if (!params?.tgWebAppData && !location.hash.includes('tgWebAppData=')) return;
        const sdk = document.createElement('script');
        sdk.src = '/static/vendor/telegram-web-app.js';
        sdk.onload = updateHapticsUI;
        document.head.appendChild(sdk);
    } catch (error) {
        console.debug('Telegram haptics unavailable:', error);
    }
}

function toggleHaptics() {
    if (!hapticsSupported()) {
        updateHapticsUI();
        if (window.showToast) window.showToast(window.I18N.web_haptics_unsupported);
        return;
    }
    const currentState = localStorage.getItem('haptics_enabled') !== 'false';
    localStorage.setItem('haptics_enabled', currentState ? 'false' : 'true');
    updateHapticsUI();
    if (!currentState) {

        const msgOn = (typeof window.I18N !== 'undefined' && window.I18N.web_haptics_on) ? window.I18N.web_haptics_on : "Haptics: ON";
        if (window.showToast) window.showToast(msgOn);
    } else {
        const msgOff = (typeof window.I18N !== 'undefined' && window.I18N.web_haptics_off) ? window.I18N.web_haptics_off : "Haptics: OFF";
        if (window.showToast) window.showToast(msgOff);
    }
}

function updateHapticsUI() {
    const isSupported = hapticsSupported();
    const isEnabled = isSupported && localStorage.getItem('haptics_enabled') !== 'false';
    
    document.querySelectorAll('[data-haptic-options]').forEach(options => {
        options.hidden = !isEnabled;
        options.querySelectorAll('[data-haptic-level]').forEach(select => {
            select.value = hapticLevel(select.dataset.hapticLevel);
        });
    });

    document.querySelectorAll('#mHapticsCheckbox, .mHapticsCheckbox').forEach(checkbox => {
        checkbox.checked = isEnabled;
        checkbox.disabled = !isSupported;
    });

    document.querySelectorAll('[data-haptics-toggle]').forEach(row => {
        row.setAttribute('aria-disabled', String(!isSupported));
        row.style.opacity = isSupported ? '' : '0.5';
        row.style.cursor = isSupported ? '' : 'not-allowed';
        row.querySelector('label').style.cursor = 'inherit';
        const status = row.querySelector('[data-haptics-unsupported]');
        status.hidden = isSupported;
        status.textContent = window.I18N.web_haptics_unsupported;
    });
    
    const track = document.getElementById('mHapticsTrack');
    const thumb = document.getElementById('mHapticsThumb');
    if (track && thumb) {
        if (isEnabled) {
            track.classList.replace('bg-gray-200', 'bg-green-500');
            track.classList.replace('dark:bg-gray-700', 'dark:bg-green-500');
            thumb.style.transform = 'translateX(20px)';
        } else {
            track.classList.replace('bg-green-500', 'bg-gray-200');
            track.classList.replace('dark:bg-green-500', 'dark:bg-gray-700');
            thumb.style.transform = 'translateX(0px)';
        }
    }

    const statusText = document.getElementById('mobileHapticsStatus');
    if (statusText) {
        statusText.innerText = !isSupported ? window.I18N.web_haptics_unsupported : isEnabled ? (window.I18N?.web_on || 'Вкл') : (window.I18N?.web_off || 'Выкл');
        statusText.className = isEnabled ? 'text-xs font-bold uppercase text-green-500' : 'text-xs font-bold uppercase text-gray-500';
    }
}

function styleTitleSymbols(root) {
    if (!root || typeof root === 'string') return;
    const titles = Array.from(root.querySelectorAll?.('.bg-clip-text') || []);
    if (root.matches?.('.bg-clip-text')) titles.unshift(root);
    function wrapTitleSymbol(node) {
        if (node.nodeType === 3) {
            if (!node.textContent.includes('☁')) return;
            const fragment = document.createDocumentFragment();
            node.textContent.split(/(\u2601[\uFE0E\uFE0F]?)/u).forEach(part => {
                if (!part) return;
                if (part.startsWith('☁')) {
                    const symbol = document.createElement('span');
                    symbol.className = 'gradient-symbol';
                    symbol.textContent = '\u2601\uFE0E';
                    fragment.appendChild(symbol);
                } else {
                    fragment.appendChild(document.createTextNode(part));
                }
            });
            node.replaceWith(fragment);
        } else if (node.nodeType === 1 && !node.classList.contains('gradient-symbol')) {
            Array.from(node.childNodes).forEach(wrapTitleSymbol);
        }
    }
    titles.forEach(title => {
        Array.from(title.childNodes).forEach(wrapTitleSymbol);
    });
}

function parsePageEmojis(element) {
    styleTitleSymbols(element || document.body);
}

function replaceEmojisWithFlagsHTML(text) {
    if (!text) return text;
    return text.replace(/[\u{1F1E6}-\u{1F1FF}]{2}/gu, '<span class="country-flag">$&</span>');
}
window.replaceEmojisWithFlagsHTML = replaceEmojisWithFlagsHTML;

// --- Node detail modals: flag-as-icon, fluid font scale, fit-to-width text, chart fonts ---

function splitNodeFlag(rawName) {
    const text = String(rawName || '');
    const m = /\uD83C[\uDDE6-\uDDFF]\uD83C[\uDDE6-\uDDFF]/.exec(text);
    if (!m) return { code: null, name: text };
    const code = String.fromCharCode(
        m[0].codePointAt(0) - 0x1F1E6 + 97,
        m[0].codePointAt(2) - 0x1F1E6 + 97
    );
    const rest = (text.slice(0, m.index) + ' ' + text.slice(m.index + m[0].length)).replace(/\s{2,}/g, ' ').trim();
    return { code, name: rest || code.toUpperCase() };
}
window.splitNodeFlag = splitNodeFlag;

function setNodeIconFlag(iconBox, code) {
    if (!iconBox) return;
    const svg = iconBox.querySelector('svg');
    let flag = iconBox.querySelector('.nm-flag-icon');
    if (!code) {
        flag?.remove();
        if (svg) svg.style.display = '';
        return;
    }
    if (!flag) {
        flag = document.createElement('span');
        flag.className = 'nm-flag-icon';
        iconBox.appendChild(flag);
    }
    flag.textContent = String.fromCodePoint(...Array.from(code, char => char.charCodeAt(0) - 97 + 0x1F1E6));
    if (svg) svg.style.display = 'none';
}

function appendTextWithFlags(parent, text) {
    parent.appendChild(document.createTextNode(String(text ?? '')));
}

function renderNodeModalTitle(titleEl, rawName) {
    if (!titleEl) return;
    const { code, name } = splitNodeFlag(rawName);
    const temp = titleEl.cloneNode(false);
    appendTextWithFlags(temp, name);
    if (!updateDOM(titleEl, temp)) titleEl.replaceChildren(...Array.from(temp.childNodes));
    if (typeof parsePageEmojis === 'function') parsePageEmojis(titleEl);
    titleEl.dataset.rawName = String(rawName || '');
    titleEl.title = name;
    const header = titleEl.closest('#nodeModal > div > div, #nodeDetailModal > div > div');
    setNodeIconFlag(header?.firstElementChild?.firstElementChild, code);
}
window.renderNodeModalTitle = renderNodeModalTitle;

const NM_FIT_MIN = { title: 11, value: 9, row: 9 };

function nmFitEl(el) {
    el.style.fontSize = '';
    if (!el.clientWidth) return;
    let size = parseFloat(getComputedStyle(el).fontSize);
    const min = NM_FIT_MIN[el.dataset.nmFit] || 9;
    for (let i = 0; i < 4 && size > min && el.scrollWidth > el.clientWidth + 0.5; i++) {
        size = Math.max(min, size * el.clientWidth / el.scrollWidth - 0.1);
        el.style.fontSize = size + 'px';
    }
}

function initNodeModalScaling() {
    ['nodeModal', 'nodeDetailModal'].forEach((id) => {
        const card = document.getElementById(id)?.firstElementChild;
        if (!card || card.dataset.nmInit) return;
        card.dataset.nmInit = '1';

        function mark(selector, kind) { card.querySelectorAll(selector).forEach(function(el) { el.dataset.nmFit = kind; }); }
        mark('#modalNodeName, #modalNodeTitle', 'title');
        mark('#modalNodeUptime, #modalNodeRam, #modalNodeDisk, #modalNodeTraffic, #modalUptime, #modalCpu, #modalRam, #modalDisk', 'value');
        const ip = card.querySelector('#modalNodeIp');
        if (ip?.parentElement) ip.parentElement.dataset.nmFit = 'row';

        // Let the title shrink instead of pushing/wrapping inside the header.
        const title = card.querySelector('[data-nm-fit="title"]');
        for (let el = title?.parentElement; el && el.parentElement !== card; el = el.parentElement) {
            el.style.minWidth = '0';
        }

        function fitAll() { card.querySelectorAll('[data-nm-fit]').forEach(nmFitEl); }
        let raf = 0;
        function schedule() {
            cancelAnimationFrame(raf);
            raf = requestAnimationFrame(fitAll);
        }

        let lastWidth = 0;
        new ResizeObserver(() => {
            const w = card.clientWidth;
            if (!w || w === lastWidth) return;
            lastWidth = w;
            card.style.setProperty('--nm-s', Math.min(1, Math.max(0.8, w / 560)).toFixed(3));
            schedule();
        }).observe(card);

        new MutationObserver(schedule).observe(card, { childList: true, characterData: true, subtree: true });
    });
}
document.addEventListener('DOMContentLoaded', initNodeModalScaling);

if (typeof window.Chart !== 'undefined') {
    window.Chart.register({
        id: 'nodeModalChartFonts',
        beforeUpdate(chart) {
            if (!chart.canvas || !chart.canvas.closest('#nodeModal, #nodeDetailModal')) return;
            const w = chart.width || chart.canvas.clientWidth;
            if (!w) return;
            const size = Math.max(8, Math.min(12, Math.round(w / 32)));
            try {
                const opts = chart.options;
                Object.entries(opts.scales || {}).forEach(([axis, scale]) => {
                    if (!scale.ticks) return;
                    scale.ticks.font = { size };
                    if (axis === 'x') {
                        scale.ticks.display = w >= 340;
                        scale.ticks.maxTicksLimit = Math.max(2, Math.min(6, Math.floor(w / 90)));
                    }
                });
                const legendLabels = opts.plugins?.legend?.labels;
                if (legendLabels) legendLabels.font = { size };
            } catch (error) {
                console.debug('nodeModalChartFonts skipped:', error);
            }
        }
    });
}

function updateDOM(oldNode, newNode) {
    if (!oldNode || !newNode) return false;
    if (oldNode.nodeType !== newNode.nodeType) return false;
    if (oldNode.nodeType === 3) { // Node.TEXT_NODE
        if (oldNode.textContent !== newNode.textContent) oldNode.textContent = newNode.textContent;
        return true;
    }
    if (oldNode.nodeName !== newNode.nodeName) return false;
    if (oldNode.matches?.('.ip-address-toggle[data-ip-key]') && newNode.matches?.('.ip-address-toggle[data-ip-key]')) {
        updateIpBadge(oldNode, ipBadgeState(newNode.dataset.ipv4, newNode.dataset.ipv6, newNode.dataset.ipKey));
        return true;
    }
    
    if (newNode.attributes) {
        for (let i = 0; i < newNode.attributes.length; i++) {
            const attr = newNode.attributes.item(i);
            if (oldNode.getAttribute(attr.name) !== attr.value) {
                oldNode.setAttribute(attr.name, attr.value);
            }
        }
    }
    if (oldNode.attributes) {
        for (let i = oldNode.attributes.length - 1; i >= 0; i--) {
            const attr = oldNode.attributes.item(i);
            if (!newNode.hasAttribute(attr.name)) {
                oldNode.removeAttribute(attr.name);
            }
        }
    }
    
    if (oldNode.nodeName === 'INPUT' && (oldNode.type === 'checkbox' || oldNode.type === 'radio')) {
        if (oldNode.checked !== newNode.hasAttribute('checked')) {
            oldNode.checked = newNode.hasAttribute('checked');
        }
    }
    
    if (oldNode.childNodes.length !== newNode.childNodes.length) return false;
    for (let i = 0; i < oldNode.childNodes.length; i++) {
        if (!updateDOM(oldNode.childNodes.item(i), newNode.childNodes.item(i))) return false;
    }
    return true;
}

async function setLanguage(lang) {
    try {
        await fetch('/api/settings/language', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                lang: lang
            })
        });
        window.location.reload();
    } catch (error) {
        console.error(error);
    }
}
window.setLanguage = setLanguage;

function copyToken(el) {
    copyTextToClipboard(document.getElementById('modalToken').innerText);
}

function copyTextToClipboard(text) {
    if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(showCopyFeedback);
    } else {
        const t = document.createElement("textarea");
        t.value = text;
        t.style.position = "fixed";
        document.body.appendChild(t);
        t.focus();
        t.select();
        try {
            document.execCommand('copy');
            showCopyFeedback();
        } catch { }
        document.body.removeChild(t);
    }
}
window.copyTextToClipboard = copyTextToClipboard;

function showCopyFeedback() {
    if (window.showToast) window.showToast((typeof window.I18N !== 'undefined' && window.I18N.web_copied) ? window.I18N.web_copied : "Copied!", "success");
}
window.copyToken = copyToken;

function copyIpWithFeedback(ip, triggerEl, event) {
    if (event) {
        event.stopPropagation();
        if (event.stopImmediatePropagation) event.stopImmediatePropagation();
        if (event.preventDefault) event.preventDefault();
    }
    const cleanIp = (ip || '').trim();
    if (!cleanIp || cleanIp === '-' || cleanIp === 'n/a' || cleanIp === 'Unknown' || cleanIp === '...') return;

    copyTextToClipboard(cleanIp);

    const btn = triggerEl ? (triggerEl.closest('.ip-copy-btn') || triggerEl.querySelector?.('.ip-copy-btn') || triggerEl) : null;
    const iconSvg = btn ? (btn.querySelector('.ip-copy-icon') || (btn.classList && btn.classList.contains('ip-copy-icon') ? btn : null)) : null;

    if (iconSvg && !btn._isCopying) {
        btn._isCopying = true;
        const originalNodes = Array.from(iconSvg.childNodes).map(n => n.cloneNode(true));
        const originalClass = iconSvg.getAttribute('class') || '';

        // Checkmark path
        const checkPath = document.createElementNS('http://www.w3.org/2000/svg', 'path');
        checkPath.setAttribute('stroke-linecap', 'round');
        checkPath.setAttribute('stroke-linejoin', 'round');
        checkPath.setAttribute('stroke-width', '2.5');
        checkPath.setAttribute('d', 'M5 13l4 4L19 7');

        iconSvg.replaceChildren(checkPath);
        iconSvg.setAttribute('class', originalClass + ' text-emerald-500 dark:text-emerald-400 scale-110');

        setTimeout(() => {
            iconSvg.replaceChildren(...originalNodes);
            iconSvg.setAttribute('class', originalClass);
            btn._isCopying = false;
        }, 1500);
    }
}
window.copyIpWithFeedback = copyIpWithFeedback;

function isTouchDeviceOrEvent(e) {
    if (e && (e.pointerType === 'touch' || e.pointerType === 'pen')) return true;
    if (window.matchMedia && (window.matchMedia('(pointer: coarse)').matches || window.matchMedia('(hover: none)').matches)) return true;
    if ('ontouchstart' in window || navigator.maxTouchPoints > 0) return true;
    return false;
}

const ipFamilySelections = new Map();

function readIpFamily(key) {
    try {
        const saved = sessionStorage.getItem('ip-family:' + key);
        if (saved === '4' || saved === '6') return saved;
    } catch {}
    return ipFamilySelections.get(key) || '4';
}

function ipBadgeState(ipv4, ipv6, key) {
    const family = readIpFamily(key) === '6' && ipv6 ? '6' : (ipv4 || !ipv6 ? '4' : '6');
    return { ipv4: ipv4 || '', ipv6: ipv6 || '', key, family, ip: (family === '6' ? ipv6 : ipv4) || '-' };
}

function resolveBadgeAddress(value) {
    return value ? String(window.decryptData(value) || '') : '';
}

function nodeIpBadgeState(node) {
    const stats = node.stats || {};
    const primary = resolveBadgeAddress(node.ip);
    const ipv4 = resolveBadgeAddress(node.ipv4 || stats.ipv4 || stats.external_ip) || (primary.includes('.') && !primary.includes(':') ? primary : '');
    const ipv6 = resolveBadgeAddress(node.ipv6 || stats.ipv6) || (primary.includes(':') ? primary : '');
    return ipBadgeState(ipv4, ipv6, 'node:' + node.id);
}

function updateIpBadge(container, state) {
    if (!container) return;
    Object.assign(container.dataset, { ipv4: state.ipv4, ipv6: state.ipv6, ipKey: state.key, ipFamily: state.family, ipSwitch: String(Boolean(state.ipv4 && state.ipv6)) });
    container.setAttribute('data-copy-ip', state.ip);
    container.classList.add('ip-address-toggle', 'ip-copy-container');
    const text = container.querySelector('.ip-copy-text');
    if (text) {
        const content = escapeHtml(state.ip);
        // Repeated metric updates must not interrupt an ongoing reveal.
        if (text.dataset.decryptedValue !== content) {
            if (text.decryptionInterval) clearInterval(text.decryptionInterval);
            if (text.scrambleInterval) clearInterval(text.scrambleInterval);
            text.decryptionInterval = null;
            text.scrambleInterval = null;
            text.dataset.isScrambling = 'false';
            if (state.ip === '-' || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
                text.textContent = state.ip;
                text.dataset.decryptedValue = content;
            } else {
                text.textContent = '•'.repeat(state.ip.length);
                window.animateDecryption(text, content, 800, 'ip:' + state.key + ':' + state.ip);
            }
        }
        text.title = state.ip;
    }
    const label = container.querySelector('.ip-family-label');
    if (label) label.textContent = 'IPv' + state.family;
    const copy = container.querySelector('.ip-copy-btn');
    if (copy) copy.setAttribute('data-ip', state.ip === '-' ? '' : state.ip);
    if (state.ipv4 && state.ipv6) {
        container.setAttribute('role', 'button');
        container.setAttribute('tabindex', '0');
        container.setAttribute('aria-label', 'IPv' + state.family + ': ' + state.ip + ' — IPv4 / IPv6');
    } else {
        container.removeAttribute('role');
        container.removeAttribute('tabindex');
        container.removeAttribute('aria-label');
    }
}

function toggleIpBadge(container) {
    if (!container.dataset.ipv4 || !container.dataset.ipv6) return;
    const family = container.dataset.ipFamily === '6' ? '4' : '6';
    const key = container.dataset.ipKey;
    ipFamilySelections.set(key, family);
    try { sessionStorage.setItem('ip-family:' + key, family); } catch {}
    document.querySelectorAll('[data-ip-key]').forEach(badge => {
        if (badge.dataset.ipKey === key) updateIpBadge(badge, ipBadgeState(badge.dataset.ipv4, badge.dataset.ipv6, key));
    });
}

function renderNodeIpBadge(node) {
    const state = nodeIpBadgeState(node);
    const dual = Boolean(state.ipv4 && state.ipv6);
    const copyLabel = escapeHtml(window.I18N?.web_copy_ip || 'Copy IP');
    return `<div class="ip-copy-container ip-address-toggle inline-flex items-center gap-1 min-w-0 max-w-full" data-ip-key="${escapeHtml(state.key)}" data-ipv4="${escapeHtml(state.ipv4)}" data-ipv6="${escapeHtml(state.ipv6)}" data-ip-family="${state.family}" data-ip-switch="${dual}" data-copy-ip="${escapeHtml(state.ip)}" ${dual ? 'role="button" tabindex="0"' : ''}>
        <span class="ip-family-label text-[9px] text-gray-400">IPv${state.family}</span>
        <span data-ref="ip" class="ip-copy-text font-mono text-xs text-gray-500 dark:text-gray-400 select-all" title="${escapeHtml(state.ip)}">${escapeHtml(state.ip)}</span>
        <button type="button" class="ip-copy-btn p-0.5 text-gray-400 hover:text-blue-500 rounded flex-shrink-0" data-action="copy-ip" data-ip="${escapeHtml(state.ip === '-' ? '' : state.ip)}" aria-label="${copyLabel}" title="${copyLabel}"><svg class="w-3.5 h-3.5 ip-copy-icon" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" /></svg></button>
    </div>`;
}
window.renderNodeIpBadge = renderNodeIpBadge;

window.initializeIpBadges = function(root) {
    root.querySelectorAll('.ip-address-toggle[data-ip-key]').forEach(badge => {
        updateIpBadge(badge, ipBadgeState(badge.dataset.ipv4, badge.dataset.ipv6, badge.dataset.ipKey));
    });
};

document.addEventListener('keydown', event => {
    const badge = event.target.closest?.('[data-ip-switch="true"]');
    if (badge && event.target === badge && (event.key === 'Enter' || event.key === ' ')) {
        event.preventDefault();
        event.stopImmediatePropagation();
        toggleIpBadge(badge);
    }
}, true);

document.addEventListener('app:action:agent-ip-details', () => window.openAgentIpsModal?.());


// Global Capture delegation for Copying IP (works across desktop click and touchscreen tap)
document.addEventListener('click', e => {
    // 1. Explicit Copy Button Click
    const btn = e.target.closest('.ip-copy-btn, [data-action="copy-ip"]');
    if (btn) {
        e.stopPropagation();
        if (e.stopImmediatePropagation) e.stopImmediatePropagation();
        if (e.preventDefault) e.preventDefault();
        const container = btn.closest('.ip-copy-container');
        const ip = btn.getAttribute('data-ip') || 
                   (container && container.getAttribute('data-copy-ip')) || 
                   (container && container.querySelector('.ip-copy-text')?.textContent.trim()) || 
                   '';
        if (ip) {
            copyIpWithFeedback(ip, btn, e);
        }
        return;
    }

    if (e.target.closest('[data-action="agent-ip-details"]')) return;
    const familyBadge = e.target.closest('[data-ip-switch="true"]');
    if (familyBadge) {
        e.preventDefault();
        e.stopImmediatePropagation();
        toggleIpBadge(familyBadge);
        return;
    }

    // 2. Touch screen tap on IP text or container (tablets, phones)
    const textOrContainer = e.target.closest('.ip-copy-text, .ip-copy-container');
    if (textOrContainer && isTouchDeviceOrEvent(e)) {
        e.stopPropagation();
        if (e.stopImmediatePropagation) e.stopImmediatePropagation();
        if (e.preventDefault) e.preventDefault();
        const container = textOrContainer.closest('.ip-copy-container') || textOrContainer;
        const textEl = container.querySelector('.ip-copy-text') || textOrContainer;
        const ip = container.getAttribute('data-copy-ip') || textEl.textContent.trim();
        const btnEl = container.querySelector('.ip-copy-btn');
        if (ip) {
            copyIpWithFeedback(ip, btnEl, e);
        }
        return;
    }
}, true);

document.addEventListener('app:action:copy-ip', e => {
    e.detail.originalEvent?.stopPropagation();
    const btn = e.detail.target;
    const container = btn.closest('.ip-copy-container');
    const ip = btn.getAttribute('data-ip') || 
               (container && container.getAttribute('data-copy-ip')) || 
               (container && container.querySelector('.ip-copy-text')?.textContent.trim()) || 
               '';
    if (ip) {
        copyIpWithFeedback(ip, btn, e.detail.originalEvent);
    }
});

let toastContainer = null;

function getToastContainer() {
    if (!toastContainer) {
        toastContainer = document.createElement('div');
        toastContainer.id = 'appToastContainer';
        toastContainer.className = 'app-toast-container fixed bottom-4 right-4 z-[9999] flex flex-col items-end gap-2 pointer-events-none max-w-[calc(100vw-2rem)]';
        document.body.appendChild(toastContainer);
    }
    return toastContainer;
}

function appendNotificationLine(parent, line, withFlags) {
    if (withFlags) {
        appendTextWithFlags(parent, line);
    } else {
        parent.appendChild(document.createTextNode(line));
    }
}

function appendNotificationNodes(parent, text, withFlags = false) {
    const str = String(text ?? '');
    const boldRegex = /<b>([\s\S]*?)<\/b>/gi;
    function appendPlain(chunk) {
        const lines = chunk.split('\n');
        lines.forEach((line, idx) => {
            if (idx > 0) parent.appendChild(document.createElement('br'));
            if (line) appendNotificationLine(parent, line, withFlags);
        });
    }
    let lastIndex = 0;
    for (const match of str.matchAll(boldRegex)) {
        if (match.index > lastIndex) {
            appendPlain(str.slice(lastIndex, match.index));
        }
        const b = document.createElement('b');
        appendNotificationLine(b, match[1], withFlags);
        parent.appendChild(b);
        lastIndex = match.index + match[0].length;
    }
    if (lastIndex < str.length) {
        appendPlain(str.slice(lastIndex));
    }
}

function createStrokeIcon(pathD, svgClass) {
    const svgNS = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(svgNS, 'svg');
    svg.setAttribute('class', svgClass);
    svg.setAttribute('fill', 'none');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('stroke', 'currentColor');
    const path = document.createElementNS(svgNS, 'path');
    path.setAttribute('stroke-linecap', 'round');
    path.setAttribute('stroke-linejoin', 'round');
    path.setAttribute('stroke-width', '2');
    path.setAttribute('d', pathD);
    svg.appendChild(path);
    return svg;
}

// Event fields are untrusted. Keep them as text, including process and node names.
function noticeText(ru, en) {
    return document.documentElement.lang === 'ru' ? ru : en;
}

function noticeElement(tag, cls, text) {
    const element = document.createElement(tag);
    element.className = cls;
    if (text != null) element.textContent = text;
    return element;
}

function noticeIcon(tone, symbol) {
    const paths = {
        terminal: 'M4 5l7 7-7 7m9 0h7',
        shield: 'M12 2l9 4v6q-1 6-9 10-8-4-9-10V6zM9 12h6',
        update: 'M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4',
        success: 'M4 12l5 5L20 6',
        warning: 'M12 3L2 21h20L12 3zm0 6v5m0 3v.1',
        error: 'M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0m9-4v5m0 3v.1',
        info: 'M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0m9 4v-5m0-3v.1',
    };
    const icon = noticeElement('span', 'notice-icon');
    icon.setAttribute('aria-hidden', 'true');
    icon.append(createStrokeIcon(paths[symbol] || paths[tone] || paths.info, 'notice-svg'));
    return icon;
}

function noticePair(label, value) {
    const row = noticeElement('div', 'notice-pair', label);
    row.append(noticeElement('span', 'notice-value', value));
    return row;
}

function noticeClock(value) {
    const match = String(value || '').trim().match(/^(\d{2}:\d{2})(:\d{2})?\s*\(?(?:GMT|UTC)([+-]\d{1,2})?(?::?(\d{2}))?\)?$/);
    if (!match) return null;
    const [, minute, seconds = '', hours = '0', minutes = '00'] = match;
    const offset = Number.parseInt(hours, 10) * 60 + (hours.startsWith('-') ? -1 : 1) * Number(minutes);
    return {minute, clock: minute + seconds, offset};
}

function noticeEventTime(data, login) {
    const tr = noticeText;
    const label = login ? tr('Время входа', 'Login time') : tr('Время блокировки', 'Block time');
    const second = data.node_time || data.ip_time;
    const server = noticeClock(data.server_time);
    const other = noticeClock(second);
    // IP time is minute-precision. Node time can include an independent timestamp.
    const same = server && other && server.offset === other.offset &&
        (data.node_time ? server.clock === other.clock : server.minute === other.minute);
    if (!second || !data.server_time || same) return noticePair(label, data.server_time || second);

    const source = tr('Сервер', 'Server');
    const location = data.node_time ? tr('Нода', 'Node') : tr('По IP', 'IP time');
    const details = noticeElement('details', 'notice-clocks');
    const summary = noticeElement('summary', 'notice-pair');
    summary.append(noticeElement('span', 'notice-clock-label', label));
    for (const [name, time] of [[source, server?.clock || data.server_time], [location, other?.clock || second]]) {
        const part = noticeElement('span', '', name + ' ');
        part.append(noticeElement('span', 'notice-value', time));
        summary.append(part);
    }
    details.append(summary, noticePair(source, data.server_time), noticePair(location, second));
    return details;
}

function noticeDetails(label) {
    const details = noticeElement('details', 'notice-details');
    details.append(noticeElement('summary', '', label));
    return details;
}

function noticePercent(value) {
    return Number(value).toLocaleString(noticeText('ru', 'en'), {maximumFractionDigits: 1}) + '%';
}

function metricName(m) {
    return m.metric === 'disk' ? noticeText('Диск', 'Disk') : m.metric.toUpperCase();
}

function metricView(m) {
    const tr = noticeText;
    const block = noticeElement('div', 'notice-metric');
    const normal = m.state === 'normal';
    block.dataset.tone = normal ? 'success' : m.state === 'repeat' ? 'error' : 'warning';
    const threshold = normal ? '' : tr(' · порог ', ' · limit ') + noticePercent(m.threshold);
    block.append(noticePair(metricName(m) + threshold, noticePercent(m.usage)));
    const meter = noticeElement('div', 'notice-meter');
    const fill = noticeElement('div', 'notice-fill');
    const width = value => Math.min(100, Math.max(0, Number(value))) + '%';
    fill.style.width = width(m.usage);
    meter.append(fill);
    if (!normal) {
        const mark = noticeElement('span', 'notice-mark');
        mark.style.left = width(m.threshold);
        meter.append(mark);
    }
    block.append(meter);
    if (normal || m.metric === 'disk') return block;
    // The agent supplies bullet lines, nodes supply comma-separated "name (n%)".
    const rows = String(m.processes || '').replace(/<\/?b>/g, '').split(/\n|,\s+/)
        .map(line => line.match(/^(?:•\s*)?(.+?)(?::\s+|\s+\()([\d.]+)%\)?$/)).filter(Boolean);
    if (!rows.length) {
        block.append(noticeElement('div', 'notice-sub', tr('Нет данных о процессах', 'No process data')));
        return block;
    }
    const list = noticeDetails(tr('Процессы · % от ', 'Processes · % of ') + metricName(m));
    list.open = true;
    const extra = rows.length > 3 ? noticeDetails(tr('Ещё ', 'More · ') + (rows.length - 3)) : null;
    rows.forEach(([, name, value], i) => (i < 3 ? list : extra).append(noticePair(name, noticePercent(value))));
    if (extra) list.append(extra);
    block.append(list);
    return block;
}

function noticeModel(n) {
    const d = n.data;
    const tr = noticeText;
    if (!d) return null;
    if (n.type === 'logins' || n.type === 'node_logins' || n.type === 'bans') {
        const login = n.type !== 'bans';
        const ip = [d.flag, d.ip].filter(Boolean).join(' ');
        const method = d.method_key === 'auth_method_key' ? tr('По ключу', 'Public key')
            : d.method_key === 'auth_method_password' ? tr('По паролю', 'Password') : tr('Неизвестно', 'Unknown');
        return {
            title: login ? tr('Вход по SSH', 'SSH login') : tr('Fail2Ban заблокировал IP', 'Fail2Ban blocked IP'),
            tone: login ? 'info' : 'warning', icon: login ? 'terminal' : 'shield',
            summary: login ? [d.user, method, ip].join(' · ') : ip,
            body(el) {
                if (login) el.append(noticePair(tr('Пользователь', 'User'), d.user), noticePair(tr('Способ входа', 'Method'), method));
                el.append(noticePair('IP', ip));
                el.append(noticeEventTime(d, login));
            }
        };
    }
    if (n.type === 'downtime') {
        const down = !!d.last_seen;
        const summary = down ? tr('Последний отклик ', 'Last response ') + d.last_seen : '';
        return {
            title: down ? tr('Нода недоступна', 'Node offline') : tr('Нода снова в сети', 'Node back online'),
            tone: down ? 'error' : 'success', summary,
            body(el) { if (down) el.append(noticePair(tr('Последний отклик', 'Last response'), d.last_seen)); }
        };
    }
    if (n.type === 'update') {
        return {
            title: tr('Доступно обновление', 'Update available'), tone: 'update',
            summary: d.local + ' → ' + d.remote + (d.docker ? ' · Docker' : ''),
            body(el) {
                el.append(noticePair(tr('Установлено', 'Installed'), d.local), noticePair(tr('Доступно', 'Available'), d.remote));
                if (d.docker) el.append(noticeElement('div', 'notice-note', tr(
                    'Изменения в контейнере могут пропасть при пересоздании. Используйте ./deploy.sh на хосте.',
                    'Changes may be lost when recreating the container. Use ./deploy.sh on the host.')));
                const details = noticeDetails(tr('Что нового', 'What’s new'));
                details.append(noticeElement('div', 'notice-log', d.log));
                if (d.log) el.append(details);
            }
        };
    }
    if (d.metrics?.length) {
        const m = d.metrics[0], name = metricName(m);
        const normal = d.metrics.every(item => item.state === 'normal');
        const repeat = d.metrics.some(item => item.state === 'repeat');
        const title = d.metrics.length > 1 ? tr('Ресурсы сервера', 'Server resources')
            : normal ? name + tr(' в норме', ' back to normal')
            : repeat ? name + tr(' всё ещё выше порога', ' still above limit')
            : m.metric === 'disk' ? tr('Мало места на диске', 'Low disk space')
            : tr('Превышен порог ', 'High ') + name;
        return {
            title, tone: normal ? 'success' : repeat ? 'error' : 'warning',
            summary: d.metrics.map(item => metricName(item) + ' ' + noticePercent(item.usage)
                + (item.state === 'normal' ? '' : ' / ' + noticePercent(item.threshold))).join(' · '),
            body(el) { d.metrics.forEach(item => el.append(metricView(item))); }
        };
    }
    return null;
}

function noticeSource(n) {
    const node = n.source === 'node';
    const source = noticeElement('div', 'notice-source');
    const label = node ? window.I18N?.web_notif_source_node || noticeText('Нода', 'Node')
        : window.I18N?.web_notif_source_agent || noticeText('Агент', 'Agent');
    source.append(noticeElement('span', node ? 'notice-tag node-tag' : 'notice-tag', label));
    if (n.data?.name) source.append(document.createTextNode(' ' + n.data.name));
    return source;
}

const unreadNotices = new Set();

function noticeDayLabel(timestamp, now = new Date()) {
    const date = new Date(timestamp * 1000);
    if (date.toDateString() === now.toDateString()) return noticeText('Сегодня', 'Today');
    const yesterday = new Date(now);
    yesterday.setDate(now.getDate() - 1);
    if (date.toDateString() === yesterday.toDateString()) return noticeText('Вчера', 'Yesterday');
    return date.toLocaleDateString(noticeText('ru', 'en'), {
        day: 'numeric', month: 'long', year: date.getFullYear() === now.getFullYear() ? undefined : 'numeric'
    });
}

function noticeButton(label, path, action) {
    const button = noticeElement('button', 'notice-action');
    button.type = 'button';
    button.title = label;
    button.setAttribute('aria-label', label);
    button.append(createStrokeIcon(path, 'notice-svg'));
    button.onclick = event => {
        event.stopPropagation();
        action(button);
    };
    return button;
}

function dismissNoticeButton(n, latest = false) {
    const label = latest ? noticeText('Удалить последнее событие', 'Dismiss latest event')
        : noticeText('Удалить уведомление', 'Dismiss notification');
    return noticeButton(label, 'M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7', async button => {
        button.disabled = true;
        try {
            const response = await fetch('/api/notifications/dismiss/' + encodeURIComponent(n.id), {method: 'POST'});
            if (!response.ok || (await response.json()).status !== 'ok') {
                throw new Error('Notification dismissal was not confirmed');
            }
            const index = lastNotificationsList?.findIndex(item => item.id === n.id) ?? -1;
            if (index >= 0) {
                unreadNotices.delete(n.id);
                updateNotifUI(lastNotificationsList.filter(item => item.id !== n.id),
                    lastUnreadCount - Number(index < lastUnreadCount));
            }
        } catch {
            button.disabled = false;
            showToast(noticeText('Не удалось удалить уведомление', 'Could not dismiss notification'), 'error');
        }
    });
}

async function openNoticeMonitor(nodeId, metric) {
    closeNotifications();
    if (nodeId && document.getElementById('nodeDetailModal')) {
        return window.openNodeDetail(String(nodeId));
    }
    if (!document.getElementById('agentChart')) await window.navigatePanelPage('/');
    if (nodeId && typeof openNodeDetails === 'function' && document.getElementById('nodeModal')) {
        return openNodeDetails(String(nodeId), 'blue');
    }
    const expand = document.querySelector('.resource-card[data-kpi-accent="' + metric + '"] .resource-expand');
    if (expand) expand.click();
    else showToast(noticeText('Мониторинг недоступен', 'Monitoring unavailable'), 'warning');
}

function noticeActions(n, total) {
    const actions = noticeElement('div', 'notice-actions');
    const d = n.data;
    if (d?.ip) actions.append(noticeButton(noticeText('Копировать IP', 'Copy IP'),
        'M9 9h12v12H9zM15 5V3H3v12h2', () => copyTextToClipboard(d.ip)));
    if (d?.node_id) {
        actions.append(noticeButton(noticeText('Мониторинг ноды', 'Node monitoring'),
            'M3 4h18v6H3zM3 14h18v6H3zM7 7h1m-1 10h1', () => openNoticeMonitor(d.node_id)));
    } else if (n.source !== 'node') {
        for (const {metric} of d?.metrics || []) {
            if (!['cpu', 'ram'].includes(metric)) continue;
            const button = noticeButton(noticeText('График ', 'Chart · ') + metric.toUpperCase(),
                'M3 3v18h18M6 15l4-5 4 3 6-8', () => openNoticeMonitor(null, metric));
            if (d.metrics.length > 1) button.textContent = metric.toUpperCase();
            actions.append(button);
        }
    }
    if (n.id) actions.append(dismissNoticeButton(n, total > 1));
    return actions;
}

function noticeCard(n, total = 1) {
    const card = noticeElement('article', 'notice-card');
    card.dataset.noticeId = n.id ?? n.time;
    const head = noticeElement('div', 'notice-head');
    const text = noticeElement('div', 'notice-copy');
    const model = noticeModel(n);
    if (model) {
        card.dataset.tone = model.tone;
        head.append(noticeIcon(model.tone, model.icon));
        text.append(noticeElement('div', 'notice-title', model.title));
    }
    const meta = noticeElement('div', 'notice-meta');
    meta.append(noticeSource(n), noticeActions(n, total));
    text.append(meta);
    const time = new Date(n.time * 1000).toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'});
    head.append(text);
    if (total > 1) head.append(noticeElement('span', 'notice-count', '×' + total));
    const stamp = noticeElement('time', 'notice-time', time);
    if (unreadNotices.has(n.id ?? n.time)) {
        card.classList.add('notice-unread');
        stamp.setAttribute('aria-label', noticeText('Не прочитано, ', 'Unread, ') + time);
    }
    head.append(stamp);
    card.append(head);
    if (model) model.body(card);
    else appendNotificationNodes(card, n.text, true);
    return card;
}

function noticeRepeatKey(n) {
    const d = n.data;
    if (!d?.ip || !['logins', 'node_logins', 'bans'].includes(n.type)) return null;
    return JSON.stringify([n.type, n.source, d.node_id ?? d.name, d.ip, d.flag, d.user, d.method_key]);
}

// Newest first. Anchor the repeat window to the newest event, not each adjacent pair.
function noticeGroups(list) {
    const pending = new Map(), repeats = new Map(), groups = [];
    for (const n of list) {
        const metrics = n.data?.metrics;
        const group = {event: n, history: []};
        const key = noticeRepeatKey(n);
        if (key) {
            const previous = repeats.get(key);
            if (previous && previous.event.time - n.time <= 600 &&
                new Date(previous.event.time * 1000).toDateString() === new Date(n.time * 1000).toDateString()) {
                previous.history.push(n);
                continue;
            }
            repeats.set(key, group);
        }
        const source = JSON.stringify([n.type, n.data?.node_id ?? n.data?.name]);
        if (metrics?.length !== 1) {
            metrics?.forEach(m => pending.delete(source + m.metric));
        } else {
            const m = metrics[0], key = source + m.metric;
            if (m.state === 'normal') pending.set(key, group);
            else if (pending.has(key)) {
                pending.get(key).history.push(n);
                if (m.state === 'high' && n.source !== 'node') pending.delete(key);
                continue;
            }
        }
        groups.push(group);
    }
    return groups;
}

const noticeGroupingKey = 'panel.notifications.grouped';
let groupNotices = true;
try {
    groupNotices = localStorage.getItem(noticeGroupingKey) !== 'false';
} catch { /* Storage can be disabled. Keep the in-memory preference. */ }

let noticeFilter = 'all';

function noticeCounts(list) {
    const node = list.filter(n => n.source === 'node').length;
    return {all: list.length, agent: list.length - node, node};
}

function renderNoticeFilters(container, list) {
    const bar = document.getElementById('notifFilters');
    const counts = noticeCounts(list);
    if (!bar || counts.all < 5 || !counts.agent || !counts.node) {
        if (bar) bar.hidden = true;
        noticeFilter = 'all';
        return;
    }
    bar.hidden = false;
    bar.setAttribute('aria-label', noticeText('Источник уведомлений', 'Notification source'));
    const labels = {
        all: noticeText('Все', 'All'), agent: noticeText('Агент', 'Agent'), node: noticeText('Ноды', 'Nodes')
    };
    for (const [source, label] of Object.entries(labels)) {
        let button = bar.querySelector('[data-source="' + source + '"]');
        if (!button) {
            button = noticeElement('button', 'notice-filter');
            button.type = 'button';
            button.dataset.source = source;
            button.setAttribute('aria-controls', container.id);
            button.append(noticeElement('span', 'notice-filter-label'), noticeElement('span', 'notice-filter-count'));
            bar.append(button);
        }
        button.firstElementChild.textContent = label;
        button.lastElementChild.textContent = counts[source];
        button.setAttribute('aria-pressed', String(source === noticeFilter));
        button.onclick = () => {
            noticeFilter = source;
            renderNoticeList(container, list);
            container.scrollTop = 0;
        };
    }
}

function renderNoticeList(container, all) {
    renderNoticeFilters(container, all);
    const list = noticeFilter === 'all' ? all : all.filter(n => (n.source || 'agent') === noticeFilter);
    const groups = noticeGroups(list);
    const toggle = document.getElementById('notifGroupBtn');
    if (toggle) {
        toggle.hidden = list.length === groups.length;
        toggle.textContent = groupNotices ? noticeText('Разделить события', 'Separate events')
            : noticeText('Объединить события', 'Group events');
        toggle.setAttribute('aria-pressed', String(groupNotices));
        toggle.onclick = () => {
            groupNotices = !groupNotices;
            try {
                localStorage.setItem(noticeGroupingKey, String(groupNotices));
            } catch { /* Grouping still works for this page. */ }
            renderNoticeList(container, all);
        };
    }
    const items = groupNotices ? groups : list.map(event => ({event, history: []}));
    const fragment = document.createDocumentFragment();
    let day;
    for (const {event, history} of items) {
        const label = noticeDayLabel(event.time);
        if (day !== label) {
            day = label;
            fragment.append(noticeElement('div', 'notice-day', day));
        }
        const repeated = history.length && noticeRepeatKey(event);
        const card = noticeCard(event, repeated ? history.length + 1 : 1);
        if (repeated) {
            const details = noticeDetails(event.type === 'bans'
                ? noticeText('История блокировок', 'Block history')
                : noticeText('История входов', 'Login history'));
            for (const n of [event, ...history]) {
                const stamp = new Date(n.time * 1000).toLocaleTimeString([], {
                    hour: '2-digit', minute: '2-digit', second: '2-digit'
                });
                const row = noticePair(noticeText('Получено', 'Received'), stamp);
                row.dataset.noticeId = n.id ?? n.time;
                if (n.id) row.append(dismissNoticeButton(n));
                if (unreadNotices.has(n.id ?? n.time)) row.classList.add('notice-unread');
                details.append(row);
            }
            card.append(details);
        } else if (history.length) {
            const peak = Math.max(...history.map(n => n.data.metrics[0].usage));
            const minutes = Math.round((event.time - history.at(-1).time) / 60);
            const elapsed = (minutes || '<1') + noticeText(' мин', ' min');
            const summary = noticePercent(peak) + ' → ' + noticePercent(event.data.metrics[0].usage) + ' · ' + elapsed;
            const details = noticeDetails(noticeText('История', 'History') + ' · ' + summary);
            history.forEach(n => details.append(noticeCard(n)));
            card.append(details);
        }
        fragment.append(card);
    }
    container.replaceChildren(fragment);
}

function revealNotification(n) {
    const dropdown = document.getElementById('notifDropdown');
    if (!dropdown) return;
    if (noticeFilter !== 'all' && noticeFilter !== (n.source || 'agent') && lastNotificationsList?.length) {
        noticeFilter = 'all';
        renderNoticeList(document.getElementById('notifList'), lastNotificationsList);
    }
    if (!dropdown.classList.contains('show')) toggleNotifications();
    const target = Array.from(dropdown.querySelectorAll('[data-notice-id]'))
        .find(el => el.dataset.noticeId === String(n.id ?? n.time));
    if (!target) {
        showToast(noticeText('События уже нет в истории', 'Event no longer in history'));
        return;
    }
    const details = target.closest('details');
    if (details) details.open = true;
    requestAnimationFrame(() => {
        target.tabIndex = -1;
        target.focus({preventScroll: true});
        target.scrollIntoView({block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth'});
        target.classList.add('notice-target');
        setTimeout(() => target.classList.remove('notice-target'), 2200);
    });
}

function noticeDuration(tone) {
    return ({success: 3000, warning: 7000, error: 10000})[tone] || 5000;
}

function isNoticeSwipe(dx, dy, horizontal) {
    return horizontal ? Math.abs(dx) >= 60 && Math.abs(dx) > Math.abs(dy) * 1.5
        : dy >= 72 && dy > Math.abs(dx) * 1.5;
}

function bindNoticeSwipe(element, horizontal, dismiss) {
    if (element.dataset.swipeBound) return;
    element.dataset.swipeBound = 'true';
    let start;
    element.addEventListener('touchstart', event => {
        start = null;
        if (event.touches.length !== 1) return;
        if (!horizontal && event.target.closest('#notifList')?.scrollTop > 0) return;
        start = event.touches[0];
    }, {passive: true});
    element.addEventListener('touchcancel', () => { start = null; }, {passive: true});
    element.addEventListener('touchend', event => {
        const from = start;
        start = null;
        const end = event.changedTouches[0];
        if (!from || !end || end.identifier !== from.identifier || event.touches.length) return;
        if (!isNoticeSwipe(end.clientX - from.clientX, end.clientY - from.clientY, horizontal)) return;
        if (event.cancelable) event.preventDefault();
        dismiss();
        playHaptic('press');
    }, {passive: false});
}

const toastState = new WeakMap();

function showToast(message, options = {}) {
    const { screenshotSafe, key, notification, persistent, description } = options;
    const container = getToastContainer();
    const model = notification && noticeModel(notification);
    const tone = model?.tone || (typeof options === 'string' ? options : options.tone) || 'info';
    const signature = JSON.stringify([key, tone, !!screenshotSafe, !!persistent,
        notification?.type, notification?.source, notification?.data?.node_id,
        notification?.data?.name, model?.title ?? message, model?.summary ?? description]);
    let count = 1;
    for (const previous of Array.from(container.children)) {
        const state = toastState.get(previous);
        if (state?.signature === signature && !previous.classList.contains('notice-leaving')) {
            count += state.count;
        } else if (!key || previous.dataset.toastKey !== key) continue;
        state?.cancel?.();
        previous.remove();
    }
    while (container.childElementCount >= 3) {
        const oldest = Array.from(container.children).find(el => !toastState.get(el)?.persistent)
            || container.firstElementChild;
        toastState.get(oldest)?.cancel?.();
        oldest.remove();
    }
    const toast = noticeElement('div', 'app-toast notice-toast pointer-events-auto');
    const state = {signature, count, persistent};
    toastState.set(toast, state);
    if (notification) {
        toast.dataset.eventToast = 'true';
        const jump = noticeElement('button', 'notice-jump');
        jump.type = 'button';
        jump.setAttribute('aria-label', noticeText('Открыть в истории', 'Open in history') + ' · ' + (model?.title || message));
        jump.onclick = event => {
            event.stopPropagation();
            closeToast(toast);
            revealNotification(notification);
        };
        toast.append(jump);
    }
    toast.dataset.tone = tone;
    toast.setAttribute('role', tone === 'error' ? 'alert' : 'status');
    if (key) toast.dataset.toastKey = key;
    if (screenshotSafe) toast.dataset.screenshotSafe = 'true';
    const copy = noticeElement('div', 'notice-copy');
    if (notification && !model) {
        appendNotificationNodes(copy, message, true);
    } else {
        const raw = String(message ?? '');
        const split = !description && raw.match(/^(.{1,68}?[.!?])\s+([\s\S]+)$/);
        const title = model?.title || (split ? split[1] : raw);
        const detail = model ? model.summary : description || split?.[2];
        copy.append(noticeElement('div', 'notice-title', title));
        if (notification) copy.append(noticeSource(notification));
        if (detail) copy.append(noticeElement('div', 'notice-sub', detail));
    }
    const close = noticeElement('button', 'notice-close');
    close.type = 'button';
    close.setAttribute('aria-label', noticeText('Закрыть', 'Close'));
    close.append(createStrokeIcon('M6 18L18 6M6 6l12 12', 'notice-svg'));
    close.addEventListener('click', () => closeToast(toast));
    toast.append(noticeIcon(tone, model?.icon), copy);
    if (count > 1) toast.append(noticeElement('span', 'notice-count', '×' + count));
    toast.append(close);
    bindNoticeSwipe(toast, true, () => closeToast(toast));
    container.append(toast);
    if (!persistent) {
        const progress = noticeElement('span', 'notice-timer');
        toast.append(progress);
        let remaining = noticeDuration(tone), started, timer, hovered = false;
        progress.style.animationDuration = remaining + 'ms';
        state.cancel = () => clearTimeout(timer);
        const sync = () => {
            if (!toast.isConnected || toast.classList.contains('notice-leaving')) return;
            if (timer != null) {
                clearTimeout(timer);
                remaining -= performance.now() - started;
                timer = null;
            }
            const paused = hovered || toast.matches(':focus-within');
            progress.style.animationPlayState = paused ? 'paused' : 'running';
            if (!paused) {
                started = performance.now();
                timer = setTimeout(() => closeToast(toast), remaining);
            }
        };
        toast.addEventListener('pointerenter', event => {
            hovered = event.pointerType !== 'touch';
            sync();
        });
        toast.addEventListener('pointerleave', () => { hovered = false; sync(); });
        toast.addEventListener('focusin', sync);
        toast.addEventListener('focusout', () => queueMicrotask(sync));
        sync();
    }
    return toast;
}

function closeToast(el) {
    if (!el || el.classList.contains('notice-leaving')) return;
    toastState.get(el)?.cancel?.();
    el.classList.add('notice-leaving');
    setTimeout(() => el.remove(), 180);
}
window.showToast = showToast;
window.closeToast = closeToast;

function launchBrandEasterEgg(originEl) {
    const overlay = document.createElement('div');
    overlay.className = 'brand-egg-overlay';
    document.body.appendChild(overlay);

    // Anchor the burst to the clicked element so it looks right on any screen size.
    const rect = originEl && originEl.getBoundingClientRect ? originEl.getBoundingClientRect() : null;
    const originX = rect ? rect.left + rect.width / 2 : window.innerWidth / 2;
    const originY = rect ? rect.top + rect.height / 2 : window.innerHeight / 3;

    const ring = document.createElement('div');
    ring.className = 'brand-egg-ring';
    ring.style.left = `${originX}px`;
    ring.style.top = `${originY}px`;
    overlay.appendChild(ring);

    // Emoji without variation selectors render consistently across OS/browsers.
    const glyphs = ['✨', '🚀', '⚡', '🌟', '💫', '🎉'];
    const particleCount = 20;
    const burstRadius = Math.min(window.innerWidth, window.innerHeight) * 0.22;

    for (let index = 0; index < particleCount; index += 1) {
        const particle = document.createElement('div');
        particle.className = 'brand-egg-particle';
        particle.textContent = glyphs[index % glyphs.length];
        particle.style.left = `${originX}px`;
        particle.style.top = `${originY}px`;
        particle.style.fontSize = `${14 + randomAnimationFraction() * 14}px`;

        const angle = (Math.PI * 2 * index) / particleCount + randomAnimationFraction() * 0.5;
        const distance = burstRadius * (0.5 + randomAnimationFraction() * 0.7);
        const tx = Math.cos(angle) * distance;
        const ty = Math.sin(angle) * distance + 40; // slight downward drift like gravity

        particle.style.setProperty('--tx', `${tx.toFixed(0)}px`);
        particle.style.setProperty('--ty', `${ty.toFixed(0)}px`);
        particle.style.setProperty('--scale', (0.8 + randomAnimationFraction() * 0.6).toFixed(2));
        particle.style.setProperty('--rot', `${(-180 + randomAnimationFraction() * 360).toFixed(0)}deg`);
        particle.style.setProperty('--delay', `${index * 18}ms`);

        overlay.appendChild(particle);
    }

    setTimeout(() => overlay.remove(), 1500);

    const isRu = (document.documentElement.lang || 'ru').toLowerCase().startsWith('ru');
    showToast(isRu ? 'Пасхалка найдена: панель одобряет любопытных.' : 'Easter egg found: the panel approves curious minds.');


    setTimeout(() => showNextRouteEasterEgg(isRu), 900);
}

function showNextRouteEasterEgg(isRu) {
    if (typeof window.showModal !== 'function') return;

    const title = isRu ? 'Найден секретный маршрут' : 'Secret route found';
    const content = isRu
        ? `
            <div class="flex flex-col items-center text-center gap-3">
                <div class="text-4xl flex justify-center"><i class="icon icon-satellite icon-xl text-blue-500"></i></div>
                <p class="leading-relaxed">
                    Похоже, вы обожаете кликать. А наш друг-тестировщик обожает искать баги —
                    и построил для этого свой сетевой проект:
                    <span class="font-bold text-blue-600 dark:text-blue-400">NextRoute</span>.
                </p>
                <p class="text-xs text-gray-500 dark:text-gray-400">
                    Быстрое и стабильное соединение на базе XRay-Core.
                </p>
            </div>
        `
        : `
            <div class="flex flex-col items-center text-center gap-3">
                <div class="text-4xl flex justify-center"><i class="icon icon-satellite icon-xl text-blue-500"></i></div>
                <p class="leading-relaxed">
                    You clearly love clicking. Our tester friend loves hunting bugs even more —
                    so he built his own networking project:
                    <span class="font-bold text-blue-600 dark:text-blue-400">NextRoute</span>.
                </p>
                <p class="text-xs text-gray-500 dark:text-gray-400">
                    A fast and stable connection built on XRay-Core.
                </p>
            </div>
        `;

    window.showModal({
        title,
        content,
        buttons: [
            {
                text: isRu ? 'Закрыть' : 'Close',
                class: 'bg-gray-200 text-gray-800 hover:bg-gray-300 dark:bg-gray-700 dark:text-white dark:hover:bg-gray-600',
                close: true,
            },
            {
                text: isRu ? '🚀 Открыть NextRoute' : '🚀 Open NextRoute',
                class: 'bg-blue-600 text-white hover:bg-blue-700',
                close: true,
                onClick: () => {
                    window.open('https://nextroute.network/', '_blank', 'noopener,noreferrer');
                },
            },
        ],
    });
}

function initBrandEasterEgg() {
    const brandEl = document.querySelector('[data-i18n="web_brand_name"]');
    if (!brandEl || brandEl.dataset.easterEggBound === 'true') return;

    let clickCount = 0;
    let resetTimer = null;
    let cooldown = false;

    brandEl.dataset.easterEggBound = 'true';
    brandEl.classList.add('select-none');

    brandEl.addEventListener('click', () => {
        if (cooldown) return;

        clickCount += 1;
        clearTimeout(resetTimer);
        resetTimer = setTimeout(() => {
            clickCount = 0;
        }, 2200);

        if (clickCount < 7) return;

        clickCount = 0;
        cooldown = true;
        launchBrandEasterEgg(brandEl);
        setTimeout(() => {
            cooldown = false;
        }, 2500);
    });
}

function toggleHint(e, id) {
    if (e) e.stopPropagation();
    const el = document.getElementById(id);
    if (!el) return;

    const m = document.getElementById('genericHintModal');
    const c = document.getElementById('hintModalContent');

    if (m && c) {
        c.replaceChildren(...el.cloneNode(true).childNodes);

        let titleText = el.dataset.hintTitle;
        if (!titleText) {
            let titleEl = el.closest('.flex')?.querySelector('span, label, p, h3');
            if (!titleEl) {
                titleEl = el.parentElement?.parentElement?.querySelector('span, label, p, h3');
            }
            titleText = titleEl ? titleEl.innerText : '';
        }
        const defaultTitle = (typeof window.I18N !== 'undefined' && window.I18N.modal_title_info) ? window.I18N.modal_title_info : 'Info';
        document.getElementById('hintModalTitle').innerText = titleText || defaultTitle;

        animateModalOpen(m, false);
    }
}

function closeHintModal() {
    const m = document.getElementById('genericHintModal');
    if (m) {
        animateModalClose(m);
    }
}
window.toggleHint = toggleHint;
window.closeHintModal = closeHintModal;

function initAddNodeLogic() {
    // Both pages replace the dialog during SPA navigation.
    document.addEventListener('input', e => {
        if (e.target.id === 'newNodeNameDash') validateNodeInput();
    });
    document.addEventListener('keydown', e => {
        if (e.target.id !== 'newNodeNameDash' || e.key !== 'Enter' || e.isComposing) return;
        e.preventDefault();
        if (!e.repeat) document.getElementById('btnAddNodeDash')?.click();
    });
}

function openAddNodeModal() {
    const m = document.getElementById('addNodeModal');
    if (m) {
        document.getElementById('nodeResultDash')?.classList.add('hidden');
        const i = document.getElementById('newNodeNameDash');
        if (i) {
            i.value = '';
            validateNodeInput();
        }
        animateModalOpen(m, true);
        if (i) setTimeout(() => i.focus({ preventScroll: true }), 100);
    }
}

function closeAddNodeModal() {
    const m = document.getElementById('addNodeModal');
    if (m) {
        animateModalClose(m);
    }
}

function validateNodeInput() {
    const i = document.getElementById('newNodeNameDash');
    const b = document.getElementById('btnAddNodeDash');
    if (!i || !b) return;

    if (i.value.trim().length >= 2 && !i.readOnly) {
        b.disabled = false;
        b.classList.remove('bg-gray-200', 'dark:bg-gray-700', 'text-gray-400', 'dark:text-gray-500', 'cursor-not-allowed');
        b.classList.add('bg-purple-600', 'text-white', 'hover:bg-purple-700', 'shadow-lg');
    } else {
        b.disabled = true;
        b.classList.remove('bg-purple-600', 'text-white', 'hover:bg-purple-700', 'shadow-lg');
        b.classList.add('bg-gray-200', 'dark:bg-gray-700', 'text-gray-400', 'dark:text-gray-500', 'cursor-not-allowed');
    }
}

window.openAddNodeModal = openAddNodeModal;
window.closeAddNodeModal = closeAddNodeModal;
window.validateNodeInput = validateNodeInput;
async function addNodeDash() {
    const i = document.getElementById('newNodeNameDash');
    const btn = document.getElementById('btnAddNodeDash');
    const result = document.getElementById('nodeResultDash');
    const token = document.getElementById('newNodeTokenDash');
    const command = document.getElementById('newNodeCmdDash');
    const n = i?.value.trim();
    if (!n || n.length < 2 || !btn || btn.disabled || !result || !token || !command) return;
    i.readOnly = true;
    const originalNodes = btn ? Array.from(btn.cloneNode(true).childNodes) : [];

    if (btn) {
        btn.style.width = getComputedStyle(btn).width;
        btn.disabled = true;
        window.setSafeHTML(btn, `<svg class="animate-spin h-5 w-5 mx-auto" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24"><circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle><path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path></svg>`);
    }

    try {
        const r = await fetch('/api/nodes/add', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                name: n
            })
        });
        const d = await r.json();
        if (!result.isConnected) return;
        if (r.ok) {
            const tokenVal = (typeof window.decryptData === 'function') ? window.decryptData(d.token) : d.token;
            const cmdVal = (typeof window.decryptData === 'function') ? window.decryptData(d.command) : d.command;
            token.textContent = tokenVal;
            command.textContent = cmdVal;
            result.classList.remove('hidden');
            i.value = '';
            // The dashboard receives its list via SSE. Only settings owns the table.
            if (document.getElementById('nodesTableBody') && Array.isArray(window.NODES_DATA) && d.id != null) {
                window.NODES_DATA.push({ id: d.id, name: n, ip: 'Unknown' });
                window.renderNodes?.();
            }
        } else {
            const errTxt = (typeof window.I18N !== 'undefined' && window.I18N.web_error_short) ? window.I18N.web_error_short : 'Error';
            window.showModalAlert(d.error, errTxt);
        }
    } catch (e) {
        const errTxt = (typeof window.I18N !== 'undefined' && window.I18N.web_error_short) ? window.I18N.web_error_short : 'Error';
        window.showModalAlert(e, errTxt);
    } finally {
        i.readOnly = false;
        btn.replaceChildren(...originalNodes);
        btn.style.width = '';
        validateNodeInput();
    }
}

function isHolidayPeriod() {
    try {
        if (new URLSearchParams(window.location.search).has('holiday')) return true;
    } catch (_) {}
    const now = new Date();
    return (now.getMonth() === 11 && now.getDate() >= 15) || (now.getMonth() === 0 && now.getDate() <= 15);
}

function initHolidayMood() {
    const isHoliday = isHolidayPeriod();
    const btns = document.querySelectorAll('[data-action="toggle-holiday-mode"], #holidayBtn, #holidayBtnDesktop');

    if (!isHoliday) {
        btns.forEach(b => {
            b.classList.add('hidden');
        });
        updateHolidayUI(false);
        stopHolidayEffects();
        return;
    }

    btns.forEach(btn => btn.classList.remove('hidden'));
    const isEnabled = localStorage.getItem('holiday_mood') !== 'false';
    updateHolidayUI(isEnabled);
    if (isEnabled) {
        startHolidayEffects();
    }
}
window.initHolidayMood = initHolidayMood;

function updateHolidayUI(isActive) {
    document.documentElement.classList.toggle('holiday-mode', isActive);
    document.querySelectorAll('[data-action="toggle-holiday-mode"]').forEach(btn => {
        btn.classList.toggle('holiday-btn-active', isActive);
        btn.setAttribute('aria-pressed', String(isActive));
    });
}

function toggleHolidayMood() {
    const isCurrentlyActive = localStorage.getItem('holiday_mood') !== 'false';
    const newState = !isCurrentlyActive;
    localStorage.setItem('holiday_mood', newState ? 'true' : 'false');
    updateHolidayUI(newState);
    if (newState) {
        requestSnowMotion();
        startHolidayEffects();
        if (typeof showToast === 'function') {
            showToast((typeof window.I18N !== 'undefined' && window.I18N.web_holiday_mode_on) || 'Новогоднее настроение включено');
        }
    } else {
        stopHolidayEffects();
        if (typeof showToast === 'function') {
            showToast((typeof window.I18N !== 'undefined' && window.I18N.web_holiday_mode_off) || 'Новогоднее настроение отключено');
        }
    }
}

window.toggleHolidayMood = toggleHolidayMood;
document.addEventListener('app:action:toggle-holiday-mode', () => toggleHolidayMood());

function startHolidayEffects() {
    const host = document.querySelector('.app-topbar') || document.querySelector('nav');
    if (!host) return;
    if (!host.querySelector('#holiday-lights')) {
        const lights = document.createElement('ul');
        lights.id = 'holiday-lights';
        lights.className = 'lights-garland';
        lights.setAttribute('aria-hidden', 'true');
        for (let i = 0; i < 20; i++) {
            const lamp = document.createElement('li');
            // Independent periods keep the two sizes of lights from blinking in lockstep.
            for (const type of ['bulb', 'spark']) {
                const cycle = 1800 + randomInteger(2400);
                lamp.style.setProperty(`--${type}-cycle`, cycle + 'ms');
                lamp.style.setProperty(`--${type}-delay`, -randomInteger(cycle) + 'ms');
            }
            lights.appendChild(lamp);
        }
        host.appendChild(lights);
    }

    startWidgetSnow();
    if (document.getElementById('snow-container')) return;
    const snow = document.createElement('div');
    snow.id = 'snow-container';
    snow.setAttribute('aria-hidden', 'true');
    // Reuse a fixed set of flakes. Negative delays distribute them from the first frame.
    for (let i = 0; i < 36; i++) {
        const flake = document.createElement('span');
        const crystal = i % 4 === 0;
        flake.className = crystal ? 'snowflake icon icon-snowflake' : 'snowflake';
        flake.style.left = randomAnimationFraction() * 98 + '%';
        flake.style.setProperty('--size', (crystal ? 10 + randomInteger(5) : 2 + randomInteger(3)) + 'px');
        flake.style.setProperty('--drift', (randomInteger(90) - 45) + 'px');
        flake.style.animationDuration = (11 + randomInteger(11)) + 's';
        flake.style.animationDelay = -randomAnimationFraction() * 22 + 's';
        snow.appendChild(flake);
    }
    document.body.appendChild(snow);
}

// Sample the surface every few pixels so a brush only disturbs the snow it touches.
function buildSnowSurface(rim, width) {
    const count = Math.ceil(width / 3);
    const old = rim.surface;
    const phase = rim.phase ??= randomAnimationFraction() * Math.PI * 2;
    rim.surface = Array.from({ length: count + 1 }, (_, i) => {
        const x = width * i / count;
        const edge = Math.min(1, x / 14, (width - x) / 14);
        const depth = edge * (5.6 + 2.2 * Math.sin(x / 18 + phase) +
            1.4 * Math.cos(x / 9 - phase) + 0.6 * Math.sin(x / 4) + randomAnimationFraction() * 0.55);
        const prev = old?.[Math.round(i / count * (old.length - 1))];
        return { depth, height: prev?.height ?? 0, target: prev?.target ?? 0,
            drift: 0, delay: prev?.delay ?? performance.now() + randomInteger(2400) };
    });
    rim.lastPaint = performance.now();
    paintSnow(rim);
}

function paintSnow(rim) {
    clearTimeout(rim.rest);
    rim.rest = null;
    cancelAnimationFrame(rim.frame);
    rim.frame = null;
    if (!rim.isConnected || !rim.closest('.holiday-mode')) return;
    const now = performance.now();
    const dt = (now - rim.lastPaint) / 1000;
    rim.lastPaint = now;
    let moving = false;
    let growing = false;
    const points = rim.surface.map((cell, i, cells) => {
        if (now >= cell.delay) {
            // New powder collects slowly. Excess snow left by a swipe settles faster.
            cell.target += Math.min(cell.depth - cell.target, dt * (0.23 + cell.depth / 48));
        }
        cell.drift *= Math.exp(-dt * 5);
        const goal = Math.min(11.5, cell.target + cell.drift);
        cell.height += (goal - cell.height) * (1 - Math.exp(-dt * 21));
        if (Math.abs(cell.height - goal) > 0.12 || cell.drift > 0.08) moving = true;
        if (cell.target < cell.depth) growing = true;
        return (100 * i / (cells.length - 1)).toFixed(2) + '% ' + (12 - cell.height).toFixed(2) + 'px';
    });
    rim.style.clipPath = 'polygon(0 12px,' + points.join(',') + ',100% 12px)';
    if (moving) rim.frame = requestAnimationFrame(() => paintSnow(rim));
    else if (growing) rim.rest = setTimeout(() => paintSnow(rim), 240);
}

function scatterSnow(x, y, vx, vy, amount) {
    const snow = document.getElementById('snow-container');
    if (!snow || amount < 0.6) return;
    const speed = Math.min(1.6, Math.hypot(vx, vy));
    const count = Math.min(Math.ceil(amount / 4), 12, 108 - snow.childElementCount);
    for (let i = 0; i < count; i++) {
        const particle = document.createElement('span');
        particle.className = 'snow-grain';
        const fine = randomAnimationFraction() < 0.72;
        const size = fine ? 1 + randomAnimationFraction() * 1.6 : 3 + randomAnimationFraction() * 2;
        const drag = fine ? 4 : 1.8;
        const gravity = fine ? 420 : 930;
        const launch = (40 + 90 * speed) * (0.45 + randomAnimationFraction());
        const lateral = Math.max(-1.6, Math.min(1.6, vx)) * (90 + randomInteger(110)) + randomInteger(96) - 48;
        const duration = (fine ? 0.62 : 0.39) + randomAnimationFraction() * 0.22;
        particle.style.cssText = `left:${x + randomInteger(14) - 7}px;top:${y}px;width:${size}px;height:${size}px`;
        snow.appendChild(particle);
        // Precompute ballistic paths so the compositor can run the spray independently.
        const frames = Array.from({ length: 13 }, (_, j) => {
            const t = duration * j / 12;
            const travel = (1 - Math.exp(-drag * t)) / drag;
            const dx = lateral * travel;
            const dy = gravity * t * t / 2 - launch * travel;
            return { transform: `translate(${dx}px,${dy}px) rotate(${lateral * t}deg)`,
                opacity: Math.min(1, (12 - j) / 6) };
        });
        particle.animate(frames, duration * 1000).onfinish = () => particle.remove();
    }
}

function brushSnow(rim, rect, from, to, elapsed, radius) {
    const cells = rim.surface;
    if (!cells) return;
    const dx = to.x - from.x;
    const dy = to.y - from.y;
    const speed = Math.min(1, Math.hypot(dx, dy) / elapsed);
    const direction = Math.sign(dx);
    const brush = radius + speed * 5;
    const now = performance.now();
    let displaced = 0;
    let contact = 0;
    const ridge = [];
    for (let i = 0; i < cells.length; i++) {
        const cell = cells[i];
        const x = rect.left + rect.width * i / (cells.length - 1);
        const y = rect.bottom - 1 - cell.height / 2;
        const t = Math.max(0, Math.min(1, ((x - from.x) * dx + (y - from.y) * dy) / (dx * dx + dy * dy || 1)));
        const distance = Math.hypot(x - from.x - dx * t, y - from.y - dy * t);
        if (distance < brush) {
            const pressure = 1 - (distance / brush) ** 2;
            const removed = cell.target * pressure;
            displaced += removed;
            contact += x * removed;
            cell.target -= removed;
            cell.drift *= 1 - pressure;
            cell.delay = now + 1600;
        } else if (distance < brush + 10 && (!direction || (x - to.x) * direction > 0)) {
            ridge.push(cell);
        }
    }
    if (displaced < 0.05) return;
    for (const cell of ridge) {
        cell.drift = Math.min(5, cell.drift + displaced * (0.65 - speed * 0.4) / ridge.length);
    }
    scatterSnow(contact / displaced, rect.bottom - 4, dx / elapsed, dy / elapsed, displaced);
    if (!rim.frame) {
        rim.lastPaint = now;
        rim.frame = requestAnimationFrame(() => paintSnow(rim));
    }
}

function shakeWidgetSnow(grid, direction) {
    const now = performance.now();
    for (const rim of grid.querySelectorAll('.snow-rim')) {
        const rect = rim.getBoundingClientRect();
        if (!rim.surface || !rect.width) continue;
        const visible = rect.bottom > 0 && rect.top < window.innerHeight;
        const depth = rim.surface.reduce((sum, cell) => sum + cell.height, 0) / rim.surface.length;
        for (const cell of rim.surface) {
            cell.target = 0;
            cell.drift = 0;
            cell.delay = now + 1600 + randomInteger(1100);
        }
        if (visible && depth > 0.4) {
            for (const fraction of [0.2, 0.5, 0.8]) {
                scatterSnow(rect.left + rect.width * fraction, rect.top + 6,
                    direction * (0.45 + randomAnimationFraction()), 0.7, depth * 3);
            }
        }
        rim.lastPaint = now;
        paintSnow(rim);
    }
}

let snowMotionPermission;

// Request sensor access only on a holiday gesture, never during page load.
async function requestSnowMotion() {
    const motion = window.DeviceMotionEvent;
    if (!window.isSecureContext || !navigator.maxTouchPoints ||
        typeof motion?.requestPermission !== 'function' || snowMotionPermission) return;
    snowMotionPermission = 'pending';
    try {
        snowMotionPermission = await motion.requestPermission();
    } catch {
        snowMotionPermission = null;
    }
}

function bindSnowShake(grid, signal) {
    if (!window.DeviceMotionEvent || !window.isSecureContext || !navigator.maxTouchPoints) return;
    let gravity;
    let peak;
    let cooldown = 0;
    function detectShake(event) {
        const time = event.timeStamp;
        if (time < cooldown || document.hidden || !grid.isConnected ||
            document.documentElement.matches('.perf-mode, .a11y-mode') ||
            window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
        // Estimate gravity only on devices that lack linear acceleration.
        const linear = event.acceleration?.x != null;
        const sample = linear ? event.acceleration : event.accelerationIncludingGravity;
        if (sample?.x == null) return;
        let vector = [sample.x, sample.y, sample.z];
        if (!linear) {
            gravity ??= vector.slice();
            vector = vector.map((value, i) => {
                gravity[i] += (value - gravity[i]) * 0.12;
                return value - gravity[i];
            });
        }
        const strength = Math.hypot(...vector);
        if (strength < 12) return;
        if (!peak || time - peak.time > 340) {
            peak = { vector, strength, time, count: 1 };
            return;
        }
        const dot = vector.reduce((sum, value, i) => sum + value * peak.vector[i], 0);
        if (time - peak.time < 45 || dot > -0.5 * strength * peak.strength) return;
        peak = { vector, strength, time, count: peak.count + 1 };
        if (peak.count < 3) return;
        cooldown = time + 1800;
        peak = null;
        shakeWidgetSnow(grid, -Math.sign(vector[0]));
    }
    window.addEventListener('devicemotion', detectShake, { signal, passive: true });
}

let activeSnowController;

function startWidgetSnow() {
    const grid = document.getElementById('dashboardBlocksContainer');
    if (activeSnowController && activeSnowController !== grid?.snowController) activeSnowController.abort();
    if (!grid || grid.snowController) return;
    clearTimeout(grid.snowMeltTimer);
    const controller = new AbortController();
    const observer = new ResizeObserver(entries => {
        for (const { target: rim, contentRect } of entries) {
            if (!contentRect.width) continue;
            buildSnowSurface(rim, contentRect.width);
        }
    });
    controller.signal.addEventListener('abort', () => observer.disconnect());
    grid.querySelectorAll('.dashboard-block').forEach(card => {
        let rim = card.querySelector('.snow-rim');
        if (!rim) {
            rim = document.createElement('span');
            rim.className = 'snow-rim';
            rim.setAttribute('aria-hidden', 'true');
            card.appendChild(rim);
        }
        observer.observe(rim);
    });

    // Touch scrolling cancels pointer events. Follow passive touch moves instead.
    let previous;
    function sweep(event) {
        const point = event.touches?.[0] || event;
        const to = { x: point.clientX, y: point.clientY, time: event.timeStamp };
        const from = previous && event.type !== 'touchstart' && to.time - previous.time < 100
            ? previous : to;
        previous = to;
        const elapsed = Math.max(5, to.time - from.time);
        const radius = event.touches ? 21 : 12;
        for (const rim of grid.querySelectorAll('.snow-rim')) {
            const rect = rim.getBoundingClientRect();
            const reach = radius + 5;
            if (!rect.width || Math.max(from.y, to.y) < rect.top - reach ||
                Math.min(from.y, to.y) > rect.bottom + reach ||
                Math.max(from.x, to.x) < rect.left - reach || Math.min(from.x, to.x) > rect.right + reach) continue;
            brushSnow(rim, rect, from, to, elapsed, radius);
            if (event.type === 'touchstart' && !snowMotionPermission) {
                grid.addEventListener('touchend', requestSnowMotion, { ...options, once: true });
            }
        }
    }
    const options = { passive: true, signal: controller.signal };
    grid.addEventListener('mousemove', sweep, options);
    grid.addEventListener('touchstart', sweep, options);
    grid.addEventListener('touchmove', sweep, options);
    grid.snowController = controller;
    activeSnowController = controller;
    bindSnowShake(grid, controller.signal);
}

function stopHolidayEffects() {
    document.getElementById('holiday-lights')?.remove();
    document.getElementById('snow-container')?.remove();
    activeSnowController?.abort();
    activeSnowController = null;
    const grid = document.getElementById('dashboardBlocksContainer');
    if (!grid?.snowController) return;
    delete grid.snowController;
    grid.snowMeltTimer = setTimeout(() => grid.querySelectorAll('.snow-rim').forEach(rim => rim.remove()), 1550);
}

window._isSessionExpired = false;
let sseReconnectTimer = null;

function dismissAllConnectionAlerts() {
    const connToast = document.getElementById('conn-error-toast');
    if (connToast) connToast.remove();
    const fatalOverlay = document.getElementById('fatal-error-overlay');
    if (fatalOverlay) fatalOverlay.remove();
    const offlineToast = document.getElementById('offline-toast');
    if (offlineToast) offlineToast.remove();
}

window._panelOnlineState = window._panelOnlineState || 'online';
let serverRecovery = null;

window.updatePanelOnlineStatus = function(state) {
    const resolved = serverRecovery ? 'recovering'
        : (state === 'offline' || state === 'connecting') ? state : 'online';
    window._panelOnlineState = resolved;
    const isRu = (document.documentElement.lang || '').toLowerCase().startsWith('ru');
    const labels = {
        online: 'Online',
        connecting: isRu ? 'Подключение' : 'Connecting',
        offline: isRu ? 'Офлайн' : 'Offline',
        recovering: isRu ? 'Повтор' : 'Retry',
    };
    document.querySelectorAll('.online-pill').forEach(pill => {
        pill.setAttribute('data-status', resolved);
        const attempt = serverRecovery?.attempts;
        if (serverRecovery) {
            pill.title = (window.I18N?.web_server_rebooting_desc
                || (isRu ? 'Восстановление связи с панелью' : 'Restoring the connection to the panel'));
        } else {
            pill.removeAttribute('title');
        }
        const txt = pill.querySelector('.online-pill-text');
        if (txt) {
            const isMobile = pill.closest('.app-topbar-mobile');
            const label = isMobile && resolved !== 'recovering' ? labels[resolved].toLowerCase() : labels[resolved];
            const text = attempt ? label + ' · ' + attempt : label;
            if (txt.textContent !== text) txt.textContent = text;
        }
    });
};

function initSSE() {
    if (window.location.pathname === '/login' || window.location.pathname.startsWith('/reset_password')) return;
    if (window._isSessionExpired || serverRecovery) return;
    window.updatePanelOnlineStatus('connecting');

    if (sseSource) {
        try { sseSource.close(); } catch (_) { }
        sseSource = null;
    }

    isSseConnected = false;
    if (connectionTimer) clearTimeout(connectionTimer);

    function resetConnectionWatchdog() {
        if (connectionTimer) clearTimeout(connectionTimer);
        connectionTimer = setTimeout(() => {
            diagnoseConnectionIssue(true);
        }, 15000);
    }

    resetConnectionWatchdog();

    try {
        sseSource = new EventSource('/api/events');
    } catch {
        diagnoseConnectionIssue(false);
        return;
    }

    sseSource.onopen = () => {
        isSseConnected = true;
        window.updatePanelOnlineStatus('online');
        resetConnectionWatchdog();
        dismissAllConnectionAlerts();
    };

    sseSource.addEventListener('agent_stats', () => {
        isSseConnected = true;
        window.updatePanelOnlineStatus('online');
        resetConnectionWatchdog();
    });

    sseSource.addEventListener('notifications', (e) => {
        try {
            const data = JSON.parse(e.data);
            if (data.notifications && data.notifications.length > 0) {
                let maxTime = latestNotificationTime;
                data.notifications.slice().reverse().forEach(notif => {
                    if (notif.time > latestNotificationTime) {
                        showToast(notif.text, {notification: notif});
                        if (notif.time > maxTime) maxTime = notif.time;
                    }
                });
                latestNotificationTime = maxTime;
            }
            updateNotifUI(data.notifications, data.unread_count);
        } catch (err) {
            console.error("Error parsing notification event", err);
        }
    });

    sseSource.addEventListener('session_status', (e) => {
        if (e.data === 'expired') {
            handleSessionExpired();
        }
    });

    sseSource.addEventListener('shutdown', () => {
        if (sseSource) {
            try { sseSource.close(); } catch (_) { }
            sseSource = null;
        }
        handleServerRestart();
    });

    sseSource.onerror = () => {
        isSseConnected = false;
        window.updatePanelOnlineStatus('offline');
        diagnoseConnectionIssue(false);
    };

    window.sseSource = sseSource;
    window.dispatchEvent(new CustomEvent('sse:ready', { detail: sseSource }));
    if (typeof window.rebindDashboardSSE === 'function') {
        window.rebindDashboardSSE();
    }
}

async function diagnoseConnectionIssue(isWatchdog = false) {
    if (serverRecovery || window._isSessionExpired || document.getElementById('session-expired-overlay')) return;

    // 1. Client offline check
    if (!navigator.onLine) {
        handleClientOffline();
        return;
    }

    // 2. Client is online. Probe server auth and health.
    try {
        const authRes = await fetch('/api/auth/status', {
            method: 'GET',
            cache: 'no-store'
        });

        if (authRes.status === 401 || authRes.status === 403) {
            handleSessionExpired();
            return;
        }

        if (authRes.ok) {
            // Server is active and session is valid!
            if (isWatchdog) {
                const slowText = (typeof window.I18N !== 'undefined' && window.I18N.web_slow_connection)
                    ? window.I18N.web_slow_connection
                    : "Slow internet connection...";
                showToast(slowText, 'warning');
            } else {
                dismissAllConnectionAlerts();
                if (!sseReconnectTimer && !window._isSessionExpired) {
                    sseReconnectTimer = setTimeout(() => {
                        sseReconnectTimer = null;
                        if (!isSseConnected && !window._isSessionExpired) {
                            initSSE();
                        }
                    }, 2000);
                }
            }
            return;
        }
    } catch (_) {
        // Network error fetching /api/auth/status -> Server is restarting or unreachable!
    }

    // The server is unreachable. Surface retries in the header.
    handleServerRestart();
}

function handleClientOffline() {
    if (window._isSessionExpired || document.getElementById('session-expired-overlay')) return;
    if (document.getElementById('offline-toast')) return;

    const title = (typeof window.I18N !== 'undefined' && window.I18N.web_client_offline) ? window.I18N.web_client_offline : "Отсутствует подключение к интернету";
    const desc = (typeof window.I18N !== 'undefined' && window.I18N.web_client_offline_desc) ? window.I18N.web_client_offline_desc : "Проверьте сетевое соединение Wi-Fi или мобильные данные.";

    const toast = showToast(title, {description: desc, tone: 'error', persistent: true});
    toast.id = 'offline-toast';
}

window.addEventListener('online', () => {
    const offlineToast = document.getElementById('offline-toast');
    if (offlineToast) offlineToast.remove();
    if (!window._isSessionExpired) {
        const onlineText = (typeof window.I18N !== 'undefined' && window.I18N.web_client_online) ? window.I18N.web_client_online : "Подключение к сети восстановлено";
        showToast(onlineText, 'success');
        diagnoseConnectionIssue(false);
    }
});

window.addEventListener('offline', () => {
    window.updatePanelOnlineStatus('offline');
    handleClientOffline();
});

let logoutPending = false;
let leavingPanel = false;

function returnToLogin() {
    if (leavingPanel) return;
    leavingPanel = true;
    const go = () => window.location.replace('/login?logged_out=1');
    if (document.hidden || document.documentElement.matches('.perf-mode, .a11y-mode') ||
        window.matchMedia('(prefers-reduced-motion: reduce)').matches) return go();
    document.body.classList.add('panel-logout');
    window.setTimeout(go, 240);
}

function initSessionSync() {
    if (window.location.pathname === '/login' || window.location.pathname.startsWith('/reset_password')) return;

    window.addEventListener('storage', (e) => {
        if (e.key === 'session_status' && e.newValue && e.newValue.startsWith('logged_out')) {
            returnToLogin();
        }
        if (e.key === 'session_expired_popup' && e.newValue === '1') {
            handleSessionExpired();
        }
    });

    window.addEventListener('pageshow', event => {
        if (event.persisted) window.checkSessionStatus();
    });

    document.addEventListener('submit', async event => {
        if (!event.target.matches('form[action="/logout"]') || event.defaultPrevented) return;
        event.preventDefault();
        if (logoutPending || leavingPanel) return;
        logoutPending = true;
        try {
            const response = await fetch('/logout', {
                method: 'POST',
                headers: { Accept: 'application/json' },
                redirect: 'error'
            });
            if (!response.ok || (await response.json()).status !== 'ok') throw new Error('Logout failed');
        } catch {
            logoutPending = false;
            showToast(document.documentElement.lang === 'ru' ?
                'Не удалось выйти. Попробуйте ещё раз.' : 'Could not sign out. Please try again.', 'error');
            return;
        }
        try {
            localStorage.setItem('session_status', 'logged_out_' + Date.now());
        } catch { /* Storage may be disabled. */ }
        returnToLogin();
    });
}

window.checkSessionStatus = function() {
    if (document.getElementById('session-expired-overlay')) return;

    fetch('/api/auth/status', {
        method: 'GET',
        cache: 'no-store'
    })
        .then(res => {
            if (res.status === 401 || res.status === 403) {
                handleSessionExpired();
            }
        })
        .catch(() => { });
};

let lastUnreadCount = -1;
let lastNotificationsJson = "";
let lastNotificationsList = null;
let notificationOutsideClickBound = false;

function initNotifications() {
    if (window.location.pathname === '/login' || window.location.pathname.startsWith('/reset_password')) return;

    // SPA replaces the entire <nav>, including both notification buttons.
    // Delegating clicks to document keeps the handler alive without cloning
    // or re-binding detached header elements after every route change.
    if (!document.getElementById('notifBtn')) return;
    const dropdown = document.getElementById('notifDropdown');
    if (dropdown) bindNoticeSwipe(dropdown, false, closeNotifications);

    lastNotificationsJson = "";
    if (lastNotificationsList !== null) {
        updateNotifUI(lastNotificationsList, Math.max(0, lastUnreadCount));
    }
    if (notificationOutsideClickBound) return;
    notificationOutsideClickBound = true;
    document.addEventListener('click', (e) => {
        const target = e.target;
        if (target.closest('#notifClearBtn')) {
            clearNotifications(e);
            return;
        }
        if (target.closest('#notifBtn') || target.closest('#mobileNotifBtn')) {
            toggleNotifications();
        } else if (!target.closest('#notifDropdown')) {
            if (typeof closeNotifications === 'function') closeNotifications();
        }
        if (!target.closest('#mobileSettingsDropdown') && !target.closest('#mobileSettingsBtn')) {
            if (typeof closeMobileSettings === 'function') closeMobileSettings();
        }
    });
}

function handleSessionExpired() {
    if (logoutPending || leavingPanel) return;
    if (window._isSessionExpired || document.getElementById('session-expired-overlay')) return;
    window._isSessionExpired = true;
    stopServerRecovery();
    window.updatePanelOnlineStatus('offline');

    try {
        sessionStorage.setItem('session_expired_popup', '1');
        localStorage.setItem('session_expired_popup', '1');
    } catch (_) { }

    if (window.sseSource) {
        try { window.sseSource.close(); } catch (_) { }
        window.sseSource = null;
    }
    if (window.nodesMonitorSSESource) {
        try { window.nodesMonitorSSESource.close(); } catch (_) { }
        window.nodesMonitorSSESource = null;
    }
    if (window.servicesSSESource) {
        try { window.servicesSSESource.close(); } catch (_) { }
        window.servicesSSESource = null;
    }
    if (window.logSSESource) {
        try { window.logSSESource.close(); } catch (_) { }
        window.logSSESource = null;
    }

    dismissAllConnectionAlerts();

    const title = (typeof window.I18N !== 'undefined' && window.I18N.web_session_expired) ? window.I18N.web_session_expired : "Сессия истекла";
    const msg = (typeof window.I18N !== 'undefined' && window.I18N.web_session_expired_desc)
        ? window.I18N.web_session_expired_desc
        : ((typeof window.I18N !== 'undefined' && window.I18N.web_please_relogin) ? window.I18N.web_please_relogin : "Время вашей сессии истекло или доступ был отозван. Пожалуйста, выполните вход повторно.");
    const btnText = (typeof window.I18N !== 'undefined' && window.I18N.web_login_btn) ? window.I18N.web_login_btn : "Войти";

    const overlay = document.createElement('div');
    overlay.id = 'session-expired-overlay';
    overlay.className = 'fixed inset-0 z-[10001] bg-white/40 dark:bg-black/60 backdrop-blur-md flex items-center justify-center p-4 transition-opacity duration-300 opacity-0';

    window.setSafeHTML(overlay, `
        <div class="bg-white dark:bg-gray-800 rounded-3xl shadow-2xl p-8 max-w-sm w-full text-center border border-gray-200 dark:border-white/10 transform scale-95 transition-transform duration-300">
            <div class="mb-4 text-amber-500 mx-auto bg-amber-100 dark:bg-amber-900/30 w-16 h-16 flex items-center justify-center rounded-2xl shadow-inner">
                <svg xmlns="http://www.w3.org/2000/svg" class="h-8 w-8 text-amber-600 dark:text-amber-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
                </svg>
            </div>
            <h3 class="text-xl font-bold text-gray-900 dark:text-white mb-2">${title}</h3>
            <p class="text-gray-500 dark:text-gray-400 mb-6 text-sm leading-relaxed">${msg}</p>
            <a href="/login?expired=1" class="block w-full py-3 px-4 bg-blue-600 hover:bg-blue-500 text-white rounded-xl font-bold transition shadow-lg shadow-blue-500/20 active:scale-95 text-sm">
                ${btnText}
            </a>
        </div>
    `);

    document.body.appendChild(overlay);
    document.body.style.overflow = 'hidden';
    const modals = document.querySelectorAll('[id$="Modal"]');
    modals.forEach(m => { m.classList.add('hidden'); });

    requestAnimationFrame(() => {
        overlay.classList.remove('opacity-0');
        const card = overlay.querySelector('div');
        if (card) {
            card.classList.remove('scale-95');
            card.classList.add('scale-100');
        }
    });
}
window.handleSessionExpired = handleSessionExpired;

function handleConnectionError() {
    diagnoseConnectionIssue(false);
}
window.handleConnectionError = handleConnectionError;

function retrySSEStream() {
    diagnoseConnectionIssue(false);
}
window.retrySSEStream = retrySSEStream;

document.addEventListener('app:action:retry-sse', () => {
    retrySSEStream();
});

function handleFatalConnectionError() {
    diagnoseConnectionIssue(false);
}
window.handleFatalConnectionError = handleFatalConnectionError;

function stopServerRecovery() {
    if (!serverRecovery) return;
    clearTimeout(serverRecovery.timer);
    serverRecovery.controller.abort();
    serverRecovery = null;
}

function handleServerRestart() {
    if (serverRecovery || window._isSessionExpired || document.getElementById('session-expired-overlay')) return;

    dismissAllConnectionAlerts();
    if (sseSource) {
        sseSource.close();
        sseSource = null;
        window.sseSource = null;
    }
    isSseConnected = false;

    const recovery = { attempts: 0, timer: null, controller: new AbortController() };
    serverRecovery = recovery;
    window.updatePanelOnlineStatus('recovering');

    async function checkServerHealth() {
        if (serverRecovery !== recovery) return;

        recovery.attempts++;
        window.updatePanelOnlineStatus('recovering');

        try {
            const response = await fetch('/api/auth/status', {
                cache: 'no-store',
                signal: recovery.controller.signal
            });
            if (serverRecovery !== recovery) return;

            if (response.status === 200) {
                stopServerRecovery();
                initSSE();
                return;
            }

            if (response.status === 401 || response.status === 403) {
                handleSessionExpired();
                return;
            }
        } catch (_) {
            // Keep retrying while the recovery is active.
        }

        if (serverRecovery === recovery) {
            recovery.timer = setTimeout(checkServerHealth, 2000);
        }
    }

    recovery.timer = setTimeout(checkServerHealth, 2000);
}
window.handleServerRestart = handleServerRestart;

let notificationClearInProgress = false;

function sendNotificationClear() {
    return fetch('/api/notifications/clear', {
        method: 'POST',
        credentials: 'same-origin'
    });
}

async function clearNotifications(e) {
    if (e) {
        e.preventDefault();
        e.stopPropagation();
    }
    if (notificationClearInProgress) return;

    const clearBtn = document.getElementById('notifClearBtn');
    notificationClearInProgress = true;
    if (clearBtn) clearBtn.disabled = true;

    try {
        const message = (typeof window.I18N !== 'undefined' && window.I18N.web_clear_notif_confirm)
            || "Clear all notifications?";
        const title = typeof window.I18N !== 'undefined' ? window.I18N.modal_title_confirm : undefined;
        if (!await window.showModalConfirm(message, title)) return;

        let response = await sendNotificationClear();
        let errorMessage = '';
        if (!response.ok) {
            errorMessage = `HTTP ${response.status}`;
            try {
                const body = await response.json();
                if (body && typeof body.error === 'string') errorMessage = body.error;
            } catch (_) { /* HTTP status remains available without JSON */ }

            // An authenticated session can outlive its one-hour CSRF token.
            // Refresh it via the authenticated status endpoint, then retry once.
            if (response.status === 403 && errorMessage === 'Invalid CSRF token') {
                const auth = await fetch('/api/auth/status', {
                    method: 'GET', credentials: 'same-origin', cache: 'no-store'
                });
                if (auth.ok) {
                    response = await sendNotificationClear();
                    errorMessage = `HTTP ${response.status}`;
                    if (!response.ok) {
                        try {
                            const body = await response.json();
                            if (body && typeof body.error === 'string') errorMessage = body.error;
                        } catch (_) { /* Retain HTTP status */ }
                    }
                }
            }
        }
        if (!response.ok) throw new Error(errorMessage);

        const result = await response.json();
        if (!result || result.status !== 'ok') {
            throw new Error('Notification clear was not confirmed by the server');
        }
        // The shared API/SSE cutoff is committed; make the local list match immediately.
        updateNotifUI([], 0);
        if (typeof window.showToast === 'function') {
            window.showToast((typeof window.I18N !== 'undefined' && window.I18N.web_notifications_cleared)
                || 'Notifications cleared', 'success');
        }
    } catch (error) {
        console.error('Clear notifications error:', error);
        if (typeof window.showToast === 'function') {
            const prefix = (typeof window.I18N !== 'undefined' && window.I18N.web_error_short) || 'Error';
            window.showToast(`${prefix}: ${error.message || error}`, 'error');
        }
    } finally {
        notificationClearInProgress = false;
        if (clearBtn && clearBtn.isConnected) clearBtn.disabled = false;
    }
}
window.clearNotifications = clearNotifications;

function updateNotifUI(list, count) {
    const badge = document.getElementById('notifBadge');
    const listContainer = document.getElementById('notifList');
    const bellIcon = document.querySelector('#notifBtn svg');

    // Skip if notification elements don't exist on this page
    if (!badge || !listContainer) return;

    if (count > 0) {
        const badgeText = count > 99 ? '99+' : String(count);
        setSafeText(badge, badgeText);
        badge.classList.remove('hidden');
        document.querySelectorAll('.mobile-notif-badge').forEach(el => {
            setSafeText(el, badgeText);
            el.classList.remove('hidden');
        });
        if (lastUnreadCount !== -1 && count > lastUnreadCount) {
            if (bellIcon) {
                bellIcon.classList.add('notif-bell-shake');
                setTimeout(() => bellIcon.classList.remove('notif-bell-shake'), 500);
            }
            if (document.visibilityState === 'hidden' && 'Notification' in window && Notification.permission === 'granted' && list && list.length > 0) {
                try {
                    const rawText = list[0].text || '';
                    const parsedDoc = new DOMParser().parseFromString(rawText, 'text/html');
                    const cleanBody = (parsedDoc.body.textContent || '').trim();
                    if (window.swRegistration && window.swRegistration.showNotification) {
                        window.swRegistration.showNotification(document.title || 'VPS Control Panel', {
                            body: cleanBody,
                            icon: '/static/favicons/android-chrome-192x192.png',
                            badge: '/static/favicons/favicon-32x32.png',
                            tag: 'vps-foreground-alert'
                        });
                    }
                } catch (e) {
                    console.debug('Foreground notif error:', e);
                }
            }
        }
    } else {
        badge.classList.add('hidden');
        document.querySelectorAll('.mobile-notif-badge').forEach(el => el.classList.add('hidden'));
    }

    lastUnreadCount = count;
    lastNotificationsList = list;

    const clearBtn = document.getElementById('notifClearBtn');
    if (clearBtn) {
        if (list.length > 0) clearBtn.classList.remove('hidden');
        else clearBtn.classList.add('hidden');
    }

    // Keep the opening snapshot visible while the server acknowledges the read.
    const viewing = document.getElementById('notifDropdown')?.classList.contains('show');
    if (!viewing || !list.length) unreadNotices.clear();
    else {
        const visible = new Set(list.map(n => n.id ?? n.time));
        for (const id of unreadNotices) {
            if (!visible.has(id)) unreadNotices.delete(id);
        }
    }
    list.slice(0, count).forEach(n => unreadNotices.add(n.id ?? n.time));
    const listJson = JSON.stringify([list, Array.from(unreadNotices), new Date().toDateString()]);
    if (listJson === lastNotificationsJson) return;
    lastNotificationsJson = listJson;

    if (list.length === 0) {
        renderNoticeFilters(listContainer, list);
        const toggle = document.getElementById('notifGroupBtn');
        if (toggle) toggle.hidden = true;
        window.setSafeHTML(listContainer, `<div class="p-4 text-center text-gray-500 text-sm">${escapeHtml((typeof window.I18N !== 'undefined' ? window.I18N.web_no_notifications : "No notifications"))}</div>`);
    } else {
        renderNoticeList(listContainer, list);
    }
}

function acknowledgeNotices() {
    const snapshot = lastNotificationsList;
    if (lastUnreadCount <= 0 || !snapshot?.length) return;
    fetch('/api/notifications/read', {method: 'POST'}).then(response => {
        if (response.ok && lastNotificationsList?.[0]?.time === snapshot[0].time) {
            updateNotifUI(lastNotificationsList, 0);
        }
    }).catch(err => console.debug('Notification read failed', err));
}

function toggleNotifications() {
    const dropdown = document.getElementById('notifDropdown');
    if (!dropdown) return;
    if (dropdown.classList.contains('show')) closeNotifications();
    else {
        if (typeof closeMobileSettings === 'function') closeMobileSettings();
        dropdown.classList.remove('hidden');
        setTimeout(() => {
            dropdown.classList.add('show');
            acknowledgeNotices();
        }, 10);
    }
}
window.toggleNotifications = toggleNotifications;
window.closeNotifications = closeNotifications;

function closeNotifications() {
    const d = document.getElementById('notifDropdown');
    if (d && d.classList.contains('show')) {
        d.classList.remove('show');
        acknowledgeNotices();
        if (lastNotificationsList) updateNotifUI(lastNotificationsList, lastUnreadCount);
        setTimeout(() => {
            if (!d.classList.contains('show')) d.classList.add('hidden');
        }, 200);
    }
}

let mobileSettingsCloseTimer = null;
let sheetGlassTimer;

// Keep native blur during motion. Build the refraction maps only at rest.
function settleSheetGlass(card) {
    clearTimeout(sheetGlassTimer);
    if (!card || !window.refreshLiquidGlass || document.documentElement.classList.contains('perf-mode')) return;
    sheetGlassTimer = setTimeout(() => {
        if (!card.isConnected || !card.closest('.is-open') || card.classList.contains('is-dragging')) return;
        card.classList.add('is-settled');
        window.refreshLiquidGlass();
    }, 260);
}

function resetMoreSheetCard(dropdown) {
    const card = dropdown?.querySelector('.more-sheet-card');
    if (card) {
        card.classList.remove('is-dragging', 'is-dismissing', 'is-settled');
        card.style.transform = '';
        card.style.opacity = '';
        card.style.removeProperty('--sheet-exit-y');
    }
}

function toggleMobileSettings(e) {
    if (e) e.stopPropagation();
    const dropdown = document.getElementById('mobileSettingsDropdown');
    if (!dropdown) return;

    const isOpen = !dropdown.classList.contains('hidden') && dropdown.classList.contains('is-open');
    if (isOpen) {
        closeMobileSettings();
    } else {
        clearTimeout(mobileSettingsCloseTimer);
        mobileSettingsCloseTimer = null;
        if (typeof closeNotifications === 'function') closeNotifications();
        resetMoreSheetCard(dropdown);
        dropdown.classList.remove('hidden', 'is-open');
        syncThemeGlider(true);
        void dropdown.offsetWidth;
        dropdown.classList.add('is-open');
        settleSheetGlass(dropdown.querySelector('.more-sheet-card'));
    }
}

function closeMobileSettings(immediate = false) {
    clearTimeout(sheetGlassTimer);
    const dropdown = document.getElementById('mobileSettingsDropdown');
    clearTimeout(mobileSettingsCloseTimer);
    mobileSettingsCloseTimer = null;
    if (!dropdown) return;

    if (dropdown.classList.contains('hidden')) {
        dropdown.classList.remove('is-open');
        resetMoreSheetCard(dropdown);
        return;
    }

    const noAnim = Boolean(immediate)
        || document.documentElement.classList.contains('perf-mode')
        || (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);

    dropdown.querySelector('.more-sheet-card')?.classList.remove('is-settled');
    dropdown.classList.remove('is-open');
    if (noAnim) {
        dropdown.classList.add('hidden');
        resetMoreSheetCard(dropdown);
    } else {
        mobileSettingsCloseTimer = setTimeout(() => {
            mobileSettingsCloseTimer = null;
            if (!dropdown.classList.contains('is-open')) {
                dropdown.classList.add('hidden');
                resetMoreSheetCard(dropdown);
            }
        }, 250);
    }
}
window.closeMobileSettings = closeMobileSettings;
window.toggleMobileSettings = toggleMobileSettings;

// Delegate so both liquid switches still work after the panel navigation is replaced.
(function initLiquidSwitchDrag() {
    let drag;
    let draggedTrack;

    document.addEventListener('pointerdown', event => {
        if (!event.isPrimary || event.button !== 0) return;
        draggedTrack = null;
        const track = event.target.closest('#mobileSettingsDropdown .liquid-switch');
        if (!track) return;
        const control = track.closest('[role="switch"]') || track.closest('label')?.control;
        if (!control || control.disabled) return;

        const travel = track.clientWidth - track.querySelector('.liquid-switch-lens').offsetWidth - 4;
        const checked = control.matches(':checked, [aria-checked="true"]');
        drag = { track, control, travel, checked, start: event.clientX, id: event.pointerId };
    });

    document.addEventListener('pointermove', event => {
        if (drag?.id !== event.pointerId) return;
        const delta = event.clientX - drag.start;
        if (drag.position === undefined && Math.abs(delta) < 5) return;
        if (drag.position === undefined) drag.track.setPointerCapture(event.pointerId);
        drag.position = Math.max(0, Math.min(drag.travel, (drag.checked ? drag.travel : 0) + delta));
        drag.track.setAttribute('data-dragging', '');
        drag.track.style.setProperty('--liquid-drag', drag.position + 'px');
        drag.track.style.setProperty('--liquid-fill', (drag.position / drag.travel) * 100 + '%');
    });

    function finish(event) {
        if (drag?.id !== event.pointerId) return;
        const { track, control, travel, checked, position } = drag;
        drag = null;
        track.removeAttribute('data-dragging');
        track.style.removeProperty('--liquid-drag');
        track.style.removeProperty('--liquid-fill');
        if (event.type !== 'pointerup' || position === undefined) return;

        draggedTrack = track;
        if ((position >= travel / 2) !== checked) {
            control.click();
            if (event.isTrusted && event.pointerType === 'touch' &&
                control.matches(':checked, [aria-checked="true"]') !== checked) playToggleHaptic(control);
        }
    }

    document.addEventListener('pointerup', finish);
    document.addEventListener('pointercancel', finish);
    document.addEventListener('lostpointercapture', finish);
    document.addEventListener('click', event => {
        if (!event.isTrusted || !draggedTrack?.contains(event.target)) return;
        draggedTrack = null;
        event.preventDefault();
        event.stopImmediatePropagation();
    }, true);
})();

let moreSheetSwipeBound = false;
function initMoreSheetSwipe() {
    if (moreSheetSwipeBound) return;
    moreSheetSwipeBound = true;

    let dragState = null;

    document.addEventListener('pointerdown', (e) => {
        if (e.button !== 0 && e.pointerType === 'mouse') return;
        const dropdown = document.getElementById('mobileSettingsDropdown');
        if (!dropdown || dropdown.classList.contains('hidden') || !dropdown.classList.contains('is-open')) return;
        const card = dropdown.querySelector('.more-sheet-card');
        if (!card) return;

        const handleZone = e.target.closest('[data-more-sheet-handle]');
        const insideCard = e.target.closest('#mobileSettingsDropdown .more-sheet-card');
        if (!handleZone && !insideCard) return;
        if (!handleZone && card.scrollHeight > card.clientHeight) return;

        if (!handleZone && e.target.closest('a, button, input, label, [role="switch"]')) {
            return;
        }

        dragState = {
            pointerId: e.pointerId,
            dropdown,
            card,
            startY: e.clientY,
            startTime: Date.now(),
            fadeDistance: Math.max(160, card.offsetHeight * 0.65),
            startedOnHandle: Boolean(handleZone),
            dy: 0
        };
        if (handleZone && typeof handleZone.setPointerCapture === 'function') {
            try { handleZone.setPointerCapture(e.pointerId); } catch (_) {}
        }
    });

    document.addEventListener('pointermove', (e) => {
        if (!dragState || e.pointerId !== dragState.pointerId) return;
        const dy = e.clientY - dragState.startY;
        dragState.dy = dy;

        if (!dragState.card.classList.contains('is-dragging') && Math.abs(dy) > 3) {
            clearTimeout(sheetGlassTimer);
            dragState.card.classList.remove('is-settled');
            dragState.card.classList.add('is-dragging');
        }

        if (dy > 4 || dragState.startedOnHandle) {
            e.preventDefault();
        }

        const offset = dy >= 0 ? dy : Math.max(-18, dy * 0.18);
        const progress = Math.min(1, Math.max(0, dy / dragState.fadeDistance));
        dragState.card.style.transform = `translate3d(0, ${offset}px, 0)`;
        // Fade the complete glass surface, including its backdrop, as one layer.
        dragState.card.style.opacity = String(1 - progress * progress * (3 - 2 * progress));
    }, { passive: false });

    function finishDrag(e) {
        if (!dragState || e.pointerId !== dragState.pointerId) return;
        const state = dragState;
        dragState = null;

        const { dropdown, card, dy, startTime, startedOnHandle } = state;
        if (!dropdown.classList.contains('is-open')) return;
        const dt = Math.max(1, Date.now() - startTime);
        const velocity = dy / dt;

        // Commit the last pointer position before transitioning to the end state.
        if (card.classList.contains('is-dragging')) void card.offsetWidth;
        card.classList.remove('is-dragging');
        card.style.transform = '';
        card.style.opacity = '';
        if (!card.classList.contains('is-settled')) settleSheetGlass(card);
        if (e.type === 'pointercancel') return;

        const isHandleTap = startedOnHandle && Math.abs(dy) < 8 && dt < 280;
        const shouldDismiss = dy >= 60 || (velocity >= 0.4 && dy >= 20);

        if (shouldDismiss) {
            card.classList.add('is-dismissing');
            card.style.setProperty('--sheet-exit-y', `${dy + 96}px`);
        }
        if (isHandleTap || shouldDismiss) closeMobileSettings(false);
    }

    document.addEventListener('pointerup', finishDrag);
    document.addEventListener('pointercancel', finishDrag);

    document.addEventListener('keydown', (e) => {
        if ((e.key === 'Enter' || e.key === ' ') && e.target.closest?.('[data-more-sheet-handle]')) {
            e.preventDefault();
            closeMobileSettings();
        }
    });
}
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initMoreSheetSwipe);
} else {
    initMoreSheetSwipe();
}

function syncThemeGlider(immediate = false) {
    const segment = document.getElementById('mobileThemeSegment');
    if (!segment) return;

    let glider = segment.querySelector('.theme-segment-glider');
    if (!glider) {
        glider = document.createElement('div');
        glider.className = 'theme-segment-glider';
        segment.prepend(glider);
    }

    const activeEl = segment.querySelector('button.is-active');
    if (!activeEl) return;

    const width = activeEl.offsetWidth;
    const height = activeEl.offsetHeight;
    const left = activeEl.offsetLeft;
    const top = activeEl.offsetTop;

    if (width === 0 || height === 0) return;

    if (immediate || !glider.classList.contains('glider-ready')) {
        glider.style.transition = 'none';
        glider.style.width = `${width}px`;
        glider.style.height = `${height}px`;
        glider.style.transform = `translate3d(${left}px, ${top}px, 0)`;
        glider.style.opacity = '1';
        void glider.offsetWidth;
        glider.style.transition = '';
        glider.classList.add('glider-ready');
    } else {
        glider.style.width = `${width}px`;
        glider.style.height = `${height}px`;
        glider.style.transform = `translate3d(${left}px, ${top}px, 0)`;
        glider.style.opacity = '1';
    }
}
window.syncThemeGlider = syncThemeGlider;
window.addEventListener('resize', () => syncThemeGlider(true));

window.toggleTheme = function(event) {
    const themes = ["light", "dark", "amoled"];
    let currentTheme = getResolvedTheme();

    const currentIndex = themes.indexOf(currentTheme);
    const nextTheme = themes[(currentIndex + 1) % themes.length];

    setThemeDirect(nextTheme, event || window.event);
}

function applyThemeDirect(resolvedTheme) {
    localStorage.setItem("theme", resolvedTheme);
    document.documentElement.classList.toggle('dark', resolvedTheme === 'dark' || resolvedTheme === 'amoled');
    document.documentElement.classList.toggle('amoled', resolvedTheme === 'amoled');
    applyThemeUI(resolvedTheme);
    window.dispatchEvent(new Event("themeChanged"));
}

function setThemeDirect(theme, event) {
    const ev = event || window.event;
    if (ev && typeof ev.stopPropagation === 'function') ev.stopPropagation();

    const resolvedTheme = (!theme || theme === 'system')
        ? ((window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) ? 'dark' : 'light')
        : theme;

    if (document.startViewTransition
        && !window.matchMedia('(prefers-reduced-motion: reduce)').matches
        && !window.matchMedia('(max-width: 767px)').matches) {
        document.startViewTransition(function() {
            applyThemeDirect(resolvedTheme);
        });
    } else {
        applyThemeDirect(resolvedTheme);
    }
}
window.setThemeDirect = setThemeDirect;

function applyThemeUI(t) {
    if (!t || t === 'system') {
        t = (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) ? 'dark' : 'light';
    }
    ['iconSystem', 'iconSun', 'iconMoon', 'iconAmoled'].forEach(id => { document.getElementById(id)?.classList.add('hidden'); });
    
    if (t === 'light') {
        document.getElementById('iconSun')?.classList.remove('hidden');
    } else if (t === 'dark') {
        document.getElementById('iconMoon')?.classList.remove('hidden');
    } else if (t === 'amoled') {
        document.getElementById('iconAmoled')?.classList.remove('hidden');
    }
    
    // Interactive segmented control style for active theme
    const themeBtnIds = ['mThemeLight', 'mThemeDark', 'mThemeAmoled'];
    themeBtnIds.forEach(id => {
        const el = document.getElementById(id);
        if (el) {
            el.classList.remove('is-active', 'bg-white', 'shadow-sm', 'text-gray-900', 'dark:bg-gray-600', 'dark:text-white', 'hover:bg-gray-200', 'dark:hover:bg-gray-800');
            el.classList.add('text-gray-500', 'dark:text-gray-400');
        }
    });

    const activeEl = document.getElementById(
        t === 'light' ? 'mThemeLight' : t === 'dark' ? 'mThemeDark' : 'mThemeAmoled'
    );
    if (activeEl) {
        activeEl.classList.remove('text-gray-500', 'dark:text-gray-400');
        activeEl.classList.add('is-active');
        syncThemeGlider(false);
    }
}
window.applyThemeUI = applyThemeUI;

if (window.matchMedia) {
    window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', e => {
        const stored = localStorage.getItem('theme');
        if (!stored || stored === 'system') {
            const next = e.matches ? 'dark' : 'light';
            document.documentElement.classList.toggle('dark', e.matches);
            document.documentElement.classList.remove('amoled');
            applyThemeUI(next);
            window.dispatchEvent(new Event("themeChanged"));
        }
    });
}

function handleVisualViewportResize() {
    if (!activeMobileModal) return;
    const viewport = window.visualViewport;
    const keyboardHeight = window.innerHeight - viewport.height;
    activeMobileModal.style.height = '100dvh';
    activeMobileModal.style.paddingBottom = `${Math.max(0, keyboardHeight)}px`;
    activeMobileModal.style.top = '0';
}

function handleModalInputClick(e) {
    const el = e.target.closest('input, textarea, select');
    if (el) {
        el.scrollIntoView({
            behavior: 'smooth',
            block: 'center'
        });
    }
}

function animateModalOpen(modal, isInput = false) {
    if (!modal) return;


    if (modalCloseTimer) {
        clearTimeout(modalCloseTimer);
        modalCloseTimer = null;
    }

    const isMobile = window.innerWidth < 640;
    const card = modal.firstElementChild;

    // Guard against the same modal being "opened" twice in a row (e.g. duplicate click
    // events) without a matching close, which would desync the shared lock counter below.
    if (!openModalSet.has(modal)) {
        openModalSet.add(modal);

        // Only the first modal in a stack should capture/lock scroll; nested modals (e.g. billing
        // modal opened on top of the node modal) must not overwrite the original scroll position.
        if (openModalStackCount === 0) {
            bodyScrollTop = window.scrollY;

            if (isMobile) {
                document.body.style.position = 'fixed';
                document.body.style.top = `-${bodyScrollTop}px`;
                document.body.style.width = '100%';
                document.body.style.overflow = 'hidden';
            } else {
                document.body.style.overflow = 'hidden';
            }
        }
        openModalStackCount += 1;
    }

    modal.classList.remove('hidden');
    modal.classList.add('flex');

    modal.style.height = '';
    modal.style.top = '';
    modal.style.paddingBottom = '';
    modal.style.transition = '';
    modal.style.willChange = '';

    if (isMobile && isInput) {
        activeMobileModal = modal;
        modal.style.willChange = 'padding-bottom';
        modal.style.transition = 'padding-bottom 0.3s cubic-bezier(0.2, 0, 0, 1)';

        if (window.visualViewport) {
            window.visualViewport.addEventListener('resize', handleVisualViewportResize);
            window.visualViewport.addEventListener('scroll', handleVisualViewportResize);
            handleVisualViewportResize();
        } else {
            modal.style.height = '100dvh';
        }

        modal.addEventListener('click', handleModalInputClick);
        modal.classList.add('items-center', 'overflow-y-auto');
        modal.classList.remove('items-start', 'pt-4', 'pt-20');

        if (card) {
            card.classList.add('my-auto');
            card.style.marginBottom = 'auto';
        }

    } else {
        if (activeMobileModal === modal) {
            if (window.visualViewport) {
                window.visualViewport.removeEventListener('resize', handleVisualViewportResize);
                window.visualViewport.removeEventListener('scroll', handleVisualViewportResize);
            }
            activeMobileModal = null;
        }

        modal.classList.add('items-center');
        modal.classList.remove('items-start', 'pt-4', 'pt-20', 'overflow-y-auto');

        if (card) {
            card.classList.add('my-auto');
            card.style.marginBottom = '';
        }

        if (isMobile) {
            modal.style.height = '100dvh';
        } else {
            modal.style.height = '';
        }
    }

    if (card) {
        card.style.opacity = '0';
        card.style.transform = 'scale(0.95)';
        requestAnimationFrame(() => {
            requestAnimationFrame(() => {
                card.style.opacity = '1';
                card.style.transform = 'scale(1)';
            });
        });
    }
}

function animateModalClose(modal) {
    if (!modal) return;
    const card = modal.firstElementChild;
    if (card) {
        card.style.opacity = '0';
        card.style.transform = 'scale(0.95)';
    }

    if (activeMobileModal === modal && window.visualViewport) {
        window.visualViewport.removeEventListener('resize', handleVisualViewportResize);
        window.visualViewport.removeEventListener('scroll', handleVisualViewportResize);
        activeMobileModal = null;
    }

    modal.removeEventListener('click', handleModalInputClick);

    // Only decrement once per modal — guards against double-close calls (overlay click +
    // explicit close button both firing) desyncing the shared lock counter.
    if (openModalSet.has(modal)) {
        openModalSet.delete(modal);
        openModalStackCount = Math.max(0, openModalStackCount - 1);
    }

    modalCloseTimer = setTimeout(() => {
        modal.classList.add('hidden');
        modal.classList.remove('flex');

        // Only unlock/restore scroll once the last modal in the stack has closed.
        if (openModalStackCount === 0) {
            const scrollYToRestore = (document.body.style.position === 'fixed')
                ? Math.abs(parseInt(document.body.style.top || '0'))
                : bodyScrollTop;

            if (document.body.style.position === 'fixed') {
                document.body.style.position = '';
                document.body.style.top = '';
                document.body.style.width = '';
            }
            document.body.style.overflow = '';

            // Restore original scroll behavior temporarily
            const rootEl = document.documentElement;
            const originalBehavior = rootEl.style.scrollBehavior;
            rootEl.style.scrollBehavior = 'auto';

            // Instantly jump to the original scroll position
            window.scrollTo(0, scrollYToRestore);

            // Restore smooth scrolling if it was previously enabled
            setTimeout(() => {
                rootEl.style.scrollBehavior = originalBehavior;
            }, 50);
        }

        modal.style.height = '';
        modal.style.top = '';
        modal.style.paddingBottom = '';
        modal.style.transition = '';
        modal.style.willChange = '';

        modal.classList.remove('items-start', 'pt-4', 'overflow-y-auto');
        modal.classList.add('items-center');

        if (card) {
            card.classList.add('my-auto');
            card.style.marginBottom = '';
        }
        modalCloseTimer = null;
    }, 200);
}

let sysModalResolve = null;

function closeSystemModal(result) {
    // Resolve the pending confirmation before any visual clean-up. A rendering
    // or animation error must not swallow the user's OK and leave API work stuck.
    const resolve = sysModalResolve;
    sysModalResolve = null;
    if (resolve) resolve(result);

    const modal = document.getElementById('systemModal');
    if (modal) {
        try {
            animateModalClose(modal);
        } catch (error) {
            console.error('System modal close animation failed:', error);
            modal.classList.add('hidden');
            modal.classList.remove('flex');
        }
    }
}
window.closeSystemModal = closeSystemModal;

function _showSystemModalBase(title, message, type = 'alert', placeholder = '', inputType = 'text') {
    return new Promise((resolve) => {
        sysModalResolve = resolve;
        const modal = document.getElementById('systemModal');
        if (!modal) {
            resolve(type === 'confirm' ? confirm(message) : prompt(message, placeholder));
            return;
        }

        if (typeof window.I18N !== 'undefined') {
            const btnCancel = document.getElementById('sysModalCancel');
            const btnOk = document.getElementById('sysModalOk');
            if (btnCancel && window.I18N.modal_btn_cancel) btnCancel.innerText = window.I18N.modal_btn_cancel;
            if (btnOk && window.I18N.modal_btn_ok) btnOk.innerText = window.I18N.modal_btn_ok;
        }

        const t = (typeof window.I18N !== 'undefined' && window.I18N['modal_title_' + type]) ? window.I18N['modal_title_' + type] : (title || 'Alert');
        document.getElementById('sysModalTitle').innerText = t;
        const msgEl = document.getElementById('sysModalMessage');
        if (msgEl) {
            const lines = String(message || '').split('\n');
            const nodes = [];
            lines.forEach((line, idx) => {
                if (idx > 0) nodes.push(document.createElement('br'));
                nodes.push(document.createTextNode(line));
            });
            msgEl.replaceChildren(...nodes);
        }

        const input = document.getElementById('sysModalInput');
        const cancel = document.getElementById('sysModalCancel');
        if (input) input.classList.toggle('hidden', type !== 'prompt');
        if (cancel) cancel.classList.toggle('hidden', type === 'alert');

        animateModalOpen(modal, type === 'prompt');

        if (type === 'prompt' && input) {
            input.value = '';
            input.placeholder = placeholder;

            if (inputType === 'number') {
                input.type = 'number';
                input.inputMode = 'numeric';
                input.pattern = '[0-9]*';
            } else {
                input.type = 'text';
                input.inputMode = 'text';
                input.removeAttribute('pattern');
            }

            setTimeout(() => input.focus(), 100);
            input.onkeydown = (e) => {
                if (e.key === 'Enter') {
                    const okBtn = document.getElementById('sysModalOk');
                    if (okBtn) okBtn.click();
                }
            };
        }

        const okBtn = document.getElementById('sysModalOk');
        if (okBtn) okBtn.onclick = () => closeSystemModal(type === 'prompt' ? (input ? input.value : true) : true);
        if (cancel) cancel.onclick = () => closeSystemModal(type === 'prompt' ? null : false);
    });
}
window.showModalAlert = (m, t) => _showSystemModalBase(t || 'Alert', m, 'alert');
window.showModalConfirm = (m, t) => _showSystemModalBase(t || 'Confirm', m, 'confirm');
window.showModalPrompt = (m, t, p, it) => _showSystemModalBase(t || 'Prompt', m, 'prompt', p, it);

window.animateModalOpen = animateModalOpen;
window.animateModalClose = animateModalClose;

window.clearLogs = function() {
    return window.runMaintenanceAction({
        buttonId: 'clearLogsBtn', url: '/api/logs/clear', payload: { type: 'all' },
        confirmText: window.I18N.web_clear_logs_confirm,
        doneText: window.I18N.web_logs_cleared_alert || 'Cleared!', busyText: window.I18N.web_logs_clearing,
    });
};

window.resetTrafficSettings = function() {
    return window.runMaintenanceAction({
        buttonId: 'resetTrafficBtn', url: '/api/traffic/reset',
        confirmText: window.I18N.web_traffic_reset_confirm || 'Are you sure? This will zero out the counters.',
        doneText: window.I18N.web_traffic_reset_no_emoji || 'Done!',
    });
};

document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
        const forecast = document.querySelector('.billing-forecast-box:not([hidden])');
        if (forecast) {
            forecast.hidden = true;
            return;
        }
        const modals = document.querySelectorAll('[id$="Modal"]');
        modals.forEach(modal => {
            if (!modal.classList.contains('hidden')) {
                if (modal.id === 'nodeModal' && typeof window.closeNodeModal === 'function') {
                    window.closeNodeModal();
                } else if (modal.id === 'addNodeModal' && typeof closeAddNodeModal === 'function') {
                    closeAddNodeModal();
                } else if (modal.id === 'systemModal' && typeof closeSystemModal === 'function') {
                    closeSystemModal(null);
                } else if (modal.id === 'servicesEditModal' && typeof window.closeServicesEditModal === 'function') {
                    window.closeServicesEditModal();
                } else if (modal.id === 'serviceInfoModal' && typeof window.closeServiceInfoModal === 'function') {
                    window.closeServiceInfoModal();
                } else if (modal.id === 'agentIpsModal' && typeof window.closeAgentIpsModal === 'function') {
                    window.closeAgentIpsModal();
                } else if (modal.id === 'genericHintModal' && typeof closeHintModal === 'function') {
                    closeHintModal();
                }
                else {
                    modal.classList.add('hidden');
                    modal.classList.remove('flex');
                }
            }
        });
    }
});

// --- UI Modes Toggles (Perf Mode & A11y Mode) ---
let perfRestoreFrame;
function togglePerfMode() {
    const root = document.documentElement;
    cancelAnimationFrame(perfRestoreFrame);
    clearTimeout(sheetGlassTimer);
    root.classList.add('switching-perf');
    const isPerfMode = root.classList.toggle('perf-mode');
    localStorage.setItem('perf_mode', isPerfMode ? '1' : '0');
    root.classList.remove('liquid-glass-ready');
    document.querySelector('.more-sheet-card')?.classList.remove('is-settled');
    // Let the browser discard old filter layers before restoring refraction.
    perfRestoreFrame = requestAnimationFrame(() => {
        perfRestoreFrame = requestAnimationFrame(() => {
            root.classList.remove('switching-perf');
            if (!isPerfMode) {
                window.refreshLiquidGlass?.();
                settleSheetGlass(document.querySelector('#mobileSettingsDropdown.is-open .more-sheet-card'));
            }
        });
    });
    if (window.Chart?.defaults) {
        if (isPerfMode) {
            window.Chart.defaults.animation = false;
        } else {
            window.Chart.defaults.animation = { duration: 420, easing: 'easeOutQuart' };
        }
    }
    if (typeof showToast === 'function') {
        const message = isPerfMode ? (window.I18N?.web_perf_mode_on || 'Light mode enabled')
            : (window.I18N?.web_perf_mode_off || 'Light mode disabled');
        showToast(message, { key: 'perf-mode' });
    }
}

function toggleA11yMode() {
    const isA11yMode = document.documentElement.classList.toggle('a11y-mode');
    localStorage.setItem('a11y_mode', isA11yMode ? '1' : '0');
    requestAnimationFrame(() => syncThemeGlider(true));
    if (typeof showToast === 'function') {
        showToast(isA11yMode ? (window.I18N?.web_a11y_mode_on || 'Accessibility mode enabled') : (window.I18N?.web_a11y_mode_off || 'Accessibility mode disabled'));
    }
}

window.togglePerfMode = togglePerfMode;
window.toggleA11yMode = toggleA11yMode;

document.addEventListener('app:action:toggle-perf-mode', () => togglePerfMode());
document.addEventListener('app:action:toggle-a11y-mode', () => toggleA11yMode());

// --- Billing UI Logic ---

const BILLING_DAYS_PER_MONTH = 30;
const BILLING_FORECAST_MONTHS = [1, 3, 6, 12];

window.normalizeBillingPeriod = function(value) {
    const parsed = Number(value);
    return BILLING_FORECAST_MONTHS.includes(parsed) ? parsed : 1;
};

window.getBillingPeriodSuffix = function(periodMonths, i18n) {
    const period = window.normalizeBillingPeriod(periodMonths);
    const dict = i18n || (typeof window !== 'undefined' ? window.I18N : null) || {};
    if (period === 3) return dict.web_billing_period_suffix_3 || '/3 мес';
    if (period === 6) return dict.web_billing_period_suffix_6 || '/6 мес';
    if (period === 12) return dict.web_billing_period_suffix_12 || '/год';
    return dict.web_billing_period_suffix_1 || '/мес';
};

window.getBillingPeriodLabel = function(periodMonths, i18n) {
    const period = window.normalizeBillingPeriod(periodMonths);
    const dict = i18n || (typeof window !== 'undefined' ? window.I18N : null) || {};
    if (period === 3) return dict.web_billing_period_3 || '3 мес.';
    if (period === 6) return dict.web_billing_period_6 || '6 мес.';
    if (period === 12) return dict.web_billing_period_12 || '12 мес. (год)';
    return dict.web_billing_period_1 || '1 мес.';
};

window.calculateDaysLeft = function(isoDateString) {
    if (!isoDateString) return null;
    const targetDate = new Date(isoDateString);
    if (isNaN(targetDate)) return null;
    const now = new Date();
    const targetUtc = Date.UTC(targetDate.getUTCFullYear(), targetDate.getUTCMonth(), targetDate.getUTCDate());
    const nowUtc = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate());
    return Math.round((targetUtc - nowUtc) / (1000 * 60 * 60 * 24));
};

window.addBillingMonths = function(baseDate, months) {
    if (!baseDate || typeof baseDate.getTime !== 'function' || isNaN(baseDate.getTime())) return null;
    const totalMonths = (baseDate.getUTCFullYear() * 12 + baseDate.getUTCMonth()) + months;
    const year = Math.floor(totalMonths / 12);
    const month = totalMonths - year * 12;
    const maxDay = new Date(Date.UTC(year, month + 1, 0)).getUTCDate();
    const day = Math.min(baseDate.getUTCDate(), maxDay);
    return new Date(Date.UTC(year, month, day));
};

window.formatBillingMoney = function(value, currency, roundLarge = false) {
    const num = Number(value);
    if (!Number.isFinite(num)) return String(value ?? '');
    const decimals = roundLarge && Math.abs(num) >= 100 ? 0 : 2;
    const factor = 10 ** decimals;
    let rounded = Math.round(num * factor) / factor;
    if (Object.is(rounded, -0)) rounded = 0;
    const fixed = decimals > 0 ? rounded.toFixed(decimals).replace(/\.?0+$/, '') : String(Math.round(rounded));
    const parts = fixed.split('.');
    parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
    return `${parts.join('.')} ${currency || '$'}`;
};

window.formatBillingDate = function(dateObj) {
    if (!dateObj || typeof dateObj.getTime !== 'function' || isNaN(dateObj.getTime())) return '';
    const dd = String(dateObj.getUTCDate()).padStart(2, '0');
    const mm = String(dateObj.getUTCMonth() + 1).padStart(2, '0');
    const yyyy = String(dateObj.getUTCFullYear());
    return `${dd}.${mm}.${yyyy}`;
};

window.calculateBillingDetails = function(amount, dateStr, daysLeft, periodMonths = 1) {
    const period = window.normalizeBillingPeriod(periodMonths);
    const parsedAmount = amount !== null && amount !== undefined && amount !== '' ? Number(amount) : null;
    const validAmount = parsedAmount !== null && Number.isFinite(parsedAmount) && parsedAmount >= 0 ? parsedAmount : null;
    const targetDate = dateStr ? new Date(dateStr) : null;
    const validTarget = targetDate && !isNaN(targetDate.getTime()) ? targetDate : null;
    const resolvedDays = daysLeft !== null && daysLeft !== undefined
        ? daysLeft
        : (validTarget ? window.calculateDaysLeft(dateStr) : null);

    let monthlyRate = null;
    let dailyRate = null;
    let currentBudget = null;
    const forecast = [];

    if (validAmount !== null && validAmount > 0) {
        monthlyRate = validAmount / period;
        dailyRate = monthlyRate / BILLING_DAYS_PER_MONTH;
        if (resolvedDays !== null) {
            currentBudget = dailyRate * Math.max(0, resolvedDays);
        }
        const now = new Date();
        const todayUtc = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()));
        const anchor = validTarget
            ? (resolvedDays !== null && resolvedDays >= 0 ? validTarget : todayUtc)
            : null;
        for (const months of BILLING_FORECAST_MONTHS) {
            forecast.push({
                months,
                amount: months === period ? validAmount : monthlyRate * months,
                until: anchor ? window.addBillingMonths(anchor, months) : null,
            });
        }
    }

    return {
        amount: validAmount,
        periodMonths: period,
        monthlyRate,
        targetDate: validTarget,
        daysLeft: resolvedDays,
        dailyRate,
        currentBudget,
        forecast,
    };
};

window.formatBillingCardDays = function(daysLeft, isRu) {
    const i18n = (typeof window !== 'undefined' && window.I18N) ? window.I18N : {};
    if (daysLeft <= 365) {
        const tpl = i18n.web_billing_badge_days || (isRu ? '{days} дней' : '{days} days');
        return tpl.replace('{days}', String(daysLeft));
    }
    const years = Math.floor(daysLeft / 365);
    const remAfterYears = daysLeft % 365;
    const months = Math.floor(remAfterYears / 30);
    const days = remAfterYears % 30;
    if (months > 0 || days > 0) {
        if (isRu) {
            const parts = [`${years} г.`];
            if (months > 0) parts.push(`${months} мес.`);
            if (days > 0) parts.push(`${days} д.`);
            return parts.join(' ');
        }
        const parts = [`${years}y`];
        if (months > 0) parts.push(`${months}mo`);
        if (days > 0) parts.push(`${days}d`);
        return parts.join(' ');
    }
    if (isRu) {
        const mod100 = years % 100;
        const mod10 = years % 10;
        let unit = 'лет';
        if (mod100 < 11 || mod100 > 14) {
            if (mod10 === 1) unit = 'год';
            else if (mod10 >= 2 && mod10 <= 4) unit = 'года';
        }
        return `${years} ${unit}`;
    }
    return `${years} ${years === 1 ? 'year' : 'years'}`;
};

window.getBillingStatusColor = function(daysLeft) {
    if (daysLeft === null) return 'gray';
    if (daysLeft <= 3) return 'red';
    if (daysLeft <= 7) return 'yellow';
    return 'green';
};

window.getBillingBadgeHtml = function(daysLeft) {
    if (daysLeft === null) return '';
    const color = window.getBillingStatusColor(daysLeft);
    const badgeClass = `text-${color}-700 dark:text-${color}-400`;
    const isSmall = typeof window !== 'undefined' && window.innerWidth <= 380;
    const daysTemplate = isSmall
        ? (window.I18N?.web_billing_badge_days_short || "{days} д.")
        : (window.I18N?.web_billing_badge_days || "{days} дней");
    const txt = daysLeft < 0 ? (window.I18N?.web_billing_expired || "Expired!") : daysTemplate.replace("{days}", daysLeft);
    return `<span class="px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wider ml-1.5 ${badgeClass}">${txt}</span>`;
};

window.showBillingModal = function(name, amount, currency, dateStr, daysLeft, providerName = null, options = null) {
    const i18n = window.I18N || {};
    const title = i18n.web_billing_modal_title || "Детали аренды";
    const providerLbl = i18n.web_billing_provider || "Провайдер:";
    const amountLbl = i18n.web_billing_amount || "Стоимость аренды:";
    const dateLbl = i18n.web_billing_date || "Ближайший платёж:";
    const budgetLbl = i18n.web_billing_budget || "Текущий бюджет:";
    const hintText = i18n.web_billing_bot_hint || "Управлять настройками оплаты можно в Telegram-боте.";
    const opts = options && typeof options === 'object' ? options : {};

    const state = {
        name: String(name ?? ''),
        amount: amount,
        currency: currency || '$',
        dateStr: dateStr,
        daysLeft: daysLeft,
        providerName: providerName,
        periodMonths: window.normalizeBillingPeriod(opts.periodMonths),
    };

    const root = document.createElement('div');
    root.className = 'billing-modal-root';

    function createInfoRow(labelText, valueNodeOrText) {
        const row = document.createElement('div');
        row.className = 'billing-modal-row';
        const lbl = document.createElement('span');
        lbl.className = 'billing-modal-label';
        lbl.textContent = labelText;
        let valEl;
        if (valueNodeOrText instanceof Node) {
            valEl = valueNodeOrText;
        } else {
            valEl = document.createElement('span');
            valEl.className = 'billing-modal-pill';
            valEl.textContent = valueNodeOrText;
            valEl.title = valueNodeOrText;
        }
        row.replaceChildren(lbl, valEl);
        return row;
    }

    function renderModalBody() {
        const cur = state.currency || '$';
        const details = window.calculateBillingDetails(state.amount, state.dateStr, state.daysLeft, state.periodMonths);
        const resolvedDays = details.daysLeft;

        const statusBadge = document.createElement('span');
        statusBadge.className = 'billing-modal-status';
        if (resolvedDays !== null) {
            if (resolvedDays < 0) {
                statusBadge.dataset.tone = 'red';
                statusBadge.textContent = (i18n.web_billing_overdue_days || "Просрочен на {days} дн.").replace("{days}", String(Math.abs(resolvedDays)));
            } else if (resolvedDays === 0) {
                statusBadge.dataset.tone = 'yellow';
                statusBadge.textContent = i18n.web_billing_today || "Сегодня";
            } else {
                statusBadge.dataset.tone = resolvedDays <= 7 ? 'yellow' : 'green';
                statusBadge.textContent = (i18n.web_billing_active_days || "Активен (осталось {days} дней)").replace("{days}", String(resolvedDays));
            }
        } else {
            statusBadge.dataset.tone = 'muted';
            statusBadge.textContent = i18n.web_billing_not_set || "Не установлена";
        }

        let amountVal;
        if (details.amount === null) {
            amountVal = i18n.web_billing_not_set || "Не установлена";
        } else if (details.amount === 0) {
            amountVal = i18n.web_billing_free || "Бесплатно";
        } else {
            const formattedAmt = window.formatBillingMoney(details.amount, cur);
            amountVal = `${formattedAmt}${window.getBillingPeriodSuffix(state.periodMonths, i18n)}`;
        }

        const dateVal = details.targetDate
            ? window.formatBillingDate(details.targetDate)
            : (i18n.web_billing_not_set || "Не установлена");
        const providerVal = (state.providerName && String(state.providerName).trim() && String(state.providerName).trim() !== 'Unknown')
            ? String(state.providerName).trim()
            : (i18n.web_billing_provider_unknown || "Не определён");

        const fragment = document.createDocumentFragment();
        const titleWrap = document.createElement('div');
        titleWrap.className = 'billing-modal-header';
        const heading = document.createElement('h3');
        heading.className = 'billing-modal-title';
        appendTextWithFlags(heading, state.name);
        titleWrap.appendChild(heading);
        fragment.appendChild(titleWrap);

        const card = document.createElement('div');
        card.className = 'billing-modal-card';

        const hasBudget = details.dailyRate !== null;
        card.appendChild(createInfoRow(providerLbl, providerVal));
        const amountRow = createInfoRow(amountLbl, amountVal);
        card.appendChild(amountRow);
        card.appendChild(createInfoRow(dateLbl, dateVal));
        card.appendChild(createInfoRow(i18n.web_billing_status || 'Статус:', statusBadge));

        if (hasBudget) {
            const budgetWrap = document.createElement('div');
            budgetWrap.className = 'billing-modal-budget';
            const budgetVal = document.createElement('span');
            budgetVal.className = 'billing-modal-budget-val';
            if (details.currentBudget !== null) {
                const prefix = details.currentBudget > 0 ? '~' : '';
                budgetVal.textContent = `${prefix}${window.formatBillingMoney(details.currentBudget, cur, true)}`;
            } else {
                budgetVal.textContent = '—';
            }
            const dailySub = document.createElement('span');
            dailySub.className = 'billing-modal-budget-sub';
            const dailyFormatted = window.formatBillingMoney(details.dailyRate, cur);
            dailySub.textContent = (i18n.web_billing_per_day || "~{daily}/сут.").replace("{daily}", dailyFormatted);
            budgetWrap.replaceChildren(budgetVal, dailySub);
            card.appendChild(createInfoRow(budgetLbl, budgetWrap));
        }

        fragment.appendChild(card);

        if (details.forecast.length > 0) {
            const forecastWrap = document.createElement('div');
            forecastWrap.className = 'billing-forecast-box';
            forecastWrap.hidden = true;
            forecastWrap.id = 'billing-forecast-' + crypto.getRandomValues(new Uint32Array(1))[0];
            forecastWrap.setAttribute('role', 'tooltip');

            const forecastHeading = document.createElement('div');
            forecastHeading.className = 'billing-forecast-title';
            forecastHeading.textContent = i18n.web_billing_forecast_title || "Прогноз продления";
            forecastWrap.appendChild(forecastHeading);

            const grid = document.createElement('div');
            grid.className = 'billing-forecast-grid';

            for (const item of details.forecast) {
                const isActiveTile = item.months === state.periodMonths;
                const cell = document.createElement('div');
                cell.className = isActiveTile ? 'billing-forecast-tile is-active' : 'billing-forecast-tile';

                const periodEl = document.createElement('span');
                periodEl.className = 'billing-forecast-period';
                periodEl.textContent = (i18n.web_billing_forecast_months || "{months} мес.").replace("{months}", String(item.months));

                const costEl = document.createElement('span');
                costEl.className = 'billing-forecast-cost';
                costEl.textContent = window.formatBillingMoney(item.amount, cur);

                cell.append(periodEl, costEl);

                if (item.until) {
                    const untilEl = document.createElement('span');
                    untilEl.className = 'billing-forecast-until';
                    untilEl.textContent = (i18n.web_billing_forecast_until || "до {date}").replace("{date}", window.formatBillingDate(item.until));
                    cell.appendChild(untilEl);
                }

                grid.appendChild(cell);
            }

            forecastWrap.appendChild(grid);
            const anchor = document.createElement('div');
            anchor.className = 'billing-forecast-anchor';
            const trigger = document.createElement('button');
            trigger.type = 'button';
            trigger.className = 'billing-modal-pill billing-forecast-trigger';
            trigger.textContent = amountVal;
            trigger.setAttribute('aria-describedby', forecastWrap.id);
            anchor.append(trigger, forecastWrap);
            amountRow.classList.add('billing-amount-row');
            amountRow.lastElementChild.replaceWith(anchor);

            anchor.addEventListener('pointerenter', event => {
                if (event.pointerType === 'mouse') forecastWrap.hidden = false;
            });
            anchor.addEventListener('pointerleave', event => {
                if (event.pointerType === 'mouse') forecastWrap.hidden = true;
            });
            trigger.addEventListener('focus', () => {
                if (trigger.matches(':focus-visible')) forecastWrap.hidden = false;
            });
            trigger.addEventListener('blur', () => { forecastWrap.hidden = true; });
            trigger.addEventListener('click', () => {
                const wasHidden = forecastWrap.hidden;
                trigger.focus({ preventScroll: true });
                forecastWrap.hidden = !wasHidden;
            });
        }

        const hintBox = document.createElement('div');
        hintBox.className = 'billing-modal-hint';
        const svgNS = 'http://www.w3.org/2000/svg';
        const infoSvg = document.createElementNS(svgNS, 'svg');
        infoSvg.setAttribute('xmlns', svgNS);
        infoSvg.setAttribute('class', 'billing-modal-hint-icon');
        infoSvg.setAttribute('fill', 'none');
        infoSvg.setAttribute('viewBox', '0 0 24 24');
        infoSvg.setAttribute('stroke', 'currentColor');
        const infoPath = document.createElementNS(svgNS, 'path');
        infoPath.setAttribute('stroke-linecap', 'round');
        infoPath.setAttribute('stroke-linejoin', 'round');
        infoPath.setAttribute('stroke-width', '2');
        infoPath.setAttribute('d', 'M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z');
        infoSvg.appendChild(infoPath);
        const hintP = document.createElement('p');
        hintP.className = 'billing-modal-hint-text';
        hintP.textContent = hintText;
        hintBox.replaceChildren(infoSvg, hintP);
        fragment.appendChild(hintBox);

        root.replaceChildren(fragment);
    }

    async function syncFromServer() {
        if (typeof secureFetch !== 'function') return;
        const target = opts.target;
        if (target !== 'master' && !(target === 'node' && opts.nodeId != null)) return;
        const query = target === 'node'
            ? `?target=node&node_id=${encodeURIComponent(String(opts.nodeId))}`
            : '?target=master';
        try {
            const resp = await secureFetch(`/api/billing/status${query}`, { method: 'GET' });
            if (!resp.ok) return;
            const fresh = await resp.json();
            if (!fresh || fresh.status !== 'ok') return;

            state.amount = fresh.amount !== undefined ? fresh.amount : state.amount;
            state.currency = fresh.currency || state.currency;
            state.dateStr = fresh.next_payment_date !== undefined ? fresh.next_payment_date : state.dateStr;
            state.daysLeft = state.dateStr ? window.calculateDaysLeft(state.dateStr) : null;
            state.providerName = fresh.provider_name !== undefined ? fresh.provider_name : state.providerName;
            state.periodMonths = window.normalizeBillingPeriod(fresh.billing_period_months);

            if (target === 'master' && window.master_billing_json) {
                window.master_billing_json.amount = state.amount;
                window.master_billing_json.currency = state.currency;
                window.master_billing_json.next_payment_date = state.dateStr;
                window.master_billing_json.provider_name = state.providerName;
                window.master_billing_json.billing_period_months = state.periodMonths;
                if (fresh.flag) window.master_billing_json.flag = fresh.flag;
                if (fresh.name) {
                    const freshName = String(fresh.name).trim();
                    const freshFlag = fresh.flag || window.master_billing_json.flag || '';
                    window.master_billing_json.name = freshName;
                    state.name = freshFlag && !freshName.startsWith(freshFlag)
                        ? `${freshFlag} ${freshName}`
                        : freshName;
                }
                if (typeof window.renderDashboardBillingCard === 'function') window.renderDashboardBillingCard();
                if (typeof window.renderHeaderBilling === 'function') window.renderHeaderBilling();
            } else if (typeof opts.onSync === 'function') {
                opts.onSync(fresh);
            }

            if (root.isConnected) {
                const focused = root.querySelector('.billing-forecast-trigger:focus');
                const open = root.querySelector('.billing-forecast-box:not([hidden])');
                renderModalBody();
                if (focused) root.querySelector('.billing-forecast-trigger')?.focus({ preventScroll: true });
                const forecast = root.querySelector('.billing-forecast-box');
                if (forecast) forecast.hidden = !open;
            }
        } catch (err) {
            console.debug('Billing sync skipped:', err);
        }
    }

    renderModalBody();

    window.showModal({
        title: title,
        content: root,
        buttons: [
            { text: i18n.modal_btn_ok || "OK", class: "bg-blue-600 text-white hover:bg-blue-500 shadow-lg shadow-blue-500/20 w-full", close: true }
        ]
    });

    syncFromServer();
};

window.renderHeaderBilling = function() {
    if (typeof window.master_billing_json === 'undefined' || !window.master_billing_json) return;
    const container = document.getElementById('headerBillingContainer');
    if (!container) return;
    
    let isSet = window.master_billing_json.amount !== null && window.master_billing_json.amount !== undefined;
    let daysLeft = null;
    
    if (window.master_billing_json.next_payment_date) {
        daysLeft = window.calculateDaysLeft(window.master_billing_json.next_payment_date);
    }
    
    // Only show the header icon if billing is enabled or data exists.
    if (!isSet && !window.master_billing_json.next_payment_date) return;
    
    const color = window.getBillingStatusColor(daysLeft);
    const fragment = window.DOMPurify.sanitize(`
        <button class="header-billing-btn flex items-center justify-center h-8 px-2 sm:px-3 rounded-lg transition font-medium text-xs sm:text-sm gap-1 whitespace-nowrap group" data-status="${color}"
                title="${window.I18N?.web_billing_modal_title || 'Детали аренды'}">
            <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4 transition-colors" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 10h18M7 15h1m4 0h1m-7 4h12a3 3 0 003-3V8a3 3 0 00-3-3H6a3 3 0 00-3 3v8a3 3 0 003 3z" />
            </svg>
            <span class="hidden sm:inline-flex">${window.getBillingBadgeHtml(daysLeft)}</span>
        </button>
    `, { RETURN_DOM_FRAGMENT: true });
    container.textContent = '';
    container.appendChild(fragment);
    const badgeBtn = container.querySelector('button');
    if (badgeBtn) {
        badgeBtn.onclick = () => {
            const brandNode = (typeof document !== 'undefined' && typeof document.querySelector === 'function')
                ? document.querySelector('[data-i18n="web_brand_name"]')
                : null;
            const baseMasterName = String(window.master_billing_json.name || '').trim()
                || String(brandNode?.textContent || '').trim()
                || window.I18N?.master_server_name
                || "Мой сервер (агент)";
            const masterFlag = window.master_billing_json.flag || '';
            const masterTitle = masterFlag && !baseMasterName.startsWith(masterFlag)
                ? `${masterFlag} ${baseMasterName}`
                : baseMasterName;
            window.showBillingModal(
                masterTitle,
                window.master_billing_json.amount !== null && window.master_billing_json.amount !== undefined ? window.master_billing_json.amount : null,
                window.master_billing_json.currency || '$',
                window.master_billing_json.next_payment_date || null,
                daysLeft,
                window.master_billing_json.provider_name || null,
                {
                    periodMonths: window.master_billing_json.billing_period_months || 1,
                    target: 'master'
                }
            );
        };
    }
};

window.renderDashboardBillingCard = function() {
    const card = document.querySelector('[data-block-id="quick_stats_billing"]');
    const container = document.getElementById('dashboardBlocksContainer');
    if (!card || !container) return;

    const data = window.master_billing_json;
    const isSet = Boolean(data && ((data.amount !== null && data.amount !== undefined) || data.next_payment_date));
    if (!isSet) {
        card.classList.add('billing-empty');
        container.classList.add('kpi-4-col');
        return;
    }

    card.classList.remove('billing-empty');
    container.classList.toggle('kpi-4-col', card.classList.contains('hidden-block'));

    const isRu = (document.documentElement.lang || '').toLowerCase().startsWith('ru');
    const daysLeft = data.next_payment_date ? window.calculateDaysLeft(data.next_payment_date) : null;
    const periodMonths = typeof window.normalizeBillingPeriod === 'function'
        ? window.normalizeBillingPeriod(data.billing_period_months)
        : 1;
    const color = window.getBillingStatusColor(daysLeft);
    const details = typeof window.calculateBillingDetails === 'function'
        ? window.calculateBillingDetails(data.amount, data.next_payment_date, daysLeft, periodMonths)
        : null;

    const daysEl = document.getElementById('stat_billing_days');
    const statusEl = document.getElementById('billing_status_badge');
    const progEl = document.getElementById('prog_billing');
    const expiryEl = document.getElementById('billing_expiry_text');

    if (daysEl) {
        if (daysLeft === null) {
            daysEl.textContent = data.amount !== null && data.amount !== undefined ? `${data.amount} ${data.currency || '$'}` : '—';
            daysEl.title = '';
        } else if (daysLeft < 0) {
            daysEl.textContent = isRu ? 'Просрочен' : 'Expired';
            daysEl.title = '';
        } else {
            const fullDaysText = (window.I18N?.web_billing_badge_days || (isRu ? '{days} дней' : '{days} days')).replace('{days}', String(daysLeft));
            daysEl.textContent = typeof window.formatBillingCardDays === 'function'
                ? window.formatBillingCardDays(daysLeft, isRu)
                : fullDaysText;
            daysEl.title = daysLeft > 365 ? fullDaysText : '';
        }
    }

    if (statusEl) {
        statusEl.setAttribute('data-status', color);
        if (daysLeft !== null && daysLeft < 0) {
            statusEl.textContent = isRu ? 'ПРОСРОЧЕН' : 'EXPIRED';
        } else if (daysLeft !== null && daysLeft <= 7) {
            statusEl.textContent = isRu ? 'СКОРО' : 'SOON';
        } else {
            statusEl.textContent = isRu ? 'АКТИВНА' : 'ACTIVE';
        }
    }

    if (progEl) {
        let pct = 100;
        if (daysLeft !== null) {
            const cycleDays = periodMonths * 30;
            pct = daysLeft <= 0 ? 4 : Math.max(8, Math.min(100, Math.round((daysLeft / cycleDays) * 100)));
        }
        progEl.style.width = `${pct}%`;
    }

    if (expiryEl) {
        if (data.next_payment_date) {
            const dt = new Date(data.next_payment_date);
            const formatted = isNaN(dt.getTime()) ? String(data.next_payment_date) : dt.toLocaleDateString([], { day: '2-digit', month: '2-digit', year: '2-digit' });
            const prefix = isRu ? 'До' : 'Until';
            if (details && details.currentBudget !== null && details.currentBudget > 0 && typeof window.formatBillingMoney === 'function') {
                const budgetTxt = `~${window.formatBillingMoney(details.currentBudget, data.currency || '$', true)}`;
                expiryEl.textContent = `${prefix} ${formatted} • ${budgetTxt}`;
            } else {
                const paidLabel = isRu ? 'Оплачено' : 'Paid';
                expiryEl.textContent = `${prefix} ${formatted} • ${paidLabel}`;
            }
        } else {
            expiryEl.textContent = isRu ? 'Нажмите для деталей' : 'Click for details';
        }
    }

    card.onclick = () => {
        const brandNode = (typeof document !== 'undefined' && typeof document.querySelector === 'function')
            ? document.querySelector('[data-i18n="web_brand_name"]')
            : null;
        const baseMasterName = String(data.name || '').trim()
            || String(brandNode?.textContent || '').trim()
            || window.I18N?.master_server_name
            || 'Мой сервер (агент)';
        const masterFlag = data.flag || '';
        const masterTitle = masterFlag && !baseMasterName.startsWith(masterFlag)
            ? `${masterFlag} ${baseMasterName}`
            : baseMasterName;
        window.showBillingModal(
            masterTitle,
            data.amount !== null && data.amount !== undefined ? data.amount : null,
            data.currency || '$',
            data.next_payment_date || null,
            daysLeft,
            data.provider_name || null,
            {
                periodMonths: data.billing_period_months || 1,
                target: 'master'
            }
        );
    };
};

document.addEventListener('DOMContentLoaded', () => {
    if (typeof window.renderHeaderBilling === 'function') {
        window.renderHeaderBilling();
    }
    if (typeof window.renderDashboardBillingCard === 'function') {
        window.renderDashboardBillingCard();
    }
});

function createCloseModalSvg() {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('class', 'h-6 w-6');
    svg.setAttribute('fill', 'none');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('stroke', 'currentColor');
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('stroke-linecap', 'round');
    path.setAttribute('stroke-linejoin', 'round');
    path.setAttribute('stroke-width', '2');
    path.setAttribute('d', 'M6 18L18 6M6 6l12 12');
    svg.appendChild(path);
    return svg;
}

window.showModal = function(options) {
    const { title, content, buttons } = options;
    const randomBytes = new Uint32Array(1);
    window.crypto.getRandomValues(randomBytes);
    const modalId = 'dynamicModal_' + randomBytes[0].toString(36);
    
    const modal = document.createElement('div');
    modal.id = modalId;
    modal.className = "fixed inset-0 z-[9999] hidden items-center justify-center bg-black/50 dark:bg-black/80 backdrop-blur-sm p-4";
    modal.onclick = (e) => { if (e.target === modal) window.closeDynamicModal(modalId); };
    
    const dialog = document.createElement('div');
    dialog.className = "bg-white dark:bg-gray-800 border border-white/20 dark:border-white/10 rounded-2xl shadow-2xl w-full max-w-md relative flex flex-col";
    dialog.style.transition = "opacity 0.2s ease-out, transform 0.2s ease-out";

    const header = document.createElement('div');
    header.className = "p-4 border-b border-gray-200 dark:border-white/5 flex justify-between items-center rounded-t-2xl";
    const headerTitle = document.createElement('h3');
    headerTitle.className = "text-lg font-bold text-gray-900 dark:text-white";
    headerTitle.textContent = title || '';
    header.appendChild(headerTitle);

    const closeBtn = document.createElement('button');
    closeBtn.id = `${modalId}_close_btn`;
    closeBtn.className = "text-gray-400 hover:text-gray-600 dark:hover:text-white transition p-1";
    closeBtn.setAttribute('type', 'button');
    closeBtn.onclick = () => window.closeDynamicModal(modalId);
    closeBtn.replaceChildren(createCloseModalSvg());
    header.appendChild(closeBtn);
    dialog.appendChild(header);

    const body = document.createElement('div');
    body.className = "p-5 text-sm text-gray-700 dark:text-gray-300";
    if (content instanceof Node) {
        body.replaceChildren(content);
    } else {
        window.setSafeHTML(body, content || '');
    }
    dialog.appendChild(body);

    if (buttons && buttons.length > 0) {
        const footer = document.createElement('div');
        footer.className = "p-4 border-t border-gray-200 dark:border-white/5 flex justify-end gap-2 rounded-b-2xl";
        buttons.forEach((btn, idx) => {
            const b = document.createElement('button');
            b.id = `${modalId}_btn_${idx}`;
            b.className = `px-4 py-2 rounded-xl text-sm font-bold shadow-sm transition ${btn.class || 'bg-gray-200 text-gray-800 hover:bg-gray-300 dark:bg-gray-700 dark:text-white dark:hover:bg-gray-600'}`;
            b.textContent = btn.text || '';
            b.onclick = () => {
                if (btn.onClick) btn.onClick();
                if (btn.close) window.closeDynamicModal(modalId);
            };
            footer.appendChild(b);
        });
        dialog.appendChild(footer);
    }

    modal.appendChild(dialog);
    document.body.appendChild(modal);

    if (typeof animateModalOpen === 'function') {
        animateModalOpen(modal);
    } else {
        modal.classList.remove('hidden');
        modal.classList.add('flex');
    }
};

window.closeDynamicModal = function(id) {
    const modal = document.getElementById(id);
    if (modal) {
        if (typeof animateModalClose === 'function') {
            animateModalClose(modal);
            setTimeout(() => {
                if (modal.parentNode) modal.parentNode.removeChild(modal);
            }, 300);
        } else {
            if (modal.parentNode) modal.parentNode.removeChild(modal);
        }
    }
};

// --- SERVICE WORKER REGISTRATION (PWA & Web Push) ---
(function initPwaServiceWorker() {
    if ('serviceWorker' in navigator && (window.location.protocol === 'https:' || window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1')) {
        window.addEventListener('load', () => {
            navigator.serviceWorker.register('/sw.js', { scope: '/' })
                .then((registration) => {
                    window.swRegistration = registration;
                    window.dispatchEvent(new CustomEvent('swReady', { detail: registration }));
                })
                .catch((err) => {
                    console.debug('ServiceWorker registration error:', err);
                });
        });
    }
})();

window.toggleHaptics = toggleHaptics;

// --- LIQUID GLASS ---
(function initLiquidGlassModule() {
    const NS = 'http://www.w3.org/2000/svg';
    const cache = new Map();
    const surfaces = {
        dock: { bezelWidth: 22, displacement: 20, specularOpacity: 0.42, edgeSides: 'all' },
        header: { bezelWidth: 20, displacement: 17, specularOpacity: 0.22, edgeSides: 'vertical' },
        sheet: { bezelWidth: 24, displacement: 19, specularOpacity: 0.31, edgeSides: 'all' }
    };
    let resizeTimer = null;

    function buildLiquidGlassMaps({ width, height, radius, bezelWidth, displacement, specularOpacity, edgeSides }) {
        const W = width;
        const H = height;
        const R = Math.min(radius, W / 2, H / 2);

        const dispCanvas = document.createElement('canvas');
        dispCanvas.width = W;
        dispCanvas.height = H;
        const dispCtx = dispCanvas.getContext('2d');
        const specCanvas = document.createElement('canvas');
        specCanvas.width = W;
        specCanvas.height = H;
        const specCtx = specCanvas.getContext('2d');
        if (!dispCtx || !specCtx) return null;

        const dispImg = dispCtx.createImageData(W, H);
        const dd = dispImg.data;
        const specImg = specCtx.createImageData(W, H);
        const sd = specImg.data;

        const hw = W / 2;
        const hh = H / 2;

        for (let y = 0; y < H; y++) {
            const cy = y + 0.5;
            for (let x = 0; x < W; x++) {
                const cx = x + 0.5;
                const idx = (y * W + x) * 4;

                let distToEdge = bezelWidth + 1;
                let nx = 0;
                let ny = 0;

                if (edgeSides === 'vertical') {
                    const distTop = cy;
                    const distBottom = H - cy;
                    distToEdge = Math.min(distTop, distBottom);
                    ny = distTop < distBottom ? 1 : -1;
                } else {
                    const sx = cx < hw ? -1 : 1;
                    const sy = cy < hh ? -1 : 1;
                    const qx = Math.abs(cx - hw) - (hw - R);
                    const qy = Math.abs(cy - hh) - (hh - R);

                    if (qx > 0 && qy > 0) {
                        const q = Math.hypot(qx, qy) || 0.001;
                        distToEdge = Math.max(0, R - q);
                        nx = -(sx * qx) / q;
                        ny = -(sy * qy) / q;
                    } else {
                        const dxEdge = hw - Math.abs(cx - hw);
                        const dyEdge = hh - Math.abs(cy - hh);
                        if (dxEdge < dyEdge) {
                            distToEdge = Math.max(0, dxEdge);
                            nx = -sx;
                        } else {
                            distToEdge = Math.max(0, dyEdge);
                            ny = -sy;
                        }
                    }
                }

                if (distToEdge < bezelWidth && distToEdge >= 0) {
                    const t = Math.min(1, Math.max(0, distToEdge / bezelWidth));
                    // A smooth falloff spreads refraction across the bevel and keeps the center stable.
                    const mag = 1 - t * t * (3 - 2 * t);

                    dd[idx] = Math.round(128 + nx * mag * 127);
                    dd[idx + 1] = Math.round(128 + ny * mag * 127);
                    dd[idx + 2] = 128;
                    dd[idx + 3] = 255;

                    const edgeFactor = Math.pow(1 - t, 2.2);
                    const lightPrimary = Math.max(0, -(nx * -0.55 + ny * -0.835));
                    const lightSecondary = Math.max(0, -(nx * 0.45 + ny * 0.893)) * 0.35;
                    const rim = Math.min(1, (lightPrimary * 0.95 + lightSecondary + 0.14) * edgeFactor);
                    const alpha = Math.round(rim * specularOpacity * 255);
                    sd[idx] = 255;
                    sd[idx + 1] = 255;
                    sd[idx + 2] = 255;
                    sd[idx + 3] = alpha;
                } else {
                    dd[idx] = 128;
                    dd[idx + 1] = 128;
                    dd[idx + 2] = 128;
                    dd[idx + 3] = 255;
                    sd[idx] = 0;
                    sd[idx + 1] = 0;
                    sd[idx + 2] = 0;
                    sd[idx + 3] = 0;
                }
            }
        }

        dispCtx.putImageData(dispImg, 0, 0);
        specCtx.putImageData(specImg, 0, 0);
        return {
            displacementUrl: dispCanvas.toDataURL('image/png'),
            specularUrl: specCanvas.toDataURL('image/png'),
            scale: displacement * 2
        };
    }

    function createFilterElement(id) {
        const filter = document.createElementNS(NS, 'filter');
        filter.setAttribute('id', id);
        filter.setAttribute('filterUnits', 'userSpaceOnUse');
        filter.setAttribute('color-interpolation-filters', 'sRGB');

        const blur = document.createElementNS(NS, 'feGaussianBlur');
        blur.setAttribute('in', 'SourceGraphic');
        const blurRadius = { 'liquid-glass-dock': 3, 'liquid-glass-sheet': 14 };
        blur.setAttribute('stdDeviation', String(blurRadius[id] ?? 6));
        blur.setAttribute('result', 'blurred_source');

        const dispImg = document.createElementNS(NS, 'feImage');
        dispImg.setAttribute('data-role', 'displacement');
        dispImg.setAttribute('x', '0');
        dispImg.setAttribute('y', '0');
        dispImg.setAttribute('preserveAspectRatio', 'none');
        dispImg.setAttribute('result', 'displacement_map');

        filter.append(blur, dispImg);
        // A single displacement pass is enough for the strongly blurred sheet.
        const sheet = id === 'liquid-glass-sheet';
        const channels = sheet ? ['displaced'] : ['red', 'green', 'blue'];
        for (const [index, channel] of channels.entries()) {
            const displacement = document.createElementNS(NS, 'feDisplacementMap');
            displacement.setAttribute('in', 'blurred_source');
            displacement.setAttribute('in2', 'displacement_map');
            displacement.setAttribute('xChannelSelector', 'R');
            displacement.setAttribute('yChannelSelector', 'G');
            if (sheet) {
                displacement.setAttribute('result', channel);
                filter.appendChild(displacement);
                continue;
            }

            const isolate = document.createElementNS(NS, 'feColorMatrix');
            const matrix = Array(20).fill(0);
            matrix[index * 6] = 1;
            matrix[18] = 1;
            isolate.setAttribute('values', matrix.join(' '));
            isolate.setAttribute('result', channel);
            filter.append(displacement, isolate);
        }

        for (const [input, channel, result] of sheet ? [] : [
            ['red', 'green', 'red_green'],
            ['red_green', 'blue', 'displaced']
        ]) {
            const combine = document.createElementNS(NS, 'feBlend');
            combine.setAttribute('in', input);
            combine.setAttribute('in2', channel);
            combine.setAttribute('mode', 'screen');
            combine.setAttribute('result', result);
            filter.appendChild(combine);
        }

        const sat = document.createElementNS(NS, 'feColorMatrix');
        sat.setAttribute('in', 'displaced');
        sat.setAttribute('type', 'saturate');
        sat.setAttribute('values', sheet ? '1.25' : '1.5');
        sat.setAttribute('result', 'displaced_saturated');

        const specImg = document.createElementNS(NS, 'feImage');
        specImg.setAttribute('data-role', 'specular');
        specImg.setAttribute('x', '0');
        specImg.setAttribute('y', '0');
        specImg.setAttribute('preserveAspectRatio', 'none');
        specImg.setAttribute('result', 'specular_layer');

        const blend = document.createElementNS(NS, 'feBlend');
        blend.setAttribute('in', 'displaced_saturated');
        blend.setAttribute('in2', 'specular_layer');
        blend.setAttribute('mode', 'screen');

        filter.append(sat, specImg, blend);
        return filter;
    }

    function ensureLiquidGlassSvg() {
        let svg = document.getElementById('liquidGlassSvgDefs');
        if (!svg) {
            svg = document.createElementNS(NS, 'svg');
            svg.setAttribute('id', 'liquidGlassSvgDefs');
            svg.setAttribute('aria-hidden', 'true');
            svg.setAttribute('width', '0');
            svg.setAttribute('height', '0');
            svg.style.cssText = 'position:absolute;width:0;height:0;overflow:hidden;pointer-events:none';
            const defs = document.createElementNS(NS, 'defs');
            for (const surface of Object.keys(surfaces)) {
                defs.appendChild(createFilterElement('liquid-glass-' + surface));
            }
            svg.appendChild(defs);
            document.body?.appendChild(svg);
        }
        return svg;
    }

    function applyFilterMaps(filter, width, height, maps) {
        if (!filter || !maps) return false;
        const W = String(Math.round(width));
        const H = String(Math.round(height));
        filter.setAttribute('x', '0');
        filter.setAttribute('y', '0');
        filter.setAttribute('width', W);
        filter.setAttribute('height', H);

        const dispImg = filter.querySelector('[data-role="displacement"]');
        const specImg = filter.querySelector('[data-role="specular"]');

        if (dispImg) {
            dispImg.setAttribute('width', W);
            dispImg.setAttribute('height', H);
            dispImg.setAttribute('href', maps.displacementUrl);
        }
        if (specImg) {
            specImg.setAttribute('width', W);
            specImg.setAttribute('height', H);
            specImg.setAttribute('href', maps.specularUrl);
        }
        filter.querySelectorAll('feDisplacementMap').forEach((channel, index) => {
            channel.setAttribute('scale', String(maps.scale * (0.9 + index * 0.1)));
        });
        return true;
    }

    function updateLiquidGlassFilters() {
        const root = document.documentElement;
        const headerEl = document.querySelector('#appNav [data-liquid-glass="header"]');
        if (!headerEl
            || root.classList.contains('perf-mode') || root.classList.contains('switching-perf')
            || (window.matchMedia && window.matchMedia('(prefers-reduced-transparency: reduce)').matches)) {
            root.classList.remove('liquid-glass-ready');
            return;
        }

        ensureLiquidGlassSvg();

        for (const element of document.querySelectorAll('#appNav [data-liquid-glass]')) {
            const surface = element.dataset.liquidGlass;
            if (surface === 'sheet' && !element.classList.contains('is-settled')) continue;
            const width = element.offsetWidth;
            const height = element.offsetHeight;
            if (!width || !height) continue;

            const radius = parseFloat(getComputedStyle(element).borderTopLeftRadius) || 0;
            const key = `${width}x${height}/${radius}`;
            if (cache.get(surface) === key) continue;

            const maps = buildLiquidGlassMaps({ width, height, radius, ...surfaces[surface] });
            if (!applyFilterMaps(document.getElementById('liquid-glass-' + surface), width, height, maps)) {
                root.classList.remove('liquid-glass-ready');
                return;
            }
            cache.set(surface, key);
        }

        root.classList.add('liquid-glass-ready');
    }

    // Firefox and WebKit can accept the CSS syntax without rendering SVG refraction.
    if (!CSS.supports('backdrop-filter', 'url(#liquid-glass-header)')
        || !/\b(?:Chrome|Chromium)\//.test(navigator.userAgent)
        || /\b(?:iPhone|iPad|iPod)\b/.test(navigator.userAgent)) return;

    window.refreshLiquidGlass = updateLiquidGlassFilters;
    window.matchMedia('(prefers-reduced-transparency: reduce)')
        .addEventListener('change', updateLiquidGlassFilters);

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', () => requestAnimationFrame(updateLiquidGlassFilters));
    } else {
        requestAnimationFrame(updateLiquidGlassFilters);
    }

    window.addEventListener('resize', () => {
        clearTimeout(resizeTimer);
        resizeTimer = setTimeout(updateLiquidGlassFilters, 140);
    });
})();
