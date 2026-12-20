// node --test tests/web/ozon_stock_table.cjs (Chrome, playwright-core, project Python)
const assert = require('node:assert/strict');
const {test, before, after} = require('node:test');
const {spawn} = require('node:child_process');
const {once} = require('node:events');
const {createInterface} = require('node:readline');
const path = require('node:path');
const {chromium} = require('playwright-core');

const api = '/api/unit-economics-1c/ozon';
const dashboard = '/sales/unit-economics-1c/ozon';
const columnsKey = 'checkstock.unit-economics-ozon.columns.1';
const ordersToday = 29;
const orderTotal = '[data-total-column="' + ordersToday + '"]';
const ids = [18, 19, 20, 21, 22, 25];
const names = ['Всего', 'FBS', 'FBO', 'ФФ', 'Хватит, дней', 'В пути на склады FBO'];
const widths = [75, 65, 65, 65, 90, 125];
const base = [21, 8, 10, 3, 10.5, 7];
const other = [12, 4, 6, 2, 4, 1];
const shown = ['21', '8', '10', '3', '10,5', '7'];
const rows = '#ue1c-product-rows tr';
const group = '.ue1c-group-row th[data-column-group=stock]';
const stockOption = '[data-column-key=stock]';
const toggle = '#ue1c-columns-toggle';
const mode = '#ue1c-ozon-product-filter';
const clean = value => value.replace(/\s+/g, ' ').trim();
const header = index => 'th[data-filter-column="' + index + '"]';
let browser, server, origin, output, report, stopped;

async function command(name) {
    if (name) server.stdin.write(name + '\n');
    const line = await output.next();
    assert.ok(!line.done, 'Локальный сервер завершился до ответа');
    return JSON.parse(line.value);
}

function startServer(extraEnv) {
    return spawn(process.env.CHECKSTOCK_TEST_PYTHON || 'python',
        ['-B', '-u', '-m', 'tests.web.ozon_stock_server'], {
            cwd: path.resolve(__dirname, '../..'), stdio: ['pipe', 'pipe', 'inherit'],
            env: {...process.env, ...extraEnv, CHECKSTOCK_LOG_LEVEL: 'ERROR', PYTHONUTF8: '1'},
        });
}

before(async () => {
    browser = await chromium.launch({channel: 'chrome'});
    server = startServer();
    stopped = once(server, 'exit');
    output = createInterface({input: server.stdout})[Symbol.asyncIterator]();
    origin = (await command()).url;
    const response = await fetch(origin + api + '?period_days=7&stock=in_stock',
        {headers: {Cookie: 'paketa_session=fixture'}});
    assert.equal(response.status, 200);
    report = await response.json();
}, {timeout: 45000});

after(async () => {
    await browser?.close();
    if (server) {
        server.stdin.end();
        assert.equal((await stopped)[0], 0);
    }
});

function item(article = 'X', values = base, demand = 2, changes = {}, store = 'trusthome') {
    const p = structuredClone(report.products[0]);
    p.stock.coverage.dates = Array.from({length: 21}, (_, i) =>
        new Date(Date.UTC(2026, 10, 28 + i)).toISOString().slice(0, 10));
    const [total, fbs, fbo, fulfillment, days, inbound] = values;
    Object.assign(p.stock, {total, fbs, fbo, fulfillment, days, inbound, average_daily_orders: demand,
        orders_21d: demand == null ? null : demand * 21, inbound_partial: inbound == null,
        inbound_state: inbound == null ? 'unavailable' : 'awaiting_acceptance'}, changes);
    p.economics_7d.margin = 20;
    return {...p, id: store + ':' + article, store_slug: store, store_name: store === 'trusthome' ? 'A' : 'B',
        name: 'Товар ' + article, article, is_new: false, calculation_incomplete: false};
}

function paused() {
    return {...item('Z', [0, 0, 0, 0, null, null], null, {coverage: null, fulfillment_locations: []}),
        stock_paused: true};
}

async function open(t, products = [item()], options = {}) {
    const site = options.origin || origin;
    const page = await browser.newPage({locale: 'ru-RU', timezoneId: 'Europe/Moscow',
        viewport: {width: options.width || 1440, height: 800}});
    page.setDefaultTimeout(6000);
    const errors = [], requests = [], full = [];
    page.on('pageerror', e => errors.push(e.stack));
    page.on('console', m => {
        if (m.type() !== 'error' || (options.error && m.text().includes('503'))) return;
        if (!options.expectedStatus || !m.text().includes(String(options.expectedStatus))) errors.push(m.text());
    });
    t.after(async () => {
        await page.close();
        assert.deepEqual(errors, []);
        assert.ok(!requests.some(r => /\/(stocks?|products|metrics)$/.test(r.pathname)), 'Лишняя загрузка списка');
    });
    await page.context().addCookies([{url: site, name: 'paketa_session', value: 'fixture'}]);
    if (options.preferences) await page.addInitScript(([key, prefs]) => {
        if (!localStorage.getItem(key)) localStorage.setItem(key, JSON.stringify(prefs));
    }, [columnsKey, options.preferences]);
    if (options.init) await page.addInitScript(options.init);
    let list = [];
    await page.route('**/*', async route => {
        const request = route.request();
        const url = new URL(request.url());
        if (url.origin !== site) return route.abort();
        const {pathname, searchParams: query} = url;
        if (pathname.startsWith('/static/') || pathname === dashboard || pathname === '/api/ui/templates')
            return route.continue();
        if (pathname === '/api/ui/context') return route.fulfill({json: {
            user: {id: 1, full_name: 'Тест', is_active: true}, economics_preview: true,
            stores: ['trusthome', 'tris'].map((slug, i) => ({slug, name: i ? 'B' : 'A', marketplaces: ['OZON']})),
        }});
        requests.push(url);
        if (pathname === api && !query.has('article')) {
            full.push(request);
            if (options.live || options.liveDetails) return route.continue();
            list = typeof products === 'function' ? products(query) : products;
            const result = {...report, products: list};
            if (options.reply) return options.reply(route, result, full.length, query);
            return route.fulfill({json: result});
        }
        if (options.calculatePrice && pathname === api + '/prices/calculate') {
            const {values, edits} = request.postDataJSON();
            for (const edit of edits) values[edit.field] = edit.value;
            return route.fulfill({json: values});
        }
        if (pathname === api + '/warehouses') return route.fulfill({json: {inbound_complete: true,
            groups: [{group: 'fbo', rows: [], total: {available: 10, orders: {14: 20}, inbound: 99,
                coverage_days_by_period: {14: 7}}}]}});
        if (pathname === api) {
            if (options.liveDetails) {
                options.liveDetails.push(request);
                return route.continue();
            }
            if (options.card) return options.card(route, query.get('article'));
            if (options.detail) await options.detail.promise;
            const product = list.find(p => p.article === query.get('article') && p.store_slug === query.get('store'));
            const detail = options.detailProduct?.(product) || product || report.products[0];
            const stock = {...detail.stock, ...options.detailStock?.(request)};
            const current = {...detail.current_economics, ...options.detailCurrent};
            return route.fulfill({json: {ok: true, product: {...detail, stock, current_economics: current}}});
        }
        if (pathname === api + '/table-version' || pathname === api + '/table-events') {
            if (options.live) return route.continue();
            if (pathname.endsWith('events')) return route.fulfill({status: 204});
            return route.fulfill({body: JSON.stringify(options.meta || null), contentType: 'application/json'});
        }
        return route.fulfill({json: {ok: true, comments: [], items: [], rows: [], orders: [], warehouses: [],
            days: [], products: [], categories: [], related: [], series: []}});
    });
    let network;
    if (options.live) {
        network = await page.context().newCDPSession(page);
        await network.send('Network.enable');
        network.on('Network.eventSourceMessageReceived', e => options.events.push(JSON.parse(e.data)));
    }
    await page.goto(site + dashboard + '?period_days=' + (options.period || 7));
    if (!options.pending) await ready(page);
    return {page, requests, full, network};
}

async function closeCard(page) {
    // Ozon скрывает кнопку. Вызываем штатный обработчик, сохраняя раскладку страницы.
    if (await page.locator('#ue1c-detail.is-open').count()) {
        await page.dispatchEvent('#ue1c-detail-close', 'click');
    }
    await page.locator('#ue1c-detail.is-open').waitFor({state: 'detached'});
}

async function ready(page) {
    await page.locator(rows).first().waitFor();
    await page.locator('#ue1c-products-loading').waitFor({state: 'hidden'});
    await page.locator(header(4) + ' .tf-btn').waitFor({state: 'attached'});
    await closeCard(page);
    assert.equal(await page.locator(stockOption).count(), 1, 'Одна группа остатков в настройках таблицы');
}

async function values(page, selector = rows, indexes = ids) {
    return page.locator(selector).evaluateAll((items, indexes) => {
        const positions = indexes.map(i => document.querySelector('[data-total-column="' + i + '"]')?.cellIndex);
        return items.map(row => positions.map(i => row.cells[i]?.textContent.replace(/\s+/g, ' ').trim()));
    }, indexes);
}

async function totals(page, count, expected) {
    assert.equal(clean(await page.locator('[data-total-column="0"]').textContent()), 'Итого · ' + count);
    assert.deepEqual(await values(page, '#ue1c-totals'), [expected]);
}

async function single(page, expected = shown, total = expected) {
    assert.deepEqual(await values(page), [expected]);
    await totals(page, 1, total);
}

async function cell(page, index, row = 0) {
    const pos = await page.locator('[data-total-column="' + index + '"]').evaluate(el => el.cellIndex);
    return page.locator(rows).nth(row).locator('td').nth(pos);
}

async function hint(page, index, row = 0) {
    const el = await cell(page, index, row);
    return el.evaluate(td => td.title || td.querySelector('[title]')?.title || '');
}

async function switchMode(page, value) {
    await page.selectOption(mode, value);
    await page.locator(mode + ':enabled').waitFor();
    await closeCard(page);
}

async function checkGroup(page) {
    assert.equal(await page.locator(group).count(), 1, 'Одна группа «Остатки» в шапке Ozon');
    assert.equal(clean(await page.locator(group).textContent()), 'Остатки');
    assert.equal(await page.locator(group).getAttribute('colspan'), '6');
    assert.deepEqual(await page.locator('.ue1c-subhead-row [data-column-group=stock]').evaluateAll(headers =>
        headers.map(th => Number(th.dataset.filterColumn))), ids);
    for (const [i, id] of ids.entries()) {
        assert.match(await page.locator(header(id) + ' [data-column-resize]').getAttribute('aria-label'),
            new RegExp('«' + names[i] + '»'));
    }
}

// allureid: 728de512-5b6e-44db-886b-6c5e053e5248
test('В исходной раскладке шесть колонок сразу после текущей экономики', async t => {
    // Given
    const {page} = await open(t);
    // When
    await page.click(toggle);
    // Then
    await checkGroup(page);
    assert.equal(await page.locator(group).evaluate(th => th.previousElementSibling.dataset.columnGroup), 'current');
    assert.equal(await page.locator(stockOption).count(), 1);
    assert.ok(await page.isChecked(stockOption + ' input'));
    await single(page);
    await geometry(page, widths);
});

// allureid: f39d7e35-7f49-413b-8f26-30e1953a0649
test('Одинаковые артикулы в двух магазинах', async t => {
    // Given
    const second = item('X', other, 3, {fulfillment_locations: [{name: 'Восток', quantity: 2}]}, 'tris');
    const {page} = await open(t, [item(), second]);
    // When
    for (const store of ['all', 'trusthome', 'tris', 'all']) {
        await page.selectOption('#ue1c-store-filter', store);
        if (store !== 'all') {
            await page.locator('#ue1c-detail.is-open .oz-warehouse-total').filter({hasText: '99'}).waitFor();
            assert.match(await page.innerText('#ue1c-drawer-meta'), store === 'trusthome' ? /^A / : /^B /);
        }
        // Then
        if (store === 'all') {
            assert.deepEqual(await values(page), [shown, other.map(String)]);
            await totals(page, 2, ['33', '12', '16', '5', '6,6', '8']);
        } else {
            await single(page, store === 'trusthome' ? shown : other.map(String));
        }
        const stores = store === 'all' ? ['trusthome', 'tris'] : [store];
        for (const [row, slug] of stores.entries()) {
            const ff = await hint(page, 21, row);
            assert.match(ff, slug === 'tris' ? /Восток.*2/ : /Север.*1[\s\S]*Юг.*2/);
            assert.doesNotMatch(ff, slug === 'tris' ? /Север|Юг/ : /Восток/);
            assert.match(await hint(page, 22, row), slug === 'tris' ? /63/ : /42/);
        }
        await closeCard(page);
    }
});

