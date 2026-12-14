(function () {
    'use strict';
    const root = document.getElementById('analyzer');
    if (!root) return;
    const M = window.CheckStockAnalyzer;
    const config = M.marketplaceConfig(JSON.parse(document.getElementById('analyzer-config').textContent));
    M.configure(config);
    M.localize(root, config);
    const market = config.labels.marketplace;
    const isWb = config.marketplace === 'WB';
    const availableFields = M.fields.filter(column => !column.wbOnly || isWb);
    const $ = id => root.querySelector('#' + id);
    const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[char]));
    const num = (value, digits = 0) => value == null ? '—' : Number(value).toLocaleString('ru-RU', {maximumFractionDigits: digits});
    const money = value => value == null ? '—' : num(value, 2) + ' ₽';
    const pct = value => value == null ? '—' : num(value, 2) + '%';
    const weekdays = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс'];
    const shortDate = day => new Date(day + 'T12:00:00').toLocaleDateString('ru-RU', {day: '2-digit', month: '2-digit'});
    const dateTime = value => value ? new Date(value).toLocaleString('ru-RU', {timeZone: 'Europe/Moscow'}) : '—';
    const addDays = (day, count) => {
        const date = new Date(day + 'T12:00:00Z');
        date.setUTCDate(date.getUTCDate() + count);
        return date.toISOString().slice(0, 10);
    };
    const monday = day => addDays(day, -((new Date(day + 'T12:00:00Z').getUTCDay() + 6) % 7));
    let payload = null, rows = [], columns = [], loadedWeek = null, requestedWeek = monday(config.today);
    let pending = null, loading = false, selected = null, editingNoteId = null, noteSaving = false, toastTimer;
    let drawerDay = null, editorDay = null, editingPreviousNote = null;
    let coefficientRetryAfter = 0;
    const noteDrafts = new Map();
    let focusTarget = null;
    const card = isWb && window.CheckStockAnalyzerCard?.({
        notes: $('drawer'), workspace: $('table-workspace'), close: closeDrawer,
        related: openRelated, refresh: () => !!loadedWeek && requestedWeek === loadedWeek && loadWeek(loadedWeek, true),
    });
    const state = {query: '', project: '', manager: '', segment: 'all', filters: {}, sort: M.fields.find(column => column.key === 'fact').index, direction: -1, page: 1, pageSize: 20};
    const visibleGroups = new Set(Object.keys(M.groups));
    const hiddenColumns = new Set();
    const pinnedColumns = new Set();
    state.color = 'all';
    state.colorColumn = M.fields.find(column => column.key === 'difference').index;
    let summaryCollapsed = false;
    const preferenceKey = config.storageKey || 'checkstock.analyzer.columns.v1';
    try {
        const saved = JSON.parse(localStorage.getItem(preferenceKey) || 'null');
        if (saved) {
            summaryCollapsed = !!saved.summaryCollapsed;
            $('dense').checked = !!saved.dense;
            $('sheet-order').checked = !!saved.exact;
            if (Array.isArray(saved.groups) && saved.groups.length) {
                visibleGroups.clear();
                saved.groups.forEach(group => { if (M.groups[group]) visibleGroups.add(group); });
            }
            (saved.hiddenColumns || []).forEach(id => hiddenColumns.add(id));
            if (isWb && Array.isArray(saved.pinnedColumns)) saved.pinnedColumns.forEach(id => pinnedColumns.add(id));
            if (!saved.hiddenColumns) visibleGroups.add('team');
        }
    } catch { /* Preferences are optional. */ }
    visibleGroups.add('product');
    function savePreferences() {
        try { localStorage.setItem(preferenceKey, JSON.stringify({dense: $('dense').checked, exact: $('sheet-order').checked, summaryCollapsed, groups: [...visibleGroups], hiddenColumns: [...hiddenColumns], pinnedColumns: [...pinnedColumns]})); } catch { /* Storage may be disabled. */ }
    }
    function toast(text) {
        $('toast').textContent = text;
        $('toast').hidden = false;
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => { $('toast').hidden = true; }, 3500);
    }
    function canWriteNotes(day) {
        return config.canEdit && day === payload.today && payload.week.includes(day);
    }
    function label(column) {
        if (column.type === 'day') {
            const day = (payload.order_days || payload.week)[column.idx];
            if (!day) return column.label;
            const weekday = new Date(day + 'T12:00:00Z').getUTCDay();
            return (column.wbOnly ? 'Сегодня' : weekdays[(weekday + 6) % 7]) + '<br>' + shortDate(day);
        }
        if (column.type === 'note') return weekdays[column.idx] + '<br>' + shortDate(payload.week[column.idx]);
        if (column.metric) return (column.metric === 'carts' && config.marketplace === 'YANDEX MARKET' ? 'Корзины · дата отчёта' : column.metric === 'carts' && config.marketplace === 'OZON' ? 'Корзины · 03:00–03:00 МСК' : column.label) + '<br>' + shortDate(payload.traffic_days[column.idx]);
        if (['spend', 'yesterdayDrr'].includes(column.key)) return column.label.replace('вчера', shortDate(addDays(payload.anchor, -1)));
        return column.label;
    }
    function title(column) {
        if (isWb && column.type === 'day') return 'Заказы за вычетом отмен по сохранённой воронке WB.' + (column.wbOnly ? ' Данные за сегодня предварительные.' : '');
        if (config.marketplace !== 'WB' && ['coeff','forecast','difference','deviation'].includes(column.key)) return 'Собственный коэффициент D магазина для текущего часа Москвы. Пустое значение: прогноз и отклонение неизвестны. Заполните «Коэффициенты D».';
        if (config.marketplace !== 'WB' && column.metric === 'carts') return config.marketplace === 'OZON' ? M.cartInterval(payload.traffic_days[column.idx]) + '. ' + config.labels.cartsHelp : config.labels.cartsHelp || (config.marketplace === 'YANDEX MARKET' ? 'Дата отчёта Маркета; границы суток не подтверждены. Данные могут быть предварительными и запаздывать; отсутствие строки не подтверждает ноль.' : 'Добавления в корзину по сохранённому отчёту площадки. Период и полнота источника определяют доступность значения.');
        if (config.marketplace !== 'WB' && column.key === 'currentRoi') return 'Текущий ROI из сохранённых цен, расходов и настроек юнит-экономики ' + market + '.';
        if (config.marketplace !== 'WB' && ['drr','yesterdayDrr'].includes(column.key)) return 'Реклама / (валовая сумма заказов × датированный выкуп) × 100%. Только совпадающие известные даты; отмены не вычитаются.';
        if (column.metric === 'impressions' || column.metric === 'ctr' || column.key === 'totalCtr') return `Показы и CTR рекламных кампаний ${market}. CTR = клики / показы × 100%. Нужны положительные показы и известное число кликов.`;
        if (column.metric === 'carts') return 'Все добавления товара в корзину за день, включая органические. Показатель карточки WB общий для её размеров; в итогах учитывается один раз.';
        if (column.key === 'stock') return `Последний сохранённый остаток: ${config.labels.fbo} + FBS. Если часть источников отсутствует, показана известная часть.`;
        if (column.key === 'currentRoi') return 'Текущий ROI из юнит-экономики WB: тот же расчёт за сегодня, с актуальными сохранёнными ценами, расходами и настройками.';
        if (column.key === 'roi') return 'ROI по дневным расчётам юнит-экономики за выбранную неделю.';
        if (['drr', 'yesterdayDrr'].includes(column.key)) return 'Расход рекламы / ожидаемый выкупленный оборот × 100%, как в юнит-экономике WB. Только дни с известными исходными значениями.';
        if (column.key === 'previousPrice') return 'Сумма заказов / количество заказов за ' + shortDate(payload.previous_from) + '–' + shortDate(payload.previous_to) + '.';
        if (column.key === 'coeff') return 'Коэффициент D для текущего часа по Москве из параметров кабинета WB. С 00:00 до 07:59 используется D = 1.';
        if (config.marketplace !== 'WB' && column.key === 'fact') return 'Валовая сумма заказов за сегодня, отмены учтены отдельно. Полный артикул продавца.';
        if (column.key === 'fact') return 'Сумма заказов за сегодня (' + shortDate(payload.turnover_day) + ') из последней сохранённой воронки WB. Включает все размеры артикула WB; в итогах учитывается один раз.';
        if (column.key === 'forecast') return config.marketplace === 'WB' ? 'ТО факт на данный момент за сегодня / коэффициент D текущего часа. При D = 0 прогноз неизвестен. Оборот всех размеров артикула WB учитывается в итогах один раз.' : 'Коэффициент D × валовый ТО за сегодня; полный артикул продавца.';
        if (column.key === 'difference') return 'Прогнозируемый ТО на день − ТО цель на день. Минус — ниже цели, плюс — выше цели.';
        if (column.key === 'deviation') return '(Прогнозируемый ТО на день − ТО цель на день) / ТО цель на день × 100%.';
        if (column.key === 'plan') return 'Средняя цена заказов предыдущей выбранной недели × цель по заказам на день.';
        if (column.key === 'remainingWeekGoal') return 'Цель на день по карточке WB. Из недельной цели снабжения вычитаются заказы за закрытые дни с учётом отмен и возвратов. Остаток делится на дни с сегодня по воскресенье по Москве. Минус означает перевыполнение. Прочерк означает, что выбрана прошедшая неделя или данных для расчёта недостаточно.';
        if (column.type === 'goal' || ['goal', 'dayGoal'].includes(column.key)) return 'Последняя сохранённая цель из справочника юнит-экономики. Если дневная цель отсутствует, используется недельная / 7.';
        return column.label.replace(/<br>/g, ' ');
    }
    function format(value, column) {
        if (value == null) return '—';
        if (column.type === 'difference' || column.type === 'deviation') return (value > 0 ? '+' : '') + (column.type === 'deviation' ? pct(value) : money(value));
        if (['roi', 'drr', 'percent', 'deviation'].includes(column.type)) return pct(value);
        if (['money', 'difference'].includes(column.type)) return money(value);
        return num(value, ['decimal', 'rating'].includes(column.type) ? 2 : 0);
    }
    function photo(row) {
        const url = /^https?:\/\//i.test(row.image) || /^\/(?!\/)/.test(row.image) ? row.image : '';
        return url ? `<img class="thumb" loading="lazy" src="${esc(url)}" alt="${esc(row.name)}">` : `<span class="thumb no-photo" aria-label="Нет фото">${esc(market)}</span>`;
    }
    function orderBadge(orders, goal) {
        const progress = M.orderProgress(orders, goal, isWb);
        if (!progress) return `<span class="cell-main">${num(orders)}</span>`;
        const difference = progress.state === 'over' ? ` · Сверх цели: ${num(progress.difference, 2)} шт.`
            : progress.state === 'under' ? ` · Не хватает: ${num(progress.difference, 2)} шт.` : ' · Цель выполнена';
        const ordersLabel = isWb ? 'Заказы за вычетом отмен' : 'Заказы';
        const description = `${ordersLabel}: ${num(orders)} шт. · Цель на день: ${num(goal, 2)} шт.${difference}`;
        return `<span class="order-badge ${progress.state}" style="--order-split:${progress.split}%" title="${esc(description)}" aria-label="${esc(description)}">${num(orders)}</span>`;
    }
    function cell(row, column) {
        const value = M.value(row, column);
        const help = column.key === 'remainingWeekGoal' ? title(column) : M.metricHelp(row, column.key, config, value == null);
        const status = M.qualityLabel(M.metricQuality(row, column.key));
        const marker = status ? `<span class="cell-sub">${esc(status)}</span>` : '';
        if (column.key === 'product') return `<div class="product">${photo(row)}<div><button class="product-name" data-open="${esc(row.id)}" title="${esc(row.name)}">${esc(row.name)}</button><div class="product-meta"><span>${esc(market)}</span><button data-copy="${esc(row.article)}" title="Копировать артикул">${esc(row.article)} ⧉</button></div><div class="product-barcode">${esc(row.barcode)}</div></div></div>`;
        if (column.type === 'photo') return photo(row);
        if (column.type === 'name') return `<button class="product-name" data-open="${esc(row.id)}">${esc(value)}</button>`;
        if (column.type === 'spacer') return '';
        if (column.type === 'person') return value ? `<span class="person"><i>${esc(value[0])}</i>${esc(value)}</span>` : '—';
        if (column.type === 'project') return `<span class="project"><i></i>${esc(value)}</span>`;
        if (column.type === 'code') return value ? `<span class="code ${value.toUpperCase() === 'NEW' ? 'new' : ''}">${esc(value)}</span>` : '—';
        if (column.type === 'text') return esc(value) || '—';
        if (column.type === 'goal') return `<div title="${esc(M.metricHelp(row, 'goal', config, row.goal == null))}" class="goal">${num(row.goal)}<span>/</span>${num(row.dayGoal, 1)} шт</div><span class="stock-status">${esc([row.stockStatus, row.stockEnds].filter(Boolean).join(' · '))}</span>`;
        if (column.type === 'note') {
            if (!value && !canWriteNotes(payload.week[column.idx])) return '';
            const label = value ? 'Записи' : 'Добавить запись';
            return `<button class="cell-note ${value ? '' : 'empty'}" data-note="${esc(row.id)}" data-day="${column.idx}" aria-label="${label} ${weekdays[column.idx]}: ${esc(row.name)}"><span class="note-content">${esc(value || '+ Добавить запись')}</span></button>`;
        }
        if (value == null) {
            const missingCtr = isWb && (column.metric === 'ctr' || column.key === 'totalCtr');
            const missingWbOrders = isWb && column.type === 'day';
            const hint = missingWbOrders ? 'Нет данных для расчёта заказов за вычетом отмен.' : missingCtr ? title(column) : help;
            return `<span class="empty-value" title="${esc(hint)}">—</span>${marker}`;
        }
        if (column.type === 'stock') return `<strong title="${esc(help)}">${num(value)}</strong>${marker}<span class="cell-sub" title="${esc('Сток / среднесуточные заказы за ' + shortDate(payload.stockPreviousFrom) + '–' + shortDate(payload.stockPreviousTo) + '. ' + M.metricHelp(row, 'stockDays', config, row.stockDays == null))}">${row.stockDays != null ? '≈ ' + num(row.stockDays, 1) + ' дней запаса' + (row.stockPartial === true ? ' · известная часть' : '') : row.stockOrdersComplete && row.stockDailyOrders === 0 ? 'Нет заказов за прошлую неделю' : 'Запас дней: нет данных'}</span>`;
        if (column.type === 'rating') return `<span class="rating">★</span> <strong>${num(value, 1)}</strong>`;
        if (column.type === 'day') return `<span title="${esc(isWb ? title(column) : help)}">${orderBadge(value, row.dayGoal)}</span>${marker}`;
        if (['difference', 'deviation'].includes(column.type)) return `<span title="${esc(help)}" class="turnover-change ${value < 0 ? 'below' : value > 0 ? 'above' : ''}">${format(value, column)}</span>${marker}`;
        return `<span title="${esc(help)}" class="cell-main ${column.type === 'roi' ? value < 0 ? 'negative' : value > 0 ? 'positive' : '' : ''}">${format(value, column)}</span>${marker}`;
    }
    function buildColumns(keepPage = false) {
        columns = M.displayColumns(visibleGroups, $('sheet-order').checked, 160, hiddenColumns, pinnedColumns, isWb);
        const active = new Set(columns.map(column => column.index));
        Object.keys(state.filters).forEach(index => { if (!active.has(Number(index))) delete state.filters[index]; });
        if (!active.has(state.colorColumn)) state.color = $('color-filter').value = 'all';
        $('color-column').innerHTML = columns.filter(column => ['roi', 'difference', 'deviation', 'day'].includes(column.type)).map(column => `<option value="${column.index}">${esc(label(column).replace(/<br>/g, ' '))}</option>`).join('');
        $('color-column').disabled = $('color-filter').disabled = !$('color-column').options.length;
        if (!active.has(state.colorColumn)) state.colorColumn = Number($('color-column').value);
        $('color-column').value = state.colorColumn;
        renderColumnSettings();
        root.classList.toggle('compact', $('dense').checked);
        $('table').style.width = columns.reduce((sum, column) => sum + column.width, 0) + 'px';
        $('cols').innerHTML = columns.map(column => `<col style="width:${column.width}px">`).join('');
        const groups = [];
        columns.forEach(column => {
            if (column.frozenLeft == null && groups.at(-1)?.frozenLeft == null && groups.at(-1)?.key === column.group) groups.at(-1).columns.push(column);
            else groups.push({key: column.group, columns: [column], frozenLeft: column.frozenLeft});
        });
        const groupHeaders = groups.map(group => {
            const pinned = group.frozenLeft != null;
            const key = group.columns[0].key;
            const name = pinned && key === 'code' ? 'Код' : isWb && group.key === 'week' ? 'Заказы за вычетом отмен · 7 завершённых дней и сегодня' : M.groups[group.key];
            return `<th colspan="${group.columns.length}" data-section="${group.key}" class="tone-${group.key} ${pinned ? 'frozen' : ''}" ${pinned ? `style="left:${group.frozenLeft}px"` : ''}>${esc(name)}</th>`;
        }).join('');
        $('thead').innerHTML = `<tr class="group">${groupHeaders}</tr><tr class="heads">${columns.map(column => `<th ${columnAttributes(column)} ${column.type === 'spacer' ? '' : `data-filter-column="${column.index}" ${M.numeric(column) ? 'data-filter-type="number"' : ''}`} title="${esc(title(column))}">${label(column)}</th>`).join('')}</tr><tr class="totals"></tr>`;
        root.querySelectorAll('[data-jump]').forEach(button => { button.hidden = jumpColumnIndex(button) < 0; });
        // Stable column IDs keep filters attached to the right fields when groups move.
        $('table')._tfFilters = state.filters;
        // The filter adapter resets pagination. A background refresh renders the current page below.
        window.CheckStockTableFilter.refresh($('table'), {applyFilters: !keepPage});
        $('thead').querySelectorAll('[data-filter-column]').forEach(header => {
            header.querySelector('.tf-btn')?.classList.toggle('tf-btn--active', !!state.filters[header.dataset.filterColumn]);
        });
        savePreferences();
    }
    function columnAttributes(column, extra = '') {
        return `class="tone-${column.group} ${column.frozenLeft != null ? 'frozen ' : ''}${column.type === 'spacer' ? 'spacer ' : ''}${extra}" ${column.frozenLeft != null ? `style="left:${column.frozenLeft}px"` : ''}`;
    }
    function renderStoreSummary(filtered) {
        const toggle = $('summary-toggle'), action = summaryCollapsed ? 'Развернуть по магазинам' : 'Свернуть до общего итога';
        toggle.setAttribute('aria-expanded', String(!summaryCollapsed));
        toggle.setAttribute('aria-label', action); toggle.title = action;
        $('summary-arrow').textContent = summaryCollapsed ? '▾' : '▴';
        if (!payload) return;
        const stores = summaryCollapsed && filtered.length ? [{project: 'Все магазины', ...M.turnoverTotals(filtered)}] : M.storeTurnover(filtered);
        $('store-summary').innerHTML = stores.map(store => `<tr class="${summaryCollapsed ? 'summary-total' : ''}"><th scope="row">${esc(store.project)}</th>${['plan', 'fact', 'forecast', 'deviation', 'difference'].map(key => `<td class="${['difference', 'deviation'].includes(key) ? store[key] < 0 ? 'turnover-change below' : store[key] > 0 ? 'turnover-change above' : '' : ''}">${['difference', 'deviation'].includes(key) && store[key] > 0 ? '+' : ''}${key === 'deviation' ? pct(store[key]) : num(store[key], 2)}</td>`).join('')}</tr>`).join('') || '<tr><td colspan="6">Нет товаров по выбранным фильтрам</td></tr>';
    }
    function renderPage() {
        if (!payload) return;
        const filtered = M.tableRows(rows, state);
        const pages = Math.max(1, Math.ceil(filtered.length / state.pageSize));
        state.page = Math.min(Math.max(1, state.page), pages);
        const start = (state.page - 1) * state.pageSize;
        $('thead').querySelector('.totals').innerHTML = columns.map((column, i) => {
            const total = M.summaryDetails(filtered, column), value = total.value;
            const title = [M.qualityHelp(total), total.includedCards != null ? `Учтено товаров ${market}: ${total.includedCards}. Без пары исходных значений: ${total.missingCards}. Исключено из-за различий исходных значений размеров: ${total.conflictingCards}.` : 'Итоги по всем отфильтрованным товарам; неизвестные значения не включены'].filter(Boolean).join('. ');
            const status = M.qualityLabel(total);
            return `<th ${columnAttributes(column)} title="${esc(title)}">${i === 0 ? 'Итого · ' + filtered.length : value == null && !status ? '' : `<span class="${['difference', 'deviation'].includes(column.type) ? 'turnover-change ' + (value < 0 ? 'below' : value > 0 ? 'above' : '') : ''}">${format(value, column)}</span>${status ? `<span class="cell-sub">${esc(status)}</span>` : ''}`}</th>`;
        }).join('');
        $('tbody').innerHTML = filtered.slice(start, start + state.pageSize).map(row => `<tr data-row="${esc(row.id)}" class="${selected?.id === row.id ? 'selected' : ''}">${columns.map(column => `<td ${columnAttributes(column, ['product', 'person', 'name', 'text', 'note', 'goal'].includes(column.type) ? 'text' : ['project', 'code', 'photo', 'day'].includes(column.type) ? 'center' : '')}>${cell(row, column)}</td>`).join('')}</tr>`).join('');
        renderStoreSummary(filtered);
        $('count').textContent = num(filtered.length);
        $('pagination').textContent = filtered.length ? `Показано ${start + 1}–${Math.min(start + state.pageSize, filtered.length)} из ${filtered.length} товаров` : 'Показано 0 товаров';
        $('page-number').textContent = state.page + ' / ' + pages;
        $('page-prev').disabled = state.page === 1 || loading;
        $('page-next').disabled = state.page === pages || loading;
        $('empty').hidden = filtered.length > 0 || loading;
        $('export').disabled = loading || !filtered.length;
    }
    $('table')._tfAdapter = {
        values: idx => M.filter(rows, state).map(row => M.filterValue(row, [...M.fields, M.combined][idx])),
        filter: filters => { state.filters = filters || {}; state.page = 1; renderPage(); },
        sort: (idx, direction) => { state.sort = Number(idx); state.direction = direction === 'desc' ? -1 : 1; state.page = 1; renderPage(); },
    };
    async function loadWeek(week, refresh = false) {
        const scroll = $('table-scroll');
        const position = refresh && card ? {left: scroll.scrollLeft, top: scroll.scrollTop} : null;
        pending?.abort();
        const controller = new AbortController();
        pending = controller;
        requestedWeek = week;
        loading = true;
        $('table-scroll').setAttribute('aria-busy', 'true');
        $('load-status').hidden = false;
        $('load-status').textContent = 'Загрузка данных за ' + shortDate(week) + '–' + shortDate(addDays(week, 6)) + '…';
        $('export').disabled = true;
        if (!refresh) closeDrawer();
        try {
            const response = await fetch(config.apiBase + '/analyzer?week=' + encodeURIComponent(week), {signal: controller.signal, headers: {'Accept': 'application/json'}});
            const body = await response.json();
            if (!response.ok || !body.ok) throw new Error(body.detail || body.error || 'Не удалось загрузить данные');
            if (controller !== pending) return false;
            const selectedId = refresh && selected ? selected.id : null;
            payload = body;
            config.today = body.today;
            rows = body.rows;
            loadedWeek = body.week[0];
            if (!refresh) {
                state.page = 1;
                state.filters = {};
            }
            $('week-label').textContent = shortDate(body.week[0]) + '–' + shortDate(body.week[6]) + ' ' + body.week[6].slice(0, 4);
            $('week-caption').textContent = loadedWeek === monday(body.today) ? 'Текущая неделя' : 'Выбранная неделя';
            $('load-status').hidden = true;
            loading = false;
            buildColumns(refresh && !!card);
            if (selectedId) {
                if (card && !rows.some(row => row.id === selectedId)) closeDrawer();
                else openDrawer(selectedId, drawerDay, true);
            }
            return true;
        } catch (error) {
            if (error.name === 'AbortError') return false;
            $('load-status').textContent = `${error.message}. ${payload ? 'На экране осталась ранее загруженная неделя. ' : ''}`;
            const retry = document.createElement('button');
            retry.className = 'button';
            retry.textContent = 'Повторить';
            retry.onclick = () => loadWeek(week, refresh);
            $('load-status').append(retry);
            requestedWeek = loadedWeek || monday(config.today);
            return false;
        } finally {
            if (controller === pending) {
                loading = false;
                $('table-scroll').setAttribute('aria-busy', 'false');
                $('next-week').disabled = requestedWeek >= monday(config.today);
                renderPage();
                if (position) scroll.scrollTo(position);
            }
        }
    }
    function openRelated(id) {
        const row = rows.find(item => item.id === id);
        if (!row || row.store_slug !== selected?.store_slug || loading) return false;
        const index = M.tableRows(rows, state).findIndex(item => item.id === id);
        if (index >= 0) {
            state.page = Math.floor(index / state.pageSize) + 1;
            renderPage();
            $('tbody').querySelector('[data-row="' + CSS.escape(id) + '"]')?.scrollIntoView({block: 'nearest'});
        }
        openDrawer(id);
        return true;
    }
    function closeDrawer() {
        rememberDraft();
        if (card) card.close();
        $('drawer').hidden = true;
        selected = null;
        if (card && focusTarget) {
            const target = $('tbody').querySelector(focusTarget);
            (target || $('table-scroll')).focus({preventScroll: true});
            focusTarget = null;
        }
        $('tbody').querySelectorAll('.selected').forEach(row => row.classList.remove('selected'));
    }
    function openDrawer(id, day = null, refresh = false) {
        const row = rows.find(item => item.id === id);
        if (!row || loading) return;
        const editor = refresh && document.activeElement === $('note-input') ? $('note-input') : null;
        rememberDraft();
        selected = row;
        drawerDay = day;
        const editable = canWriteNotes(day === null ? payload.today : payload.week[day]);
        editorDay = editable ? payload.today : null;
        const weekEnd = payload.week[6] < payload.today ? payload.week[6] : payload.today;
        const barsMax = Math.max(1, ...row.week.filter(value => value != null));
        $('drawer-body').innerHTML = `<div class="drawer-product">${photo(row)}<div><h2>${esc(row.name)}</h2><p>${esc(row.project)} · ${esc(row.article)}<br>${esc(row.barcode)}</p></div></div>
            <details class="product-metrics"><summary>Показатели и заказы за неделю</summary>
            <div class="detail-metrics"><div><small>Сток${row.stockPartial ? ' · известная часть' : ''}</small><strong>${num(row.stock)}</strong><small>${row.stockDays != null ? '≈ ' + num(row.stockDays, 1) + ' дней запаса' : 'Запас дней не рассчитан'}</small></div><div><small>Заказов в сутки · ${shortDate(payload.stockPreviousFrom)}–${shortDate(payload.stockPreviousTo)}</small><strong>${num(row.stockDailyOrders, 1)}</strong></div><div><small>РОИ · накопительный итог</small><strong>${pct(row.roi)}</strong><small>${esc(M.qualityHelp(M.metricQuality(row, 'roi')))}</small></div><div><small>ДРР · накопительный итог</small><strong>${pct(row.drr)}</strong><small>${esc(M.qualityHelp(M.metricQuality(row, 'drr')))}</small></div></div>
            <p class="data-coverage">Заказы: ${row.coverage.orders}/${row.coverage.expected} дней · Реклама: ${row.coverage.advertising}/${row.coverage.expected} дней.<br>${row.coverage.roiComplete ? 'Данные ROI полные.' : 'ROI рассчитан по доступным данным.'}</p>
            ${!row.coverage.roiComplete ? `<details class="coverage-details"><summary>Каких данных не хватает для ROI</summary>${row.coverage.roiMessages.map(message => `<p>${esc(message)}</p>`).join('') || '<p>Недостаточно исходных данных.</p>'}</details>` : ''}
            <h3>Заказы по дням</h3><div class="days-bars">${row.week.map((value, idx) => `<div class="bar ${payload.week[idx] === payload.today ? 'current' : ''}" style="height:${value == null ? 3 : Math.max(3, value / barsMax * 80)}px"><b>${num(value)}</b><small>${weekdays[idx]}</small></div>`).join('')}</div>
            </details>
            <h3>Комментарии · ${shortDate(payload.week[0])}–${shortDate(weekEnd)}</h3>
            <div id="note-history" class="note-history"></div>
            ${editable ? `<div class="note-editor-heading"><label for="note-input" id="note-editor-label">Комментарий на сегодня · ${shortDate(payload.today)}</label><button type="button" class="note-edit" id="new-note">Новая запись</button></div><textarea id="note-input" maxlength="4000" placeholder="Что сделали, что проверить, план действий"></textarea>` : ''}
            <details class="source-details"><summary>Сохранённые данные</summary>${Object.entries({stock: 'Каталог', prices: 'Цена', reference: 'Цели и справочник', orders: 'Заказы', advertising: 'Реклама'}).map(([key, name]) => `<p>${name}: ${dateTime(row.updated[key])}</p>`).join('')}<p>ТО факт за ${shortDate(payload.turnover_day)}: ${money(row.fact)}. Коэф D = ${num(row.coeff, 2)} на ${num(payload.coefficient_hour)}:00 МСК.</p></details>`;
        $('save-note').hidden = !editable;
        $('save-note').disabled = noteSaving;
        if (!card) $('drawer').hidden = false;
        else if (!refresh) {
            const key = CSS.escape(row.id);
            focusTarget = day == null ? '[data-open="' + key + '"]' : '[data-note="' + key + '"][data-day="' + day + '"]';
            card.open(row, day != null);
        }
        if (!refresh) $('drawer-body').scrollTop = 0;
        renderNotes();
        if (editable) {
            const draft = noteDrafts.get(row.id);
            const latest = (row.noteHistory || []).filter(note => note.action_date === payload.today && note.can_edit).at(-1);
            if (draft?.day === payload.today) setNoteEditor(draft.id, draft.text, draft.previousNote);
            else setNoteEditor(latest?.id, latest?.note ?? '');
            $('note-input').disabled = noteSaving;
            $('new-note').disabled = noteSaving;
            $('note-input').oninput = rememberDraft;
            $('new-note').onclick = () => { setNoteEditor(null, ''); rememberDraft(); $('note-input').focus(); };
        }
        $('tbody').querySelectorAll('[data-row]').forEach(node => node.classList.toggle('selected', node.dataset.row === row.id));
        if (editor && $('note-input')) {
            $('note-input').focus({preventScroll:true});
            $('note-input').setSelectionRange(editor.selectionStart, editor.selectionEnd);
        }
        if (!refresh && day != null) $('note-history').querySelector(`[data-date="${payload.week[day]}"]`)?.scrollIntoView({block: 'nearest'});
    }
    function rememberDraft() {
        if (selected && $('note-input')) {
            noteDrafts.set(selected.id, {day: editorDay, id: editingNoteId, text: $('note-input').value, previousNote: editingPreviousNote});
        }
    }
    function setNoteEditor(id, text, previousNote = text) {
        editingNoteId = id ?? null;
        editingPreviousNote = id == null ? null : previousNote;
        if (!$('note-input')) return;
        $('note-input').value = text;
        $('note-editor-label').textContent = (editingNoteId != null ? 'Изменить комментарий' : 'Новый комментарий') + ' · ' + shortDate(payload.today);
    }
    function renderNotes() {
        $('note-history').innerHTML = (selected.noteHistory || []).map(note => `<article data-date="${esc(note.action_date)}"><div class="note-heading"><strong>${shortDate(note.action_date)}.${note.action_date.slice(0, 4)}</strong>${!$('save-note').hidden && canWriteNotes(note.action_date) && note.can_edit ? `<button class="note-edit" data-edit-note="${note.id}">Изменить</button>` : ''}</div><p>${esc(note.note)}</p><small>${esc(note.user_name)} · ${esc(dateTime(note.created_at))}</small>${note.updated_at ? `<small>Изменено: ${esc(note.updated_by)} · ${esc(dateTime(note.updated_at))}</small>` : ''}</article>`).join('') || '<p class="muted">С начала выбранной недели записей пока нет.</p>';
        $('note-history').querySelectorAll('[data-edit-note]').forEach(button => button.onclick = () => {
            if (noteSaving) return;
            const note = selected.noteHistory.find(note => note.id === Number(button.dataset.editNote));
            if (!note?.can_edit) return;
            setNoteEditor(note.id, note.note); rememberDraft(); $('note-input').focus();
        });
    }
    $('save-note').addEventListener('click', async () => {
        const textArea = $('note-input');
        if (noteSaving || !selected || !textArea || !canWriteNotes(editorDay)) return;
        const note = textArea.value.trim();
        if (!note) { toast('Введите текст записи'); return; }
        const rowId = selected.id, noteId = editingNoteId, day = payload.today;
        noteSaving = true;
        $('save-note').disabled = true;
        textArea.disabled = true;
        $('new-note').disabled = true;
        try {
            const response = await fetch(config.apiBase + '/analyzer/notes' + (noteId != null ? '/' + noteId : ''), {method: noteId != null ? 'PUT' : 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(noteId != null ? {note, previous_note: editingPreviousNote} : {store: selected.store_slug, article: selected.article, day, note})});
            const body = await response.json();
            if (!response.ok || !body.ok) throw new Error(typeof body.detail === 'string' ? M.reasonMessage(body.detail) : 'Не удалось сохранить запись');
            // A card refresh can replace the rows while the note request is in flight.
            const row = rows.find(item => item.id === rowId);
            noteDrafts.set(rowId, {day, id: body.note.id, text: body.note.note, previousNote: body.note.note});
            if (!row) return;
            row.noteHistory = [...(row.noteHistory || []).filter(item => item.id !== body.note.id), body.note].sort((a, b) => a.action_date.localeCompare(b.action_date) || a.created_at.localeCompare(b.created_at) || a.id - b.id);
            const dayIndex = payload.week.indexOf(body.note.action_date);
            if (dayIndex >= 0) row.notes[dayIndex] = row.noteHistory.filter(note => note.action_date === body.note.action_date);
            if (selected === row) {
                renderNotes();
                if (editorDay === day && $('note-input')) setNoteEditor(body.note.id, body.note.note);
            }
            renderPage();
            toast('Запись сохранена');
        } catch (error) { toast(error.message); }
        finally {
            noteSaving = false;
            $('save-note').disabled = false;
            textArea.disabled = false;
            if ($('note-input')) $('note-input').disabled = false;
            if ($('new-note')) $('new-note').disabled = false;
        }
    });
    function renderColumnSettings() {
        const expanded = new Set([...$('groups-list').querySelectorAll('details[open]')].map(item => item.dataset.section));
        $('groups-list').innerHTML = Object.entries(M.groups).map(([key, name]) => {
            const shown = visibleGroups.has(key);
            const choices = availableFields.filter(column => column.group === key && column.type !== 'spacer' &&
                ($('sheet-order').checked || !['barcode', 'article', 'image'].includes(column.key)));
            const controls = choices.map(column => {
                const id = M.columnId(column);
                const visible = !hiddenColumns.has(id) || column.key === 'name';
                const fixed = ['name', 'code'].includes(column.key);
                const pinned = pinnedColumns.has(id);
                const caption = column.key === 'name' && !$('sheet-order').checked ? 'Карточка товара' :
                    (payload ? label(column) : column.label).replace(/<br>/g, ' ') || column.key;
                const pin = isWb && !fixed ? `<button type="button" data-pin="${esc(id)}" aria-pressed="${pinned}" aria-label="${pinned ? 'Открепить' : 'Закрепить'}: ${esc(caption)}" ${!shown || !visible ? 'disabled' : ''}>${pinned ? 'Открепить' : 'Закрепить'}</button>` : '';
                return `<div class="column-choice"><label><input type="checkbox" data-column="${esc(id)}" ${visible ? 'checked' : ''} ${column.key === 'name' || !shown ? 'disabled' : ''}>${esc(caption)}</label>${pin}</div>`;
            }).join('');
            const groupName = isWb && key === 'week' ? 'Заказы по дням' : name;
            return `<details data-section="${key}" ${expanded.has(key) ? 'open' : ''}><summary>${esc(groupName)}</summary><label><input type="checkbox" data-group="${key}" ${shown ? 'checked' : ''} ${key === 'product' ? 'disabled' : ''}>Показать блок</label><div class="column-choices">${controls}</div></details>`;
        }).join('');
    }
    renderColumnSettings();
    $('groups-list').onclick = event => {
        const button = event.target.closest('[data-pin]');
        if (!button || button.disabled) return;
        const id = button.dataset.pin;
        if (pinnedColumns.has(id)) pinnedColumns.delete(id);
        else pinnedColumns.add(id);
        if (payload) { buildColumns(); renderPage(); }
        else { renderColumnSettings(); savePreferences(); }
        $('groups-list').querySelector('[data-pin="' + CSS.escape(id) + '"]')?.focus();
    };
    $('groups-list').onchange = event => {
        const input = event.target;
        if (input.dataset.group && input.dataset.group !== 'product') input.checked ? visibleGroups.add(input.dataset.group) : visibleGroups.delete(input.dataset.group);
        if (input.dataset.column) input.checked ? hiddenColumns.delete(input.dataset.column) : hiddenColumns.add(input.dataset.column);
        state.page = 1;
        if (payload) { buildColumns(); renderPage(); } else { renderColumnSettings(); savePreferences(); }
    };
    $('show-all').onclick = () => { Object.keys(M.groups).forEach(key => visibleGroups.add(key)); hiddenColumns.clear(); if (payload) { buildColumns(); renderPage(); } else { renderColumnSettings(); savePreferences(); } };
    $('sheet-order').onchange = () => { state.filters = {}; if (payload) { buildColumns(); renderPage(); } else renderColumnSettings(); };
    $('dense').onchange = () => { root.classList.toggle('compact', $('dense').checked); savePreferences(); };
    function toggleColumns(open) {
        $('column-panel').hidden = !open;
        $('columns-toggle').setAttribute('aria-expanded', String(open));
        if (open) {
            const rect = $('columns-toggle').getBoundingClientRect();
            $('column-panel').style.top = rect.bottom + 6 + 'px';
            $('column-panel').style.right = Math.max(10, innerWidth - rect.right) + 'px';
            $('column-panel').style.maxHeight = Math.max(160, innerHeight - rect.bottom - 18) + 'px';
        }
    }
    $('columns-toggle').onclick = () => toggleColumns($('column-panel').hidden);
    $('columns-done').onclick = () => toggleColumns(false);
    document.addEventListener('click', event => { if (!event.target.closest('.columns-wrap')) toggleColumns(false); });
    $('summary-toggle').onclick = () => { summaryCollapsed = !summaryCollapsed; savePreferences(); renderStoreSummary(M.tableRows(rows, state)); };
    renderStoreSummary([]);
    $('search').oninput = event => { state.query = event.target.value; state.page = 1; renderPage(); };
    root.querySelectorAll('[data-state]').forEach(button => button.onclick = () => {
        state.segment = button.dataset.state;
        root.querySelectorAll('[data-state]').forEach(item => { item.classList.toggle('active', item === button); item.setAttribute('aria-pressed', String(item === button)); });
        state.page = 1;
        renderPage();
    });
    $('reset').onclick = () => {
        state.query = state.project = state.manager = '';
        $('search').value = '';
        state.filters = {};
        state.color = $('color-filter').value = 'all';
        $('table')._tfFilters = {};
        root.querySelector('[data-state="all"]').click();
        buildColumns();
    };
    $('page-size').onchange = event => { state.pageSize = Number(event.target.value); state.page = 1; renderPage(); };
    $('color-filter').onchange = () => { state.color = $('color-filter').value; state.page = 1; renderPage(); };
    $('color-column').onchange = () => { state.colorColumn = Number($('color-column').value); state.page = 1; renderPage(); };
    $('page-prev').onclick = () => { state.page--; renderPage(); };
    $('page-next').onclick = () => { state.page++; renderPage(); };
    $('prev-week').onclick = () => loadWeek(addDays(requestedWeek, -7));
    $('next-week').onclick = () => { if (requestedWeek < monday(config.today)) loadWeek(addDays(requestedWeek, 7)); };
    $('close-drawer').onclick = closeDrawer;
    $('tbody').addEventListener('click', async event => {
        const open = event.target.closest('[data-open]'), note = event.target.closest('[data-note]'), copy = event.target.closest('[data-copy]');
        if (open) openDrawer(open.dataset.open);
        if (note) openDrawer(note.dataset.note, Number(note.dataset.day));
        if (copy) { try { await navigator.clipboard.writeText(copy.dataset.copy); toast('Артикул скопирован'); } catch { toast('Не удалось скопировать артикул'); } }
    });
    function jumpColumnIndex(button) {
        const idx = columns.findIndex(column => column.group === button.dataset.jump);
        return idx >= 0 ? idx : columns.findIndex(column => column.group === button.dataset.jumpFallback);
    }
    root.querySelectorAll('[data-jump]').forEach(button => button.onclick = () => {
        const idx = jumpColumnIndex(button);
        if (idx < 0) return;
        const scroll = $('table-scroll'), headers = $('thead').querySelector('.heads').children;
        const pinned = [...headers].filter(header => header.classList.contains('frozen'));
        const visibleStart = pinned.length ? Math.max(...pinned.map(header => header.getBoundingClientRect().right)) : scroll.getBoundingClientRect().left + scroll.clientLeft;
        const left = idx === 0 ? 0 : scroll.scrollLeft + headers[idx].getBoundingClientRect().left - visibleStart;
        scroll.scrollTo({left: Math.max(0, left), behavior: 'instant'});
        root.querySelectorAll('[data-jump]').forEach(item => item.classList.toggle('active', item === button));
    });
    document.addEventListener('keydown', event => {
        if (event.key === 'Escape') { if (!card) closeDrawer(); toggleColumns(false); }
    });
    $('export').onclick = () => {
        if (!payload || loading) return;
        const exported = availableFields.filter(column => column.type !== 'spacer');
        const lines = M.qualityCsv(M.tableRows(rows, state), exported,
            (row, column) => column.type === 'photo' ? row.image : M.value(row, column),
            column => label(column).replace(/<br>/g, ' '), undefined, config.qualityExport);
        const blob = new Blob(['\uFEFF' + lines.map(line => line.map(M.csvCell).join(';')).join('\r\n')], {type: 'text/csv;charset=utf-8'});
        const url = URL.createObjectURL(blob), link = document.createElement('a');
        link.href = url;
        link.download = `${config.exportPrefix}-analyzer-${loadedWeek}.csv`;
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
        toast('Экспортированы все отфильтрованные товары');
    };
    function refreshHourlyCoefficient() {
        if (document.hidden || loading || noteSaving || !payload?.coefficient_valid_until) return;
        if (Date.now() < coefficientRetryAfter || Date.now() < Date.parse(payload.coefficient_valid_until)) return;
        coefficientRetryAfter = Date.now() + 60000;
        loadWeek(requestedWeek, true);
    }
    setInterval(refreshHourlyCoefficient, 1000);
    document.addEventListener('visibilitychange', refreshHourlyCoefficient);
    if (config.hourlySettings) {
        const dialog = document.getElementById('hourly-settings');
        const storeSelect = document.getElementById('hourly-store');
        const status = document.getElementById('hourly-status');
        const fields = document.getElementById('hourly-fields');
        const save = document.getElementById('hourly-save');
        let revision = 0, selectedStore = '', requestId = 0;
        const readSettings = async () => {
            const id = ++requestId;
            selectedStore = storeSelect.value;
            save.disabled = true;
            status.textContent = 'Загрузка…';
            try {
                const response = await fetch(config.apiBase + '/settings/' + encodeURIComponent(selectedStore));
                const body = await response.json();
                if (id !== requestId) return;
                if (!response.ok) throw new Error(body.detail || 'Не удалось загрузить коэффициенты');
                revision = body.revision;
                const values = new Map(body.hourly_d_coefficients.map(item => [item.hour,item.value]));
                fields.innerHTML = Array.from({length:24}, (_,hour) => `<label>${String(hour).padStart(2,'0')}:00 <input aria-label="Коэффициент ${hour}:00" data-hour="${hour}" type="number" min="0" max="${config.maxD || 100}" step="any" value="${values.get(hour) ?? ''}" style="width:75px"></label>`).join('');
                status.textContent = '';
                save.disabled = false;
            } catch (error) { if (id === requestId) status.textContent = error.message; }
        };
        const open = document.getElementById('hourly-settings-open');
        open.hidden = false;
        open.onclick = () => {
            if (!payload) return;
            const stores = payload.stores || [...new Set(rows.map(row => row.store_slug))];
            storeSelect.innerHTML = stores.map(store => `<option value="${esc(store)}">${esc(rows.find(row => row.store_slug === store)?.project || store)}</option>`).join('');
            dialog.showModal();
            readSettings();
        };
        storeSelect.onchange = readSettings;
        document.getElementById('hourly-reload').onclick = readSettings;
        save.onclick = async () => {
            const hourly_d_coefficients = [...fields.querySelectorAll('[data-hour]')].map(input => ({hour:Number(input.dataset.hour), value:input.value === '' ? null : Number(input.value)}));
            if (hourly_d_coefficients.some(item => item.value !== null && (!Number.isFinite(item.value) || item.value < 0))) { status.textContent = 'Введите конечные неотрицательные числа.'; return; }
            const store = selectedStore;
            save.disabled = true;
            storeSelect.disabled = true;
            try {
                const response = await fetch(config.apiBase + '/settings/' + encodeURIComponent(store), {method:'PUT', headers:{'Content-Type':'application/json'}, body:JSON.stringify({hourly_d_coefficients,revision})});
                const body = await response.json();
                if (response.status === 409) throw new Error('Коэффициенты уже изменены. Ваш ввод сохранён в форме; загрузите сохранённую версию для сравнения.');
                if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : 'Не удалось сохранить коэффициенты');
                revision = body.revision;
                status.textContent = 'Сохранено';
                loadWeek(requestedWeek, true);
            } catch (error) { status.textContent = error.message; }
            finally { save.disabled = false; storeSelect.disabled = false; }
        };
    }
    loadWeek(requestedWeek);
})();
