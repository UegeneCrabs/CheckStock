const assert = require('node:assert/strict');
const test = require('node:test');

global.window = {};
global.document = {
    createElementNS(namespace, tag) {
        return {tag, setAttribute(key, value) { this[key] = value; }};
    },
};
require('../../static/economics/ozon/history-bars.js');
const bars = window.OzonHistoryBars;
const counts = ['orders_count', 'sales_units'];
const profit = (...values) => ({key: 'margin_rub', unit: '₽', values});

function render(days, visible, lines, height = 180) {
    const nodes = [];
    const bounds = bars.layout(days, visible, lines, height);
    bars.draw({
        replaceChildren() { nodes.length = 0; },
        append(node) { nodes.push(node); },
    }, days, bounds);
    return {
        bounds,
        rects: nodes.filter(node => node.tag === 'rect'),
        grid: nodes.filter(node => node.tag === 'line'),
        labels: nodes.filter(node => node.tag === 'text'),
        y: (key, value) => bars.y(bounds, value, bounds.lineScales[key]),
    };
}

function near(actual, expected) {
    assert.ok(Math.abs(actual - expected) < 1e-6, 'Ожидалось ' + expected + ', получено ' + actual);
}

function checkZero({bounds, grid, labels}, expected) {
    const lines = grid.filter(line => line.y1 === expected && line.y2 === expected);
    assert.equal(lines.length, 1, 'Нужна одна горизонталь на y=' + expected);
    assert.equal(lines[0].x1, bounds.left);
    assert.equal(lines[0].x2, bounds.right);
    const zeros = labels.filter(label => label.textContent === '0');
    assert.equal(zeros.length, 1);
    assert.ok(Math.abs(zeros[0].y - expected) < 6);
}

// allureid: 793bf510-5fb8-4370-a939-a5c29d2de7cc
test('Оба столбца начинаются на общем нуле, убыток занимает нижнюю пятую часть', () => {
    // Given
    const days = [{orders_count: 100, sales_units: 40}, {}];
    // When
    const chart = render(days, counts, [profit(20, -80)]);
    // Then
    checkZero(chart, 124);
    const [orders, sales] = chart.rects;
    near(orders.y + orders.height, 124);
    near(sales.y + sales.height, 124);
    near(orders.height, 104);
    near(sales.height, 41.6);
    near(chart.y('margin_rub', 20), 20);
    near(chart.y('margin_rub', -80), 150);
    const negative = chart.labels.filter(label => label.y > 130).map(label => label.textContent);
    assert.match(negative.join(' '), /[−-]80\s*₽/);
    assert.doesNotMatch(negative.join(' '), /шт/);
});

// allureid: d10e7930-c578-4ea2-bd56-cca54121789f
test('При одних убытках на минимальной высоте сохраняется порядок точек и место для подписей', () => {
    // Given
    const lines = [profit(-10, -1000)];
    // When
    const chart = render([{}, {}], [], lines, 120);
    // Then
    checkZero(chart, 76);
    const small = chart.y('margin_rub', -10);
    assert.ok(small > 76 && small < 90);
    near(chart.y('margin_rub', -1000), 90);
    const labels = chart.labels.filter(label => label.y >= 76).sort((a, b) => a.y - b.y);
    assert.match(labels.at(-1).textContent, /[−-]1\s*000\s*₽/);
    for (let i = 1; i < labels.length; i++) assert.ok(labels[i].y - labels[i - 1].y >= 10);
});

// allureid: 7a3b5af7-0983-42a4-90ff-59012cc71c02
test('Заказы, продажи и прошлая неделя используют одну шкалу штук, края заказов видны', () => {
    // Given
    const days = [{orders_count: 50, sales_units: 60}];
    const previous = {key: 'previous_orders', unit: 'шт.', values: [100]};
    // When
    const chart = render(days, counts, [previous, profit(-80)]);
    // Then
    checkZero(chart, 124);
    const [orders, sales] = chart.rects;
    near(orders.y + orders.height, 124);
    near(sales.y + sales.height, 124);
    near(orders.height, 104 * 0.5);
    near(sales.height, 104 * 0.6);
    near(chart.y('previous_orders', 100), 20);
    assert.equal(orders.class, 'oz-units-orders');
    assert.equal(sales.class, 'oz-units-sales');
    assert.ok(sales.width < orders.width);
    near(orders.x + orders.width / 2, sales.x + sales.width / 2);
});

// allureid: 286ebe11-ea51-4801-ab2a-402c158fb0c4
test('У нулевых заказов нет высоты, пропуск продаж не создаёт столбец', () => {
    // Given
    const days = [{orders_count: 0, sales_units: null}];
    // When
    const chart = render(days, counts, [profit(-80)]);
    // Then
    assert.equal(chart.rects.length, 1);
    assert.equal(chart.rects[0].class, 'oz-units-orders');
    assert.equal(chart.rects[0].height, 0);
    near(chart.rects[0].y, 124);
    checkZero(chart, 124);
});
