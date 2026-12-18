// node --test tests/web/ff_import_preview.cjs (playwright-core + Chrome).
const assert = require('node:assert/strict');
const {test, before, after} = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require('playwright-core');

const root = path.resolve(__dirname, '../..');
const read = file => fs.readFileSync(path.join(root, file), 'utf8').replace(/\r\n/g, '\n');
const sheet = 'https://docs.google.com/spreadsheets/d/test-ff/edit#gid=42';
const file = {name: 'stock.xlsx', mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    buffer: Buffer.from('stock-file-content')};
const row = (source_row, article, barcode, quantity) => ({source_row, article, barcode, quantity});
const missing = [
    row(5, 'U-1', '00051', 2), row(7, '', '00071', 3), row(10, 'U-1', '00051', 4),
    row(11, 'U-2', '', 5), row(12, 'U-3', '00121', 1), row(13, 'U-4', '00131', 5),
];
const numbered = count => Array.from({length: count}, (_, i) => row(i + 2, 'U-' + (i + 2), '000' + (i + 2), 1));

function preview(rows = missing, added = 323) {
    const skipped = rows.reduce((sum, item) => sum + item.quantity, 0);
    return {
        preview: true, confirmation_token: 'token-' + added, source_quantity: added + skipped,
        added_quantity: added, unmatched_quantity: skipped, unmatched: rows.length, unmatched_items: rows,
    };
}
const control = preview();
const corrected = preview(missing.filter(item => item.source_row !== 11), 328);
const report = {added_quantity: 323, applied: 2, unmatched: 6,
    items: [{article: 'A', quantity: 200}, {article: 'B', quantity: 123}]};

function html(slug, marketplace, native) {
    const fragments = {};
    for (const [module, file] of Object.entries({
        'stock/forms/upload': 'stock/forms/client/upload', 'common/modal': 'common/client/modal',
        'common/collapse': 'common/client/collapse',
    })) {
        for (const [, name, body] of read('templates/' + file + '.html').matchAll(/<!-- template: ([\w-]+) -->\n(.*?)\n<!-- endtemplate -->/gs)) {
            fragments[module + '/' + name] = body;
        }
    }
    const scripts = ['common/ui', 'common/collapse', 'common/file-inputs', 'stock/suggestions',
        'stock/row-editor', 'stock/mutation-request', 'stock/store', 'stock/forms/upload'];
    if (!native) scripts.push('common/modal');
    return '<!doctype html><html lang="ru"><meta charset="utf-8"><link rel="stylesheet" href="/static/common/app.css">' +
        '<link rel="stylesheet" href="/static/common/preferences.css">' +
        '<script id="client-templates" type="application/json">' + JSON.stringify(fragments).replaceAll('<', '\\u003c') +
        '</script><main id="store-layout" data-store="' + slug + '" data-marketplace="' + marketplace +
        '" data-mutation-user="1">' + read('templates/stock/forms/upload.html').replace('$ff_options', '<option>Тест</option>') +
        '</main>' + scripts.map(src => '<script src="/static/' + src + '.js"></script>').join('') + '</html>';
}

let browser;
before(async () => { browser = await chromium.launch({channel: 'chrome'}); });
after(async () => { await browser?.close(); });