// allureid: fe297221-ab7d-4fe2-8035-1423afe3dce0
test('Неизвестный FBS и дробные дни', async t => {
    // Given
    const x = item('X', [13, null, 10, 3, 6.07, 7], 45 / 21);
    // When
    const {page} = await open(t, [x]);
    // Then
    await single(page, ['13', '—', '10', '3', '6,07', '7']);
});

// allureid: 65acc7da-4117-444f-a74a-817e99530fd7
test('Полное окно без заказов и поставок', async t => {
    // Given
    const {page} = await open(t, [item('X', [3, 0, 0, 3, 0, 0], 0)]);
    // When
    const title = await hint(page, 22);
    // Then
    assert.deepEqual(await values(page), [['3', '0', '0', '3', '0', '0']]);
    assert.match(title, /21/);
    assert.match(title, /0 шт/);
    assert.doesNotMatch(title, /пропуск/i);
});

// allureid: 1565aa54-1f45-485e-abb9-77d0d5c865de
test('Поставка без известного запаса', async t => {
    // Given
    const {page} = await open(t, q => q.get('stock') === 'all'
        ? [item('X', [null, null, null, null, null, 7], 2, {fulfillment_locations: []})] : [item('Y')]);
    // When
    await switchMode(page, 'all');
    // Then
    await single(page, ['—', '—', '—', '—', '—', '7']);
    assert.match(await hint(page, 25), /не принят.*FBO/);
});

// allureid: 8d3bbf55-189d-41ba-afdc-7c821aad3cc2
test('Приостановка сохраняет четыре нуля и два прочерка', async t => {
    // Given
    const {page} = await open(t, q => ({in_stock: [item()], out_of_stock: [paused()],
        all: [item(), paused()]})[q.get('stock')]);
    // When
    for (const filter of ['out_of_stock', 'all']) {
        await switchMode(page, filter);
        // Then
        assert.deepEqual(await values(page, '[data-product-id="trusthome:Z"]'), [['0', '0', '0', '0', '—', '—']]);
        const row = filter === 'all' ? 1 : 0;
        assert.doesNotMatch(await hint(page, 22, row), /\b0 шт/);
        assert.doesNotMatch(await hint(page, 25, row), /≥|\d/);
        await page.click('[data-product-open="trusthome:Z"]');
        await page.locator('#ue1c-ozon-stock-pause').waitFor();
        assert.ok(await page.isHidden('#ue1c-detail .ue1c-calculator-tools'));
        await closeCard(page);
    }
    await switchMode(page, 'in_stock');
    await single(page);
});

// allureid: 2b098c55-6cd4-4495-8183-da1017a32a91
test('Разбивка ФФ экранирована и не подменяет сумму', async t => {
    // Given
    const name = '<b>Север</b> & "Юг"';
    const {page} = await open(t, [
        item('X', base, 2, {fulfillment_locations: [{name, quantity: 2}]}),
        item('Y', [22, 8, 10, 4, 11, 7], 2, {fulfillment_locations: []}),
    ]);
    // When
    await page.fill('#ue1c-search', 'X');
    await closeCard(page);
    // Then
    await single(page);
    const ff = await cell(page, 21);
    assert.ok((await hint(page, 21)).includes(name));
    assert.match(await hint(page, 21), /2/);
    assert.equal(await ff.locator('b').count(), 0);
    assert.deepEqual(await ff.locator('span').evaluate(s => s.getAttributeNames().sort()), ['class', 'title']);
    await page.fill('#ue1c-search', 'Y');
    await single(page, ['22', '8', '10', '4', '11', '7']);
    assert.equal(await hint(page, 21), '');
});

// allureid: c83d9332-7fba-4588-9156-410c66b69d8e
test('В подсказке виден пропущенный день без ложного нулевого спроса', async t => {
    // Given
    const x = item('X', [21, 8, 10, 3, null, 7], null);
    Object.assign(x.stock.coverage, {complete: false, days: 20, missing_dates: ['2026-12-10']});
    x.stock.coverage.dates = x.stock.coverage.dates.filter(day => day !== '2026-12-10');
    // When
    const {page} = await open(t, [x]);
    // Then
    await single(page, ['21', '8', '10', '3', '—', '7']);
    const title = await hint(page, 22);
    assert.match(title, /20 из 21/);
    assert.match(title, /10\.12\.2026/);
    assert.doesNotMatch(title, /\b0 шт/);
});

// allureid: 2599ceb4-10ea-4122-a762-701b234b3278
test('Известная часть поставки сохраняется при открытии карточки', async t => {
    // Given
    const {page} = await open(t, [item('X', base, 2, {inbound_partial: true}), item('Y')]);
    // When
    await page.click('[data-product-open="trusthome:X"]');
    await page.locator('#ue1c-detail.is-open .oz-warehouse-total').filter({hasText: '99'}).waitFor();
    await closeCard(page);
    // Then
    assert.deepEqual(await values(page), [[...shown.slice(0, 5), '≥ 7'], shown]);
    for (const row of [0, 1]) assert.match(await hint(page, 25, row), /не принят.*FBO/);
    await totals(page, 2, ['42', '16', '20', '6', '10,5', '≥ 14']);
});

// allureid: f4ab55e8-13b6-470a-8161-4f7d8c7ef0b7
test('Нет свежей поставки', async t => {
    // Given
    const x = item('X', [21, 8, 10, 3, 10.5, null]);
    // When
    const {page} = await open(t, [x]);
    // Then
    await single(page, [...shown.slice(0, 5), '—']);
    assert.match(await hint(page, 25), /Нет полного свежего снимка/);
});

async function menu(page, index) {
    await closeCard(page);
    const button = page.locator(header(index) + ' .tf-btn');
    await button.evaluate(el => el.scrollIntoView({inline: 'center', block: 'nearest'}));
    await button.click();
    await page.locator('.tf-popover:visible').waitFor();
}

async function filter(page, index, keep) {
    await menu(page, index);
    const popup = page.locator('.tf-popover:visible');
    await popup.locator(keep ? '[data-action=reset]' : '[data-action=select-all]').click();
    for (const value of keep || []) await popup.locator('.tf-value-item input[value="' + value + '"]').check();
    await popup.locator('[data-action=ok]').click();
    await closeCard(page);
}

const articles = page => page.locator(rows).evaluateAll(lines => lines.map(tr => tr.dataset.productId.split(':')[1]));

for (const [index, first, second, rate, rate2, expected, sum] of [
    // allureid: 4e9f66b8-89fb-4e30-8312-0ae0a9b17fb9
    [18, [2,1,1,0,0.5,9], [10,0,1,9,0.25,3], 4, 40, '2 1 1 0 0,5 9', '12 1 2 9 0,27 12'],
    // allureid: 8554861b-ce0d-41e7-9614-c6d1f532e068
    [19, [17,2,12,3,8.5,6], [12,10,1,1,4,4], 2, 3, '17 2 12 3 8,5 6', '29 12 13 4 5,8 10'],
    // allureid: 1bb9e699-155c-416f-90b2-99074691a2d9
    [20, [17,12,2,3,8.5,6], [12,1,10,1,4,4], 2, 3, '17 12 2 3 8,5 6', '29 13 12 4 5,8 10'],
    // allureid: 207b0ee6-39ea-4d3c-9acf-ea802efb2199
    [21, [18,4,12,2,6,6], [14,3,1,10,3.5,5], 3, 4, '18 4 12 2 6 6', '32 7 13 12 4,57 11'],
    // allureid: 2dece2a1-5186-4b6a-9ce6-d8d94745a9db
    [22, [9,2,1,6,2.25,8], base, 4, 2, '9 2 1 6 2,25 8', '30 10 11 9 5 15'],
    // allureid: 95c5fcfe-90ce-43a5-b23f-b39ac01c60c8
    [25, [16,6,5,5,8,2], [9,3,4,2,3,10], 2, 3, '16 6 5 5 8 ≥2', '25 9 9 7 5 ≥12'],
]) {
    test('Числовая сортировка, отбор и сброс — ' + names[ids.indexOf(index)], async t => {
        // Given
        const format = line => line.split(' ').map(value => value.replace('≥', '≥ '));
        const {page} = await open(t, [item('X', first, rate, {inbound_partial: index === 25}), item('Y', second, rate2)]);
        // When
        for (const dir of ['asc', 'desc']) {
            await menu(page, index);
            await page.click('.tf-sort-btn[data-dir=' + dir + ']');
            // Then
            assert.deepEqual(await articles(page), dir === 'asc' ? ['X', 'Y'] : ['Y', 'X']);
            const pair = [format(expected)[ids.indexOf(index)], index === 22 ? '10,5' : '10'];
            assert.deepEqual((await values(page, rows, [index])).flat(), dir === 'asc' ? pair : pair.reverse());
            await totals(page, 2, format(sum));
        }
        await filter(page, index, [first[ids.indexOf(index)]]);
        assert.deepEqual(await articles(page), ['X']);
        await single(page, format(expected));
        await filter(page, index);
        assert.deepEqual((await articles(page)).sort(), ['X', 'Y']);
        await totals(page, 2, format(sum));
    });
}

// allureid: cf866748-c3e1-4aee-9d2d-390b5cc627de
test('Прочерк и ноль отбираются раздельно', async t => {
    // Given
    const {page} = await open(t, [item('X', [0,0,null,null,0,7]), item('Y', [13,null,10,3,6.5,7]), item('Z')]);
    await switchMode(page, 'all');
    // When
    for (const [value, article, expected] of [['0', 'X', ['0','0','—','—','0','7']],
        ['—', 'Y', ['13','—','10','3','6,5','7']], ['8', 'Z', shown]]) {
        await filter(page, 19, [value]);
        // Then
        assert.deepEqual(await articles(page), [article]);
        await single(page, expected);
    }
    await filter(page, 19);
    await totals(page, 3, ['34','8','20','6','5,67','21']);
});

// allureid: 40e56a5d-4065-4827-9fa6-1ec93fd4e6e6
test('Итоги по всему отбору на двух страницах', async t => {
    // Given
    const items = Array.from({length: 20}, (_, i) => item('A' + String(i + 1).padStart(2, '0')));
    const {page} = await open(t, [...items, item('B01', other, 3, {inbound_partial: true}),
        item('C01', [90,60,20,10,45,99])]);
    // When
    await page.selectOption('#ue1c-page-size', '20');
    await filter(page, 19, [8, 4]);
    await menu(page, 19);
    await page.click('.tf-sort-btn[data-dir=desc]');
    // Then
    for (const n of [1, 2, 1]) {
        if (n === 2 || (await articles(page)).length === 1) await page.click('[data-page="' + n + '"]');
        assert.deepEqual(await articles(page), n === 1 ? items.map(p => p.article) : ['B01']);
        if (n === 2) assert.equal((await values(page))[0][5], '≥ 1');
        await totals(page, 21, ['432','164','206','62','10,05','≥ 141']);
    }
});

// allureid: f7fc5bfb-0d33-474c-b5cc-691556e63d71
test('Запас и спрос для срока берутся из одних строк', async t => {
    // Given
    const {page} = await open(t, [item(), item('Y', [6,null,4,2,null,null], null,
        {coverage: {days: 20, expected_days: 21, complete: false, missing_dates: ['2026-12-10']}}),
        item('Z', [null,null,null,null,null,1], 3)]);
    // When
    await switchMode(page, 'all');
    // Then
    assert.deepEqual(await values(page, rows, [22]), [['10,5'], ['—'], ['—']]);
    await totals(page, 3, ['27','8','14','5','10,5','≥ 8']);
});

// allureid: bc70c3b3-49b4-4476-a304-c75c7bd96f20
test('При нулевом спросе срок в строке 0, в итоге прочерк', async t => {
    // Given
    const x = item('X', [3,0,0,3,0,0], 0);
    // When
    const {page} = await open(t, [x]);
    // Then
    await single(page, ['3','0','0','3','0','0'], ['3','0','0','3','—','0']);
});

// allureid: 3b150818-271d-4a27-907e-836b2a34e324
test('Все количества неизвестны', async t => {
    // Given
    const {page} = await open(t, [item('U', Array(6).fill(null), null,
        {fulfillment_locations: [], coverage: {complete: false, days: 0, expected_days: 21}})]);
    // When
    await switchMode(page, 'all');
    // Then
    await single(page, Array(6).fill('—'));
    assert.ok(await page.isHidden('#ue1c-empty'));
});

