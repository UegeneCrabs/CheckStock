const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { createRequire } = require('node:module');
const { resolve } = require('node:path');
const frontend = createRequire(resolve(__dirname, '../../frontend/package.json'));
const { JSDOM } = frontend('jsdom');
const { userEvent } = frontend('@testing-library/user-event');

const read = path => readFileSync(resolve(__dirname, '../..', path), 'utf8');
const templates = read('templates/economics/ozon/dashboard.html');
const base = '/api/unit-economics-1c/ozon/prices';
const closed = 'Результат не подтверждён. Блокировка снята. Сверьте цену в Ozon перед новой отправкой';
const busy = /уже выполняется изменение цены|идёт изменение цены/i;
const conflict = { detail: 'ozon_price_change_in_progress' };
const t = Date.parse('2026-12-17T10:00:00Z');
const at = seconds => new Date(t + seconds * 1000).toISOString();
const plan = { previous_price: 1000, price: 1100, previous_min_price: 800, min_price: 800, currency: 'RUB', old_price: 1600 };
const product = { id: 'gogol-17', article: 'A-17', store_slug: 'GOGOL', price: { base_price: { amount: 1000.25 } } };
const pending = ['checking', 'sending', 'verifying', 'uncertain'];
const flushed = () => new Promise(resolve => setImmediate(resolve));

function operation(state, extra = {}) {
    const sent = !['prepared', 'checking', 'changed', 'failed'].includes(state);
    return {
        state, id: 'X', store: product.store_slug, article: product.article, plan,
        created_at: at(-30), updated_at: at(0), expires_at: at(900),
        sent_at: sent ? at(0) : null, price_sent_at: sent ? at(0) : null,
        verification_deadline_at: sent ? at(900) : null, ...extra,
    };
}

function history(items, progress = items.some(item => pending.includes(item.state))) {
    return { items, price_change_in_progress: progress };
}

function clock(window, seconds) {
    let now = t + seconds * 1000;
    const queue = new Map();
    window.Date.now = () => now;
    window.setTimeout = (run, ms) => {
        const id = Symbol();
        queue.set(id, { run, at: now + ms });
        return id;
    };
    window.clearTimeout = id => queue.delete(id);
    return async elapsed => {
        const end = now + elapsed * 1000;
        for (let iteration = 0; iteration < 1000; iteration++) {
            await flushed();
            const next = [...queue].sort((a, b) => a[1].at - b[1].at)[0];
            if (!next || next[1].at > end) {
                now = end;
                return;
            }
            queue.delete(next[0]);
            now = next[1].at;
            next[1].run();
        }
        assert.fail('Таймеры не остановились');
    };
}