async function open(t, {link = false, native = false, viewport, slug = 'rimili', marketplace = 'WB'} = {}) {
    const page = await browser.newPage({viewport, locale: 'ru-RU'});
    page.setDefaultTimeout(4000);
    const base = '/stock/' + slug;
    const endpoint = base + '/upload-ff-stock';
    const calls = [], errors = [], dialogs = [];
    const dialog = page.getByRole('dialog');
    const btn = page.locator('#ff-upload-btn');
    const status = page.locator('#ff-upload-status');
    const state = {page, dialog, btn, status, calls, dialogs, link, marketplace, data: control, report};
    page.on('pageerror', e => errors.push(e.message));
    page.on('dialog', async d => {
        dialogs.push({type: d.type(), message: d.message(), requests: calls.length});
        if (state.accept) await d.accept();
        else await d.dismiss();
    });
    await page.addInitScript(() => {
        window.saved = [];
        const set = Storage.prototype.setItem;
        Storage.prototype.setItem = function (key, value) {
            window.saved.push([key, value]);
            set.call(this, key, value);
        };
    });
    t.after(async () => {
        const storage = await page.evaluate(() => [window.saved, {...localStorage}, {...sessionStorage}]);
        await page.close();
        assert.deepEqual(errors, []);
        if (!native) assert.deepEqual(dialogs, []);
        assert.doesNotMatch(JSON.stringify(storage), /unmatched_items|source_row|U-\d|00051|00071|00121|00131|M-1|N[012]|ZZZZZ|MISS/);
    });
    await page.route('**/*', async route => {
        const request = route.request();
        const {pathname} = new URL(request.url());
        if (pathname === base) return route.fulfill({contentType: 'text/html', body: html(slug, marketplace, native)});
        if (/^\/static\/[\w/-]+\.(js|css)$/.test(pathname)) return route.fulfill({path: path.join(root, pathname)});
        if (pathname !== endpoint || request.method() !== 'POST') {
            errors.push(request.url());
            return route.abort();
        }
        const headers = request.headers();
        const form = await new Response(request.postDataBuffer(), {headers}).formData();
        const fields = Object.fromEntries(form);
        if (fields.file) fields.file = {name: fields.file.name, content: await fields.file.text()};
        calls.push({fields, key: headers['idempotency-key'], busy: await btn.isDisabled()});
        if (state.disconnect) return route.abort();
        if (state.error) return route.fulfill(state.error);
        const result = fields.preview ? {preview: state.data} : {report: state.report};
        return route.fulfill({json: {ok: true, ...result}});
    });
    await page.goto('http://localhost' + base);
    await page.getByRole('button', {name: /Загрузка остатков на фулфилмент/}).click();
    await page.selectOption('#ff-upload-select', 'Тест');
    await page.fill('#ff-upload-note', 'Поставка 17');
    await page.getByRole('button', {name: link ? 'Ссылкой' : 'Файлом'}).click();
    if (link) await page.fill('#ff-upload-url', sheet);
    else await page.setInputFiles('#ff-upload-file', file);
    return state;
}

function checkRequests(s, ...steps) {
    const source = s.link ? {sheet_url: sheet} : {file: {name: file.name, content: file.buffer.toString()}};
    const form = {marketplace: s.marketplace, fulfillment: 'Тест', note: 'Поставка 17', ...source};
    assert.equal(s.calls.length, steps.length);
    steps.forEach((step, index) => {
        const {key, fields, busy} = s.calls[index];
        assert.ok(busy);
        if (step === 'preview') {
            assert.equal(key, undefined);
            assert.deepEqual(fields, {...form, preview: '1'});
        } else {
            assert.match(key, /^[\w-]{16,128}$/);
            assert.deepEqual(fields, {...form, confirmation_token: step.confirmation_token});
        }
    });
}

async function submit(s, data = control) {
    s.data = data;
    await s.btn.click();
    await s.dialog.waitFor();
    assert.ok(await s.btn.isDisabled());
    const text = await s.dialog.innerText();
    assert.match(text, /Проверка внесения стока/);
    assert.ok(text.includes('ФФ для распределения ' + s.marketplace));
    assert.match(text, /Повторная загрузка.+ещё раз/);
    assert.deepEqual(await s.dialog.getByRole('button').allInnerTexts(), ['ОТМЕНА', 'ДА']);
    assert.deepEqual(await s.dialog.locator('.import-report-summary strong').allInnerTexts(),
        [String(data.source_quantity), String(data.added_quantity)]);
    assert.ok(text.includes(s.link ? 'в таблице' : 'в файле'));
}