async function geometry(page, units, extra = {}) {
    const data = await page.evaluate(({ids, group, extra}) => {
        const table = document.querySelector('#ue1c-table');
        const wrap = table.parentElement;
        const bounds = node => node.getBoundingClientRect();
        const scale = bounds(table).width / Number(table.dataset.columnUnits);
        const headers = ids.map(id => table.querySelector('[data-filter-column="' + id + '"]'));
        const block = bounds(table.querySelector(group));
        const first = bounds(headers[0]), last = bounds(headers.at(-1));
        const result = {aligned: Math.abs(first.left - block.left) < 1 && Math.abs(last.right - block.right) < 1,
            scale, unit: parseFloat(getComputedStyle(table).minWidth) / Number(table.dataset.columnUnits)};
        result.columns = [...ids, ...Object.keys(extra)].map(id => {
            const th = table.querySelector('[data-filter-column="' + id + '"]');
            const total = table.querySelector('[data-total-column="' + id + '"]');
            const rect = bounds(th);
            const cells = [total, table.tBodies[0].rows[0].cells[total.cellIndex],
                table.tBodies[0].rows[table.tBodies[0].rows.length - 1].cells[total.cellIndex]];
            return {units: Math.round(rect.width / scale),
                aligned: cells.every(td => Math.abs(bounds(td).left - rect.left) < 1 &&
                    Math.abs(bounds(td).right - rect.right) < 1), readable: cells.every(td => td.scrollWidth <= td.clientWidth + 1)};
        });
        result.pinned = Math.abs(bounds(table.tBodies[0].rows[0].cells[0]).left - bounds(wrap).left) < 3;
        return result;
    }, {ids, group, extra});
    assert.ok(data.aligned && data.pinned, JSON.stringify(data));
    assert.ok(Math.abs(data.unit - Math.min(0.84, Math.max(0.62, page.viewportSize().width * 0.00049))) < 0.001);
    for (const [i, expected] of [...units, ...Object.values(extra)].entries()) {
        const c = data.columns[i];
        assert.ok(c.aligned && Math.abs(c.units - expected) <= 1, JSON.stringify(c));
        if (i < ids.length) assert.ok(c.readable, JSON.stringify(c));
    }
}

async function checkSellerPriceArrow(page) {
    const row = page.locator('.ozon-seller-heading');
    const arrow = row.getByRole('button', {name: 'Цены в кабинете Ozon'});
    const price = row.getByRole('spinbutton', {name: 'Цена с акцией'});
    const limits = page.locator('#ozon-price-limits');
    const [help, button, field, above] = await Promise.all([
        row.locator('[data-ozon-help-toggle]').boundingBox(), arrow.boundingBox(), price.boundingBox(),
        page.locator('[data-ozon-price-input="base_price"]').boundingBox(),
    ]);
    assert.ok(help.x + help.width <= button.x && button.x + button.width <= field.x &&
        button.y < field.y + field.height && button.y + button.height > field.y,
        'Стрелка должна быть между подсказкой и полем «Цена с акц.»');
    assert.ok(Math.abs(field.x - above.x) < 1 && Math.abs(field.width - above.width) < 1,
        'Поля цен выровнены');
    await price.fill('135');
    await row.locator('input[aria-busy]').waitFor({state: 'hidden'});
    await arrow.click();
    assert.equal(await arrow.getAttribute('aria-expanded'), 'true');
    await limits.locator('[data-live-minimum]').filter({hasText: '110'}).waitFor();
    await arrow.press('Enter');
    assert.equal(await arrow.getAttribute('aria-expanded'), 'false');
    assert.ok(await limits.isHidden());
    assert.equal(await price.inputValue(), '135');
}

async function checkMarginAndDrr(page) {
    const calculator = page.locator('#ue1c-detail .ozon-profit');
    const fields = [
        calculator.getByRole('spinbutton', {name: 'Маржа, %', exact: true}),
        calculator.locator('[data-ozon-scenario-input="buyout_percent"]'),
        calculator.locator('[data-ozon-margin-input]'),
        calculator.getByRole('spinbutton', {name: 'Общий ДРР %', exact: true}),
        calculator.locator('[data-ozon-roi-input]'),
    ];
    assert.deepEqual(await Promise.all(fields.map(field => field.isEditable())),
        [false, true, false, true, false], 'Маржа, прибыль и ROI только для чтения, выкуп и общий ДРР доступны для ввода');
    const [margin, buyout, profit, drr, roi] = await Promise.all(fields.map(field => field.boundingBox()));
    const [profitStyle, roiStyle] = await Promise.all(['margin', 'roi'].map(name =>
        calculator.locator('[data-ozon-result="' + name + '"]').evaluate(row => ({
            size: parseFloat(getComputedStyle(row.querySelector('input')).fontSize),
            weight: Number(getComputedStyle(row.querySelector('span')).fontWeight),
            background: getComputedStyle(row).backgroundColor,
        }))));
    assert.ok(profitStyle.size >= roiStyle.size + 2, 'Сумма чистой прибыли крупнее ROI');
    assert.ok(profitStyle.weight > roiStyle.weight, 'Подпись чистой прибыли выделена жирным');
    assert.notEqual(profitStyle.background, roiStyle.background, 'Строка чистой прибыли выделена фоном');
    assert.ok(profit.width >= 80, 'Для суммы со знаком, рублями и копейками достаточно места');
    assert.ok(margin.y < buyout.y && Math.abs(margin.x - buyout.x) < 1,
        'Маржа в процентах над процентом выкупа');
    assert.ok(drr.x > buyout.x + buyout.width && profit.y < drr.y && drr.y < roi.y,
        'Общий ДРР между чистой прибылью и ROI');
    const [drrRow, roiRow] = await Promise.all([
        calculator.locator('[data-ozon-result="total_drr"]').boundingBox(),
        calculator.locator('[data-ozon-result="roi"]').boundingBox(),
    ]);
    assert.ok(Math.abs(drrRow.height - roiRow.height) < 1, 'Подпись ДРР не сдвигает строку ROI');
}

async function checkDrawerTools(page) {
    const link = page.locator('#ue1c-drawer-product-link');
    const tools = page.locator('#ue1c-detail .ue1c-calculator-tools');
    const title = page.locator('#ue1c-calculator-title');
    await page.locator('#ue1c-detail .ozon-profit').waitFor();
    assert.equal(await tools.count(), 1);
    assert.equal(await link.getAttribute('href'), 'https://www.ozon.ru/product/123456789/');
    const [a, b, heading] = await Promise.all([link.boundingBox(), tools.boundingBox(), title.boundingBox()]);
    assert.ok(b.x >= a.x + a.width && b.y < a.y + a.height && b.y + b.height > a.y,
        'Управление расчётом справа от ссылки Ozon');
    assert.ok(heading.y >= b.y + b.height, 'Заголовок остаётся над полями калькулятора');
    assert.equal(await title.innerText(), 'Расчёт чистой прибыли');
    await checkMarginAndDrr(page);
    await checkSellerPriceArrow(page);
    const mode = tools.getByRole('switch');
    await mode.focus();
    await page.keyboard.press('Space');
    assert.ok(await mode.isChecked());
    await page.locator('#ue1c-calculator-inputs.is-expanded').waitFor();
    await checkMarginAndDrr(page);
    await tools.locator('label').click();
    assert.ok(!await mode.isChecked());
    const help = tools.locator('summary');
    await help.click();
    const formula = tools.locator('details > div');
    assert.match(await formula.innerText(), /комиссия Ozon/);
    const popup = await formula.boundingBox();
    assert.ok(popup.x >= 0 && popup.x + popup.width <= page.viewportSize().width);
    assert.ok(await formula.evaluate(el => {
        const range = document.createRange();
        range.selectNodeContents(el);
        return [...range.getClientRects()].every(line =>
            el.contains(document.elementFromPoint(line.left + 2, line.top + line.height / 2)));
    }), 'Все строки формулы видны поверх калькулятора');
    await help.click();
    const price = page.locator('[data-ozon-price-input="base_price"]');
    const initial = await price.inputValue();
    await price.fill('1234.50');
    await tools.getByRole('button', {name: 'Сбросить'}).click();
    assert.equal(await price.inputValue(), initial);
    await checkMarginAndDrr(page);
}

async function checkCompactToolbar(page) {
    const toolbar = page.locator('.ue1c-toolbar');
    const box = await toolbar.boundingBox();
    assert.ok(box.height <= 22, 'Высота панели поиска и дат ' + box.height + ' px, ожидается до 22 px');
    const dates = toolbar.locator('.report-date input[type=text]');
    assert.equal(await dates.count(), 2);
    for (const date of await dates.all()) {
        assert.match(await date.inputValue(), /^\d{2}\.\d{2}\.\d{4}$/);
        assert.ok(await date.evaluate(input => input.scrollWidth <= input.clientWidth), 'Дата видна целиком');
    }
    const calendars = toolbar.locator('.report-date button');
    assert.equal(await calendars.count(), 2);
    for (const button of await calendars.all()) await button.click({trial: true});
}

async function checkCompactHeader(page) {
    const header = await page.locator('#ue1c-table thead').evaluate(head => {
        const rect = head.getBoundingClientRect();
        const wrap = head.closest('.ue1c-table-wrap').getBoundingClientRect();
        const clipped = [...head.querySelectorAll('.tf-th-label, .tf-btn, .ue1c-header-help')].filter(el => {
            const cell = el.closest('th').getBoundingClientRect();
            const box = el.getBoundingClientRect();
            return !box.height || box.top < cell.top - 1 || box.bottom > cell.bottom + 1;
        });
        return {height: rect.height, offset: rect.top - wrap.top, clipped: clipped.length};
    });
    assert.ok(header.height <= 68, 'Высота шапки с итогом ' + header.height + ' px, ожидается до 68 px');
    assert.ok(Math.abs(header.offset) < 3, 'Шапка закреплена при прокрутке');
    assert.equal(header.clipped, 0, 'Заголовки, подсказки и фильтры помещаются в ячейках');
    const titles = await page.locator('#ue1c-table thead abbr').evaluateAll(labels =>
        labels.map(el => [el.textContent.trim(), el.title]));
    assert.deepEqual(titles, [
        ['Сток до', 'Сток закончится'], ['Код', 'Код товара'],
        ['Факт пр. нед.', 'Факт прош. недели'], ['План пр. нед.', 'План прош. недели'],
        ['ДРР с вык., %', 'ДРР с выкупом, %'],
    ]);
}

async function prefs(page) {
    return page.evaluate(key => JSON.parse(localStorage.getItem(key)), columnsKey);
}

// allureid: 15c3d40b-a2fb-4e3d-96c4-6516528f63af
test('Старая раскладка без stock', async t => {
    // Given
    const preferences = {order: ['product','current','comments','actual','tag','newness','advertising'],
        hidden: ['tag'], widths: {4: 160}};
    const {page} = await open(t, [item()], {preferences});
    // When
    for (const reload of [false, true]) {
        if (reload) { await page.reload(); await ready(page); }
        await page.click(toggle);
        // Then
        assert.deepEqual(await page.locator('#ue1c-column-list [data-column-key]').evaluateAll(els =>
            els.map(el => el.dataset.columnKey)), [...preferences.order, 'stock']);
        assert.ok(await page.isChecked(stockOption + ' input'));
        assert.ok(!await page.isChecked('[data-column-key=tag] input'));
        const visible = preferences.order.filter(key => !preferences.hidden.includes(key));
        assert.deepEqual(await page.locator('.ue1c-group-row th').evaluateAll(headers =>
            headers.map(h => h.dataset.columnGroup)), [...visible, 'stock']);
        await single(page);
        await geometry(page, widths, {4: 160});
    }
});

// allureid: fd8e1031-39ee-4c22-9b88-99657ade0176
test('Скрытие и возврат группы с клавиатуры', async t => {
    // Given
    const {page} = await open(t, [item()], {preferences: {widths: {19: 110}}});
    const savedWidths = [75, 110, 65, 65, 90, 125];
    await geometry(page, savedWidths);
    // When
    await page.click(toggle);
    await page.uncheck(stockOption + ' input');
    await page.click(toggle);
    for (const reload of [false, true]) {
        if (reload) { await page.reload(); await ready(page); }
        // Then
        assert.equal(await page.locator('#ue1c-table [data-column-group=stock]').count(), 0);
        assert.equal(await page.locator(rows + ' td').count(), await page.locator('#ue1c-totals th').count());
    }
    await page.click(toggle);
    await page.locator(stockOption + ' input').focus();
    await page.keyboard.press('Shift+Tab');
    await page.keyboard.press('Tab');
    assert.ok(await page.locator(stockOption + ' input').evaluate(el => el === document.activeElement));
    await page.keyboard.press('Space');
    await page.click(toggle);
    await page.reload();
    await ready(page);
    await checkGroup(page);
    assert.ok(await page.isChecked(stockOption + ' input'));
    await geometry(page, savedWidths);
    await single(page);
});

