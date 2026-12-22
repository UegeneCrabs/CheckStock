const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { createRequire } = require('node:module');
const { resolve } = require('node:path');
const frontend = createRequire(resolve(__dirname, '../../frontend/package.json'));
const { JSDOM } = frontend('jsdom');
const { userEvent } = frontend('@testing-library/user-event');
const { storageApi, week, fortnight, month, legacy, date } = frontend('./tests/fixtures/ozon-storage.mjs');

const read = path => readFileSync(resolve(__dirname, '../..', path), 'utf8');
const calculator = read('templates/economics/wb/calculator.html').replace(
    '<!-- include: economics/wb/calculator-fields.html -->', read('templates/economics/wb/calculator-fields.html'),
);
const templates = read('templates/economics/ozon/dashboard.html');
const average = /(?:оценк|средн).*хранени|хранени.*(?:средн|магазин)/i;

async function showCard(t, points, source = 'fbs') {
    const { window } = new JSDOM(templates + '<main>' + calculator + '</main>', {
        runScripts: 'outside-only', url: 'http://localhost',
    });
    t.after(() => window.close());
    const { document } = window;
    const root = document.querySelector('main');
    const get = selector => root.querySelector(selector);
    const user = userEvent.setup({ document });
    const api = storageApi(source, points);
    window.fetch = api.fetch;
    window.CheckStockPage = { register() {} };
    window.OzonReportsUI = { targetPayload: data => data };
    window.HTMLElement.prototype.getClientRects = () => [{}];
    Object.defineProperties(document.documentElement, { clientWidth: {value: 1024}, clientHeight: {value: 768} });
    window.SVGSVGElement.prototype.getBoundingClientRect = () => ({ top: 100, bottom: 300, left: 0, right: 540, width: 540 });
    window.SVGSVGElement.prototype.getScreenCTM = () => ({ inverse: () => ({}) });
    window.DOMPoint = class {
        constructor(x) { this.x = x; }
        matrixTransform() { return this; }
    };
    const timers = new Map();
    window.setTimeout = run => { const id = Symbol(); timers.set(id, run); return id; };
    window.clearTimeout = id => timers.delete(id);
    async function flush() {
        for (const [id, run] of timers) {
            timers.delete(id);
            await run();
        }
    }
    for (const name of ['page', 'history-bars', 'history-chart', 'history', 'calculator-help-content', 'calculator-help', 'prices', 'calculator']) {
        window.eval(read('static/economics/ozon/' + name + '.js'));
    }
    const product = window.OzonEconomicsUI.product(api.product);
    const reset = get('#ue1c-calculator-reset');
    reset.onclick = () => {
        window.OzonPricesUI.reset(root, product);
        window.OzonCalculatorUI.reset(root, product);
    };
    window.OzonPricesUI.render(root, product);
    window.OzonCalculatorUI.render(root, product);
    await window.OzonHistoryUI.render(root, product, '1');
    await user.click(get('#ue1c-calculator-mode'));
    await flush();
    const storage = get('[data-ozon-scenario-input="storage_amount"]');
    const purchase = get('[data-ozon-scenario-input="purchase"]');
    const price = get('[data-ozon-price-input="seller_price"]');
    const profit = get('[data-ozon-margin-input]');
    async function change(input, value, keyboard = false) {
        if (keyboard) {
            const focusable = [...root.querySelectorAll('button:not(:disabled), input:not(:disabled)')];
            focusable[focusable.indexOf(input) - 1].focus();
            await user.tab();
            assert.equal(document.activeElement, input);
        } else await user.click(input);
        await user.keyboard('{Control>}a{/Control}{Delete}' + value);
        await user.tab();
        await flush();
    }
    async function help(input) {
        await user.click(input.closest('[data-ozon-help]').querySelector('button'));
        const region = document.getElementById('ozon-calculator-help');
        assert.equal(region.hidden, false);
        const text = region.textContent;
        await user.keyboard('{Escape}');
        return text;
    }
    async function select(days) {
        await user.click(get('[data-ozon-history-days="' + days + '"]'));
        const graph = get('.oz-history-plot svg');
        const bars = graph.querySelectorAll('rect.oz-units-orders');
        assert.equal(bars.length, days);
        function tip(back) {
            const node = document.querySelector('[role="tooltip"]');
            assert.equal(node.hidden, false);
            assert.equal(node.querySelector('strong').textContent, date(back).split('-').reverse().join('.'));
            return [...node.querySelectorAll('.oz-history-value')].map(row => row.textContent);
        }
        async function day(back) {
            const bar = bars[days - 1 - back];
            const clientX = Number(bar.getAttribute('x')) + Number(bar.getAttribute('width')) / 2;
            graph.onpointermove({clientX, clientY: 130});
            const rows = tip(back);
            graph.focus();
            await user.keyboard(back ? '{ArrowRight}{ArrowLeft}' : '{ArrowLeft}{ArrowRight}');
            assert.deepEqual(tip(back), rows);
            assert.doesNotMatch(rows.find(text => text.includes('Заказы API')), /хранени|логистик/i);
            return rows.filter(text => !text.includes('Заказы API'));
        }
        return {day, graph};
    }
    return {get, api, product, price, storage, purchase, profit, user, reset, change, help, flush, select};
}