function checkRows(texts, rows) {
    assert.equal(texts.length, rows.length);
    for (const [i, item] of rows.entries()) {
        const fields = texts[i].split(/Строка|Артикул|Штрихкод|Количество/).slice(1)
            .map(value => value.trim().replace(/^:\s*/, '').replace(/\s*шт\.$/, '').replace(/\s*[·,;]$/, ''));
        assert.deepEqual(fields, [String(item.source_row), item.article || '—', item.barcode || '—', String(item.quantity)]);
    }
}

async function checkList(s) {
    const group = s.dialog.locator('details');
    assert.equal(await group.count(), 1, 'Нужен список пропущенных строк');
    assert.ok(await group.evaluate(el => el.open));
    const {unmatched, unmatched_quantity, unmatched_items} = s.data;
    const count = unmatched + (unmatched === 2 || unmatched === 3 ? ' строки' : ' строк');
    assert.equal(await group.locator('summary').innerText(), 'Не найдено в каталоге · ' + count + ' · ' + unmatched_quantity + ' шт.');
    assert.match(await group.innerText(), /не будут внесены/i);
    checkRows(await group.getByRole('listitem').allInnerTexts(), unmatched_items);
    return group;
}

async function finished(s, message) {
    await s.page.locator('#ff-upload-btn:enabled').waitFor();
    assert.match(await s.status.innerText(), message);
    assert.equal(await s.dialog.count(), 0);
}

async function cancel(s, ...steps) {
    await s.dialog.getByRole('button', {name: 'ОТМЕНА'}).click();
    await finished(s, /Отменено\. Сток не изменён\./);
    checkRequests(s, ...steps);
}

async function result(s) {
    await s.dialog.getByText('Результат загрузки поставки').waitFor();
    const text = await s.dialog.innerText();
    assert.deepEqual(await s.dialog.locator('.import-report-summary strong').allInnerTexts(),
        [String(s.report.added_quantity), String(s.report.applied)]);
    assert.ok(text.includes('Не найдено в каталоге: ' + s.report.unmatched));
    assert.doesNotMatch(text, /U-\d|Строка|Штрихкод/);
    const lines = await s.dialog.getByRole('listitem').allInnerTexts();
    assert.deepEqual(lines.map(line => line.replace(/\s+/g, '')), s.report.items.map(item => item.article + '+' + item.quantity + 'шт.'));
    await s.dialog.getByRole('button', {name: 'Понятно'}).click();
    await finished(s, /Готово: добавлено/);
    assert.deepEqual(await s.page.evaluate(() => ({...sessionStorage})), {});
}

// allureid: 95b5432e-bc67-4f96-a337-ac0131a09020
test('Ссылка показывает шесть пропусков до отмены', async t => {
    // Given
    const s = await open(t, {link: true});
    // When
    await submit(s);
    // Then
    await checkList(s);
    await cancel(s, 'preview');
});

// allureid: 809764e8-1c03-4b5d-8c80-5145245d211d
test('Файл показывает шесть пропусков до согласия и только счётчик в отчёте', async t => {
    // Given
    const s = await open(t);
    // When
    await submit(s);
    // Then
    checkRequests(s, 'preview');
    await checkList(s);
    await s.dialog.getByRole('button', {name: 'ДА'}).click();
    await result(s);
    checkRequests(s, 'preview', control);
});

// allureid: ded1b279-5cec-4a18-ace2-87e0e1d5ecab
test('Все товары найдены, пустой блок не показывается', async t => {
    // Given
    const s = await open(t);
    // When
    await submit(s, preview([], 9));
    // Then
    assert.doesNotMatch(await s.dialog.innerText(), /Не найдено в каталоге/);
    assert.equal(await s.dialog.locator('details').count(), 0);
    await cancel(s, 'preview');
});

// allureid: dc9723c7-a7d1-467b-80a3-2063be51f525
test('Без совпадений показаны оба пропуска и ноль к внесению', async t => {
    // Given
    const s = await open(t);
    // When
    await submit(s, preview([row(2, 'M-1', '', 3), row(3, '', '00003', 4)], 0));
    // Then
    await checkList(s);
    await cancel(s, 'preview');
});