// allureid: 44d7f82b-2737-4807-bf27-5b979aa894b7
test('Порядок и ширины после перетаскивания и стрелок', async t => {
    // Given
    const {page} = await open(t, [item()], {preferences: {hidden: ['tag'], widths: {4: 140}}});
    // When
    await page.click(toggle);
    await page.click(stockOption + ' [data-column-move=up]');
    await page.click(toggle);
    const handle = page.locator('[data-column-resize="18"]');
    await handle.scrollIntoViewIfNeeded();
    const box = await handle.boundingBox();
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await page.mouse.down();
    await page.mouse.move(box.x + box.width / 2 + 30, box.y + box.height / 2, {steps: 4});
    await page.mouse.up();
    const last = page.locator('[data-column-resize="25"]');
    await last.press('ArrowRight');
    await last.press('ArrowRight');
    const saved = await prefs(page);
    // Then
    assert.ok(saved.widths[18] > 75 && saved.widths[25] > 125);
    await page.reload();
    await ready(page);
    assert.deepEqual(await prefs(page), saved);
    assert.equal(await page.locator(group).evaluate(th => th.nextElementSibling.dataset.columnGroup), 'current');
    assert.equal(await page.locator('.ue1c-group-row [data-column-group=tag]').count(), 0);
    await geometry(page, [saved.widths[18],65,65,65,90,saved.widths[25]], {4: 140});
    await single(page);
});

for (const width of [
    // allureid: 43ea84a0-fd44-43c9-89e2-b2b53ae6532a
    1280,
    // allureid: d87adb5e-d9e1-4b9c-bdde-81537288e26b
    1920,
]) {
    test('Прокрутка с карточкой и без неё при ширине ' + width, async t => {
        // Given
        const x = item('X', [...base.slice(0, 5), 12345]);
        x.economics_7d.turnover = 9999;
        x.marketplace = 'OZON';
        x.mp_sku = '123456789';
        const {page} = await open(t, [x, ...Array.from({length: 49}, (_, i) => item('Y' + i, other, 3))], {width});
        await page.route(url => url.pathname === api + '/prices/calculate', route => {
            const {values, edits} = route.request().postDataJSON();
            for (const edit of edits) values[edit.field] = edit.value;
            return route.fulfill({json: values});
        });
        await page.route(url => url.pathname === api + '/prices/limits', route =>
            route.fulfill({json: {price: 160, min_price: 110, currency: 'RUB'}}));
        await page.selectOption('#ue1c-page-size', '50');
        assert.equal(await page.locator(rows).count(), 50);
        // When
        for (const opened of [false, true]) {
            if (opened) await page.click('[data-product-open="trusthome:X"]');
            assert.equal(await page.locator('#ue1c-detail.is-open').count(), Number(opened));
            await page.locator('#ue1c-table-wrap').evaluate(el => el.scrollTo(el.scrollWidth, el.scrollHeight));
            await page.evaluate(() => Promise.all(document.getAnimations().filter(a =>
                a.effect.getTiming().iterations === 1).map(a => a.finished.catch(() => {}))));
            // Then
            await geometry(page, widths, {[ordersToday]: 94});
            await checkCompactHeader(page);
            await checkCompactToolbar(page);
            if (opened) await checkDrawerTools(page);
            for (const index of ids) {
                const visible = await page.locator(header(index)).evaluate(th => {
                    th.scrollIntoView({block: 'nearest', inline: 'end'});
                    const bounds = th.getBoundingClientRect();
                    const wrap = th.closest('.ue1c-table-wrap').getBoundingClientRect();
                    const pinned = document.querySelector('th[data-filter-column="0"]').getBoundingClientRect();
                    return bounds.left >= pinned.right - 1 && bounds.right <= wrap.right + 1;
                });
                assert.ok(visible, 'Колонка ' + index);
            }
            await page.locator('#ue1c-table-wrap').evaluate(el => el.scrollTo(el.scrollWidth, 0));
            assert.equal((await values(page))[0][5], '12 345');
            assert.equal((await values(page, '#ue1c-totals'))[0][5], '12 394');
        }
        await closeCard(page);
        await geometry(page, widths);
        assert.deepEqual((await values(page))[0], [...shown.slice(0, 5), '12 345']);
    });
}

// allureid: 1e233fde-0a4d-4bd4-b513-ac38625fde5a
test('Строки готовы до ответа карточки и не зависят от её складов', async t => {
    // Given
    const list = Promise.withResolvers(), detail = Promise.withResolvers();
    const products = [withOrders('X', 10), item('X', other, 3, {}, 'tris')];
    Object.assign(products[0].current_economics, {turnover: 1000, margin: 20, roi: 9});
    Object.assign(products[1].current_economics, {net_orders_count: 2, turnover: 200});
    for (const product of products) delete product.history;
    const {page, requests, full} = await open(t, products, {pending: true, detail,
        detailStock: () => ({inbound: 11}), detailCurrent: {net_orders_count: 5, turnover: 500, margin: 7, roi: 5},
        reply: async (route, json) => { await list.promise; await route.fulfill({json}); }});
    async function checkRows() {
        assert.deepEqual(await values(page), [shown, other.map(String)]);
        await totals(page, 2, ['33','12','16','5','6,6','8']);
        await assertOrders(page, ['10', '2'], '12');
        assert.deepEqual(await values(page, rows, [26]), [['1 000,00 ₽'], ['200,00 ₽']]);
        assert.deepEqual(await values(page, '#ue1c-totals', [26]), [['1 200,00 ₽']]);
        assert.deepEqual((await values(page, rows, [2, 3]))[0], ['20,00 ₽', '9%']);
    }
    // When
    await page.locator('#ue1c-products-loading').waitFor();
    assert.equal(await page.locator(rows).count(), 0);
    assert.ok(await page.isHidden('#ue1c-products-error') && await page.isHidden('#ue1c-empty'));
    const addressed = page.waitForRequest(r => r.url().includes(api + '?') && r.url().includes('article='));
    list.resolve();
    assert.deepEqual(Object.fromEntries(new URL((await addressed).url()).searchParams),
        {store: 'trusthome', article: 'X', stock: 'all', period_days: '7'});
    // Then
    await checkRows();
    assert.ok(await page.isHidden('#ue1c-detail .ue1c-calculator-tools'));
    const warehouse = page.waitForResponse(r => r.url().includes(api + '/warehouses'));
    detail.resolve();
    await warehouse;
    await page.locator('.oz-warehouse-total').filter({hasText: '99'}).waitFor();
    await page.fill('#ue1c-search', 'X');
    await checkRows();
    await closeCard(page);
    const start = requests.length;
    await page.click(toggle);
    await page.uncheck(stockOption + ' input');
    await page.check(stockOption + ' input');
    await checkRows();
    assert.equal(full.length, 1);
    for (const path of [api, api + '/warehouses']) {
        const addresses = requests.filter(u => u.pathname === path && u.searchParams.has('article'));
        assert.deepEqual(addresses.map(u => [u.searchParams.get('store'), u.searchParams.get('article')]),
            [['trusthome','X']]);
    }
    assert.ok(!requests.slice(start).some(u => u.searchParams.has('article') || /warehouses|stock/.test(u.pathname)));
});

// allureid: b6fb5b8e-8bdf-4c05-9716-7ec108eeac1d
test('Пустой ответ и возврат к списку', async t => {
    // Given
    const {page} = await open(t, q => q.get('stock') === 'out_of_stock' ? [] : [item()]);
    // When
    await page.selectOption(mode, 'out_of_stock');
    await page.locator('#ue1c-empty').waitFor();
    // Then
    assert.equal(await page.locator(rows).count(), 0);
    assert.equal(await page.locator('#ue1c-detail.is-open').count(), 0);
    assert.ok(await page.isHidden('#ue1c-products-loading'));
    assert.equal(clean(await page.innerText('#ue1c-empty')), 'Ничего не найдено. Измените поиск или фильтр.');
    assert.ok(await page.isHidden('#ue1c-products-error'));
    await totals(page, 0, Array(6).fill('—'));
    await switchMode(page, 'in_stock');
    await checkGroup(page);
    await single(page);
});

// allureid: c86ed5ab-485c-49f9-8615-9fa75026d4f8
test('Повтор после 503 с тем же периодом и режимом', async t => {
    // Given
    const retry = Promise.withResolvers();
    const {page, full} = await open(t, [item()], {pending: true, error: true, period: 14,
        reply: async (route, result, count) => {
            if (count === 1) return route.fulfill({status: 503, headers: {'Retry-After': '1'},
                json: {detail: 'report_temporarily_unavailable'}});
            await retry.promise;
            return route.fulfill({json: {...result, period_days: 14, period_from: '2026-12-04'}});
        }});
    // When
    await page.locator('#ue1c-products-error').waitFor();
    assert.match(await page.textContent('#ue1c-products-error'), /Не удалось загрузить данные Ozon/);
    assert.ok(await page.isHidden('#ue1c-empty'));
    await page.click('#ue1c-products-retry');
    await page.locator('#ue1c-products-loading').waitFor();
    retry.resolve();
    await ready(page);
    // Then
    assert.deepEqual(full.map(r => Object.fromEntries(new URL(r.url()).searchParams)),
        Array(2).fill({stock: 'in_stock', period_days: '14'}));
    assert.ok(await page.isHidden('#ue1c-products-error'));
    await checkGroup(page);
    await single(page);
});

// allureid: cda7fdfd-484a-48e2-9411-aa847671d4bc
test('Три серверных режима и три отбора рабочих товаров', async t => {
    // Given
    const active = [5,8,13].map((n, i) => item('ABC'[i], [n,0,n,0,n/2,0]));
    active[0].calculation_incomplete = true;
    active[1].is_new = true;
    active[2].economics_7d.margin = -1;
    const {page, full} = await open(t, q => ({out_of_stock: [paused()], all: [...active, paused()]})[q.get('stock')] || active);
    // When
    for (const [status, expected, total] of [['in_stock','ABC',26], ['out_of_stock','Z',0], ['all','ABCZ',26],
        ['incomplete','A',5], ['new','B',8], ['negative','C',13]]) {
        if (status !== 'in_stock') await switchMode(page, status);
        // Then
        assert.deepEqual((await articles(page)).sort(), [...expected]);
        assert.equal(await page.textContent('[data-total-column="18"]'), String(total));
        assert.equal(await page.locator(group).count(), 1);
    }
    assert.deepEqual(full.map(r => new URL(r.url()).searchParams.get('stock')), ['in_stock','out_of_stock','all','working']);
});

// allureid: 3eecd8e2-b92b-451c-a4df-c9382c853487
test('Свой период и 14 дней не меняют окно заказов', async t => {
    // Given
    const {page, full} = await open(t, [item()], {reply: (route, result, n, query) => {
        const custom = query.has('date_from');
        const days = custom ? 3 : Number(query.get('period_days'));
        result.products[0].economics_7d.turnover = days * 100;
        return route.fulfill({json: {...result, period_days: days, period_mode: custom ? 'custom' : 'preset',
            period_from: custom ? '2026-12-01' : days === 7 ? '2026-12-11' : '2026-12-04',
            period_to: custom ? '2026-12-03' : '2026-12-17', last_complete_day: '2026-12-17'}});
    }});
    // When
    for (const days of [7, 14, 3]) {
        if (days === 14) await page.selectOption('#ue1c-period-days', '14');
        if (days === 3) {
            await page.selectOption('#ue1c-period-days', 'custom');
            const dates = page.locator('.ue1c-period-range input[type=text]');
            await dates.first().fill('01.12.2026');
            await dates.last().fill('03.12.2026');
            await page.click('#ue1c-period-apply');
        }
        await ready(page);
        // Then
        await single(page);
        await geometry(page, widths);
        await checkCompactToolbar(page);
        const title = await hint(page, 22);
        for (const pattern of [/21/, /Москв|МСК/i, /сегодня|текущ/i, /42/, /после отмен/i, /средн.*2/i])
            assert.match(title, pattern);
        const turnover = (await values(page, rows, [4]))[0][0];
        assert.equal(Number(turnover.replace(/[ ₽]/g, '').replace(',', '.')), days * 100);
        for (const name of ['actual','advertising']) {
            const text = await page.textContent('.ue1c-group-row [data-column-group=' + name + ']');
            assert.ok(text.includes(days === 3 ? '01.12–03.12' : days + ' дней'));
        }
    }
    assert.deepEqual(full.map(r => Object.fromEntries(new URL(r.url()).searchParams)), [
        {stock:'in_stock', period_days:'7'}, {stock:'in_stock', period_days:'14'},
        {stock:'in_stock', date_from:'2026-12-01', date_to:'2026-12-03'}]);
});

const versionHeader = 'x-ozon-report-version';
const publishedHeader = 'x-ozon-report-published-at';
const isTable = response => {
    const url = new URL(response.url());
    return url.pathname === api && !url.searchParams.has('article');
};