async function setup(context, initial, seconds = 0, card = product) {
    const { window } = new JSDOM(templates + '<main><div class="ue1c-table-card"></div>' +
        '<div id="ue1c-panel-economics"><div class="ue1c-calculator"></div></div>' +
        '<button id="ue1c-save-price">Сохранить цену</button></main>', { runScripts: 'outside-only' });
    context.after(() => window.close());
    const advance = clock(window, seconds);
    const root = window.document.querySelector('main');
    const get = selector => root.querySelector(selector);
    get('.ue1c-calculator').append(window.document.querySelector('#ozon-profit-prices-template').content.cloneNode(true));
    window.HTMLDialogElement.prototype.showModal = function () { this.open = true; };
    window.HTMLDialogElement.prototype.close = function () { this.open = false; this.dispatchEvent(new window.Event('close')); };
    window.HTMLElement.prototype.showPopover = function () { this.hidden = false; };
    window.HTMLElement.prototype.hidePopover = function () { this.hidden = true; };
    const calls = [], applied = [];
    const api = {
        prices: initial, preview: operation('prepared', { id: 'Y', expires_at: at(seconds + 180) }),
        confirm: operation('succeeded', { id: 'Y' }), check: initial.items[0],
        limits: { price: 1000.25, min_price: 800, currency: 'RUB' },
        table: body => body.items.map(item => ({ action_id: item.action_id, eligible: true,
            limit: { amount: 950, currency: 'RUB' }, boost_percent: item.price === '900' ? 8 : 5 })),
    };
    window.fetch = async (url, options) => {
        const action = url.split('?')[0].split('/').pop();
        const body = options.body && JSON.parse(options.body);
        calls.push({ action, url, method: options.method, body, time: window.Date.now() });
        const response = await (typeof api[action] === 'function' ? api[action](body, options.signal) : api[action]);
        if (response instanceof Error) throw response;
        return Response.json(response, { status: response.detail ? 409 : 200 });
    };
    const input = get('[data-ozon-price-input="base_price"]');
    input.value = '1100';
    window.OzonPricesUI = { snapshot: () => ({ productId: card.id, values: { base_price: input.valueAsNumber } }) };
    window.eval(read('static/economics/ozon/price-save.js'));
    const ui = window.OzonPriceSaveUI;
    const save = get('#ue1c-save-price');
    save.onclick = () => ui.preview(root);
    async function open(nextCard) {
        card = nextCard;
        ui.render(root, card, { canEdit: true, completed: op => applied.push(op.id) });
        await flushed();
        get('.ozon-price-history-toggle').click();
        await flushed();
    }
    await open(card);
    const find = action => calls.filter(item => item.action === action);
    const dialog = () => get('dialog[open]');
    const confirm = () => get('dialog[open] .ue1c-primary-button');
    const row = (index = 0) => root.querySelectorAll('.ozon-price-save-history-row button')[index];
    const visible = () => get('#ozon-price-history').textContent;
    async function preview() {
        assert.equal(save.disabled, false);
        save.click();
        await flushed();
    }
    function confirmations(...ids) {
        assert.deepEqual(find('confirm').map(({ url, method, body }) => ({ url, method, body })),
            ids.map(id => ({ url: base + '/' + id + '/confirm?store=GOGOL', method: 'POST', body: { confirmed: true } })));
    }
    return { window, ui, open, advance, root, get, dialog, input, save, confirm, row, visible, api, applied,
        calls, find, confirmations, preview };
}

// allureid: 25e8eaa1-3fa0-46ae-98d7-ae5152efbac7
test('S01 · Новый расчёт и одно явное подтверждение после закрытия', async context => {
    // Given
    const page = await setup(context, history([operation('closed_unconfirmed', { plan: { ...plan, price: 1050, min_price: 700 } })]));
    page.row().click();
    assert.ok(page.dialog().textContent.includes(closed));
    page.dialog().close();
    await page.advance(60);
    assert.equal(page.find('check').length, 0);
    const preview = Promise.withResolvers(), confirm = Promise.withResolvers();
    const fresh = operation('prepared', { id: 'Y', plan: { ...plan, previous_price: 1020, min_price: 760 }, expires_at: at(240) });
    page.api.preview = preview.promise;
    page.api.confirm = confirm.promise;
    // When
    await page.preview();
    assert.equal(page.confirm(), null);
    const body = page.find('preview')[0].body;
    assert.deepEqual([body.store, body.article, body.target_field, body.target_price], ['GOGOL', 'A-17', 'base_price', 1100]);
    preview.resolve(fresh);
    await flushed();
    assert.match(page.dialog().textContent, /1\s*020.*760/);
    const button = page.confirm();
    button.click();
    button.click();
    confirm.resolve(operation('checking', { id: 'Y' }));
    page.api.check = operation('verifying', { id: 'Y' });
    await page.advance(3);
    assert.deepEqual(page.applied, []);
    page.api.check = operation('succeeded', { id: 'Y' });
    page.api.prices = history([page.api.check, ...page.api.prices.items]);
    await page.advance(65);
    // Then
    page.confirmations('Y');
    assert.deepEqual(page.applied, ['Y']);
    assert.equal(page.find('check').length, 2);
});

// allureid: 1305f2ad-9b93-4633-a09e-5d145dbe7e7b
test('S02 · Закрытие второго шага не скрывает подтверждённый минимум', async context => {
    // Given
    const both = { plan: { ...plan, min_price: 750 }, minimum_verified_at: at(60), price_sent_at: at(120) };
    const page = await setup(context, history([operation('uncertain', both)]), 899);
    page.row().click();
    assert.match(page.dialog().textContent, /минимум подтверждён/i);
    assert.match(page.dialog().textContent, /750/);
    // When
    page.api.check = operation('closed_unconfirmed', { ...both, updated_at: at(900) });
    page.api.prices = history([page.api.check]);
    await page.advance(1);
    // Then
    assert.ok(page.dialog().textContent.includes(closed));
    page.dialog().close();
    page.row().click();
    assert.match(page.dialog().textContent, /минимум подтверждён/i);
    const count = page.calls.length;
    await page.advance(180);
    assert.equal(page.calls.length, count);
    assert.equal(page.find('preview').length, 0);
    page.confirmations();
});

