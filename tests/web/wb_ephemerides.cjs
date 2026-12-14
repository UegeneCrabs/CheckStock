// Run with node --test tests/web/wb_ephemerides.cjs (playwright-core and Chrome).
const assert = require('node:assert/strict');
const {test, before, after} = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require('playwright-core');
require('../../static/analytics/analyzer-model.js');
require('../../static/analytics/ephemerides-model.js');

const root = path.resolve(__dirname, '../..');
const read = file => fs.readFileSync(path.join(root, file), 'utf8').replace(/\r\n/g, '\n');
const current = {start: '2026-12-14', number: 51, year: 2026};
const previous = {start: '2026-12-07', number: 50, year: 2026};
const config = {today: '2026-12-16', canEdit: true, weeklyGoalMax: 9999};

function row(store, article, cartConversion, orderConversion, weights, stockStatus = 'short') {
    return {
        id: store + ':' + article, store_slug: store, project: store, article, name: store + ' ' + article,
        comments: {}, stockStatus, stockEnds: '03', stock: 15, dayTurnover: {}, weekTurnover: {},
        previous: {cartConversion: 30, orderConversion: 40, weights: {cartAdds: 30, cartOpens: 100, orderCount: 12, orderCarts: 30}},
        current: {cartConversion, orderConversion, weights, coverage: {}, salesTrend: [2, 1, 3]},
    };
}
const size = variant => row('Альфа', '11 / ' + variant, 20, 25, {cartAdds: 40, cartOpens: 200, orderCount: 10, orderCarts: 40});
const other = () => row('Бета', '11', 10, 10, {cartAdds: 10, cartOpens: 100, orderCount: 1, orderCarts: 10});

function html() {
    const fragments = {};
    for (const [, name, body] of read('templates/common/client/table-filter.html').matchAll(/<!-- template: ([\w-]+) -->\n(.*?)\n<!-- endtemplate -->/gs)) {
        fragments['common/table-filter/' + name] = body;
    }
    const templates = JSON.stringify(fragments).replaceAll('<', '\\u003c');
    return '<!doctype html><meta charset="utf-8"><script type="application/json" id="client-templates">' +
        templates + '</script><link rel="stylesheet" href="/static/common/app.css">' +
        '<script src="/static/common/ui.js"></script><main class="content content--analyzer">' +
        read('templates/analytics/ephemerides.html').replace('$ephemerides_config', JSON.stringify(config)) +
        '</main><script src="/static/common/table-filter.js"></script>';
}

let browser;
before(async () => { browser = await chromium.launch({channel: 'chrome'}); });
after(async () => { await browser?.close(); });

async function open(t, rows) {
    const page = await browser.newPage({locale: 'ru-RU', timezoneId: 'Europe/Moscow'});
    page.setDefaultTimeout(5000);
    const errors = [];
    page.on('pageerror', e => errors.push(e.stack));
    t.after(async () => {
        await page.close();
        assert.deepEqual(errors, []);
    });
    await page.route('**/*', route => {
        const {pathname} = new URL(route.request().url());
        if (pathname === '/') return route.fulfill({contentType: 'text/html', body: html()});
        if (/^\/static\/[\w/-]+\.(js|css)$/.test(pathname)) return route.fulfill({path: path.join(root, pathname)});
        if (pathname === '/api/analytics/ephemerides') {
            return route.fulfill({json: {ok: true, rows, current, previous, weeks: [current, previous], today: config.today}});
        }
        return route.abort();
    });
    await page.goto('http://localhost/');
    await page.locator('#e-body tr').first().waitFor();
    return page;
}

const header = (page, id) => page.locator('[data-filter-column="' + id + '"]');
async function cell(page, id, index = 0) {
    const th = header(page, id);
    assert.equal(await th.count(), 1, 'Нет столбца ' + id);
    const tr = index < 0 ? page.locator('.e-totals') : page.locator('#e-body tr').nth(index);
    return tr.locator('td').nth(await th.evaluate(node => node.cellIndex));
}
const textAt = async (page, id, index) => (await cell(page, id, index)).innerText();

// allureid: 05c82e1c-ccc2-464d-81e6-fdfc3ebc279d
test('Итог включает все страницы, разделяет магазины и не повторяет размеры', async t => {
    // Given
    const empty = Array.from({length: 18}, (_, i) =>
        row('Гамма', String(100 + i), null, null, {cartAdds: 0, cartOpens: 0, orderCount: 0, orderCarts: 0}));
    const page = await open(t, [size('S'), ...empty, other(), size('M')]);

    // When
    await page.locator('#e-next-page').click();

    // Then
    assert.equal(await page.locator('#e-page-number').innerText(), '2 / 2');
    assert.equal(await textAt(page, 'current-cartConversion', -1), '16,7%');
    assert.equal(await textAt(page, 'current-orderConversion', -1), '22%');
    assert.equal(await textAt(page, 'stockStatus', -1), '');
    assert.equal(await textAt(page, 'stockEnds', -1), '');
    await page.locator('#e-search').fill('Альфа');
    assert.equal(await textAt(page, 'current-cartConversion', -1), '20%');
    assert.equal(await textAt(page, 'current-orderConversion', -1), '25%');
});

