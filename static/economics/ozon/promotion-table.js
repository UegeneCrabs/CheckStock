window.OzonPromotionTable = (() => {
    'use strict';
    const columns = [
        ['По цене', 62], ['Бустинг, %', 65], ['Название', 152], ['Цена акции', 85],
        ['Макс. цена', 89], ['Прибыль, ₽', 83], ['Маржа, %', 66], ['ROI, %', 60],
    ];
    const widths = columns.map(column => column[1]);
    const format = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 2 });
    const batchSize = 100;
    let expanded = true;

    function node(tag, text, className) {
        const element = document.createElement(tag);
        if (text !== undefined) element.textContent = text;
        if (className) element.className = className;
        return element;
    }

    function button(label, fn) {
        const element = node('button', label, 'ue1c-calculator-reset');
        element.type = 'button';
        element.onclick = fn;
        return element;
    }

    function money(price) {
        if (price?.amount == null) return '—';
        return format.format(Number(price.amount)) + (price.currency === 'RUB' ? ' ₽' : ' ' + price.currency);
    }

    function headings(table) {
        const cols = table.querySelectorAll('col');
        const head = table.querySelector('[data-column-headings]');
        columns.forEach(([title], index) => {
            const col = cols[index];
            const th = node('th', title);
            th.scope = 'col';
            const handle = node('span', undefined, 'ozon-action-resize');
            handle.tabIndex = 0;
            handle.setAttribute('role', 'separator');
            handle.setAttribute('aria-orientation', 'vertical');
            handle.setAttribute('aria-label', 'Ширина столбца «' + title + '»');
            const resize = value => {
                widths[index] = Math.max(50, Math.min(420, value));
                col.style.width = widths[index] + 'px';
                table.style.width = widths.reduce((a, b) => a + b, 0) + 'px';
                handle.setAttribute('aria-valuenow', widths[index]);
            };
            resize(widths[index]);
            handle.onpointerdown = event => {
                event.preventDefault();
                handle.setPointerCapture(event.pointerId);
                const start = event.clientX, width = widths[index];
                handle.onpointermove = move => resize(width + move.clientX - start);
                handle.onlostpointercapture = () => { handle.onpointermove = null; };
            };
            handle.onkeydown = event => {
                if (!['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
                event.preventDefault();
                resize(widths[index] + (event.key === 'ArrowLeft' ? -10 : 10));
            };
            th.append(handle);
            head.append(th);
        });
    }

    function mount(root, options) {
        const panel = document.querySelector('#ozon-promotion-table-template').content.firstElementChild.cloneNode(true);
        root.querySelector('#ue1c-panel-economics > .ue1c-calculator:not(.ue1c-placeholder-calculator)').after(panel);
        panel.open = expanded;
        panel.ontoggle = () => { if (panel.isConnected) expanded = panel.open; };
        const table = panel.querySelector('table');
        const tbody = table.tBodies[0];
        headings(table);
        const status = panel.querySelector('[data-table-status]');
        const participation = panel.querySelector('[data-participation]');
        const rows = new Map();
        let timer, controller, contextKey;

        function create(item) {
            const tr = tbody.insertRow();
            const [fact, boost, title, actionPrice, limit, profit, margin, roi] = columns.map(() => tr.insertCell());
            const check = node('span', '', 'ozon-action-state');
            fact.append(check);
            const row = { item, fact, check, boost, limit, actionPrice, metrics: [profit, margin, roi] };
            tr.dataset.actionId = item.action.id;
            title.textContent = item.action.title;
            if (item.issue) title.append(node('small', 'Не удалось проверить условия.'));
            if (item.status === 'participating') title.title = 'Товар участвует в Ozon. Цена акции в кабинете: ' + money(item.product?.action_price);
            limit.textContent = '—';
            boost.title = 'Бустинг при цене с акцией из калькулятора';
            row.metrics.forEach(cell => { cell.title = 'При максимальной цене входа'; });
            rows.set(item.action.id, row);
            return row;
        }

        function applyPrice(value) {
            const input = root.querySelector('.ozon-profit [data-ozon-price-input="seller_price"]');
            if (!input || input.disabled) return;
            input.value = value;
            input.dispatchEvent(new Event('input', { bubbles: true }));
            input.focus({ preventScroll: true });
        }

        function paint(row, calc, price) {
            row.boost.textContent = calc?.boost_percent == null ? '—' : format.format(Number(calc.boost_percent));
            const eligible = calc?.eligible;
            row.check.textContent = eligible ? '✓' : '';
            row.actionPrice.textContent = eligible ? money({ amount: price, currency: options.currency }) : '';
            const hint = eligible == null ? 'Для проверки нужны цена товара и условия акции' :
                eligible ? 'Цена с акцией подходит' : 'Цена с акцией не подходит';
            row.fact.title = row.actionPrice.title = hint;
            row.fact.setAttribute('aria-label', hint);
            if (calc) {
                if (Number(calc.limit?.amount) > 0 && calc.limit.currency === 'RUB') {
                    const tryPrice = button(money(calc.limit), () => applyPrice(calc.limit.amount));
                    const boostLimit = row.item.product.price_max_elastic;
                    tryPrice.title = 'Подставить максимум в поле «Цена с акцией»' +
                        (boostLimit ? '. Цена для максимального бустинга: ' + money(boostLimit) : '');
                    row.limit.replaceChildren(tryPrice);
                } else row.limit.textContent = '—';
            }
            row.limit.classList.toggle('has-room', eligible === true && Number(price) < Number(calc.limit.amount));
            const missing = (calc?.result?.missing || []).map(key => window.OzonEconomicsUI?.marginLabels?.[key] || key);
            ['margin', 'margin_percent', 'roi'].forEach((key, index) => {
                const cell = row.metrics[index];
                const value = calc?.result?.[key];
                cell.textContent = value == null ? '—' : format.format(Number(value));
                cell.classList.toggle('is-negative', value != null && Number(value) < 0);
                cell.classList.toggle('is-positive', value != null && Number(value) > 0);
                cell.title = missing.length ? 'Не хватает: ' + missing.join(', ') : 'При максимальной цене входа';
            });
        }

        function cancel() {
            clearTimeout(timer);
            controller?.abort();
            controller = null;
        }

        function refresh(context, force = false) {
            if (!rows.size) return;
            const key = context && JSON.stringify(context);
            if (!force && key === contextKey) return;
            contextKey = key;
            cancel();
            const items = [];
            for (const row of rows.values()) {
                if (row.item.product) items.push({ action_id: row.item.action.id, product: row.item.product });
                paint(row, null, null);
            }
            if (!context || !items.length) return;
            const signal = (controller = new AbortController()).signal;
            timer = setTimeout(async () => {
                try {
                    for (let index = 0; index < items.length; index += batchSize) {
                        const query = new URLSearchParams({ store: options.product.store_slug, article: options.product.article });
                        const response = await fetch('/api/unit-economics-1c/ozon/promotions/table?' + query, {
                            method: 'POST', signal,
                            headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-Requested-With': 'fetch' },
                            body: JSON.stringify({ ...context, items: items.slice(index, index + batchSize), currency: options.currency }),
                        });
                        if (response.status === 409) throw new Error('Работа с товаром приостановлена до появления остатка.');
                        if (!response.ok || response.redirected) throw new Error();
                        const values = await response.json();
                        if (signal.aborted) return;
                        values.forEach(value => paint(rows.get(value.action_id), value, context.prices.values.seller_price));
                    }
                } catch (error) {
                    if (signal.aborted) return;
                    status.append(node('span', (error.message || 'Не удалось рассчитать показатели.') + ' '), button('Пересчитать', () => {
                        status.replaceChildren();
                        refresh(options.context(), true);
                    }));
                }
            }, 150);
        }

        function loading() {
            participation.textContent = '';
            cancel();
            contextKey = undefined;
            table.hidden = true;
            status.textContent = 'Проверяем участие в Ozon…';
        }

        function show(result) {
            tbody.replaceChildren();
            rows.clear();
            status.replaceChildren();
            result.items.forEach(create);
            if (result.complete && result.items.length) {
                const members = result.items.filter(item => item.status === 'participating').length;
                participation.textContent = 'Фактически в Ozon: ' + members + ' из ' + result.items.length;
            }
            if (!result.complete) status.append(node('span', 'Часть акций не удалось проверить. '), button('Повторить', options.reload));
            else if (!result.items.length) status.textContent = 'Для этого товара акций нет.';
            table.hidden = !rows.size;
            refresh(options.context(), true);
        }

        function error(message) {
            rows.clear();
            status.replaceChildren(node('span', (message || 'Акции недоступны.') + ' '), button('Повторить', options.reload));
        }

        return { refresh, loading, show, error, dispose() {
            cancel();
            panel.remove();
        } };
    }

    return { mount };
})();