// allureid: 1db1039f-1372-4e37-95db-25f1d7f5d478
test('S03 · После partial новый план меняет только цену', async context => {
    // Given
    const x = operation('partial', { plan: { ...plan, min_price: 750 }, minimum_verified_at: at(60), price_sent_at: null, issue: 'interrupted' });
    const page = await setup(context, history([x]));
    page.api.preview.plan = { ...plan, previous_min_price: 750, min_price: 750 };
    // When
    page.row().click();
    assert.match(page.dialog().textContent, /Минимум подтверждён.*750/);
    await page.advance(60);
    page.get('dialog footer button:last-child').click();
    await flushed();
    page.confirmations();
    page.confirm().click();
    await flushed();
    // Then
    const body = page.find('preview')[0].body;
    assert.deepEqual([body.target_price, body.minimum_only, body.new_min_price], [1100, false, null]);
    page.confirmations('Y');
    assert.match(page.visible(), /Минимум изменён/);
    assert.match(page.visible(), /Цена подтверждена/);
    assert.equal(page.find('check').length, 0);
});

// allureid: febe0c16-a929-4c8c-87ea-7af711251745
test('S04 · Подтверждение минимума из журнала с клавиатуры', async context => {
    // Given
    const page = await setup(context, history([]));
    const minimum = { plan: { ...plan, price: 1000.25, previous_price: 1000.25, min_price: 750 } };
    page.api.preview = operation('prepared', minimum);
    page.api.confirm = operation('succeeded', { ...minimum, minimum_verified_at: at(5), price_sent_at: null });
    page.input.value = '1000.25';
    page.get('.ozon-limits-toggle').click();
    await flushed();
    const input = page.get('[data-minimum-input]');
    input.value = '750';
    input.dispatchEvent(new page.window.Event('input'));
    // When
    await page.preview();
    page.get('dialog footer button').click();
    page.api.prices = history([page.api.preview]);
    page.row().click();
    assert.match(page.dialog().textContent, /1\s*000,25.*800.*750/);
    page.confirmations();
    page.confirm().focus();
    await userEvent.setup({ document: page.window.document }).keyboard('{Enter}');
    await flushed();
    // Then
    const body = page.find('preview')[0].body;
    assert.deepEqual([body.minimum_only, Number(body.new_min_price)], [true, 750]);
    page.confirmations('X');
    assert.match(page.get('.ozon-price-notice').textContent, /подтвердил новый минимум/);
    assert.equal(page.find('check').length, 0);
});

// allureid: 9da76fa6-6412-4d80-8a2c-35502cc9f2e6
test('S05 · Чужая занятость при пустой личной истории допускает новый предпросмотр', async context => {
    // Given
    const page = await setup(context, history([], true), 899);
    assert.match(page.visible(), busy);
    page.api.preview = conflict;
    // When
    const count = page.find('prices').length;
    await page.preview();
    assert.match(page.dialog().textContent, busy);
    assert.ok(page.find('prices').length > count);
    page.dialog().close();
    await page.advance(1);
    page.api.preview = operation('prepared', { id: 'Y', expires_at: at(1080) });
    page.api.prices = history([page.api.preview]);
    await page.preview();
    await page.advance(60);
    // Then
    assert.ok(page.confirm());
    assert.doesNotMatch(page.dialog().textContent, busy);
    assert.equal(page.find('preview').length, 2);
    assert.equal(page.find('check').length, 0);
    page.confirmations();
});

