// Run with node --test tests/web/ozon_procurement.cjs (playwright-core and Chrome).
const assert = require('node:assert/strict');
const {test, before, after} = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require('playwright-core');

const root = path.resolve(__dirname, '../..');
const read = file => fs.readFileSync(path.join(root, file), 'utf8').replace(/\r\n/g, '\n');
const jobs = '/api/admin/integrations/sync-jobs';
const supply = 'ozon_procurement_export';
const prices = 'ozon_prices_sync';
const wb = 'wb_advertising_sync';
const titles = {[supply]: 'Ozon для снабжения', [prices]: 'Цены Ozon', [wb]: 'Реклама WB'};
const previous = '2026-12-15T02:06:00Z';
const tomorrow = '2026-12-17T02:00:00Z';
const stamp = minute => '2026-12-16T02:' + minute + ':00Z';
const price = '2026-12-15 products=2; missing_prices 2026-12-15 tris F,L count=2';
const snapshot = '2026-12-15 products=1; missing_economics 2026-12-15 tris H,I,J,K count=1';
const ads = '2026-12-15 products=1; advertising_pending 2026-12-15 toyka I,J,K count=1 CPC not_attempted';
const failed = 'publication_failed 2026-12-15';

function html() {
    const fragments = {};
    for (const [, name, body] of read('templates/integrations/client/render.html').matchAll(/<!-- template: ([\w-]+) -->\n(.*?)\n<!-- endtemplate -->/gs)) {
        fragments['integrations/render/' + name] = body;
    }
    return '<!doctype html><meta charset="utf-8"><script type="application/json" id="client-templates">' +
        JSON.stringify(fragments).replaceAll('<', '\\u003c') + '</script>' +
        '<script src="/static/common/ui.js"></script><script>window.CheckStockPage = {colors(){}}</script>' +
        '<link rel="stylesheet" href="/static/common/app.css"><main class="content content--integrations">' +
        read('templates/integrations/index.html') + '</main>';
}

function job(name) {
    return {
        name, title: titles[name], description: '', manual_run: name !== supply,
        configuration: {name, targets: [], marketplace_settings: [], environment_enabled: true, configured_enabled: true},
        schedule: {hours: [5], minute: 0, kind: 'daily'},
    };
}

function state(status, error, overrides) {
    return {
        name: supply, status, error, running: status === 'running', effective_enabled: true, last_trigger: 'scheduled',
        last_success_at: previous, last_started_at: stamp('00'), next_run_at: stamp('01'), ...overrides,
    };
}

function run(status, started_at, error, name = supply) {
    return {
        id: name + started_at, name, status, error, trigger: 'scheduled', started_at,
        finished_at: status === 'running' ? null : started_at, duration_ms: status === 'running' ? null : 300,
    };
}

let browser;
before(async () => { browser = await chromium.launch({channel: 'chrome'}); });
after(async () => { await browser?.close(); });

