(function () {
    'use strict';
    const config = JSON.parse(document.getElementById('ym-ad-config').textContent);
    const filters = document.getElementById('ym-ad-filters');
    const status = document.getElementById('ym-ad-status');
    const totals = document.getElementById('ym-ad-totals');
    const table = document.getElementById('ym-ad-rows');
    const pages = document.getElementById('ym-ad-pages');
    const format = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 2 });
    const fields = ['impressions', 'clicks', 'ctr', 'ordered', 'delivered', 'spend', 'drr', 'cpo', 'cpm', 'revenue_share'];
    const pageSize = 100;
    let rows = [];
    let page = 0;
    let controller;

    function show(value, suffix = '') {
        return value == null ? '—' : format.format(value) + suffix;
    }

    function addOption(select, value, label) {
        select.add(new Option(label, value));
    }

    function cell(row, value) {
        const element = row.insertCell();
        element.textContent = value;
        return element;
    }

    function renderRows() {
        table.replaceChildren();
        const pageCount = Math.max(1, Math.ceil(rows.length / pageSize));
        for (const item of rows.slice(page * pageSize, (page + 1) * pageSize)) {
            const row = table.insertRow();
            cell(row, item.store_name);
            cell(row, config.formats[item.format]);
            const product = cell(row, item.name);
            if (item.article) {
                const detail = document.createElement('small');
                detail.textContent = item.article;
                detail.title = item.campaigns.join(', ');
                product.append(detail);
            }
            cell(row, item.category || '—');
            fields.forEach(key => cell(row, show(item[key])));
        }
        pages.hidden = pageCount === 1;
        pages.querySelector('span').textContent = (page + 1) + ' из ' + pageCount;
        pages.querySelector('[data-step="-1"]').disabled = page === 0;
        pages.querySelector('[data-step="1"]').disabled = page === pageCount - 1;
    }

    function card(title, lines) {
        const card = document.createElement('div');
        const label = document.createElement('strong');
        label.textContent = title;
        card.append(label);
        lines.forEach(line => {
            const text = document.createElement('p');
            text.textContent = line;
            card.append(text);
        });
        totals.append(card);
    }

    function render(data) {
        const category = filters.elements.category;
        const selected = category.value;
        category.length = 1;
        data.categories.forEach(value => addOption(category, value, value));
        category.value = data.categories.includes(selected) ? selected : '';
        const missing = Object.values(data.coverage).flatMap(item => {
            const lines = [];
            if (item.missing_boost_days.length) lines.push('буст: ' + item.missing_boost_days.length);
            if (item.missing_order_days.length) lines.push('заказы: ' + item.missing_order_days.length);
            if (!filters.elements.article.value && !selected && item.missing_shelf_days.length) {
                lines.push('полки: ' + item.missing_shelf_days.length);
            }
            return lines.length ? [item.name + ' (' + lines.join(', ') + ')'] : [];
        });
        status.textContent = [
            data.rows.length ? 'Строк: ' + format.format(data.rows.length) + '.' : 'За период нет строк по выбранным фильтрам.',
            missing.length ? 'Дней без данных: ' + missing.join('; ') + '.' : '',
        ].filter(Boolean).join(' ');
        Object.values(data.coverage).forEach(item => {
            status.title += [item.name, ...item.missing_boost_days, ...item.missing_order_days, ...item.missing_shelf_days].join(' ') + '\n';
        });
        totals.replaceChildren();
        data.totals.forEach(item => card(config.formats[item.format], [
            'Расходы ' + show(item.spend, ' ₽') + ' · ДРР ' + show(item.drr, '%'),
            'Показы ' + show(item.impressions) + ' · Клики ' + show(item.clicks),
            'CTR ' + show(item.ctr, '%') + ' · CPO ' + show(item.cpo, ' ₽') + ' · CPM ' + show(item.cpm, ' ₽'),
        ]));
        if (!filters.elements.format.value) {
            card('Общий ДРР', [
                show(data.combined_drr, '%'),
                'Буст показов и полки ' + show(data.impression_group_drr, '%'),
            ]);
        }
        rows = data.rows;
        page = 0;
        renderRows();
    }

    async function load() {
        if (controller) controller.abort();
        controller = new AbortController();
        status.textContent = 'Загружаем отчёт…';
        status.title = '';
        const params = new URLSearchParams(new FormData(filters));
        try {
            const response = await fetch(config.endpoint + '?' + params, { signal: controller.signal });
            const data = await response.json();
            if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Ошибка загрузки');
            render(data);
        } catch (error) {
            if (error.name === 'AbortError') return;
            status.textContent = error.message || 'Ошибка загрузки';
            rows = [];
            page = 0;
            totals.replaceChildren();
            renderRows();
        }
    }

    const period = window.CheckStockReportDaily.bindPeriod(filters.elements.date_from, filters.elements.date_to);
    period.set(config.date_from, config.date_to);
    config.stores.forEach(store => addOption(filters.elements.store, store.slug, store.name));
    Object.entries(config.formats).forEach(([key, label]) => addOption(filters.elements.format, key, label));
    filters.addEventListener('submit', event => { event.preventDefault(); load(); });
    pages.addEventListener('click', event => {
        if (!event.target.dataset.step) return;
        page += Number(event.target.dataset.step);
        renderRows();
    });
    load();
})();