// allureid: a647de28-6c38-4cad-9eab-fc402c2cc0d1
test('Противоречивые данные размеров исключаются только из затронутого итога', () => {
    // Given
    const rows = [size('S'), size('M'), other()];
    rows[1].current.weights.cartAdds = 100;

    // When
    const cart = globalThis.EphemeridesModel.summaryDetails(rows, 'current', 'cartConversion', 'WB');
    const order = globalThis.EphemeridesModel.summaryDetails(rows, 'current', 'orderConversion', 'WB');

    // Then
    assert.equal(cart.value, 10);
    assert.equal(cart.partial, true);
    assert.equal(order.value, 22);
    assert.equal(order.partial, false);
});

// allureid: 5aebd7d2-8ce9-4205-991d-b46bddb58aa5
test('Две недели и остатки различают неполные данные, прочерк и 0%', async t => {
    // Given
    const first = size('M');
    first.current.coverage.cartConversionDetails = {complete: false, known: 1, expected: 3};
    first.current.coverage.orderConversionDetails = {complete: true, known: 3, expected: 3};
    const second = row('Бета', '12', 0, null, {cartAdds: 0, cartOpens: 80, orderCount: 0, orderCarts: 0}, null);

    // When
    const page = await open(t, [first, second]);

    // Then
    assert.equal(await textAt(page, 'stockStatus'), 'short');
    assert.equal(await textAt(page, 'stockEnds'), '03');
    assert.equal(await textAt(page, 'stockStatus', 1), '—');
    assert.match(await (await cell(page, 'stockStatus')).locator('[title]').getAttribute('title'), /1С/);
    assert.equal(await textAt(page, 'previous-cartConversion'), '30%');
    assert.equal(await textAt(page, 'previous-orderConversion'), '40%');
    const cart = await cell(page, 'current-cartConversion');
    assert.match(await cart.innerText(), /20%\*/);
    assert.match(await cart.locator('[title]').first().getAttribute('title'), /корзин.*открыти.*1 из 3/i);
    assert.match(await textAt(page, 'current-cartConversion', -1), /\*/);
    assert.equal(await textAt(page, 'current-orderConversion'), '25%');
    assert.equal(await textAt(page, 'current-cartConversion', 1), '0%');
    assert.equal(await textAt(page, 'current-orderConversion', 1), '—');
});

// allureid: a4bb3f23-23fb-43d9-9e96-64fcb79977a9
test('В CSV сохраняются выбор статуса, сортировка, видимые колонки и недели', async t => {
    // Given
    const third = row('Гамма', '15', 5, null, {cartAdds: 1, cartOpens: 20, orderCount: null, orderCarts: null});
    const page = await open(t, [size('M'), {...size('S'), stockStatus: 'good'}, other(), third]);

    // When
    assert.equal(await header(page, 'stockStatus').count(), 1, 'Нет фильтра статуса');
    await header(page, 'stockStatus').locator('.tf-btn').click();
    await page.locator('.tf-value-item input[value="good"]').uncheck();
    await page.locator('.tf-popover [data-action="ok"]').click();
    await page.locator('[data-sort="current-cartConversion"]').click();
    await page.locator('#e-columns').click();
    await page.locator('[data-section="stock"] summary').click();
    await page.locator('[data-column="stockEnds"]').uncheck();
    await page.locator('#e-columns-done').click();
    const [download] = await Promise.all([page.waitForEvent('download'), page.locator('#e-export').click()]);
    const [labels, ...rows] = fs.readFileSync(await download.path(), 'utf8').trim().split('\r\n')
        .map(line => line.split(';').map(field => field.slice(1, -1)));

    // Then
    assert.equal(rows.length, 3);
    assert.equal(labels.includes('Неделя окончания стока'), false);
    assert.deepEqual(rows.map(r => r[labels.indexOf('Статус стока')]), ['short', 'short', 'short']);
    assert.deepEqual(rows.map(r => r[labels.indexOf('W51 · 2026 · Конверсия в корзину')]), ['5', '10', '20']);
    assert.equal(rows[0][labels.indexOf('W51 · 2026 · Конверсия в заказ')], '');
    assert.equal(rows[0][labels.indexOf('W50 · 2026 · Конверсия в заказ')], '40');
});