// allureid: 1988dd85-fe72-44d6-b1a7-2b0fc3a17046
test('Нулевые пропуски остаются в списке', async t => {
    // Given
    const s = await open(t);
    // When
    await submit(s, preview([0, 1, 2].map(n => row(n + 3, 'N' + n, '', 0)), 8));
    // Then
    await checkList(s);
    await cancel(s, 'preview');
});

// allureid: c5c90d43-934b-457c-87ff-e345757f2d89
test('Старый ответ сохраняет предупреждение на 20 шт. без списка', async t => {
    // Given
    const s = await open(t, {link: true});
    const old = preview();
    delete old.unmatched_items;
    // When
    await submit(s, old);
    // Then
    assert.ok((await s.dialog.innerText()).includes('Не найдено в каталоге: 20 шт. — они не будут внесены.'));
    assert.equal(await s.dialog.locator('details').count(), 0);
    await cancel(s, 'preview');
});

// allureid: 9eb72ea7-a201-429d-b064-c602cc7dfab6
test('Старый ответ без пропусков не показывает предупреждение', async t => {
    // Given
    const s = await open(t);
    const old = preview([], 9);
    delete old.unmatched_items;
    // When
    await submit(s, old);
    // Then
    assert.doesNotMatch(await s.dialog.innerText(), /Не найдено в каталоге/);
    assert.equal(await s.dialog.locator('details').count(), 0);
    await cancel(s, 'preview');
});

function checkNative(s, data) {
    assert.equal(s.dialogs.length, 1);
    const {type, message, requests} = s.dialogs[0];
    assert.equal(requests, 1);
    assert.equal(type, 'confirm');
    assert.doesNotMatch(message, /<[^>]+>/);
    assert.ok(message.includes((s.link ? 'В таблице: ' : 'В файле: ') + data.source_quantity + ' шт.'));
    assert.ok(message.includes('Будет внесено: ' + data.added_quantity + ' шт.'));
    assert.match(message, /Повторная загрузка.+ещё раз/);
    assert.match(message, /WB/);
    assert.match(message, /не будут внесены/i);
    assert.ok(message.includes(data.unmatched + ' строк'));
    assert.ok(message.includes(data.unmatched_quantity + ' шт.'));
    checkRows(message.split('\n').filter(line => line.includes('Строка')), data.unmatched_items);
}

// allureid: f4043a03-6cc6-4656-b589-77984605b27d
test('Системное окно передаёт все 13 строк и позволяет отменить', async t => {
    // Given
    const s = await open(t, {native: true});
    const rows = numbered(13);
    rows[5].article = '';
    rows[9].barcode = '';
    s.data = preview(rows, 0);
    // When
    await s.btn.click();
    // Then
    await finished(s, /Отменено\. Сток не изменён\./);
    checkNative(s, s.data);
    checkRequests(s, 'preview');
});

async function focusByTab(s, target, key) {
    for (let i = 0; i < 6; i++) {
        await s.page.keyboard.press(key);
        if (await target.evaluate(node => node === document.activeElement)) return;
    }
    assert.fail('Недоступно с клавиатуры: ' + target);
}

