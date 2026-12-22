window.OzonPriceSaveUI = (() => {
    'use strict';
    const sessions = new WeakMap();
    const busyMessage = 'Для товара уже выполняется изменение цены. Проверьте журнал изменений.';
    const base = '/api/unit-economics-1c/ozon/prices';
    const maxChecks = 12, maxFailures = 3, maxCheckWait = 10000;
    const legacyDeadlineMs = 15 * 60 * 1000;
    const pending = new Set(['checking', 'sending', 'verifying', 'uncertain']);
    const states = {
        prepared: 'Цена готова к отправке.', blocked: 'Отправка недоступна.',
        checking: 'Проверяем условия перед отправкой…', sending: 'Отправляем цену в Ozon…',
        verifying: 'Проверяем применение цены…', uncertain: 'Результат пока не подтверждён.',
        succeeded: 'Цена подтверждена Ozon.', rejected: 'Ozon отклонил изменение.',
        changed: 'Условия изменились. Рассчитайте цену заново.', expired: 'Срок подтверждения истёк.',
        unchanged: 'Такая предельная цена уже установлена.', failed: 'Цена не отправлена.',
        closed_unconfirmed: 'Результат не подтверждён. Блокировка снята. Сверьте цену в Ozon перед новой отправкой.',
        partial: 'Минимум изменён. Изменение цены не завершено.',
    };
    const issues = {
        ozon_price_change_in_progress: busyMessage, settings_conflict: busyMessage,
        incomplete: 'Не удалось полностью проверить акции товара.',
        price_unavailable: 'Недостаточно данных для расчёта предельной цены. Попробуйте ввести её напрямую.',
        currency: 'Сохранение доступно для цен в рублях.',
        min_price: 'Раскройте «Цена с акц.» и укажите минимум не выше цены с акцией.',
        minimum_first: 'Новый минимум выше действующей цены без акций. Сначала повысьте цену отдельной операцией.',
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
        stopWatching(session);
        session.controller.abort();
        session.limitsRequest?.abort();
        root.removeEventListener('ozon-prices-pending', session.changed);
        root.removeEventListener('ozon-prices-changed', session.changed);
        root.removeEventListener('ozon-price-reset', session.reset);
        if (session.dialog?.open) session.dialog.close();
        session.dialog?.remove(); session.history.remove(); session.historyToggle.remove();
        sessions.delete(root);
    }
    function updateButton(root, session) {
        const save = root.querySelector('#ue1c-save-price');
        if (!save) return;
        const snapshot = window.OzonPricesUI.snapshot(root);
        const amount = Number(snapshot?.values.base_price ?? (session.minimumEdited ? session.limits?.price : null));
        const busy = Boolean(session.confirming || session.sending);
        save.disabled = !session.canEdit || busy ||
            snapshot?.productId !== session.product.id || !Number.isFinite(amount) || Math.round(amount) <= 0 ||
            (session.minimumEdited && !validMinimum(session));
        save.setAttribute('aria-busy', String(busy));
        const command = root.querySelector('.ozon-action-menu button');
        if (command) command.disabled = save.disabled;
    }
    function validMinimum(session) {
        const input = session.panel.querySelector('[data-minimum-input]');
        return !input.disabled && input.checkValidity() && input.valueAsNumber > 0;
    }
    function displayLimits(root, session) {
        const panel = session.panel;
        const data = session.limits;
        const known = data?.min_price != null && data?.price != null && Boolean(data.currency);
        panel.querySelector('[data-live-price]').textContent = money(data?.price, data?.currency);
        panel.querySelector('[data-live-minimum]').textContent = data?.min_price != null && Number(data.min_price) === 0 ?
            'Не задан' : money(data?.min_price, data?.currency);
        const input = panel.querySelector('[data-minimum-input]');
        input.disabled = !known || !session.canEdit || data.currency !== 'RUB';
        if (!session.minimumEdited) input.value = known && Number(data.min_price) > 0 ? data.min_price : '';
        panel.querySelector('[data-limits-status]').textContent = session.limitsRequest ? 'Загрузка…' :
            session.limitsError || (data && !known ? 'Ozon вернул неполные данные.' : '');
        panel.querySelector('[data-reload-limits]').hidden = Boolean(session.limitsRequest) || !(session.limitsError || (data && !known));
        updateButton(root, session);
    }
    async function loadLimits(root, session) {
        if (session.limitsRequest) return;
        const controller = new AbortController();
        session.limitsRequest = controller;
        session.limitsError = '';
        session.limits = null;
        displayLimits(root, session);
        try {
            const query = new URLSearchParams({ store: session.product.store_slug, article: session.product.article });
            const result = await request(base + '/limits?' + query, undefined, controller.signal);
            if (session.limitsRequest === controller) session.limits = result;
        } catch (error) {
            if (session.limitsRequest === controller) session.limitsError = error.message;
        } finally {
            if (session.limitsRequest === controller) {
                session.limitsRequest = null;
                if (active(root, session)) displayLimits(root, session);
            }
        }
    }
    function bindLimits(root, session) {
        session.panel = root.querySelector('#ozon-price-limits');
        const toggle = root.querySelector('.ozon-limits-toggle');
        const panel = session.panel;
        const input = panel.querySelector('[data-minimum-input]');
        toggle.setAttribute('aria-expanded', 'false');
        panel.hidden = true;
        toggle.onclick = () => {
            panel.hidden = !panel.hidden;
            toggle.setAttribute('aria-expanded', String(!panel.hidden));
            if (!panel.hidden && !session.minimumEdited) loadLimits(root, session);
        };
        input.oninput = () => {
            session.minimumEdited = input.validity.badInput || input.value === '' ||
                input.valueAsNumber !== Number(session.limits?.min_price);
            if (input.value === '' && !input.validity.badInput && Number(session.limits?.min_price) === 0) session.minimumEdited = false;
            updateButton(root, session);
        };
        panel.querySelector('[data-reload-limits]').onclick = () => loadLimits(root, session);
        session.reset = () => {
            session.limitsRequest?.abort();
            session.limitsRequest = null;
            session.minimumEdited = false;
            session.limits = null;
            session.limitsError = '';
            displayLimits(root, session);
            if (!panel.hidden) loadLimits(root, session);
        };
        root.addEventListener('ozon-price-reset', session.reset);
        displayLimits(root, session);
    }
    function render(root, product, options) {
        let session = sessions.get(root);
        if (session?.product.id !== product.id || session.product.store_slug !== product.store_slug ||
            session.product.article !== product.article) {
            clear(root);
            session = { product, ...options, controller: new AbortController(), operations: new Map(), revision: 0 };
            sessions.set(root, session);
            bindLimits(root, session);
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
                if (!history.hidden) loadHistory(root, session);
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
                keepalive: url.includes('/confirm?'),
                headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
                body: payload === undefined ? undefined : JSON.stringify(payload),
            });
            result = await response.json();
        } catch (error) {
            if (error.name === 'AbortError') throw error;
            throw new Error('Ответ сервера не получен. Обновите журнал и проверьте результат операции.');
        }
        if (!response.ok || response.redirected) {
            const message = issues[result?.detail] || (response.status === 403 ? 'Нет доступа к кабинету.' :
                response.status === 422 ? 'Проверьте положительную цену с точностью до копейки.' :
                'Не удалось выполнить запрос. Обновите журнал операции.');
            throw Object.assign(new Error(message), { status: response.status });
        }
        return result;
    }
    function path(operation, suffix) {
        return base + '/' + encodeURIComponent(operation.id) + '/' + suffix + '?store=' + encodeURIComponent(operation.store);
    }
    function remember(root, session, operation) {
        if (!active(root, session)) return;
        const previous = session.operations.get(operation.id);
        if (previous && Date.parse(previous.updated_at) > Date.parse(operation.updated_at)) return;
        session.revision++;
        session.operations.set(operation.id, operation);
        historyRows(root, session);
        const box = session.dialog;
        if (box?.open && box.dataset.historyId === operation.id) historyDetails(box, operation);
    }
    function historyRows(root, session) {
        session.historyContent.replaceChildren(button('Обновить журнал', () => loadHistory(root, session)));
        if (session.inProgress) session.historyContent.append(node('p', busyMessage, 'ozon-promotions-note'));
        const priority = item => Number(session.inProgress !== false && pending.has(item.state));
        const operations = [...session.operations.values()].sort((a, b) =>
            priority(b) - priority(a) || b.created_at.localeCompare(a.created_at)).slice(0, 10);
        if (!operations.length) session.historyContent.append(node('p', 'Операций пока нет.', 'ozon-promotions-note'));
        operations.forEach(operation => {
            const row = node('div', undefined, 'ozon-price-save-history-row');
            const information = node('div', undefined, 'ozon-price-save-history-info');
            information.append(node('span', dates.format(new Date(operation.sent_at || operation.price_sent_at || operation.created_at)) + ' · ' +
                (operation.user_name || 'Автор не указан'), 'ozon-price-save-history-meta'),
                node('strong', submission(operation), operation.sent_at || operation.price_sent_at ? '' : 'ozon-price-save-history-unsent'));
            row.append(information,
                button(operation.minimum_verified_at && operation.state === 'succeeded' && !operation.price_sent_at ?
                    outcome(operation) : states[operation.state] || operation.state, () => show(root, session, operation)));
            session.historyContent.append(row);
        });
    }
    function submission(operation) {
        const amount = operation.plan?.price;
        const currency = operation.plan?.currency;
        if (operation.plan?.previous_min_price != null && Number(operation.plan.min_price) !== Number(operation.plan.previous_min_price) && operation.sent_at && !operation.price_sent_at) {
            return (operation.minimum_verified_at ? 'Минимум подтверждён: ' : 'Отправлен минимум: ') + money(operation.plan.min_price, currency);
        }
        if (operation.minimum_verified_at && operation.price_sent_at) {
            return 'Минимум подтверждён: ' + money(operation.plan?.min_price, currency) +
                ' · ' + (operation.state === 'succeeded' ? 'Цена подтверждена: ' : 'Попытка отправки цены: ') + money(amount, currency);
        }
        if (!operation.sent_at && !operation.price_sent_at) return amount == null ? 'Не отправлено' : 'Не отправлено · Цена к отправке: ' + money(amount, currency);
        return (operation.state === 'succeeded' ? 'Отправлено в Ozon: ' : 'Попытка отправки в Ozon: ') + money(amount, currency);
    }
    async function loadHistory(root, session) {
        const revision = ++session.revision;
        try {
            const query = new URLSearchParams({ store: session.product.store_slug, article: session.product.article });
            const result = await request(base + '?' + query, undefined, session.controller.signal);
            if (!active(root, session) || revision !== session.revision) return;
            session.inProgress = result.price_change_in_progress;
            session.operations = new Map(result.items.map(item => [item.id, item]));
            historyRows(root, session);
            const open = session.operations.get(session.dialog?.dataset.historyId);
            if (open && session.dialog.open) historyDetails(session.dialog, open);
            const current = result.items.find(item => pending.has(item.state));
            if (current && session.inProgress !== false) watch(root, session, current);
            else stopWatching(session);
            updateButton(root, session);
        } catch (error) {
            if (!active(root, session) || revision !== session.revision || error.name === 'AbortError') return;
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
        const minimum = value => value == null ? '—' : Number(value) === 0 ? 'Не задан' : money(value, plan.currency);
        body.firstElementChild.append(node('span', 'Минимальная цена Ozon'),
            node('span', minimum(plan.previous_min_price ?? plan.min_price)),
            node('span', '→ ' + minimum(plan.min_price), 'is-new'));
        if (plan.promotions_skipped === true) {
            body.append(node('p', 'Участие в акциях не проверялось. ' +
                'Ozon может отклонить цену из-за заморозки участия или карантина.', 'ozon-price-save-status'));
        }
    }

    function outcome(operation) {
        if (operation.state === 'closed_unconfirmed') return states.closed_unconfirmed;
        const issue = operation.issue === 'incomplete' && operation.plan?.promotions_skipped === true
            ? 'Не удалось полностью проверить данные товара в Ozon.' : issues[operation.issue];
        if (operation.state === 'partial') return states.partial + ' ' +
            (operation.errors?.[0]?.message || (operation.issue === 'interrupted' ? 'Проверьте цену в журнале.' : issue) || '');
        if (operation.minimum_verified_at && operation.state === 'uncertain') return 'Минимум подтверждён. Ozon пока не подтвердил цену.';
        if (operation.state === 'succeeded' && operation.minimum_verified_at) {
            if (!operation.price_sent_at) return 'Ozon подтвердил новый минимум.';
            const prices = operation.observed?.prices?.price;
            return 'Минимум и цена без акций подтверждены. Цена с акцией в Ozon — ' +
                money(prices?.marketing_seller_price, prices?.currency_code) + '.';
        }
        if (operation.issue === 'min_price') {
            return issues.min_price;
        }
        const reason = operation.errors?.map(error => error.message || error.code).filter(Boolean).join(' · ');
        if (reason) return (states[operation.state] || '') + ' ' + reason;
        return issue || states[operation.state] || operation.state;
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

    function stopWatching(session) {
        window.clearTimeout(session.timer);
        session.timer = null;
        session.check?.abort();
        session.check = null;
        session.watched = null;
        session.retryCheck = null;
        session.sending = false;
    }

    function deadline(operation) {
        const limit = Date.parse(operation.verification_deadline_at);
        if (Number.isFinite(limit)) return limit;
        if (operation.state === 'checking') return Date.parse(operation.expires_at);
        const sent = [operation.sent_at, operation.price_sent_at].map(Date.parse).filter(Number.isFinite);
        return sent.length ? Math.min(...sent) + legacyDeadlineMs : NaN;
    }

    function watch(root, session, operation, manual = false) {
        if (session.watched === operation.id) {
            if (manual && !session.check) session.retryCheck?.();
            return;
        }
        if (manual && session.watched && (session.timer || session.check)) return;
        stopWatching(session);
        session.watched = operation.id;
        let attempts = 0, failures = 0;
        session.retryCheck = () => {
            if (session.timer && attempts < maxChecks && failures < maxFailures) return;
            window.clearTimeout(session.timer);
            const current = session.operations.get(operation.id);
            if (current && pending.has(current.state)) check(current, deadline(current) <= Date.now());
        };

        function schedule(current) {
            const remaining = deadline(current) - Date.now();
            const paused = attempts >= maxChecks || failures >= maxFailures;
            if (remaining <= 0 || (paused && !Number.isFinite(remaining))) return;
            const delay = Math.min(3000 + attempts * 1000, maxCheckWait);
            const final = Number.isFinite(remaining) && (paused || remaining <= delay);
            session.timer = window.setTimeout(() => check(current, final), final ? remaining : delay);
        }

        async function check(current, final) {
            session.timer = null;
            const controller = new AbortController();
            session.check = controller;
            const remaining = deadline(current) - Date.now();
            const wait = final || !Number.isFinite(remaining) ? maxCheckWait : Math.max(0, Math.min(remaining, maxCheckWait));
            const timeout = window.setTimeout(() => controller.abort(), wait);
            if (final) {
                session.sending = false;
                updateButton(root, session);
            }
            attempts++;
            let next = current;
            try {
                next = await request(path(current, 'check'), {}, controller.signal);
                failures = 0;
            } catch (error) {
                if (session.check !== controller || !active(root, session)) return;
                if (++failures >= maxFailures || final) {
                    const message = controller.signal.aborted ? 'Проверка заняла слишком много времени. Обновите журнал.' : error.message;
                    notify(root, session.product, current.plan?.price, message, 'uncertain');
                }
            } finally {
                window.clearTimeout(timeout);
            }
            if (session.check !== controller || !active(root, session)) return;
            session.check = null;
            if (next !== current) {
                if (!pending.has(next.state)) {
                    completed(root, session, next);
                    return;
                }
                remember(root, session, next);
            }
            if (next.state === 'uncertain' || attempts >= maxChecks || failures >= maxFailures) session.sending = false;
            updateButton(root, session);
            if (current.state === 'checking' && next.state !== 'checking' && session.inProgress !== false) {
                attempts = 0;
                schedule(next);
            } else if (!final) {
                if (deadline(next) <= Date.now()) check(next, true);
                else schedule(next);
            }
        }
        if (manual) check(operation, session.inProgress === false || deadline(operation) <= Date.now());
        else schedule(operation);
    }

    function completed(root, session, operation) {
        stopWatching(session);
        const refresh = session.inProgress;
        session.inProgress = false;
        remember(root, session, operation);
        if (refresh) loadHistory(root, session);
        updateButton(root, session);
        notify(root, session.product, operation.plan?.price, outcome(operation), operation.state);
        if (operation.state === 'partial') session.reset();
        if (operation.state === 'succeeded') session.completed(operation);
    }

    async function submit(root, session, prepared) {
        const product = session.product;
        if (!active(root, session) || session.confirming || session.sending || !session.canEdit) return;
        if (prepared.store !== product.store_slug || prepared.article !== product.article ||
            prepared.plan?.currency !== 'RUB' || prepared.state !== 'prepared') return;
        session.confirming = true;
        updateButton(root, session);
        try {
            let operation;
            try {
                operation = await request(path(prepared, 'confirm'), { confirmed: true });
            } catch (error) {
                if (!active(root, session)) return;
                if (error.status === 409) {
                    loadHistory(root, session);
                    throw error;
                }
                operation = await request(path(prepared, 'check'), {}, session.controller.signal);
                if (operation.state === 'prepared') throw error;
            }
            if (!active(root, session)) return;
            if (pending.has(operation.state)) {
                session.inProgress = true;
                remember(root, session, operation);
                watch(root, session, operation);
                session.sending = operation.state !== 'uncertain' && !(deadline(operation) <= Date.now());
            } else completed(root, session, operation);
        } catch (error) {
            if (active(root, session)) notify(root, product, prepared.plan.price, error.message, 'failed');
        } finally {
            session.confirming = false;
            if (active(root, session)) updateButton(root, session);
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

    async function preview(root, retry) {
        const session = sessions.get(root);
        const snapshot = window.OzonPricesUI.snapshot(root);
        if (!session?.canEdit || session.sending || session.confirming || !snapshot || snapshot.productId !== session.product.id) return;
        const product = session.product;
        const minimumEdited = !retry && session.minimumEdited;
        if (minimumEdited && !validMinimum(session)) return;
        const targetField = retry ? retry.target_field : snapshot.target_field;
        const minimumOnly = minimumEdited &&
            Number(snapshot.values.base_price) === Number(product.price?.base_price?.amount) &&
            Number(snapshot.values[targetField]) === Number(product.price?.[targetField]?.amount);
        const price = retry ? retry.target_price : minimumOnly ? session.limits?.price : snapshot.values[targetField];
        if (!Number.isFinite(Number(price)) || price <= 0) return;
        const box = dialog(root, session);
        const { body, actions } = shell(session, box, 'Подтвердите изменение цены');
        const controller = new AbortController();
        box.addEventListener('close', () => controller.abort(), { once: true });
        body.append(node('p', 'Сверяем цены с кабинетом Ozon…'));
        const cancel = button('Отмена', () => box.close(), 'ue1c-modal-tool');
        actions.append(cancel);
        box.showModal();
        try {
            const operation = await request(base + '/preview', {
                store: product.store_slug, article: product.article, target_field: targetField, target_price: price,
                minimum_only: Boolean(minimumOnly),
                new_min_price: minimumEdited ? session.panel.querySelector('[data-minimum-input]').value : null,
            }, controller.signal);
            if (!active(root, session) || !box.open || session.dialog !== box) return;
            if (operation.state === 'prepared') {
                stopWatching(session);
                session.inProgress = false;
            }
            remember(root, session, operation);
            if (operation.plan) comparePlan(body, operation.plan);
            else body.replaceChildren();
            if (operation.state === 'prepared') {
                actions.replaceChildren();
                confirmButtons(actions, box, () => submit(root, session, operation));
            } else {
                body.append(node('p', outcome(operation), 'ozon-price-save-status'));
                if (operation.issue === 'min_price') actions.append(button('Изменить минимум', () => {
                    box.close();
                    if (session.panel.hidden) root.querySelector('.ozon-limits-toggle').click();
                    session.panel.querySelector('[data-minimum-input]').focus();
                }));
            }
        } catch (error) {
            if (box.open && active(root, session)) {
                body.replaceChildren(node('p', error.message));
                if (error.status === 409) loadHistory(root, session);
            }
        }
    }

    function show(root, session, operation) {
        const box = dialog(root, session);
        const ready = operation.state === 'prepared' && Date.parse(operation.expires_at) > Date.now() &&
            session.canEdit && !session.sending && !session.confirming && !session.inProgress;
        const { body, actions } = shell(session, box, ready ? 'Подтвердите изменение цены' : 'Журнал изменения цен');
        if (ready && operation.plan) {
            comparePlan(body, operation.plan);
            confirmButtons(actions, box, () => submit(root, session, operation));
        } else {
            box.dataset.historyId = operation.id;
            historyDetails(box, operation);
            actions.append(button('Закрыть', () => box.close(), 'ue1c-modal-tool'));
            if (operation.state === 'partial' && session.canEdit && operation.plan && Number(operation.plan.price) !== Number(operation.plan.previous_price)) {
                actions.append(button('Проверить и отправить только цену', () => preview(root, operation)));
            }
            if (pending.has(operation.state)) watch(root, session, operation, true);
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
                dates.format(new Date(operation.sent_at || operation.price_sent_at || operation.created_at)) + ' МСК · ' + submission(operation)));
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
