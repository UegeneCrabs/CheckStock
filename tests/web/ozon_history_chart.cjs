const assert = require('node:assert/strict');
const test = require('node:test');

// Достаточно дерева элементов и координат в масштабе 1:1 для выбора даты клавиатурой.
class Element {
    constructor(tag) {
        this.tag = tag;
        this.children = [];
        this.dataset = {};
        this.style = {setProperty() {}};
        this.attrs = {};
        this.offsetWidth = 300;
        this.offsetHeight = 120;
    }
    setAttribute(key, value) { this.attrs[key] = String(value); }
    getAttribute(key) { return this.attrs[key]; }
    removeAttribute(key) { delete this.attrs[key]; }
    append(...nodes) {
        for (const node of nodes) {
            node.parentElement = this;
            this.children.push(node);
        }
    }
    replaceChildren(...nodes) { this.children = []; this.append(...nodes); }
    replaceWith(node) { this.parentElement.replaceChildren(node); }
    get textContent() { return this.text ?? this.children.map(node => node.textContent).join(''); }
    set textContent(value) { this.text = value; }
    all(tag) { return this.children.flatMap(node => node.tag === tag ? [node] : node.all(tag)); }
    querySelector(tag) { return this.all(tag)[0]; }
    getBoundingClientRect() { return {top: 300, bottom: 480, left: 0, right: 540, width: 540}; }
    getScreenCTM() { return {d: 1}; }
    closest() { return null; }
    addEventListener() {}
}

global.window = {addEventListener() {}};
global.DOMPoint = class {
    constructor(x) { this.x = x; }
    matrixTransform() { return this; }
};
global.document = {
    body: new Element('body'),
    documentElement: {clientWidth: 1024, clientHeight: 768},
    createElement: tag => new Element(tag),
    createElementNS: (namespace, tag) => new Element(tag),
    createTextNode: text => Object.assign(new Element('#text'), {text}),
    addEventListener() {},
};
require('../../static/economics/ozon/history-bars.js');
require('../../static/economics/ozon/history-chart.js');

function showHistory(rows, metrics) {
    const root = new Element('section');
    const header = new Element('header');
    const heading = new Element('h3');
    root.append(header);
    header.append(heading);
    document.body.replaceChildren(root);
    const settings = {days: 7, order: metrics, visible: metrics, enabled: true};
    const chart = window.OzonProductChart.mount(heading, new Element('small'), {value: settings});
    chart.show(rows);
    return {
        get svg() { return root.querySelector('svg'); },
        show: chart.show,
        selectMetrics(visible) { settings.visible = visible; chart.sync(); },
        selectDay(daysBack) {
            const svg = this.svg;
            svg.onfocus();
            for (let i = 0; i < daysBack; i++) svg.onkeydown({key: 'ArrowLeft', preventDefault() {}});
            const tip = document.body.children.find(node => node.attrs.role === 'tooltip');
            assert.equal(tip.hidden, false);
            return tip.children.map(row => row.textContent.trim()).join('\n');
        },
    };
}

function positions(day) {
    return [
        {date: '2026-12-04', search_position: 10},
        {date: '2026-12-05', search_position: null, ...day},
        {date: '2026-12-06', search_position: 20},
    ];
}

function checkGap(svg) {
    // У позиции две отдельные точки без соединительного отрезка через пропуск.
    const path = svg.querySelector('path').getAttribute('d');
    assert.deepEqual(path.match(/[ML]/g), ['M', 'M']);
}

// allureid: d4415f7b-45f1-425c-9ff8-82957ed9e064
test('Подсказка показывает разные позиции по SKU, общую конверсию, ноль корзин и качество рекламы', () => {
    // Given
    const rows = positions({
        funnel_skus: [
            {sku: '1', search_position: 12, cart_conversion: 8},
            {sku: '2', search_position: 19, cart_conversion: 8},
        ],
        cart_conversion: 8, carts: 0, advertising_rub: 25, partial_fields: ['ads'],
    });
    // When
    const chart = showHistory(rows, ['search_position', 'cart_conversion', 'carts', 'advertising_rub']);
    const tip = chart.selectDay(1);
    // Then
    assert.match(tip, /05\.12\.2026/);
    assert.match(tip, /Позиция в поиске и категории/);
    assert.match(tip, /SKU\s*1\s*[:·—]?\s*12/);
    assert.match(tip, /SKU\s*2\s*[:·—]?\s*19/);
    assert.equal(tip.match(/8\s*%/g)?.length, 1);
    assert.match(tip, /В корзину всего\s*0/);
    assert.match(tip, /Реклама по артикулу\s*25\s*₽ · неполные данные/);
    assert.equal(tip.match(/неполные данные/g)?.length, 1);
    checkGap(chart.svg);
});

// allureid: 0dc90872-68df-4761-91c1-c40bbc208377
test('Прежний ответ без детализации оставляет разрыв, прочерк и предупреждение о корзинах', () => {
    // Given
    const rows = positions({carts: 5, partial_fields: ['funnel']});
    // When
    const chart = showHistory(rows, ['search_position', 'carts']);
    const tip = chart.selectDay(1);
    // Then
    assert.match(tip, /В корзину всего\s*5\s*· неполные данные/);
    assert.match(tip, /Позиция в поиске и категории\s*—/);
    assert.doesNotMatch(tip, /SKU/);
    checkGap(chart.svg);
});

// allureid: cb4748eb-1d8a-4d57-9125-1525f6e20321
test('Выключенный ряд и убыток вне выбранной недели не сдвигают ноль вверх', () => {
    // Given
    const metrics = ['orders_count', 'sales_units', 'margin_rub'];
    const rows = Array.from({length: 14}, (_, i) => ({
        date: '2026-12-' + String(i + 1).padStart(2, '0'),
        orders_count: 75, sales_units: 11, margin_rub: i < 7 ? -100 : -10,
    }));
    const chart = showHistory(rows, metrics);
    // When
    chart.selectMetrics(['orders_count', 'sales_units']);
    const hidden = chart.svg;
    chart.show(rows.map((row, i) => i < 7 ? row : {...row, margin_rub: 10}));
    chart.selectMetrics(metrics);
    // Then
    for (const svg of [hidden, chart.svg]) {
        const bars = svg.all('rect');
        assert.equal(bars.length, 14);
        const [orders, sales] = bars.map(node => node.attrs);
        assert.equal(+orders.y + +orders.height, 150);
        assert.equal(+sales.y + +sales.height, 150);
        assert.ok(Math.abs(orders.height / sales.height - 75 / 11) < 1e-6);
        assert.ok(svg.all('line').some(line => line.attrs.y1 === '150' && line.attrs.y2 === '150'));
    }
});

// allureid: e5873d52-d4d6-46e1-9b12-d4de1f8b9528
test('Общий ноль сохраняет пропорцию малого убытка в рублях и ограничивает минус по марже', () => {
    // Given
    const rows = [
        {date: '2026-12-04', margin_rub: 100, margin_percent: 5},
        {date: '2026-12-05', margin_rub: 0, margin_percent: 0},
        {date: '2026-12-06', margin_rub: -1, margin_percent: -30},
    ];
    // When
    const chart = showHistory(rows, ['margin_rub', 'margin_percent']);
    const tip = chart.selectDay(0);
    // Then
    assert.match(tip, /Прибыль за день\s*[−-]1\s*₽/);
    assert.match(tip, /Факт. маржа\s*[−-]30\s*%/);
    const ys = chart.svg.all('circle').map(point => +point.attrs.cy);
    assert.deepEqual(ys, [20, 124, 125.04, 20, 124, 150]);
});
