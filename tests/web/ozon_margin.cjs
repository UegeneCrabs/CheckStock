const assert = require('node:assert/strict');
const {test, before, after} = require('node:test');
const {createRequire} = require('node:module');
const {readFileSync} = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../..');
const frontend = createRequire(path.join(root, 'frontend/package.json'));
const {chromium, expect} = frontend('@playwright/test');
const {day, prior, marginProduct} = frontend('./tests/fixtures/ozon-margin.mjs');
const read = file => readFileSync(path.join(root, file), 'utf8').replaceAll('\r\n', '\n');
const base = '/api/unit-economics-1c/ozon';
const profit = base + '/reports/unit-profit';
const text = async node => (await node.textContent()).replace(/\s/g, '');

let browser;
before(async () => { browser = await chromium.launch({channel: 'chrome'}); });
after(async () => { await browser?.close(); });

function include(file) {
    return read('templates/' + file).replace(/<!-- include: ([\w./-]+) -->/g, (_, name) => include(name));
}

async function open(t, view, respond, from = day) {
    const page = await browser.newPage({locale: 'ru-RU', timezoneId: 'Europe/Moscow'});
    page.setDefaultTimeout(4000);
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    t.after(async () => {
        await page.close();
        assert.deepEqual(errors, []);
    });
    const html = include('economics/ozon/' + view + '.html');
    const fragments = {};
    for (const module of ['common/ui', 'economics/shared/dashboard', 'economics/wb/unit-profit']) {
        const file = 'templates/' + path.dirname(module) + '/client/' + path.basename(module) + '.html';
        for (const [, name, body] of read(file).matchAll(/<!-- template: ([\w-]+) -->\n(.*?)\n<!-- endtemplate -->/gs)) {
            fragments[module + '/' + name] = body;
        }
    }
    const pathName = view === 'dashboard' ? '/sales/unit-economics-1c/ozon' : '/sales/unit-economics-1c/ozon/reports/unit-profit';
    await page.route('**/*', route => {
        const url = new URL(route.request().url());
        if (url.pathname === pathName) return route.fulfill({contentType: 'text/html', body:
            '<!doctype html><meta charset="utf-8"><script type="application/json" id="client-templates">' +
            JSON.stringify(fragments).replaceAll('<', '\\u003c') + '</script><main></main>'});
        if (/^\/static\/[\w/-]+\.(js|json|css)$/.test(url.pathname)) return route.fulfill({path: path.join(root, url.pathname)});
        if (url.pathname.endsWith('/product-comments/OZON')) return route.fulfill({json: {ok: true, comments: []}});
        if (url.pathname.endsWith('/table-events')) return route.fulfill({status: 204});
        return route.fulfill(respond(url));
    });
    await page.goto('http://localhost' + pathName + '?ui=legacy&date_from=' + from + '&date_to=' + day);
    await page.evaluate(() => {
        window.CheckStockPage = {register(matches, build) { if (matches(location)) window.buildPage = build; }};
    });
    for (const name of ['common/ui', 'economics/ozon/page', 'economics/ozon/advertising', 'economics/ozon/reports',
        'economics/ozon/history-bars', 'economics/ozon/history-chart', 'economics/ozon/history']) {
        await page.addScriptTag({url: '/static/' + name + '.js'});
    }
    const scripts = await page.evaluate(async html => {
        const {values} = await window.buildPage({economics_preview: true, user: {id: 42, is_active: true},
            stores: [{slug: 'S', name: 'Магазин S', marketplaces: ['OZON']}]}, new URL(location.href));
        const main = document.querySelector('main');
        main.innerHTML = html.replace(/\$(\w+)/g, (_, key) => values[key] ?? '');
        return [...main.querySelectorAll('script[src]')].map(node => node.src);
    }, html);
    for (const url of scripts) await page.addScriptTag({url});
    return page;
}

