window.OzonPriceSaveUI = (() => {
    'use strict';
    const sessions = new WeakMap();
    const running = new Set();
    const base = '/api/unit-economics-1c/ozon/prices';
    const pending = new Set(['checking', 'sending', 'verifying', 'uncertain']);
    const states = {
        prepared: 'Цена готова к отправке.', blocked: 'Отправка недоступна.',
        checking: 'Проверяем условия перед отправкой…', sending: 'Отправляем цену в Ozon…',
        verifying: 'Проверяем применение цены…', uncertain: 'Результат пока не подтверждён.',
        succeeded: 'Цена подтверждена Ozon.', rejected: 'Ozon отклонил изменение.',
        changed: 'Условия изменились. Рассчитайте цену заново.', expired: 'Срок подтверждения истёк.',
        unchanged: 'Такая предельная цена уже установлена.', failed: 'Цена не отправлена.',
    };
    const issues = {
        incomplete: 'Не удалось полностью проверить акции товара.',
        price_unavailable: 'Недостаточно данных для расчёта предельной цены. Попробуйте ввести её напрямую.',
        currency: 'Сохранение доступно для цен в рублях.',
        min_price: 'Новая цена ниже ограничения для акций. Измените ограничение в Ozon и повторите проверку.',
        old_price: 'Новая цена должна быть ниже зачёркнутой. Измените зачёркнутую цену в Ozon и повторите проверку.',
        quarantined: 'Товар находится в архиве или карантине.', frozen: 'Участие в акции заморожено: повышение цены недоступно.',
        rate_limit: 'Достигнут лимит изменений цены. Повторите позже: Ozon разрешает до 10 изменений товара в час.',
        access_denied: 'Нет ключа Seller API или ключ не разрешает операцию.',
        ozon_product_no_stock: 'Работа с товаром приостановлена до появления остатка.',
        unavailable: 'Не удалось получить данные Ozon.', expired: 'Подготовьте новое подтверждение.',
        changed: 'Текущая цена или условия отличаются от показанных при подтверждении.',
        rejected: 'Изменение не принято Ozon.', write_uncertain: 'Повторная отправка заблокирована. Проверяем фактическую цену.',
        verify_failed: 'Ozon пока не подтвердил новую цену. Можно проверить результат без повторной отправки.',
        interrupted: 'Операция прервалась до отправки. Подготовьте новое подтверждение.',
    };
    const labels = { base_price: 'Предельная цена без акций', seller_price: 'Цена с учётом акции', black_price: 'Цена с СПП', green_price: 'Цена с Кошельком' };
    const numbers = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 2 });
    const dates = new Intl.DateTimeFormat('ru-RU', { dateStyle: 'short', timeStyle: 'short', timeZone: 'Europe/Moscow' });
    function node(tag, text, className) {
        const item = document.createElement(tag);
        if (text !== undefined) item.textContent = text;
        if (className) item.className = className;
        return item;
    }
    function button(text, action, className = 'ue1c-calculator-reset') {
        const item = node('button', text, className);
        item.type = 'button'; item.onclick = action;
        return item;
    }
    function money(value, currency = 'RUB') {
        return value == null ? '—' : numbers.format(Number(value)) + (currency === 'RUB' ? ' ₽' : ' ' + currency);
    }
    function active(root, session) {
        return root.isConnected && sessions.get(root) === session;
    }
    function clear(root) {
        const session = sessions.get(root);
        if (!session) return;
        session.controller.abort();
        root.removeEventListener('ozon-prices-pending', session.changed);
        root.removeEventListener('ozon-prices-changed', session.changed);
        if (session.dialog?.open) session.dialog.close();
        session.dialog?.remove(); session.history.remove(); session.historyToggle.remove();
        sessions.delete(root);
    }
    function updateButton(root, session) {
        const save = root.querySelector('#ue1c-save-price');
        if (!save) return;
        const snapshot = window.OzonPricesUI.snapshot(root);
        const amount = Number(snapshot?.values.base_price);
        save.disabled = !session.canEdit || running.has(session.product.id) ||
            snapshot?.productId !== session.product.id || !Number.isFinite(amount) || Math.round(amount) <= 0;
        save.setAttribute('aria-busy', String(running.has(session.product.id)));
        const command = root.querySelector('.ozon-action-menu button');
        if (command) command.disabled = save.disabled;
    }
    function render(root, product, options) {
        let session = sessions.get(root);
        if (session?.product.id !== product.id) {
            clear(root);
            session = { product, ...options, controller: new AbortController(), operations: new Map() };
            sessions.set(root, session);
            session.changed = () => updateButton(root, session);
            root.addEventListener('ozon-prices-pending', session.changed);
            root.addEventListener('ozon-prices-changed', session.changed);
            const controls = document.querySelector('#ozon-price-history-template').content.cloneNode(true);
            const toggle = controls.querySelector('button');
            const history = controls.querySelector('section');
            session.historyToggle = toggle;
            session.history = history;
            session.historyContent = history.querySelector('.ozon-price-save-history-content');
            toggle.onclick = () => {
                history.hidden = !history.hidden;
                toggle.setAttribute('aria-expanded', String(!history.hidden));
            };
            history.onkeydown = event => {
                if (event.key !== 'Escape') return;
                event.stopPropagation();
                toggle.click();
                toggle.focus();
            };
            root.querySelector('#ue1c-save-price').after(controls);
            loadHistory(root, session);
        } else Object.assign(session, { product, ...options });
        updateButton(root, session);
    }
    async function request(url, payload, signal) {
        let response, result;
        try {
            response = await fetch(url, {
                method: payload === undefined ? 'GET' : 'POST', signal,
                headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
                body: payload === undefined ? undefined : JSON.stringify(payload),
            });
            result = await response.json();
        } catch (error) {
            if (error.name === 'AbortError') throw error;
            throw new Error('Ответ сервера не получен. Обновите журнал и проверьте результат операции.');
        }
        if (!response.ok || response.redirected) throw new Error(
            issues[result?.detail] || (response.status === 409 ? 'Для товара уже выполняется изменение цены. Проверьте журнал изменений.' :
            response.status === 403 ? 'Нет доступа к кабинету.' : response.status === 422 ? 'Проверьте положительную цену с точностью до копейки.' :
            'Не удалось выполнить запрос. Обновите журнал операции.'));
        return result;
    }
    function path(operation, suffix) {
        return base + '/' + encodeURIComponent(operation.id) + '/' + suffix + '?store=' + encodeURIComponent(operation.store);
    }
    function remember(root, session, operation) {
        if (!active(root, session)) return;
        const previous = session.operations.get(operation.id);
        if (previous && Date.parse(previous.updated_at) > Date.parse(operation.updated_at)) return;
        session.operations.set(operation.id, operation);
        historyRows(root, session);
        const box = session.dialog;
        if (box?.open && box.dataset.historyId === operation.id) historyDetails(box, operation);
    }
    function historyRows(root, session) {
        session.historyContent.replaceChildren(button('Обновить журнал', () => loadHistory(root, session)));
        const operations = [...session.operations.values()].sort((a, b) =>
            Number(pending.has(b.state)) - Number(pending.has(a.state)) || b.created_at.localeCompare(a.created_at)).slice(0, 10);
        if (!operations.length) session.historyContent.append(node('p', 'Операций пока нет.', 'ozon-promotions-note'));
        operations.forEach(operation => {
            const row = node('div', undefined, 'ozon-price-save-history-row');
            const information = node('div', undefined, 'ozon-price-save-history-info');
            information.append(node('span', dates.format(new Date(operation.sent_at || operation.created_at)) + ' · ' +
                (operation.user_name || 'Автор не указан'), 'ozon-price-save-history-meta'),
                node('strong', submission(operation), operation.sent_at ? '' : 'ozon-price-save-history-unsent'));
            row.append(information,
                button(states[operation.state] || operation.state, () => show(root, session, operation)));
            session.historyContent.append(row);
        });
    }
    function submission(operation) {
        const amount = operation.plan?.price;
        const currency = operation.plan?.currency;
        if (!operation.sent_at) return amount == null ? 'Не отправлено' : 'Не отправлено · Цена к отправке: ' + money(amount, currency);
        return (operation.state === 'succeeded' ? 'Отправлено в Ozon: ' : 'Попытка отправки в Ozon: ') + money(amount, currency);
    }
    async function loadHistory(root, session) {
        try {
            const query = new URLSearchParams({ store: session.product.store_slug, article: session.product.article });
            const result = await request(base + '?' + query, undefined, session.controller.signal);
            if (!active(root, session)) return;
            result.items.forEach(item => remember(root, session, item));
            historyRows(root, session);
            const current = [...session.operations.values()].find(item => pending.has(item.state));
            if (current) submit(root, session, current.plan?.price, () => current, false);
        } catch (error) {
            if (!active(root, session) || error.name === 'AbortError') return;
            session.historyContent.replaceChildren(node('p', error.message), button('Обновить журнал', () => loadHistory(root, session)));
        }
    }
    function dialog(root, session) {
        if (session.dialog?.open) session.dialog.close();
        session.dialog?.remove();
        const box = node('dialog', undefined, 'ue1c-modal ozon-price-save-dialog');
        box.setAttribute('aria-labelledby', 'ozon-price-save-title');
        box.addEventListener('keydown', event => { if (event.key === 'Escape') event.stopPropagation(); });
        root.append(box); session.dialog = box;
        return box;
    }
    function shell(session, box, titleText) {
        const header = node('header', undefined, 'ue1c-modal-head');
        const heading = node('div');
        const title = node('h2', titleText);
        title.id = 'ozon-price-save-title';
        const product = node('p');
        const article = button(session.product.article, async () => {
            try {
                await window.CheckStockUI.copyText(session.product.article, box);
                article.title = 'Скопировано';
            } catch {
                article.title = 'Не удалось скопировать артикул';
            }
        }, 'ozon-price-copy');
        article.title = 'Скопировать артикул';
        article.setAttribute('aria-label', 'Скопировать артикул ' + session.product.article);
        product.append((session.product.store_name || session.product.store_slug) + ' · Арт. ', article,
            ' · ' + (session.product.name || ''));
        heading.append(title, product);
        header.append(heading);
        const body = node('div', undefined, 'ue1c-price-confirm-body');
        const actions = node('footer', undefined, 'ue1c-modal-foot');
        box.replaceChildren(header, body, actions);
        return { body, actions };
    }

    function comparison(body, previous, next, currency) {
        const grid = node('div', undefined, 'ue1c-price-confirm-grid');
        grid.setAttribute('role', 'group');
        grid.setAttribute('aria-label', 'Было → Стало');
        for (const [field, label] of Object.entries(labels)) {
            const before = previous?.[field];
            const amount = before?.state === 'conflict' ? null : before?.amount;
            const changed = amount != null && next[field] != null && Number(amount) !== Number(next[field]);
            grid.append(node('span', label), node('span', money(amount, currency), changed ? 'is-old' : ''),
                node('span', '→ ' + money(next[field], currency), 'is-new'));
        }
        body.replaceChildren(grid);
    }

    function comparePlan(body, plan) {
        comparison(body, { ...plan.previous_prices, base_price: { amount: plan.previous_price } },
            { ...plan.prediction, base_price: plan.price }, plan.currency);
    }

    function outcome(operation) {
        if (operation.issue === 'min_price') {
            const minimum = operation.observed?.prices?.price?.min_price ?? operation.plan?.min_price;
            if (minimum != null) return 'Цена не отправлена. Минимум Ozon — ' + money(minimum, operation.plan?.currency) + '.';
        }
        const reason = operation.errors?.map(error => error.message || error.code).filter(Boolean).join(' · ');
        if (reason) return (states[operation.state] || '') + ' ' + reason;
        return issues[operation.issue] || states[operation.state] || operation.state;
    }

    function notify(root, product, amount, message, state) {
        const bar = node('div', undefined, 'ozon-price-notice');
        bar.dataset.state = state;
        const text = node('span', (product.store_name || product.store_slug) + ' · Арт. ' + product.article +
            (amount == null ? '' : ' · ' + money(amount)) + ' — ' + message);
        text.setAttribute('role', 'status');
        const dismiss = () => {
            window.clearTimeout(timer);
            bar.remove();
        };
        const close = button('×', dismiss, 'ozon-price-notice-close');
        close.setAttribute('aria-label', 'Скрыть уведомление о цене');
        bar.append(text, close);
        root.querySelector('.ue1c-table-card').append(bar);
        const timer = window.setTimeout(dismiss, 10000);
    }

    async function watch(operation, saveHistory) {
        let uncertainChecks = 0, failures = 0, delay = 3000;
        while (pending.has(operation.state) && uncertainChecks < 12) {
            await new Promise(resolve => window.setTimeout(resolve, delay));
            try {
                operation = await request(path(operation, 'check'), {});
                saveHistory(operation);
                failures = 0;
                uncertainChecks = operation.state === 'uncertain' ? uncertainChecks + 1 : 0;
            } catch (error) {
                if (++failures >= 3) throw error;
            }
            delay = Math.min(delay + 1000, 10000);
        }
        return operation;
    }

    async function submit(root, session, amount, prepare, confirm, previousPrice) {
        const product = session.product;
        if (running.has(product.id)) return;
        running.add(product.id);
        const saveHistory = operation => {
            const visible = sessions.get(root);
            if (visible?.product.id === product.id) remember(root, visible, operation);
        };
        if (active(root, session)) updateButton(root, session);
        try {
            let operation = await prepare();
            saveHistory(operation);
            if (confirm && operation.state === 'prepared') {
                if (operation.store !== product.store_slug || operation.article !== product.article ||
                    operation.plan?.currency !== 'RUB' || Number(operation.plan.price) !== Number(amount) ||
                    (previousPrice != null && Number(operation.plan.previous_price) !== Number(previousPrice))) {
                    throw new Error('Данные о цене изменились. Откройте подтверждение заново.');
                }
                try {
                    operation = await request(path(operation, 'confirm'), { confirmed: true });
                } catch (error) {
                    const observed = await request(path(operation, 'check'), {});
                    if (observed.state === 'prepared') throw error;
                    operation = observed;
                }
                saveHistory(operation);
            }
            operation = await watch(operation, saveHistory);
            notify(root, product, operation.plan?.price ?? amount, outcome(operation), operation.state);
            if (operation.state === 'succeeded') {
                const visible = sessions.get(root);
                (visible?.product.id === product.id ? visible : session).completed(operation);
            }
        } catch (error) {
            notify(root, product, amount, error.message, 'failed');
        } finally {
            running.delete(product.id);
            const visible = sessions.get(root);
            if (visible?.product.id === product.id) updateButton(root, visible);
        }
    }

    function confirmButtons(actions, box, send) {
        actions.append(button('Отмена', () => box.close(), 'ue1c-modal-tool'),
            button('Подтвердить и отправить', function () {
                this.disabled = true;
                box.close();
                send();
            }, 'ue1c-primary-button'));
    }

    function preview(root) {
        const session = sessions.get(root);
        const snapshot = window.OzonPricesUI.snapshot(root);
        if (!session?.canEdit || running.has(session.product.id) || !snapshot || snapshot.productId !== session.product.id) return;
        const price = Math.round(Number(snapshot.values.base_price));
        if (!Number.isFinite(price) || price <= 0) return;
        const box = dialog(root, session);
        const { body, actions } = shell(session, box, 'Подтвердите изменение цены');
        const product = session.product;
        let previous = product.price?.base_price?.amount;
        comparison(body, product.price, { ...snapshot.values, base_price: price }, product.price?.base_price?.currency);
        const controller = new AbortController();
        let confirmed = false;
        box.addEventListener('close', () => { if (!confirmed) controller.abort(); }, { once: true });
        const preparation = request(base + '/preview', {
            store: product.store_slug, article: product.article, target_field: 'base_price', target_price: price,
        }, controller.signal).then(operation => {
            if (active(root, session) && box.open && session.dialog === box && operation.plan) {
                comparePlan(body, operation.plan);
                previous = operation.plan.previous_price;
            }
            return { operation };
        }, error => ({ error }));
        confirmButtons(actions, box, () => {
            confirmed = true;
            submit(root, session, price, async () => {
                const result = await preparation;
                if (result.error) throw result.error;
                return result.operation;
            }, true, previous);
        });
        box.showModal();
    }

    function show(root, session, operation) {
        const box = dialog(root, session);
        const ready = operation.state === 'prepared' && Date.parse(operation.expires_at) > Date.now() &&
            session.canEdit && !running.has(session.product.id);
        const { body, actions } = shell(session, box, ready ? 'Подтвердите изменение цены' : 'Журнал изменения цен');
        if (ready && operation.plan) {
            comparePlan(body, operation.plan);
            confirmButtons(actions, box, () => submit(root, session, operation.plan.price, () => operation, true, operation.plan.previous_price));
        } else {
            box.dataset.historyId = operation.id;
            historyDetails(box, operation);
            actions.append(button('Закрыть', () => box.close(), 'ue1c-modal-tool'));
            if (pending.has(operation.state)) submit(root, session, operation.plan?.price, () => operation, false);
        }
        box.showModal();
    }

    function historyDetails(box, operation) {
        const body = box.querySelector('.ue1c-price-confirm-body');
        const plan = operation.plan;
        body.replaceChildren();
        if (plan) comparePlan(body, plan);
        const expired = operation.state === 'prepared' && Date.parse(operation.expires_at) <= Date.now();
        body.append(node('p', expired ? states.expired : outcome(operation), 'ozon-price-save-status'),
            node('p', (operation.user_name || 'Автор не указан') + ' · ' +
                dates.format(new Date(operation.sent_at || operation.created_at)) + ' МСК · ' + submission(operation)));
        if (plan) {
            const details = node('details');
            details.append(node('summary', 'Ограничения и акции'),
                node('p', 'Минимальная цена: ' + money(plan.min_price, plan.currency) +
                    ' · Зачёркнутая цена: ' + money(plan.old_price, plan.currency)));
            for (const item of plan.impacts || []) {
                const effect = item.expected_participation == null ? 'условие цены неизвестно' :
                    item.expected_participation ? 'цена подходит' : 'цена выше предела';
                details.append(node('p', item.title + ' · ' + effect));
            }
            body.append(details);
        }
    }
    return { render, clear, preview };
})();
