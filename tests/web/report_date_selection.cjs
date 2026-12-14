// Run with node --test tests/web/report_date_selection.cjs (playwright-core and Chrome).
const assert = require('node:assert/strict');
const {test, before, after} = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require('playwright-core');

const root = path.resolve(__dirname, '../..');
const read = file => fs.readFileSync(path.join(root, file), 'utf8').replace(/\r\n/g, '\n');
const initial = '2026-12-09';
const last = '2026-12-12';
const dashboard = 'economics/shared/dashboard';
const profit = 'economics/wb/unit-profit';
const rating = 'economics/wb/rating-report';
const ad = 'economics/yandex/advertising-report';
const config = {
    stores: [{slug: 'shop', name: 'Магазин'}], formats: {}, endpoint: '/ads',
    dateFrom: initial, dateTo: last, date_from: initial, date_to: last,
    defaultDateFrom: initial, defaultDateTo: last, periodFrom: initial, periodTo: last,
    lastCompleteDay: '2026-12-13', productsEndpoint: '/products', dataEndpoint: '/profit',
    periodMode: 'custom', marketplace: 'WB',
};

function include(file) {
    return read('templates/' + file).replace(/<!-- include: ([\w./-]+) -->/g, (_, name) => include(name));
}

function markup(view, settings = config) {
    const html = '<script src="/static/common/ui.js"></script>' + include(view + '.html');
    const fragments = {};
    for (const [, module] of html.matchAll(/src="\/static\/([\w/-]+)\.js/g)) {
        const file = path.join('templates', path.dirname(module), 'client', path.basename(module) + '.html');
        if (!fs.existsSync(path.join(root, file))) continue;
        for (const [, name, body] of read(file).matchAll(/<!-- template: ([\w-]+) -->\n(.*?)\n<!-- endtemplate -->/gs)) {
            fragments[module + '/' + name] = body;
        }
    }
    const templates = JSON.stringify(fragments).replaceAll('<', '\\u003c');
    return '<!doctype html><meta charset="utf-8"><script type="application/json" id="client-templates">' +
        templates + '</script>' + html.replace(/\$\w+_config\b/g, JSON.stringify(settings));
}

let browser;
before(async () => { browser = await chromium.launch({channel: 'chrome'}); });
after(async () => { await browser?.close(); });

async function open(t, view, {noPicker = false, dynamic = false} = {}) {
    const page = await browser.newPage({locale: 'ru-RU', timezoneId: 'Europe/Moscow'});
    page.setDefaultTimeout(5000);
    const errors = [];
    t.after(async () => {
        await page.close();
        assert.deepEqual(errors, []);
    });
    page.on('pageerror', e => errors.push(e.stack));
    const requests = [];
    const html = dynamic ? markup('economics/ozon/dashboard', {
        ...config, marketplace: 'OZON', ozonPreview: true, placeholderMode: true, periodSelection: true,
    }) : markup(view);
    if (noPicker) await page.addInitScript(() => { delete HTMLInputElement.prototype.showPicker; });
    if (view === profit || view === dashboard) await page.clock.install();
    // Only local templates, styles and scripts. No network requests leave this context.
    await page.route('**/*', route => {
        const url = new URL(route.request().url());
        if (url.pathname === '/') return route.fulfill({contentType: 'text/html', body: dynamic ? '<!doctype html><meta charset="utf-8"><main></main>' : html});
        if (/^\/static\/[\w/-]+\.(js|css)$/.test(url.pathname)) {
            return route.fulfill({path: path.join(root, url.pathname)});
        }
        requests.push(url);
        const options = {stores: [], brands: [], subjects: [], managers: [], articles: []};
        return route.fulfill({json: {
            ok: true, products: [], rows: [], totals: [], stores: [], categories: [], coverage: {},
            filters: options, options, comments: [], pagination: {}, page: 1, total: 0, page_size: 50,
            summary: {problem: 0, healthy: 0, no_data: 0}, period: {date_from: initial, date_to: last},
        }});
    });
    await page.goto('http://localhost/');
    if (dynamic) {
        await page.locator('main').evaluate((main, text) => { main.innerHTML = text; }, html);
        const scripts = await page.locator('main script[src]').evaluateAll(nodes => nodes.map(node => node.src));
        for (const url of scripts) await page.addScriptTag({url});
    }
    await page.waitForLoadState('networkidle');
    assert.deepEqual(errors, []);
    requests.length = 0;
    const field = selector => {
        const label = page.locator(selector).locator('xpath=ancestor::label[1]');
        return {
            text: label.locator('input[type=text]'),
            native: label.locator('input[type=date]'),
            button: label.locator('button'),
        };
    };
    const [start, end] = {
        [dashboard]: ['#ue1c-period-from', '#ue1c-period-to'],
        [rating]: ['#rating-date-from', '#rating-date-to'],
        [ad]: ['[name=date_from]', '[name=date_to]'],
        [profit]: ['#ue1cr-date-from', '#ue1cr-date-to'],
    }[view];
    return {page, requests, from: field(start), to: field(end)};
}

const selected = field => field.text.evaluate(input => input.value.slice(input.selectionStart, input.selectionEnd));
const invalid = field => field.text.evaluate(input => input.validationMessage);
const submit = page => page.locator('#ym-ad-filters [type=submit]').click();
const sent = async (page, pathname, action) => {
    const [request] = await Promise.all([
        page.waitForRequest(req => new URL(req.url()).pathname === pathname),
        action(),
    ]);
    return new URL(request.url()).searchParams;
};

// allureid: a834e52d-3dd7-4d46-9075-5d05f6e502b5
test('Клик выделяет весь текст даты и не открывает календарь', async t => {
    const {from, requests} = await open(t, rating);
    await from.native.evaluate(input => { input.showPicker = () => { input.dataset.open = 'yes'; }; });
    await from.text.click();
    assert.equal(await from.native.getAttribute('data-open'), null);
    assert.equal(await selected(from), '09.12.2026');
    assert.equal(requests.length, 0);
});

// allureid: 8c7748ad-1f9b-4d53-bec8-66a3d285c4e3
test('Tab и Shift+Tab выделяют дату при входе в поле', async t => {
    const {from, to, page} = await open(t, rating);
    await from.text.focus();
    await page.keyboard.press('Tab');
    await page.keyboard.press('Tab');
    assert.equal(await selected(to), '12.12.2026');
    await page.keyboard.press('Shift+Tab');
    await page.keyboard.press('Shift+Tab');
    assert.equal(await selected(from), '09.12.2026');
});

// allureid: 890f9933-818b-478d-aefc-1eef15a55ab6
test('Посимвольная замена не выделяет заново уже набранные цифры', async t => {
    const {from, to, page} = await open(t, ad);
    await to.text.click();
    await page.keyboard.type('10.12.2026');
    assert.equal(await to.text.inputValue(), '10.12.2026');
    assert.equal(await to.native.inputValue(), '2026-12-10');
    assert.equal(await from.native.inputValue(), initial);
});

// allureid: 577a97da-4161-40f9-b753-9c027da0be15
test('Выбор в календаре меняет одну границу без отправки', async t => {
    const {from, to, requests} = await open(t, ad);
    await from.text.fill('08.12.2026');
    await from.native.evaluate(input => {
        input.showPicker = () => {
            input.dataset.openedFor = input.value;
            input.value = '2026-12-09';
            input.dispatchEvent(new Event('input', {bubbles: true}));
            input.dispatchEvent(new Event('change', {bubbles: true}));
        };
    });
    await from.button.click();
    assert.equal(await from.native.getAttribute('data-opened-for'), '2026-12-08');
    assert.equal(await from.text.inputValue(), '09.12.2026');
    assert.equal(await to.native.inputValue(), last);
    assert.equal(requests.length, 0);
});

// allureid: 87a500de-248f-44e2-a973-f87856e15f83
test('Ручной ввод и отправка работают без showPicker', async t => {
    const {from, page} = await open(t, ad, {noPicker: true});
    await from.button.click();
    assert.equal(await from.native.evaluate(input => document.activeElement === input), true);
    assert.ok((await from.native.boundingBox()).width >= 110);
    await from.text.fill('09.12.2026');
    const query = await sent(page, '/ads', () => submit(page));
    assert.equal(query.get('date_from'), initial);
});

// allureid: f9fb2168-2653-4a4a-8b27-b06a2028b2d5
test('Дата високосного дня проходит в обе стороны без сдвига', async t => {
    const {page} = await open(t, rating);
    const value = await page.evaluate(() => {
        const {isoDate, displayDate} = window.CheckStockReportDaily;
        const iso = isoDate('29.02.2024');
        return [iso, displayDate(iso)];
    });
    assert.deepEqual(value, ['2024-02-29', '29.02.2024']);
});

// allureid: 0d1bf731-11e2-431d-aa65-e9f649293fae
test('Несуществующий день остаётся видимым до исправления', async t => {
    const {from, page, requests} = await open(t, ad);
    await from.text.fill('31.02.2026');
    await submit(page);
    assert.ok(await invalid(from));
    assert.equal(await from.text.inputValue(), '31.02.2026');
    assert.equal(requests.length, 0);
    await from.text.fill('10.12.2026');
    const query = await sent(page, '/ads', () => submit(page));
    assert.equal(query.get('date_from'), '2026-12-10');
    assert.equal(requests.length, 1);
});

// allureid: 8d5a2144-067b-4cfe-b521-59124fc609b6
test('Незаконченная дата не отправляется', async t => {
    const {from, page, requests} = await open(t, ad);
    await from.text.fill('09.12.');
    await submit(page);
    assert.ok(await invalid(from));
    assert.equal(await from.text.inputValue(), '09.12.');
    assert.equal(requests.length, 0);
});

// allureid: 54bd30ff-b2ee-4fb0-b982-10578715cc2d
test('Пустой конец периода блокирует формирование прибыли', async t => {
    const {to, page, requests} = await open(t, profit);
    await to.text.fill('');
    await page.locator('#ue1cr-submit').click();
    assert.ok(await invalid(to));
    assert.equal(requests.length, 0);
});

// allureid: f491cab3-ab38-4e97-b564-8e652f0b78fc
test('Обратный диапазон не меняет отчёт', async t => {
    const {from, to, page, requests} = await open(t, dashboard);
    await from.text.fill('12.12.2026');
    await to.text.fill('09.12.2026');
    await page.locator('#ue1c-period-apply').click();
    assert.match(await page.locator('#ue1c-toast').innerText(), /не позже/);
    assert.equal(requests.length, 0);
});

// allureid: 9d545bfd-2a57-4853-841e-726dd268ff01
test('Лимит последнего завершённого дня действует и при ручном вводе', async t => {
    const {to, page, requests} = await open(t, dashboard);
    assert.equal(await to.native.getAttribute('max'), '2026-12-13');
    await to.text.fill('14.12.2026');
    await page.locator('#ue1c-period-apply').click();
    assert.match(await page.locator('#ue1c-toast').innerText(), /завершённые дни/);
    assert.equal(requests.length, 0);
});

// allureid: 107af370-bcda-4213-941a-2f3a2efc69a4
test('Рекламный отчёт отправляет по одной ISO-дате и выбранный магазин', async t => {
    const {to, page} = await open(t, ad);
    assert.ok((await to.text.boundingBox()).width >= 110);
    await page.locator('[name=store]').selectOption('shop');
    await to.text.fill('09.12.2026');
    const query = await sent(page, '/ads', () => submit(page));
    assert.deepEqual(query.getAll('date_from'), [initial]);
    assert.deepEqual(query.getAll('date_to'), [initial]);
    assert.equal(query.get('store'), 'shop');
});

// allureid: 649175aa-7648-44f4-a98b-829c8f0690d7
test('Семидневный период обновляет текст и календарь', async t => {
    const {from, to, page} = await open(t, dashboard);
    await from.text.fill('08.12.2026');
    const [refresh] = await Promise.all([
        page.waitForResponse(response => new URL(response.url()).pathname === '/products'),
        page.clock.fastForward(310000),
    ]);
    await refresh.finished();
    await page.waitForLoadState('networkidle');
    assert.equal(await from.text.inputValue(), '08.12.2026');
    const params = await sent(page, '/products', () => page.locator('#ue1c-period-days').selectOption('7'));
    assert.equal(params.get('period_days'), '7');
    assert.equal(await from.text.inputValue(), '07.12.2026');
    assert.equal(await from.native.inputValue(), '2026-12-07');
    assert.equal(await to.text.inputValue(), '13.12.2026');
    assert.equal(await to.native.inputValue(), '2026-12-13');
});

// allureid: ace2d46e-a55b-4f59-a77f-c86973b242d2
test('Enter применяет один день один раз', async t => {
    const {from, to, page, requests} = await open(t, dashboard);
    await to.text.fill('09.12.2026');
    await from.text.fill(await to.text.inputValue());
    const params = await sent(page, '/products', () => from.text.press('Enter'));
    assert.equal(params.get('date_from'), initial);
    assert.equal(params.get('date_to'), initial);
    assert.equal(await page.locator('#ue1c-period-days').inputValue(), 'custom');
    assert.equal(requests.filter(url => url.pathname === '/products').length, 1);
});

// allureid: e168b5aa-cd73-4a61-9bed-d16ac448d69f
test('При неверной дате нет фонового запроса и скачивания Excel', async t => {
    const {from, page, requests} = await open(t, profit);
    await sent(page, '/profit', () => page.locator('#ue1cr-submit').click());
    await page.locator('#ue1cr-submit:not([disabled])').waitFor();
    requests.length = 0;
    await from.text.fill('31.02.2026');
    await page.clock.fastForward(310000);
    await page.locator('#ue1cr-export').click();
    assert.equal(await from.text.inputValue(), '31.02.2026');
    assert.ok(await invalid(from));
    assert.equal(requests.length, 0);
});

// allureid: 39938801-4db6-49d3-a08a-f8423ed3cd56
test('Позднее и повторное подключение оставляет одно управление календарём', async t => {
    const {from, page} = await open(t, dashboard, {dynamic: true});
    assert.equal(await from.text.inputValue(), '09.12.2026');
    await page.evaluate(() => {
        window.CheckStockReportDaily.bindPeriod(document.getElementById('ue1c-period-from'), document.getElementById('ue1c-period-to'));
    });
    assert.equal(await from.button.count(), 1);
    let resume;
    const pending = new Promise(resolve => { resume = resolve; });
    await page.route('**/products?*', async route => {
        await pending;
        await route.fulfill({json: {ok: true, products: []}});
    });
    await page.locator('#ue1c-period-apply').click();
    assert.equal(await from.text.isDisabled(), true);
    assert.equal(await from.button.isDisabled(), true);
    resume();
    await page.locator('#ue1c-period-apply:not([disabled])').waitFor();
    assert.equal(await from.text.isEnabled(), true);
    assert.equal(await from.button.isEnabled(), true);
});