async function checkLongList(s) {
    const group = await checkList(s);
    const summary = group.locator('summary');
    const list = group.getByRole('list');
    const visible = await s.dialog.evaluate(dialog => {
        const bounds = dialog.getBoundingClientRect();
        const totals = dialog.querySelector('.import-report-summary').getBoundingClientRect();
        const first = dialog.querySelector('details li').getBoundingClientRect();
        return totals.top >= bounds.top && first.bottom <= bounds.bottom;
    });
    assert.ok(visible, 'При открытии видны итоги проверки и первая пропущенная строка');
    assert.equal(await group.locator('b[title], i').count(), 0);
    await focusByTab(s, summary, 'Shift+Tab');
    await s.page.keyboard.press('Enter');
    assert.ok(await summary.isVisible());
    assert.equal(await group.evaluate(el => el.open), false);
    assert.equal(await list.isVisible(), false);
    await s.page.keyboard.press('Space');
    await checkList(s);
    const last = list.getByRole('listitem').last();
    await last.scrollIntoViewIfNeeded();
    assert.ok(await list.evaluate(el => el.scrollTop > 0 && el.scrollWidth <= el.clientWidth));
    assert.ok(await s.dialog.evaluate(el => el.scrollWidth <= el.clientWidth && el.getBoundingClientRect().right <= innerWidth));
    const {article, barcode} = s.data.unmatched_items.at(-1);
    for (const code of [article, barcode]) {
        const value = last.getByText(code, {exact: true});
        await value.scrollIntoViewIfNeeded();
        const selected = await value.evaluate(el => {
            const range = document.createRange();
            range.selectNodeContents(el);
            const selection = getSelection();
            selection.removeAllRanges();
            selection.addRange(range);
            const {left, right} = el.closest('ul').getBoundingClientRect();
            const rects = Array.from(range.getClientRects());
            return {text: selection.toString(), wrapped: rects.length > 1,
                fits: rects.every(rect => rect.left >= left && rect.right <= right)};
        });
        assert.deepEqual(selected, {text: code, wrapped: true, fits: true});
    }
    const cancelBtn = s.dialog.getByRole('button', {name: 'ОТМЕНА'});
    await focusByTab(s, cancelBtn, 'Tab');
    await focusByTab(s, s.dialog.getByRole('button', {name: 'ДА'}), 'Tab');
    await focusByTab(s, cancelBtn, 'Shift+Tab');
    checkRequests(s, 'preview');
    await s.page.keyboard.press('Enter');
    await finished(s, /Отменено\. Сток не изменён\./);
    checkRequests(s, 'preview');
}

const longRows = numbered(30);
longRows[0].article = '';
longRows[1].barcode = '';
longRows[2] = row(4, '<b title="A&B">код</b>', '<i>00&04</i>', 1);
longRows[29] = row(31, '000' + 'Z'.repeat(120) + '-31', '0'.repeat(120) + '31', 1);

// allureid: a249fa46-0413-48c4-94af-47647227d69d
test('На широком экране все 30 строк доступны и безопасны', async t => {
    // Given
    const s = await open(t, {viewport: {width: 1440, height: 900}});
    // When
    await submit(s, preview(longRows, 0));
    // Then
    await checkLongList(s);
});

// allureid: 0167476e-98f7-47f7-be07-3d5abe8434b6
test('На узком экране длинные коды переносятся и выделяются целиком', async t => {
    // Given
    const s = await open(t, {viewport: {width: 360, height: 640}});
    // When
    await submit(s, preview(longRows, 0));
    // Then
    await checkLongList(s);
});

// allureid: 1834da9e-1a3d-49ce-ac69-82ffccdeaf5a
test('Escape закрывает проверку файла без начисления', async t => {
    // Given
    const s = await open(t);
    await submit(s);
    // When
    await s.page.keyboard.press('Escape');
    // Then
    await finished(s, /Отменено\. Сток не изменён\./);
    checkRequests(s, 'preview');
});

// allureid: 546c4285-82cb-4bcb-b045-3bc91c44511e
test('Новая проверка заменяет пропуски после исправления строки 11', async t => {
    // Given
    const s = await open(t, {link: true});
    await submit(s);
    await checkList(s);
    await cancel(s, 'preview');
    // When
    await submit(s, corrected);
    // Then
    await checkList(s);
    assert.doesNotMatch(await s.dialog.innerText(), /U-2/);
    await cancel(s, 'preview', 'preview');
});

