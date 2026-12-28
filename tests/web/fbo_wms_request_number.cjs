'use strict';

const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { createRequire } = require('node:module');
const { resolve } = require('node:path');
const test = require('node:test');
const { setTimeout: tick } = require('node:timers/promises');
const frontend = createRequire(resolve(__dirname, '../../frontend/package.json'));
const { JSDOM } = frontend('jsdom');
const { userEvent } = frontend('@testing-library/user-event');

const read = file => readFileSync(resolve(__dirname, '../..', file), 'utf8');
const template = read('templates/stock/store.html');
const mutation = read('static/stock/mutation-request.js');
const transit = read('static/stock/transit.js');
const NUMBER = '001-А/7';
const SAVED = 'ФФ и номер заявки ВМС сохранены';
const YM = 'YANDEX MARKET';
const RETURN = 'Товар вернулся — вернуть на ФФ';
const SHORT = [{ article: 'X', required: 5, available: 3, missing: 2 }];

function movement(ff = '', number = '', changes = {}, supply = {}) {
    return {
        supply: {
            key: 'S1', number: 'WB-77', listed_status: true, archived: false,
            status: '2', stage: 'transit', composition_confirmed: true, quantity: 5,
            items: [{ article: 'X', quantity: 5, accepted_quantity: 0 }], ...supply,
        },
        allocations: [], shortages: [], remaining_quantity: 0, state: 'pending', issue: '',
        fulfillment: ff, checked_fulfillment: ff, wms_request_number: number,
        can_select_fulfillment: true, processed: Boolean(ff), stock_checked: Boolean(ff),
        can_post: Boolean(ff), ...changes,
    };
}

function selected(number = NUMBER, ff = 'A', supply) {
    return movement(ff, number, {}, supply);
}

function shortage(keep, status = '2') {
    return movement(keep ? 'A' : '', keep ? NUMBER : '', {
        checked_fulfillment: 'A', stock_checked: true, shortages: SHORT, issue: 'shortage', can_post: false,
    }, { status });
}

function posted(number, { accepted = 0, status = '2', stage = 'transit', cancelled = false } = {}) {
    const quantity = cancelled ? accepted : 5;
    const remaining = quantity - accepted;
    return movement('A', number, {
        posted_at: '2026-11-20T08:03:00Z', state: cancelled ? 'cancelled' : accepted === 5 ? 'accepted' : 'active',
        issue: status === 'deleted' && !cancelled ? 'cancelled_review' : '',
        can_post: false, can_select_fulfillment: false, remaining_quantity: remaining,
        allocations: [{ article: 'X', fulfillment: 'A', quantity, received_quantity: accepted, remaining_quantity: remaining }],
    }, {
        archived: status !== '2', status, stage,
        items: [{ article: 'X', quantity: 5, accepted_quantity: accepted }],
    });
}

function transfer(received) {
    return {
        id: 81, kind: 'ff_transfer', from_fulfillment: 'A', to_fulfillment: 'B',
        from_marketplace: 'WB', to_marketplace: 'WB', status: received ? 'partial' : 'in_transit',
        can_receive: true, sent_units: 5, received_units: received, remaining_units: 5 - received,
        items: [{ id: 91, to_article: 'X', sent_quantity: 5, received_quantity: received, remaining_quantity: 5 - received }],
    };
}

function apiResponse(body, status = 200) {
    return Response.json(body, { status });
}

