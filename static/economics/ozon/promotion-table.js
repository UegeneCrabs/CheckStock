window.OzonPromotionTable = (() => {
    'use strict';
    const columns = [
        ['В акции', 44], ['Бустинг, %', 60], ['Название', 130], ['Цена акции', 70],
        ['Макс. цена', 67], ['Прибыль, ₽', 67], ['Маржа, %', 56], ['ROI, %', 42],
    ];
    const widths = columns.map(column => column[1]);
    const defaultWidth = widths.reduce((sum, width) => sum + width, 0);
    const priceDescriptions = {
        equal: 'Цена равна максимуму входа',
        below: 'Цена ниже максимума входа',
        above: 'Цена выше максимума входа',
    };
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
        table.style.setProperty('--ozon-action-unit', 'max(.9px, calc(100cqi / ' + defaultWidth + '))');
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
                widths[index] = Math.max(32, Math.min(420, value));
                col.style.width = 'calc(var(--ozon-action-unit) * ' + widths[index] + ')';
                table.style.width = 'calc(var(--ozon-action-unit) * ' + widths.reduce((a, b) => a + b, 0) + ')';
                handle.setAttribute('aria-valuenow', widths[index]);
            };
            resize(widths[index]);
            handle.onpointerdown = event => {
                event.preventDefault();
                handle.setPointerCapture(event.pointerId);
                const start = event.clientX, width = widths[index];
                const unitsPerPixel = width / th.getBoundingClientRect().width;
                handle.onpointermove = move => resize(width + (move.clientX - start) * unitsPerPixel);
                handle.onlostpointercapture = () => { handle.onpointermove = null; };
            };
            handle.onkeydown = event => {
                if (!['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
                event.preventDefault();
                const unitsPerPixel = widths[index] / th.getBoundingClientRect().width;
                resize(widths[index] + (event.key === 'ArrowLeft' ? -10 : 10) * unitsPerPixel);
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
        const menu = panel.querySelector('.ozon-action-menu');
        const sendPrice = menu.querySelector('button');
        let anchor;

        function selectRow(tr, event) {
            const toggle = event.ctrlKey || event.metaKey;
            if (!toggle) {
                for (const row of tbody.rows) row.classList.remove('is-selected');
            }
            if (event.shiftKey && anchor?.isConnected) {
                const start = Math.min(anchor.sectionRowIndex, tr.sectionRowIndex);
                const end = Math.max(anchor.sectionRowIndex, tr.sectionRowIndex);
                for (let i = start; i <= end; i++) tbody.rows[i].classList.add('is-selected');
            } else {
                tr.classList.toggle('is-selected', !toggle || !tr.classList.contains('is-selected'));
                anchor = tr;
            }
        }

        function openMenu(event, tr, x, y) {
            event.preventDefault();
            if (!tr.classList.contains('is-selected')) selectRow(tr, event);
            sendPrice.disabled = root.querySelector('#ue1c-save-price')?.disabled !== false;
            menu.showPopover();
            menu.style.left = Math.max(0, Math.min(x, document.documentElement.clientWidth - menu.offsetWidth)) + 'px';
            menu.style.top = Math.max(0, Math.min(y, document.documentElement.clientHeight - menu.offsetHeight)) + 'px';
            sendPrice.focus({ preventScroll: true });
        }

        tbody.onclick = event => {
            const tr = event.target.closest('tr');
            if (tr && !event.target.closest('button,input')) selectRow(tr, event);
        };
        tbody.oncontextmenu = event => {
            const tr = event.target.closest('tr');
            if (tr) openMenu(event, tr, event.clientX, event.clientY);
        };
        tbody.onkeydown = event => {
            const tr = event.target.closest('tr');
            if (!tr) return;
            if (event.key === 'ContextMenu' || (event.shiftKey && event.key === 'F10')) {
                const rect = tr.getBoundingClientRect();
                openMenu(event, tr, rect.left + 12, rect.bottom);
            } else if (event.target === tr && event.key === ' ') {
                event.preventDefault();
                selectRow(tr, event);
            }
        };
        sendPrice.onclick = () => {
            menu.hidePopover();
            root.querySelector('#ue1c-save-price')?.click();
        };
        const status = panel.querySelector('[data-table-status]');
        const calculationError = node('span');
        const participation = panel.querySelector('[data-participation]');
        const rows = new Map();
        const drafts = new Map();
        const pending = new Set();
        let limitsReady = false;
        let timer, controller, contextKey;
        let sellerPriceHint;

        function setSellerPrice(price) {
            const hint = money(price?.state === 'conflict' ? null : price);
            if (hint === sellerPriceHint) return;
            sellerPriceHint = hint;
            for (const row of rows.values()) row.input.placeholder = hint;
        }
        setSellerPrice(options.product.price?.seller_price);

        function create(item) {
            const tr = tbody.insertRow();
            tr.tabIndex = 0;
            const [fact, boost, title, actionPrice, limit, profit, margin, roi] = columns.map(() => tr.insertCell());
            const member = item.status === 'participating';
            const membership = member ? 'Товар участвует в Ozon' :
                item.status === 'candidate' ? 'Товар доступен для участия' : 'Участие неизвестно';
            fact.title = membership;
            fact.setAttribute('aria-label', membership);
            if (member) fact.append(node('span', '✓', 'ozon-action-state'));
            const input = node('input', undefined, 'ozon-action-price');
            input.type = 'number';
            input.inputMode = 'decimal';
            input.min = input.step = '0.01';
            input.max = '1000000000000';
            input.setAttribute('aria-label', 'Цена акции «' + item.action.title + '», ' + options.currency);
            input.value = drafts.get(item.action.id)?.price || '';
            input.placeholder = sellerPriceHint;
            input.title = 'Подсказка показывает текущую цену с учётом акции в Ozon. Введите свою цену для проверки условий и бустинга. Прибыль, маржа и ROI рассчитаны по максимальной цене входа.';
            actionPrice.append(input);
            const row = { item, boost, limit, input, maximum: undefined, resultAtLimit: undefined, metrics: [profit, margin, roi] };
            input.oninput = () => {
                if (input.value) drafts.set(item.action.id, { price: input.value, fromMaximum: false });
                else drafts.delete(item.action.id);
                schedule(options.context(), [row]);
            };
            tr.dataset.actionId = item.action.id;
            title.textContent = title.title = item.action.title;
            if (item.issue) title.append(node('small', 'Не удалось проверить условия.'));
            if (member) title.title += '\nЦена акции в Ozon: ' + money(item.product?.action_price);
            limit.textContent = '—';
            rows.set(item.action.id, row);
            return row;
        }

        function applyPrice(value) {
            const input = root.querySelector('.ozon-profit [data-ozon-price-input="seller_price"]');
            if (!input || input.disabled) return;
            for (const row of rows.values()) {
                const id = row.item.action.id;
                if (row.maximum != null && Number(value) <= row.maximum) {
                    row.input.value = value;
                    drafts.set(id, { price: row.input.value, fromMaximum: true });
                } else if (drafts.get(id)?.fromMaximum) {
                    row.input.value = '';
                    drafts.delete(id);
                }
            }
            input.value = value;
            input.dispatchEvent(new Event('input', { bubbles: true }));
            refresh(options.context(), true);
            input.focus({ preventScroll: true });
        }

        function paintLimit(row, calc, price) {
            delete row.limit.dataset.priceState;
            row.limit.removeAttribute('title');
            if (!calc) {
                row.limit.firstElementChild?.removeAttribute('aria-description');
                return;
            }
            row.maximum = Number(calc.limit?.amount) > 0 && calc.limit.currency === 'RUB' ? Number(calc.limit.amount) : null;
            if (row.maximum === null) {
                row.limit.textContent = '—';
                return;
            }
            if (row.input.validity.valid && Number(price) > 0 && calc.eligible != null) {
                let state = 'above';
                if (calc.eligible) state = Number(price) === row.maximum ? 'equal' : 'below';
                row.limit.dataset.priceState = state;
                row.limit.title = priceDescriptions[state];
            }
            const tryPrice = button(money(calc.limit), () => applyPrice(calc.limit.amount));
            tryPrice.disabled = !limitsReady;
            const boostLimit = row.item.product.price_max_elastic;
            tryPrice.title = 'Подставить максимум в калькулятор и во все подходящие акции' +
                (boostLimit ? '. Цена для максимального бустинга: ' + money(boostLimit) : '');
            if (row.limit.title) tryPrice.setAttribute('aria-description', row.limit.title);
            row.limit.replaceChildren(tryPrice);
        }

        function paint(row, calc, price) {
            paintLimit(row, calc, price);
            const hasPrice = row.input.value !== '';
            if (!row.input.validity.valid) calc = null;
            row.boost.textContent = calc?.boost_percent == null ? '—' : format.format(Number(calc.boost_percent));
            row.boost.title = hasPrice ? 'Бустинг при цене акции' : 'Бустинг при цене с акцией из калькулятора';
            const missing = (row.resultAtLimit?.missing || []).map(key => window.OzonEconomicsUI?.marginLabels?.[key] || key);
            ['margin', 'margin_percent', 'roi'].forEach((key, index) => {
                const cell = row.metrics[index];
                const value = row.resultAtLimit?.[key];
                cell.textContent = value == null ? '—' : format.format(Number(value));
                cell.classList.toggle('is-negative', value != null && Number(value) < 0);
                cell.classList.toggle('is-positive', value != null && Number(value) > 0);
                cell.title = 'При максимальной цене входа' + (missing.length ? '. Не хватает: ' + missing.join(', ') : '');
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
            for (const row of rows.values()) row.resultAtLimit = undefined;
            schedule(context, rows.values());
        }

        function resetPrices() {
            drafts.clear();
            for (const row of rows.values()) row.input.value = '';
            refresh(options.context(), true);
        }

        function schedule(context, changedRows) {
            cancel();
            calculationError.remove();
            for (const row of changedRows) {
                if (row.item.product) pending.add(row);
                paint(row, null, null);
            }
            if (!context || !pending.size) return;
            const items = Array.from(pending, row => ({
                action_id: row.item.action.id, product: row.item.product,
                price: row.input.validity.valid ? row.input.value || null : null,
            }));
            const signal = (controller = new AbortController()).signal;
            timer = setTimeout(async () => {
                try {
                    for (let index = 0; index < items.length; index += batchSize) {
                        const batch = items.slice(index, index + batchSize);
                        const includeResults = batch.some(item => rows.get(item.action_id).resultAtLimit === undefined);
                        const query = new URLSearchParams({ store: options.product.store_slug, article: options.product.article });
                        const response = await fetch('/api/unit-economics-1c/ozon/promotions/table?' + query, {
                            method: 'POST', signal,
                            headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-Requested-With': 'fetch' },
                            body: JSON.stringify({ ...context, items: batch, currency: options.currency, include_results: includeResults }),
                        });
                        if (response.status === 409) throw new Error('Работа с товаром приостановлена до появления остатка.');
                        if (!response.ok || response.redirected) throw new Error();
                        const values = await response.json();
                        if (signal.aborted) return;
                        for (const value of values) {
                            const row = rows.get(value.action_id);
                            if (includeResults) row.resultAtLimit = value.result;
                            paint(row, value, row.input.value || context.prices.values.seller_price);
                            pending.delete(row);
                        }
                        if (!limitsReady && [...rows.values()].every(row => !row.item.product || row.maximum !== undefined)) {
                            limitsReady = true;
                            for (const row of rows.values()) {
                                if (row.maximum != null) row.limit.firstElementChild.disabled = false;
                            }
                        }
                    }
                } catch (error) {
                    if (signal.aborted) return;
                    calculationError.replaceChildren((error.message || 'Не удалось рассчитать показатели.') + ' ',
                        button('Пересчитать', () => refresh(options.context(), true)));
                    status.append(calculationError);
                }
            }, 150);
        }

        function loading() {
            menu.hidePopover();
            anchor = null;
            participation.textContent = '';
            cancel();
            pending.clear();
            contextKey = undefined;
            table.hidden = true;
            status.textContent = 'Проверяем участие в Ozon…';
        }

        function show(result) {
            cancel();
            pending.clear();
            limitsReady = false;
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

        return { refresh, resetPrices, setSellerPrice, loading, show, error, dispose() {
            cancel();
            panel.remove();
        } };
    }

    return { mount };
})();