// allureid: 70024e76-9d40-4b32-9f59-8c547f7cda08
test('S06 · Конфликт при предпросмотре обновляет историю занятой пары', async context => {
    // Given
    const x = operation('rejected');
    const page = await setup(context, history([x]));
    assert.doesNotMatch(page.visible(), busy);
    const response = Promise.withResolvers();
    page.api.preview = response.promise;
    // When
    await page.preview();
    assert.equal(page.confirm(), null);
    page.api.prices = history([x], true);
    response.resolve(conflict);
    await flushed();
    // Then
    assert.match(page.dialog().textContent, busy);
    assert.match(page.visible(), busy);
    assert.equal(page.calls.at(-1).url, base + '?store=GOGOL&article=A-17');
    assert.equal(page.row(1), undefined);
    assert.equal(page.find('preview').length, 1);
    page.confirmations();
});

// allureid: 700fc9cb-6570-4f5b-9935-3df864aa7ce7
test('S07 · Старый settings_conflict при confirm не повторяет отправку', async context => {
    // Given
    const page = await setup(context, { items: [] });
    const x = operation('prepared');
    delete x.verification_deadline_at;
    Object.assign(page.api, { preview: x, confirm: { detail: 'settings_conflict' }, check: x });
    // When
    await page.preview();
    page.api.prices = { items: [x] };
    page.confirm().click();
    await flushed();
    // Then
    assert.match(page.get('.ozon-price-notice').textContent, busy);
    assert.equal(page.calls.at(-1).url, base + '?store=GOGOL&article=A-17');
    assert.match(page.visible(), /Не отправлено/);
    await page.advance(960);
    page.confirmations('X');
    assert.equal(page.find('preview').length, 1);
});

// allureid: 4b843aeb-9a42-497c-82d9-25dc7f3fd96a
test('S08 · Отдельный ответ о нулевом остатке', async context => {
    // Given
    const page = await setup(context, history([operation('rejected')]));
    page.api.preview = { detail: 'ozon_product_no_stock' };
    // When
    await page.preview();
    await page.advance(960);
    // Then
    assert.match(page.dialog().textContent, /приостановлена до появления остатка/);
    assert.doesNotMatch(page.dialog().textContent, busy);
    assert.equal(page.calls.at(-1).url, base + '?store=GOGOL&article=A-17');
    assert.equal(page.find('preview').length, 1);
    assert.equal(page.find('check').length, 0);
    page.confirmations();
});

function tabs(context, start) {
    return Promise.all(pending.map((state, index) => {
        const card = { ...product, article: 'A-' + (17 + index) };
        const item = operation(state, { article: card.article, expires_at: at(Math.min(start + 179, 900)) });
        return setup(context, history([item]), start, card);
    }));
}

// allureid: 114e4978-90b2-4299-8b31-8fa75f751abc
test('S09 · Четыре стадии завершают опрос после однократной сверки на границе', async context => {
    // Given
    const pages = await tabs(context, 870);
    // When
    for (const page of pages) {
        await page.advance(29);
        const now = page.window.Date.now;
        page.window.Date.now = () => t + 901000;
        page.window.document.dispatchEvent(new page.window.Event('visibilitychange'));
        page.window.Date.now = now;
        await page.advance(1);
        assert.equal(page.calls.at(-1).time, t + 900000);
        await page.advance(1800);
        const count = page.calls.length;
        await page.advance(900);
        // Then
        assert.equal(page.calls.length, count);
        assert.equal(page.find('preview').length, 0);
        assert.doesNotMatch(page.visible(), /Блокировка снята/);
        page.confirmations();
    }
    const late = await setup(context, history([operation('checking')]), 899);
    late.api.check = operation('sending', { sent_at: at(899), price_sent_at: at(899), verification_deadline_at: at(1799), updated_at: at(899) });
    await late.advance(1);
    await late.advance(899);
    assert.equal(late.calls.at(-1).time, t + 1799000);
    const page = pages[3];
    page.get('.ozon-price-save-history-content > button').click();
    await flushed();
    page.row().click();
    await flushed();
    page.dialog().close();
    page.api.preview = conflict;
    await page.preview();
    assert.match(page.dialog().textContent, busy);
    page.confirmations();
    const stalled = await setup(context, history([]), 890);
    stalled.api.confirm = operation('verifying', { id: 'Y' });
    stalled.api.check = (_body, signal) => new Promise((resolve, reject) => {
        signal.addEventListener('abort', () => reject(signal.reason));
    });
    await stalled.preview();
    stalled.confirm().click();
    await stalled.advance(11);
    assert.equal(stalled.save.disabled, false);
    assert.equal(stalled.calls.at(-1).time, t + 900000);
    stalled.confirmations('Y');
});