async function setup(t, initial = movement(), marketplace = 'WB', width = 1280) {
    let win;
    const api = {
        rows: Array.isArray(initial) ? initial : [initial],
        posts: [], reads: [], transfers: [],
        async fetch(url, options = {}) {
            if (options.method === 'POST') {
                const key = options.headers.get('Idempotency-Key');
                api.posts.push({ url, key, body: JSON.parse(options.body) });
                if (api.post) return api.post();
                throw new Error('Незапланированный POST');
            }
            api.reads.push(url);
            if (url.includes('/transfers/in-transit')) {
                return apiResponse({ batches: url.includes('kind=ff_transfer') ? api.transfers : [] });
            }
            if (api.get) return api.get();
            return api.report();
        },
        report() {
            return apiResponse({ ok: true, movements: api.rows, fulfillments: ['A', 'B'], legacy: [], linked_batch_ids: [] });
        },
        confirm(row) {
            api.rows = api.rows.map(old => old.supply.key === row.supply.key ? row : old);
            return apiResponse({ ok: true, movement: row });
        },
        reply(row) {
            api.post = () => api.confirm(row);
        },
    };

    async function load(mp = marketplace, slug = 'rimili') {
        const session = { ...win?.sessionStorage };
        const local = { ...win?.localStorage };
        win?.close();
        win = new JSDOM(template, {
            url: 'https://checkstock.test/stock/' + slug + '?mp=' + encodeURIComponent(mp),
            runScripts: 'outside-only',
        }).window;
        Object.assign(win.sessionStorage, session);
        Object.assign(win.localStorage, local);
        Object.assign(win, { innerWidth: width, TextEncoder, Headers, fetch: api.fetch });
        win.CheckStockOperations = { errorMessage: (code, fallback) => code || fallback };
        Object.assign(win.document.querySelector('#store-layout').dataset, {
            store: slug, marketplace: mp, mutationUser: '7',
        });
        win.eval(mutation);
        win.eval(transit);
        await tick(0);
    }

    t.after(() => win.close());
    await load();
    const find = selector => win.document.querySelector(selector);
    const button = (root, name) => [...root.querySelectorAll('button')].find(item => item.textContent === name);
    const click = async target => {
        assert.ok(target, 'Действие отсутствует');
        target.click();
        await tick(0);
    };
    const view = name => click(find('[data-stock-transit-view="' + name + '"]'));
    async function reread() {
        await view('history');
        await view('active');
    }
    const card = (key = 'S1') => find('[data-fbo-supply-key$="|' + key + '"]');
    async function open(key = 'S1') {
        const root = card(key);
        assert.ok(root, 'Нет карточки ' + key);
        if (!root.open) await click(root.querySelector('summary'));
        assert.ok(root.querySelector('.stock-fbo-fulfillment'), 'Нет блока ФФ');
        return root;
    }
    function fields(key = 'S1') {
        const root = card(key);
        assert.ok(root?.open, 'Поставка должна оставаться раскрытой');
        const section = root.querySelector('.stock-fbo-fulfillment');
        const ff = section.querySelector('select');
        const number = section.querySelector('input[type="text"], input:not([type])');
        const save = button(section, 'Сохранить');
        assert.ok(ff, 'Нет списка ФФ');
        assert.ok(number, 'Нет поля «Номер заявки ВМС»');
        assert.ok(save, 'Нет кнопки «Сохранить»');
        return { ff, number, save, section };
    }
    function pair(ff, number, key) {
        const form = fields(key);
        assert.deepEqual([form.ff.value, form.number.value], [ff, number]);
    }
    function edit(field, value) {
        field.focus();
        field.value = value;
        field.dispatchEvent(new win.Event(field.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true }));
        field.blur();
    }
    function fill(ff, number, key) {
        edit(fields(key).ff, ff);
        edit(fields(key).number, number);
    }
    const post = key => button(card(key), 'Провести');
    const canPost = key => Boolean(post(key) && !post(key).disabled);
    const save = key => click(fields(key).save);
    const message = () => find('[data-stock-transit-status]').textContent;
    const header = () => card().querySelector('summary').textContent;
    const missing = () => card().querySelector('tbody tr td:last-child').textContent;
    function assertRequest(body, index = 0) {
        const request = api.posts[index];
        assert.ok(request, 'Нет ожидаемого запроса');
        assert.match(request.key, /^[a-zA-Z0-9_-]{16,128}$/);
        assert.equal(request.url, '/stock/rimili/fbo-stock?supply=' + body.supply_key + '&mp=' + encodeURIComponent(body.marketplace));
        assert.deepEqual(request.body, body);
    }
    function assertChoice(ff = 'A', number = NUMBER, index = 0, key = 'S1', mp = marketplace) {
        assertRequest({ marketplace: mp, supply_key: key, action: 'select_fulfillment', batch_ids: [],
            fulfillment: ff, wms_request_number: number }, index);
    }
    function assertPost(index = 0) {
        assertRequest({ marketplace, supply_key: 'S1', action: 'post', batch_ids: [], fulfillment: 'A' }, index);
    }
    function assertShortage(keep) {
        pair(keep ? 'A' : '', keep ? NUMBER : '');
        assert.equal(canPost(), false);
        assert.equal(missing(), '2');
        assert.ok(card().querySelector('tbody tr.stock-fbo-row--shortage'));
        const details = card().querySelector('.stock-fbo-shortage-errors').textContent;
        assert.match(details, /Проверка ФФ: A.*X.*2 шт/);
        assert.equal(details.includes('сброшен'), !keep);
    }
    function readonly(number) {
        const section = card().querySelector('.stock-fbo-fulfillment');
        assert.equal(section.querySelector('input, select'), null);
        assert.equal(button(section, 'Сохранить'), undefined);
        assert.match(section.textContent, /ФФ: A/);
        assert.equal(section.textContent.includes('Номер заявки ВМС'), Boolean(number));
        if (number) assert.ok(section.textContent.includes(number));
    }
    return {
        api, load, find, button, click, view, reread, card, open, fields, pair, edit, fill,
        post, canPost, save, message, header, missing, assertChoice, assertPost, assertRequest,
        assertShortage, readonly, get window() { return win; },
    };
}

function holdReport(api) {
    const pending = Promise.withResolvers();
    api.get = () => pending.promise;
    return async (reply = api.report()) => {
        api.get = null;
        pending.resolve(reply);
        await tick(0);
    };
}