async function open(t, ...states) {
    const page = await browser.newPage({locale: 'ru-RU', timezoneId: 'UTC', serviceWorkers: 'block'});
    page.setDefaultTimeout(5000);
    await page.clock.install();
    const errors = [];
    const histories = [];
    const api = {states, runs: {}};
    page.on('pageerror', e => errors.push(e.stack));
    t.after(async () => {
        await page.close();
        assert.deepEqual(errors, []);
    });
    await page.route('**/*', route => {
        const {pathname} = new URL(route.request().url());
        if (pathname === '/admin/integrations') return route.fulfill({contentType: 'text/html', body: html()});
        if (['/static/common/ui.js', '/static/common/app.css', '/static/integrations/index.css',
            '/static/integrations/render.js', '/static/integrations/index.js'].includes(pathname)) {
            return route.fulfill({path: path.join(root, pathname)});
        }
        if (pathname === '/api/ui/context') return route.fulfill({json: {stores: []}});
        if (pathname === '/api/admin/integrations/credentials') return route.fulfill({json: {credentials: []}});
        if (pathname === '/api/admin/integrations/database-backup') return route.fulfill({json: {configured: false}});
        if (pathname === jobs + '/catalog') return route.fulfill({json: {ok: true, jobs: states.map(s => job(s.name))}});
        if (pathname === jobs) return route.fulfill({json: {ok: true, states: api.states}});
        if (pathname.startsWith(jobs + '/') && pathname.endsWith('/history')) {
            const name = pathname.split('/').at(-2);
            histories.push(name);
            if (api.onHistory) return api.onHistory(route);
            return route.fulfill({json: {ok: true, runs: api.runs[name] || []}});
        }
        return route.abort();
    });
    const row = page.locator('[data-sync-job="' + supply + '"]');
    const filter = page.locator('[data-sync-filter]');
    const dialog = page.locator('#integration-history-dialog');
    const history = async (count, successes, name = supply) => {
        await page.locator('[data-sync-history="' + name + '"]').click();
        await dialog.locator('[data-history-table]').waitFor();
        assert.equal(await dialog.locator('[data-history-count]').innerText(), String(count));
        assert.equal(await dialog.locator('[data-history-success]').innerText(), String(successes));
        assert.equal(await dialog.locator('[data-history-rows] tr').count(), count);
        return dialog.locator('[data-history-rows]').innerText();
    };
    const close = async () => {
        await dialog.locator('[data-history-close]').click();
        await dialog.waitFor({state: 'hidden'});
    };
    const poll = async () => {
        const response = page.waitForResponse(r => new URL(r.url()).pathname === jobs);
        await page.clock.fastForward(5100);
        await (await response).finished();
        await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    };
    await page.goto('http://checkstock.test/admin/integrations?tab=sync');
    await page.locator('[data-sync-trigger]').filter({hasText: 'По расписанию'}).first().waitFor();
    return {page, row, filter, dialog, history, close, api, histories, poll};
}

// allureid: 6a42c085-52fa-40df-b5af-7039161ff8a9
test('Ожидание недельной рекламы и оборота при переносе цен', async t => {
    // Given
    const summary = '2026-12-27 products=2 carried=2 restored=1; advertising_pending 2026-12-27 tris M count=1; ' +
        'carried_price 2026-12-27 tris F count=1; carried_price 2026-12-27 tris G count=1; ' +
        'missing_buyout 2026-12-27 tris H count=1; orders_incomplete 2026-12-27 tris M count=1 rereads=1; SECRET 98765';
    const {api, page, row, history, poll, filter, close} = await open(t, state('partial', summary, {
        last_success_at: '2026-12-27T02:06:00Z', last_started_at: '2026-12-28T02:00:00Z',
        next_run_at: '2026-12-28T02:01:00Z',
    }));
    api.runs[supply] = [run('partial', '2026-12-28T02:00:00Z', summary)];
    // When
    const first = await row.innerText();
    await poll();
    await page.setViewportSize({width: 390, height: 844});
    const attempts = await history(1, 0);
    // Then
    for (const text of [first, attempts]) {
        assert.match(text, /27\.12\.2026.*2 товара.*ТРИС/is);
        assert.match(text, /реклам[^.]*поля M/is);
        assert.match(text, /оборот[^.]*поля M/is);
        assert.match(text, /поля F.*поля G.*поля H/s);
        assert.doesNotMatch(text, /SECRET|98765/);
    }
    await close();
    assert.equal(await row.locator('[data-procurement-summary]').count(), 1);
    assert.match(await row.locator('[data-sync-last-run]').innerText(), /27\.12\.2026.*05:06/);
    assert.match(await row.locator('[data-sync-next-run]').innerText(), /28\.12\.2026.*05:01/);
    await filter.selectOption('success');
    assert.equal(await row.isVisible(), false);
});