// allureid: 8abb93a7-2e5b-4bd9-a008-93a02771a24a
test('S10 · После трёх ошибок автоопрос останавливается, доступно ручное обновление', async context => {
    // Given
    const pages = await tabs(context, 60);
    for (const page of pages) {
        page.api.check = new Error('offline');
        // When
        await page.advance(35);
        const count = page.find('check').length;
        await page.advance(20);
        // Then
        assert.ok(count > 0 && count <= 3);
        assert.equal(page.find('check').length, count);
        assert.doesNotMatch(page.visible(), /Блокировка снята|Цена подтверждена/);
        assert.equal(page.find('preview').length, 0);
        page.confirmations();
    }
    const page = pages[2];
    page.api.prices = history([operation('closed_unconfirmed', { article: 'A-19', updated_at: at(900) })]);
    page.get('.ozon-price-save-history-content > button').click();
    await flushed();
    assert.ok(page.visible().includes(closed));
    const count = page.calls.length;
    await page.advance(1200);
    assert.equal(page.calls.length, count);
});

// allureid: 0399197e-1efd-422e-b95c-9a3849aa8f8e
test('S11 · Ответ на проверку прежней карточки не меняет другой магазин', async context => {
    // Given
    const page = await setup(context, history([operation('verifying')]));
    const delayed = Promise.withResolvers();
    page.api.check = delayed.promise;
    await page.advance(4);
    assert.equal(page.find('check')[0].url, base + '/X/check?store=GOGOL');
    // When
    page.api.prices = history([]);
    await page.open({ ...product, id: 'tris-17', store_slug: 'TRIS' });
    delayed.resolve(operation('succeeded'));
    await page.advance(12);
    page.api.preview = operation('prepared', { id: 'Y', store: 'TRIS', plan: { ...plan, previous_price: 1600, price: 1650 } });
    page.input.value = '1650';
    await page.preview();
    // Then
    assert.match(page.dialog().textContent, /TRIS.*1\s*600.*1\s*650/);
    const body = page.find('preview')[0].body;
    assert.deepEqual([body.store, body.article, body.target_price], ['TRIS', 'A-17', 1650]);
    assert.doesNotMatch(page.visible(), /подтверждена/);
    assert.equal(page.find('check').length, 1);
    page.api.prices = history([operation('succeeded')]);
    await page.open(product);
    assert.match(page.visible(), /Цена подтверждена/);
    assert.equal(page.row(1), undefined);
    page.confirmations();
});

// allureid: a80b897c-979e-436b-bd7f-aa884a0ce292
test('S12 · При возврате в карточку семь освобождённых записей не мешают расчёту', async context => {
    // Given
    const page = await setup(context, history([operation('uncertain')]));
    page.row().click();
    page.ui.clear(page.root);
    const old = Array.from({ length: 7 }, (_, index) => operation('uncertain', {
        id: 'old-' + index, sent_at: at(-1800), price_sent_at: at(-1800), verification_deadline_at: at(-900),
    }));
    page.api.prices = history([operation('closed_unconfirmed'), ...old], false);
    page.api.check = { ...old[0], state: 'closed_unconfirmed', updated_at: at(1) };
    page.api.preview.plan = { ...plan, price: 1120 };
    // When
    await page.open(product);
    assert.ok(page.visible().includes(closed));
    page.row(1).click();
    await flushed();
    page.dialog().close();
    page.input.value = '1120';
    await page.preview();
    // Then
    assert.match(page.dialog().textContent, /1\s*120/);
    assert.equal(page.find('preview').length, 1);
    await page.advance(1200);
    assert.ok(page.find('check').length <= 1);
    page.confirmations();
});