async function keyboardChoice(page, number, numberFirst) {
    const { ff, number: input, save, section } = page.fields();
    const document = page.window.document;
    const user = userEvent.setup({ document });
    assert.match(ff.labels[0].textContent, /ФФ/);
    assert.match(input.labels[0].textContent, /Номер заявки ВМС/);
    assert.ok(input.required || input.getAttribute('aria-required') === 'true');
    assert.equal([...section.querySelectorAll('button')].filter(item => item.textContent === 'Сохранить').length, 1);
    assert.ok(section.compareDocumentPosition(page.card().querySelector('table')) & page.window.Node.DOCUMENT_POSITION_FOLLOWING);
    ff.focus();
    if (numberFirst) {
        await user.tab();
        await user.keyboard(number);
        await user.tab({ shift: true });
    }
    assert.equal(document.activeElement, ff);
    await user.selectOptions(ff, 'A');
    await user.tab();
    assert.equal(document.activeElement, input);
    if (!numberFirst) await user.keyboard(number);
    await user.tab();
    assert.equal(document.activeElement, save);
    page.pair('A', number);
    assert.match(page.header(), /Необработанная/);
    assert.equal(page.api.posts.length, 0);
    await user.keyboard('{Enter}');
    await tick(0);
}

// allureid: ca701c70-49f4-41fb-a966-a917b50c108c
test('WB. Ввод номера до выбора ФФ и сохранение клавишей Enter', async t => {
    // Given
    const page = await setup(t);
    await page.open();
    page.api.reply(selected());
    // When
    await keyboardChoice(page, NUMBER, true);
    // Then
    assert.equal(page.api.posts.length, 1);
    page.assertChoice();
    assert.ok(page.message().includes(SAVED));
    page.pair('A', NUMBER);
    assert.match(page.header(), /Обработанная.*Ещё не проведена.*Списано с ФФ: 0/);
    assert.ok(page.canPost());
});

// allureid: c2f9e4b6-d422-47d5-9a2f-45a927614232
test('Ozon. В DATA_FILLING можно сохранить пару до подтверждения состава', async t => {
    // Given
    const supply = { status: 'DATA_FILLING', composition_confirmed: false };
    const page = await setup(t, movement('', '', {}, supply), 'OZON');
    await page.open();
    page.api.reply(movement('A', NUMBER, { stock_checked: false, can_post: false }, supply));
    // When
    page.fill('A', NUMBER);
    await tick(0);
    assert.equal(page.api.posts.length, 0);
    await page.save();
    // Then
    page.assertChoice();
    assert.ok(page.message().includes(SAVED));
    page.pair('A', NUMBER);
    await page.load();
    await page.open();
    page.pair('A', NUMBER);
    assert.match(page.header(), /Обработанная.*Списано с ФФ: 0/);
    assert.equal(page.missing(), '—');
    assert.equal(page.canPost(), false);
    assert.equal(page.api.posts.length, 1);
});

// allureid: aff5f865-a71d-49dc-a595-be23a4975870
test('Яндекс Маркет. Сохранение с клавиатуры при ширине окна 390 px', async t => {
    // Given
    const supply = { status: 'CREATED' };
    const page = await setup(t, movement('', '', {}, supply), YM, 390);
    await page.open();
    page.api.reply(selected('0007-Я/1', 'A', supply));
    // When
    await keyboardChoice(page, '0007-Я/1', false);
    // Then
    assert.equal(page.api.posts.length, 1);
    page.assertChoice('A', '0007-Я/1');
    assert.ok(page.message().includes(SAVED));
    page.pair('A', '0007-Я/1');
    assert.match(page.header(), /Ещё не проведена/);
});

// allureid: 11481ea4-f124-4ff8-b03b-08843bfa56e8
test('Новая карточка не отправляет очистку или номер без ФФ', async t => {
    // Given
    const page = await setup(t);
    await page.open();
    // When
    await page.save();
    page.edit(page.fields().number, '009');
    await page.save();
    // Then
    assert.equal(page.window.document.activeElement, page.fields().ff);
    assert.match(page.message() + page.fields().section.textContent.replace('Выберите ФФ', ''), /Выберите ФФ/);
    page.pair('', '009');
    assert.match(page.header(), /Необработанная/);
    assert.equal(page.canPost(), false);
    assert.equal(page.api.posts.length, 0);
});

// allureid: 6a0cc391-1aa5-4a92-8369-0c39c9f1f8d7
test('Смена прежнего ФФ требует непустого номера и фокусирует поле', async t => {
    // Given
    const page = await setup(t, selected(''));
    await page.open();
    page.api.reply(selected('007-Б/3', 'B'));
    // When
    page.fill('B', '   ');
    await page.save();
    // Then
    assert.equal(page.window.document.activeElement, page.fields().number);
    assert.match(page.message() + page.card().textContent, /Укажите номер заявки ВМС/);
    assert.equal(page.canPost(), false);
    assert.equal(page.api.posts.length, 0);
    page.edit(page.fields().number, '007-Б/3');
    await page.save();
    page.assertChoice('B', '007-Б/3');
    page.pair('B', '007-Б/3');
    assert.equal(page.api.posts.length, 1);
});

