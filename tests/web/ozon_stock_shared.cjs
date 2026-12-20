const assert = require('node:assert/strict');
const {test} = require('node:test');
const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '../..');
const read = file => fs.readFileSync(path.join(root, file), 'utf8').replace(/\r\n/g, '\n');
const template = name => read('templates/' + name).replace(/<!-- include: ([\w/.-]+\.html) -->/g,
    (_, file) => template(file));
const wb = '/sales/unit-economics-1c';
const yandex = wb + '/yandex-market';
const analyzer = '/analytics/analyzer';
const ozonKey = 'checkstock.unit-economics-ozon.columns.47';
const hidden = JSON.stringify({hidden: ['stock']});
const today = '2026-12-14';
const incomingWB = 'Отправлено, ещё не принято на склад FBO.';
const incomingYM = 'Утверждённые заявки и ещё не принятые товары в отправленных поставках.';
const incomingHelp = incomingYM + ' Черновики, отменённые и завершённые заявки исключены. ' +
    'Знак ≥ означает, что часть количеств пока неизвестна.';

function markup(view) {
    const ym = view === yandex;
    const card = view === analyzer;
    const config = {
        userKey: '47', stores: [{slug: 'tris', name: 'TRIS'}], products: [], canEdit: !ym, analyzerCard: card,
        productsEndpoint: (ym ? yandex : wb) + '?data=1', periodDays: 7, periodFrom: '2026-12-07',
        periodTo: '2026-12-13', lastCompleteDay: '2026-12-13', periodSelection: ym,
        marketplaceLabel: ym ? 'Яндекс Маркета' : 'WB', placeholderMode: ym, yandexMetrics: ym, yandexEconomics: ym,
        storageNamespace: ym ? 'checkstock.unit-economics-yandex' : 'checkstock.unit-economics-1c',
    };
    const report = {today, canEdit: true, marketplace: 'WB', apiBase: '/api/analytics', hourlySettings: false};
    const body = template(card ? 'analytics/wb/analyzer.html' : 'economics/shared/dashboard.html')
        .replace('$analyzer_config', JSON.stringify(report)).replace('$unit_1c_config', JSON.stringify(config))
        .replaceAll('$marketplace_label', config.marketplaceLabel).replace('$unit_1c_notice', '')
        .replace('$marketplace_name', ym ? 'Яндекс Маркет' : 'Wildberries').replace('$loading_description', '');
    const head = '<link rel="stylesheet" href="/static/common/app.css"><script src="/static/common/ui.js"></script>' +
        '<script src="/static/common/table-filter.js"></script>';
    const fragments = {};
    for (const [, module] of (head + body).matchAll(/src="\/static\/([\w/-]+)\.js/g)) {
        const name = 'templates/' + path.dirname(module) + '/client/' + path.basename(module) + '.html';
        if (!fs.existsSync(path.join(root, name))) continue;
        for (const [, key, text] of read(name).matchAll(/<!-- template: ([\w-]+) -->\n(.*?)\n<!-- endtemplate -->/gs)) {
            fragments[module + '/' + key] = text;
        }
    }
    return '<!doctype html><meta charset="utf-8"><script type="application/json" id="client-templates">' +
        JSON.stringify(fragments).replaceAll('<', '\\u003c') + '</script>' + head +
        '<main class="content ' + (card ? 'content--analyzer' : 'content--unit-1c') + '">' + body + '</main>';
}

function product(article, ym) {
    return {
        id: (ym ? 'yandex:' : '') + 'tris:' + article, store_slug: 'tris', store_name: 'TRIS', article,
        name: 'Лампа ' + article, marketplace: ym ? 'YANDEX MARKET' : 'WB', barcode: '789', is_new: false,
        stock: {total: 18, fbs: 5, fbo: 9, fulfillment: 4, days: 9, inbound: 6, inbound_partial: false,
            period_days: 21, orders_21d: 42, average_daily_orders: 2, coverage: {complete: true},
            inbound_message: ym ? incomingYM : incomingWB, sellable: ym ? 11 : null},
        price: {current: 1000, with_spp: 720, with_wallet: 700}, details: {purchase_cost: 250},
        product_settings: {}, current_economics: {}, economics_7d: {turnover: 4200},
        tag_data: {fact: 3, plan: 7}, advertising: {spend: 120, buyout_percent: 90},
        data_errors: [], glued_products: [], history: [],
    };
}

function analyzerReport(start) {
    const dates = (day, length) => Array.from({length}, (_, i) =>
        new Date(Date.parse(day) + i * 86400000).toISOString().slice(0, 10));
    const rows = ['101', '202'].map((article, i) => ({
        id: 'tris:' + article, article, store_slug: 'tris', project: 'TRIS', name: 'Лампа ' + article,
        barcode: '789', fact: 50 - i, weights: {}, week: Array(7).fill(1), notes: Array.from({length: 7}, () => []),
        noteHistory: [], coverage: {roiComplete: true, orders: 7, expected: 7, advertising: 7}, updated: {},
        stock: 18, dailyOrders: Array(8).fill(2), carts: [], ctr: [], impressions: [],
    }));
    return {ok: true, today, rows, week: dates(start, 7), anchor: today, order_days: dates('2026-12-07', 8),
        traffic_days: dates('2026-12-11', 4), turnover_day: today, coefficient_hour: 12,
        previous_from: '2026-12-07', previous_to: '2026-12-13', stockPreviousFrom: '2026-11-30',
        stockPreviousTo: '2026-12-06', coefficient_valid_until: '2099-01-01T00:00:00Z'};
}

async function open(t, browser, view) {
    const page = await browser.newPage({locale: 'ru-RU', timezoneId: 'Europe/Moscow'});
    page.setDefaultTimeout(5000);
    const errors = [], requests = [];
    page.on('pageerror', error => errors.push(error.stack));
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
    page.on('request', request => requests.push(new URL(request.url())));
    await page.addInitScript(([key, value]) => localStorage.setItem(key, value), [ozonKey, hidden]);
    t.after(async () => {
        await page.close();
        assert.deepEqual(errors, []);
        assert.deepEqual(requests.filter(url => /ozon/i.test(url.pathname)), []);
    });
    await page.route('**/*', route => {
        const request = route.request();
        const {origin, pathname, searchParams} = new URL(request.url());
        if (origin !== 'http://localhost') return route.abort();
        if (request.isNavigationRequest() && pathname === view)
            return route.fulfill({contentType: 'text/html', body: markup(view)});
        if (/^\/static\/[\w/-]+\.(js|css)$/.test(pathname))
            return route.fulfill({path: path.join(root, pathname)});
        if (pathname === '/api/analytics/analyzer')
            return route.fulfill({json: analyzerReport(searchParams.get('week') || today)});
        const json = {ok: true, items: []};
        if (pathname === wb || pathname === yandex) {
            const article = searchParams.get('article');
            if (article) json.product = product(article, pathname === yandex);
            else if (!searchParams.has('commissions')) json.products = [product('101', pathname === yandex)];
        }
        if (pathname.endsWith('/reports/target-price'))
            json.rows = [{article: searchParams.get('article'), store_slug: 'tris', target_price: 1200}];
        if (pathname.endsWith('/calculator/verify')) Object.assign(json, {margin: 321, roi: 88});
        return route.fulfill({json});
    });
    await page.goto('http://localhost' + view);
    await page.locator(view === analyzer ? '#tbody tr' : '#ue1c-product-rows tr[data-product-id]').first().waitFor();
    return {page, requests};
}

const group = '[data-column-group="stock"]';
const stockHead = '#ue1c-table-head .ue1c-header-group' + group;
const row = '#ue1c-product-rows tr[data-product-id]';
const stockCell = (page, index) => page.locator(row + ' td').nth(index);

async function assertStock(page, ym = false) {
    const columns = ['Всего', 'FBS', 'FBO', 'ФФ', 'Хватит, дней', 'В пути на склады FBO'];
    const values = ['18', '5', '9', '4', '9', '6'];
    if (ym) {
        columns.push('Доступно к продаже');
        values.push('11');
    }
    assert.equal(await page.locator('[data-filter-column="29"], [data-total-column="29"]').count(), 0,
        'Заказы Ozon отсутствуют на других площадках');
    const tagLabels = await page.locator('.ue1c-subhead-row [data-column-group="tag"] .tf-th-label').allTextContents();
    assert.deepEqual(tagLabels.slice(-4).map(text => text.trim()),
        ['Сток закончится', 'Код товара', 'Факт прош. недели', 'План прош. недели']);
    const header = page.locator(stockHead);
    await header.scrollIntoViewIfNeeded();
    assert.equal(await header.textContent(), 'Остатки');
    assert.equal(await header.getAttribute('colspan'), String(columns.length));
    const labels = await page.locator('th[data-filter-column]' + group).evaluateAll(cells => cells.map(cell => {
        const copy = cell.cloneNode(true);
        copy.querySelectorAll('button,.ue1c-header-help').forEach(child => child.remove());
        return copy.textContent.trim();
    }));
    assert.deepEqual(labels, columns);
    assert.equal(await page.innerText('[data-total-column="0"]'), 'Итого · 1');
    assert.deepEqual(await page.locator('#ue1c-totals ' + group).allInnerTexts(), values);
    const start = await page.locator('#ue1c-colgroup col' + group).first().evaluate(col =>
        Array.from(col.parentNode.children).indexOf(col));
    assert.deepEqual((await page.locator(row + ' td').allInnerTexts()).slice(start), values);
    const help = page.locator('th[data-filter-column="25"] .ue1c-header-help');
    assert.equal(await help.getAttribute('title'), incomingHelp);
    assert.equal(await help.getAttribute('aria-label'), incomingHelp);
    for (const offset of [3, 4]) {
        const titles = await stockCell(page, start + offset).evaluate(cell =>
            [cell, ...cell.querySelectorAll('[title]')].map(node => node.title).filter(Boolean));
        assert.deepEqual(titles, [], 'Лишняя подсказка в колонке «' + columns[offset] + '»');
    }
    await stockCell(page, start + 5).hover();
    assert.equal(await stockCell(page, start + 5).getAttribute('title'), ym ? incomingYM : incomingWB);
    if (ym) {
        await stockCell(page, start + 6).hover();
        assert.match(await stockCell(page, start + 6).getAttribute('title'), /FBS и FBY/);
    }
    assert.doesNotMatch(await page.innerText('#ue1c-table'), /ozon/i);
    assert.doesNotMatch((await page.locator('#ue1c-table [title]').evaluateAll(nodes =>
        nodes.map(node => node.title))).join(' '), /ozon/i);
}

module.exports = getBrowser => {
    // allureid: 3109d0d0-3af6-4b81-8ece-920dee25bc6e
    test('К6. WB сохраняет остатки и подсказку после скрытия и возврата группы', async t => {
        // Given
        const {page} = await open(t, getBrowser(), wb);
        await assertStock(page);
        const before = (await page.locator(row + ' td').allInnerTexts()).slice(0, -6);
        const totals = (await page.locator('#ue1c-totals th').allInnerTexts()).slice(0, -6);
        // When
        await page.click('#ue1c-columns-toggle');
        const toggle = page.locator('[data-column-key="stock"] input');
        await toggle.click();
        assert.equal(await page.locator('#ue1c-table ' + group).count(), 0);
        assert.deepEqual(await page.locator(row + ' td').allInnerTexts(), before);
        assert.deepEqual(await page.locator('#ue1c-totals th').allInnerTexts(), totals);
        const adjacent = await page.locator('[data-total-column="17"]').boundingBox();
        const cell = await page.locator(row + ' td').last().boundingBox();
        assert.ok(Math.abs(adjacent.x - cell.x) < 1 && Math.abs(adjacent.width - cell.width) < 1);
        await toggle.click();
        await page.click('#ue1c-columns-toggle');
        // Then
        await assertStock(page);
        assert.equal(await page.evaluate(key => localStorage.getItem(key), ozonKey), hidden);
    });

    // allureid: 2c5c7d24-8450-4dfd-9956-faa8c3763b1b
    test('К6. Яндекс Маркет сохраняет поступления и отдельное доступное количество FBS и FBY', async t => {
        // Given
        const browser = getBrowser();
        // When
        const {page} = await open(t, browser, yandex);
        // Then
        await assertStock(page, true);
        assert.equal(await page.evaluate(key => localStorage.getItem(key), ozonKey), hidden);
    });

    // allureid: c807e53d-4f4b-480e-b66c-103fc9da0586
    test('К6. Карточка анализатора WB сохраняет список и настройки Ozon', async t => {
        // Given
        const {page, requests} = await open(t, getBrowser(), analyzer);
        const headers = await page.locator('#thead th').allInnerTexts();
        const rows = () => page.locator('#tbody [data-open]').evaluateAll(nodes => nodes.map(n => n.dataset.open));
        const initial = await rows();
        assert.ok(headers.length);
        assert.deepEqual([...initial].sort(), ['tris:101', 'tris:202']);
        // When
        for (const article of ['101', '202']) {
            await page.click('[data-open="tris:' + article + '"]');
            await page.waitForSelector('#ue1c-detail.is-open #ue1c-price-input');
            assert.equal(await page.innerText('#ue1c-drawer-title'), 'Лампа ' + article);
            assert.equal(await page.locator('#ue1c-drawer-meta [data-copy-value]').first().getAttribute('data-copy-value'), article);
            assert.equal(await page.locator('#ue1c-columns-toggle, #ue1c-column-panel, #ue1c-totals, ' + stockHead).count(), 0);
            await page.click('#ue1c-detail-close');
            await page.locator('#ue1c-detail.is-open').waitFor({state: 'detached'});
        }
        // Then
        assert.deepEqual(await page.locator('#thead th').allInnerTexts(), headers);
        assert.deepEqual(await rows(), initial);
        assert.deepEqual(requests.filter(url => url.searchParams.has('article') && url.searchParams.has('data')).map(url =>
            [url.pathname, url.searchParams.get('store'), url.searchParams.get('article')]),
            [[wb, 'tris', '101'], [wb, 'tris', '202']]);
        assert.equal(await page.evaluate(key => localStorage.getItem(key), ozonKey), hidden);
    });
};
