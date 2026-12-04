// Contract test against the actual table aggregates. No browser or application writes.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
global.window = { CheckStockUI: { escapeHtml: String }, CheckStockPage: { register() {} } };
for (const name of ['ozon/page.js', 'ozon/advertising.js', 'yandex/totals.js']) {
    require(path.resolve(__dirname, '../../static/economics', name));
}

function totals(rows) {
    const products = rows.map(row => {
        const period = row.economics_7d;
        if (period.diagnostic_days) {
            // The compact contract groups equal diagnostic messages by date.
            period.daily = period.diagnostic_days.flatMap(group => group.days.map(day => ({
                day, missing: group.missing, issues: group.issues,
            }))).sort((a, b) => a.day.localeCompare(b.day));
        }
        return window.OzonEconomicsUI.product(row);
    });
    return { table: window.CheckStockYandexTotals(products, false), ads: window.OzonAdvertisingUI.spendTotal(products) };
}

const input = process.argv.length > 2
    ? process.argv.slice(2).map(file => JSON.parse(fs.readFileSync(file, 'utf8')).products)
    : JSON.parse(fs.readFileSync(0, 'utf8'));
const expected = totals(input[0]);
assert.deepEqual(totals(input[1]), expected);
process.stdout.write(JSON.stringify({ columns: Object.keys(expected.table).length, ads: expected.ads.value,
    dayMargin: expected.table[2].value, periodRoi: expected.table[6].value }));