// allureid: fbdeb4a9-749d-47ee-ba47-9c360873e24c
test('Правка одного номера блокирует проведение до отмены правки или сохранения', async t => {
    // Given
    const page = await setup(t, selected());
    await page.open();
    page.api.reply(selected('0008'));
    // When
    page.edit(page.fields().number, '0008');
    assert.equal(page.canPost(), false);
    page.edit(page.fields().number, NUMBER);
    assert.ok(page.canPost());
    page.edit(page.fields().number, '0008');
    assert.equal(page.api.posts.length, 0);
    await page.save();
    // Then
    page.assertChoice('A', '0008');
    page.pair('A', '0008');
    await page.load();
    await page.open();
    page.pair('A', '0008');
    assert.ok(page.canPost());
    assert.equal(page.api.posts.length, 1);
});

// allureid: c9f3f489-8650-463a-98fc-046b716d6794
test('Черновая смена ФФ не меняет обработку, проверку и сохранённый ФФ', async t => {
    // Given
    const page = await setup(t, selected());
    await page.open();
    const reads = page.api.reads.length;
    // When
    page.edit(page.fields().ff, 'B');
    page.post()?.click();
    await tick(0);
    // Then
    assert.equal(page.canPost(), false);
    assert.match(page.header(), /Обработанная.*ФФ: A/);
    assert.equal(page.missing(), '0');
    page.fill('A', NUMBER);
    assert.ok(page.canPost());
    assert.equal(page.api.reads.length, reads);
    assert.equal(page.api.posts.length, 0);
});

// allureid: 0ea690ba-6e62-44fe-a30f-f5feffe4c241
test('Проведение старой поставки с ФФ без номера не требует предварительного выбора', async t => {
    // Given
    const page = await setup(t, selected(''));
    await page.open();
    assert.equal(page.card().querySelector('select').value, 'A');
    assert.ok(page.canPost());
    page.api.reply(posted(''));
    // When
    await page.click(page.post());
    // Then
    page.assertPost();
    assert.equal(page.api.posts.length, 1);
    assert.match(page.header(), /Проведена.*В пути: 5/);
    await page.load();
    await page.open();
    page.readonly('');
});

// allureid: 55bb155d-f37d-4e39-adf3-ced138ea15fb
test('Номер отображается как текст в раскрытой карточке после проведения и в истории', async t => {
    // Given
    const text = '001-<b>А</b>&7';
    const page = await setup(t);
    await page.open();
    page.api.reply(selected(text));
    // When
    page.fill('A', text);
    await page.save();
    page.assertChoice('A', text);
    page.pair('A', text);
    page.api.reply(posted(text));
    await page.click(page.post());
    // Then
    page.assertPost(1);
    page.readonly(text);
    assert.equal(page.card().querySelector('.stock-fbo-fulfillment b'), null);
    page.api.rows = [posted(text, { accepted: 5, status: '5', stage: 'completed' })];
    await page.view('history');
    await page.open();
    page.readonly(text);
    await page.load();
    await page.view('history');
    await page.open();
    page.readonly(text);
    assert.match(page.header(), /WB-77.*В пути: 0/);
    assert.ok(!page.header().includes(text));
    assert.equal(page.api.posts.length, 2);
});

// allureid: 947e4ac2-469d-4401-ae5e-a0f2f75d64e6
test('При запрете выбора карточка удаляет черновик даже после разблокировки', async t => {
    // Given
    const page = await setup(t, selected());
    await page.open();
    page.fill('B', 'DRAFT-02');
    // When
    page.api.rows = [movement('A', NUMBER, { can_post: false, can_select_fulfillment: false }, { unavailable: true })];
    await page.reread();
    // Then
    page.readonly(NUMBER);
    page.api.rows = [selected()];
    await page.reread();
    page.pair('A', NUMBER);
    assert.equal(page.api.posts.length, 0);
});

