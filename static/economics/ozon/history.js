window.OzonHistoryUI = (() => {
    'use strict';
    const sessions = new WeakMap();
    const dates = new Intl.DateTimeFormat('ru-RU', { timeZone: 'Europe/Moscow', day: '2-digit', month: '2-digit' });
    const dateLabel = value => dates.format(new Date(value + 'T12:00:00Z'));

    function clear(root) {
        const session = sessions.get(root);
        if (!session) return;
        sessions.delete(root);
        session.controller?.abort();
        session.chart?.destroy();
        session.wrap.hidden = false;
        session.status.remove();
        session.heading.textContent = session.originalTitle;
        session.wrap.parentElement.removeAttribute('aria-busy');
    }

    async function render(root, product, userKey, refresh = false) {
        const current = sessions.get(root);
        if (current?.productId === product.id) {
            if (refresh && current.chart) {
                current.cache.clear();
                return load(root, product, current);
            }
            return;
        }
        clear(root);
        const wrap = root.querySelector('#ue1c-chart-wrap');
        const heading = wrap.closest('section').querySelector('h3');
        const status = document.createElement('p');
        status.className = 'ue1c-calculator-note'; status.hidden = true;
        status.setAttribute('role','status');
        wrap.after(status);
        const prefs = window.OzonProductChart.preferences(userKey);
        const session = {productId:product.id, wrap, status, prefs, heading, originalTitle:heading.textContent, cache:new Map()};
        sessions.set(root, session);
        heading.textContent = 'Динамика товара';
        wrap.hidden = true;
        await prefs.ready;
        if (sessions.get(root) !== session) return;
        session.chart = window.OzonProductChart.mount(heading, status, prefs, () => load(root, product, session));
        return load(root, product, session);
    }

    async function load(root, product, session) {
        session.controller?.abort();
        const controller = new AbortController();
        session.controller = controller;
        const {days,enabled} = session.prefs.value;
        const {status} = session;
        status.replaceChildren();
        status.hidden = true;
        session.wrap.parentElement.setAttribute('aria-busy','false');
        if (!enabled) return;
        session.rows = session.cache.get(days);
        session.chart.show(session.rows || [], session.rows ? '' : 'Загружаем динамику Ozon…');
        session.wrap.parentElement.setAttribute('aria-busy', String(!session.rows));
        if (session.rows) return;
        try {
            const query = new URLSearchParams({ store: product.store_slug, article: product.article, days });
            const response = await fetch('/api/unit-economics-1c/ozon/history?' + query, {
                signal: controller.signal, headers: { Accept: 'application/json' },
            });
            if (!response.ok) throw new Error('History unavailable');
            const result = await response.json();
            if (!Array.isArray(result.days)) throw new Error('Invalid history');
            if (sessions.get(root) !== session || session.controller !== controller) return;
            session.rows = result.days.map(row => ({ ...row, label: dateLabel(row.date) }));
            session.cache.set(days, session.rows);
            session.chart.show(session.rows);
        } catch (error) {
            if (sessions.get(root) !== session || session.controller !== controller || error.name === 'AbortError') return;
            session.chart.show([], 'Не удалось загрузить динамику Ozon.');
            const retry = document.createElement('button');
            retry.type = 'button';
            retry.className = 'ue1c-calculator-reset';
            retry.textContent = 'Повторить загрузку графика';
            retry.onclick = () => load(root, product, session);
            status.replaceChildren(retry);
            status.hidden = false;
        } finally {
            if (sessions.get(root) === session && session.controller === controller) {
                session.wrap.parentElement.setAttribute('aria-busy', 'false');
            }
        }
    }

    return {render, clear};
})();
