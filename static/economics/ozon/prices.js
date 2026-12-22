window.OzonPricesUI = (() => {
    'use strict';
    const sessions = new WeakMap();
    const inputFormat = new Intl.NumberFormat('en-US', { useGrouping: false, maximumFractionDigits: 2 });
    const dates = new Intl.DateTimeFormat('ru-RU', {
        timeZone: 'Europe/Moscow', day: '2-digit', month: '2-digit', year: 'numeric',
        hour: '2-digit', minute: '2-digit',
    });
    const states = {
        missing: 'Нет данных', conflict: 'Расхождение между акциями', error: 'Сохранённые данные',
    };

    function displayed(value) {
        return value == null ? '' : inputFormat.format(Number(value));
    }

    function clear(root) {
        window.OzonCalculatorHelp.clear(root);
        const session = sessions.get(root);
        if (session) {
            if (window.OzonCategoriesUI) window.OzonCategoriesUI.clear(session);
            window.clearTimeout(session.timer);
            if (session.controller) session.controller.abort();
        }
        sessions.delete(root);
    }

    function reset(root, product) {
        root.dispatchEvent(new Event('ozon-price-reset'));
        clear(root);
        render(root, product);
    }

    function bind(root, session, input, key) {
        input.dataset.ozonCalculatorInput = key;
        const value = Object.hasOwn(session.draft, key) ? session.draft[key] : displayed(session.values[key]);
        if (input.value !== value) input.value = value;
        input.oninput = () => {
            session.modified = true;
            if (input.hasAttribute('data-ozon-price-input')) {
                session.targetField = key;
                session.helpPriceAnchor = key;
                session.helpPriceManual = key;
            } else if (key === 'spp_percent' || key === 'wallet_percent') {
                session.helpPriceAnchor = key === 'spp_percent' ? 'seller_price' : 'black_price';
                session.helpPriceManual = null;
                session.helpDiscounts.add(key);
            } else session.helpCommissionBasis = key;
            if (key.startsWith('commission_') && window.OzonCategoriesUI) window.OzonCategoriesUI.manual(root, session);
            session.draft[key] = input.value;
            if (!input.checkValidity()) {
                session.invalid.add(key);
            } else {
                session.invalid.delete(key);
                const edit = { field: key, value: input.value === '' ? null : input.value };
                session.manual.delete(key);
                session.manual.set(key, edit);
                if (session.edits.length && session.edits[session.edits.length - 1].field === key) {
                    session.edits[session.edits.length - 1] = edit;
                } else {
                    session.edits.push(edit);
                }
            }
            queue(root, session, true);
        };
    }

    function render(root, product) {
        const calculator = root.querySelector('#ue1c-panel-economics > .ue1c-calculator:not(.ue1c-placeholder-calculator)');
        if (!calculator) return;
        const inputs = calculator.querySelector('.ue1c-calculator-inputs');
        if (!inputs) return;
        let prices = calculator.querySelector('.ozon-profit-prices');
        if (!prices) {
            prices = document.getElementById('ozon-profit-prices-template').content.firstElementChild.cloneNode(true);
            inputs.prepend(prices);
            const costs = document.getElementById('ozon-profit-costs-template').content.cloneNode(true);
            for (const slot of costs.querySelectorAll('[data-ozon-existing-field]')) {
                const field = inputs.querySelector('[data-calculator-input="' + slot.dataset.ozonExistingField + '"]');
                const row = field.closest('.ue1c-calculator-row');
                slot.replaceWith(field.closest('.ue1c-calculator-field'));
                row.remove();
            }
            inputs.append(costs);
            calculator.classList.add('ozon-profit');
            calculator.querySelector('#ue1c-calculator-title').classList.remove('visually-hidden');
        }
        const priceFields = prices.querySelectorAll('[data-ozon-price-input]');
        ['retail', 'spp', 'client', 'walletPercent', 'wallet'].forEach(key => {
            const input = calculator.querySelector('[data-calculator-input="' + key + '"]');
            if (input) input.closest('.ue1c-calculator-row').hidden = true;
        });
        const commission = product.commission || {};
        const values = { commission_percent: commission.percent ?? null, commission_amount: commission.amount ?? null };
        priceFields.forEach(input => {
            const key = input.dataset.ozonPriceInput;
            const price = (product.price || {})[key] || {};
            values[key] = price.state === 'conflict' ? null : price.amount ?? null;
        });
        const sourceSnapshot = JSON.stringify(values);
        let session = sessions.get(root);
        if (!session || session.productId !== product.id) {
            clear(root);
            session = { productId: product.id, values, sourceSnapshot, manual: new Map(), draft: {}, edits: [], invalid: new Set(), initialized: false, sequence: 0, helpDiscounts: new Set() };
            sessions.set(root, session);
        } else if (session.sourceSnapshot !== sourceSnapshot) {
            session.sourceSnapshot = sourceSnapshot;
            for (const key of session.manual.keys()) {
                if (!Object.hasOwn(session.draft, key)) session.draft[key] = displayed(session.values[key]);
            }
            session.values = values;
            session.edits = [...session.manual.values()];
            session.initialized = false;
        }
        session.helpProduct = product;
        priceFields.forEach(input => {
            const key = input.dataset.ozonPriceInput;
            const price = (product.price || {})[key] || {};
            const row = input.closest('label');
            const status = states[price.state] || (price.stale ? 'Данные устарели' : '');
            const notes = [input.getAttribute('aria-label')];
            if (key === 'seller_price') notes.push('Без дополнительной скидки Ozon. Эта цена определяет диапазон комиссии: до 100 ₽ — 17%, свыше 100 до 300 ₽ — 23%, кроме тарифов отдельных категорий.');
            if (status) notes.push(status);
            if (price.received_at) notes.push('Получено из API: ' + dates.format(new Date(price.received_at)) + ' МСК.');
            notes.push('Цены связаны через текущие скидки. Обновление из API каждый час. Правки действуют только в открытой карточке.');
            if (key === 'black_price' || key === 'green_price') notes.push('Витринная цена API может отличаться от цены в вашем аккаунте Ozon.');
            row.title = notes.join('\n');
            row.classList.toggle('has-source-issue', Boolean(status));
            input.nextElementSibling.textContent = !price.currency || price.currency === 'RUB' ? '₽' : price.currency;
        });
        prices.querySelectorAll('[data-ozon-calculator-input]').forEach(input => {
            bind(root, session, input, input.dataset.ozonCalculatorInput);
        });
        renderCommission(root, product, session);
        if (window.OzonCategoriesUI) window.OzonCategoriesUI.render(root, product, session, () => queue(root, session));
        bindHelp(root, session);
        if (!session.initialized || session.edits.length) queue(root, session);
    }

    function bindHelp(root, session) {
        root.querySelectorAll('[data-ozon-calculator-input]').forEach(input => {
            if (input.dataset.ozonCalculatorInput === 'commission_amount') return;
            window.OzonCalculatorHelp.bind(input.closest('.ue1c-calculator-row'), () =>
                window.OzonCalculatorHelpContent.prices(session.helpProduct, session, input.dataset.ozonCalculatorInput, input.getAttribute('aria-label')));
        });
        window.OzonCalculatorHelp.refresh();
    }

    function renderCommission(root, product, session) {
        const source = product.commission || {};
        const row = root.querySelector('[data-calculator-input="commission"]').closest('.ue1c-calculator-row');
        const notes = ['Комиссия Ozon FBO = цена с учётом акции × ставка / 100.'];
        if (source.received_at) notes.push('Получено из API: ' + dates.format(new Date(source.received_at)) + ' МСК.');
        if (source.state === 'missing') notes.push('Комиссия из API ещё не загружена.');
        if (source.stale) notes.push('Ставка из предыдущей выгрузки.');
        notes.push('Правки действуют только в открытой карточке.');
        row.title = notes.join('\n');
        row.dataset.ozonCommissionApiTitle = row.title;
        [['commission', 'commission_percent', 'Комиссия Ozon FBO, %'],
            ['commissionRub', 'commission_amount', 'Комиссия Ozon, руб']].forEach(([key, field, label]) => {
            const input = root.querySelector('[data-calculator-input="' + key + '"]');
            input.disabled = false;
            input.readOnly = false;
            input.placeholder = '—';
            input.step = key === 'commission' ? '0.00000001' : '0.01';
            input.setAttribute('aria-label', label);
            bind(root, session, input, field);
        });
    }

    function queue(root, session, userEdit = false) {
        session.helpPending = true;
        session.helpError = '';
        bindHelp(root, session);
        root.dispatchEvent(new CustomEvent('ozon-prices-pending', { detail: { productId: session.productId, edited: userEdit } }));
        window.clearTimeout(session.timer);
        if (session.controller) session.controller.abort();
        const sequence = ++session.sequence;
        root.querySelectorAll('[data-ozon-calculator-input]').forEach(input => input.removeAttribute('aria-busy'));
        if (session.invalid.size) return;
        root.querySelectorAll('[data-ozon-calculator-input]').forEach(input => input.setAttribute('aria-busy', 'true'));
        session.timer = window.setTimeout(async () => {
            const controller = new AbortController();
            session.controller = controller;
            try {
                const query = new URLSearchParams({ store: session.helpProduct.store_slug, article: session.helpProduct.article });
                const response = await window.fetch('/api/unit-economics-1c/ozon/prices/calculate?' + query, {
                    method: 'POST', signal: controller.signal,
                    headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-Requested-With': 'fetch' },
                    body: JSON.stringify({ values: session.values, initialize: !session.initialized, edits: session.edits,
                        tariff_id: session.tariffId || null, product_tariff_id: session.productTariffId || null }),
                });
                if (response.status === 409) throw new Error('Работа с товаром приостановлена до появления остатка.');
                if (!response.ok) throw new Error('Не удалось пересчитать цены. Проверьте значения: скидка до 100%, комиссия в рублях не больше цены с акциями.');
                const result = await response.json();
                if (sessions.get(root) !== session || sequence !== session.sequence) return;
                session.values = result;
                session.edits = [];
                session.draft = {};
                session.initialized = true;
                session.helpPending = false;
                if (window.OzonCategoriesUI) window.OzonCategoriesUI.refresh(root, session);
                root.dispatchEvent(new CustomEvent('ozon-prices-changed', { detail: { productId: session.productId, values: result, modified: Boolean(session.modified || session.tariffId) } }));
                root.querySelectorAll('[data-ozon-calculator-input]').forEach(input => {
                    const value = displayed(result[input.dataset.ozonCalculatorInput]);
                    if (input.value !== value) input.value = value;
                });
                bindHelp(root, session);
            } catch (error) {
                if (error.name !== 'AbortError' && sessions.get(root) === session && sequence === session.sequence) {
                    session.helpError = error.message;
                    session.helpPending = false;
                    bindHelp(root, session);
                }
            } finally {
                if (sequence === session.sequence) {
                    root.querySelectorAll('[data-ozon-calculator-input]').forEach(input => input.removeAttribute('aria-busy'));
                }
            }
        }, 120);
    }

    function applyCalculated(root, productId, values) {
        const session = sessions.get(root);
        if (!session || session.productId !== productId) return;
        session.values = values;
        session.manual.delete('seller_price');
        session.manual.set('seller_price', { field: 'seller_price', value: values.seller_price });
        session.modified = true;
        session.targetField = 'seller_price';
        session.helpPriceAnchor = 'seller_price';
        session.helpPriceManual = 'seller_price';
        root.querySelectorAll('[data-ozon-calculator-input]').forEach(input => {
            input.value = displayed(values[input.dataset.ozonCalculatorInput]);
        });
        if (window.OzonCategoriesUI) window.OzonCategoriesUI.refresh(root, session);
        bindHelp(root, session);
        root.dispatchEvent(new CustomEvent('ozon-prices-changed', { detail: { productId, values, modified: true, source: 'calculator' } }));
    }

    function snapshot(root) {
        const session = sessions.get(root);
        if (!session || !session.initialized || session.helpPending || session.helpError || session.invalid.size || session.edits.length) return null;
        return { productId: session.productId, values: structuredClone(session.values),
            target_field: session.targetField || 'base_price',
            tariff_id: session.tariffId || null, product_tariff_id: session.productTariffId || null };
    }

    return { render, reset, clear, snapshot, applyCalculated };
})();