async function retryAfterLoss(t, mp, action, reload) {
    // Given
    const status = { WB: '2', OZON: 'READY_TO_SUPPLY', [YM]: 'CREATED' }[mp];
    const initial = action === 'select' ? movement('', '', {}, { status }) : selected(NUMBER, 'A', { status });
    const page = await setup(t, initial, mp);
    await page.open();
    const result = action === 'clear' ? movement() : shortage(mp === 'OZON', status);
    page.api.post = () => {
        page.api.confirm(result);
        throw new TypeError('Связь прервана');
    };
    // When
    if (action === 'post') {
        await page.click(page.post());
        page.assertPost();
    } else {
        if (action === 'clear') page.edit(page.fields().ff, '');
        else page.fill('A', NUMBER);
        await page.save();
        if (action === 'clear') page.assertChoice('', '');
        else page.assertChoice();
    }
    if (reload) await page.load();
    else await page.reread();
    await page.open();
    // Then
    assert.equal(page.api.posts.length, 1, 'Чтение не повторяет операцию');
    page.pair(result.fulfillment, result.wms_request_number);
    const retry = action === 'post' ? 'Повторить проведение' : 'Повторить сброс';
    if (action === 'select') {
        assert.match(page.card().textContent, /прежн.*ФФ.*номер/iu);
        page.fill('B', '002-А/8');
        await page.save();
    } else {
        assert.ok(page.button(page.card(), retry), retry);
        assert.ok(page.fields().ff.disabled && page.fields().number.disabled && page.fields().save.disabled);
        assert.equal(page.canPost(), false);
    }
    for (const storage of [page.window.localStorage, page.window.sessionStorage]) {
        assert.ok(!JSON.stringify(storage).includes(NUMBER));
    }
    assert.equal(page.api.posts.length, 1, 'Подмена ожидающей операции запрещена');
    page.api.post = () => apiResponse({ ok: true, movement: result });
    if (action === 'select') {
        page.fill('A', NUMBER);
        await page.save();
    } else {
        await page.click(page.button(page.card(), retry));
    }
    assert.equal(page.api.posts.length, 2);
    assert.deepEqual(page.api.posts[1], page.api.posts[0]);
    page.pair(result.fulfillment, result.wms_request_number);
    if (action !== 'clear') page.assertShortage(mp === 'OZON');
    assert.equal(page.button(page.card(), retry), undefined);
    page.api.reply(selected('002-А/8', 'B', { status }));
    page.fill('B', '002-А/8');
    await page.save();
    page.assertChoice('B', '002-А/8', 2);
    assert.notEqual(page.api.posts[2].key, page.api.posts[0].key);
    assert.equal(page.api.posts.length, 3);
    page.pair('B', '002-А/8');
}

// allureid: 5745ef82-1b41-4aaf-a29d-9a647ae79c30
test('Пустой пункт снимает пару только при сохранении, ещё до повторного GET', async t => {
    // Given
    const page = await setup(t, selected());
    await page.open();
    const finish = holdReport(page.api);
    page.api.reply(movement());
    // When
    page.edit(page.fields().ff, '');
    assert.match(page.fields().section.textContent, /сбро|очищ|удал/iu);
    assert.match(page.header(), /Обработанная/);
    assert.equal(page.canPost(), false);
    assert.equal(page.api.posts.length, 0);
    await page.save();
    // Then
    page.assertChoice('', '');
    page.pair('', '');
    await finish();
    page.pair('', '');
    await page.load();
    await page.open();
    page.pair('', '');
    assert.match(page.header(), /Необработанная/);
    assert.equal(page.canPost(), false);
    assert.equal(page.api.posts.length, 1);
    await retryAfterLoss(t, 'WB', 'clear', true);
    await retryAfterLoss(t, 'WB', 'clear', false);
});

// allureid: 435b1cc4-4179-43b2-afd5-9afbce43f5ea
test('WB. Нехватка при выборе очищает пару сразу по ответу POST', async t => {
    // Given
    const page = await setup(t);
    await page.open();
    const finish = holdReport(page.api);
    page.api.reply(shortage(false));
    // When
    page.fill('A', NUMBER);
    await page.save();
    // Then
    page.assertChoice();
    page.assertShortage(false);
    assert.ok(!page.message().includes(SAVED));
    await finish();
    page.assertShortage(false);
    await page.load();
    await page.open();
    page.pair('', '');
    page.edit(page.fields().ff, 'A');
    await page.save();
    assert.equal(page.window.document.activeElement, page.fields().number);
    assert.match(page.message() + page.card().textContent, /Укажите номер заявки ВМС/);
    assert.equal(page.api.posts.length, 1);
    for (const mp of ['WB', YM]) {
        await retryAfterLoss(t, mp, 'select', true);
        await retryAfterLoss(t, mp, 'select', false);
    }
});