// allureid: 1c1c6ef1-9ea4-4e75-873d-25a5e8fa134c
test('Восстановление показывает строки с прочерками G и M без догадок о причине', async t => {
    // Given
    const summary = '2026-12-15 gaps=2; recovered_partial 2026-12-15 tris M count=1; ' +
        'recovered_partial 2026-12-15 toyka G count=1';
    const {api, row, history, close, filter, poll} = await open(t, state('partial', summary, {last_success_at: null}));
    api.runs[supply] = [run('partial', stamp('00'), summary)];
    // When
    await poll();
    const attempts = await history(1, 0);
    await close();
    // Then
    for (const text of [await row.innerText(), attempts, await history(1, 0)]) {
        assert.match(text, /Строк с прочерками 2.*неизвестны.*ТРИС.*поля M.*TOYKA.*поля G/is);
        assert.doesNotMatch(text, /2 товара/);
    }
    await close();
    assert.doesNotMatch(await row.locator('[data-sync-last-run]').innerText(), /\d\d:\d\d/);
    await filter.selectOption('empty');
    assert.equal(await row.isVisible(), false);
});

// allureid: d67fa551-3aa5-432a-82a1-48bf3c935835
test('Недельное ожидание, ошибка и успех рядом с историей A–L', async t => {
    // Given
    const prior = '2026-12-27T02:06:00Z';
    const completed = '2026-12-28T02:06:00Z';
    const summary = '2026-12-27 products=1; orders_incomplete 2026-12-27 tris M count=1';
    const neighbor = status => state(status, null, {name: prices});
    const {api, row, history, poll, close, filter} = await open(t,
        state('partial', summary, {last_success_at: prior}), neighbor('running'));
    api.runs[supply] = [run('partial', '2026-12-28T02:00:00Z', summary), run('success', prior),
        run('partial', '2026-12-27T02:00:00Z', price.replaceAll('2026-12-15', '2026-12-26'))];
    api.runs[prices] = [run('running', '2026-12-28T02:00:00Z', null, prices)];
    // When
    assert.match(await row.innerText(), /Частично.*поля M/s);
    assert.match(await history(3, 1), /поля M.*F, L/s);
    await close();
    const error = 'source_revision_changed 2026-12-27';
    api.states = [state('error', error, {last_success_at: prior}), neighbor('error')];
    api.runs[supply].unshift(run('error', '2026-12-28T02:01:00Z', error));
    await poll();
    assert.match(await row.innerText(), /Данные изменились/i);
    assert.match(await row.locator('[data-sync-last-run]').innerText(), /27\.12\.2026.*05:06/);
    assert.match(await history(4, 1), /Ошибка.*Частично.*поля M/s);
    await close();
    api.states = [state('success', null, {last_success_at: completed}), neighbor('success')];
    api.runs[supply].unshift(run('success', completed));
    api.runs[prices].unshift(run('success', completed, null, prices));
    await poll();
    // Then
    await filter.selectOption('success');
    assert.match(await row.locator('[data-sync-last-run]').innerText(), /28\.12\.2026.*05:06/);
    assert.doesNotMatch(await history(2, 1, prices), /ТРИС|поля M/);
    await close();
    assert.match(await history(5, 2), /Успешно.*Ошибка.*поля M.*F, L/s);
});

// allureid: a95f69b2-4ace-4386-9261-46d1c626686b
test('Недостающий выкуп для ДРР не затрагивает H', async t => {
    // Given
    const summary = '2026-12-27 products=1; missing_buyout 2026-12-27 tris M count=1';
    const {api, row, history} = await open(t, state('partial', summary));
    api.runs[supply] = [run('partial', '2026-12-28T02:00:00Z', summary)];
    // When
    const attempts = await history(1, 0);
    // Then
    for (const text of [await row.innerText(), attempts]) {
        assert.match(text, /27\.12\.2026.*1 товар.*ТРИС.*выкуп.*ДРР.*поля M/is);
        assert.doesNotMatch(text, /поля H/);
    }
});

