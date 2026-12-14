// node --test tests/web/wb_analyzer_product_card.cjs (Chrome, playwright-core)
const assert = require('node:assert/strict');
const {test, before, after} = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require('playwright-core');

const root = path.resolve(__dirname, '../..');
const read = file => fs.readFileSync(path.join(root, file), 'utf8').replace(/\r\n/g, '\n');
const template = name => read('templates/' + name).replace(/<!-- include: ([\w/.-]+\.html) -->/g, (_, file) => template(file));
const today = '2026-12-14';
const first = '123 / M';
const second = '123 / L';
const day = (date, offset) => new Date(Date.parse(date) + offset * 86400000).toISOString().slice(0, 10);
const dates = (date, n) => Array.from({length: n}, (_, i) => day(date, i));
const settings = {delivery_wb_rub: 50, return_cost_rub: 20, volume_l: 1, storage_wb_rub: 1};
const base = '/api/unit-economics-1c';
const detail = '/sales/unit-economics-1c';
const preview = base + '/prices/preview';
const submit = base + '/prices';
const save = base + '/product-settings/tris';
const noteApi = '/api/analytics/analyzer/notes';
const send = '#ue1c-price-confirm-modal.is-open #ue1c-price-confirm-send';
const price = '#ue1c-price-input';
const saveParams = '[data-save-product-settings]';
const param = key => '[data-product-setting="' + key + '"]';
const tab = name => '[data-detail-tab="' + name + '"]';
const button = (article = first, store = 'tris') => '[data-open="' + store + ':' + article + '"]';
const waitText = (p, selector, text) => p.locator(selector).filter({hasText: text}).first().waitFor();
const gate = () => Promise.withResolvers();

function product(article = first, store = 'tris') {
    return {
        id: store + ':' + article, store_slug: store, store_name: store.toUpperCase(), article,
        name: 'Лампа ' + article, marketplace: 'WB', barcode: '789', image_url: 'https://localhost/item.png',
        rating: 4.8, reviews_count: 81, price: {current: article === first ? 1000 : 800, with_spp: 720, with_wallet: 700},
        product_settings: {...settings}, details: {
            subject: 'Лампы', commission_scheme: 'Тест', tax_system: 'usn', storage_days: 10,
            purchase_cost: 250, commission_percent: 12, subject_commission_percent: 11,
            wb_extra_tariff_percent: 1, team_commission_percent: 2, vat_percent: 5, usn_percent: 6,
            delivery_with_returns: 55, fulfillment_cost: 10, acquiring: 1, actual_advertising: 20,
            paid_acceptance_cost: 5, storage_sum: 10, usn_value: 35, ...settings,
        },
        stock: {total: 15, fbs: 10, fbo: 5}, current_economics: {}, economics_7d: {}, data_errors: [],
        advertising: {buyout_percent: 90, drr: 5, spend: 120, spend_per_order: 20, period_from: '2026-12-07', period_to: '2026-12-13'},
        glued_products: article === first ? [{article: second, name: 'Лампа L'}] : [],
        history: dates('2026-11-24', 21).map((date, i) => ({
            date, label: date.slice(5).split('-').reverse().join('.'), orders_count: i === 20 ? 3 : 1,
            stock_units: 15 + i, advertising_rub: 5, margin_rub: 20, drr_percent: 5, price_with_spp_rub: 720,
        })),
    };
}

function item(article, store = 'tris', fact = 50) {
    return {id: store + ':' + article, store_slug: store, project: store.toUpperCase(), article,
        name: 'Лампа ' + article, barcode: '789', fact, weights: {}, week: Array(7).fill(1), notes: Array.from({length: 7}, () => []),
        noteHistory: [], coverage: {roiComplete: true, orders: 7, expected: 7, advertising: 7}, updated: {},
        stock: 15, dailyOrders: Array(8).fill(1), carts: [], ctr: [], impressions: []};
}

function report(rows, start) {
    return {ok: true, today, rows, week: dates(start, 7), anchor: today, order_days: dates(day(today, -7), 8),
        traffic_days: dates(day(today, -3), 4), turnover_day: today, coefficient_hour: 12,
        previous_from: '2026-12-07', previous_to: '2026-12-13', stockPreviousFrom: '2026-11-30',
        stockPreviousTo: '2026-12-06', coefficient_valid_until: '2099-01-01T00:00:00Z'};
}