// allureid: ec9f1ca7-9cc6-4190-b5bb-896d094a85c8
test('Яндекс Маркет. Нехватка при проведении сбрасывает номер и ФФ до GET', async t => {
    // Given
    const page = await setup(t, selected(NUMBER, 'A', { status: 'CREATED' }), YM);
    await page.open();
    page.pair('A', NUMBER);
    const finish = holdReport(page.api);
    page.api.reply(shortage(false, 'CREATED'));
    // When
    await page.click(page.post());
    // Then
    page.assertPost();
    page.assertShortage(false);
    await finish();
    page.assertShortage(false);
    await page.load();
    await page.open();
    page.pair('', '');
    page.edit(page.fields().ff, 'A');
    page.pair('A', '');
    assert.equal(page.api.posts.length, 1);
    for (const mp of [YM, 'WB']) {
        await retryAfterLoss(t, mp, 'post', true);
        await retryAfterLoss(t, mp, 'post', false);
    }

    // Given: запрос не успел завершиться, подтверждённого результата ещё нет.
    const failed = await setup(t, selected());
    await failed.open();
    failed.api.post = () => { throw new TypeError('Связь прервана'); };
    await failed.click(failed.post());
    await failed.load();
    await failed.open();
    // When
    const retry = () => failed.button(failed.card(), 'Повторить проведение');
    await failed.click(retry());
    assert.deepEqual(failed.api.posts[1], failed.api.posts[0]);
    failed.api.post = () => apiResponse({ ok: false, code: 'fbo_supply_unconfirmed' }, 400);
    await failed.click(retry());
    // Then
    assert.deepEqual(failed.api.posts[2], failed.api.posts[0]);
    assert.equal(retry(), undefined);
    assert.ok(!failed.fields().number.disabled && !failed.fields().ff.disabled);
    failed.api.reply(selected('002-А/8', 'B'));
    failed.fill('B', '002-А/8');
    await failed.save();
    failed.assertChoice('B', '002-А/8', 3);
    assert.notEqual(failed.api.posts[3].key, failed.api.posts[0].key);

    // Given: при смене вкладки ответ ещё в пути, а другой сотрудник уже выбрал B.
    const changed = await setup(t, selected());
    await changed.open();
    const delayed = Promise.withResolvers();
    changed.api.post = () => delayed.promise;
    await changed.click(changed.post());
    const latest = selected('NEW-02', 'B');
    changed.api.confirm(latest);
    // When
    await changed.reread();
    delayed.reject(new TypeError('Связь прервана'));
    await tick(0);
    // Then
    changed.pair('B', 'NEW-02');
    changed.api.post = () => apiResponse({ ok: true, movement: shortage(false) });
    await changed.click(changed.button(changed.card(), 'Повторить проведение'));
    assert.deepEqual(changed.api.posts[1], changed.api.posts[0]);
    changed.pair('B', 'NEW-02');
});

// allureid: 78abe4f4-c766-4f84-8a09-10d2218fe792
test('Ozon. Нехватка при выборе и проведении сохраняет пару', async t => {
    // Given
    const supply = { status: 'READY_TO_SUPPLY' };
    const page = await setup(t, movement('', '', {}, supply), 'OZON');
    await page.open();
    page.api.reply(shortage(true, supply.status));
    // When
    page.fill('A', NUMBER);
    await page.save();
    // Then
    page.assertChoice();
    page.assertShortage(true);
    assert.ok(page.message().includes(SAVED));
    page.api.rows = [selected(NUMBER, 'A', supply)];
    await page.reread();
    page.pair('A', NUMBER);
    assert.equal(page.missing(), '0');
    assert.ok(page.canPost());
    await page.click(page.post());
    page.assertPost(1);
    page.assertShortage(true);
    await page.load();
    await page.open();
    page.assertShortage(true);
    assert.match(page.header(), /Обработанная.*Списано с ФФ: 0/);
    assert.equal(page.api.posts.length, 2);
    for (const action of ['select', 'post']) {
        await retryAfterLoss(t, 'OZON', action, true);
        await retryAfterLoss(t, 'OZON', action, false);
    }
});

// allureid: 6c86dca1-cc41-429c-bcae-835aa5f646be
test('WB. Чтение при нехватке и фильтр не снимают выбор', async t => {
    // Given
    const second = movement('', '', {}, { key: 'S2', number: 'WB-202' });
    const page = await setup(t, [selected(), second]);
    await page.open();
    assert.equal(page.missing(), '0');
    // When
    page.api.rows = [{ ...shortage(true), issue: '' }, second];
    await page.reread();
    const filter = page.find('[name=shortage_only]');
    await page.click(filter);
    // Then
    assert.equal(page.card('S2'), null);
    page.assertShortage(true);
    await page.click(filter);
    assert.ok(page.card('S2'));
    page.assertShortage(true);
    assert.match(page.header(), /Обработанная/);
    assert.equal(page.api.posts.length, 0);
});

// allureid: 3c2c5702-cdfd-454f-b80d-e27082fb37c2
test('Пока идёт запись, повторная отправка, правки и проведение заблокированы', async t => {
    // Given
    const page = await setup(t, selected());
    await page.open();
    const pending = Promise.withResolvers();
    page.api.post = () => pending.promise;
    // When
    page.edit(page.fields().number, '002-А/8');
    page.fields().save.click();
    page.fields().save.click();
    page.post()?.click();
    await tick(0);
    // Then
    const { ff, number, save } = page.fields();
    assert.ok(ff.disabled && number.disabled && save.disabled);
    assert.equal(page.canPost(), false);
    page.pair('A', '002-А/8');
    page.assertChoice('A', '002-А/8');
    assert.equal(page.api.posts.length, 1);
    pending.resolve(page.api.confirm(selected('002-А/8')));
    await tick(0);
    page.pair('A', '002-А/8');
    assert.ok(!page.fields().ff.disabled && !page.fields().number.disabled && page.canPost());
    page.edit(page.fields().number, '003');
    assert.equal(page.fields().save.disabled, false);
});