// allureid: 80343acb-b967-43a7-9c4c-56c5352a35a9
test('Запоздавший ответ, повтор и устаревшие события', async t => {
    // Given
    const v0 = {version: crypto.randomUUID(), published_at:'2026-12-18T08:00:00Z'};
    const v1 = {version: crypto.randomUUID(), published_at:'2026-12-18T08:01:00Z'};
    for (const opened of [false, true]) {
        const retry = Promise.withResolvers();
        const detailVersions = [];
        const {page, full, requests} = await open(t, [item()], {
            meta: v0, pending: true,
            detailStock: request => {
                const version = request.headers()[versionHeader];
                detailVersions.push(version);
                return version === v1.version ? {inbound: 11} : {};
            },
            init: () => {
                window.EventSource = class {
                    constructor(url) { window.subscription = this; this.url = url; }
                    close() {}
                };
            },
            reply: async (route, result, n) => {
                if (n === 3) await retry.promise;
                const version = n < 3 ? v0 : v1;
                const x = item('X', n < 3 ? base : [25,8,14,3,12.5,7]);
                x.economics_7d.turnover = n < 3 ? 700 : 730;
                result.products[0] = x;
                return route.fulfill({headers: {[versionHeader]: version.version, [publishedHeader]: version.published_at},
                    json: {...result, period_from:'2026-12-11', period_to:'2026-12-17'}});
            }});
        await page.locator('.oz-warehouse-total').filter({hasText: '99'}).waitFor();
        if (!opened) await closeCard(page);
        const notify = data => page.evaluate(value => window.subscription.onmessage({data:JSON.stringify(value)}), data);
        const subscription = new URL(await page.evaluate(() => window.subscription.url), origin);
        assert.equal(subscription.pathname, api + '/table-events');
        assert.deepEqual(Object.fromEntries(subscription.searchParams), {stock:'in_stock',period_days:'7',view:'full'});
        assert.ok(requests.some(u => u.pathname === api + '/table-version' && u.search === subscription.search));
        async function checkSnapshot(expected, turnover) {
            await single(page, expected);
            assert.equal(await page.locator(rows).getAttribute('data-product-id'), 'trusthome:X');
            assert.equal(await page.innerText(rows + ' .ue1c-product-facts span:first-child'), 'A');
            assert.equal(Number((await values(page, rows, [4]))[0][0].replace(/[ ₽]/g, '').replace(',', '.')), turnover);
            assert.equal(await page.inputValue('#ue1c-period-from'), '2026-12-11');
            assert.equal(await page.inputValue('#ue1c-period-to'), '2026-12-17');
        }
        const updated = ['25','8','14','3','12,5','7'];
        // When
        const stale = page.waitForResponse(isTable);
        await notify(v1);
        await (await stale).finished();
        // Then
        await checkSnapshot(shown, 700);
        const refreshed = opened && page.waitForResponse(response => {
            const request = response.request();
            return isX(new URL(request.url())) && request.headers()[versionHeader] === v1.version;
        });
        retry.resolve();
        await page.waitForFunction(() => document.querySelector('[data-total-column="18"]').textContent === '25');
        if (refreshed) await refreshed;
        await checkSnapshot(updated, 730);
        if (opened) await page.fill('#ue1c-search', 'X');
        await notify(v1);
        await notify(v0);
        await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
        assert.deepEqual(full.map(r => r.headers()[versionHeader]), [undefined, v1.version, v1.version]);
        assert.deepEqual(detailVersions, opened ? [v0.version, v1.version] : [v0.version]);
        assert.equal(await page.locator('#ue1c-detail.is-open').count(), Number(opened));
        for (const request of full) assert.deepEqual(Object.fromEntries(new URL(request.url()).searchParams),
            {stock: 'in_stock', period_days: '7'});
        await checkSnapshot(updated, 730);
        await checkGroup(page);
    }
});

// allureid: b621127f-72cc-4086-8c69-ea49b7677c1f
test('Смена поставки от БД до браузера без перезагрузки', async t => {
    // Given
    const events = [];
    const {page, full, requests, network} = await open(t, [], {live: true, pending: true, events});
    await ready(page);
    await single(page);
    const initial = await command('snapshot');
    const first = await full[0].response();
    assert.equal(initial.report.products[0].stock.inbound, 7);
    assert.equal(first.headers()[versionHeader], initial.version);
    assert.equal(first.headers()[publishedHeader], initial.published_at);
    assert.equal(first.headers()['content-encoding'], 'gzip');
    assert.deepEqual(await first.json(), initial.report);
    if (!events.length) await once(network, 'Network.eventSourceMessageReceived', {signal: AbortSignal.timeout(10000)});
    assert.equal(events[0].version, initial.version);
    assert.equal(Date.parse(events[0].published_at), Date.parse(initial.published_at));
    const start = requests.length;
    const response = page.waitForResponse(isTable, {timeout: 20000});
    // When
    await command('inbound');
    const refreshed = await response;
    const updated = await command('snapshot');
    // Then
    assert.equal(refreshed.status(), 200);
    assert.equal(updated.scope, initial.scope);
    for (const key of ['source','version','inboundVersion']) assert.notEqual(updated[key], initial[key]);
    assert.deepEqual(await refreshed.json(), updated.report);
    assert.equal(updated.report.products[0].stock.inbound, 11);
    assert.equal(refreshed.request().headers()[versionHeader], updated.version);
    assert.equal(refreshed.headers()[versionHeader], updated.version);
    assert.equal(refreshed.headers()[publishedHeader], updated.published_at);
    const stream = requests.find(u => u.pathname === api + '/table-events');
    assert.deepEqual(Object.fromEntries(stream.searchParams), {stock:'in_stock',period_days:'7',view:'full'});
    const metadata = await page.request.get(stream.href.replace('/table-events?', '/table-version?'));
    const meta = await metadata.json();
    assert.equal(meta.version, updated.version);
    // Повторная подписка может сразу сообщить уже показанную версию.
    const changes = events.filter((event, i) => !i || event.version !== events[i - 1].version);
    assert.deepEqual(changes.map(e => e.version), [initial.version, updated.version]);
    for (const event of events) assert.deepEqual(event, event.version === initial.version ? events[0] : meta);
    assert.equal(Date.parse(meta.published_at), Date.parse(updated.published_at));
    await page.waitForFunction(() => document.querySelector('[data-total-column="25"]').textContent === '11');
    await single(page, [...shown.slice(0, 5), '11']);
    assert.equal(full.length, 2);
    assert.equal(await page.locator('#ue1c-detail.is-open').count(), 0);
    assert.deepEqual(requests.slice(start).filter(u => u.pathname.endsWith('/warehouses') ||
        u.searchParams.has('article')).map(u => u.pathname + u.search), []);
});

function withOrders(article, count) {
    const product = item(article);
    product.current_economics.orders = 13;
    if (count === undefined) delete product.current_economics.net_orders_count;
    else product.current_economics.net_orders_count = count;
    return product;
}

async function orderValues(page) {
    return (await values(page, rows, [ordersToday])).flat();
}

async function assertOrders(page, expected, total) {
    assert.equal(await page.locator(header(ordersToday)).count(), 1, 'Одна колонка заказов за сегодня');
    assert.deepEqual(await orderValues(page), expected);
    assert.equal(clean(await page.locator(orderTotal).innerText()), total);
}

// allureid: 7cc14d51-6f88-4be6-aca5-13cb217823f4
test('К7. Заказы за сегодня сразу после ТО и пояснение источника', async t => {
    // Given
    const {page} = await open(t, [withOrders('X', 10)]);
    // When
    const current = page.locator('.ue1c-subhead-row [data-column-group=current]');
    const indexes = await current.evaluateAll(cells => cells.map(th => Number(th.dataset.filterColumn)));
    // Then
    assert.deepEqual(indexes, [26, ordersToday, 2, 3]);
    const title = page.locator(header(ordersToday));
    assert.match(await title.textContent(), /Заказы, шт\./);
    const help = title.locator('.ue1c-header-help');
    const text = await help.getAttribute('title');
    assert.equal(text, await help.getAttribute('aria-label'));
    for (const pattern of [/FBO/, /FBS/, /сегодня/i, /москов|МСК/i, /отмен/i]) assert.match(text, pattern);
    await assertOrders(page, ['10'], '10');
});

// allureid: 4fc502a3-ec69-4edb-978f-3cbc121c6e91
test('К7. Числовая сортировка, отбор и сброс заказов', async t => {
    // Given
    const {page} = await open(t, [withOrders('X', 10), withOrders('Y', 2)]);
    assert.equal(await page.locator(header(ordersToday)).count(), 1);
    // When
    for (const dir of ['asc', 'desc']) {
        await menu(page, ordersToday);
        await page.click('.tf-sort-btn[data-dir=' + dir + ']');
        // Then
        await assertOrders(page, dir === 'asc' ? ['2','10'] : ['10','2'], '12');
    }
    await filter(page, ordersToday, [2]);
    await assertOrders(page, ['2'], '2');
    assert.deepEqual(await articles(page), ['Y']);
    await filter(page, ordersToday);
    assert.deepEqual((await orderValues(page)).sort(), ['10','2']);
    assert.equal(await page.innerText(orderTotal), '12');
});

// allureid: ebf4d479-fe9a-46ea-a224-91f7073c14e8
test('К7. Прочерк и ноль в заказах фильтруются раздельно', async t => {
    // Given
    const {page} = await open(t, [withOrders('X', 0), withOrders('Y', null), withOrders('Z')]);
    assert.deepEqual((await orderValues(page)).sort(), ['0','—','—']);
    // When
    await filter(page, ordersToday, ['—']);
    // Then
    await assertOrders(page, ['—','—'], '—');
    await filter(page, ordersToday, [0]);
    await assertOrders(page, ['0'], '0');
    assert.deepEqual(await articles(page), ['X']);
});

// allureid: 0c14ec0a-bf46-417a-99e5-d7a0ea92e219
test('К7. Заказы суммируются по всем отобранным страницам', async t => {
    // Given
    const products = Array.from({length: 20}, (_, i) => withOrders('X' + i, 2));
    const {page} = await open(t, [...products, withOrders('Y', 10)]);
    assert.equal(await page.locator(orderTotal).count(), 1);
    assert.equal(await page.innerText(orderTotal), '50');
    // When
    await page.click('[data-page="2"]');
    // Then
    assert.equal((await articles(page)).length, 1);
    assert.equal(await page.innerText(orderTotal), '50');
    await filter(page, ordersToday, [2]);
    await assertOrders(page, Array(20).fill('2'), '40');
});

// allureid: 14b7f46f-40a4-4233-b365-82db4356fbf6
test('К8. Заказы при смене периода и скрытии текущей экономики', async t => {
    // Given
    const {page, full} = await open(t, [withOrders('X', 10)], {reply: (route, result, n, query) => {
        const days = Number(query.get('period_days'));
        result.products[0].economics_7d.turnover = days * 100;
        return route.fulfill({json: {...result, period_days: days}});
    }});
    await assertOrders(page, ['10'], '10');
    const initial = await values(page, rows, [4]);
    // When
    await page.selectOption('#ue1c-period-days', '14');
    await ready(page);
    // Then
    assert.notDeepEqual(await values(page, rows, [4]), initial);
    await assertOrders(page, ['10'], '10');
    const option = page.locator('[data-column-key=current] input');
    await page.click(toggle);
    await option.uncheck();
    assert.equal(await page.locator(header(ordersToday) + ', ' + orderTotal).count(), 0);
    await option.check();
    await page.click(toggle);
    await assertOrders(page, ['10'], '10');
    assert.equal(await page.locator(header(ordersToday)).evaluate(th => th.previousElementSibling.dataset.filterColumn), '26');
    assert.deepEqual(full.map(r => new URL(r.url()).searchParams.get('period_days')), ['7','14']);
});

// allureid: 1e8a54cd-cb2e-43cc-9156-ab143241db5e
test('К8. Отмена от БД до строки и итога без перезагрузки', async t => {
    // Given
    const events = [];
    const {page, network, requests} = await open(t, [], {live: true, events});
    await assertOrders(page, ['—'], '—');
    if (!events.length) await once(network, 'Network.eventSourceMessageReceived', {signal: AbortSignal.timeout(10000)});
    const start = requests.length;
    for (const [action, count] of [['order', 8], ['cancel', 5]]) {
        // When
        const update = page.waitForResponse(isTable, {timeout: 20000});
        await command(action);
        const response = await update;
        const saved = await command('snapshot');
        // Then
        assert.equal(response.status(), 200);
        assert.equal(response.headers()[versionHeader], saved.version);
        assert.ok(events.some(e => e.version === saved.version));
        assert.deepEqual(await response.json(), saved.report);
        const current = saved.report.products[0].current_economics;
        assert.equal(current.orders, 8);
        assert.equal(current.net_orders_count, count);
        await page.waitForFunction(([selector, value]) => document.querySelector(selector)?.textContent.trim() === value,
            [orderTotal, String(count)]);
        await assertOrders(page, [String(count)], String(count));
    }
    assert.ok(!requests.slice(start).some(u => u.searchParams.has('article') || u.pathname.endsWith('/warehouses')));
});

require('./ozon_stock_shared.cjs')(() => browser);

