// Dashboard CPU and memory history. Periods and samples come from chart_range.js.
(function () {
    'use strict';

    const magnifier = 'M17 17l5 5M19 11a8 8 0 1 1-16 0 8 8 0 1 1 16 0M8 11h6m-3-3v6';

    function button(name, title, path) {
        const el = document.createElement('button');
        el.type = 'button';
        el.className = 'resource-' + name;
        el.title = title;
        el.setAttribute('aria-label', title);
        el.append(createStrokeIcon(path, 'resource-symbol'));
        return el;
    }

    function periodPicker(toolbar, initial, select, signal) {
        const title = window.I18N?.web_chart_range_title || 'Chart period';
        const groups = window.resourceHistory.groups();
        // Older embedded browsers cannot paint a popover outside a clipped card.
        if (!('showPopover' in HTMLElement.prototype)) {
            const picker = document.createElement('select');
            picker.className = 'resource-period';
            picker.setAttribute('aria-label', title);
            for (const group of groups) {
                const row = document.createElement('optgroup');
                row.label = group.title;
                for (const { label, key } of group.ranges) row.append(new Option(label, key));
                picker.append(row);
            }
            picker.value = initial;
            picker.onchange = () => select(picker.value);
            toolbar.append(picker);
            return;
        }
        const trigger = button('period', title, 'M6 9l6 6 6-6');
        const text = document.createElement('span');
        trigger.prepend(text);
        const menu = document.createElement('div');
        menu.className = 'resource-periods';
        menu.popover = 'auto';
        trigger.popoverTargetElement = menu;
        trigger.setAttribute('aria-expanded', 'false');
        toolbar.append(trigger, menu);

        function mark(key) {
            for (const option of menu.querySelectorAll('button')) {
                const active = option.dataset.range === key;
                option.setAttribute('aria-pressed', String(active));
                if (active) text.textContent = option.textContent;
            }
            trigger.setAttribute('aria-label', title + ': ' + text.textContent);
        }
        for (const group of groups) {
            const row = document.createElement('div');
            row.setAttribute('role', 'group');
            row.setAttribute('aria-label', group.title);
            const label = document.createElement('b');
            label.textContent = group.title;
            row.append(label);
            for (const range of group.ranges) {
                const option = document.createElement('button');
                option.type = 'button';
                option.textContent = range.label;
                option.dataset.range = range.key;
                option.onclick = () => {
                    menu.hidePopover();
                    trigger.focus({ preventScroll: true });
                    mark(range.key);
                    select(range.key);
                };
                row.append(option);
            }
            menu.append(row);
        }
        mark(initial);

        function place() {
            if (!menu.matches(':popover-open')) return;
            const rect = trigger.getBoundingClientRect();
            const below = innerHeight - rect.bottom - 16;
            const above = rect.top - 16;
            const up = below < menu.scrollHeight + 2 && above > below;
            menu.style.maxHeight = Math.max(60, up ? above : below) + 'px';
            const x = rect.left + (rect.width - menu.offsetWidth) / 2;
            menu.style.left = Math.max(10, Math.min(innerWidth - menu.offsetWidth - 10, x)) + 'px';
            menu.style.top = (up ? rect.top - menu.offsetHeight - 7 : rect.bottom + 7) + 'px';
        }
        menu.onbeforetoggle = e => {
            const opening = e.newState === 'open';
            trigger.setAttribute('aria-expanded', String(opening));
            // The browser can paint the top layer before the queued toggle event.
            if (opening) menu.style.visibility = 'hidden';
        };
        menu.ontoggle = e => {
            if (e.newState !== 'open' || !menu.matches(':popover-open')) return;
            place();
            menu.style.visibility = '';
            menu.querySelector('[aria-pressed=true]').focus({ preventScroll: true });
        };
        window.addEventListener('resize', place, { signal });
        window.addEventListener('scroll', place, { signal, capture: true });
    }

    // The bundled zoom plugin only installs its gesture recognizers with Hammer.
    function bindGestures(canvas, getChart, signal) {
        if (window.Hammer) return;
        // The plugin normally relies on Hammer for Shift + drag as well.
        let dragX;
        canvas.addEventListener('pointerdown', e => {
            if (e.pointerType !== 'mouse' || !e.shiftKey || !getChart()?.pan) return;
            canvas.setPointerCapture(e.pointerId);
            dragX = e.clientX;
        }, { signal });
        canvas.addEventListener('pointermove', e => {
            if (dragX == null || !canvas.hasPointerCapture(e.pointerId)) return;
            const chart = getChart();
            if (chart) {
                chart.pan({ x: e.clientX - dragX, y: 0 }, undefined, 'none');
                window.refreshChartZoomState(chart);
            }
            dragX = e.clientX;
        }, { signal });
        canvas.addEventListener('lostpointercapture', () => { dragX = null; }, { signal });
        let previous;
        function gesture(e) {
            const chart = getChart();
            const [a, b] = e.touches;
            if (!chart || !a || !chart.zoom || e.type !== 'touchmove') {
                previous = null;
                return;
            }
            const distance = b ? Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY) : 0;
            if (distance && previous?.distance) {
                const rect = canvas.getBoundingClientRect();
                chart.zoom({
                    x: distance / previous.distance, y: 1,
                    focalPoint: { x: (a.clientX + b.clientX) / 2 - rect.left, y: rect.height / 2 }
                }, 'none');
            } else if (!b && previous && !previous.distance && chart.__liveZoomState?.isZoomed) {
                chart.pan({ x: a.clientX - previous.x, y: 0 }, undefined, 'none');
            }
            previous = { x: a.clientX, distance };
            window.refreshChartZoomState(chart);
        }
        for (const name of ['touchmove', 'touchend', 'touchcancel']) {
            canvas.addEventListener(name, gesture, { signal, passive: true });
        }
    }

    function makeChart(canvas, series, key, mini) {
        const dark = document.documentElement.classList.contains('dark');
        const color = getComputedStyle(canvas).getPropertyValue('--resource-color').trim();
        const tick = dark ? '#a6b6d2' : '#52637a';
        const values = series[key].slice();
        let gradient, gradientArea, gradientColor;
        const dataset = {
            label: window.I18N?.['web_label_' + key] || key.toUpperCase(),
            data: values, borderColor: color, borderWidth: 2, tension: 0.38, fill: true,
            pointRadius: window.networkHistoryPointRadius, pointHoverRadius: 4, pointHitRadius: 16,
            backgroundColor({ chart }) {
                const area = chart.chartArea;
                if (!area) return 'transparent';
                const color = dataset.borderColor;
                if (gradientArea !== area || gradientColor !== color) {
                    gradientColor = color;
                    gradientArea = area;
                    gradient = chart.ctx.createLinearGradient(0, area.top, 0, area.bottom);
                    gradient.addColorStop(0, color + '88');
                    gradient.addColorStop(1, color + '05');
                }
                return gradient;
            }
        };
        const options = window.buildInteractiveChartOptions({
            responsive: true, maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            animation: { duration: 420, easing: 'easeOutQuart' },
            scales: {
                x: {
                    display: !mini, min: series.minIndex, max: series.maxIndex,
                    grid: { display: false }, border: { display: false },
                    ticks: { color: tick, maxRotation: 0, maxTicksLimit: 5, font: { size: 10 } }
                },
                y: {
                    display: !mini, min: 0, max: 100,
                    grid: { color: dark ? '#ffffff12' : '#0f172a15', drawTicks: false },
                    border: { display: false, dash: [3, 3] },
                    ticks: { color: tick, stepSize: 25, font: { size: 10 }, padding: 6, callback: n => n + '%' }
                }
            },
            plugins: {
                legend: { display: false },
                tooltip: { enabled: !mini, callbacks: { label: c => c.dataset.label + ': ' + Number(c.raw.toFixed(1)) + '%' } }
            }
        });
        const datasets = [dataset];
        if (key === 'ram') datasets.push(window.createSwapDataset(series.swap.slice()));
        if (mini) {
            options.plugins.zoom = false;
            options.events = [];
            options.layout = { padding: { top: 2, bottom: 3 } };
            const last = datasets.map(ds => ds.data.filter(Number.isFinite).pop());
            options.animations = {
                y: { from: ctx => !ctx.chart.$introDone ? ctx.chart.scales.y.getPixelForValue(last[ctx.datasetIndex]) : undefined }
            };
        }
        if (matchMedia('(prefers-reduced-motion: reduce)').matches) options.animation = false;
        const chart = new Chart(canvas, {
            type: 'line', plugins: [window.liveSeriesPlugin], options,
            data: { labels: series.labels.slice(), datasets }
        });
        chart.$introDone = true;
        chart.__chartTimeWindow = series.timeWindow;
        return chart;
    }

    // Static inert copy of live nodes, used to cross-fade between the card and the dialog.
    function ghostOf(...nodes) {
        return nodes.map(node => {
            const copy = node.cloneNode(true);
            copy.removeAttribute('id');
            copy.querySelectorAll('[id]').forEach(el => el.removeAttribute('id'));
            const source = node.querySelectorAll('canvas');
            copy.querySelectorAll('canvas').forEach((canvas, i) => {
                if (source[i].width && source[i].height) canvas.getContext('2d').drawImage(source[i], 0, 0);
            });
            copy.inert = true;
            copy.setAttribute('aria-hidden', 'true');
            copy.style.pointerEvents = 'none';
            return copy;
        });
    }

    function fade(el, from, to, fill) {
        if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
        el.getAnimations().forEach(a => a.cancel());
        el.animate([{ opacity: from }, { opacity: to }], { duration: 250, easing: 'ease', fill });
    }

    function mount(card) {
        const key = card.dataset.kpiAccent;
        const head = card.querySelector('.resource-head');
        const plot = card.querySelector('.resource-plot');
        const canvas = plot.querySelector('canvas');
        const signalController = new AbortController();
        const storage = window.resourceHistory;
        let period = storage.period(canvas.id);
        let unsubscribe, chart, series, mini, closing = false;
        let dialogGhosts = [];
        const toolbar = document.createElement('div');
        toolbar.className = 'resource-tools';
        toolbar.onclick = e => e.stopPropagation();
        head.querySelector('.kpi-icon-box').before(toolbar);
        const dialog = document.createElement('dialog');
        dialog.className = 'resource-dialog';
        dialog.dataset.kpiAccent = key;
        dialog.setAttribute('aria-label', head.querySelector('.kpi-label').textContent.trim());
        document.body.append(dialog);

        const openLabel = window.I18N?.web_chart_expand || 'Expand';
        const veil = button('veil', openLabel, magnifier);
        const expand = button('expand', openLabel, magnifier);
        const close = button('close', window.I18N?.web_chart_collapse || 'Close', 'M6 6l12 12M6 18L18 6');
        const reset = button('reset', getChartResetLabel(), 'M3.5 4v6h6M3.8 10a8.4 8.4 0 1 1 1.7 7.3');
        reset.classList.add('hidden');
        reset.onclick = () => chart?.$resetLiveZoom();
        periodPicker(toolbar, period, next => {
            if (period === next) return;
            period = next;
            storage.save(canvas.id, next);
            stop();
            sync();
        }, signalController.signal);
        toolbar.append(reset, expand, close);
        const status = plot.querySelector('.chart-range-empty');
        const message = status.querySelector('span');
        plot.append(veil);
        bindGestures(canvas, () => mini ? null : chart, signalController.signal);

        function dropChart() {
            if (!chart) return;
            if (window.__chartRegistry[canvas.id] === chart) delete window.__chartRegistry[canvas.id];
            chart.destroy();
            chart = null;
            reset.classList.add('hidden');
        }

        function render(next, animate) {
            series = next;
            const empty = !next[key].some(Number.isFinite);
            status.classList.remove('is-loading');
            status.classList.toggle('is-visible', empty);
            message.textContent = empty ? window.I18N?.web_chart_range_no_data || 'No data' : '';
            if (empty) return dropChart();
            if (!chart) {
                chart = makeChart(canvas, next, key, mini);
                if (!mini) {
                    chart.$resetZoomBtn = reset;
                    window.attachChartInteractions(chart, canvas);
                }
                return;
            }
            const current = chart;
            window.updateChartWithLiveData(current, () => {
                current.data.labels = next.labels.slice();
                current.data.datasets[0].data = next[key].slice();
                if (key === 'ram') current.data.datasets[1].data = next.swap.slice();
                current.__chartTimeWindow = next.timeWindow;
            }, canvas, animate);
        }

        function stop() {
            unsubscribe?.();
            unsubscribe = null;
            series = null;
            dropChart();
        }

        function sync() {
            if (card.classList.contains('hidden-block')) return stop();
            const small = (!dialog.open || closing) && (card.dataset.currentSize || card.dataset.defaultSize) === 'small';
            if (mini !== small) {
                mini = small;
                dropChart();
                if (series) render(series, false);
            }
            if (!unsubscribe) {
                message.textContent = '';
                status.classList.add('is-loading', 'is-visible');
                unsubscribe = storage.subscribe(period, render);
            }
        }

        // A separate process hint would open behind the native modal.
        head.addEventListener('click', e => {
            if (dialog.open && !toolbar.contains(e.target)) e.stopImmediatePropagation();
        }, { capture: true, signal: signalController.signal });

        // Keep the same live value, period and canvas when entering the expanded view.
        const placeholder = document.createElement('div');
        placeholder.className = 'resource-ghost';
        veil.onclick = expand.onclick = () => {
            placeholder.style.height = (plot.offsetTop + plot.offsetHeight - head.offsetTop) + 'px';
            // The card keeps a static copy of its content that fades out as the dialog fades in.
            placeholder.replaceChildren(...ghostOf(head, plot));
            head.before(placeholder);
            fade(placeholder, 1, 0, 'forwards');
            dialog.append(head, plot);
            dialog.showModal();
            sync();
            chart?.resize();
            close.focus({ preventScroll: true });
            // Commit the initial dialog and backdrop styles before starting the transition.
            void dialog.offsetWidth;
            dialog.classList.add('is-visible');
        };
        async function closeDialog() {
            if (!dialog.classList.contains('is-visible')) return;
            dialog.classList.remove('is-visible');
            // The dialog fades out on a static copy while the live card content fades back in.
            closing = true;
            dialogGhosts = ghostOf(head, plot);
            head.before(dialogGhosts[0]);
            plot.before(dialogGhosts[1]);
            restoreCard();
            fade(head, 0, 1);
            fade(plot, 0, 1);
            const transitions = dialog.getAnimations().filter(a => a.transitionProperty === 'opacity');
            await Promise.allSettled(transitions.map(a => a.finished));
            if (dialog.open) dialog.close();
        }
        close.onclick = closeDialog;
        dialog.oncancel = e => {
            e.preventDefault();
            closeDialog();
        };
        dialog.onclick = e => {
            if (e.target !== dialog) return;
            const r = dialog.getBoundingClientRect();
            if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) closeDialog();
        };
        function restoreCard() {
            if (!placeholder.parentNode) return;
            placeholder.getAnimations().forEach(a => a.cancel());
            placeholder.replaceChildren();
            placeholder.replaceWith(head, plot);
            sync();
            chart?.resize();
        }
        dialog.onclose = () => {
            restoreCard();
            dialogGhosts.forEach(el => el.remove());
            dialogGhosts = [];
            closing = false;
            (mini ? veil : expand).focus({ preventScroll: true });
        };
        function syncLoad() {
            if (card.dataset.load) dialog.dataset.load = card.dataset.load;
            else dialog.removeAttribute('data-load');
            if (!chart) return;
            chart.data.datasets[0].borderColor = getComputedStyle(card).getPropertyValue('--resource-color').trim();
            chart.update('none');
        }
        const loadObserver = new MutationObserver(syncLoad);
        loadObserver.observe(card, { attributes: true, attributeFilter: ['data-load'] });
        syncLoad();
        const observer = new MutationObserver(sync);
        observer.observe(card, { attributes: true, attributeFilter: ['class', 'data-current-size'] });
        sync();
        return {
            refresh() {
                dropChart();
                if (series) render(series, false);
            },
            destroy() {
                observer.disconnect();
                loadObserver.disconnect();
                signalController.abort();
                dialog.onclose = null;
                if (dialog.open) dialog.close();
                if (placeholder.parentNode) placeholder.replaceWith(head, plot);
                stop();
                toolbar.remove();
                message.textContent = '';
                status.classList.add('is-loading', 'is-visible');
                veil.remove();
                dialog.remove();
            }
        };
    }

    window.initResourceCharts = function () {
        const cards = Array.from(document.querySelectorAll('.resource-card'), mount);
        return {
            refresh: () => cards.forEach(card => card.refresh()),
            destroy: () => cards.forEach(card => card.destroy())
        };
    };
})();