// allureid: fea6b68e-d7f1-4043-82ba-009f3e7fa31e
test('Сохранение соседней поставки под фильтром не теряет чужой черновик', async t => {
    // Given
    const first = selected('OLD-01', 'A', { number: 'WB-101' });
    const second = selected('OLD-02', 'A', { key: 'S2', number: 'WB-202' });
    const page = await setup(t, [first, second]);
    await page.open();
    page.api.reply(selected('NEW-02', 'A', second.supply));
    // When
    page.fill('B', 'DRAFT-01');
    page.edit(page.find('[data-stock-transit-filters] [name=number]'), 'WB-202');
    assert.equal(page.card(), null);
    await page.open('S2');
    page.pair('A', 'OLD-02', 'S2');
    page.edit(page.fields('S2').number, 'NEW-02');
    await page.save('S2');
    await page.click(page.find('[data-stock-transit-filters] [type=reset]'));
    // Then
    page.assertChoice('A', 'NEW-02', 0, 'S2');
    page.pair('B', 'DRAFT-01');
    assert.equal(page.canPost(), false);
    page.pair('A', 'NEW-02', 'S2');
    await page.load();
    await page.open();
    await page.open('S2');
    page.pair('A', 'OLD-01');
    page.pair('A', 'NEW-02', 'S2');
    assert.equal(page.api.posts.length, 1);
});

// allureid: b55f7772-2385-40ad-8f59-c986d58b7b83
test('Черновики с одинаковым ключом изолированы по площадкам и магазинам, номера не сохраняются в URL и хранилищах', async t => {
    // Given
    const page = await setup(t, selected('WB-01'));
    await page.open();
    const pending = Promise.withResolvers();
    page.api.post = () => pending.promise;
    function checkStorage() {
        const { sessionStorage, localStorage, location } = page.window;
        const urls = [location.href, ...page.api.reads, ...page.api.posts.map(post => post.url)];
        assert.doesNotMatch(JSON.stringify([urls, { ...sessionStorage }, { ...localStorage }]), /TMP-WMS-917|NEW-WMS-918/);
    }
    // When
    page.fill('B', 'TMP-WMS-917');
    checkStorage();
    const ozon = { status: 'READY_TO_SUPPLY' };
    page.api.rows = [selected('OZ-02', 'B', ozon)];
    await page.load('OZON');
    await page.open();
    page.pair('B', 'OZ-02');
    page.edit(page.fields().number, 'NEW-WMS-918');
    await page.save();
    // Then
    page.assertChoice('B', 'NEW-WMS-918', 0, 'S1', 'OZON');
    checkStorage();
    pending.resolve(page.api.confirm(selected('NEW-WMS-918', 'B', ozon)));
    await tick(0);
    page.pair('B', 'NEW-WMS-918');
    page.api.rows = [selected('TR-03')];
    await page.load('WB', 'tris');
    await page.open();
    page.pair('A', 'TR-03');
    checkStorage();
    assert.equal(page.api.posts.length, 1);
});

// allureid: aaadc4c3-1825-4d01-9d61-fb3e0caa6a9e
test('После HTTP 400 остаётся ввод, исправление отправляется с новым ключом', async t => {
    // Given
    const page = await setup(t, selected());
    await page.open();
    page.api.post = () => apiResponse({ ok: false, code: 'fbo_invalid_fulfillment' }, 400);
    // When
    page.fill('B', 'NEW-02');
    await page.save();
    // Then
    page.assertChoice('B', 'NEW-02');
    assert.match(page.message(), /ФФ не найден/);
    assert.ok(!page.message().includes(SAVED));
    page.pair('B', 'NEW-02');
    assert.ok(!page.fields().ff.disabled && !page.fields().number.disabled);
    assert.equal(page.canPost(), false);
    page.api.reply(selected('NEW-02'));
    page.edit(page.fields().ff, 'A');
    page.pair('A', 'NEW-02');
    await page.save();
    page.assertChoice('A', 'NEW-02', 1);
    assert.notEqual(page.api.posts[0].key, page.api.posts[1].key);
    assert.equal(page.api.posts.length, 2);
    assert.ok(page.message().includes(SAVED));
    page.pair('A', 'NEW-02');
});