async function dashboard(t, twoDays = false) {
    const from = twoDays ? prior : day;
    const snapshots = [];
    let restored = false;
    const page = await open(t, 'dashboard', ({pathname, searchParams}) => {
        const version = restored ? 'v2' : 'v1';
        const published = restored ? '2027-01-01T11:25:00Z' : '2027-01-01T11:00:00Z';
        if (pathname === base + '/table-version') return {json: {version, published_at: published}};
        if (pathname === base + '/history/settings') {
            return {json: {days: 7, visible: ['orders_count', 'margin_percent', 'margin_rub', 'advertising_rub']}};
        }
        if (pathname === base + '/history') {
            const count = Number(searchParams.get('days'));
            const days = Array.from({length: count}, (_, i) => {
                const date = new Date(Date.UTC(2027, 0, 2 - count + i)).toISOString().slice(0, 10);
                const point = date === day
                    ? {margin_rub: 4547.12, margin_percent: 37.89, advertising_rub: 2952.88, partial_fields: ['ads']}
                    : {margin_rub: 1200, margin_percent: 10, advertising_rub: 0, partial_fields: []};
                return {date, orders_count: 6, stale_fields: [], ...point};
            });
            return {json: {days}};
        }
        if (pathname !== base || searchParams.get('date_from') !== from || searchParams.get('date_to') !== day) {
            return {status: 404};
        }
        const products = (twoDays ? ['A'] : ['A', 'B']).map(article => marginProduct(article, {twoDays, missingCpo: twoDays && !restored}));
        if (searchParams.has('article')) return {json: {ok: true, product: products.find(p => p.article === searchParams.get('article'))}};
        const dates = twoDays ? [prior, day] : [day];
        const unallocated = {kind: 'cpc', state: 'ready', amount: twoDays ? 119.88 : 59.94,
            days: dates.map(day => ({day, amount: 59.94}))};
        snapshots.push(products);
        return {headers: {'X-Ozon-Report-Version': version, 'X-Ozon-Report-Published-At': published},
            json: {ok: true, products, period_mode: 'custom', period_from: from, period_to: day,
                period_days: twoDays ? 2 : 1, last_complete_day: '2026-12-31',
                advertising_unallocated: [{store_slug: 'S', period: {start: from, end: day}, unallocated: [unallocated]}]}};
    }, from);
    await page.locator('#ue1c-store-filter').selectOption('S');
    const row = article => page.locator('#ue1c-product-rows [data-product-id="' + article + '"]');
    await expect(row('A')).toBeVisible();
    const values = async (article, ...ids) => Promise.all(ids.map(async id => {
        const total = page.locator('[data-total-column="' + id + '"]');
        const index = await total.evaluate(node => node.cellIndex);
        return text(article ? row(article).locator('td').nth(index) : total);
    }));
    return {page, row, values, snapshots, async restore() {
        restored = true;
        await page.evaluate(() => window.dispatchEvent(new Event('online')));
        await expect(row('A')).toContainText('9 094,24');
    }};
}

// allureid: d96bfd04-1c3e-49e5-88d0-2b2d8fe31feb
test('Полная таблица Ozon отделяет частичную рекламу от прибыли и учитывает поиск в итоге', async t => {
    // Given
    const {page, row, values, snapshots} = await dashboard(t);
    const search = page.locator('#ue1c-search');
    // When
    const [a, b] = snapshots[0];
    // Then
    for (const product of [a, b]) {
        assert.ok(product.current_economics.complete && product.current_economics.daily_complete);
        for (const key of ['margin_coverage', 'roi_coverage']) {
            const coverage = product.economics_7d[key];
            assert.ok(coverage.complete && coverage.days === 1 && coverage.expected_days === 1);
            assert.deepEqual([...coverage.missing_dates, ...coverage.partial_dates], []);
        }
        await expect(row(product.article).locator('[title*="Расчёт неполный"]')).toHaveCount(0);
    }
    assert.equal(a.advertising.spend_summary.complete, false);
    assert.deepEqual(await values('A', 2, 3, 5, 6, 8), ['1515,71₽', '151,57%', '4547,12₽', '151,57%', '2952,88₽*']);
    assert.deepEqual(await values('B', 2, 3, 5, 6), ['2726,44₽', '272,64%', '5452,88₽', '272,64%']);
    await expect(page.locator('#ue1c-product-rows tr')).toHaveCount(2);
    assert.deepEqual(await values(null, 5, 6), ['10000,00₽', '200%']);
    await search.fill('Фонарь');
    assert.deepEqual(await values(null, 5, 6), ['5452,88₽', '272,64%']);
    await search.clear();
    assert.deepEqual(await values(null, 5, 6), ['10000,00₽', '200%']);
});

// allureid: 4b678289-a1df-4c8c-acd2-363e170ba266
test('Пропуск CPO отражён в покрытии полного ответа без подсказки у чисел периода', async t => {
    // Given
    const {row, values, snapshots, restore} = await dashboard(t, true);
    const cells = row('A').locator('[data-column-group="actual"]').filter({hasText: /₽|%/});
    async function check(complete, amount) {
        const {economics_7d: period, advertising} = snapshots.at(-1)[0];
        for (const key of ['margin_coverage', 'roi_coverage']) {
            const coverage = period[key];
            assert.equal(coverage.complete, complete);
            assert.equal(coverage.days, complete ? 2 : 1);
            assert.equal(coverage.expected_days, 2);
            assert.deepEqual(coverage.missing_dates, complete ? [] : [day]);
            assert.deepEqual(coverage.partial_dates, []);
        }
        assert.equal(advertising.spend_summary.complete, false);
        assert.deepEqual(await values('A', 5, 6), [amount, '151,57%']);
        for (const index of [1, 2]) {
            assert.equal(await cells.nth(index).getAttribute('title'), null);
            await expect(cells.nth(index).locator('[title], sup')).toHaveCount(0);
        }
    }
    const missing = snapshots[0][0].economics_7d.daily.find(item => item.day === day);
    assert.equal(missing.profit, null);
    assert.ok(missing.missing.includes('advertising_spend'));
    await check(false, '4547,12₽');
    // When
    await restore();
    // Then
    await check(true, '9094,24₽');
});