// allureid: 2a82016e-0977-4031-b05a-022d0b9d500f
test('Потеря ответа сохраняет ключ и токен до повтора без новой проверки', async t => {
    // Given
    const s = await open(t, {link: true});
    await submit(s);
    s.disconnect = true;
    await s.dialog.getByRole('button', {name: 'ДА'}).click();
    await finished(s, /Ошибка загрузки/);
    checkRequests(s, 'preview', control);
    const saved = await s.page.evaluate(() => Object.values(sessionStorage).map(JSON.parse));
    assert.equal(saved.length, 1);
    assert.match(saved[0].signature, /^[a-f0-9]{64}$/);
    assert.deepEqual(saved[0], {key: s.calls[1].key, signature: saved[0].signature, confirmationToken: control.confirmation_token});
    // When
    s.disconnect = false;
    await s.btn.click();
    // Then
    await result(s);
    checkRequests(s, 'preview', control, control);
    assert.equal(s.calls[1].key, s.calls[2].key);
});

// allureid: 22607abc-7a75-467e-b3d5-332e5739936c
test('Изменение расчёта требует новой проверки без старого ключа', async t => {
    // Given
    const s = await open(t, {link: true});
    await submit(s);
    s.error = {status: 409, json: {ok: false, code: 'confirmation_changed',
        error: 'Расчёт изменился после проверки. Сток не внесён — проверьте цифры ещё раз.'}};
    // When
    await s.dialog.getByRole('button', {name: 'ДА'}).click();
    // Then
    await finished(s, /Расчёт изменился.*проверьте/);
    assert.deepEqual(await s.page.evaluate(() => ({...sessionStorage})), {});
    s.error = null;
    await submit(s, corrected);
    await checkList(s);
    await cancel(s, 'preview', control, 'preview');
});

// allureid: 6ce93a6b-33cd-4d6a-8f11-0efcd88892bc
test('Конфликт кодов не открывает проверку и позволяет сменить файл', async t => {
    // Given
    const s = await open(t);
    s.error = {status: 400, json: {ok: false, error: 'Артикул A и штрихкод 1002 относятся к разным товарам'}};
    // When
    await s.btn.click();
    // Then
    await finished(s, /Артикул A и штрихкод 1002 относятся к разным товарам/);
    assert.doesNotMatch(await s.status.innerText(), /MISS|Готово/);
    await s.page.setInputFiles('#ff-upload-file', {...file, name: 'fixed.xlsx'});
    checkRequests(s, 'preview');
});

// allureid: 45041690-defb-4ae1-a260-3fcfef61af5c
test('После отмены можно выбрать исправленную книгу без отправки', async t => {
    // Given
    const s = await open(t);
    await submit(s);
    await checkList(s);
    // When
    await cancel(s, 'preview');
    await s.page.setInputFiles('#ff-upload-file', {...file, name: 'fixed.xlsx'});
    // Then
    assert.equal(await s.page.locator('.file-drop-text').innerText(), 'fixed.xlsx');
    checkRequests(s, 'preview');
});

// allureid: 11272026-0dd7-48f6-b879-21b95e8d9e59
test('Согласие в системном окне подтверждает только распознанное количество', async t => {
    // Given
    const s = await open(t, {link: true, native: true});
    s.accept = true;
    // When
    await s.btn.click();
    // Then
    await finished(s, /Готово: добавлено 323 шт. в 2 позициях/);
    checkNative(s, control);
    checkRequests(s, 'preview', control);
});

// allureid: 0c306b81-bb2a-4728-9b94-30dddbeb1d31
test('В tris обе отправки относятся к OZON, внесены только две штуки A', async t => {
    // Given
    const s = await open(t, {slug: 'tris', marketplace: 'OZON'});
    s.report = {added_quantity: 2, applied: 1, unmatched: 2, items: [{article: 'A', quantity: 2}]};
    s.data = preview([row(3, 'X', '', 3), row(4, 'Y', '', 4)], 2);
    // When
    await submit(s, s.data);
    // Then
    await checkList(s);
    await s.dialog.getByRole('button', {name: 'ДА'}).click();
    await result(s);
    checkRequests(s, 'preview', s.data);
});