// allureid: b8356cb9-66f5-42d8-8be7-48d23c325ec7
test('Повторный выбор во время пересчёта цены', async t => {
    // Given
    const list = Promise.withResolvers(), price = Promise.withResolvers();
    const {page} = await open(t, [item('X')], {pending: true,
        reply: async (route, json) => { await list.promise; await route.fulfill({json}); }});
    await page.route(url => url.pathname === api + '/prices/calculate', async route => {
        await price.promise;
        await route.fulfill({json: route.request().postDataJSON().values});
    });
    let margin = 5.82;
    await page.route(url => url.pathname === api + '/calculator/calculate', route =>
        route.fulfill({json: {total_drr: 12, buyout_percent: 80, result: {margin, roi: 16.5}}}));
    const first = page.waitForRequest(r => new URL(r.url()).pathname === api + '/prices/calculate');
    list.resolve();
    await first;
    const calculator = page.locator('#ue1c-detail.is-open .ozon-profit');
    await calculator.waitFor();
    // When
    try {
        await page.click('[data-product-open="trusthome:X"]');
        await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    } finally { price.resolve(); }
    // Then
    const profit = calculator.locator('[data-ozon-margin-input]');
    const drr = calculator.locator('[data-ozon-scenario-input="total_drr"]');
    await page.waitForFunction(() => document.querySelector('[data-ozon-margin-input]')?.value === '5.82');
    assert.equal(await calculator.count(), 1);
    assert.ok(!await profit.isEditable() && await drr.isEditable());
    margin = 4.12;
    await drr.fill('14');
    await page.waitForFunction(() => document.querySelector('[data-ozon-margin-input]')?.value === '4.12');
    assert.equal(await page.getAttribute('#ue1c-price-metrics', 'aria-busy'), 'false');
});

async function openPublishedCard(t, {includeY, volume, differentDetail} = {}) {
    const v0 = {version: crypto.randomUUID(), published_at: '2026-12-19T10:00:00Z'};
    const v1 = {version: crypto.randomUUID(), published_at: '2026-12-19T10:01:00Z'};
    const row = withOrders('X', 10);
    const x = volume ? withVolume(row, null) : row;
    x.current_economics.turnover = 1000;
    x.economics_7d.turnover = 9999;
    if (differentDetail) Object.assign(x.advertising.spend_summary, {amount: 120, complete: true, stale: false});
    const products = includeY ? [x, withOrders('Y', 2)] : [x];
    const {page, full} = await open(t, products, {
        meta: v0, pending: true, error: true,
        detailProduct(product) {
            if (product !== x) return product;
            const count = x.current_economics.net_orders_count;
            if (volume) return withVolume(product, count === 10 ? 1 : 2);
            if (!differentDetail) return product;
            const detail = structuredClone(product);
            detail.name = 'Карточка X ' + count;
            detail.is_new = true;
            detail.economics_7d.turnover = 77;
            detail.advertising.spend_summary.amount = 7;
            Object.assign(detail.current_economics, {turnover: 300, net_orders_count: 3});
            return detail;
        },
        init: () => {
            window.EventSource = class {
                constructor(url) { window.subscription = this; this.url = url; }
                close() {}
            };
        },
        reply: async (route, result, n) => {
            const v = n === 1 ? v0 : v1;
            if (n > 1) Object.assign(x.current_economics, {net_orders_count: 5, turnover: 500});
            return route.fulfill({headers: {[versionHeader]: v.version, [publishedHeader]: v.published_at},
                json: result});
        },
    });
    await page.locator('.oz-warehouse-total').filter({hasText: '99'}).waitFor();
    const notify = () => page.evaluate(v => window.subscription.onmessage({data: JSON.stringify(v)}), v1);
    return {page, full, notify, version: v1.version};
}

const isX = url => url.pathname === api && url.searchParams.get('article') === 'X';

// allureid: 31495c6e-9618-4b43-a6e3-79907df7d4f0
test('Обновление таблицы при недоступности карточки', {timeout: 25000}, async t => {
    // Given
    const {page, full, notify, version} = await openPublishedCard(t);
    const first = Promise.withResolvers(), release = Promise.withResolvers();
    const versions = [];
    await page.route(isX, async route => {
        versions.push(route.request().headers()[versionHeader]);
        first.resolve();
        await release.promise;
        if (versions.length <= 2) return route.fulfill({status: 503, json: {detail: 'busy'}});
        const product = {...withOrders('X', 5), name: 'Обновлённый X'};
        return route.fulfill({json: {ok: true, product}});
    });
    // When
    await notify();
    await first.promise;
    // Then
    try {
        for (const selector of [rows, '#ue1c-totals']) {
            assert.deepEqual(await values(page, selector, [26, ordersToday]), [['500,00 ₽', '5']]);
        }
    } finally { release.resolve(); }
    await page.locator('#ue1c-drawer-title').filter({hasText: 'Обновлённый X'}).waitFor({timeout: 10000});
    assert.deepEqual(versions, [version, version, version]);
    assert.deepEqual(full.map(r => r.headers()[versionHeader]), [undefined, version]);
    await assertOrders(page, ['5'], '5');
});

// allureid: 0cf945a9-4a00-4887-bf90-64be97fca91d
test('Смена товара до завершения обновления', {timeout: 20000}, async t => {
    // Given
    const {page, full, notify} = await openPublishedCard(t, {includeY: true});
    const first = Promise.withResolvers(), release = Promise.withResolvers(), done = Promise.withResolvers();
    await page.route(isX, async route => {
        first.resolve();
        await release.promise;
        await route.fulfill({json: {ok: true, product: {...item('X'), name: 'Старая карточка X'}}});
        done.resolve();
    });
    // When
    await notify();
    await first.promise;
    try {
        await page.click('[data-product-open="trusthome:Y"]');
        await page.locator('#ue1c-drawer-title').filter({hasText: 'Товар Y'}).waitFor();
    } finally { release.resolve(); }
    await done.promise;
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    // Then
    assert.equal(await page.innerText('#ue1c-detail.is-open #ue1c-drawer-title'), 'Товар Y');
    assert.deepEqual(await values(page, rows, [ordersToday]), [['5'], ['2']]);
    assert.equal(full.length, 2);
});

function withVolume(product, volume) {
    return {...product, is_new: true, new_product_costs: {logistics: {volume_l: volume, locality: {
        period: {start: '2026-11-18', end: '2026-12-17'}, covered_days: 30, local: 20,
        nonlocal_count: 1, unknown: 0,
    }}}};
}

const volumeInput = '[data-ozon-logistics-input="volume_l"]';

async function chooseProduct(page, article) {
    await page.click('[data-product-open="trusthome:' + article + '"]');
    await page.locator('#ue1c-detail-loading').waitFor({state: 'hidden'});
}

// allureid: 91ab6a77-ffaa-4b26-9a63-79864c57e188
test('Возврат к товару после смены выбора', {timeout: 25000}, async t => {
    // Given
    const {page, full, notify, version} = await openPublishedCard(t, {includeY: true, volume: true});
    assert.equal(await page.inputValue(volumeInput), '1');
    const pending = Promise.withResolvers(), release = Promise.withResolvers(), done = Promise.withResolvers();
    const versions = [];
    await page.route(isX, async route => {
        versions.push(route.request().headers()[versionHeader]);
        if (versions.length > 1) return route.fallback();
        pending.resolve();
        await release.promise;
        await route.fulfill({json: {ok: true, product: withVolume(item('X'), 1)}});
        done.resolve();
    });
    // When
    await notify();
    await pending.promise;
    try {
        await chooseProduct(page, 'Y');
        await chooseProduct(page, 'X');
    } finally { release.resolve(); }
    await done.promise;
    // Then
    assert.equal(await page.inputValue(volumeInput), '2');
    await page.click('#ue1c-calculator-reset');
    assert.equal(await page.inputValue(volumeInput), '2');
    assert.deepEqual(versions, [version, version]);
    assert.deepEqual(await orderValues(page), ['5', '2']);
    assert.equal(full.length, 2);
});

// allureid: 4e1f30bc-addd-4518-817a-1f8fd1ba6bc3
test('Повторное открытие после трёх ошибок детализации', {timeout: 25000}, async t => {
    // Given
    const {page, full, notify, version} = await openPublishedCard(t, {volume: true});
    assert.equal(await page.inputValue(volumeInput), '1');
    const versions = [];
    await page.route(isX, route => {
        versions.push(route.request().headers()[versionHeader]);
        if (versions.length > 3) return route.fallback();
        return route.fulfill({status: 503, json: {detail: 'busy'}});
    });
    // When
    await notify();
    await page.locator('#ue1c-toast').filter({hasText: 'Не удалось обновить карточку'}).waitFor({timeout: 12000});
    assert.equal(versions.length, 3);
    await assertOrders(page, ['5'], '5');
    await chooseProduct(page, 'X');
    // Then
    assert.equal(await page.inputValue(volumeInput), '2');
    assert.deepEqual(versions, [version, version, version, version]);
    assert.equal(full.length, 2);
});

// allureid: f18d15fc-f22f-46f5-ae94-85408724ed83
test('Отдельная версия данных карточки', async t => {
    // Given
    const {page, full, notify} = await openPublishedCard(t, {differentDetail: true});
    async function snapshot(search, name) {
        await page.locator('#ue1c-drawer-title').filter({hasText: name}).waitFor();
        await page.fill('#ue1c-search', search);
        const indexes = [4, 8, 26, ordersToday];
        return [
            await page.innerText(rows + ' .ue1c-product-name'),
            await page.innerText(rows + ' .ue1c-new-badge'),
            ...await values(page, rows, indexes),
            ...await values(page, '#ue1c-totals', indexes),
        ];
    }
    // When
    const first = await snapshot('X', 'Карточка X 10');
    await notify();
    const next = await snapshot('x', 'Карточка X 5');
    // Then
    for (const [actual, turnover, count] of [[first, '1 000,00 ₽', '10'], [next, '500,00 ₽', '5']]) {
        const numbers = ['9 999,00 ₽', '120,00 ₽', turnover, count];
        assert.deepEqual(actual, ['Товар X', 'Обычный', numbers, numbers]);
    }
    assert.equal(full.length, 2);
});

async function priceVerification(page) {
    const now = new Date().toISOString();
    const operation = {id: crypto.randomUUID(), store: 'trusthome', state: 'verifying',
        plan: {price: 150, currency: 'RUB'}, created_at: now, updated_at: now, sent_at: now};
    const confirm = Promise.withResolvers();
    let checked = false;
    const checks = api + '/prices/' + operation.id + '/check';
    await page.route(url => url.pathname === api + '/prices' && url.searchParams.get('article') === 'X',
        route => route.fulfill({json: {price_change_in_progress: !checked, items: checked ? [] : [operation]}}));
    await page.route(url => url.pathname === checks, async route => {
        await confirm.promise;
        checked = true;
        await route.fulfill({json: {...operation, state: 'succeeded', updated_at: new Date().toISOString()}});
    });
    return {confirm, checks};
}

// allureid: 3a621b7c-e45f-41b5-8a64-b78f60696587
test('Открытие Y при подтверждении цены X', {timeout: 25000}, async t => {
    // Given
    const x = item('X'), y = item('Y');
    const {page, full} = await open(t, [x, y]);
    const {confirm, checks} = await priceVerification(page);
    const release = Promise.withResolvers(), done = Promise.withResolvers();
    let loads = 0;
    const isY = url => url.pathname === api && url.searchParams.get('article') === 'Y';
    await page.route(isY, async route => {
        const first = ++loads === 1;
        if (first) await release.promise;
        await route.fulfill({json: {ok: true, product: {...y, name: first ? 'Прежняя Y' : 'Актуальная Y'}}});
        if (first) done.resolve();
    });
    const check = page.waitForRequest(r => new URL(r.url()).pathname === checks, {timeout: 10000});
    await chooseProduct(page, 'X');
    await check;
    // When
    const request = page.waitForRequest(r => isY(new URL(r.url())));
    await page.click('[data-product-open="trusthome:Y"]');
    await request;
    x.name = 'Цена X подтверждена';
    confirm.resolve();
    try {
        await page.locator(rows).filter({hasText: x.name}).waitFor();
        await page.locator('#ue1c-detail-loading').waitFor({state: 'hidden'});
    } finally { release.resolve(); }
    await done.promise;
    // Then
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    assert.equal(await page.innerText('#ue1c-detail.is-open #ue1c-drawer-title'), 'Актуальная Y');
    assert.equal(loads, 2);
    assert.equal(full.length, 2);
});