function html({unit, market = 'WB', canEdit = true}) {
    const wb = market === 'WB';
    const ozon = market === 'OZON';
    const card = {analyzerCard: !unit && wb, canEdit, userKey: '47', stores: [{slug: 'tris', name: 'TRIS'}],
        periodDays: 7, periodFrom: '2026-12-07', periodTo: '2026-12-13', lastCompleteDay: '2026-12-13',
        productsEndpoint: wb ? detail + '?data=1' : '/other-products?data=1', placeholderMode: !wb,
        marketplaceLabel: market, ozonPreview: ozon, yandexMetrics: !wb && !ozon, yandexEconomics: !wb && !ozon};
    const config = {today, canEdit, marketplace: market, apiBase: wb ? '/api/analytics' : '/api/other', hourlySettings: false};
    const wrapper = 'analytics/wb/analyzer.html';
    const file = unit ? 'economics/shared/dashboard.html'
        : wb && fs.existsSync(path.join(root, 'templates', wrapper)) ? wrapper : 'analytics/analyzer.html';
    const content = template(file).replace('$analyzer_config', JSON.stringify(config))
        .replace('$unit_1c_config', JSON.stringify(card)).replaceAll('$marketplace_label', market)
        .replace('$unit_1c_notice', '').replace('$marketplace_name', market).replace('$loading_description', '');
    const head = (ozon && unit ? '<script src="/static/economics/ozon/table-layout.js"></script><script src="/static/economics/ozon/report-updates.js"></script>' : '') + '<link rel="stylesheet" href="/static/common/app.css"><script src="/static/common/ui.js"></script>' +
        '<script src="/static/common/table-filter.js"></script>';
    const fragments = {};
    for (const [, module] of (head + content).matchAll(/src="\/static\/([\w/-]+)\.js/g)) {
        const source = 'templates/' + path.dirname(module) + '/client/' + path.basename(module) + '.html';
        if (fs.existsSync(path.join(root, source))) {
            for (const [, key, body] of read(source).matchAll(/<!-- template: ([\w-]+) -->\n(.*?)\n<!-- endtemplate -->/gs)) {
                fragments[module + '/' + key] = body;
            }
        }
    }
    return '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">' +
        '<script type="application/json" id="client-templates">' + JSON.stringify(fragments).replaceAll('<', '\\u003c') +
        '</script>' + head + '<main class="content ' + (unit ? 'content--unit-1c' : 'content--analyzer') + '">' + content + '</main>';
}

let browser;
before(async () => { browser = await chromium.launch({channel: 'chrome'}); });
after(async () => { await browser?.close(); });

async function setup(t, options = {}) {
    const p = await browser.newPage({locale: 'ru-RU', timezoneId: 'Europe/Moscow', viewport: {width: 1440, height: 900},
        permissions: ['clipboard-read', 'clipboard-write']});
    p.setDefaultTimeout(3500);
    const errors = [], requests = [];
    p.on('pageerror', e => errors.push(e.stack));
    t.after(async () => { await p.close(); assert.deepEqual(errors, []); });
    const rows = options.rows || [item(first), item(second, 'tris', 40), item(first, 'rimili', 30)];
    const calls = path => requests.filter(c => c.path === path);
    const details = () => calls(detail).filter(c => c.query.article);
    const env = {p, calls, details, requests, rows, options};
    await p.route('**/*', async route => {
        const request = route.request();
        const {pathname, searchParams, origin} = new URL(request.url());
        if (origin !== 'http://localhost') return route.abort();
        if (pathname === '/') return route.fulfill({contentType: 'text/html', body: html(options)});
        if (/^\/static\/[\w/-]+\.(js|css)$/.test(pathname)) return route.fulfill({path: path.join(root, pathname)});
        const call = {path: pathname, query: Object.fromEntries(searchParams), method: request.method(),
            body: request.postData() ? request.postDataJSON() : null};
        requests.push(call);
        const {body, query} = call;
        const custom = await options.respond?.(call, env);
        if (custom) return custom === 'abort' ? route.abort() : route.fulfill(custom);
        let json = {ok: true};
        if (pathname.endsWith('/analyzer')) json = report(rows, query.week || today);
        else if (pathname === detail && query.commissions) json.items = [{category: 'Светильники', commission_percent: 15}];
        else if (pathname === '/other-products' && query.article) json.product = {...product(), marketplace: options.market};
        else if (pathname === detail && query.article) json.product = product(query.article, query.store);
        else if (pathname === detail || pathname === '/other-products') {
            const entry = product();
            if (options.market && options.market !== 'WB') entry.marketplace = options.market;
            json.products = [entry];
        } else if (pathname.endsWith('/calculator/verify')) Object.assign(json, {margin: 321, roi: 88});
        else if (pathname.endsWith('/reports/target-price')) json.rows = [{store_slug: query.store, article: query.article, target_price: 777}];
        else if (pathname === save) json.settings = {...body, store_slug: 'tris', marketplace: 'WB', delivery_with_returns: 79, paid_acceptance_cost: 3};
        else if (pathname === preview) json.accepted = [{...body.data[0], product_id: body.data[0].store_slug + ':' + body.data[0].article,
            quarantine_risk: true, base_price: 1500, previous_base_price: 1300,
            previous_retail_price: 1000, display_retail_price: 1400, previous_discount: 12, discount: 10,
            predicted_spp_price: 1200, predicted_wallet_price: 1170}];
        else if (pathname === submit) json.job_id = 'job-A';
        else if (pathname.includes('/prices/jobs/')) Object.assign(json, {status: 'success', result: {accepted_product_ids: ['tris:' + first]}});
        else if (pathname.startsWith(noteApi)) json.note = {id: 42, note: body.note, action_date: today, user_name: 'Тест', can_edit: true, created_at: today};
        else if (pathname.includes('/product-comments/')) json.items = [];
        else return route.abort();
        return route.fulfill({json});
    });
    await p.goto('http://localhost/');
    await p.locator(options.unit ? '#ue1c-product-rows tr[data-product-id]' : '#tbody tr').first().waitFor();
    return env;
}

async function select(p, article = first) {
    await p.click(button(article));
    await p.waitForSelector('#ue1c-detail.is-open');
}
async function opened(t, options = {}) {
    const env = await setup(t, options);
    if (options.unit) await env.p.locator('#ue1c-product-rows [data-product-open]').first().click();
    else await select(env.p);
    await env.p.waitForSelector(price);
    return env;
}
async function prepare(p) {
    await p.fill('#ue1c-spp-price-input', '1200');
    await p.click('#ue1c-save-price');
}
async function params(p) {
    await p.click(tab('params'));
    for (const [key, value] of Object.entries({delivery_wb_rub: 70, return_cost_rub: 35, volume_l: 2, storage_wb_rub: 0})) {
        await p.fill(param(key), String(value));
    }
}
const failure = (status, error) => ({status, json: {ok: false, error, detail: error}});
const noWrites = requests => requests.filter(r => r.method !== 'GET' && !r.path.endsWith('/calculator/verify'));

// allureid: 08fd1754-da22-47f6-9692-9d035ed3d3d5
test('К1. Открытие товара', async t => {
    // Given
    const {p, details, calls} = await setup(t);
    assert.equal(calls(detail).length, 0);
    // When
    await select(p);
    await p.waitForSelector(price);
    await p.click('#ue1c-drawer-meta [data-copy-value]');
    // Then
    assert.deepEqual(details().map(c => c.query), [{data:'1', store:'tris', article:first, period_days:'7'}]);
    assert.equal(calls(detail).length, 2);
    assert.equal(await p.textContent('#ue1c-drawer-title'), 'Лампа ' + first);
    assert.match(await p.getAttribute('#ue1c-drawer-product-link','href'), /catalog\/123\/detail/);
    assert.equal(await p.evaluate(() => navigator.clipboard.readText()), first);
});

// allureid: 4853d068-fd16-4d6c-a2e0-ec31f03ea746
test('К1. Периоды', async t => {
    // Given
    const {p, details} = await setup(t);
    // When
    for (const date of ['07.12','30.11','23.11']) {
        await p.click('#prev-week');
        await waitText(p, '#week-label', date);
    }
    await select(p);
    await p.waitForSelector(price);
    // Then
    assert.equal(details()[0].query.period_days, '7');
    assert.match(await p.innerText('#ue1c-detail'), /07\.12.*13\.12/);
    assert.match(await p.textContent('#ue1c-chart'), /01\.12.*14\.12/s);
    await p.click(tab('analyzer'));
    await waitText(p, '#note-history', /записей/);
    assert.match(await p.innerText('#drawer-body'), /23\.11.+29\.11/);
});

// allureid: ce6b2751-cb16-4e8b-9847-e25db08a457e
test('К2. Полнота информации', async t => {
    // Given
    const {p} = await opened(t);
    const {p: unit} = await opened(t, {unit:true});
    // When
    async function values(page) {
        await waitText(page, '#ue1c-price-metrics', '321');
        await page.click('label[for="ue1c-calculator-mode"]');
        const inputs = await page.locator('[data-calculator-input]').evaluateAll(list => list.map(el => el.value));
        await page.click(tab('params'));
        return [await page.innerText('#ue1c-drawer-meta'), inputs, await page.innerText('#ue1c-parameter-groups')];
    }
    const actual = await values(p);
    // Then
    assert.deepEqual(actual, await values(unit));
    assert.match(actual[0], /4[.,]8.*81/);
    assert.ok(actual[1].length > 15);
    assert.match(actual[2], /Товар.*Комиссии и налоги.*Продажи и реклама.*Логистика.*Хранение/s);
});

// allureid: 11578707-823a-4cb2-b232-b24b146b4a2b
test('К2. Неполные данные', async t => {
    // Given
    const record = product();
    record.details.purchase_cost = null;
    record.details.actual_advertising = 0;
    record.data_errors = ['Нет закупочной цены'];
    // When
    const {p} = await opened(t, {respond: c => c.query.article && c.path === detail && {json:{ok:true, product:record}}});
    await p.click(tab('params'));
    // Then
    const text = await p.innerText('#ue1c-parameter-groups');
    assert.match(text, /Закупочная цена\s*—/);
    assert.match(text, /Реклама факт\s*0/);
    await p.click(tab('economics'));
    assert.match(await p.innerText('#ue1c-detail'), /закупочн/i);
});

// allureid: 8bf1df70-e12d-42e0-9381-319c269d0ebe
test('К2, К8. Склейка', async t => {
    // Given
    const rows = [item(first), ...Array.from({length:20},(_,i) => item(String(500+i),'tris',20)),item(second,'tris',1)];
    const {p,details} = await opened(t,{rows});
    // When
    await p.click('#ue1c-glued-products [data-copy-value]');
    await p.click('[data-glued-product-open]');
    await waitText(p, '#ue1c-drawer-title', second);
    await p.waitForSelector(price);
    // Then
    assert.equal(await p.evaluate(() => navigator.clipboard.readText()),second);
    assert.equal(details().at(-1).query.article, second);
    assert.ok(await p.isVisible('tr.selected ' + button(second)));
    assert.equal(await p.inputValue(price),'800');
    await p.click(tab('analyzer'));
    assert.match(await p.innerText('#drawer-body'), /123 \/ L/);
});

// allureid: d9fecfb8-317b-4385-9f74-9dd46d612cc8
test('К3. Динамика и сравнение', async t => {
    // Given
    const {p} = await opened(t);
    // When
    for (const key of ['orders','stock','margin','ads','drr','price']) {
        await p.uncheck('[data-chart-series="'+key+'"]');
        await p.check('[data-chart-series="'+key+'"]');
    }
    await p.check('[data-chart-compare]');
    await p.locator('[data-chart-index]').last().dispatchEvent('mouseenter');
    await p.locator('[data-chart-index]').last().dispatchEvent('mousemove');
    // Then
    assert.equal(await p.locator('[data-chart-index]').count(),14);
    assert.match(await p.textContent('#ue1c-chart-tooltip'),/3\s*шт/);
    assert.match(await p.innerText('#ue1c-chart-daily-sales'),/3/);
    await p.click('#ue1c-detail-close');
    await select(p);
    assert.ok(await p.isChecked('[data-chart-compare]'));
});

// allureid: e62be4ff-69a3-4d6d-9366-179eb09730c3
test('К3. Пустая история', async t => {
    // Given
    const {p} = await opened(t, {respond:c => c.path === detail && c.query.article === second && {json:{ok:true,product:{...product(second),history:[]}}}});
    // When
    await select(p,second);
    await p.waitForFunction(() => document.getElementById('ue1c-price-input').value === '800');
    // Then
    assert.equal(await p.locator('[data-chart-index]').count(),0);
    assert.ok(await p.isDisabled('[data-chart-compare]'));
    await p.click(tab('params'));
    assert.ok(await p.isVisible(saveParams));
});

// allureid: bc3a85e2-e115-43e0-9708-84c00bfaae9e
test('К4. Пересчёт и проверка', async t => {
    // Given
    const {p,requests,calls} = await opened(t);
    // When
    await p.click('label[for="ue1c-calculator-mode"]');
    await p.fill('#ue1c-subject-select','Светильники');
    await p.press('#ue1c-subject-select','Tab');
    await p.fill(price,'1400');
    await waitText(p,'#ue1c-price-metrics',/321.*88.*777/s);
    // Then
    assert.equal(await p.inputValue('[data-calculator-input="commission"]'),'16');
    assert.notEqual(await p.inputValue('#ue1c-spp-price-input'),'720');
    assert.equal(calls(base+'/calculator/verify').at(-1).body.values.retail,1400);
    assert.deepEqual(noWrites(requests),[]);
});

// allureid: 5abeec80-8f2f-430e-a390-2e7bb94c7660
test('К4. Безубыточность и сброс', async t => {
    // Given
    const {p,requests} = await opened(t);
    const {p:unit} = await opened(t,{unit:true});
    // When
    for (const page of [p,unit]) await page.click('#ue1c-break-even');
    // Then
    assert.notEqual(await p.inputValue(price),'1000');
    assert.equal(await p.inputValue(price),await unit.inputValue(price));
    await p.click('#ue1c-calculator-reset');
    assert.equal(await p.inputValue(price),'1000');
    assert.deepEqual(noWrites(requests),[]);
});

// allureid: 6e681cdb-060a-4d4b-9ed7-54930e5f0284
test('К4. Сбой проверки', async t => {
    // Given
    const {p} = await opened(t,{respond:c => /verify|target-price/.test(c.path) && failure(500,'Недоступно')});
    // When
    await p.fill(price,'1350');
    await waitText(p, '#ue1c-price-metrics','сервер недоступен');
    // Then
    assert.equal(await p.inputValue(price),'1350');
    assert.doesNotMatch(await p.textContent('#ue1c-price-metrics'),/777/);
});

// allureid: 6b60e1bb-3dcb-4ccd-b860-cf8e1491a995
test('К5. Сохранение параметров', async t => {
    // Given
    const pending = gate();
    const {p,calls} = await opened(t,{respond:c => c.path === save && pending.promise});
    await params(p);
    // When
    await p.locator(saveParams).evaluate(el => {el.click(); el.click();});
    await p.waitForSelector(saveParams+':disabled');
    assert.ok(!await p.isEditable(param('delivery_wb_rub')));
    pending.resolve();
    await waitText(p,'#ue1c-toast','сохранены');
    // Then
    assert.deepEqual(calls(save).map(c=>c.body), [{article:first, delivery_wb_rub:70,return_cost_rub:35,volume_l:2,storage_wb_rub:0}]);
    assert.equal(calls(save)[0].method,'PUT');
    assert.match(await p.innerText('#ue1c-parameter-groups'), /79/);
    assert.ok(await p.isEditable(param('delivery_wb_rub')));
    await p.click(tab('economics'));
    await p.click('#ue1c-calculator-reset');
    assert.equal(await p.inputValue('[data-calculator-input="storageTotal"]'),'0');
    assert.equal(calls(submit).length,0);
});

// allureid: 393f7f89-3d07-48b0-90eb-6e3004efed28
test('К5. Недопустимое значение', async t => {
    // Given
    const {p,calls} = await opened(t);
    await p.click(tab('params'));
    // When
    for (const value of ['-1','','1000001']) {
        await p.fill(param('volume_l'),value);
        await p.click(saveParams);
    }
    // Then
    await waitText(p,'#ue1c-toast','Проверьте');
    assert.equal(calls(save).length,0);
});

// allureid: 8f4c773a-f2bf-46e8-ba10-6a6eeee44241
test('К5. Сбой записи параметров', async t => {
    // Given
    const {p} = await opened(t,{respond:c => c.path===save && failure(500,'Сбой сохранения')});
    await params(p);
    // When
    await p.click(saveParams);
    // Then
    await waitText(p,'#ue1c-toast','Сбой сохранения');
    assert.equal(await p.inputValue(param('delivery_wb_rub')),'70');
    assert.ok(await p.isEnabled(saveParams));
});

// allureid: b44efd0c-a0f2-48ef-b66f-d051425621b4
test('К6. Проверка и отмена', async t => {
    // Given
    const {p,calls} = await opened(t);
    // When
    await prepare(p);
    await p.waitForSelector(send);
    // Then
    assert.match(await p.innerText('#ue1c-price-confirm-product'), /123 \/ M/);
    assert.match(await p.innerText('#ue1c-price-confirm-grid'),/Скидка продавца/);
    assert.match(await p.innerText('#ue1c-price-confirm-warning'),/карантин/);
    await p.click('#ue1c-price-confirm-cancel');
    assert.equal(calls(submit).length,0);
    assert.equal(calls(preview).length,1);
});

// allureid: 723fafa6-3e9e-4e36-9218-5eca79cc783a
test('К6. Отказ при проверке цены', async t => {
    // Given
    const {p,calls} = await opened(t,{respond:c=>c.path===preview && {json:{errors:[{error:'Недопустимая цена'}],accepted:[]}}});
    // When
    await prepare(p);
    // Then
    await waitText(p,'#ue1c-toast','Недопустимая цена');
    assert.equal(calls(submit).length,0);
    assert.ok(!await p.isVisible(send));
});

// allureid: 143318be-25e2-4822-ad83-d4ec7c1ba9ad
test('К6. Подтверждение и защита от повтора', async t => {
    // Given
    const statuses = ['queued','running','success'];
    const {p,calls,details} = await opened(t,{respond:c => {
        if (c.path.includes('jobs/')) return {json:{status:statuses.shift(), result:{accepted_product_ids:['tris:' + first]}}};
        if (c.path === detail && c.query.article && !statuses.length) {
            const fresh = product();
            fresh.price.current = 1500;
            return {json:{ok:true,product:fresh}};
        }
    }});
    // When
    await prepare(p);
    await p.locator(send).evaluate(el => {el.click(); el.click();});
    await waitText(p, '#ue1c-toast','в фоне');
    const locked = await p.isDisabled('#ue1c-save-price');
    await p.locator('#ue1c-toast').filter({hasText:'применена'}).waitFor({timeout:9500});
    // Then
    assert.deepEqual(calls(submit).map(c=>c.body), [{data:[{store_slug:'tris',article:first,target_price:1200,target_kind:'spp'}]}]);
    assert.deepEqual(statuses,[]);
    assert.ok(locked);
    assert.ok(await p.isEnabled('#ue1c-save-price'));
    assert.equal(details().length,2);
    assert.equal(await p.inputValue(price),'1500');
    assert.ok(calls('/api/analytics/analyzer').length>1);
});

// allureid: 4b77b3e1-e543-4d9f-a1ce-f3b8839ffbe2
test('К6. Ошибка отправки', async t => {
    // Given
    const {p,calls} = await opened(t,{respond:c=>c.path===submit && failure(500,'Задание не создано')});
    // When
    await prepare(p);
    await p.click(send);
    // Then
    await waitText(p, '#ue1c-toast','Задание не создано');
    assert.equal(calls(submit).length,1);
    assert.ok(await p.isEnabled(send));
});

// allureid: 1d6a9150-d57f-48ee-a671-a3d788748150
test('К6. Возобновление наблюдения', async t => {
    // Given
    const status = submit+'/jobs/job-A';
    const {p,calls} = await opened(t,{respond:(c,e) => c.path===status && (e.calls(status).length===1?'abort':{json:{status:'error',error:'Отказ WB'}})});
    // When
    await prepare(p);
    await p.click(send);
    await p.waitForSelector('#ue1c-price-confirm-modal:not(.is-open)',{state:'attached'});
    await p.click('#ue1c-detail-close');
    await p.reload();
    await select(p,second);
    // Then
    await waitText(p, '#ue1c-toast','Отказ WB');
    assert.equal(calls(submit).length,1);
    assert.ok(calls(status).length>=2);
    assert.match(await p.innerText('#ue1c-drawer-title'), /123 \/ L/);
});

// allureid: 8f7081ec-1e79-4221-b3cd-42e90f07c6ea
test('К6. Применение при сбое обновления', async t => {
    // Given
    const {p,calls} = await opened(t,{respond:(c,e) => {
        if (c.path.includes('jobs/')) return {json:{status:'success',result:{warning:'Проверить скидку'}}};
        if (c.path.endsWith('/analyzer') && e.calls(submit).length) return failure(500,'Сбой обновления');
    }});
    // When
    await prepare(p);
    await p.click(send);
    // Then
    await waitText(p,'#ue1c-toast',/применена.*[Оо]бнов.*Проверить скидку/s);
    assert.equal(calls(submit).length,1);
});

// allureid: 6887b01d-bea9-41e1-b586-f406fa037ac1
test('К6, К7. Устаревший расчёт цены', async t => {
    // Given
    const hold = gate();
    const {p,calls} = await opened(t,{respond:c => c.path === preview && hold.promise});
    // When
    await prepare(p);
    await p.fill(price,'1400');
    const answer = p.waitForResponse(r=>r.url().endsWith(preview));
    hold.resolve();
    await answer;
    await p.waitForSelector('#ue1c-save-price:enabled');
    // Then
    assert.ok(!await p.isVisible(send));
    assert.equal(calls(submit).length,0);
    const response = p.waitForResponse(r => r.url().endsWith(preview));
    await p.click('#ue1c-save-price');
    await response;
    await p.waitForSelector(send);
    await p.keyboard.press('Escape');
    assert.equal(calls(submit).length,0);
});

// allureid: 9b03765e-83d7-457f-b63a-f0b15df7d98e
test('К7. Нет права на изменение', async t => {
    // Given
    const {p:reader} = await opened(t,{canEdit:false});
    const {p,calls} = await opened(t,{respond:c=>c.path===save && failure(403,'Доступ отозван')});
    // When
    await reader.click(tab('params'));
    await params(p);
    await p.click(saveParams);
    // Then
    assert.ok(await reader.isDisabled(saveParams));
    assert.ok(await reader.isDisabled('#ue1c-save-price'));
    await waitText(p,'#ue1c-toast','Доступ отозван');
    assert.equal(calls(save).length,1);
    assert.ok(await p.isDisabled(saveParams));
    assert.ok(await p.isDisabled('#ue1c-save-price'));
    assert.equal(calls(submit).length,0);
});

// allureid: ec535e15-4ae9-4d98-81eb-cea059422a7f
test('К7. Запрет чтения', async t => {
    // Given
    const {p,requests} = await opened(t,{respond:c => c.query.article===second && failure(403,'Нет доступа к магазину')});
    // When
    await select(p,second);
    // Then
    await waitText(p,'#ue1c-detail','Нет доступа к магазину');
    assert.ok(!await p.isVisible(price));
    assert.ok(!await p.isVisible(saveParams));
    assert.deepEqual(noWrites(requests),[]);
});

// allureid: d0994267-a0de-4c6b-a4e5-25916c17f158
test('К7. Товар не найден', async t => {
    // Given
    const {p,details} = await setup(t,{respond:c=>c.query.article && failure(404,'Товар не найден')});
    // When
    await select(p);
    await waitText(p,'#ue1c-detail','Товар не найден');
    await p.click(tab('analyzer'));
    // Then
    assert.ok(await p.isVisible('#note-input'));
    assert.deepEqual(details().map(c=>c.query.article), [first]);
});

// allureid: 3266506a-e7e2-44e4-a64e-a181e870e4d8
test('К7. Сетевой сбой', async t => {
    // Given
    const {p,details} = await setup(t,{respond:(c,e)=>c.path===detail && c.query.article && e.details().length===1 && 'abort'});
    // When
    await select(p);
    await p.click(tab('analyzer'));
    await p.fill('#note-input','Черновик');
    await p.click(tab('economics'));
    await p.click('#ue1c-detail-retry');
    // Then
    await p.waitForSelector(price);
    assert.equal(details().length,2);
    assert.equal(await p.inputValue('#note-input'),'Черновик');
});

// allureid: 6e0c46c5-545f-49ff-a462-02322dae1a9e
test('К7. Гонка ответов', async t => {
    // Given
    const hold = gate();
    const {p} = await setup(t,{respond:c=>c.query.article===first && hold.promise});
    // When
    await select(p);
    await select(p,second);
    await p.waitForSelector(price);
    hold.resolve();
    await waitText(p, '#ue1c-price-metrics','321');
    // Then
    assert.equal(await p.inputValue(price),'800');
    assert.equal(await p.innerText('#ue1c-drawer-title'),'Лампа ' + second);
    assert.equal(await p.locator('[data-chart-index]').count(),14);

    const result = gate();
    const env = await opened(t,{respond: c => c.path.includes('jobs/') && result.promise});
    await prepare(env.p);
    await env.p.click(send);
    await env.p.waitForSelector(send, {state:'hidden'});
    await select(env.p,second);
    await env.p.waitForSelector(price);
    await env.p.click(tab('params'));
    result.resolve();
    await waitText(env.p,'#ue1c-toast','применена');
    assert.deepEqual(env.details().map(c=>c.query.article), [first,second]);
    assert.ok(await env.p.isVisible(saveParams));
});

// allureid: 36e06da3-ccaf-476a-a04b-3b8b55871fbd
test('К7. Закрытие во время загрузки', async t => {
    // Given
    const hold = gate();
    const {p} = await setup(t,{respond:c=>c.query.article && hold.promise});
    await select(p);
    // When
    await p.click('#ue1c-detail-close');
    hold.resolve();
    await p.waitForLoadState('networkidle');
    // Then
    assert.ok(!await p.isVisible('#ue1c-detail'));
    assert.ok(await p.isVisible(button()));
});

// allureid: ab5314fb-070f-4905-8e8b-972e6d54753b
test('К8. Комментарии и черновики', async t => {
    // Given
    const noteSaved = gate();
    const {p,calls,requests} = await setup(t,{respond: c => c.path === noteApi && noteSaved.promise});
    await p.click('[data-note="tris:123 / M"][data-day="0"]');
    await p.fill('#note-input','План');
    // When
    await select(p,second);
    await p.click(tab('analyzer'));
    assert.equal(await p.inputValue('#note-input'),'');
    await p.click(button());
    await p.click(tab('analyzer'));
    assert.equal(await p.inputValue('#note-input'),'План');
    await p.click('#save-note');
    await params(p);
    await p.click(saveParams);
    await waitText(p,'#ue1c-toast','сохранены');
    await p.click(tab('analyzer'));
    noteSaved.resolve();
    await waitText(p,'#note-history','План');
    await p.fill('#note-input','Готово');
    await p.click('#save-note');
    // Then
    await waitText(p,'#note-history','Готово');
    assert.deepEqual(calls(noteApi)[0].body,{store:'tris',article:first,day:today,note:'План'});
    assert.equal(calls(noteApi+'/42')[0].body.previous_note,'План');
    assert.ok(!requests.some(r=>r.path.includes('product-comments')));
});

// allureid: 2c010a8b-dd1a-4e95-8a63-a93e0d4d7873
test('К8. История и конфликт', async t => {
    // Given
    const row = item(first);
    row.noteHistory = [{id:15,note:'Вчера',action_date:'2026-12-13',created_at:today,can_edit:false},
        {id:16,note:'Сегодня',action_date:today,created_at:today,can_edit:true}];
    const {p,calls} = await opened(t,{rows:[row],respond:c=>c.path===noteApi+'/16' && failure(409,'Конфликт версий')});
    // When
    await p.click(tab('analyzer'));
    await p.fill('#note-input','Мой текст');
    await p.click('#save-note');
    // Then
    await waitText(p,'#toast','Конфликт');
    assert.equal(await p.locator('[data-edit-note="15"]').count(),0);
    assert.equal(await p.inputValue('#note-input'),'Мой текст');
    assert.equal(calls(noteApi+'/16').length,1);
});

// allureid: 3e5181d7-c337-4fdd-a23f-ce8baed55291
test('К8. Состояние таблицы', async t => {
    // Given
    const rows = Array.from({length:26},(_,i)=>item(String(500+i),'tris',100-i));
    rows.push(item('590','rimili',1));
    const {p,calls} = await setup(t,{rows});
    await p.fill('#search','Лампа');
    await p.click('#columns-toggle');
    await p.click('#groups-list [data-section="team"] summary');
    await p.click('[data-pin="team:manager"]');
    if (await p.isVisible('#columns-done')) await p.click('#columns-done');
    await p.locator('#table').evaluate(table => {
        const index = key => window.CheckStockAnalyzer.fields.find(c => c.key === key).index;
        table._tfAdapter.filter({[index('project')]: new Set(['TRIS'])});
        table._tfAdapter.sort(index('fact'), 'asc');
    });
    await p.click('#page-next');
    await p.click(button('505'));
    await p.click(tab('analyzer'));
    await p.fill('#note-input','Не потерять');
    await params(p);
    const snapshot = () => p.evaluate(()=>['#week-label','#page-number','tr.selected'].map(s=>document.querySelector(s)?.textContent)
        .concat(document.querySelector('#search').value,document.querySelectorAll('tr.selected .frozen').length,
            document.querySelector('#table-scroll').scrollLeft,
            [[...document.querySelectorAll('#tbody [data-row]')].map(tr=>tr.dataset.row)]));
    await p.locator('#table-scroll').evaluate(el=>el.scrollLeft=70);
    const before = await snapshot();
    assert.deepEqual(before.at(-1),['tris:505','tris:504','tris:503','tris:502','tris:501','tris:500']);
    // When
    await p.click(saveParams);
    await waitText(p,'#ue1c-toast','сохранены');
    // Then
    assert.ok(calls('/api/analytics/analyzer').length>1);
    assert.deepEqual(await snapshot(),before);
    assert.equal(await p.inputValue('#note-input'),'Не потерять');
});

// allureid: 2c2021e0-bb53-451a-901f-fa0528895dab
test('К8. Экран и клавиатура', async t => {
    // Given
    const {p} = await setup(t);
    // When
    for (const width of [1440,1024,390]) {
        await p.setViewportSize({width,height:800});
        await p.focus(button());
        await p.keyboard.press('Enter');
        await p.waitForSelector(price);
        assert.ok(await p.locator(tab('economics')).evaluate(el=>el===document.activeElement));
        await p.keyboard.press('Tab');
        await p.keyboard.press('Enter');
        await p.waitForSelector(saveParams);
        await p.press(tab('economics'),'Enter');
        const chart = await p.locator('#ue1c-chart').boundingBox();
        assert.ok(chart.width>200 && chart.x>=0 && chart.x+chart.width<=width+1,JSON.stringify(chart));
        await prepare(p);
        await p.waitForSelector(send);
        await p.keyboard.press('Escape');
        assert.ok(await p.isVisible(price));
        assert.ok(await p.locator('#ue1c-save-price').evaluate(el=>el===document.activeElement));
        await p.keyboard.press('Escape');
        await p.waitForSelector('#ue1c-detail',{state:'hidden'});
    }
    // Then
    assert.ok(await p.locator(button()).evaluate(el=>el===document.activeElement));
});

// allureid: 53501715-3172-4851-8a8b-81850a1046d1
test('К9. Юнитка WB', async t => {
    // Given
    const {p,calls} = await opened(t,{unit:true});
    // When
    await p.check('[data-chart-compare]');
    await params(p);
    await p.click(saveParams);
    await waitText(p,'#ue1c-toast','сохранены');
    await p.click(tab('economics'));
    await prepare(p);
    await p.click(send);
    // Then
    await waitText(p,'#ue1c-toast','применена');
    assert.equal(calls(save).length,1);
    assert.equal(calls(submit).length,1);
    assert.equal(await p.locator(tab('analyzer')).count(),0);
});

// allureid: 165ade2e-ad74-41a1-a4c8-039c42e7a85b
test('К9. Ozon', async t => {
    // Given
    const market = 'OZON';
    const analyzer = await setup(t,{market});
    const unit = await setup(t,{market,unit:true});
    // When
    await analyzer.p.click(button());
    await analyzer.p.waitForSelector('#drawer-body');
    await unit.p.locator('#ue1c-product-rows [data-product-open]').first().click();
    await unit.p.waitForSelector('#ue1c-detail.is-open');
    // Then
    assert.equal(await analyzer.p.locator('#ue1c-detail').count(),0);
    assert.equal(await unit.p.locator(tab('analyzer')).count(),0);
    assert.ok(![...analyzer.requests,...unit.requests].some(c=>c.path===detail||[save,preview,submit].includes(c.path)));
});

// allureid: 0c875b69-d9e7-4abd-96dc-dd3b324d4d5b
test('К9. Яндекс Маркет', async t => {
    // Given
    const market = 'YANDEX MARKET';
    const analyzer = await setup(t,{market});
    const unit = await setup(t,{market,unit:true});
    // When
    await analyzer.p.click(button());
    await analyzer.p.waitForSelector('#drawer-body');
    await unit.p.locator('#ue1c-product-rows [data-product-open]').first().click();
    await unit.p.waitForSelector('#ue1c-detail.is-open');
    // Then
    assert.equal(await analyzer.p.locator('#ue1c-detail').count(),0);
    assert.equal(await unit.p.locator(tab('analyzer')).count(),0);
    assert.ok(![...analyzer.requests,...unit.requests].some(c=>c.path===detail||[save,preview,submit].includes(c.path)));
});