function check(rows, profit, percent, storage, logistics) {
    assert.equal(rows.length, 2);
    assert.match(rows.find(text => text.startsWith('Прибыль')), profit);
    assert.match(rows.find(text => text.startsWith('Факт. маржа')), percent);
    for (const text of rows) {
        assert.equal(average.test(text), storage, text);
        assert.equal(/тарифная оценка логистики/i.test(text), logistics, text);
    }
}

// allureid: 75200339-c5ce-4624-9c9c-95e51213696a
test('7 дней · средняя относится только ко вчерашней прибыли и марже', async t => {
    // Given
    const card = await showCard(t, week);
    // When
    const chart = await card.select(7);
    const yesterday = await chart.day(1);
    const today = await chart.day(0);
    await card.select(14);
    const again = await card.select(7);
    // Then
    assert.deepEqual(await again.day(1), yesterday);
    assert.ok(yesterday.every(text => text.includes('неполные данные')));
    check(today, /660 ₽/, /33 %/, false, true);
    check(yesterday, /635,3 ₽/, /31,77 %/, true, false);
});

// allureid: 2849087d-4770-4e62-b390-81c3f1e4e018
test('14 дней · обе оценки, разрыв и устаревшие данные', async t => {
    // Given
    const card = await showCard(t, fortnight);
    await card.select(7);
    // When
    const chart = await card.select(14);
    const estimated = await chart.day(10);
    const gap = await chart.day(9);
    const stale = await chart.day(8);
    await card.select(30);
    const again = await card.select(14);
    // Then
    assert.deepEqual(await again.day(10), estimated);
    for (const path of chart.graph.querySelectorAll('path')) assert.equal(path.getAttribute('d').match(/M/g).length, 2);
    check(gap, /—/, /—/, false, false);
    check(stale, /650 ₽/, /32,5 %/, false, false);
    assert.ok(stale.every(text => text.includes('устарело')));
    check(estimated, /635,3 ₽/, /31,77 %/, true, true);
});

// allureid: 73f2f279-9e2e-49ec-98b4-295c93855828
test('30 дней · нулевая средняя и убыток без выкупов', async t => {
    // Given
    const card = await showCard(t, month);
    // When
    const chart = await card.select(30);
    const first = await chart.day(29);
    const second = await chart.day(28);
    await card.select(7);
    const again = await card.select(30);
    // Then
    assert.deepEqual(await again.day(29), first);
    check(second, /[−-]40 ₽/, /—/, false, false);
    check(first, /660 ₽/, /33 %/, true, false);
});