// allureid: 111c730d-022d-463a-8c18-3201ebd86c79
test('Частичный итог с прошлым успехом и сроком повтора', async t => {
    // Given
    const {row, filter, poll} = await open(t, state('partial', price + '; SECRET 9999'));
    const first = await row.innerText();
    // When
    await poll();
    // Then
    assert.equal(await row.innerText(), first);
    assert.equal(await row.locator('.sync-status').innerText(), 'Частично');
    assert.match(first, /15\.12\.2026.*2 товар/s);
    assert.match(first, /ТРИС.*цен[аы] F.*F, L/is);
    assert.doesNotMatch(first, /SECRET|9999/);
    assert.match(await row.locator('[data-sync-last-run]').innerText(), /15\.12\.2026.*05:06:00 МСК/);
    assert.match(await row.locator('[data-sync-next-run]').innerText(), /16\.12\.2026.*05:01:00 МСК/);
    await filter.selectOption('success');
    assert.equal(await row.isVisible(), false);
    await filter.selectOption('all');
    assert.equal(await row.isVisible(), true);
    assert.equal(await row.locator('[data-sync-history]').isVisible(), true);
    assert.equal(await row.locator('[data-sync-run]').isVisible(), false);
});

// allureid: 4f4174bc-8ae6-440c-89af-6aecd9fc1e22
test('Пять частичных попыток без полного успеха', async t => {
    // Given
    const {api, row, filter, history, poll} = await open(t, state('partial', ads, {
        last_success_at: null, next_run_at: tomorrow, last_started_at: stamp('51'),
    }));
    api.runs[supply] = ['51', '21', '06', '01', '00'].map(minute => run('partial', stamp(minute), ads));
    // When
    await filter.selectOption('empty');
    await poll();
    // Then
    assert.equal(await row.isVisible(), false);
    await filter.selectOption('all');
    const text = await row.innerText();
    assert.match(text, /Частично/);
    assert.match(text, /15\.12\.2026.*1 товар.*TOYKA.*CPC.*I, J, K/s);
    assert.doesNotMatch(await row.locator('[data-sync-last-run]').innerText(), /\d\d:\d\d/);
    assert.match(text, /17\.12\.2026.*05:00:00 МСК/);
    api.runs[supply][0].error = '2026-12-15 gaps=2; recovered_partial 2026-12-15 tris I,J,K count=1';
    const attempts = await history(5, 0);
    assert.equal(attempts.match(/Частично/g).length, 5);
    assert.match(attempts, /строк с прочерками.*2/i);
});

// allureid: b74916cd-1724-43c7-81cf-07eb8830ba7a
test('Ошибка дозагрузки не сдвигает последний полный успех', async t => {
    // Given
    const {api, row, filter, history, poll} = await open(t, state('partial', snapshot));
    assert.match(await row.innerText(), /Частично/);
    api.states = [state('error', failed, {next_run_at: stamp('06'), last_started_at: stamp('01')})];
    api.runs[supply] = [run('error', stamp('01'), failed), run('partial', stamp('00'), snapshot)];
    // When
    await poll();
    // Then
    assert.equal(await row.locator('.sync-status').innerText(), 'Ошибка');
    assert.match(await row.innerText(), /запис.*Google Таблиц/i);
    assert.match(await row.locator('[data-sync-last-run]').innerText(), /15\.12\.2026.*05:06/);
    assert.match(await row.locator('[data-sync-next-run]').innerText(), /16\.12\.2026.*05:06/);
    await filter.selectOption('success');
    assert.equal(await row.isVisible(), false);
    await filter.selectOption('all');
    assert.match(await history(2, 0), /05:01.*Ошибка.*Google Таблиц.*05:00.*Частично.*ТРИС.*сним.*H, I, J, K/is);
});