// allureid: e75695ef-c55b-4035-b6c8-b2aef5a1a2ea
test('Поиск по количеству в пути', async t => {
    // Given
    const x = item('X', [...base.slice(0, 5), 7981], 2, {inbound_partial: true});
    const y = item('Y', [...other.slice(0, 5), 54]);
    const {page, full} = await open(t, [x, y]);
    // When
    async function find(query) {
        await page.fill('#ue1c-search', query);
        return [await page.locator(rows).evaluateAll(list => list.map(row => row.dataset.productId)),
            clean(await page.innerText('[data-total-column="25"]'))];
    }
    const partial = await find('7981');
    const complete = await find('54');
    const all = await find('');
    // Then
    assert.deepEqual(partial, [['trusthome:X'], '≥ 7 981']);
    assert.deepEqual(complete, [['trusthome:Y'], '54']);
    assert.deepEqual(all, [['trusthome:X', 'trusthome:Y'], '≥ 8 035']);
    assert.equal(full.length, 1);
});

const periodSelect = '#ue1c-period-days';
const periodDetail = days => url => isX(url) && url.searchParams.get('period_days') === String(days);
const isFortnight = periodDetail(14);
const fullPeriods = full => full.map(r => new URL(r.url()).searchParams.get('period_days'));

function periodReport(result, query) {
    const days = Number(query.get('period_days'));
    result.products[0].economics_7d.turnover = days * 100;
    return {...result, period_days: days};
}

async function openPeriodCard(t, {includeY, failOn, basePrice, detail, detailProduct} = {}) {
    const version = crypto.randomUUID();
    const x = withOrders('X', 10);
    if (basePrice != null) x.price = {...x.price, base_price: {amount: basePrice, currency: 'RUB'}};
    const products = [x];
    if (includeY) {
        const y = withOrders('Y', 0);
        y.economics_7d.turnover = 0;
        products.push(y);
    }
    const opened = await open(t, products, {
        pending: true, error: true, detail, detailProduct, calculatePrice: basePrice != null,
        reply(route, result, n, query) {
            if (n === failOn) return route.fulfill({status: 503, json: {detail: 'busy'}});
            const json = periodReport(result, query);
            return route.fulfill({json, headers: {
                [versionHeader]: json.period_days === 14 ? version : crypto.randomUUID(),
                [publishedHeader]: new Date().toISOString(),
            }});
        },
    });
    if (detail) await opened.page.locator('#ue1c-detail-loading').waitFor();
    else await opened.page.locator('.oz-warehouse-total').filter({hasText: '99'}).waitFor();
    await checkPeriodTable(opened.page, 7);
    return {...opened, x, version};
}

async function checkPeriodTable(page, days) {
    assert.equal(await page.isVisible('#ue1c-products-loading'), false);
    assert.equal(await page.isEnabled(periodSelect), true);
    assert.equal(await page.inputValue(periodSelect), String(days));
    for (const selector of [rows, '#ue1c-totals']) {
        const [[amount, orders]] = await values(page, selector, [4, ordersToday]);
        assert.equal(Number(amount.replace(/[ ₽]/g, '').replace(',', '.')), days * 100);
        assert.equal(orders, '10');
    }
}

async function delayFortnight(page, x) {
    const release = Promise.withResolvers(), done = Promise.withResolvers();
    const versions = [];
    await page.route(isFortnight, async route => {
        versions.push(route.request().headers()[versionHeader]);
        await release.promise;
        await route.fulfill({json: {ok: true, product: {...x, name: 'Карточка за 14 дней'}}});
        done.resolve();
    });
    const requested = page.waitForRequest(r => isFortnight(new URL(r.url())));
    await page.selectOption(periodSelect, '14');
    await requested;
    return {versions, finish: async () => { release.resolve(); await done.promise; }};
}

// allureid: f8a063a3-c47e-4ad9-92a6-70b80f7f9f2a
test('Показ отчёта до получения карточки за новый период', async t => {
    // Given
    const {page, x, version, full} = await openPeriodCard(t, {basePrice: 123});
    const price = page.locator(priceField);
    assert.equal(await price.inputValue(), '123');
    await price.fill('456');
    await page.focus(periodSelect);
    assert.equal(await price.inputValue(), '456');
    // When
    const delay = await delayFortnight(page, x);
    // Then
    try {
        await checkPeriodTable(page, 14);
    } finally { await delay.finish(); }
    await page.locator('#ue1c-drawer-title').filter({hasText: 'Карточка за 14 дней'}).waitFor();
    assert.equal(await price.inputValue(), '456');
    assert.deepEqual(delay.versions, [version]);
    assert.equal(full.length, 2);
});

// allureid: 4409bf23-303e-4f8d-93e6-3b60deb3047f
test('Быстрая смена периода при позднем ответе', async t => {
    // Given
    const {page, x, full} = await openPeriodCard(t);
    const delay = await delayFortnight(page, x);
    await page.route(periodDetail(30), route =>
        route.fulfill({json: {ok: true, product: {...x, name: 'Карточка за 30 дней'}}}));
    // When
    try {
        assert.equal(await page.isEnabled(periodSelect), true);
        await page.selectOption(periodSelect, '30');
        await page.locator('#ue1c-drawer-title').filter({hasText: 'Карточка за 30 дней'}).waitFor();
    } finally { await delay.finish(); }
    // Then
    await checkPeriodTable(page, 30);
    assert.equal(await page.innerText('#ue1c-drawer-title'), 'Карточка за 30 дней');
    assert.deepEqual(fullPeriods(full), ['7', '14', '30']);
});

async function changePeriodWithCardRetry(page, x, {retryTable = false} = {}) {
    const versions = [];
    await page.route(isFortnight, route => {
        versions.push(route.request().headers()[versionHeader]);
        if (versions.length === 1) return route.fulfill({status: 503, json: {detail: 'busy'}});
        return route.fulfill({json: {ok: true, product: {...x, name: 'Восстановленная карточка X'}}});
    });
    const failed = page.waitForResponse(r => isFortnight(new URL(r.url())) && r.status() === 503);
    if (retryTable) await page.click('#ue1c-products-retry');
    else await page.selectOption(periodSelect, '14');
    await failed;
    return versions;
}

// allureid: 0db52dcc-0daf-4059-9b2f-d894b7f2d04e
test('Восстановление карточки при смене периода', {timeout: 20000}, async t => {
    // Given
    const {page, x, version, full} = await openPeriodCard(t);
    // When
    const versions = await changePeriodWithCardRetry(page, x);
    // Then
    await page.locator('#ue1c-products-loading').waitFor({state: 'hidden'});
    await checkPeriodTable(page, 14);
    await page.locator('#ue1c-drawer-title').filter({hasText: 'Восстановленная карточка'}).waitFor();
    assert.deepEqual(versions, [version, version]);
    assert.equal(full.length, 2);
});

// allureid: 5d955c19-180e-43a7-a107-8015900fd750
test('Ошибка отчёта при незавершённом открытии карточки', async t => {
    // Given
    const detail = Promise.withResolvers();
    const x = withOrders('X', 10);
    const {page, full} = await open(t, [x], {pending: true, error: true, detail,
        reply(route, result, n, query) {
            if (n === 2) return route.fulfill({status: 503, json: {detail: 'busy'}});
            return route.fulfill({json: periodReport(result, query)});
        }});
    await page.locator('#ue1c-detail-loading').waitFor();
    // When
    try {
        await page.selectOption(periodSelect, '14');
        await page.locator('#ue1c-products-error').waitFor();
    } finally { detail.resolve(); }
    // Then
    assert.equal(await page.isVisible('#ue1c-detail-loading'), false);
    await page.click('#ue1c-products-retry');
    await page.locator('.oz-warehouse-total').filter({hasText: '99'}).waitFor();
    await checkPeriodTable(page, 14);
    assert.equal(await page.innerText('#ue1c-detail.is-open #ue1c-drawer-title'), 'Товар X');
    assert.deepEqual(fullPeriods(full), ['7', '14', '14']);
});

// allureid: 24bf8716-f0fe-4f78-8660-96b629db6c29
test('Черновик цены при повторном клике и ошибке отчёта', async t => {
    // Given
    const {page, x, full} = await openPeriodCard(t, {failOn: 3, basePrice: 123});
    const price = page.locator('[data-ozon-price-input="base_price"]:not([aria-busy])');
    assert.equal(await price.inputValue(), '123');
    await price.fill('456');
    await page.focus(periodSelect);
    assert.equal(await price.inputValue(), '456');
    const delay = await delayFortnight(page, x);
    await page.route(periodDetail(30), route =>
        route.fulfill({json: {ok: true, product: {...x, name: 'Карточка за 30 дней'}}}));
    // When
    try {
        await page.click('[data-product-open="trusthome:X"]');
        await page.selectOption(periodSelect, '30');
        await page.locator('#ue1c-products-error').waitFor();
    } finally { await delay.finish(); }
    const formOpen = await price.isVisible();
    const loading = await page.isVisible('#ue1c-detail-loading');
    await page.click('#ue1c-products-retry');
    await page.locator('#ue1c-drawer-title').filter({hasText: 'Карточка за 30 дней'}).waitFor();
    // Then
    assert.deepEqual({formOpen, loading, price: await price.inputValue()},
        {formOpen: true, loading: false, price: '456'});
    await checkPeriodTable(page, 30);
    assert.deepEqual(fullPeriods(full), ['7', '14', '30', '30']);
});

// allureid: 13d832be-787f-4bc9-801b-3bcbfa203a14
test('Версия карточки при повторном открытии после ошибки отчёта', async t => {
    // Given
    const {page, x, full, version} = await openPeriodCard(t, {includeY: true, failOn: 2});
    const versions = [], release = Promise.withResolvers(), done = Promise.withResolvers();
    await page.route(isFortnight, async route => {
        versions.push(route.request().headers()[versionHeader]);
        const first = versions.length === 1;
        if (first) await release.promise;
        const name = first ? 'Прерванный запрос X' : 'Актуальная карточка X';
        await route.fulfill({json: {ok: true, product: {...x, name}}});
        if (first) done.resolve();
    });
    // When
    await page.selectOption(periodSelect, '14');
    await page.locator('#ue1c-products-error').waitFor();
    const pending = page.waitForRequest(r => isFortnight(new URL(r.url())));
    await page.click('#ue1c-products-retry');
    await pending;
    try {
        await chooseProduct(page, 'Y');
        await chooseProduct(page, 'X');
    } finally { release.resolve(); }
    await done.promise;
    // Then
    assert.deepEqual(versions, [version, version]);
    assert.equal(await page.innerText('#ue1c-drawer-title'), 'Актуальная карточка X');
    await checkPeriodTable(page, 14);
    assert.deepEqual(fullPeriods(full), ['7', '14', '14']);
});

// allureid: 1b5c77fc-1104-418a-9bba-50bfdc620940
test('Восстановление первой карточки при смене выбранного товара', {timeout: 20000}, async t => {
    // Given
    const {page, x, version, full} = await openPeriodCard(t, {includeY: true});
    await chooseProduct(page, 'Y');
    assert.equal(await page.innerText('#ue1c-drawer-title'), 'Товар Y');
    // When
    const versions = await changePeriodWithCardRetry(page, x);
    // Then
    await checkPeriodTable(page, 14);
    assert.equal(await page.locator(rows).count(), 2);
    await page.locator('#ue1c-drawer-title').filter({hasText: 'Восстановленная карточка X'}).waitFor();
    assert.equal(await page.isVisible('#ue1c-detail-loading'), false);
    assert.deepEqual(versions, [version, version]);
    assert.deepEqual(fullPeriods(full), ['7', '14']);
});

// allureid: 2716b6b3-d637-4bb7-82f2-03a7c7cb06ef
test('Восстановление первой карточки после двух последовательных ошибок', {timeout: 20000}, async t => {
    // Given
    const detail = Promise.withResolvers();
    const {page, x, version, full} = await openPeriodCard(t, {detail, failOn: 2});
    try {
        await page.selectOption(periodSelect, '14');
        await page.locator('#ue1c-products-error').waitFor();
    } finally { detail.resolve(); }
    assert.equal(await page.isVisible('#ue1c-detail-loading'), false);
    // When
    const versions = await changePeriodWithCardRetry(page, x, {retryTable: true});
    // Then
    await checkPeriodTable(page, 14);
    await page.locator('#ue1c-drawer-title').filter({hasText: 'Восстановленная карточка X'}).waitFor();
    assert.equal(await page.isVisible('#ue1c-detail-loading'), false);
    assert.deepEqual(versions, [version, version]);
    assert.deepEqual(fullPeriods(full), ['7', '14', '14']);
});

const detailTitle = '#ue1c-detail.is-open #ue1c-drawer-title';
const priceField = '[data-ozon-price-input="base_price"]:not([aria-busy])';
const reportError = '#ue1c-products-error';
const retryReport = '#ue1c-products-retry';