async function promotions(page) {
    page.window.eval(read('static/economics/ozon/promotion-table.js'));
    const table = page.window.OzonPromotionTable.mount(page.root, {
        product, currency: 'RUB', context: () => ({ prices: { values: { seller_price: 990 } } }),
    });
    table.show({ complete: true, items: [
        { action: { id: 42, title: 'Зима' }, status: 'candidate', product: {} },
        { action: { id: 43, title: 'Лето' }, status: 'participating', product: {} },
    ] });
    await page.advance(1);
    const first = page.get('[data-action-id="42"]'), second = page.get('[data-action-id="43"]');
    const menu = page.get('.ozon-action-menu');
    const options = { bubbles: true, ctrlKey: true };
    return {
        first, second, command: menu.querySelector('button'),
        select: row => row.dispatchEvent(new page.window.MouseEvent('click', options)),
        menu: () => first.dispatchEvent(new page.window.MouseEvent('contextmenu', options)),
        assertParticipation() {
            assert.equal(first.cells[0].textContent, '');
            assert.equal(second.cells[0].textContent, '✓');
            assert.ok(page.calls.every(call => !call.url.includes('promotions/entry')));
        },
    };
}

// allureid: dff69ef1-cc24-4753-8059-439bea654061
test('S13 · Блокировка цены не меняет участие в акциях и расчёт бустинга', async context => {
    // Given
    const page = await setup(context, history([], true));
    const table = await promotions(page);
    assert.equal(table.first.cells[1].textContent, '5');
    // When
    table.select(table.first);
    const input = table.first.querySelector('input');
    input.value = '900';
    input.dispatchEvent(new page.window.Event('input'));
    await page.advance(1);
    table.menu();
    table.command.dispatchEvent(new page.window.KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    // Then
    const result = page.find('table').at(-1);
    assert.match(result.url, /promotions\/table\?store=GOGOL&article=A-17/);
    assert.equal(result.body.currency, 'RUB');
    assert.equal(result.body.items.find(item => item.action_id === 42).price, '900');
    assert.equal(table.first.cells[1].textContent, '8');
    assert.match(table.first.cells[4].textContent, /950/);
    table.assertParticipation();
    assert.match(page.visible(), busy);
    assert.equal(page.find('preview').length, 0);
    page.confirmations();
});

// allureid: 4ed5647c-5a5a-47d8-82d1-419835d307dd
test('S14 · Сервер отверг ещё не истёкший план, новый требует согласия', async context => {
    // Given
    const page = await setup(context, history([operation('prepared', { expires_at: at(1020) })]), 910);
    page.api.confirm = operation('changed', { issue: 'changed', updated_at: at(910) });
    // When
    page.row().click();
    page.confirm().click();
    await flushed();
    assert.match(page.visible(), /Рассчитайте цену заново/);
    page.api.confirm = operation('succeeded', { id: 'Y', updated_at: at(912) });
    await page.preview();
    page.confirmations('X');
    page.confirm().click();
    await flushed();
    // Then
    page.confirmations('X', 'Y');
    assert.deepEqual(page.applied, ['Y']);
});

// allureid: 2cb3e775-222f-4457-804f-751e93db9412
test('S15 · Меню акций отправляет одну цену калькулятора и разделяет его защиту', async context => {
    // Given
    const page = await setup(context, history([operation('closed_unconfirmed')]));
    const table = await promotions(page);
    const response = Promise.withResolvers();
    page.api.preview = response.promise;
    table.select(table.first);
    table.select(table.second);
    table.menu();
    assert.equal(page.find('preview').length, 0);
    // When
    table.command.click();
    assert.equal(page.confirm(), null);
    response.resolve(operation('prepared', { id: 'Y' }));
    await flushed();
    assert.match(page.dialog().textContent, /1\s*000.*1\s*100/);
    page.api.confirm = operation('verifying', { id: 'Y' });
    page.api.check = operation('succeeded', { id: 'Y' });
    page.api.prices = history([page.api.check, ...page.api.prices.items]);
    page.confirm().click();
    await flushed();
    assert.ok(page.save.disabled && table.command.disabled);
    await page.advance(5);
    // Then
    assert.equal(page.find('preview').length, 1);
    const body = page.find('preview')[0].body;
    assert.deepEqual([body.target_price, body.action_id], [1100, undefined]);
    assert.ok(!page.save.disabled && !table.command.disabled);
    page.confirmations('Y');
    assert.deepEqual(page.applied, ['Y']);
    table.assertParticipation();
});