// allureid: 214bc7c7-4c1b-478d-b83c-b36605769172
test('История после дополнения и завершение текущего запуска', async t => {
    // Given
    const {api, row, history, close, poll} = await open(t, state('running', null, {last_started_at: stamp('06')}));
    const runs = [run('running', stamp('06')), run('error', stamp('01'), failed),
        run('partial', stamp('00'), snapshot), run('success', previous)];
    api.runs[supply] = runs;
    assert.match(await history(4, 1), /Выполняется.*В процессе.*Ошибка.*Частично/s);
    await close();
    // When
    const finished = '2026-12-16T02:06:10Z';
    api.states = [state('success', null, {last_success_at: finished, next_run_at: tomorrow})];
    runs[0] = {...runs[0], status: 'success', finished_at: finished, duration_ms: 10000};
    await poll();
    // Then
    assert.match(await row.innerText(), /Успешно.*16\.12\.2026.*05:06:10 МСК/s);
    assert.doesNotMatch(await row.innerText(), /снимок|Частично/);
    const text = await history(4, 2);
    assert.doesNotMatch(text, /Выполняется/);
    assert.match(text, /Ошибка.*Частично.*15\.12\.2026.*1 товар.*ТРИС.*сним.*H, I, J, K/is);
});

// allureid: 9d753d97-4be3-4584-ba56-b82c63f72e4a
test('Сбой чтения истории и повторное открытие клавиатурой', async t => {
    // Given
    const reason = '2026-12-15 products=1; missing_prices 2026-12-15 tris G count=1';
    const {api, page, row, dialog, history, close} = await open(t, state('partial', reason));
    await page.setViewportSize({width: 390, height: 844});
    const gate = Promise.withResolvers();
    api.onHistory = async route => {
        await gate.promise;
        return route.fulfill({status: 503, json: {ok: false}});
    };
    // When
    await row.locator('[data-sync-history]').press('Enter');
    assert.match(await dialog.innerText(), /Загружаю историю/);
    gate.resolve();
    await dialog.getByText('Не удалось загрузить историю', {exact: false}).waitFor();
    await close();
    // Then
    assert.match(await row.innerText(), /Частично.*цен[аы] G/is);
    api.onHistory = null;
    api.runs[supply] = [run('partial', stamp('00'), reason)];
    assert.match(await history(1, 0), /Частично.*15\.12\.2026.*цен[аы] G/is);
    assert.doesNotMatch(await dialog.innerText(), /Не удалось/);
});

// allureid: cf1987f1-c64d-4b5e-9868-b33abc026f45
test('Соседняя выгрузка сохраняет собственный фильтр истории', async t => {
    // Given
    const {api, history, close, dialog, filter} = await open(t, state('error', failed),
        state('running', null, {name: prices}));
    api.runs[supply] = [run('error', stamp('01'), failed), run('partial', stamp('00'), ads)];
    api.runs[prices] = [run('running', '2026-12-16T04:00:00Z', null, prices),
        run('error', '2026-12-16T03:00:00Z', failed, prices), run('success', stamp('00'), null, prices)];
    const original = await history(2, 0);
    await close();
    // When
    await filter.selectOption('running');
    const other = await history(2, 1, prices);
    // Then
    assert.equal(await dialog.locator('h2').innerText(), titles[prices]);
    assert.match(other, /07:00.*Выполняется.*05:00.*Успешно/s);
    assert.doesNotMatch(other, /06:00|Ошибка|Частично|TOYKA|CPC/);
    await close();
    await filter.selectOption('all');
    assert.match(original, /Ошибка.*Частично.*TOYKA.*CPC/s);
    assert.equal(await history(2, 0), original);
});

// allureid: 601688a8-e64a-419b-b968-015a849d232e
test('Скрытая задача не раскрывается через поиск или опрос состояний', async t => {
    // Given
    const {page, row, histories, poll} = await open(t, state('success', null, {name: wb}));
    const visible = page.locator('[data-sync-job="' + wb + '"]');
    assert.equal(await visible.isVisible(), true);
    assert.equal(await row.count(), 0);
    // When
    await page.locator('[data-sync-search]').fill(titles[supply]);
    await poll();
    assert.equal(await visible.isVisible(), false);
    await page.locator('[data-sync-reset]').click();
    await page.reload();
    // Then
    await visible.locator('[data-sync-history]').waitFor();
    assert.equal(await row.count(), 0);
    assert.doesNotMatch(await page.locator('#integration-sync').innerText(), /снабжения|Частично/);
    assert.deepEqual(histories, []);
});