// allureid: 9554f1ee-4c10-4690-96bc-f0e367a1397d
test('Старые данные сохраняют хранение и отдельную пометку логистики', async t => {
    // Given
    const card = await showCard(t, legacy, 'legacy');
    // When
    await card.change(card.price, '1100');
    const chart = await card.select(7);
    // Then
    assert.equal(card.storage.value, '6');
    assert.doesNotMatch(await card.help(card.storage), /FBS|средн|оценка хранения/i);
    assert.equal(card.api.calculations.at(-1).values.storage_fbs_only_zero ?? false, false);
    check(await chart.day(0), /648 ₽/, /32,4 %/, false, true);
});

// allureid: 1ba2d9c9-cca1-4a87-9816-8c50a3d13682
test('FBS · очистка восстанавливает ноль, сброс отменяет все правки', async t => {
    // Given
    const {price, purchase, profit, storage, api, user, reset, change, help, flush} = await showCard(t, week);
    // When
    for (const keyboard of [true, false]) {
        assert.equal(storage.value, '0');
        assert.match(await help(storage), /FBS/);
        await change(price, '1100');
        await change(purchase, '410');
        assert.ok(api.calculations.every(({values}) => values.storage_fbs_only_zero === true));
        assert.equal(storage.value, '0');
        assert.equal(profit.value, '420');
        await change(storage, '15.50', keyboard);
        assert.equal(profit.value, '404.5');
        await change(price, '1150');
        assert.equal(storage.value, '15.5');
        assert.equal(profit.value, '454.5');
        await change(storage, '', keyboard);
        // Then
        assert.deepEqual([storage.value, purchase.value, price.value, profit.value], ['0', '410', '1150', '470']);
        const source = await help(storage);
        assert.match(source, /FBS/);
        assert.doesNotMatch(source, /вручную|средн|оценка хранения/i);
        if (keyboard) {
            reset.focus();
            await user.keyboard('{Enter}');
        } else await user.click(reset);
        await flush();
        assert.deepEqual([storage.value, purchase.value, price.value], ['0', '400', '1000']);
    }
    assert.deepEqual(api.unexpected, []);
    const reopened = await showCard(t, week);
    assert.deepEqual([reopened.storage.value, reopened.purchase.value, reopened.price.value], ['0', '400', '1000']);
});

// allureid: f43cfe56-5658-489e-8cc6-5eed08319cd9
test('Средняя по магазину возвращается после удаления ручного нуля', async t => {
    // Given
    const {storage, price, product, help, change, select} = await showCard(t, week, 'average');
    assert.equal(storage.value, '12.35');
    assert.match(await help(storage), average);
    // When
    await change(storage, '0');
    await change(price, '1100');
    const manual = await help(storage);
    assert.equal(storage.value, '0');
    await change(storage, '', true);
    // Then
    assert.match(manual, /вручную/i);
    assert.doesNotMatch(manual, /оценка хранения|средн/i);
    assert.deepEqual([storage.value, price.value], ['12.35', '1100']);
    const source = await help(storage);
    assert.match(source, average);
    assert.doesNotMatch(source, /вручную/i);
    const notes = product.economics_7d.messages.join(' ');
    assert.doesNotMatch(notes, /storage_estimated/);
    assert.match(notes, average);
    check(await (await select(7)).day(1), /635,3 ₽/, /31,77 %/, true, false);
});

// allureid: 51b247d7-f91a-491d-9a1f-f0c9191505e9
test('Ошибка 422 не подтверждает сумму, после исправления очистка возвращает FBS', async t => {
    // Given
    const {storage, purchase, profit, api, change, help, get} = await showCard(t, week);
    await change(purchase, '410');
    // When
    await change(storage, '15');
    assert.equal(profit.value, '');
    assert.match(get('.ue1c-calculator').textContent, /не удалось пересчитать/i);
    await change(storage, '16');
    assert.equal(storage.value, '16');
    assert.equal(profit.value, '304');
    assert.doesNotMatch(get('.ue1c-calculator').textContent, /не удалось пересчитать/i);
    await change(storage, '', true);
    // Then
    assert.deepEqual([storage.value, purchase.value, profit.value], ['0', '410', '320']);
    assert.match(await help(storage), /FBS/);
    assert.deepEqual(api.unexpected, []);
});
