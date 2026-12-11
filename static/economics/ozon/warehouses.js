window.OzonWarehousesUI = (() => {
    'use strict';
    const sessions = new WeakMap();
    const names = {fbo: 'FBO', fbs: 'FBS', ff: 'Фулфилмент'};
    const number = new Intl.NumberFormat('ru-RU', {maximumFractionDigits: 1});
    const format = value => value == null ? '—' : number.format(value);
    let sequence = 0;

    function clear(root) {
        const session = sessions.get(root);
        if (!session) return;
        session.controller.abort();
        session.section.remove();
        sessions.delete(root);
    }

    function figures(row, data, period) {
        for (const value of [data.available, data.orders[period], data.inbound, data.coverage_days_by_period[period]]) {
            row.insertCell().textContent = format(value);
        }
    }

    function draw(session) {
        const {section, result, period} = session;
        const table = section.querySelector('table');
        const fragment = document.createDocumentFragment();
        for (const group of result.groups) {
            const body = document.createElement('tbody');
            const total = body.insertRow();
            total.className = 'oz-warehouse-total';
            const title = document.createElement('th');
            title.scope = 'row';
            const toggle = document.createElement('button');
            toggle.type = 'button';
            toggle.textContent = names[group.group];
            const rows = document.createElement('tbody');
            rows.id = 'oz-warehouse-' + session.id + '-' + group.group;
            toggle.setAttribute('aria-controls', rows.id);
            function expand(open) {
                rows.hidden = !open;
                toggle.setAttribute('aria-expanded', String(open));
                if (open) session.open.add(group.group);
                else session.open.delete(group.group);
            }
            expand(session.open.has(group.group));
            toggle.onclick = () => expand(rows.hidden);
            title.append(toggle);
            total.append(title);
            figures(total, group.total, period);
            const visibleRows = group.rows.filter(item => (item.available ?? 0) !== 0 || item.inbound > 0);
            for (const item of visibleRows) {
                const row = rows.insertRow();
                const name = document.createElement('th');
                name.scope = 'row';
                name.textContent = item.cluster ? 'Кластер · ' + item.warehouse : item.warehouse || 'Склад не указан';
                row.append(name);
                figures(row, item, period);
            }
            if (!visibleRows.length) {
                const empty = rows.insertRow().insertCell();
                empty.colSpan = 5;
                empty.textContent = 'Нет складов для отображения';
            }
            fragment.append(body, rows);
        }
        for (const body of Array.from(table.tBodies)) body.remove();
        table.append(fragment);
        section.querySelector('[data-note]').textContent = !result.inbound_complete && !result.inbound_updated_at
            ? 'Выгрузка поставок пока недоступна.' : '';
        section.querySelector('.oz-warehouse-scroll').hidden = false;
    }

    async function load(root, product, session) {
        const {section, controller} = session;
        const note = section.querySelector('[data-note]');
        const retry = section.querySelector('[data-retry]');
        retry.hidden = true;
        note.textContent = 'Загружаем склады и заказы…';
        section.setAttribute('aria-busy', 'true');
        try {
            const query = new URLSearchParams({store: product.store_slug, article: product.article});
            const response = await fetch('/api/unit-economics-1c/ozon/warehouses?' + query,
                {headers: {Accept: 'application/json'}, signal: controller.signal});
            if (!response.ok) throw Error();
            const result = await response.json();
            if (sessions.get(root) !== session) return;
            session.result = result;
            draw(session);
        } catch (error) {
            if (controller.signal.aborted || sessions.get(root) !== session) return;
            note.textContent = 'Не удалось загрузить склады и заказы.';
            retry.hidden = false;
        } finally {
            if (sessions.get(root) === session) section.setAttribute('aria-busy', 'false');
        }
    }

    function render(root, product) {
        const previous = sessions.get(root);
        if (previous?.article === product.article && previous.store === product.store_slug) return;
        clear(root);
        const anchor = root.querySelector('#ue1c-glued-section');
        const section = document.getElementById('ozon-warehouses-template').content.firstElementChild.cloneNode(true);
        anchor.before(section);
        const session = {section, article: product.article, store: product.store_slug, period: 14,
            open: new Set(['fbo']), id: ++sequence, controller: new AbortController()};
        sessions.set(root, session);
        const buttons = section.querySelectorAll('[data-days]');
        for (const button of buttons) {
            button.onclick = () => {
                session.period = Number(button.dataset.days);
                for (const option of buttons) option.setAttribute('aria-pressed', String(option === button));
                if (session.result) draw(session);
            };
        }
        section.querySelector('[data-retry]').onclick = () => load(root, product, session);
        return load(root, product, session);
    }

    return {render, clear};
})();
