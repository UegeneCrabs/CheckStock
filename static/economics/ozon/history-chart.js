window.OzonProductChart = (() => {
    'use strict';
    const metrics = {
        orders_count: ['Заказы API', 'шт.', '#315fbd', 'orders'],
        sales_units: ['Продажи API', 'шт.', '#078367'],
        card_views: ['Показы карточки', '', '#be680f', 'funnel'],
        total_views: ['Показы всего', '', '#557a23', 'funnel'],
        carts: ['В корзину всего', '', '#327d98', 'funnel'],
        search_position: ['Позиция в поиске и категории', '', '#9a56bd', 'funnel'],
        cart_conversion: ['Конверсия из карточки в корзину', '%', '#a76423', 'funnel'],
        advertising_rub: ['Реклама по артикулу', '₽', '#19867f', 'ads'],
        ad_ctr: ['CTR рекламный', '%', '#a03c70', 'ad_ctr'],
        margin_percent: ['Факт. маржа', '%', '#6e4abe', 'margin'],
        supplier_price: ['Цена поставщика', '₽', '#586536'],
        order_price: ['Цена заказа', '₽', '#a74f5d', 'orders'],
        coinvest_percent: ['Соинвест Ozon', '%', '#496ba8', 'coinvest'],
        price_with_spp_rub: ['Цена витрины', '₽', '#1d7180', 'price'],
        margin_rub: ['Прибыль за день', '₽', '#87377d', 'margin'],
        stock_units: ['Остатки', 'шт.', '#84613c', 'stock'],
        drr_percent: ['ДРР с выкупом', '%', '#996414', 'drr'],
        previous_orders: ['Заказы неделей ранее', 'шт.', '#6986c2', 'orders'],
    };
    const number = new Intl.NumberFormat('ru-RU', {maximumFractionDigits: 2});
    const pinned = ['orders_count', 'sales_units'];
    const ns = 'http://www.w3.org/2000/svg';
    const users = new Map();
    let tooltipId = 0;
    const settingsUrl = '/api/unit-economics-1c/ozon/history/settings';
    function skuDetails(day, key) {
        if (key !== 'search_position' && key !== 'cart_conversion') return null;
        const items = day.funnel_skus;
        return day[key] == null && items?.some(item => item[key] != null) ? items : null;
    }
    function element(tag, label, cls) {
        const node = document.createElement(tag);
        if (label) node.textContent = label;
        if (cls) node.className = cls;
        return node;
    }
    function button(label, fn) {
        const node = element('button', label);
        node.type = 'button';
        node.onclick = fn;
        return node;
    }
    function svg(tag, attrs, parent) {
        const node = document.createElementNS(ns, tag);
        Object.entries(attrs).forEach(([key, value]) => node.setAttribute(key, value));
        parent.append(node);
        return node;
    }
    function normalized(value) {
        const keys = Object.keys(metrics).filter(k => !pinned.includes(k));
        const order = Array.isArray(value?.order) ? value.order.filter(k => keys.includes(k)) : [];
        return {
            order: [...pinned, ...new Set([...order, ...keys])],
            visible: Array.isArray(value?.visible)
                ? [...new Set(value.visible.filter(k => Object.hasOwn(metrics, k)))] : [...pinned],
            days: [7, 14, 30].includes(value?.days) ? value.days : 14,
            enabled: value?.enabled !== false,
        };
    }
    function preferences(user) {
        if (users.has(user)) return users.get(user);
        const storage = 'ozon.history.chart.' + user;
        let local;
        try {
            local = JSON.parse(localStorage.getItem(storage));
            if (!local) {
                const previous = JSON.parse(localStorage.getItem('checkstock.unit-economics-ozon.chart.' + user));
                if (Array.isArray(previous?.series)) {
                    const fields = {orders:'orders_count', stock:'stock_units', margin:'margin_rub', ads:'advertising_rub', drr:'drr_percent', price:'price_with_spp_rub', coinvest:'coinvest_percent'};
                    const bars = Array.isArray(previous.bars) ? previous.bars : pinned;
                    const visible = [...bars, ...previous.series.map(key => fields[key]).filter(Boolean)];
                    if (previous.compare) visible.push('previous_orders');
                    local = {visible};
                }
            }
        } catch {}
        const state = {value: normalized(local), sequence: 0, pending: Promise.resolve(), storage, error: ''};
        users.set(user, state);
        state.ready = fetch(settingsUrl, {cache: 'no-store', headers: {Accept: 'application/json'}})
            .then(r => { if (!r.ok) throw Error(); return r.json(); })
            .then(stored => { if (stored && !state.sequence) state.value = normalized(stored); })
            .catch(() => { state.error = 'Не удалось прочитать настройки профиля.'; });
        return state;
    }
    function persist(state, notify) {
        const body = JSON.stringify(state.value);
        const seq = ++state.sequence;
        try { localStorage.setItem(state.storage, body); } catch {}
        state.pending = state.pending.then(async () => {
            if (seq !== state.sequence) return;
            try {
                const response = await fetch(settingsUrl, {method: 'PUT', body, headers: {
                    'Content-Type': 'application/json', 'X-Requested-With': 'fetch',
                }});
                if (!response.ok) throw Error();
                state.error = '';
            } catch { state.error = 'Не удалось сохранить настройки в профиле.'; }
            if (seq === state.sequence) notify();
        });
    }

    function mount(heading, status, state, reload) {
        const host = element('div', '', 'oz-history');
        const bar = element('div', '', 'oz-history-actions');
        const controls = element('div', '', 'oz-history-controls');
        const plot = element('div', '', 'oz-history-plot');
        const heightHandle = element('div', '', 'oz-history-resize');
        heightHandle.hidden = true;
        const notice = element('small', '', 'oz-history-notice');
        notice.setAttribute('role', 'status');
        const prefNotice = element('small', '', 'oz-history-notice');
        prefNotice.setAttribute('role', 'status');
        const header = heading.parentElement;
        const panel = element('details', '', 'oz-history-panel');
        const summary = element('summary');
        panel.open = state.value.enabled;
        host.append(bar, controls, plot, notice, prefNotice, status, heightHandle);
        header.replaceWith(panel);
        summary.append(heading);
        panel.append(summary, host);
        let allRows = [], message = '', parametersOpen = false, dayIndex = null;
        const detail = element('div', '', 'oz-history-values');
        detail.id = 'oz-history-day-' + (++tooltipId);
        plot.id = 'oz-history-plot-' + tooltipId;
        let chartHeight = window.OzonHistoryBars.defaultHeight;
        window.OzonHistoryBars.bindHeightHandle(heightHandle, plot, height => {
            chartHeight = height;
            draw();
        });
        detail.setAttribute('role', 'tooltip');
        detail.hidden = true;
        document.body.append(detail);
        const listeners = new AbortController();
        const capture = {capture: true, signal: listeners.signal};
        let guide = null, hideTimer = 0;
        function hideDetail() {
            clearTimeout(hideTimer);
            detail.hidden = true;
            guide?.setAttribute('visibility', 'hidden');
            guide?.ownerSVGElement?.removeAttribute('aria-describedby');
            dayIndex = null;
        }
        function leaveDetail() {
            clearTimeout(hideTimer);
            hideTimer = setTimeout(hideDetail, 160);
        }
        detail.onpointerenter = () => clearTimeout(hideTimer);
        detail.onpointerleave = e => { if (e.pointerType !== 'touch') leaveDetail(); };
        document.addEventListener('pointerdown', e => {
            if (!detail.hidden && !detail.contains(e.target) && !plot.contains(e.target)) hideDetail();
        }, capture);
        document.addEventListener('keydown', e => {
            if (e.key === 'Escape' && !detail.hidden) {
                e.stopPropagation();
                hideDetail();
            }
        }, capture);
        function reposition() {
            if (!detail.hidden && guide?.ownerSVGElement) {
                placeDetail(guide.ownerSVGElement, Number(guide.getAttribute('x1')));
            }
        }
        document.addEventListener('scroll', e => {
            if (!detail.contains(e.target)) reposition();
        }, capture);
        window.addEventListener('resize', reposition, {signal: listeners.signal});

        function placeDetail(graph, svgX) {
            const rect = graph.getBoundingClientRect();
            const pane = graph.closest('.ue1c-drawer-body')?.getBoundingClientRect();
            if (!rect.width || (pane && (rect.top >= pane.bottom || rect.bottom <= pane.top))) { hideDetail(); return; }
            const gap = 8;
            const left = Math.max(gap, rect.left);
            const right = Math.min(document.documentElement.clientWidth - gap, rect.right);
            const bottom = document.documentElement.clientHeight - gap;
            if (right <= left || rect.bottom < gap || rect.top > bottom) { hideDetail(); return; }
            detail.style.width = Math.min(360, right - left) + 'px';
            detail.style.maxHeight = '';
            const height = detail.offsetHeight;
            const above = Math.max(0, rect.top - 2 * gap);
            const below = Math.max(0, bottom - rect.bottom - gap);
            const onTop = height <= above || (height > below && above >= below);
            const space = onTop ? above : below;
            detail.style.maxHeight = Math.min(bottom - gap, Math.max(96, space)) + 'px';
            const width = detail.offsetWidth;
            const anchor = new DOMPoint(svgX, 0).matrixTransform(graph.getScreenCTM()).x;
            const preferred = anchor + gap + width <= right ? anchor + gap : anchor - gap - width;
            detail.style.left = Math.max(left, Math.min(preferred, right - width)) + 'px';
            const y = onTop ? rect.top - gap - detail.offsetHeight : rect.bottom + gap;
            detail.style.top = Math.max(gap, Math.min(y, bottom - detail.offsetHeight)) + 'px';
        }
        const cfg = () => state.value;
        function commit() {
            persist(state, () => { prefNotice.textContent = state.error; });
        }
        panel.addEventListener('toggle', () => {
            if (cfg().enabled === panel.open) return;
            cfg().enabled = panel.open;
            if (!panel.open) hideDetail();
            commit();
            reload();
        }, {signal: listeners.signal});
        const params = button('Параметры', () => { parametersOpen = !parametersOpen; sync(); });
        const periods = [7,14,30].map(days => {
            const node = button(days + ' дней', () => {
                if (cfg().days === days) return;
                cfg().days = days; dayIndex = null; commit(); sync(); reload();
            });
            node.dataset.ozonHistoryDays = days;
            return node;
        });
        bar.append(params, ...periods);
        function move(key, target) {
            const order = cfg().order;
            const source = order.indexOf(key), dest = order.indexOf(target);
            if (source < pinned.length || dest < pinned.length || source === dest) return;
            order.splice(source, 1); order.splice(dest, 0, key);
            commit(); sync();
            controls.querySelector('[data-metric="' + key + '"] button').focus({preventScroll:true});
        }
        function addGrip(row, key, index, name) {
            const grip = button('☰');
            grip.className = 'oz-history-grip';
            grip.setAttribute('aria-label', 'Переместить «' + name + '»');
            grip.title = 'Перетащите или используйте клавиши со стрелками';
            let destination = null;
            function markDestination(e) {
                const hit = document.elementFromPoint(e.clientX, e.clientY)?.closest('[data-metric]');
                const next = hit && hit !== row && controls.contains(hit) && !pinned.includes(hit.dataset.metric) ? hit : null;
                if (next !== destination) {
                    if (destination) delete destination.dataset.dropLabel;
                    destination = next;
                    if (destination) destination.dataset.dropLabel = name;
                }
            }
            function endDrag() {
                if (destination) delete destination.dataset.dropLabel;
                destination = null;
                row.classList.remove('is-moving');
            }
            grip.onpointerdown = e => {
                if (e.button !== 0 || !e.isPrimary) return;
                grip.setPointerCapture(e.pointerId);
                row.classList.add('is-moving');
            };
            grip.onpointermove = e => {
                if (grip.hasPointerCapture(e.pointerId)) markDestination(e);
            };
            grip.onpointerup = e => {
                if (!grip.hasPointerCapture(e.pointerId)) return;
                markDestination(e);
                const target = destination?.dataset.metric;
                endDrag();
                if (target) move(key, target);
            };
            grip.onpointercancel = grip.onlostpointercapture = endDrag;
            grip.onkeydown = e => {
                const shift = {ArrowUp:-1, ArrowLeft:-1, ArrowDown:1, ArrowRight:1}[e.key];
                if (shift) { e.preventDefault(); move(key, cfg().order[index + shift]); }
            };
            row.append(grip);
        }
        function sync() {
            params.setAttribute('aria-expanded', parametersOpen);
            periods.forEach(b => {
                b.setAttribute('aria-pressed', Number(b.dataset.ozonHistoryDays) === cfg().days);
            });
            controls.hidden = !parametersOpen;
            prefNotice.textContent = state.error;
            controls.replaceChildren();
            cfg().order.forEach((key, index) => {
                const [name,,color] = metrics[key];
                const row = element('div', '', 'oz-history-metric');
                row.dataset.metric = key;
                if (!pinned.includes(key)) addGrip(row, key, index, name);
                const label = element('label');
                const input = element('input');
                input.type = 'checkbox'; input.checked = cfg().visible.includes(key);
                input.style.accentColor = color;
                input.onchange = () => {
                    cfg().visible = input.checked ? [...cfg().visible, key] : cfg().visible.filter(k => k !== key);
                    commit(); draw();
                };
                label.append(input, document.createTextNode(name));
                if (metrics[key][3] === 'funnel') label.title = 'День отчёта Ozon по UTC';
                if (key === 'ad_ctr') label.title = 'Клики / показы в товарной рекламе за день × 100';
                if (key === 'supplier_price') label.title = 'Предельная цена продавца без акций';
                row.append(label); controls.append(row);
            });
            draw();
        }
        function draw() {
            hideDetail();
            guide = null;
            plot.replaceChildren(); notice.textContent = '';
            if (!cfg().enabled) { heightHandle.hidden = true; return; }
            const days = cfg().days;
            const rows = allRows.slice(-days);
            const active = cfg().order.filter(k => cfg().visible.includes(k));
            const byDate = new Map(allRows.map(r => [r.date, r]));
            const previous = rows.map(r => {
                const d = new Date(r.date + 'T12:00:00Z'); d.setUTCDate(d.getUTCDate()-7);
                return byDate.get(d.toISOString().slice(0,10));
            });
            function value(i, key) {
                const raw = key === 'previous_orders' ? previous[i]?.orders_count : rows[i][key];
                return raw == null || !Number.isFinite(Number(raw)) ? null : Number(raw);
            }
            if (message || !rows.length || !active.length) {
                heightHandle.hidden = true;
                notice.textContent = message || (active.length ? 'За период нет данных.' : 'Выберите показатели графика.');
                return;
            }
            const lines = active.filter(key => !pinned.includes(key)).map(key => ({
                key, unit: metrics[key][1], values: rows.map((_, i) => value(i, key)),
                hasDetails: rows.some(day => skuDetails(day, key)),
            }));
            const units = window.OzonHistoryBars.layout(rows, active, lines, chartHeight);
            heightHandle.hidden = !units.axis;
            if (!units.axis) { notice.textContent = 'За период нет данных.'; return; }
            const {left, right, bottom} = units;
            const step = (right - left) / rows.length;
            const x = i => left + (i + 0.5) * step;
            const graph = svg('svg', {viewBox:'0 0 ' + units.width + ' ' + (bottom + 30), role:'group', tabindex:0,
                'aria-label':'Динамика по дням. Стрелки вправо и влево переключают дату.'}, plot);
            graph.style.minWidth = units.minWidth + 'px';
            window.OzonHistoryBars.draw(svg('g', {}, graph), rows, units);
            lines.forEach(({key, values}) => {
                let path='', gap=true;
                values.forEach((v,i) => {
                    if (v === null) { gap=true; return; }
                    const px=x(i), py=window.OzonHistoryBars.y(units, v, units.lineScales[key]);
                    path+=(gap?'M':'L')+px+' '+py+' '; gap=false;
                    svg('circle',{cx:px,cy:py,r:2.1,fill:metrics[key][2]},graph);
                });
                svg('path',{d:path,stroke:metrics[key][2],fill:'none','stroke-width':1.8},graph);
            });
            rows.forEach((r,i) => {
                if (i===rows.length-1 || (i % Math.ceil(rows.length/7) === 0 && rows.length-i>2))
                    svg('text',{x:x(i),y:bottom+21,'text-anchor':'middle'},graph).textContent=r.label;
            });
            guide = svg('line',{x1:0,x2:0,y1:7,y2:bottom+3,class:'oz-cursor',visibility:'hidden'},graph);
            function show(i) {
                clearTimeout(hideTimer);
                if (dayIndex === i && !detail.hidden) return;
                dayIndex=i;
                guide.setAttribute('x1',x(i)); guide.setAttribute('x2',x(i)); guide.setAttribute('visibility','visible');
                graph.setAttribute('aria-describedby', detail.id);
                detail.replaceChildren(element('strong', rows[i].date.split('-').reverse().join('.')));
                active.forEach(key => {
                    const [label,unit,color,flag]=metrics[key], v=value(i,key);
                    const row = element('span','', 'oz-history-value');
                    row.style.setProperty('--series',color);
                    const evidence = key === 'previous_orders' ? previous[i] : rows[i];
                    const quality = evidence?.partial_fields?.includes(flag) ? ' · неполные данные' : '';
                    const stale = evidence?.stale_fields?.includes(flag) ? ' · устарело' : '';
                    const logistics = flag === 'margin' && evidence?.logistics_estimated ? ' · тарифная оценка логистики' : '';
                    const storage = flag === 'margin' && evidence?.storage_estimated ? ' · хранение по средней стоимости в магазине' : '';
                    const formula = key === 'drr_percent' && evidence?.buyout_formula_version === 2 ? ' · выкуп с учётом всех отмен' : '';
                    const items = skuDetails(evidence, key);
                    if (items) {
                        row.className += ' has-skus';
                        row.append(element('span', label + quality + stale));
                        for (const item of items) {
                            const shown = item[key] == null ? '—' : number.format(item[key]) + ' ' + unit;
                            row.append(element('span', 'SKU ' + item.sku), element('b', shown));
                        }
                    } else {
                        row.append(element('span',label), element('b',v===null?'—':number.format(v)+' '+unit+quality+stale+logistics+storage+formula));
                    }
                    detail.append(row);
                });
                detail.hidden = false;
                detail.scrollTop = 0;
                placeDetail(graph, x(i));
            }
            graph.onpointermove = graph.onpointerdown = e => {
                const point = new DOMPoint(e.clientX,e.clientY).matrixTransform(graph.getScreenCTM().inverse());
                show(Math.max(0,Math.min(rows.length-1,Math.floor((point.x-left)/step))));
            };
            graph.onpointerleave = e => { if (e.pointerType !== 'touch') leaveDetail(); };
            graph.onpointercancel = hideDetail;
            graph.onblur = e => { if (!detail.contains(e.relatedTarget)) hideDetail(); };
            graph.onfocus = () => show(dayIndex ?? rows.length-1);
            graph.onkeydown = e => {
                if (!['ArrowLeft','ArrowRight'].includes(e.key)) return;
                e.preventDefault();
                show(Math.max(0,Math.min(rows.length-1,(dayIndex ?? rows.length-1)+(e.key==='ArrowRight'?1:-1))));
            };
        }
        sync();
        return {
            sync,
            show(rows, msg) { allRows=rows; message=msg; draw(); },
            destroy() {
                hideDetail();
                listeners.abort();
                detail.remove();
                header.append(heading);
                panel.replaceWith(header);
            },
        };
    }
    return {preferences, mount};
})();