// allureid: d57db929-d57f-4df1-bd3a-9cbdad55cbad
test('На графике за 7 и 14 дней пометка неполноты остаётся только у рекламы', async t => {
    // Given
    const {page, row, values} = await dashboard(t);
    await row('A').locator('[data-product-open]').click();
    const chart = page.locator('.oz-history-plot svg');
    for (const count of [7, 14]) {
        // When
        await page.locator('[data-ozon-history-days="' + count + '"]').click();
        await expect(chart.locator('rect.oz-units-orders')).toHaveCount(count);
        await chart.focus();
        for (let i = 0; i < 3; i++) await chart.press('ArrowLeft');
        // Then
        const tooltip = page.locator('[role="tooltip"]:visible');
        await expect(tooltip).toContainText('29.12.2026');
        const lines = (await tooltip.locator('.oz-history-value').allTextContents()).map(line => line.replace(/\s/g, ''));
        const [profit] = await values('A', 5);
        assert.ok(lines.includes('Прибыльзадень' + profit));
        assert.ok(lines.includes('Факт.маржа37,89%'));
        assert.ok(lines.includes('Рекламапоартикулу2952,88₽·неполныеданные'));
        assert.doesNotMatch(await text(tooltip), /777₽|устарел/);
    }
});

// allureid: 72c7d62a-5e70-4f4d-8d98-30642af46e37
test('Юниточная прибыль сохраняет полные строки, детализацию и итог при группировке и отборе', async t => {
    // Given
    const subject = 'Туризм';
    const products = ['A', 'B'].map(article => {
        const {name, store_name, economics_7d, advertising} = marginProduct(article);
        const {margin, roi, roi_purchase_value} = economics_7d;
        return {name, article, store_name, subject, margin, roi, roi_purchase_value, margin_complete: true,
            advertising_spend: advertising.spend, daily_calculations: [{date: day, available: true, complete: true,
                day_profit: margin, advertising_spend: advertising.spend, missing: [], issues: []}]};
    });
    const filters = {articles: products, subjects: [subject], managers: []};
    const page = await open(t, 'unit-profit', ({pathname, searchParams}) => {
        if (pathname === profit + '/filters') return {json: {ok: true, filters}};
        if (pathname !== profit || searchParams.get('date_from') !== day || searchParams.get('date_to') !== day
            || searchParams.get('store') !== 'S') return {status: 404};
        const selected = searchParams.get('article') === 'A' ? [products[0]] : products;
        const totals = selected.length === 1 ? products[0] : {margin: 10000, roi: 200, roi_purchase_value: 5000,
            advertising_spend: 2952.88, margin_complete: true};
        const rows = searchParams.get('group_by') === 'subject'
            ? [{...totals, row_kind: 'category', subject, product_count: selected.length}] : selected;
        return {json: {ok: true, filters, rows, totals, daily_details: searchParams.get('daily_details') === '1',
            pagination: {total_count: rows.length}}};
    });
    const rows = page.locator('#ue1cr-rows tr');
    async function checkTotals(amount, roi) {
        await expect(page.locator('[data-report-total="margin"]')).toHaveText(amount);
        await expect(page.locator('[data-report-total="roi"]')).toHaveText(roi);
        await expect(page.locator('#ue1cr-margin-coverage-note, #ue1cr-error').filter({visible: true})).toHaveCount(0);
        assert.doesNotMatch(await text(page.locator('.ue1cr-table')), /59,94|неполн/i);
    }
    // When
    for (const label of ['Начало периода', 'Конец периода']) {
        await page.getByRole('textbox', {name: label}).fill('29.12.2026');
    }
    await page.locator('#ue1cr-store-summary').click();
    await page.locator('#ue1cr-store-options input[value=S]').check();
    await page.locator('#ue1cr-submit').click();
    // Then
    await expect(rows).toHaveCount(2);
    await checkTotals('10 000', '200%');
    await page.locator('#ue1cr-daily-toggle').click();
    const daily = rows.filter({hasText: 'Рация'}).locator('.ue1cr-daily-cell');
    await expect(daily.filter({hasText: '2 952,88'})).toHaveCount(1);
    await expect(daily.filter({hasText: '4 547,12'})).toHaveCount(1);
    await page.locator('[data-report-view=categories]').click();
    await expect(rows).toHaveCount(1);
    await expect(rows.locator('.ue1cr-category-cell')).toContainText(subject);
    await expect(rows.locator('[data-filter-value="10000"]')).toHaveText('10 000');
    await checkTotals('10 000', '200%');
    await page.locator('#ue1cr-article-summary').click();
    await page.locator('#ue1cr-article-options input[value=A]').check();
    await page.locator('#ue1cr-submit').click();
    await checkTotals('4 547,12', '151,57%');
    await expect(rows).toHaveCount(1);
});
