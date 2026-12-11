window.OzonPromotionsUI = (() => {
    'use strict';
    const sessions = new WeakMap();
    const errors = {
        ozon_promotions_access_denied: 'Ключ Ozon не даёт доступ к акциям. Проверьте права Seller API.',
        ozon_promotions_credentials_missing: 'Для кабинета не настроен ключ Seller API Ozon.',
        forbidden: 'Нет доступа к этому кабинету.',
        not_found: 'Товар не найден в каталоге кабинета Ozon.',
    };

    function clear(root) {
        const session = sessions.get(root);
        if (!session) return;
        sessions.delete(root);
        session.controller.abort();
        session.table.dispose();
        root.removeEventListener('ozon-calculator-changed', session.changed);
        window.removeEventListener('storage', session.boostChanged);
        window.removeEventListener('focus', session.focus);
    }

    function calculationContext(root, session) {
        const calculator = window.OzonCalculatorUI?.snapshot(root);
        const prices = window.OzonPricesUI?.snapshot(root);
        if (!calculator || !prices || calculator.productId !== session.product.id || prices.productId !== session.product.id) return null;
        return {
            values: calculator.values,
            prices: { values: prices.values, tariff_id: prices.tariff_id, product_tariff_id: prices.product_tariff_id },
        };
    }

    function render(root, product) {
        const key = product.store_slug + ':' + product.article;
        const previous = sessions.get(root);
        if (previous?.key === key) {
            previous.product = product;
            previous.table.setSellerPrice(product.price?.seller_price);
            return;
        }
        clear(root);
        const session = { key, product, controller: new AbortController(), loadSequence: 0 };
        const context = () => calculationContext(root, session);
        session.table = window.OzonPromotionTable.mount(root, {
            context,
            product,
            currency: product.price?.seller_price?.currency || 'RUB',
            reload: () => load(root, session),
        });
        session.changed = event => {
            if (event.detail.productId === session.product.id) session.table.refresh(context());
        };
        session.boostChanged = event => {
            if (event.key === 'checkstock.ozon.boost-updated') session.table.refresh(context(), true);
        };
        session.focus = () => session.table.refresh(context(), true);
        sessions.set(root, session);
        root.addEventListener('ozon-calculator-changed', session.changed);
        window.addEventListener('storage', session.boostChanged);
        window.addEventListener('focus', session.focus);
        load(root, session);
    }

    async function load(root, session) {
        if (sessions.get(root) !== session) return;
        const sequence = ++session.loadSequence;
        session.table.loading();
        try {
            const query = new URLSearchParams({ store: session.product.store_slug, article: session.product.article });
            const response = await fetch('/api/unit-economics-1c/ozon/promotions?' + query, {
                headers: { Accept: 'application/json' }, signal: session.controller.signal,
            });
            const result = await response.json();
            if (sessions.get(root) !== session || session.loadSequence !== sequence) return;
            if (!response.ok) throw new Error(errors[result.detail] || 'Не удалось загрузить акции Ozon.');
            if (!Array.isArray(result.items) || typeof result.complete !== 'boolean') throw new Error('Некорректный ответ об акциях Ozon.');
            session.table.show(result);
        } catch (error) {
            if (sessions.get(root) !== session || session.loadSequence !== sequence || error.name === 'AbortError') return;
            session.table.error(error.message);
        }
    }

    function resetPrices(root) {
        sessions.get(root)?.table.resetPrices();
    }

    return { render, clear, resetPrices };
})();