// allureid: c4004ba7-b039-481e-babf-e110a34efe7a
test('Потерянный ответ допускает повтор только с исходным телом и ключом', async t => {
    // Given
    const page = await setup(t);
    await page.open();
    page.api.post = () => {
        page.api.confirm(selected());
        throw new TypeError('Связь прервана');
    };
    // When
    page.fill('A', NUMBER);
    await page.save();
    // Then
    page.assertChoice();
    assert.match(page.message(), /Связь прервана|неизвестен|повторите/i);
    assert.ok(!page.message().includes(SAVED));
    page.pair('A', NUMBER);
    if (!page.fields().number.disabled) {
        page.edit(page.fields().number, '002-А/8');
        await page.save();
        assert.equal(page.api.posts.length, 1);
        page.edit(page.fields().number, NUMBER);
    }
    page.api.post = () => apiResponse({ ok: true, movement: page.api.rows[0] });
    await page.save();
    assert.deepEqual(page.api.posts[0], page.api.posts[1]);
    page.pair('A', NUMBER);
    page.api.reply(selected('002-А/8'));
    page.edit(page.fields().number, '002-А/8');
    await page.save();
    page.assertChoice('A', '002-А/8', 2);
    assert.notEqual(page.api.posts[1].key, page.api.posts[2].key);
    assert.equal(page.api.posts.length, 3);
    page.pair('A', '002-А/8');
    page.api.post = () => {
        page.api.confirm(selected('003-А/9'));
        throw new TypeError('Связь прервана');
    };
    page.edit(page.fields().number, '003-А/9');
    await page.save();
    await page.load();
    await page.open();
    page.pair('A', '003-А/9');
    assert.equal(page.api.posts.length, 4);
    page.api.reply(selected('003-А/9'));
    await page.save();
    assert.deepEqual(page.api.posts[3], page.api.posts[4]);
});

// allureid: 26f18764-6aa1-4035-a5d6-1de1a97ceb7b
test('Подтверждённое сохранение не теряется при ошибке следующего GET', async t => {
    // Given
    const page = await setup(t, selected('OLD-01'));
    await page.open();
    const finish = holdReport(page.api);
    page.api.reply(selected(NUMBER, 'B'));
    // When
    page.fill('B', '  ' + NUMBER + '  ');
    await page.save();
    page.pair('B', NUMBER);
    await finish(apiResponse({ ok: false, error: 'Ошибка чтения' }, 503));
    // Then
    assert.match(page.message(), /сохранен/iu);
    assert.match(page.message(), /обнов|загруз|чтени/iu);
    page.pair('B', NUMBER);
    await page.reread();
    page.pair('B', NUMBER);
    assert.equal(page.api.posts.length, 1);
    assert.equal(page.api.posts[0].body.action, 'select_fulfillment');
});

// allureid: 58cd6b43-ad93-4004-b9db-ff0741127007
test('Между ФФ. Частичная приёмка сохраняет прежний контракт и пару FBO', async t => {
    // Given
    const page = await setup(t, selected());
    await page.open();
    page.api.transfers = [transfer(0)];
    page.api.post = () => {
        page.api.transfers = [transfer(2)];
        return apiResponse({ ok: true, status: 'partial' });
    };
    // When
    await page.click(page.find('[data-stock-transit-kind=ff_transfer]'));
    await page.click(page.find('[data-stock-transit-refresh]'));
    const url = '/stock/rimili/transfers/in-transit?mp=WB&view=active&kind=ff_transfer';
    assert.deepEqual(page.api.reads.slice(-2), [url, url]);
    const batch = page.find('.stock-transit-card');
    assert.equal(batch.querySelector('.stock-fbo-fulfillment'), null);
    assert.doesNotMatch(batch.textContent, /Номер заявки ВМС|Сохранить/);
    page.edit(page.find('[data-transit-item-id="91"]'), '2');
    page.edit(page.find('[data-transit-receive-note]'), 'Первая часть');
    await page.click(page.button(batch, 'Принять указанное'));
    // Then
    const [request] = page.api.posts;
    assert.equal(request.url, '/stock/rimili/transfers/81/receive');
    assert.ok(request.key);
    assert.deepEqual(request.body, { items: [{ item_id: 91, quantity: 2 }], note: 'Первая часть' });
    assert.match(page.find('.stock-transit-summary').textContent, /Принято: 2.*В пути: 3/);
    await page.click(page.find('[data-stock-transit-kind=fbo_shipment]'));
    page.pair('A', NUMBER);
    assert.equal(page.api.posts.length, 1);
});

// allureid: 84af1277-2c5b-45d9-bb41-7783765893f0
test('Старую поставку WB без номера можно вернуть с прежней командой из истории', async t => {
    // Given
    const deleted = { accepted: 2, status: 'deleted', stage: 'cancelled' };
    const page = await setup(t, posted('', deleted));
    await page.view('history');
    await page.open();
    page.readonly('');
    assert.match(page.header(), /В пути: 3/);
    page.api.reply(posted('', { ...deleted, cancelled: true }));
    // When
    await page.click(page.button(page.card(), RETURN));
    // Then
    page.assertRequest({ marketplace: 'WB', supply_key: 'S1', action: 'return', batch_ids: [] });
    assert.equal(page.api.posts.length, 1);
    page.readonly('');
    assert.match(page.header(), /Списано с ФФ: 2.*В пути: 0/);
    assert.equal(page.button(page.card(), RETURN), undefined);
});