// allureid: 93255901-8a4b-4983-bbac-7f0c47fc216d
test('К8. Первая карточка после отмены в БД', {timeout: 60000}, async t => {
    // Given
    const isolated = startServer({CHECKSTOCK_TEST_PRIME_OZON_DETAIL: '1'});
    const exited = once(isolated, 'exit');
    const stream = createInterface({input: isolated.stdout})[Symbol.asyncIterator]();
    const details = [];
    t.after(async () => {
        isolated.stdin.end();
        assert.equal((await exited)[0], 0);
    });
    const {url} = JSON.parse((await stream.next()).value);
    // When
    const {page, full} = await open(t, [], {origin: url, liveDetails: details, pending: true});
    try {
        await page.locator('#ue1c-drawer-meta').filter({hasText: '★'}).waitFor({timeout: 20000});
        // Then
        assert.equal(full.length, 1);
        assert.equal(details.length, 1);
        const table = await full[0].response();
        const version = table.headers()[versionHeader];
        assert.ok(version);
        assert.equal((await table.json()).products[0].name, 'Новый X');
        await assertOrders(page, ['5'], '5');
        const detail = (await (await details[0].response()).json()).product;
        assert.deepEqual([detail.current_economics.net_orders_count, await page.innerText(detailTitle),
            details[0].headers()[versionHeader]], [5, 'Новый X', version]);
    } finally { await page.close(); }
});

// allureid: b60d322d-2752-43f4-b4d8-3e9151103605
test('К8. Возврат к X на первой публикации', {timeout: 20000}, async t => {
    // Given
    const release = Promise.withResolvers(), first = Promise.withResolvers(), done = Promise.withResolvers();
    const version = crypto.randomUUID(), calls = [];
    const {page, full} = await open(t, [item('X'), item('Y')], {
        pending: true,
        reply: (route, json) => route.fulfill({json, headers: {
            [versionHeader]: version, [publishedHeader]: new Date().toISOString(),
        }}),
        async card(route, article) {
            calls.push([article, route.request().headers()[versionHeader]]);
            const old = calls.length === 1;
            if (old) { first.resolve(); await release.promise; }
            const product = {...item(article), name: (old ? 'Старая ' : 'Новая ') + article};
            await route.fulfill({json: {ok: true, product}});
            if (old) done.resolve();
        },
    });
    // When
    try {
        await first.promise;
        await chooseProduct(page, 'Y');
        await chooseProduct(page, 'X');
    } finally { release.resolve(); }
    await done.promise;
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    // Then
    assert.equal(await page.innerText(detailTitle), 'Новая X');
    assert.deepEqual(calls, [['X', version], ['Y', version], ['X', version]]);
    assert.equal(full.length, 1);
});

async function interruptedCard(t, reclick) {
    const {page, x, full} = await openPeriodCard(t, {
        failOn: 3, basePrice: 123,
        detailProduct: p => ({...p, name: 'Карточка X', rating: 4.7, reviews_count: 32}),
    });
    assert.equal(await page.inputValue(priceField), '123');
    await page.fill(priceField, '456');
    await page.focus(periodSelect);
    assert.equal(await page.inputValue(priceField), '456');
    const delay = await delayFortnight(page, x);
    try {
        if (reclick) await page.click('[data-product-open="trusthome:X"]');
        await page.selectOption(periodSelect, '30');
        await page.locator(reportError).waitFor();
    } finally { await delay.finish(); }
    return {page, full};
}

for (const [label, act] of [
    // allureid: ed197d0b-a572-4435-8a1a-200d8e6e7dc6
    ['поиске', page => page.fill('#ue1c-search', 'X')],
    // allureid: 2bd47aea-8dfd-4c97-914c-0b5ee27bb073
    ['выборе магазина', page => page.selectOption('#ue1c-store-filter', 'trusthome')],
]) test('К8. Черновик при ' + label + ' после ошибки', async t => {
    // Given
    const {page, full} = await interruptedCard(t, false);
    await page.route(periodDetail(30), route => route.fulfill({json: {ok: true,
        product: {...item(), name: 'Новая X', price: {base_price: {amount: 123, currency: 'RUB'}}}}}));
    // When
    await act(page);
    const openDuringError = await page.isVisible(priceField);
    await page.click(retryReport);
    await page.locator(detailTitle).filter({hasText: 'Новая X'}).waitFor();
    // Then
    assert.deepEqual([openDuringError, await page.inputValue(priceField)], [true, '456']);
    await checkPeriodTable(page, 30);
    assert.deepEqual(fullPeriods(full), ['7', '14', '30', '30']);
});

// allureid: a67b9e47-6275-4522-906b-ff84e1731235
test('К8. Пустая выборка после повтора', async t => {
    // Given
    const {page} = await openPeriodCard(t, {failOn: 2});
    await page.selectOption(periodSelect, '14');
    await page.locator(reportError).waitFor();
    // When
    await page.fill('#ue1c-search', 'missing-article-123');
    const before = await page.isVisible(detailTitle);
    await page.click(retryReport);
    // Then
    await page.locator('#ue1c-empty').waitFor();
    assert.deepEqual([before, await page.isVisible(detailTitle), await page.locator(rows).count()], [true, false, 0]);
});

for (const [index, keep] of [
    // allureid: 0b80a236-12e1-47be-a5b7-af74b0def80e
    [18, '12'],
    // allureid: 8ce59cb9-4879-47de-a3c5-697bef9b87f7
    [25, '1'],
    // allureid: ada53a23-e5c2-4433-920d-47ecf1ba5973
    [ordersToday, '2'],
]) test('К8. Повтор с фильтром столбца ' + index, async t => {
    // Given
    const x = withOrders('X', 10), y = item('Y', other, 3);
    y.current_economics.net_orders_count = 2;
    const {page, full} = await open(t, [x, y], {
        error: true,
        reply: (route, json, n) => n === 2 ? route.fulfill({status: 503, json: {detail: 'busy'}}) :
            route.fulfill({json}),
    });
    await filter(page, index, [keep]);
    await assertOrders(page, ['2'], '2');
    // When
    await page.selectOption(mode, 'all');
    await page.locator(reportError).waitFor();
    await page.click(retryReport);
    await page.locator(rows).first().waitFor();
    // Then
    assert.deepEqual(full.map(r => new URL(r.url()).searchParams.get('stock')), ['in_stock', 'all', 'all']);
    assert.deepEqual(await articles(page), ['Y']);
    await assertOrders(page, ['2'], '2');
    await filter(page, index);
    await assertOrders(page, ['10', '2'], '12');
});

async function replacementTable(t, {status, focus = false} = {}) {
    const v0 = {version: crypto.randomUUID(), published_at: '2026-12-19T10:00:00Z'};
    const v1 = {version: crypto.randomUUID(), published_at: '2026-12-19T10:01:00Z'};
    const products = [item('X'), item('Y')];
    if (focus) products.push(...Array.from({length: 26}, (_, index) => item('Z' + index)));
    const {page, full} = await open(t, products, {
        pending: Boolean(status), error: true, expectedStatus: status, meta: v0,
        init: () => {
            window.EventSource = class {
                constructor() { window.subscription = this; }
                close() {}
            };
        },
        reply(route, result, n) {
            const v = n === 1 ? v0 : v1;
            return route.fulfill({headers: {[versionHeader]: v.version, [publishedHeader]: v.published_at},
                json: {...result, products: n === 1 ? products : products.slice(1)}});
        },
    });
    if (status) await page.locator('.oz-warehouse-total').filter({hasText: '99'}).waitFor();
    const attempts = [];
    await page.route(url => url.pathname === api && url.searchParams.get('article') === 'Y', route => {
        attempts.push(route.request().headers()[versionHeader]);
        if (!focus && attempts.length === 1) return route.fulfill({status: 503, json: {detail: 'busy'}});
        return route.fulfill({json: {ok: true, product: {...products[1], name: 'Новая Y'}}});
    });
    const removed = Promise.withResolvers();
    if (status) await page.route(isX, async route => {
        await removed.promise;
        await route.fulfill({status, json: {detail: 'unavailable'}});
    });
    async function publish() {
        const requested = page.waitForRequest(r => isX(new URL(r.url())));
        await page.evaluate(v => window.subscription.onmessage({data: JSON.stringify(v)}), v1);
        await requested;
    }
    async function checkY() {
        await page.locator(detailTitle).filter({hasText: 'Новая Y'}).waitFor();
        assert.equal(await page.isVisible('#ue1c-detail-loading'), false);
        assert.deepEqual(attempts, focus ? [v1.version] : [v1.version, v1.version]);
        assert.equal(full.length, 2);
    }
    return {page, publish, removed, checkY};
}

for (const status of [
    // allureid: e0b43ff3-ce67-4a64-b874-7fe2da0739a1
    404,
    // allureid: 16c9da6d-bd6a-463e-abb0-b77b3bbf38c0
    403,
]) test('К8. Замена товара после ' + status + ' и повтор карточки', async t => {
    // Given
    const {publish, removed, checkY} = await replacementTable(t, {status});
    // When
    try { await publish(); } finally { removed.resolve(); }
    // Then
    await checkY();
});

// allureid: 9b1b3a4d-74a1-45aa-8a33-936a85e4700c
test('К8. Замена товара после подтверждения цены', {timeout: 30000}, async t => {
    // Given
    const {page, checkY} = await replacementTable(t);
    const {confirm, checks} = await priceVerification(page);
    const checking = page.waitForRequest(r => new URL(r.url()).pathname === checks, {timeout: 15000});
    await chooseProduct(page, 'X');
    await checking;
    // When
    confirm.resolve();
    // Then
    await checkY();
});

// allureid: 324510c4-e88b-4de1-8894-2d31267f6a02
test('К8. Фокус комментария при исчезновении X', async t => {
    // Given
    const {page, publish, removed, checkY} = await replacementTable(t, {status: 404, focus: true});
    await page.evaluate(() => {
        document.querySelector('[data-comment-id="trusthome:Z8"]').focus({preventScroll: true});
        document.getElementById('ue1c-table-wrap').scrollTop = 240;
    });
    const position = () => page.evaluate(() => [
        document.activeElement.dataset.commentId, document.getElementById('ue1c-table-wrap').scrollTop,
    ]);
    const before = await position();
    assert.deepEqual(before, ['trusthome:Z8', 240]);
    // When
    try {
        await publish();
        assert.deepEqual(await position(), before);
    } finally { removed.resolve(); }
    await checkY();
    // Then
    assert.deepEqual(await position(), before);
});

// allureid: 3bfa1352-5217-4c47-8744-8851a89a8f58
test('К8. Заголовок после прерывания карточки', async t => {
    // Given
    const expected = ['Карточка X', 'A · Арт. X · ★ 4.7 · 32 отзывов', '456', false];
    // When
    const {page} = await interruptedCard(t, true);
    // Then
    assert.deepEqual([await page.innerText(detailTitle), await page.innerText('#ue1c-drawer-meta'),
        await page.inputValue(priceField), await page.isVisible('#ue1c-detail-loading')], expected);
});

// allureid: 990b8e17-09f0-4276-8b9b-087b5ce26295
test('К8. Пауза после прерывания карточки', async t => {
    // Given
    const x = item();
    const {page} = await open(t, [x], {pending: true, error: true, reply(route, result, n, query) {
        const json = periodReport(result, query);
        if (json.period_days === 30) return route.fulfill({status: 503, json: {detail: 'busy'}});
        if (query.get('stock') === 'all' && json.period_days === 7)
            json.products = [{...x, stock_paused: true, stock: paused().stock}];
        return route.fulfill({json, headers: {
            [versionHeader]: crypto.randomUUID(), [publishedHeader]: new Date().toISOString(),
        }});
    }});
    await page.locator('.oz-warehouse-total').filter({hasText: '99'}).waitFor();
    await page.selectOption(mode, 'all');
    await page.locator('#ue1c-ozon-stock-pause').waitFor();
    // When
    const delay = await delayFortnight(page, x);
    try {
        await page.click('[data-product-open="trusthome:X"]');
        await page.selectOption(periodSelect, '30');
        await page.locator(reportError).waitFor();
    } finally { await delay.finish(); }
    // Then
    assert.deepEqual(await Promise.all(['#ue1c-ozon-stock-pause', '.ue1c-calculator-tools',
        '[data-ozon-price-input="base_price"]', '#ue1c-detail-loading'].map(s => page.isVisible(s))),
        [true, false, false, false]);
});

// allureid: aa79f3c8-4aa5-4bdf-ad26-c80604e4928c
test('К8. Выбор периода до первого успешного повтора', async t => {
    // Given
    const {page, full} = await open(t, [withOrders('X', 10)], {
        pending: true, error: true, period: 7,
        reply(route, result, n, query) {
            if (n <= 2) return route.fulfill({status: 503, json: {detail: 'busy'}});
            return route.fulfill({json: periodReport(result, query)});
        },
    });
    await page.locator(reportError).waitFor();
    // When
    const second = page.waitForResponse(isTable);
    await page.selectOption(periodSelect, '14');
    await second;
    await page.locator(reportError).waitFor();
    await page.click(retryReport);
    await page.locator(rows).first().waitFor();
    // Then
    assert.deepEqual(fullPeriods(full), ['7', '14', '14']);
    await checkPeriodTable(page, 14);
});
