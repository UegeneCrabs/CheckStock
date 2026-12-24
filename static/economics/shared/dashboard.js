(function () {
    'use strict';

    var root = document.getElementById('unit-economics-1c');
    var configNode = document.getElementById('ue1c-config');
    if (!root || !configNode) return;

    var config = JSON.parse(configNode.textContent || '{}');
    var analyzerCard = config.analyzerCard === true;
    var cardHost = null;
    var cardEdited = false;
    var settingsEdited = false;
    var blockedStores = new Set();
    var detailController = null;
    var previewSequence = 0;
    var savingSettings = new Set();
    if (config.ozonPreview === true) {
        root.querySelector('.ue1c-drawer-tabs').remove();
        root.querySelector('#ue1c-panel-params').remove();
        root.querySelector('#ue1c-panel-economics').removeAttribute('role');
        root.querySelector('#ue1c-drawer-product-link').after(
            root.querySelector('#ue1c-panel-economics .ue1c-calculator-tools'),
        );
    }
    var placeholderMode = config.placeholderMode === true;
    var marketplaceLabel = String(config.marketplaceLabel || 'WB');
    root.classList.toggle('is-placeholder', placeholderMode);
    root.classList.toggle('is-ozon-preview', config.ozonPreview === true);
    root.classList.add('has-totals');
    var products = Array.isArray(config.products) ? config.products : [];
    var productsEndpoint = String(config.productsEndpoint || '/sales/unit-economics-1c?data=1');
    var commissionsEndpoint = String(
        config.commissionsEndpoint || '/sales/unit-economics-1c?data=1&commissions=1',
    );
    var stores = Array.isArray(config.stores) ? config.stores : [];
    var subjectCommissions = Array.isArray(config.subjectCommissions) ? config.subjectCommissions : [];
    var commissionsPromise = null;
    var AUTO_REFRESH_INTERVAL_MS = 5 * 60 * 1000;
    var AUTO_REFRESH_STALE_MS = 60 * 1000;
    var lastProductsLoadedAt = 0;
    var displayedReport = null;
    var stopReportUpdates;
    var restoringComment = false;
    var productsRequestId = 0;
    var productsController = null;
    var canEdit = !placeholderMode && config.canEdit === true;
    var priceApi = config.yandexEconomics
        ? '/api/unit-economics-1c/yandex-market/prices'
        : '/api/unit-economics-1c/prices';
    var priceDestination = config.yandexEconomics ? 'Яндекс Маркете' : 'WB';
    var productsById = {};
    var ozonDetailsByRow = config.ozonPreview ? new WeakMap() : null;
    var visibleOzonDetail = null;
    var failedOzonLoad = null;
    products.forEach(function (product) {
        product._detailLoaded = Boolean(product.details && Array.isArray(product.history));
        productsById[product.id] = product;
    });

    var integer = new Intl.NumberFormat('ru-RU');
    var decimal = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 2 });
    var money = new Intl.NumberFormat('ru-RU', {
        style: 'currency',
        currency: 'RUB',
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
    });
    var preciseMoney = new Intl.NumberFormat('ru-RU', {
        style: 'currency',
        currency: 'RUB',
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
    });
    var userKey = String(config.userKey || 'anonymous');
    var storageNamespace = String(config.storageNamespace || 'checkstock.unit-economics-1c');
    var comments = analyzerCard ? null : window.CheckStockProductComments.create(
        config.ozonPreview ? 'OZON' : config.yandexEconomics ? 'YANDEX MARKET' : 'WB',
        storageNamespace + '.comments.' + userKey,
    );
    var columnsKey = storageNamespace + '.columns.' + userKey;
    var chartKey = storageNamespace + '.chart.' + userKey;
    var priceJobsKey = storageNamespace + '.price-jobs.' + userKey;
    var pendingPriceJobs = readJson(priceJobsKey, []);
    var jobProductsKey = priceJobsKey + '.products';
    var jobProducts = readJson(jobProductsKey, {});
    var sentPriceNotifications = Object.create(null);
    if (!Array.isArray(pendingPriceJobs)) pendingPriceJobs = [];
    var configuredPeriodDays =
        [7, 14, 30].indexOf(Number(config.periodDays)) !== -1 ? Number(config.periodDays) : 7;
    var maxPeriodDays = Math.max(1, Number(config.maxPeriodDays) || 366);
    var toastTimer = 0;
    var rowHighlightTimer = 0;
    var draggedColumnKey = null;
    var sendingPrice = false;
    var editedPriceKind = 'retail';
    var pendingPriceChange = null;
    var pendingTargetCalculator = placeholderMode || analyzerCard ? null : readTargetCalculatorLink();
    var targetCalculatorContext = null;
    var calculatorSessionProductId = null;
    var calculatorDraft = null;
    var calculatorVerifyTimer = 0;
    var calculatorVerifyController = null;
    var calculatorVerifySequence = 0;
    var calculatorVerifyPending = null;
    var calculatorVerified = null;
    var targetPriceQuote = null;
    var targetPriceController = null;
    var detailRequestId = 0;
    var state = {
        query: '',
        store: 'all',
        status: config.ozonPreview ? 'in_stock' : 'all',
        page: 1,
        pageSize: 20,
        periodMode: config.periodMode === 'custom' ? 'custom' : 'preset',
        periodDays: Math.max(1, Number(config.periodDays) || configuredPeriodDays),
        periodFrom: String(config.periodFrom || ''),
        periodTo: String(config.periodTo || ''),
        lastCompleteDay: String(config.lastCompleteDay || config.periodTo || ''),
        selected: null,
        sortColumn: 4,
        sortDirection: -1,
        tableFilters: {},
        productsLoading: products.length === 0,
        productsRefreshing: false,
    };
    var nodes = {
        table: id('ue1c-table'),
        rows: id('ue1c-product-rows'),
        empty: id('ue1c-empty'),
        search: id('ue1c-search'),
        store: id('ue1c-store-filter'),
        ozonProductFilter: id('ue1c-ozon-product-filter'),
        ozonStockPause: id('ue1c-ozon-stock-pause'),
        periodDays: id('ue1c-period-days'),
        periodFrom: id('ue1c-period-from'),
        periodTo: id('ue1c-period-to'),
        periodApply: id('ue1c-period-apply'),
        tableWrap: id('ue1c-table-wrap'),
        pageSize: id('ue1c-page-size'),
        pagePrev: id('ue1c-page-prev'),
        pageNext: id('ue1c-page-next'),
        pageNumbers: id('ue1c-page-numbers'),
        summary: id('ue1c-pagination-summary'),
        overlay: id('ue1c-overlay'),
        productsLoading: id('ue1c-products-loading'),
        productsError: id('ue1c-products-error'),
        productsErrorText: id('ue1c-products-error-text'),
        productsRetry: id('ue1c-products-retry'),
        colgroup: id('ue1c-colgroup'),
        tableHead: id('ue1c-table-head'),
        columnsToggle: id('ue1c-columns-toggle'),
        columnPanel: id('ue1c-column-panel'),
        columnList: id('ue1c-column-list'),
        detail: id('ue1c-detail'),
        detailClose: id('ue1c-detail-close'),
        drawerThumb: id('ue1c-drawer-thumb'),
        detailLoading: id('ue1c-detail-loading'),
        drawerTitle: id('ue1c-drawer-title'),
        drawerMeta: id('ue1c-drawer-meta'),
        drawerProductLink: id('ue1c-drawer-product-link'),
        priceInput: id('ue1c-price-input'),
        sppPriceInput: id('ue1c-spp-price-input'),
        walletPriceInput: id('ue1c-wallet-price-input'),
        calculatorReset: id('ue1c-calculator-reset'),
        calculatorMode: id('ue1c-calculator-mode'),
        calculatorSource: id('ue1c-calculator-source'),
        calculatorFields: id('ue1c-calculator-inputs'),
        subjectSelect: id('ue1c-subject-select'),
        subjectOptions: id('ue1c-subject-options'),
        calculatorInputs: root.querySelectorAll('[data-calculator-input]'),
        breakEven: id('ue1c-break-even'),
        savePrice: id('ue1c-save-price'),
        priceMetrics: id('ue1c-price-metrics'),
        parameters: id('ue1c-parameter-groups'),
        secondaryTaxLabel: id('ue1c-secondary-tax-label'),
        chart: id('ue1c-chart'),
        chartWrap: id('ue1c-chart-wrap'),
        chartTooltip: id('ue1c-chart-tooltip'),
        chartSeriesTooltip: id('ue1c-chart-series-tooltip'),
        chartDailySales: id('ue1c-chart-daily-sales'),
        gluedSection: id('ue1c-glued-section'),
        gluedProducts: id('ue1c-glued-products'),
        confirmModal: id('ue1c-price-confirm-modal'),
        confirmClose: id('ue1c-price-confirm-close'),
        confirmCancel: id('ue1c-price-confirm-cancel'),
        confirmSend: id('ue1c-price-confirm-send'),
        confirmProduct: id('ue1c-price-confirm-product'),
        confirmTarget: id('ue1c-price-confirm-target'),
        confirmGrid: id('ue1c-price-confirm-grid'),
        confirmWarning: id('ue1c-price-confirm-warning'),
        toast: id('ue1c-toast'),
    };
    var period = analyzerCard ? null : window.CheckStockReportDaily.bindPeriod(nodes.periodFrom, nodes.periodTo);

    var columnGroups = [
        { key: 'product', label: 'Товар', fixed: true, columns: [{ index: 0, label: 'Товар', width: config.ozonPreview ? 300 : 260 }] },
        { key: 'newness', label: 'Новинка', columns: [{ index: 23, label: 'Новинка', width: 90 }] },
        { key: 'comments', label: 'Комментарии', columns: [{ index: 1, label: 'Комментарии', width: config.ozonPreview ? 220 : 260 }] },
        {
            key: 'current',
            label: 'Текущая экономика',
            columns: [
                {
                    index: 2,
                    label: 'Маржа на шт., ₽',
                    help: 'Потенциальная чистая прибыль с одной выкупленной единицы по текущим ценам, комиссиям, налогам и расходам за сегодняшний день.',
                    number: true,
                    width: config.ozonPreview ? 90 : 112,
                },
                { index: 3, label: 'ROI, %', number: true, width: config.ozonPreview ? 70 : 85 },
                { index: 24, label: placeholderMode ? 'Скидка, %' : 'СПП, %', number: true, width: 82 },
            ],
        },
        {
            key: 'actual',
            label: 'Экономика за 7 дней',
            columns: [
                { index: 4, label: 'ТО, ₽', number: true, width: 105 },
                { index: 5, label: 'Маржа, ₽', number: true, width: 105 },
                { index: 6, label: 'ROI, %', number: true, width: 85 },
            ],
        },
        {
            key: 'advertising',
            label: 'Реклама за 7 дней',
            columns: [
                { index: 7, label: 'ДРР с выкупом, %', shortLabel: 'ДРР с вык., %', number: true, width: config.ozonPreview ? 90 : 115 },
                { index: 8, label: 'Затраты, ₽', number: true, width: 100 },
                { index: 9, label: 'CTR, %', number: true, width: 78 },
                { index: 10, label: 'CPC, ₽', number: true, width: 78 },
            ],
        },
        {
            key: 'tag',
            label: 'Тег',
            columns: [
                { index: 11, label: 'Цель неделя', number: true, width: config.ozonPreview ? 66 : 90 },
                { index: 12, label: 'Цель день', number: true, width: config.ozonPreview ? 58 : 80 },
                { index: 13, label: 'Статус стока', width: config.ozonPreview ? 66 : 100 },
                { index: 14, label: 'Сток закончится', shortLabel: 'Сток до', width: config.ozonPreview ? 79 : 105 },
                { index: 15, label: 'Код товара', shortLabel: 'Код', width: config.ozonPreview ? 56 : 85 },
                { index: 16, label: 'Факт прош. недели', shortLabel: 'Факт пр. нед.', number: true, width: config.ozonPreview ? 75 : 105 },
                { index: 17, label: 'План прош. недели', shortLabel: 'План пр. нед.', number: true, width: config.ozonPreview ? 75 : 105 },
            ],
        },
        {
            key: 'stock',
            label: 'Остатки',
            columns: [
                { index: 18, label: 'Всего', number: true, width: 75 },
                { index: 19, label: 'FBS', number: true, width: 65 },
                { index: 20, label: 'FBO', number: true, width: 65 },
                { index: 21, label: 'ФФ', number: true, width: 65 },
                { index: 22, label: 'Хватит, дней', number: true, width: 90 },
                {
                    index: 25, label: 'В пути на склады FBO', number: true, width: 125,
                    help: config.ozonPreview
                        ? 'Ещё не принято на склады FBO, включая плановые поставки с известным составом. Знак ≥ означает, что известна только часть количества.'
                        : 'Утверждённые заявки и ещё не принятые товары в отправленных поставках. Черновики, отменённые и завершённые заявки исключены. Знак ≥ означает, что часть количеств пока неизвестна.',
                },
            ],
        },
    ];
    var defaultColumnOrder = columnGroups.map(function (group) {
        return group.key;
    });
    if (config.yandexMetrics === true || config.ozonPreview === true) {
        var currentGroup = columnGroups.find(function (group) { return group.key === 'current'; });
        currentGroup.columns = currentGroup.columns.filter(function (column) { return column.index !== 24; });
    }
    if (config.ozonPreview === true) {
        var firstOzonGroups = ['product', 'newness', 'comments', 'actual', 'tag', 'advertising'];
        defaultColumnOrder = firstOzonGroups.concat(defaultColumnOrder.filter(function (key) {
            return !firstOzonGroups.includes(key);
        }));
        currentGroup.columns.unshift({
            index: 26, label: 'ТО, ₽', number: true, width: 88,
            help: 'Оборот заказов FBO и FBS после отмен за сегодня по московскому времени на момент последней выгрузки.',
        }, {
            index: 29, label: 'Заказы, шт.', number: true, width: 94,
            help: 'Количество товаров в заказах FBO и FBS за сегодня по московскому времени за вычетом отмен на момент последней выгрузки.',
        });
        columnGroups.find(function (group) { return group.key === 'advertising'; }).columns[0].label = 'ДРР с выкупом, %';
    }
    if (config.yandexMetrics === true) {
        columnGroups.find(function (group) { return group.key === 'advertising'; }).columns[0].label = 'Общий ДРР, %';
        columnGroups.find(function (group) { return group.key === 'stock'; }).columns.push({
            index: 27, label: 'Доступно к продаже', number: true, width: 112,
            help: 'Доступный остаток FBS и FBY по данным Яндекс Маркета. Без резерва, ФФ и поставок в пути.',
        });
        columnGroups.find(function (group) { return group.key === 'actual'; }).columns.push({
            index: 28, label: 'Доставлено, шт.', number: true, width: 104,
            help: 'Количество доставленных товаров по датам доставки из отчёта Яндекс Маркета.',
        });
    }
    var savedColumns = readJson(columnsKey, {});
    var columnPreferences = {
        order: Array.isArray(savedColumns.order)
            ? savedColumns.order.filter(function (key) {
                  return defaultColumnOrder.indexOf(key) !== -1;
              })
            : defaultColumnOrder.slice(),
        hidden: Array.isArray(savedColumns.hidden) ? savedColumns.hidden.slice() : [],
        widths: config.ozonPreview && savedColumns.widths && typeof savedColumns.widths === 'object'
            ? savedColumns.widths : {},
    };
    columnPreferences.order = ['product'].concat(
        columnPreferences.order.filter(function (key) {
            return key !== 'product';
        }),
    );
    if (Array.isArray(savedColumns.order) && columnPreferences.order.indexOf('newness') === -1) {
        columnPreferences.order.splice(
            Math.max(columnPreferences.order.indexOf('product') + 1, 0),
            0,
            'newness',
        );
    }
    defaultColumnOrder.forEach(function (key) {
        if (columnPreferences.order.indexOf(key) === -1) columnPreferences.order.push(key);
    });
    var savedChart = readJson(chartKey, {});
    var chartSeries = ['orders', 'stock', 'margin', 'ads', 'drr', 'price'];
    var yandexLines = {
        deliveries: { key: 'delivered_count', label: 'Доставлено', formatter: integer, suffix: ' шт.' },
        salesBoost: { key: 'sales_boost_rub', label: 'Буст продаж', formatter: preciseMoney, suffix: '' },
        impressionsBoost: { key: 'impressions_boost_rub', label: 'Буст показов', formatter: preciseMoney, suffix: '' },
    };
    if (config.yandexEconomics) chartSeries = chartSeries.concat(Object.keys(yandexLines));
    var chartPreferences = {
        series: Array.isArray(savedChart.series)
            ? savedChart.series.filter(function (key) {
                  return chartSeries.indexOf(key) !== -1;
              })
            : chartSeries.filter(function (key) { return key !== 'salesBoost' && key !== 'impressionsBoost'; }),
        compare: savedChart.compare === true,
        priceSeriesVersion: 1,
    };
    if (savedChart.priceSeriesVersion !== 1 && chartPreferences.series.indexOf('price') === -1) {
        chartPreferences.series.push('price');
    }
    if (!chartPreferences.series.length) chartPreferences.series = ['orders', 'stock'];

    function id(value) {
        return document.getElementById(value);
    }
    function readJson(key, fallback) {
        try {
            var parsed = JSON.parse(window.localStorage.getItem(key));
            return parsed && typeof parsed === 'object' ? parsed : fallback;
        } catch (error) {
            return fallback;
        }
    }
    function writeJson(key, value) {
        try {
            window.localStorage.setItem(key, JSON.stringify(value));
            return true;
        } catch (error) {
            return false;
        }
    }
    function validIsoDay(value) {
        var text = String(value || '');
        if (!/^\d{4}-\d{2}-\d{2}$/.test(text)) return false;
        var parts = text.split('-').map(Number);
        var parsed = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2]));
        return parsed.toISOString().slice(0, 10) === text;
    }
    function periodDayCount(dateFrom, dateTo) {
        if (!validIsoDay(dateFrom) || !validIsoDay(dateTo)) return 0;
        var fromParts = dateFrom.split('-').map(Number);
        var toParts = dateTo.split('-').map(Number);
        return (
            Math.floor(
                (Date.UTC(toParts[0], toParts[1] - 1, toParts[2]) -
                    Date.UTC(fromParts[0], fromParts[1] - 1, fromParts[2])) /
                    86400000,
            ) + 1
        );
    }
    function shiftIsoDay(value, offset) {
        if (!validIsoDay(value)) return '';
        var parts = value.split('-').map(Number);
        var parsed = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2] + offset));
        return parsed.toISOString().slice(0, 10);
    }
    function shortPeriodDate(value) {
        var parts = String(value || '').split('-');
        return parts.length === 3 ? parts[2] + '.' + parts[1] : String(value || '');
    }
    var editingPeriod = false;
    function syncPeriodControls() {
        editingPeriod = false;
        nodes.periodDays.value = state.periodMode === 'custom' ? 'custom' : String(state.periodDays);
        period.set(state.periodFrom, state.periodTo);
        nodes.periodFrom.max = state.lastCompleteDay;
        nodes.periodTo.max = state.lastCompleteDay;
    }
    var escapeHtml = window.CheckStockUI.escapeHtml;
    function finite(value, fallback) {
        if (value === null || value === undefined || value === '') return fallback;
        var parsed = Number(value);
        return Number.isFinite(parsed) ? parsed : fallback;
    }
    function negativeValueClass(value) {
        var parsed = finite(value, null);
        return parsed !== null && parsed < 0 ? ' ue1c-roi-negative' : '';
    }
    function pluralProducts(value) {
        var mod10 = value % 10;
        var mod100 = value % 100;
        if (mod10 === 1 && mod100 !== 11) return 'товар';
        if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return 'товара';
        return 'товаров';
    }
    function calculateSppPercent(product) {
        var price = product.price || {};
        var withoutSpp = finite(price.current, null);
        var withSpp = finite(price.with_spp, null);
        if (withoutSpp === null || withoutSpp <= 0 || withSpp === null) return null;
        return ((withoutSpp - withSpp) / withoutSpp) * 100;
    }
    function nullText(value) {
        return value === null || value === undefined || value === '' ? '—' : String(value);
    }
    function coverageDate(value) {
        var parts = String(value || '').split('-');
        return parts.length === 3 ? parts[2] + '.' + parts[1] + '.' + parts[0] : String(value || '');
    }
    function coverageValue(label, value, formatter, coverage, suffix) {
        return nullable(value, formatter, suffix || '');
    }
    function moneyOrNull(value) {
        var parsed = finite(value, null);
        return parsed === null ? '—' : money.format(parsed);
    }
    function tagData(product) {
        if (product.tag_data) return product.tag_data;
        var match = String(product.tag || '').match(
            /([^/]+)\/([^/]+)\/([^/]+)\/([^|]+)\|([^/]+)\/\s*Ф:([^/]+)\/\s*П:(.+)/,
        );
        return match
            ? {
                  goal_week: match[1].trim(),
                  goal_day: match[2].trim(),
                  status: match[3].trim(),
                  ends: match[4].trim(),
                  code: match[5].trim(),
                  fact: match[6].trim(),
                  plan: match[7].trim(),
              }
            : {
                  goal_week: null,
                  goal_day: null,
                  status: null,
                  ends: null,
                  code: null,
                  fact: null,
                  plan: null,
              };
    }
    function mediaHtml(product, className) {
        var initial = (product.name || product.article || '?').slice(0, 1).toUpperCase();
        var image =
            product.image_url && /^https?:\/\//.test(product.image_url)
                ? window.CheckStockUI.render('economics/shared/dashboard/image', {
                      image_url: product.image_url,
                  })
                : '';
        return window.CheckStockUI.render('economics/shared/dashboard/media-html', {
            className: className,
            initial: initial,
            image: image,
        });
    }
    function copyValue(label, value, kind) {
        if (value === null || value === undefined || value === '') {
            return window.CheckStockUI.render('economics/shared/dashboard/copy-value', {
                label: label,
            });
        }
        var copyKind = kind || (/баркод/i.test(label) ? 'Баркод' : 'Артикул');
        return window.CheckStockUI.render('economics/shared/dashboard/copy-value-2', {
            value: value,
            copyKind: copyKind,
            content: copyKind.toLocaleLowerCase('ru-RU'),
            value_2: value,
            content_2: label ? escapeHtml(label) + ' ' : '',
            value_3: value,
        });
    }
    function groupByKey(key) {
        return columnGroups.find(function (group) {
            return group.key === key;
        });
    }
    function visibleColumnGroups() {
        return columnPreferences.order.map(groupByKey).filter(function (group) {
            return group && (group.fixed || columnPreferences.hidden.indexOf(group.key) === -1);
        });
    }
    function pluralDays(value) {
        var mod10 = value % 10;
        var mod100 = value % 100;
        if (mod10 === 1 && mod100 !== 11) return 'день';
        if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return 'дня';
        return 'дней';
    }
    function columnGroupLabel(group) {
        var customRange =
            state.periodMode === 'custom' && state.periodFrom && state.periodTo
                ? shortPeriodDate(state.periodFrom) + '–' + shortPeriodDate(state.periodTo)
                : '';
        if (group.key === 'actual' && customRange) return 'Экономика ' + customRange;
        if (group.key === 'advertising' && customRange) return 'Реклама ' + customRange;
        if (group.key === 'actual')
            return 'Экономика за ' + state.periodDays + ' ' + pluralDays(state.periodDays);
        if (group.key === 'advertising')
            return 'Реклама за ' + state.periodDays + ' ' + pluralDays(state.periodDays);
        return group.label;
    }
    function columnLabel(column) {
        var label = config.ozonPreview && column.shortLabel
            ? window.CheckStockUI.render('economics/shared/dashboard/column-short-label', {
                label: column.label, shortLabel: column.shortLabel,
            })
            : escapeHtml(column.label);
        if (column.help) label = window.CheckStockUI.render('economics/shared/dashboard/column-label', {
            label: label,
            help: column.help,
            help_2: column.help,
        });
        if (config.ozonPreview) label += window.CheckStockUI.render('economics/shared/dashboard/column-resize', {
            index: column.index,
            label: column.label,
        });
        return label;
    }
    function updateOzonColumnWidths() {
        var width = 0;
        var columns = Array.from(nodes.colgroup.children);
        visibleColumnGroups().flatMap(function (group) { return group.columns; }).forEach(function (column, index) {
            var units = Math.max(56, Math.min(640, finite(columnPreferences.widths[column.index], column.width)));
            columns[index].style.width = 'calc(var(--ozon-column-unit, 1px) * ' + units + ')';
            width += units;
        });
        nodes.table.dataset.columnUnits = width;
        nodes.table.style.minWidth = 'calc(var(--ozon-column-unit, 1px) * ' + width + ')';
    }
    function resizeOzonColumn(handle, pixels) {
        var units = window.OzonTableLayout.resizedColumnUnits(handle.closest('th'), Number(nodes.table.dataset.columnUnits), pixels);
        columnPreferences.widths[handle.dataset.columnResize] = Math.max(56, Math.min(640, Math.round(units)));
        updateOzonColumnWidths();
    }
    function renderTableHeader() {
        var groups = visibleColumnGroups();
        nodes.colgroup.innerHTML = groups
            .map(function (group) {
                return group.columns
                    .map(function (column) {
                        return window.CheckStockUI.render('economics/shared/dashboard/render-table-header', {
                            key: group.key,
                            width: column.width,
                        });
                    })
                    .join('');
            })
            .join('');
        if (config.ozonPreview) updateOzonColumnWidths();
        var top = '';
        var sub = '';
        groups.forEach(function (group) {
            if (group.columns.length === 1) {
                var only = group.columns[0];
                top += window.CheckStockUI.render('economics/shared/dashboard/render-table-header-2', {
                    key: group.key,
                    index: only.index,
                    only: columnLabel(only),
                });
                return;
            }
            top += window.CheckStockUI.render('economics/shared/dashboard/render-table-header-3', {
                length: group.columns.length,
                key: group.key,
                group: columnGroupLabel(group),
            });
            sub += group.columns
                .map(function (column, index) {
                    return window.CheckStockUI.render('economics/shared/dashboard/render-table-header-4', {
                        key: group.key,
                        content: column.number ? 'ue1c-num ' : '',
                        content_2: index === 0 ? 'ue1c-group-start' : '',
                        index: column.index,
                        content_3: column.number ? ' data-filter-type="number"' : '',
                        column: columnLabel(column),
                    });
                })
                .join('');
        });
        nodes.tableHead.innerHTML = window.CheckStockUI.render(
            'economics/shared/dashboard/render-table-header-5',
            { top: top, sub: sub },
        );
        nodes.tableHead.insertAdjacentHTML('beforeend', '<tr class="ue1c-totals-row" id="ue1c-totals"></tr>');
        renderTotals(state.productsLoading ? [] : filteredProducts());
    }
    function renderTotals(items) {
        var row = id('ue1c-totals');
        if (!row || !window.CheckStockYandexTotals) return;
        var totals = window.CheckStockYandexTotals(
            items, false, config.yandexMetrics === true, config.ozonPreview === true,
        );
        if (config.ozonPreview && window.OzonAdvertisingUI) totals[8] = window.OzonAdvertisingUI.spendTotal(items);
        row.innerHTML = visibleColumnGroups().map(function (group) {
            return group.columns.map(function (column) {
                var total = totals[column.index] || {};
                var value = column.index === 0 ? 'Итого · ' + items.length : nullable(total.value,
                    total.unit === 'money' ? money : decimal, total.unit === 'percent' ? '%' : '');
                if (total.lowerBound && total.value != null) value = '≥ ' + value;
                return window.CheckStockUI.render('economics/shared/dashboard/total-cell', {
                    index: column.index, value: value, key: group.key, state: '',
                    title: config.yandexMetrics && total.title ? total.title : 'Все товары по текущим фильтрам, включая другие страницы.',
                });
            }).join('');
        }).join('');
    }
    function saveColumnPreferences() {
        columnPreferences.order = ['product'].concat(
            columnPreferences.order.filter(function (key) {
                return key !== 'product';
            }),
        );
        writeJson(columnsKey, columnPreferences);
        renderTableHeader();
        renderColumnSettings();
        renderPage();
        if (window.CheckStockTableFilter && typeof window.CheckStockTableFilter.refresh === 'function') {
            window.CheckStockTableFilter.refresh(nodes.table, { applyFilters: !config.ozonPreview });
        }
    }
    function renderColumnSettings() {
        nodes.columnList.innerHTML = columnPreferences.order
            .map(function (key, index) {
                var group = groupByKey(key);
                if (!group) return '';
                var checked = group.fixed || columnPreferences.hidden.indexOf(key) === -1;
                return window.CheckStockUI.render('economics/shared/dashboard/render-column-settings', {
                    key: key,
                    content: group.fixed ? 'false' : 'true',
                    content_2: checked ? ' checked' : '',
                    content_3: group.fixed ? ' disabled' : '',
                    label: group.label,
                    content_4: group.fixed || index <= 1 ? ' disabled' : '',
                    content_5: index === columnPreferences.order.length - 1 ? ' disabled' : '',
                    content_6: group.fixed ? ' disabled' : '',
                });
            })
            .join('');
    }
    function productState(product) {
        var period = product.economics_7d || {};
        if (finite(period.margin, 0) < 0) return 'negative';
        var stockState = (product.stock && product.stock.state) || {};
        if (stockState.is_low) return 'low';
        if (stockState.is_risk) return 'risk';
        return 'ok';
    }
    function todayOrders(product) {
        return config.ozonPreview ? product.current_economics?.net_orders_count : null;
    }
    function productSearchValue(product) {
        var tag = tagData(product);
        return [
            product.name,
            product.article,
            product.barcode,
            product.store_name,
            comments.text(product),
            tag.goal_week,
            tag.goal_day,
            tag.status,
            tag.ends,
            tag.code,
            tag.fact,
            tag.plan,
            product.rating,
            product.reviews_count,
            product.advertising.drr,
            product.advertising.spend,
            product.is_new ? 'новинка' : (config.yandexMetrics || config.ozonPreview) && product.is_new === false ? 'обычный' : '',
            product.sales_days,
            product.advertising.ctr,
            product.advertising.cpc,
            product.current_economics && product.current_economics.margin,
            product.current_economics && product.current_economics.roi,
            product.current_economics && product.current_economics.turnover,
            ...(config.ozonPreview ? [todayOrders(product), product.stock.inbound] : []),
            calculateSppPercent(product),
            product.economics_7d && product.economics_7d.turnover,
            product.economics_7d && product.economics_7d.margin,
            product.economics_7d && product.economics_7d.roi,
            product.stock.total,
            product.stock.fbs,
            product.stock.fbo,
            product.stock.fulfillment,
            product.stock.days,
            product.stock.sellable,
            product.advertising.delivered,
        ]
            .join(' ')
            .toLocaleLowerCase('ru-RU');
    }
    function columnValue(product, columnIndex) {
        var tag = tagData(product);
        var values = [
            [product.name, product.article, product.barcode, product.store_name].join(' · '),
            comments.text(product),
            product.current_economics && product.current_economics.margin,
            product.current_economics && product.current_economics.roi,
            product.economics_7d && product.economics_7d.turnover,
            product.economics_7d && product.economics_7d.margin,
            product.economics_7d && product.economics_7d.roi,
            product.advertising.drr,
            product.advertising.spend,
            product.advertising.ctr,
            product.advertising.cpc,
            tag.goal_week,
            tag.goal_day,
            tag.status,
            tag.ends,
            tag.code,
            tag.fact,
            tag.plan,
            product.stock.total,
            product.stock.fbs,
            product.stock.fbo,
            product.stock.fulfillment,
            product.stock.days,
            product.is_new === null
                ? null
                : product.is_new
                  ? 'Новинка'
                  : config.yandexMetrics || config.ozonPreview
                    ? 'Обычный'
                    : 'Нет',
            calculateSppPercent(product),
            product.stock.inbound,
            product.current_economics && product.current_economics.turnover,
            product.stock.sellable,
            product.advertising.delivered,
            todayOrders(product),
        ];
        var value = values[Number(columnIndex)];
        return String(value === null || value === undefined ? '—' : value);
    }
    function renderStores() {
        stores.forEach(function (store) {
            var option = document.createElement('option');
            option.value = store.slug;
            option.textContent = store.name;
            nodes.store.appendChild(option);
        });
    }
    function newnessTitle(product) {
        if (!config.ozonPreview) return '';
        const age = product.newness;
        if (!age || age.is_new === null) return 'Нет заказов и положительных остатков в загруженной истории Ozon. Возраст продаж неизвестен.';
        const day = value => String(value).split('-').reverse().join('.');
        const lines = ['По сохранённой истории Ozon, независимо от периода таблицы.'];
        if (age.first_order_day) lines.push('Первый известный заказ: ' + day(age.first_order_day) + '.');
        if (age.first_stock_day) lines.push('Первый известный положительный остаток FBO/FBS: ' + day(age.first_stock_day) + '.');
        lines.push('С первого известного события прошло ' + age.observed_days + ' дн. · МСК.');
        lines.push('Порог новинки — ' + age.threshold_days + ' дн. включительно; больше — обычный товар.');
        lines.push('История может начинаться позже реального старта продаж. Дата создания карточки не используется.');
        return lines.join('\n');
    }

    function ozonStockTitle(stock) {
        var period = stock.period_days;
        var coverage = stock.coverage;
        if (!coverage) return 'Нет данных о заказах для расчёта запаса.';
        var text = 'Заказы после отмен за ' + period + ' ' + pluralDays(period) + ' по Москве, включая сегодня.';
        if (!coverage.complete) {
            var missing = (coverage.missing_dates || []).map(coverageDate);
            return text + ' Учтено ' + coverage.days + ' из ' + period + ' дней.' +
                (missing.length ? ' Пропущены даты ' + missing.join(', ') + '.' : '');
        }
        return text + ' Всего ' + nullable(stock.orders_21d, integer, ' шт.') +
            ' В среднем ' + nullable(stock.average_daily_orders, decimal, ' шт. в день.');
    }
    function stockStatusCategory(label) {
        var status = String(label ?? '').trim().toLowerCase();
        if (status === 'good' || status === 'normal') return 'normal';
        if (status === 'low' || status === 'мало' || /^short\d*$/.test(status)) return 'low';
        return status === 'over' ? 'over' : 'unknown';
    }
    function renderProduct(product) {
        var tag = tagData(product);
        var rowClasses = [];
        if (state.selected === product.id) rowClasses.push('is-selected');
        var drr = finite(product.advertising.drr, null);
        var drrClass = drr !== null && drr >= 18 ? ' is-high' : drr !== null && drr >= 12 ? ' is-medium' : '';
        var advertisingTitle =
            'Период ' +
            nullText(product.advertising.period_from) +
            ' — ' +
            nullText(product.advertising.period_to) +
            ' · ТО воронки ' +
            nullable(product.advertising.orders_amount, preciseMoney);
        var economics = product.economics_7d || {};
        var turnoverCoverage = economics.turnover_coverage || null;
        var marginCoverage = economics.margin_coverage || null;
        var roiCoverage = economics.roi_coverage || marginCoverage;
        var stock = product.stock || {};
        var stockTitle = config.ozonPreview ? ozonStockTitle(stock) :
            'Заказы воронки за ' +
            integer.format(finite(stock.period_days, 21)) +
            ' дн.: ' +
            integer.format(finite(stock.orders_21d, 0)) +
            ' · среднесуточно: ' +
            decimal.format(finite(stock.average_daily_orders, 0));
        var current = product.current_economics || {};
        var noOrdersWithAds = Number(current.orders) === 0 && Number(current.advertising_spend) > 0;
        var currentTitle =
            'Сегодня, ' +
            nullText(current.period_to) +
            ' · заказы ' +
            nullable(current.orders, integer) +
            ' · выкуп ' +
            (finite(current.buyout_percent, null) === null
                ? '—'
                : decimal.format(finite(current.buyout_percent, 0)) + '%') +
            (product.advertising.buyout_default_applied ? ' · выкуп по умолчанию' : '') +
            ' · реклама ' +
            nullable(current.advertising_spend, preciseMoney) +
            (noOrdersWithAds ? config.ozonPreview
                ? '\nЗаказов нет: маржа на штуку не определена, прибыль дня равна минус рекламе.'
                : '\nЗаказов нет: текущий результат равен расходам на рекламу со знаком минус.' : '') +
            (config.ozonPreview && current.formula ? '\n' + current.formula : '');
        if (placeholderMode) {
            if (config.yandexEconomics && product.ym_economics) {
                var ym = product.ym_economics;
                currentTitle =
                    'Яндекс Маркет · ' + ym.scheme + ' · МСК\n' + currentTitle;
            } else if (!config.ozonPreview) {
                currentTitle = 'Данные пока не подключены';
            }
            if (config.yandexMetrics === true) {
                advertisingTitle =
                    'Период ' +
                    nullText(product.advertising.period_from) +
                    ' — ' +
                    nullText(product.advertising.period_to) +
                    ' · сумма заказов после отмен ' +
                    nullable(product.advertising.orders_amount, preciseMoney) +
                    '\nДРР по доставкам с бустом продаж ' +
                    nullable(product.advertising.sales_drr, decimal, '%') +
                    ' · ДРР буста показов ' +
                    nullable(product.advertising.impressions_drr, decimal, '%') +
                    '\nДоставлено с бустом продаж ' +
                    nullable(product.advertising.boosted_deliveries, integer, ' шт.') +
                    ' · выкуп ' +
                    nullable(product.advertising.buyout_percent, decimal, '%') +
                    (product.advertising.buyout_default_applied ? ' (по умолчанию)' : '') +
                    ' за ' +
                    nullText(product.advertising.buyout_period_from) +
                    ' — ' +
                    nullText(product.advertising.buyout_period_to) +
                    ' · дней рекламы: ' +
                    finite((product.advertising.coverage || {}).days, 0) +
                    '/' +
                    finite((product.advertising.coverage || {}).expected_days, 0);
                stockTitle =
                    stock.orders_21d === null
                        ? 'Данных о заказах пока нет'
                        : stockTitle.replace('Заказы воронки', 'Заказы ЯМ');
            } else if (config.ozonPreview === true) {
                advertisingTitle =
                    product.advertising.spend === null
                        ? 'Показатели рекламы Ozon пока не загружены из Performance API'
                        : 'Реклама Ozon за ' + nullText(product.advertising.period_from) +
                          ' — ' + nullText(product.advertising.period_to) +
                          ' · расход ' + nullable(product.advertising.spend, preciseMoney) +
                          ' · ТО после отмен ' + nullable(economics.turnover, preciseMoney);
            } else {
                advertisingTitle = stockTitle = currentTitle;
            }
        }
        var cells = {};
        cells.product = window.CheckStockUI.render('economics/shared/dashboard/render-product', {
            content: mediaHtml(product, 'ue1c-product-thumb'),
            id: product.id,
            name: product.name,
            content_2: copyValue('Арт.', product.article),
            content_3: copyValue('Баркод', product.barcode),
            store_name: product.store_name,
            rating: nullText(product.rating),
            reviews_count: nullText(product.reviews_count),
            product: '',
        });
        cells.comments = window.CheckStockUI.render('economics/shared/dashboard/render-product-2', {
            id: product.id,
            content:
                (placeholderMode && config.yandexMetrics !== true && config.ozonPreview !== true) || !comments.ready
                    ? ' placeholder="—" disabled'
                    : ' placeholder="Добавить комментарий…"',
            name: product.name,
            id_2: comments.text(product),
        });
        cells.newness = window.CheckStockUI.render('economics/shared/dashboard/render-product-5', {
            title: newnessTitle(product),
            content: product.is_new ? ' is-new' : '',
            content_2: product.is_new === null ? '—' : product.is_new ? 'Новинка' : 'Обычный',
            content_3:
                config.yandexMetrics === true
                    ? product.is_new === null
                        ? window.CheckStockUI.render('economics/shared/dashboard/render-product-3')
                        : ''
                    : window.CheckStockUI.render('common/ui/small-text', {
                          content:
                              product.sales_days === null || product.sales_days === undefined
                                  ? 'нет данных'
                                  : (config.ozonPreview ? '≥ ' : '') + integer.format(product.sales_days) + ' дн.',
                      }),
        });
        var currentSpp = calculateSppPercent(product);
        cells.current = window.CheckStockUI.render('economics/shared/dashboard/render-product-6', {
            orderCells: config.ozonPreview === true ? window.CheckStockUI.render(
                'economics/shared/dashboard/ozon-order-cells', {
                    state: '',
                    value: coverageValue('ТО за сегодня после отмен · ' + coverageDate(current.period_to) + ' · МСК',
                        current.turnover, money, current.turnover_coverage),
                    orders: nullable(todayOrders(product), integer),
                }) : '',
            currentStart: config.ozonPreview === true ? '' : ' ue1c-group-start',
            marginState: '',
            currentTitle: 'Чистая прибыль на одну выкупленную штуку.',
            content: nullable(current.margin, money),
            roi: negativeValueClass(current.roi),
            roiState: '',
            currentTitle_2: 'ROI = маржа на 1 штуку ÷ закупочная цена × 100%.',
            content_2: nullable(current.roi, decimal, '%'),
            discountCell: config.yandexMetrics === true || config.ozonPreview === true ? '' : window.CheckStockUI.render(
                'economics/shared/dashboard/current-discount-cell', { value: nullable(currentSpp, decimal, '%') }),
        });
        cells.actual = window.CheckStockUI.render('economics/shared/dashboard/render-product-7', {
            turnoverCoverage: '',
            content: coverageValue('ТО после отмен', economics.turnover, money, turnoverCoverage),
            marginCoverage: '',
            content_2: coverageValue('Маржа', economics.margin, money, marginCoverage),
            roiCoverage: '',
            roi: negativeValueClass(economics.roi),
            content_3: coverageValue('ROI', economics.roi, decimal, roiCoverage, '%'),
        });
        cells.advertising = window.CheckStockUI.render('economics/shared/dashboard/render-product-8', {
            drrCoverage: '',
            adCoverage: '',
            drrClass: drrClass,
            advertisingTitle: config.ozonPreview && window.OzonAdvertisingUI ? window.OzonAdvertisingUI.drrTooltip(product) : advertisingTitle,
            content: config.ozonPreview && window.OzonAdvertisingUI ? window.OzonAdvertisingUI.drrContent(product) : drr === null ? '—' : coverageValue('ДРР', drr, decimal,
                product.advertising.drr_coverage, '%'),
            advertisingTitle_2: config.ozonPreview && window.OzonAdvertisingUI ? window.OzonAdvertisingUI.spendTooltip(product) : advertisingTitle,
            content_2: config.ozonPreview && window.OzonAdvertisingUI ? window.OzonAdvertisingUI.spendContent(product) : coverageValue('Расходы на рекламу', product.advertising.spend, money,
                product.advertising.coverage),
            content_3: config.ozonPreview && window.OzonAdvertisingUI ? window.OzonAdvertisingUI.trafficContent(product, 'ctr') : coverageValue('CTR', product.advertising.ctr, decimal,
                product.advertising.coverage, '%'),
            content_4: config.ozonPreview && window.OzonAdvertisingUI ? window.OzonAdvertisingUI.trafficContent(product, 'cpc') : coverageValue('CPC', product.advertising.cpc, preciseMoney,
                product.advertising.coverage),
        });
        cells.tag = window.CheckStockUI.render('economics/shared/dashboard/render-product-9', {
            goal_week: nullText(tag.goal_week),
            goal_day: nullText(tag.goal_day),
            status: stockStatusCategory(tag.status),
            status_2: nullText(tag.status === '' ? null : tag.status),
            ends: nullText(tag.ends),
            code: nullText(tag.code),
            fact: nullText(tag.fact),
            plan: nullText(tag.plan),
        });
        cells.stock = window.CheckStockUI.render('economics/shared/dashboard/render-product-10', {
            content: nullable(stock.total, integer),
            content_2: nullable(stock.fbs, integer),
            content_3: nullable(stock.fbo, integer),
            content_4: nullable(stock.fulfillment, integer),
            stockTitle: config.ozonPreview ? stockTitle : '',
            fulfillmentTitle: config.ozonPreview ? (stock.fulfillment_locations || []).map(function (location) {
                return location.name + ' — ' + nullable(location.quantity, integer, ' шт.');
            }).join('\n') : '',
            stockCoverage: '',
            content_5: config.ozonPreview
                ? nullable(stock.days, decimal)
                : coverageValue('Запас в днях · ' + stockTitle, stock.days, integer, stock.coverage),
        });
        cells.stock += window.CheckStockUI.render(
            'economics/shared/dashboard/inbound-cell', {
                value: (stock.inbound_partial && stock.inbound != null ? '≥ ' : '') + nullable(stock.inbound, integer),
                state: stock.inbound_partial || stock.inbound == null ? ' ue1c-partial-cell' : '',
                title: stock.inbound_message || (stock.inbound == null
                    ? 'Количество в поставках не подтверждено.' : 'Отправлено, ещё не принято на склад FBO.'),
            });
        if (config.yandexMetrics === true) {
            cells.stock += window.CheckStockUI.render('economics/shared/dashboard/inbound-cell', {
                value: nullable(stock.sellable, integer),
                state: stock.sellable == null ? ' ue1c-partial-cell' : '',
                title: stock.sellable == null ? 'Нет полной разбивки доступного остатка по складам.' : 'Доступный остаток по складам FBS и FBY.',
            });
            cells.actual += window.CheckStockUI.render('economics/shared/dashboard/inbound-cell', {
                value: coverageValue('Доставки', product.advertising.delivered, integer, product.advertising.drr_coverage, ' шт.'),
                state: '',
                title: 'Отчёт Яндекс Маркета за выбранный период. С бустом: ' + nullable(product.advertising.boosted_deliveries, integer, ' шт.'),
            });
        }
        return window.CheckStockUI.render('economics/shared/dashboard/render-product-11', {
            id: product.id,
            content: rowClasses.length ? ' class="' + rowClasses.join(' ') + '"' : '',
            content_2: visibleColumnGroups()
                .map(function (group) {
                    return cells[group.key] || '';
                })
                .join(''),
        });
    }
    function matchesStatus(product) {
        if (config.ozonPreview) {
            if (state.status === 'incomplete') return product.calculation_incomplete === true;
            if (state.status === 'new') return product.is_new === true;
            if (state.status === 'negative') return productState(product) === 'negative';
            return true;
        }
        return state.status === 'all' ||
            (state.status === 'risk' || state.status === 'low'
                ? product.stock && product.stock.state && product.stock.state['is_' + state.status]
                : state.status === 'new'
                  ? product.is_new === true
                  : productState(product) === state.status);
    }
    function externallyFilteredProducts() {
        var query = state.query.trim().toLocaleLowerCase('ru-RU');
        return products.filter(function (product) {
            return (
                (state.store === 'all' || product.store_slug === state.store) &&
                matchesStatus(product) &&
                (!query || productSearchValue(product).indexOf(query) !== -1)
            );
        });
    }
    function filteredProducts() {
        var activeColumns = Object.keys(state.tableFilters);
        var result = externallyFilteredProducts().filter(function (product) {
            return activeColumns.every(function (columnIndex) {
                return state.tableFilters[columnIndex].has(columnValue(product, columnIndex));
            });
        });
        result.sort(function (left, right) {
            var leftValue = columnValue(left, state.sortColumn);
            var rightValue = columnValue(right, state.sortColumn);
            var leftNumber = finite(leftValue, null);
            var rightNumber = finite(rightValue, null);
            if (leftNumber !== null && rightNumber !== null)
                return (leftNumber - rightNumber) * state.sortDirection;
            return (
                String(leftValue || '').localeCompare(String(rightValue || ''), 'ru') * state.sortDirection
            );
        });
        return result;
    }
    function tableFilterValues(columnIndex) {
        return externallyFilteredProducts().map(function (product) {
            return columnValue(product, columnIndex);
        });
    }
    function applyTableFilters(filters) {
        state.tableFilters = filters || {};
        resetPageAndRender(true);
    }
    function applyTableSort(columnIndex, direction) {
        state.sortColumn = Number(columnIndex);
        state.sortDirection = direction === 'desc' ? -1 : 1;
        resetPageAndRender();
    }
    function paginationItems(totalPages) {
        if (totalPages <= 7)
            return Array.from({ length: totalPages }, function (_, index) {
                return index + 1;
            });
        var items = [1];
        var start = Math.max(2, state.page - 1);
        var end = Math.min(totalPages - 1, state.page + 1);
        if (state.page <= 4) end = 5;
        if (state.page >= totalPages - 3) start = totalPages - 4;
        if (start > 2) items.push('gap');
        for (var page = start; page <= end; page += 1) items.push(page);
        if (end < totalPages - 1) items.push('gap');
        items.push(totalPages);
        return items;
    }
    function renderPagination(total) {
        var totalPages = Math.max(1, Math.ceil(total / state.pageSize));
        state.page = Math.min(Math.max(1, state.page), totalPages);
        var first = total ? (state.page - 1) * state.pageSize + 1 : 0;
        var last = total ? Math.min(state.page * state.pageSize, total) : 0;
        nodes.summary.textContent = total
            ? 'Показано ' +
              integer.format(first) +
              '–' +
              integer.format(last) +
              ' из ' +
              integer.format(total) +
              ' ' +
              pluralProducts(total)
            : 'Показано 0 товаров';
        nodes.pagePrev.disabled = !total || state.page <= 1;
        nodes.pageNext.disabled = !total || state.page >= totalPages;
        nodes.pageNumbers.innerHTML = total
            ? paginationItems(totalPages)
                  .map(function (item) {
                      if (typeof item !== 'number')
                          return window.CheckStockUI.render('economics/shared/dashboard/render-pagination');
                      return window.CheckStockUI.render('economics/shared/dashboard/render-pagination-2', {
                          content: item === state.page ? ' is-current' : '',
                          item: item,
                          content_2: item === state.page ? ' aria-current="page"' : '',
                          item_2: item,
                      });
                  })
                  .join('')
            : '';
    }
    function showOzonResult(product, report) {
        if (!product) {
            if (state.selected) closeDetail();
            return;
        }
        if (state.selected === product.id) setDetailTab('economics');
        else if (report) prepareDetail(product);
        else return openDetail(product);
        if (report) refreshPublishedDetail(product, report);
    }
    function selectOzonReplacement(report) {
        showOzonResult(filteredProducts()[0], report);
    }
    function renderPage(selectFirstOzonResult, report) {
        if (state.productsLoading || failedOzonLoad) {
            renderTotals([]);
            nodes.rows.innerHTML = '';
            nodes.empty.hidden = true;
            renderPagination(0);
            return;
        }
        var filtered = filteredProducts();
        if (selectFirstOzonResult && config.ozonPreview) showOzonResult(filtered[0], report);
        renderTotals(filtered);
        state.page = Math.min(
            Math.max(1, state.page),
            Math.max(1, Math.ceil(filtered.length / state.pageSize)),
        );
        var offset = (state.page - 1) * state.pageSize;
        nodes.rows.innerHTML = filtered
            .slice(offset, offset + state.pageSize)
            .map(renderProduct)
            .join('');
        Array.prototype.forEach.call(
            nodes.rows.querySelectorAll('.ue1c-product-thumb img'),
            function (image) {
                image.addEventListener(
                    'error',
                    function () {
                        image.hidden = true;
                    },
                    { once: true },
                );
            },
        );
        nodes.empty.hidden = filtered.length > 0 || !nodes.productsError.hidden;
        renderPagination(filtered.length);
        nodes.tableWrap.scrollTop = 0;
    }
    function replaceProducts(items, preserveDetails) {
        var previousProducts = productsById;
        products = (Array.isArray(items) ? items : []).map(function (product) {
            if (config.ozonPreview) return window.OzonEconomicsUI?.product(product) ?? product;
            var previous = preserveDetails ? previousProducts[product.id] : null;
            if (!previous || !previous._detailLoaded || previous.stock_paused !== product.stock_paused) return product;
            var mergedPrice = Object.assign({}, previous.price || {}, product.price || {});
            Object.assign(previous, product);
            previous.price = mergedPrice;
            return previous;
        });
        productsById = {};
        products.forEach(function (product) {
            product._detailLoaded =
                product._detailLoaded || Boolean(product.details && Array.isArray(product.history));
            productsById[product.id] = product;
        });
    }
    function supportsStateFilter(filter) {
        return !placeholderMode || filter === 'all' ||
            (filter === 'new' && config.yandexMetrics === true) ||
            (filter === 'negative' && (config.yandexEconomics === true || config.ozonPreview === true));
    }
    function setProductsLoading(loading) {
        state.productsLoading = loading;
        nodes.productsLoading.hidden = !loading;
        nodes.search.disabled = loading;
        nodes.store.disabled = loading;
        nodes.periodDays.disabled = loading || (placeholderMode && !config.periodSelection);
        period.disable(nodes.periodDays.disabled);
        nodes.periodApply.disabled = loading || (placeholderMode && !config.periodSelection);
        nodes.pageSize.disabled = loading;
        if (config.ozonPreview) nodes.ozonProductFilter.disabled = loading;
        Array.prototype.forEach.call(root.querySelectorAll('[data-state-filter]'), function (button) {
            button.disabled = loading || !supportsStateFilter(button.dataset.stateFilter);
        });
    }
    function ozonStockView(status) {
        return ['in_stock', 'all', 'out_of_stock'].includes(status) ? status : 'working';
    }
    function setOzonStatus(status) {
        state.status = status;
        nodes.ozonProductFilter.value = status;
        nodes.ozonProductFilter.title = nodes.ozonProductFilter.selectedOptions[0].textContent;
    }
    function productsRequestUrl(parameters) {
        if (!lastProductsLoadedAt && !parameters && config.initialProductsUrl) {
            if (!config.ozonPreview) return config.initialProductsUrl;
            var initial = new URL(config.initialProductsUrl, window.location.origin);
            initial.searchParams.set('stock', ozonStockView(state.status));
            return initial.pathname + initial.search;
        }
        var separator = productsEndpoint.indexOf('?') === -1 ? '?' : '&';
        var query = new URLSearchParams(parameters || {});
        if (config.ozonPreview) query.set('stock', query.has('article') ? 'all' : ozonStockView(state.status));
        if (state.periodMode === 'custom') {
            query.set('date_from', state.periodFrom);
            query.set('date_to', state.periodTo);
        } else {
            query.set('period_days', String(state.periodDays));
        }
        return productsEndpoint + separator + query.toString();
    }
    function trackReportPublication(response, tableUrl) {
        var version = response.headers.get('X-Ozon-Report-Version');
        var publishedAt = response.headers.get('X-Ozon-Report-Published-At');
        var query = new URL(tableUrl, window.location.origin).searchParams;
        query.delete('data');
        query.set('view', 'full');
        var url = '/api/unit-economics-1c/ozon/table-version?' + query;
        if (displayedReport?.url !== url) {
            if (stopReportUpdates) stopReportUpdates();
            stopReportUpdates = window.OzonReportUpdates.watch(url, () => displayedReport, ready =>
                loadProducts({ silent: true, preserveFilters: true, publication: ready }));
        }
        displayedReport = { version: version, published_at: publishedAt, url: url };
    }
    async function loadProducts(options) {
        options = options || {};
        var silent = options.silent === true;
        var loaded = false;
        if (silent && (state.productsRefreshing || failedOzonLoad)) return false;
        if (productsController) productsController.abort();
        productsController = new AbortController();
        var requestId = ++productsRequestId;
        var requestedMode = state.periodMode;
        state.productsRefreshing = true;
        if (!silent) {
            failedOzonLoad = null;
            if (config.ozonPreview) cancelDetailRequest();
            setProductsLoading(true);
            nodes.productsError.hidden = true;
            renderPage();
        }
        var commentsLoad = comments.load(productsController.signal).then(function (migrationFailed) {
            if (migrationFailed && !silent && requestId === productsRequestId)
                showToast('Не удалось перенести прежние комментарии из браузера', 'error');
        }).catch(function (error) {
            if (error.name !== 'AbortError' && !silent && requestId === productsRequestId)
                showToast('Не удалось загрузить общие комментарии', 'error');
        });
        try {
            var tableUrl = productsRequestUrl();
            var response = await window.fetch(tableUrl, {
                headers: { Accept: 'application/json', 'X-Requested-With': 'fetch',
                    ...(options.publication && { 'X-Ozon-Report-Version': options.publication.version }) },
                cache: 'no-store',
                signal: productsController.signal,
            });
            var result = await response.json();
            await commentsLoad;
            if (requestId !== productsRequestId) return false;
            if (!response.ok || !result.ok)
                throw new Error(result.error || 'Не удалось загрузить данные ' + marketplaceLabel);
            var selectedProduct = productsById[state.selected];
            if (options.publication) {
                var next = { version: response.headers.get('X-Ozon-Report-Version'),
                    published_at: response.headers.get('X-Ozon-Report-Published-At') };
                if (!next.version || !window.OzonReportUpdates.newer(next, displayedReport) ||
                    window.OzonReportUpdates.newer(options.publication, next)) return false;
            }
            var scrollTop = nodes.tableWrap.scrollTop;
            var scrollLeft = nodes.tableWrap.scrollLeft;
            replaceProducts(result.products, silent);
            state.periodDays = Math.max(1, Number(result.period_days) || state.periodDays);
            state.periodFrom = String(result.period_from || state.periodFrom);
            state.periodTo = String(result.period_to || state.periodTo);
            state.lastCompleteDay = String(result.last_complete_day || state.lastCompleteDay);
            state.periodMode = result.period_mode || requestedMode;
            if (silent && editingPeriod) {
                nodes.periodFrom.max = nodes.periodTo.max = state.lastCompleteDay;
            } else {
                syncPeriodControls();
            }
            renderTableHeader();
            if (window.CheckStockTableFilter && typeof window.CheckStockTableFilter.refresh === 'function') {
                window.CheckStockTableFilter.refresh(nodes.table, { applyFilters: !silent && !options.preserveFilters });
            }
            if (!silent) {
                state.page = 1;
                if (!options.preserveFilters) state.tableFilters = {};
            }
            lastProductsLoadedAt = Date.now();
            config.initialProductsUrl = null;
            nodes.productsError.hidden = true;
            var comment = silent && config.ozonPreview && document.activeElement?.closest('[data-comment-id]');
            var cursor = comment && [comment.selectionStart, comment.selectionEnd];
            restoringComment = Boolean(comment);
            try {
                renderPage();
                if (comment) {
                    var restored = nodes.rows.querySelector('[data-comment-id="' + CSS.escape(comment.dataset.commentId) + '"]');
                    restored?.focus({ preventScroll: true });
                    restored?.setSelectionRange(...cursor);
                }
            } finally { restoringComment = false; }
            if (silent) {
                nodes.tableWrap.scrollTop = scrollTop;
                nodes.tableWrap.scrollLeft = scrollLeft;
            }
            if (config.ozonPreview) {
                trackReportPublication(response, tableUrl);
            } else if (options.refreshDetail) {
                await refreshSelectedDetail();
            }
            loaded = true;
            return true;
        } catch (error) {
            if (requestId !== productsRequestId || error.name === 'AbortError') return false;
            if (!silent) {
                replaceProducts([]);
                if (config.ozonPreview) {
                    failedOzonLoad = { preserveFilters: options.preserveFilters };
                    if (stopReportUpdates) stopReportUpdates();
                    displayedReport = null;
                    restoreInterruptedOzonDetail();
                }
                nodes.productsErrorText.textContent = error.message || 'Повторите попытку чуть позже.';
                nodes.productsError.hidden = false;
            }
            return false;
        } finally {
            if (requestId === productsRequestId) {
                productsController = null;
                state.productsRefreshing = false;
                if (!silent) {
                    setProductsLoading(false);
                    renderPage(loaded && options.selectFirst !== false, displayedReport);
                }
                if (loaded) {
                    if (silent && config.ozonPreview && state.selected != null) {
                        var selected = options.publication ? selectedProduct : productsById[state.selected];
                        if (selected) refreshPublishedDetail(selected, displayedReport);
                        else selectOzonReplacement(displayedReport);
                    }
                    openTargetCalculator();
                }
            }
        }
    }
    function resetPageAndRender(selectFirstOzonResult) {
        state.page = 1;
        renderPage(selectFirstOzonResult);
    }
    function showToast(message, kind) {
        window.clearTimeout(toastTimer);
        nodes.toast.textContent = message;
        nodes.toast.classList.toggle('is-error', kind === 'error');
        nodes.toast.classList.add('is-visible');
        toastTimer = window.setTimeout(function () {
            nodes.toast.classList.remove('is-visible');
        }, 5000);
    }
    async function copyText(button) {
        var value = button.dataset.copyValue || '';
        var copied = false;
        try {
            await window.CheckStockUI.copyText(value);
            copied = true;
        } catch (error) {
            copied = false;
        }
        button.dataset.copyTooltip = copied ? 'Скопировано' : 'Не удалось скопировать';
        window.setTimeout(function () {
            button.dataset.copyTooltip = button.dataset.copyTooltipDefault || 'Нажмите, чтобы скопировать';
        }, 1300);
    }

    function databaseCalculatorValues(product) {
        var details = product.details || {};
        var saved = product.product_settings || {};
        var retail = finite(product.price && product.price.current, null);
        var client = finite(product.price && product.price.with_spp, retail);
        var wallet = finite(product.price && product.price.with_wallet, null);
        var commissionPercent = finite(details.commission_percent, null);
        var acquiringPercent = finite(details.acquiring, null);
        var teamPercent = finite(details.team_commission_percent, null);
        var storageRate = finite(saved.storage_wb_rub, null);
        var storageDays = finite(details.storage_days, null);
        var vatPercent = finite(details.vat_percent, null);
        var taxSystem = productTaxSystem(product);
        var walletPercent = walletDiscountPercent(product);
        if (walletPercent === null && client !== null && client > 0 && wallet !== null) {
            walletPercent = Math.max(0, ((client - wallet) / client) * 100);
        }
        var activeTaxValue =
            taxSystem === 'osno' ? finite(details.osno_value, null) : finite(details.usn_value, null);
        return {
            retail: retail,
            client: client,
            wallet: wallet,
            spp: retail !== null && retail > 0 && client !== null ? ((retail - client) / retail) * 100 : null,
            walletPercent: walletPercent,
            commission: commissionPercent,
            commissionRub: finite(
                details.commission_value,
                retail === null || commissionPercent === null ? null : (retail * commissionPercent) / 100,
            ),
            drr: finite(product.advertising && product.advertising.drr, null),
            buyoutPercent: finite(
                product.advertising && product.advertising.buyout_percent,
                finite(details.buyout_percent, null),
            ),
            advertisingRub: finite(product.advertising && product.advertising.spend_per_order, 0),
            logistics: finite(details.delivery_with_returns, finite(details.logistics, null)),
            storage: storageRate,
            storageTotal: finite(
                details.storage_sum,
                storageRate === null || storageDays === null ? null : storageRate * storageDays,
            ),
            acquiringPercent: acquiringPercent,
            acquiringRub:
                retail === null || acquiringPercent === null ? null : (retail * acquiringPercent) / 100,
            purchase: finite(details.purchase_cost, null),
            team: teamPercent,
            teamRub: retail === null || teamPercent === null ? null : (retail * teamPercent) / 100,
            fulfillment: finite(details.fulfillment_cost, null),
            vat: vatPercent,
            vatRub: finite(
                details.vat_value,
                client === null || vatPercent === null ? null : (client * vatPercent) / (100 + vatPercent),
            ),
            usn: finite(details.usn_percent, null),
            osno: finite(details.osno_percent, null),
            secondaryTaxRub: activeTaxValue,
        };
    }
    function sppPriceFactor(product) {
        var withoutSpp = finite(product.price && product.price.current, null);
        var withSpp = finite(product.price && product.price.with_spp, withoutSpp);
        return withoutSpp !== null && withoutSpp > 0 && withSpp !== null
            ? Math.max(0, withSpp) / withoutSpp
            : 1;
    }
    function walletPriceFactor(product) {
        var withSpp = finite(product.price && product.price.with_spp, null);
        var withWallet = finite(product.price && product.price.with_wallet, null);
        return withSpp !== null && withSpp > 0 && withWallet !== null && withWallet > 0
            ? withWallet / withSpp
            : null;
    }
    function walletDiscountPercent(product) {
        var withSpp = finite(product.price && product.price.with_spp, null);
        var withWallet = finite(product.price && product.price.with_wallet, null);
        if (withSpp === null || withSpp <= 0 || withWallet === null || withWallet <= 0) return null;
        for (var percent = 0; percent < 100; percent += 1) {
            if (withSpp - Math.ceil((withSpp * percent) / 100) === Math.round(withWallet)) return percent;
        }
        return null;
    }
    function walletPriceFromClient(product, client) {
        var percent = walletDiscountPercent(product);
        var factor = walletPriceFactor(product);
        if (percent !== null) return Math.round(client) - Math.ceil((Math.round(client) * percent) / 100);
        return factor === null ? null : roundedRubles(client * factor);
    }
    function clientPriceFromWallet(product, wallet) {
        var percent = walletDiscountPercent(product);
        var factor = walletPriceFactor(product);
        if (percent === null) {
            return factor === null ? null : roundedRubles(wallet / Math.max(factor, 0.0001));
        }
        var estimate = Math.round(wallet / Math.max(1 - percent / 100, 0.0001));
        var matches = [];
        for (var candidate = Math.max(1, estimate - 8); candidate <= estimate + 8; candidate += 1) {
            if (candidate - Math.ceil((candidate * percent) / 100) === Math.round(wallet))
                matches.push(candidate);
        }
        return matches.length
            ? matches.reduce(function (best, candidate) {
                  return Math.abs(candidate - estimate) < Math.abs(best - estimate) ? candidate : best;
              }, matches[0])
            : estimate;
    }
    function roundedRubles(value) {
        return Math.round(Math.max(0, value));
    }
    function precisePrice(value) {
        return Math.round(Math.max(0, value) * 100) / 100;
    }
    function syncLinkedPriceInputs(product, source) {
        var retail = finite(nodes.priceInput.value, null);
        var client = finite(nodes.sppPriceInput.value, null);
        var wallet = finite(nodes.walletPriceInput.value, null);
        var sppFactor = Math.max(sppPriceFactor(product), 0.0001);
        var walletFactor = walletPriceFactor(product);
        if (source === 'retail' && retail !== null) {
            client = roundedRubles(retail * sppFactor);
            wallet = walletPriceFromClient(product, client);
        } else if (source === 'client' && client !== null) {
            retail = precisePrice(client / sppFactor);
            wallet = walletPriceFromClient(product, client);
        } else if (source === 'wallet' && wallet !== null && walletFactor !== null) {
            client = clientPriceFromWallet(product, wallet);
            retail = precisePrice(client / sppFactor);
        }
        if (source !== 'retail') nodes.priceInput.value = retail === null ? '' : String(retail);
        if (source !== 'client') nodes.sppPriceInput.value = client === null ? '' : String(client);
        if (source !== 'wallet') nodes.walletPriceInput.value = wallet === null ? '' : String(wallet);
    }
    async function ensureSubjectCommissions() {
        if (placeholderMode) return [];
        if (subjectCommissions.length) return subjectCommissions;
        if (!commissionsPromise) {
            commissionsPromise = window
                .fetch(commissionsEndpoint, {
                    headers: { Accept: 'application/json', 'X-Requested-With': 'fetch' },
                })
                .then(function (response) {
                    return response.json().then(function (result) {
                        if (!response.ok || !result.ok) {
                            throw new Error(result.error || 'Не удалось загрузить комиссии WB');
                        }
                        subjectCommissions = Array.isArray(result.items) ? result.items : [];
                        return subjectCommissions;
                    });
                })
                .catch(function () {
                    commissionsPromise = null;
                    return [];
                });
        }
        return commissionsPromise;
    }
    function fillCalculator(product) {
        var values = databaseCalculatorValues(product);
        Array.prototype.forEach.call(nodes.calculatorInputs, function (input) {
            var value = values[input.dataset.calculatorInput];
            input.value = value === null ? '' : String(Math.round(Number(value) * 100) / 100);
        });
        var currentSubject = String((product.details && product.details.subject) || '');
        var options = subjectCommissions.slice();
        if (
            currentSubject &&
            !options.some(function (item) {
                return item.category === currentSubject;
            })
        ) {
            options.unshift({
                category: currentSubject,
                commission_percent: finite(product.details && product.details.subject_commission_percent, 0),
            });
        }
        nodes.subjectOptions.innerHTML = options
            .map(function (item) {
                return window.CheckStockUI.render('economics/shared/dashboard/fill-calculator', {
                    category: item.category,
                });
            })
            .join('');
        nodes.subjectSelect.value = currentSubject;
    }
    function rememberCalculatorDraft() {
        if (!state.selected) return;
        var values = {};
        Array.prototype.forEach.call(nodes.calculatorInputs, function (input) {
            values[input.dataset.calculatorInput] = input.value;
        });
        calculatorDraft = {
            productId: state.selected,
            values: values,
            subject: nodes.subjectSelect.value,
            editedPriceKind: editedPriceKind,
        };
    }
    function restoreCalculatorDraft(product) {
        if (!calculatorDraft || calculatorDraft.productId !== product.id) return false;
        Array.prototype.forEach.call(nodes.calculatorInputs, function (input) {
            var key = input.dataset.calculatorInput;
            if (Object.prototype.hasOwnProperty.call(calculatorDraft.values, key)) {
                input.value = calculatorDraft.values[key];
            }
        });
        nodes.subjectSelect.value = calculatorDraft.subject;
        editedPriceKind = calculatorDraft.editedPriceKind;
        return true;
    }
    function productTaxSystem(product) {
        return product.store_slug === 'gogol' && product.details && product.details.tax_system === 'osno'
            ? 'osno'
            : 'usn';
    }
    function syncTaxCalculatorLabel(product) {
        nodes.secondaryTaxLabel.textContent =
            productTaxSystem(product) === 'osno' ? 'Налог ОСНО, руб' : 'Налог УСН, руб';
    }
    function calculatorValues() {
        var values = {};
        Array.prototype.forEach.call(nodes.calculatorInputs, function (input) {
            values[input.dataset.calculatorInput] = finite(input.value, null);
        });
        return values;
    }
    function calculatorInput(key) {
        return root.querySelector('[data-calculator-input="' + key + '"]');
    }
    function setCalculatorValue(key, value) {
        var input = calculatorInput(key);
        if (!input) return;
        input.value =
            value === null || value === undefined || !Number.isFinite(Number(value))
                ? ''
                : String(Math.round(Number(value) * 100) / 100);
    }
    var calculatedAdvertisingRub = window.CheckStockWbCalculator.calculatedAdvertisingRub;
    var calculatedDrrPercent = window.CheckStockWbCalculator.calculatedDrrPercent;
    function syncCalculatorLogisticsForBuyout(product, buyoutPercent) {
        if (buyoutPercent === null) return;
        var details = product.details || {};
        var delivery = finite(details.delivery_wb_rub, 0);
        var returnCost = finite(details.return_cost_rub, 0);
        var acceptance = finite(details.paid_acceptance_cost, 0);
        var buyoutRatio = Math.min(Math.max(buyoutPercent, 0), 100) / 100;
        setCalculatorValue(
            'logistics',
            delivery * buyoutRatio + (returnCost + delivery * 2) * (1 - buyoutRatio) + acceptance,
        );
    }
    function readTargetCalculatorLink() {
        var query = new URLSearchParams(window.location.search);
        if (query.get('calculator') !== 'target-price' || !query.get('store') || !query.get('article'))
            return null;
        function number(key, allowZero, maximum) {
            var value = finite(query.get(key), null);
            return value !== null && (allowZero ? value >= 0 : value > 0) && value <= maximum ? value : null;
        }
        return {
            store: query.get('store'),
            article: query.get('article'),
            retail: number('target_retail_price', false, 1e12),
            client: number('target_spp_price', false, 1e12),
            wallet: number('target_price', false, 1e12),
            drr: number('target_drr', true, 100),
            advertisingBase: number('advertising_base', false, 1e12),
        };
    }
    function openTargetCalculator() {
        if (!pendingTargetCalculator) return;
        var preset = pendingTargetCalculator;
        pendingTargetCalculator = null;
        var product = products.find(function (item) {
            return item.store_slug === preset.store && String(item.article) === preset.article;
        });
        if (!product) {
            showToast('Товар из отчёта не найден среди доступных товаров WB', 'error');
            return;
        }
        locateProductInTable(product, preset);
    }
    function clearTargetCalculator() {
        targetCalculatorContext = null;
        nodes.calculatorSource.hidden = true;
    }
    function applyTargetCalculator(product, preset) {
        // A local simulation only: never call the WB price-saving workflow here.
        targetCalculatorContext = { productId: product.id, advertisingBase: preset.advertisingBase };
        if (preset.retail !== null) {
            setCalculatorValue('retail', preset.retail);
            setCalculatorValue('client', preset.client);
            setCalculatorValue('wallet', preset.wallet);
            syncCompactCalculatorInputs(product);
        }
        if (preset.drr !== null) {
            setCalculatorValue('drr', preset.drr);
            syncDetailedCalculatorInputs(product, 'drr');
        }
        nodes.calculatorSource.textContent =
            (preset.retail === null
                ? 'Целевая цена не рассчитана — оставлена текущая цена. '
                : 'Цены подставлены из отчёта «Целевая цена». ') +
            (preset.drr === null ? 'ДРР оставлен текущим. ' : 'ДРР подставлен из отчёта. ') +
            'Изменения не отправлены в WB.';
        nodes.calculatorSource.hidden = false;
        updateSaveState(product);
        renderPriceCalculation(product);
        rememberCalculatorDraft();
    }
    function walletPriceWithPercent(clientPrice, percent) {
        if (clientPrice === null || percent === null) return null;
        var roundedClient = Math.round(Math.max(0, clientPrice));
        return roundedClient - Math.ceil((roundedClient * Math.max(0, percent)) / 100);
    }
    function clientPriceWithWalletPercent(walletPrice, percent) {
        if (walletPrice === null || percent === null) return null;
        var estimate = Math.round(walletPrice / Math.max(0.0001, 1 - percent / 100));
        var matches = [];
        for (var candidate = Math.max(1, estimate - 10); candidate <= estimate + 10; candidate += 1) {
            if (walletPriceWithPercent(candidate, percent) === Math.round(walletPrice))
                matches.push(candidate);
        }
        return matches.length
            ? matches.reduce(function (best, candidate) {
                  return Math.abs(candidate - estimate) < Math.abs(best - estimate) ? candidate : best;
              }, matches[0])
            : estimate;
    }
    function syncPriceDependentAmounts(product) {
        var values = calculatorValues();
        var retail = finite(values.retail, null);
        var client = finite(values.client, null);
        var commissionPercent = finite(values.commission, null);
        var acquiringPercent = finite(values.acquiringPercent, null);
        var teamPercent = finite(values.team, null);
        setCalculatorValue(
            'commissionRub',
            retail === null || commissionPercent === null ? null : (retail * commissionPercent) / 100,
        );
        setCalculatorValue(
            'acquiringRub',
            retail === null || acquiringPercent === null ? null : (retail * acquiringPercent) / 100,
        );
        setCalculatorValue(
            'teamRub',
            retail === null || teamPercent === null ? null : (retail * teamPercent) / 100,
        );

        var vatPercent = finite(values.vat, null);
        var vat = client === null || vatPercent === null ? null : (client * vatPercent) / (100 + vatPercent);
        setCalculatorValue('vatRub', vat);
        var taxSystem = productTaxSystem(product);
        var activeTaxPercent = finite(taxSystem === 'osno' ? values.osno : values.usn, null);
        var secondaryTax =
            client === null || vat === null || activeTaxPercent === null
                ? null
                : taxSystem === 'osno'
                  ? (client * activeTaxPercent) / 100
                  : ((client - vat) * activeTaxPercent) / 100;
        setCalculatorValue('secondaryTaxRub', secondaryTax);
    }
    function syncDetailedPriceInputs(product, source) {
        var values = calculatorValues();
        var retail = finite(values.retail, null);
        var client = finite(values.client, null);
        var wallet = finite(values.wallet, null);
        var spp = finite(values.spp, null);
        var walletPercent = finite(values.walletPercent, null);
        if ((source === 'retail' || source === 'spp') && retail !== null && spp !== null) {
            client = roundedRubles(retail * Math.max(0, 1 - spp / 100));
            wallet = walletPriceWithPercent(client, walletPercent);
            setCalculatorValue('client', client);
            setCalculatorValue('wallet', wallet);
        } else if (source === 'client' && client !== null && spp !== null) {
            retail = precisePrice(client / Math.max(0.0001, 1 - spp / 100));
            wallet = walletPriceWithPercent(client, walletPercent);
            setCalculatorValue('retail', retail);
            setCalculatorValue('wallet', wallet);
        } else if (source === 'walletPercent' && client !== null && walletPercent !== null) {
            setCalculatorValue('wallet', walletPriceWithPercent(client, walletPercent));
        } else if (source === 'wallet' && wallet !== null && walletPercent !== null && spp !== null) {
            client = clientPriceWithWalletPercent(wallet, walletPercent);
            retail = precisePrice(client / Math.max(0.0001, 1 - spp / 100));
            setCalculatorValue('client', client);
            setCalculatorValue('retail', retail);
        }
        if (source === 'retail' || source === 'spp' || source === 'client' || source === 'wallet') {
            syncPriceDependentAmounts(product);
        }
    }
    function syncDetailedCalculatorInputs(product, source) {
        if (['retail', 'spp', 'client', 'walletPercent', 'wallet'].indexOf(source) !== -1) {
            syncDetailedPriceInputs(product, source);
        }
        if (source === 'vat' || source === 'usn' || source === 'osno') {
            syncPriceDependentAmounts(product);
        }
        if (source === 'storage') {
            var storageRate = finite(calculatorValues().storage, null);
            var storageDays = finite(product.details && product.details.storage_days, null);
            setCalculatorValue('storageTotal', storageRate === null || storageDays === null
                ? null : storageRate * storageDays);
        }
        var values = calculatorValues();
        var retail = finite(values.retail, null);
        function syncPair(percentKey, rubKey, changedKey, base) {
            var percent = finite(values[percentKey], null);
            var rubles = finite(values[rubKey], null);
            if (changedKey === percentKey) {
                setCalculatorValue(rubKey, base === null || percent === null ? null : (base * percent) / 100);
            } else if (changedKey === rubKey) {
                setCalculatorValue(
                    percentKey,
                    base === null || base <= 0 || rubles === null ? null : (rubles / base) * 100,
                );
            }
        }
        syncPair('commission', 'commissionRub', source, retail);
        syncPair('acquiringPercent', 'acquiringRub', source, retail);
        syncPair('team', 'teamRub', source, retail);

        var advertisingRub = finite(values.advertisingRub, null);
        var drr = finite(values.drr, null);
        var buyoutPercent = finite(values.buyoutPercent, null);
        if (source === 'buyoutPercent') syncCalculatorLogisticsForBuyout(product, buyoutPercent);
        if (
            ['drr', 'buyoutPercent', 'retail', 'spp', 'client', 'walletPercent', 'wallet'].indexOf(source) !==
            -1
        ) {
            setCalculatorValue('advertisingRub', calculatedAdvertisingRub(retail, drr, buyoutPercent));
        } else if (source === 'advertisingRub') {
            setCalculatorValue('drr', calculatedDrrPercent(retail, advertisingRub, buyoutPercent));
        }
    }
    function syncCompactCalculatorInputs(product) {
        var values = calculatorValues();
        var retail = finite(values.retail, null);
        var client = finite(values.client, null);
        setCalculatorValue(
            'spp',
            retail !== null && retail > 0 && client !== null ? ((retail - client) / retail) * 100 : null,
        );
        syncPriceDependentAmounts(product);
    }
    function calculatePrice(product, simulation) {
        var details = product.details || {};
        var values = simulation || databaseCalculatorValues(product);
        var currentValue = finite(values.retail, null);
        var current = currentValue === null ? null : Math.max(0, currentValue);
        var clientValue = finite(values.client, current);
        var clientPrice = clientValue === null ? null : Math.max(0, clientValue);
        var walletValue = finite(values.wallet, clientPrice);
        var walletPrice = walletValue === null ? null : Math.max(0, walletValue);
        var commissionPercent = finite(values.commission, null);
        var teamCommissionPercent = finite(values.team, null);
        var vatPercent = finite(values.vat, null);
        var usnPercent = finite(values.usn, null);
        var osnoPercent = finite(values.osno, null);
        var taxSystem = productTaxSystem(product);
        var acquiringPercent = finite(values.acquiringPercent, finite(details.acquiring, null));
        var advertisingRub = finite(values.advertisingRub, null);
        var acquiring = finite(
            values.acquiringRub,
            current === null || acquiringPercent === null ? null : (current * acquiringPercent) / 100,
        );
        var commission = finite(
            values.commissionRub,
            current === null || commissionPercent === null ? null : (current * commissionPercent) / 100,
        );
        var advertising = advertisingRub;
        var teamCommission = finite(
            values.teamRub,
            current === null || teamCommissionPercent === null
                ? null
                : (current * teamCommissionPercent) / 100,
        );
        var calculatedVat =
            clientPrice === null || vatPercent === null
                ? null
                : (clientPrice * vatPercent) / (100 + vatPercent);
        var vat = finite(values.vatRub, calculatedVat);
        var activeTaxPercent = taxSystem === 'osno' ? osnoPercent : usnPercent;
        var calculatedSecondaryTax =
            clientPrice === null || vat === null || activeTaxPercent === null
                ? null
                : taxSystem === 'osno'
                  ? (clientPrice * activeTaxPercent) / 100
                  : ((clientPrice - vat) * activeTaxPercent) / 100;
        var secondaryTax = finite(values.secondaryTaxRub, calculatedSecondaryTax);
        var tax = vat === null || secondaryTax === null ? null : vat + secondaryTax;
        var purchase = finite(values.purchase, finite(details.purchase_cost, null));
        var fulfillment = finite(values.fulfillment, null);
        var logistics = finite(values.logistics, null);
        var storageRate = finite(values.storage, null);
        var turnoverDays = finite(details.storage_days, null);
        var storage = finite(
            values.storageTotal,
            storageRate === null || turnoverDays === null ? null : storageRate * turnoverDays,
        );
        var revenueComplete = [current, acquiring, logistics, storage, commission, advertising].every(
            function (value) {
                return value !== null;
            },
        );
        var netRevenue = revenueComplete
            ? current - acquiring - logistics - storage - commission - advertising
            : null;
        var profitComplete = [netRevenue, purchase, fulfillment, teamCommission, tax].every(function (value) {
            return value !== null;
        });
        var margin = profitComplete ? netRevenue - purchase - fulfillment - teamCommission - tax : null;
        return {
            current: current,
            sppPrice: clientPrice,
            walletPrice: walletPrice,
            netRevenue: netRevenue,
            purchase: purchase,
            fulfillment: fulfillment,
            acquiring: acquiring,
            commission: commission,
            teamCommission: teamCommission,
            logistics: logistics,
            storage: storage,
            vat: vat,
            secondaryTax: secondaryTax,
            secondaryTaxLabel: taxSystem === 'osno' ? 'ОСНО' : 'УСН',
            tax: tax,
            advertising: advertising,
            margin: margin,
            roi: margin !== null && purchase !== null && purchase > 0 ? (margin / purchase) * 100 : null,
        };
    }
    function metric(label, value, className) {
        return window.CheckStockUI.render('economics/shared/dashboard/metric', {
            label: label,
            content: className || '',
            value: value,
        });
    }
    function verifyPriceCalculation(product, values, signature) {
        if (calculatorVerifyPending && calculatorVerifyPending.productId === product.id &&
            calculatorVerifyPending.signature === signature) return;
        window.clearTimeout(calculatorVerifyTimer);
        if (calculatorVerifyController) calculatorVerifyController.abort();
        var sequence = ++calculatorVerifySequence;
        calculatorVerifyPending = { productId: product.id, signature: signature };
        calculatorVerifyTimer = window.setTimeout(async function () {
            var controller = new AbortController();
            calculatorVerifyController = controller;
            try {
                var details = product.details || {};
                var response = await window.fetch('/api/unit-economics-1c/calculator/verify', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
                    body: JSON.stringify({
                        store_slug: product.store_slug,
                        values: values,
                        tax_system: productTaxSystem(product),
                        turnover_days: finite(details.storage_days, null),
                        acquiring_percent: finite(details.acquiring, null),
                        purchase_cost: finite(details.purchase_cost, null),
                    }),
                    signal: controller.signal,
                });
                var result = await response.json();
                if (!response.ok || !result.ok) throw new Error(result.error || 'Расчёт не подтверждён');
                if (sequence !== calculatorVerifySequence || state.selected !== product.id) return;
                calculatorVerified = {
                    productId: product.id, signature: signature, margin: result.margin, roi: result.roi,
                };
                renderPriceCalculation(product, false);
            } catch (error) {
                if (error.name !== 'AbortError' && sequence === calculatorVerifySequence) {
                    nodes.priceMetrics.title = 'Предварительный расчёт. Серверный расчёт недоступен: ' + error.message;
                    var status = nodes.priceMetrics.querySelector('div:first-child span');
                    if (status) status.textContent = 'Чистая прибыль · сервер недоступен';
                }
            } finally {
                if (calculatorVerifyController === controller) calculatorVerifyController = null;
                if (sequence === calculatorVerifySequence) calculatorVerifyPending = null;
            }
        }, 350);
    }
    function renderPriceCalculation(product, verify) {
        var values = calculatorValues();
        var metrics = calculatePrice(product, values);
        var details = product.details || {};
        var signature = JSON.stringify([
            values, productTaxSystem(product), details.storage_days, details.acquiring, details.purchase_cost,
        ]);
        var confirmed = calculatorVerified && calculatorVerified.productId === product.id &&
            calculatorVerified.signature === signature;
        if (confirmed) {
            metrics.margin = calculatorVerified.margin;
            metrics.roi = calculatorVerified.roi;
        } else if (metrics.margin === null && calculatorVerifyPending) {
            window.clearTimeout(calculatorVerifyTimer);
            calculatorVerifySequence += 1;
            if (calculatorVerifyController) calculatorVerifyController.abort();
            calculatorVerifyController = null;
            calculatorVerifyPending = null;
        }
        nodes.secondaryTaxLabel.textContent = 'Налог ' + metrics.secondaryTaxLabel + ', руб';
        var marginClass = metrics.margin === null ? '' : metrics.margin < 0 ? 'is-negative' : 'is-positive';
        nodes.priceMetrics.innerHTML =
            metric(confirmed ? 'Чистая прибыль' : 'Чистая прибыль · предварительно',
                nullable(metrics.margin, preciseMoney), marginClass) +
            metric(
                confirmed ? 'ROI' : 'ROI · предварительно',
                nullable(metrics.roi, decimal, '%'),
                metrics.roi === null ? '' : metrics.roi < 0 ? 'is-negative' : 'is-positive',
            ) +
            metric(
                'Целевая цена',
                nullable(targetPriceForProduct(product), preciseMoney),
                'ue1c-target-price-value',
            );
        nodes.priceMetrics.title = confirmed
            ? 'Итог рассчитан на сервере с Decimal.'
            : 'Предварительный расчёт в браузере. Уточняем итог на сервере.';
        var quote = targetPriceQuote && targetPriceQuote.productId === product.id ? targetPriceQuote : null;
        nodes.priceMetrics.querySelector('.ue1c-target-price-value').title = quote
            ? quote.message
            : 'Из отчёта «Целевая цена» за последние 7 полных дней';
        var target = targetPriceForProduct(product);
        var wallet = finite(values.wallet, null);
        var priceDifference =
            target !== null && wallet !== null && wallet >= 0
                ? Math.round(target * 100) - Math.round(wallet * 100)
                : 0;
        nodes.walletPriceInput.classList.toggle('is-target-price-higher', priceDifference > 200);
        nodes.walletPriceInput.classList.toggle('is-target-price-lower', priceDifference < -200);
        if (verify !== false && !confirmed && metrics.margin !== null) {
            verifyPriceCalculation(product, values, signature);
        }
    }
    function targetPriceForProduct(product) {
        return targetPriceQuote && targetPriceQuote.productId === product.id ? targetPriceQuote.price : null;
    }
    async function loadTargetReportPrice(product) {
        if (placeholderMode) return;
        if (targetPriceController) targetPriceController.abort();
        var controller = new AbortController();
        targetPriceController = controller;
        var quote = { productId: product.id, price: null, message: 'Загружаем целевую цену…' };
        targetPriceQuote = quote;
        renderPriceCalculation(product);
        try {
            var query = new URLSearchParams({ store: product.store_slug, article: product.article });
            var response = await window.fetch('/api/unit-economics-1c/reports/target-price?' + query, {
                headers: { Accept: 'application/json', 'X-Requested-With': 'fetch' },
                signal: controller.signal,
            });
            var result = await response.json();
            if (!response.ok || !result.ok || !Array.isArray(result.rows)) {
                throw new Error('Не удалось загрузить целевую цену');
            }
            var row = result.rows.find(function (item) {
                return (
                    item.store_slug === product.store_slug && String(item.article) === String(product.article)
                );
            });
            var price = row ? finite(row.target_price, null) : null;
            quote.price = price !== null && price >= 0 ? price : null;
            quote.message = 'Из отчёта «Целевая цена» за последние 7 полных дней';
            if (quote.price === null) {
                quote.message =
                    row && Array.isArray(row.target_warnings) && row.target_warnings.length
                        ? row.target_warnings.join('\n')
                        : 'Целевая цена пока не рассчитана';
            }
        } catch (error) {
            if (controller.signal.aborted) return;
            quote.message = 'Не удалось загрузить целевую цену';
        }
        if (
            targetPriceQuote === quote &&
            state.selected === product.id &&
            nodes.detail.classList.contains('is-open')
        ) {
            renderPriceCalculation(product);
        }
    }
    function parameter(label, value) {
        return window.CheckStockUI.render('economics/shared/dashboard/parameter', {
            label: label,
            value: value,
            value_2: value,
        });
    }
    function identifierParameter(label, value) {
        return window.CheckStockUI.render('economics/shared/dashboard/identifier-parameter', {
            label: label,
            content: copyValue('', value, label),
        });
    }
    function nullable(value, formatter, suffix) {
        if (value === null || value === undefined || value === '') return '—';
        var formatted = formatter.format(value);
        if (config.ozonPreview) formatted = formatted.replace(/[\u00a0\u202f](?=\d)/g, ' ');
        return formatted + (suffix || '');
    }
    function editableParameter(label, key, value, suffix, maximum) {
        return window.CheckStockUI.render('economics/shared/dashboard/editable-parameter-2', {
            label: label,
            content: maximum ? ' max="' + maximum + '"' : '',
            key: key,
            content_2: finite(value, 0),
            content_3: canEdit ? '' : ' disabled',
            content_4: suffix
                ? window.CheckStockUI.render('common/ui/field-unit', {
                      suffix: escapeHtml(suffix),
                  })
                : '',
        });
    }
    function renderParameters(product) {
        var item = product.details || {};
        var saved = product.product_settings || {};
        var groups = [
            [
                'Товар',
                [
                    parameter('Предмет', item.subject === null ? '—' : item.subject),
                    identifierParameter('Артикул', product.article),
                    identifierParameter('Баркод', product.barcode),
                    parameter('Магазин', product.store_name),
                    parameter('Закупочная цена', nullable(item.purchase_cost, preciseMoney)),
                    parameter(
                        'Схема комиссии',
                        item.commission_scheme === null ? '—' : item.commission_scheme,
                    ),
                ],
            ],
            [
                'Комиссии и налоги',
                [
                    parameter('Комиссия СУ', nullable(item.subject_commission_percent, decimal, '%')),
                    parameter('Доп. тарифы WB', nullable(item.wb_extra_tariff_percent, decimal, '%')),
                    parameter('Процент WB', nullable(item.commission_percent, decimal, '%')),
                    parameter('Налоговая система', item.tax_system === 'osno' ? 'ОСНО' : 'УСН'),
                    parameter('НДС', nullable(item.vat_percent, decimal, '%')),
                    parameter(
                        item.tax_system === 'osno' ? 'ОСНО' : 'УСН',
                        nullable(
                            item.tax_system === 'osno' ? item.osno_percent : item.usn_percent,
                            decimal,
                            '%',
                        ),
                    ),
                    parameter('Эквайринг', nullable(item.acquiring, decimal, '%')),
                    parameter('Комиссия команды', nullable(item.team_commission_percent, decimal, '%')),
                ],
            ],
            [
                'Продажи и реклама',
                [
                    parameter(
                        product.advertising.buyout_default_applied
                            ? 'Выкуп · значение кабинета'
                            : 'Выкуп WB · период кабинета',
                        nullable(product.advertising.buyout_percent, decimal, '%'),
                    ),
                    parameter('СПП', nullable(calculateSppPercent(product), decimal, '%')),
                    parameter('ДРР с выкупом', nullable(product.advertising.drr, decimal, '%')),
                    parameter('Реклама факт', nullable(item.actual_advertising, preciseMoney)),
                ],
            ],
            [
                'Логистика',
                [
                    parameter('Фулфилмент', nullable(item.fulfillment_cost, preciseMoney)),
                    editableParameter('Доставка WB', 'delivery_wb_rub', saved.delivery_wb_rub, '₽'),
                    editableParameter('За 1 возврат', 'return_cost_rub', saved.return_cost_rub, '₽'),
                    editableParameter('Объём 1 товара', 'volume_l', saved.volume_l, 'л'),
                    parameter('Стоимость платной приёмки', nullable(item.paid_acceptance_cost, preciseMoney)),
                    parameter(
                        'Доставка с учётом возвратов',
                        nullable(item.delivery_with_returns, preciseMoney),
                    ),
                ],
            ],
            [
                'Хранение',
                [
                    editableParameter('Хранение WB', 'storage_wb_rub', saved.storage_wb_rub, '₽/шт.'),
                    parameter('Дней', nullable(item.storage_days, integer)),
                    parameter('Сумма', nullable(item.storage_sum, preciseMoney)),
                ],
            ],
        ];
        nodes.parameters.innerHTML = window.CheckStockUI.render(
            'economics/shared/dashboard/render-parameters-2',
            {
                content: groups
                    .map(function (group) {
                        return window.CheckStockUI.render('economics/shared/dashboard/render-parameters', {
                            content: group[0],
                            content_2: group[1].join(''),
                        });
                    })
                    .join(''),
                content_2: saved.updated_at ? 'Параметры сохранены' : 'Значения по умолчанию',
                content_3: canEdit ? '' : ' disabled',
            },
        );
    }
    function renderGluedProducts(product, relatedItems) {
        var items = relatedItems || (Array.isArray(product.glued_products) ? product.glued_products : []);
        nodes.gluedSection.hidden = !items.length;
        nodes.gluedProducts.innerHTML = items
            .map(function (item) {
                var targetId = (product.marketplace === 'YANDEX MARKET' ? 'yandex:' : product.marketplace === 'OZON' ? 'ozon:' : '') +
                    product.store_slug + ':' + item.article;
                return window.CheckStockUI.render('economics/shared/dashboard/render-glued-products', {
                    targetId: targetId,
                    media: config.ozonPreview ? mediaHtml(item, 'ozon-related-thumb') : '',
                    name: item.name,
                    article: item.article,
                    article_2: item.article,
                    article_3: item.article,
                });
            })
            .join('');
        if (config.ozonPreview) {
            nodes.gluedProducts.querySelectorAll('img').forEach(function (image) {
                image.addEventListener('error', function () { image.remove(); }, { once: true });
            });
        }
    }
    function chartPath(points) {
        return points
            .map(function (point, index) {
                return (index ? 'L' : 'M') + point[0].toFixed(1) + ' ' + point[1].toFixed(1);
            })
            .join(' ');
    }
    function renderChartDailySales(history) {
        if (!nodes.chartDailySales) return;
        if (!history.length) {
            nodes.chartDailySales.innerHTML = '';
            nodes.chartDailySales.hidden = true;
            return;
        }
        nodes.chartDailySales.style.setProperty('--ue1c-chart-days', history.length);
        nodes.chartDailySales.innerHTML = window.CheckStockUI.render(
            'economics/shared/dashboard/render-chart-daily-sales-2',
            {
                content: config.yandexEconomics || config.ozonPreview ? 'Заказы' : 'Продажи',
                content_2: history
                    .map(function (item) {
                        var orders =
                            (config.yandexEconomics || config.ozonPreview || analyzerCard) && item.orders_count == null
                                ? null
                                : Math.max(0, Math.round(finite(item.orders_count, 0)));
                        return window.CheckStockUI.render(
                            'economics/shared/dashboard/render-chart-daily-sales',
                            {
                                label: item.label,
                                content: nullable(orders, integer),
                                content_2: nullable(orders, integer),
                            },
                        );
                    })
                    .join(''),
            },
        );
        nodes.chartDailySales.setAttribute(
            'aria-label',
            (config.yandexEconomics || config.ozonPreview ? 'Заказы' : 'Продажи') +
                ' по дням в штуках: ' +
                history
                    .map(function (item) {
                        return (
                            item.label +
                            ' — ' +
                            ((config.yandexEconomics || config.ozonPreview || analyzerCard) && item.orders_count == null
                                ? 'нет данных'
                                : Math.max(0, Math.round(finite(item.orders_count, 0))))
                        );
                    })
                    .join(', '),
        );
        nodes.chartDailySales.hidden = false;
    }
    function renderChart(product) {
        var allHistory = Array.isArray(product.history) ? product.history : [];
        if (!allHistory.length) {
            nodes.chart.innerHTML = '';
            renderChartDailySales([]);
            var emptyCompareInput = nodes.chartWrap.querySelector('[data-chart-compare]');
            if (emptyCompareInput) {
                emptyCompareInput.disabled = true;
                if (config.yandexEconomics || config.ozonPreview) emptyCompareInput.checked = false;
            }
            return;
        }
        var visibleDays = config.ozonPreview ? product.history_days || 14 : 14;
        var history = allHistory.slice(-visibleDays);
        renderChartDailySales(history);
        var previousHistory = allHistory.length >= visibleDays + 7 ? allHistory.slice(-visibleDays - 7, -7) : [];
        var canCompare =
            previousHistory.length === history.length &&
            (!(config.yandexEconomics || config.ozonPreview) ||
                history.some(function (row, index) {
                    return row.orders_count != null && previousHistory[index].orders_count != null;
                }));
        var compare = chartPreferences.compare && canCompare;
        var compareInput = nodes.chartWrap.querySelector('[data-chart-compare]');
        if (compareInput) {
            compareInput.disabled = !canCompare;
            if (config.yandexEconomics || config.ozonPreview) compareInput.checked = compare;
        }
        var enabled = function (key) {
            var control = nodes.chartWrap.querySelector('[data-chart-series="' + key + '"]');
            return chartPreferences.series.indexOf(key) !== -1 && !(control && control.disabled);
        };
        var left = 42;
        var right = 398;
        var top = 16;
        var bottom = 174;
        var width = right - left;
        var height = bottom - top;
        var orderScale = 10;
        var visibleHistory = history;
        var comparedOrderHistory = compare ? history.concat(previousHistory) : history;
        var moneyKeys = { margin: 'margin_rub', ads: 'advertising_rub', price: 'price_with_spp_rub',
            salesBoost: 'sales_boost_rub', impressionsBoost: 'impressions_boost_rub' };
        var enabledMoney = Object.keys(moneyKeys).filter(enabled);
        var moneyValues = [];
        visibleHistory.forEach(function (item) {
            enabledMoney.forEach(function (key) {
                var value = finite(item[moneyKeys[key]], null);
                if (value !== null) moneyValues.push(value);
            });
        });
        var minimum = Math.min.apply(null, [0].concat(moneyValues));
        var maximum = Math.max.apply(null, [1].concat(moneyValues));
        var usesMoneyAxis = enabledMoney.length > 0;
        if (usesMoneyAxis && (enabled('orders') || enabled('deliveries')) && minimum < 0) {
            var moneyBoundary = Math.max(Math.abs(minimum), Math.abs(maximum), 1);
            minimum = -moneyBoundary;
            maximum = moneyBoundary;
        }
        var range = maximum - minimum || 1;
        var stockValues = [];
        var scaledOrderValues = enabled('orders')
            ? comparedOrderHistory.map(function (item) {
                  return finite(item.orders_count, 0) * orderScale;
              })
            : [];
        if (enabled('deliveries')) {
            scaledOrderValues = scaledOrderValues.concat(history.map(function (item) {
                return finite(item.delivered_count, 0) * orderScale;
            }));
        }
        visibleHistory.forEach(function (item) {
            if (!enabled('stock')) return;
            var stockValue = finite(item.stock_units, null);
            if (stockValue !== null) stockValues.push(stockValue);
        });
        var stockMaximum = Math.max.apply(null, [1].concat(stockValues));
        var orderMaximum = Math.max.apply(null, [1].concat(scaledOrderValues));
        var drrValues = visibleHistory
            .map(function (item) {
                return finite(item.drr_percent, null);
            })
            .filter(function (value) {
                return value !== null;
            });
        var drrObservedMaximum = Math.max.apply(null, [0].concat(drrValues));
        var drrMaximum =
            drrObservedMaximum <= 10
                ? 10
                : drrObservedMaximum <= 25
                  ? 25
                  : drrObservedMaximum <= 50
                    ? 50
                    : drrObservedMaximum <= 100
                      ? 100
                      : Math.ceil(drrObservedMaximum / 50) * 50;
        function x(index) {
            return left + (width * (index + 0.5)) / history.length;
        }
        function moneyY(value) {
            return bottom - ((value - minimum) / range) * height;
        }
        function stockY(value) {
            return bottom - (value / stockMaximum) * height;
        }
        var orderBaselineY = usesMoneyAxis ? moneyY(0) : bottom;
        function orderY(value) {
            return orderBaselineY - (value / orderMaximum) * Math.max(orderBaselineY - top, 1);
        }
        function deliveryY(value) {
            return orderY(value * orderScale);
        }
        function drrY(value) {
            // Align 0% with the money zero so positive DRR never appears as a loss.
            return orderBaselineY - (value / drrMaximum) * Math.max(orderBaselineY - top, 1);
        }
        function complete(items, key) {
            return (
                items.length &&
                items.every(function (item) {
                    return finite(item[key], null) !== null;
                })
            );
        }
        function points(items, key, yFunction) {
            return items.map(function (item, index) {
                return [x(index), yFunction(finite(item[key], 0))];
            });
        }
        var grid = [0, 1, 2, 3]
            .map(function (index) {
                var y = top + (height * index) / 3;
                var value = usesMoneyAxis
                    ? maximum - (range * index) / 3
                    : stockValues.length
                      ? stockMaximum * (1 - index / 3)
                      : (orderMaximum * (1 - index / 3)) / orderScale;
                return window.CheckStockUI.render('economics/shared/dashboard/grid', {
                    left: left,
                    y: y,
                    right: right,
                    y_2: y,
                    content: y + 3,
                    value: integer.format(Math.round(value)),
                });
            })
            .join('');
        var drrAxis = enabled('drr')
            ? [0, 0.5, 1]
                  .map(function (ratio) {
                      var y = drrY(drrMaximum * ratio);
                      return window.CheckStockUI.render('economics/shared/dashboard/drr-axis', {
                          content: y + 3,
                          content_2: decimal.format(drrMaximum * ratio),
                      });
                  })
                  .join('')
            : '';
        var chartSlotWidth = width / history.length;
        var barGap = Math.max(2, Math.min(4, chartSlotWidth * 0.12));
        var barWidth = compare
            ? Math.max(5, (chartSlotWidth - barGap * 2) / 2)
            : Math.max(7, Math.min(22, chartSlotWidth * 0.64));
        if (config.ozonPreview) barWidth = Math.min(barWidth, compare ? (chartSlotWidth - barGap * 2) / 2 : chartSlotWidth * 0.64);
        function orderBars(items, previous) {
            if (!enabled('orders') || !items.length) return '';
            return items
                .map(function (item, index) {
                    if (item.orders_count == null) return '';
                    var actualOrders = Math.max(0, Math.round(finite(item.orders_count, 0)));
                    var scaledOrders = actualOrders * orderScale;
                    var y = orderY(Math.min(scaledOrders, orderMaximum));
                    var offset = compare ? (previous ? barGap / 2 : -(barWidth + barGap / 2)) : -barWidth / 2;
                    var barHeight = orderBaselineY - y;
                    return window.CheckStockUI.render('economics/shared/dashboard/order-bars', {
                        content: previous ? ' is-previous' : '',
                        content_2: x(index) + offset,
                        y: y,
                        barWidth: barWidth,
                        barHeight: barHeight,
                    });
                })
                .join('');
        }
        function line(items, key, yFunction, className, seriesKey) {
            var segments = [];
            var availablePoints = null;
            items.forEach(function (item, index) {
                var itemValue = finite(item[key], null);
                if (itemValue === null) {
                    if (seriesKey === 'price' || config.ozonPreview || config.yandexEconomics && (yandexLines[seriesKey] || seriesKey === 'drr')) {
                        availablePoints = null;
                    }
                    return;
                }
                if (!availablePoints) {
                    availablePoints = [];
                    segments.push(availablePoints);
                }
                availablePoints.push([x(index), yFunction(itemValue)]);
            });
            return segments.reduce(function (rendered, points) {
                var segment;
                if (points.length === 1) {
                    segment = {
                        visual: window.CheckStockUI.render('economics/shared/dashboard/visual', {
                            className: className,
                            content: points[0][0],
                            content_2: points[0][1],
                        }),
                        hit: window.CheckStockUI.render('economics/shared/dashboard/hit', {
                            seriesKey: seriesKey,
                            content: points[0][0],
                            content_2: points[0][1],
                        }),
                    };
                } else {
                    var path = chartPath(points);
                    segment = {
                        visual: window.CheckStockUI.render('economics/shared/dashboard/visual-2', {
                            className: className,
                            path: path,
                        }),
                        hit: window.CheckStockUI.render('economics/shared/dashboard/hit-2', {
                            seriesKey: seriesKey,
                            path: path,
                        }),
                    };
                }
                return { visual: rendered.visual + segment.visual, hit: rendered.hit + segment.hit };
            }, { visual: '', hit: '' });
        }
        var renderedLines = {
            stock: enabled('stock')
                ? line(history, 'stock_units', stockY, 'is-stock', 'stock')
                : { visual: '', hit: '' },
            margin: enabled('margin')
                ? line(history, 'margin_rub', moneyY, 'is-margin', 'margin')
                : { visual: '', hit: '' },
            ads: enabled('ads')
                ? line(history, 'advertising_rub', moneyY, 'is-ads', 'ads')
                : { visual: '', hit: '' },
            drr: enabled('drr')
                ? line(history, 'drr_percent', drrY, 'is-drr', 'drr')
                : { visual: '', hit: '' },
            price: enabled('price')
                ? line(history, 'price_with_spp_rub', moneyY, 'is-price', 'price')
                : { visual: '', hit: '' },
        };
        var yandexVisuals = '';
        var yandexHits = '';
        Object.keys(yandexLines).filter(enabled).forEach(function (key) {
            var rendered = line(history, yandexLines[key].key, key === 'deliveries' ? deliveryY : moneyY, 'is-' + key, key);
            yandexVisuals += rendered.visual;
            yandexHits += rendered.hit;
        });
        var labelStep = config.ozonPreview && history.length > 14 ? 3 : 1;
        var labels = history
            .map(function (item, index) {
                if (labelStep > 1 && index !== history.length - 1 &&
                    (index % labelStep !== 0 || history.length - 1 - index < labelStep)) return '';
                return window.CheckStockUI.render('economics/shared/dashboard/labels', {
                    index: x(index),
                    label: item.label,
                });
            })
            .join('');
        var hits = history
            .map(function (item, index) {
                var hitLeft = index === 0 ? left : (x(index - 1) + x(index)) / 2;
                var hitRight = index === history.length - 1 ? right : (x(index) + x(index + 1)) / 2;
                return window.CheckStockUI.render('economics/shared/dashboard/hits', {
                    index: index,
                    hitLeft: hitLeft,
                    top: top,
                    content: hitRight - hitLeft,
                });
            })
            .join('');
        var zeroAxis = usesMoneyAxis
            ? window.CheckStockUI.render('economics/shared/dashboard/zero-axis', {
                  left: left,
                  content: moneyY(0),
                  right: right,
                  content_2: moneyY(0),
                  content_3: moneyY(0) + 3,
              })
            : '';
        nodes.chart.innerHTML = window.CheckStockUI.render('economics/shared/dashboard/render-chart', {
            content:
                (usesMoneyAxis ? '<text class="ue1c-chart-y" x="7" y="9">₽</text>' : '') + grid +
                drrAxis +
                zeroAxis +
                orderBars(compare ? previousHistory : [], true) +
                orderBars(history, false) +
                renderedLines.stock.visual +
                renderedLines.margin.visual +
                renderedLines.ads.visual +
                renderedLines.drr.visual +
                renderedLines.price.visual + yandexVisuals,
            left: left,
            top: top,
            left_2: left,
            bottom: bottom,
            labels: labels,
            hits: hits,
            hit: renderedLines.stock.hit,
            hit_2: renderedLines.margin.hit,
            hit_3: renderedLines.ads.hit,
            hit_4: renderedLines.drr.hit + renderedLines.price.hit + yandexHits,
        });
        Array.prototype.forEach.call(nodes.chart.querySelectorAll('[data-chart-index]'), function (hit) {
            function show() {
                showChartTooltip(Number(hit.dataset.chartIndex), x, history, compare ? previousHistory : []);
            }
            hit.addEventListener('mouseenter', show);
            hit.addEventListener('focus', show);
            hit.addEventListener('blur', hideChartTooltip);
        });
        var seriesDefinitions = {
            stock: { key: 'stock_units', label: 'Остатки', formatter: integer, suffix: ' шт.', y: stockY },
            margin: { key: 'margin_rub', label: 'Прибыль', formatter: preciseMoney, suffix: '', y: moneyY },
            ads: { key: 'advertising_rub', label: 'Реклама', formatter: preciseMoney, suffix: '', y: moneyY },
            drr: { key: 'drr_percent', label: config.yandexEconomics ? 'Общий ДРР' : 'ДРР с выкупом', formatter: decimal, suffix: '%', y: drrY },
            price: { key: 'price_with_spp_rub', label: 'Цена с СПП', formatter: preciseMoney, suffix: '', y: moneyY },
        };
        Object.keys(yandexLines).forEach(function (key) {
            seriesDefinitions[key] = Object.assign({ y: key === 'deliveries' ? deliveryY : moneyY }, yandexLines[key]);
        });
        Array.prototype.forEach.call(
            nodes.chart.querySelectorAll('[data-chart-line-series]'),
            function (lineHit) {
                var seriesKey = lineHit.dataset.chartLineSeries;
                var definition = seriesDefinitions[seriesKey];
                if (!definition) return;
                lineHit.addEventListener('mousemove', function (event) {
                    var bounds = nodes.chart.getBoundingClientRect();
                    var pointerX = ((event.clientX - bounds.left) * 440) / Math.max(bounds.width, 1);
                    var index = Math.max(
                        0,
                        Math.min(
                            history.length - 1,
                            Math.round(((pointerX - left) * history.length) / width - 0.5),
                        ),
                    );
                    if (finite(history[index][definition.key], null) === null) {
                        var availableIndexes = history
                            .map(function (item, itemIndex) {
                                return finite(item[definition.key], null) === null ? null : itemIndex;
                            })
                            .filter(function (itemIndex) {
                                return itemIndex !== null;
                            });
                        if (!availableIndexes.length) return;
                        index = availableIndexes.reduce(function (nearest, candidate) {
                            return Math.abs(candidate - index) < Math.abs(nearest - index)
                                ? candidate
                                : nearest;
                        }, availableIndexes[0]);
                    }
                    showChartTooltip(index, x, history, compare ? previousHistory : []);
                    showChartSeriesTooltip(
                        seriesKey,
                        definition,
                        history[index],
                        x(index),
                        definition.y(finite(history[index][definition.key], 0)),
                    );
                });
                lineHit.addEventListener('mouseleave', hideChartSeriesTooltip);
            },
        );
    }
    function showChartSeriesTooltip(seriesKey, definition, item, pointX, pointY) {
        if (!nodes.chartSeriesTooltip || !item) return;
        var value = finite(item[definition.key], null);
        if (value === null) return;
        var chartBounds = nodes.chart.getBoundingClientRect();
        var wrapBounds = nodes.chartWrap.getBoundingClientRect();
        var leftPosition = chartBounds.left - wrapBounds.left + (pointX / 440) * chartBounds.width;
        var topPosition = chartBounds.top - wrapBounds.top + (pointY / 220) * chartBounds.height;
        nodes.chartSeriesTooltip.innerHTML = window.CheckStockUI.render(
            'economics/shared/dashboard/show-chart-series-tooltip',
            {
                label: item.label,
                label_2: definition.label,
                content: definition.formatter.format(value) + definition.suffix + (seriesKey === 'price' && item.price_with_spp_estimated ? ' · расчётная' : ''),
            },
        );
        nodes.chartSeriesTooltip.style.left =
            Math.max(58, Math.min(wrapBounds.width - 58, leftPosition)) + 'px';
        nodes.chartSeriesTooltip.style.top = topPosition + 'px';
        nodes.chartSeriesTooltip.className = 'ue1c-chart-series-tooltip is-' + seriesKey;
        nodes.chartSeriesTooltip.classList.toggle('is-below-point', pointY < 44);
        nodes.chartSeriesTooltip.hidden = false;
        var marker = nodes.chart.querySelector('[data-chart-series-marker]');
        if (marker) {
            marker.setAttribute('cx', pointX);
            marker.setAttribute('cy', pointY);
            marker.setAttribute('class', 'ue1c-chart-hover-point is-visible is-' + seriesKey);
        }
    }
    function hideChartSeriesTooltip() {
        if (nodes.chartSeriesTooltip) nodes.chartSeriesTooltip.hidden = true;
        var marker = nodes.chart.querySelector('[data-chart-series-marker]');
        if (marker) marker.setAttribute('class', 'ue1c-chart-hover-point');
    }
    function showChartTooltip(index, xFunction, history, previousHistory) {
        var item = history[index];
        if (!item) return;
        var previous = previousHistory[index];
        var x = xFunction(index);
        var cursor = nodes.chart.querySelector('[data-chart-cursor]');
        if (cursor) {
            cursor.setAttribute('x1', x);
            cursor.setAttribute('x2', x);
            cursor.classList.add('is-visible');
        }
        nodes.chartTooltip.innerHTML = window.CheckStockUI.render(
            'economics/shared/dashboard/show-chart-tooltip-2',
            {
                label: item.label,
                content: config.yandexEconomics || config.ozonPreview ? 'Заказы' : 'Заказы воронки',
                content_2: nullable(item.orders_count, decimal, ' шт.'),
                content_3: nullable(item.advertising_rub, preciseMoney),
                content_4: nullable(item.drr_percent, decimal, '%'),
                content_5: nullable(item.margin_rub, preciseMoney),
                content_6: nullable(item.stock_units, integer, ' шт.'),
                price: nullable(item.price_with_spp_rub, preciseMoney) + (item.price_with_spp_rub != null && item.price_with_spp_estimated ? ' · расчётная' : ''),
                content_7: previous
                    ? window.CheckStockUI.render('economics/shared/dashboard/show-chart-tooltip', {
                          content: nullable(previous.orders_count, decimal, ' шт.'),
                      })
                    : '',
            },
        );
        nodes.chartTooltip.classList.add('is-below');
        nodes.chartTooltip.hidden = false;
        nodes.chartTooltip.style.left = '';
        nodes.chartTooltip.style.top = '';
        nodes.chartTooltip.style.transform = 'none';
    }
    function hideChartTooltip() {
        nodes.chartTooltip.hidden = true;
        hideChartSeriesTooltip();
        var cursor = nodes.chart.querySelector('[data-chart-cursor]');
        if (cursor) cursor.classList.remove('is-visible');
    }

    function setDetailTab(tabName) {
        if (config.ozonPreview) return;
        Array.prototype.forEach.call(root.querySelectorAll('[data-detail-tab]'), function (button) {
            var active = button.dataset.detailTab === tabName;
            button.classList.toggle('is-active', active);
            button.setAttribute('aria-selected', String(active));
        });
        id('ue1c-panel-economics').hidden = tabName !== 'economics';
        id('ue1c-panel-params').hidden = tabName !== 'params';
        if (cardHost) {
            var notes = tabName === 'analyzer';
            cardHost.notes.hidden = !notes;
            var loading = root.classList.contains('is-detail-loading');
            nodes.detailLoading.hidden = notes || !loading;
            id('wb-card-period').hidden = notes || loading;
        }
    }
    function blockStoreWrites(product) {
        if (!cardHost) return;
        blockedStores.add(product.store_slug);
        if (productsById[state.selected]?.store_slug !== product.store_slug) return;
        canEdit = false;
        previewSequence++;
        nodes.parameters.querySelectorAll('input, button').forEach(function (control) {
            control.disabled = true;
        });
        closePriceConfirmation();
        updateSaveState();
    }
    function hasPendingPrice() {
        return Object.values(jobProducts).includes(state.selected);
    }
    function updateSaveState() {
        if (analyzerCard) {
            var waiting = hasPendingPrice();
            nodes.savePrice.disabled = !canEdit || sendingPrice || waiting;
            nodes.savePrice.textContent = waiting ? 'Цена отправляется…' : 'Сохранить цену';
        }
        nodes.savePrice.setAttribute('aria-busy', sendingPrice ? 'true' : 'false');
    }
    function renderDrawerMedia(product) {
        var initial = (product.name || product.article || '?').slice(0, 1).toUpperCase();
        nodes.drawerThumb.innerHTML = window.CheckStockUI.render('common/ui/product-media', {
            initial: initial,
            content:
                product.image_url && /^https?:\/\//.test(product.image_url)
                    ? window.CheckStockUI.render('common/ui/product-image', {
                          image_url: product.image_url,
                      })
                    : '',
        });
        var image = nodes.drawerThumb.querySelector('img');
        if (image)
            image.addEventListener(
                'error',
                function () {
                    image.hidden = true;
                },
                { once: true },
            );
    }
    function renderMarketplaceHistory(product, rows, message, days) {
        product.history = rows;
        if (config.ozonPreview) product.history_days = days || product.history_days || 14;
        var visible = product.history.slice(-(config.ozonPreview ? product.history_days : 14));
        var seriesKeys = {
            orders: 'orders_count',
            stock: 'stock_units',
            margin: 'margin_rub',
            ads: 'advertising_rub',
            drr: 'drr_percent',
            price: 'price_with_spp_rub',
        };
        if (config.yandexEconomics) {
            Object.keys(yandexLines).forEach(function (key) { seriesKeys[key] = yandexLines[key].key; });
            nodes.chartWrap.querySelector('.is-drr').lastChild.textContent = 'Общий ДРР';
            nodes.chartWrap.querySelectorAll('[data-yandex-series]').forEach(function (label) { label.hidden = false; });
        }
        Object.keys(seriesKeys).forEach(function (series) {
            var control = nodes.chartWrap.querySelector('[data-chart-series="' + series + '"]');
            var available = visible.some(function (row) {
                return row[seriesKeys[series]] != null;
            });
            control.disabled = !available;
            control.checked = available && chartPreferences.series.indexOf(series) !== -1;
            control.closest('label').title = available ? '' : 'Нет данных за эти дни';
        });
        var orderLabel = nodes.chartWrap.querySelector('.is-orders');
        orderLabel.lastChild.textContent = 'Заказы ×10';
        if (!orderLabel.querySelector('input').disabled) {
            orderLabel.title = 'Высота столбиков увеличена в 10 раз; в подсказке показано фактическое значение';
        }
        var compareLabel = nodes.chartWrap.querySelector('.is-compare');
        compareLabel.lastChild.textContent = 'Заказы неделей ранее';
        nodes.chartDailySales.setAttribute('aria-label', 'Заказы по дням в штуках');
        var emptyId = config.ozonPreview ? 'ue1c-ozon-chart-empty' : 'ue1c-ym-chart-empty';
        var empty = id(emptyId);
        if (!empty) {
            empty = document.createElement('p');
            empty.id = emptyId;
            empty.className = 'ue1c-placeholder-chart';
            empty.setAttribute('role', 'status');
            nodes.chart.before(empty);
        }
        var hasData = visible.some(function (row) {
            return Object.keys(seriesKeys).some(function (series) {
                return row[seriesKeys[series]] != null;
            });
        });
        empty.hidden = hasData;
        empty.textContent =
            message || 'Данных для графика пока нет. История появится после загрузки заказов, рекламы или остатков.';
        nodes.chart.style.display = hasData ? '' : 'none';
        hideChartTooltip();
        renderChart(product);
        if (!hasData) nodes.chartDailySales.hidden = true;
    }
    function renderPlaceholderDetail(product, refreshing) {
        var section = id('ue1c-placeholder-calculator');
        if (!section) {
            section = document.createElement('section');
            section.id = 'ue1c-placeholder-calculator';
            section.className = 'ue1c-calculator ue1c-placeholder-calculator';
            id('ue1c-panel-economics').prepend(section);
        }
        if (config.ozonPreview === true) {
            section.hidden = true;
            var paused = product.stock_paused === true;
            nodes.ozonStockPause.hidden = !paused;
            id('ue1c-panel-economics').querySelector('.ue1c-calculator:not(.ue1c-placeholder-calculator)').hidden = paused;
            root.querySelectorAll('[data-detail-tab]').forEach(function (button) {
                button.hidden = paused && button.dataset.detailTab !== 'economics';
            });
            if (paused) {
                if (window.OzonHistoryUI) window.OzonHistoryUI.render(root, product, userKey, refreshing);
                if (window.OzonWarehousesUI) window.OzonWarehousesUI.clear(root);
                clearOzonProductActions();
                renderGluedProducts(product, []);
                return;
            }
            if (!refreshing) nodes.calculatorInputs.forEach(function (input) {
                input.value = '';
                input.disabled = true;
            });
            var ozonDetails = product.details || {};
            var ozonCabinet = product.cabinet || {};
            var ozonExpenses = ozonCabinet.expenses || {};
            [
                ['purchase', ozonDetails.purchase_cost],
                ['fulfillment', ozonDetails.fulfillment_cost],
                ['team', ozonDetails.team_commission_percent],
                ['acquiringPercent', ozonExpenses.acquiring_percent],
                ['vat', ozonExpenses.vat_percent],
                ['usn', ozonExpenses.usn_percent],
            ].forEach(function (field) {
                if (refreshing) return;
                var input = root.querySelector('[data-calculator-input="' + field[0] + '"]');
                var value = finite(field[1], null);
                if (input) input.value = value === null ? '' : String(value);
            });
            nodes.subjectSelect.value = '';
            nodes.subjectSelect.disabled = true;
            nodes.calculatorMode.disabled = false;
            nodes.calculatorReset.disabled = false;
            nodes.breakEven.disabled = true;
            nodes.savePrice.disabled = true;
            var formula = root.querySelector('.ue1c-formula-popover > div');
            if (formula) formula.textContent = 'Маржа на штуку = цена с учётом акции − закупка − ФФ − комиссия Ozon − логистика на штуку − хранение на штуку − реклама на штуку − эквайринг − комиссия компании − прочие расходы − НДС − УСН. Реклама на штуку = расходы за 7 завершённых дней / (заказанные штуки без отмен до доставки × выкуп / 100). НДС = цена с СПП × ставка / (100 + ставка). УСН = (цена с СПП − НДС) × ставка / 100.';
            if (!refreshing && !window.OzonCalculatorUI) nodes.priceMetrics.textContent = 'Пересчитываем…';
            nodes.calculatorSource.hidden = true;
            nodes.calculatorSource.textContent = '';
            if (window.OzonHistoryUI) window.OzonHistoryUI.render(root, product, userKey, refreshing);
            if (window.OzonWarehousesUI) window.OzonWarehousesUI.render(root, product);
            if (window.OzonPricesUI) window.OzonPricesUI.render(root, product);
            if (window.OzonPromotionsUI) window.OzonPromotionsUI.render(root, product);
            if (window.OzonAdvertisingUI) window.OzonAdvertisingUI.renderCalculator(root, product);
            if (window.OzonLogisticsUI) window.OzonLogisticsUI.render(root, product);
            if (window.OzonCalculatorUI) window.OzonCalculatorUI.render(root, product);
            if (window.OzonPriceSaveUI) window.OzonPriceSaveUI.render(root, product, {
                canEdit: config.canChangeOzonPrices === true,
                completed: function (operation) {
                    if (state.selected !== product.id) {
                        loadProducts({ silent: true });
                        return;
                    }
                    var skipped = operation.plan?.promotions_skipped === true;
                    var refreshed = operation.refreshed;
                    if (refreshed) {
                        product.price = skipped
                            ? { ...product.price, base_price: refreshed.base_price, seller_price: refreshed.seller_price }
                            : refreshed;
                        window.OzonPricesUI.reset(root, product);
                    }
                    if (window.OzonPromotionsUI && !skipped) {
                        window.OzonPromotionsUI.clear(root);
                        window.OzonPromotionsUI.render(root, product);
                    }
                    loadProducts({ silent: true, refreshDetail: true });
                },
            });
            if (window.OzonRelatedUI) window.OzonRelatedUI.render(root, product, function (items) {
                renderGluedProducts(product, items);
            });
            return;
        }
        if (config.yandexEconomics && window.YandexEconomics) {
            root.classList.add('is-yandex-economics');
            nodes.chartWrap.closest('.ue1c-drawer-section').classList.add('ue1c-ym-chart');
            Array.prototype.forEach.call(root.querySelectorAll('[data-detail-tab]'), function (button) {
                button.hidden = false;
            });
            id('ue1c-panel-params').querySelector('.ue1c-section-head span').textContent = 'Яндекс Маркет';
            var historyPanel = id('ue1c-ym-history');
            if (!historyPanel) {
                historyPanel = document.createElement('div');
                historyPanel.id = 'ue1c-ym-history';
                nodes.chartWrap.after(historyPanel);
            }
            window.YandexEconomics.render(section, product, {
                canEdit: config.canEditYandex === true,
                canManageSettings: config.canManageYandexSettings === true,
                parameters: nodes.parameters,
                historyContainer: historyPanel,
                onSavePrice: function (value) {
                    return previewYandexPrice(product, value);
                },
                onHistory: function (rows, message) {
                    renderMarketplaceHistory(product, rows, message);
                },
            });
            renderGluedProducts(product);
            return;
        }
        var fields = [
            ['Цена продавца', 'retail_price', '₽'],
            ['Цена покупателя', 'customer_price', '₽'],
            ['Комиссия Маркета', 'commission_percent', '%'],
            ['Логистика', 'logistics', '₽'],
            ['ДРР с выкупом', 'drr', '%'],
            ['Процент выкупа', 'buyout_percent', '%'],
            ['Закупочная стоимость', 'purchase_cost', '₽'],
            ['Фулфилмент', 'fulfillment_cost', '₽'],
            ['Эквайринг', 'acquiring', '%'],
            ['Хранение', 'storage', '₽'],
            ['Налоги', 'tax', '₽'],
        ];
        var priceCheck = product.price_check || {};
        var priceNote =
            'Цена покупателя без Яндекс Пэй. Обновление ежедневно: каждый час с 08:00 до 19:00 и в 01:00 (Екатеринбург).';
        if (priceCheck.price_checked_at) {
            priceNote += ' Получена: ' + new Date(priceCheck.price_checked_at).toLocaleString('ru-RU') + '.';
        }
        if (priceCheck.is_stale) {
            priceNote +=
                ' Цена требует обновления; последняя известная: ' +
                nullable(priceCheck.last_known_buyer_price, preciseMoney, ' ₽') +
                '.';
        }
        if (priceCheck.message) priceNote += ' ' + priceCheck.message;
        section.innerHTML = window.CheckStockUI.render(
            'economics/shared/dashboard/render-placeholder-detail-2',
            {
                priceNote: priceNote,
                content: fields
                    .map(function (field) {
                        return window.CheckStockUI.render(
                            'economics/shared/dashboard/render-placeholder-detail',
                            {
                                content: field[0],
                                content_2: product.details[field[1]],
                                content_3: field[2],
                            },
                        );
                    })
                    .join(''),
                content_2: metric('Чистая прибыль', nullable(product.current_economics.margin, preciseMoney)),
                content_3: metric('ROI', nullable(product.current_economics.roi, decimal, '%')),
            },
        );
        nodes.parameters.innerHTML = window.CheckStockUI.render(
            'economics/shared/dashboard/render-placeholder-detail-3',
            {
                content: identifierParameter('Артикул', product.article),
                content_2: identifierParameter('Баркод', product.barcode),
                content_3: identifierParameter('SKU Маркета', product.mp_sku),
                content_4: parameter('Категория', nullText(product.details.category)),
                content_5: parameter('Объём, л', nullText(product.details.volume_l)),
                content_6: parameter('Вес, кг', nullText(product.details.weight_kg)),
                content_7: fields
                    .map(function (field) {
                        return parameter(
                            field[0],
                            nullable(product.details[field[1]], decimal, ' ' + field[2]),
                        );
                    })
                    .join(''),
            },
        );
    }
    function updateDrawerProductLink(product) {
        var article = String(product.article || '').split(' / ')[0].trim();
        var marketplace = String(product.marketplace || '').toUpperCase();
        var sku = String(product.mp_sku || '').trim();
        var modelId = String(product.mp_product_id || '').trim();
        var url = '';
        var label = '';
        if (marketplace === 'OZON' && /^[1-9]\d*$/.test(sku)) {
            url = 'https://www.ozon.ru/product/' + sku + '/';
            label = 'Открыть на Ozon';
        } else if (marketplace === 'YANDEX MARKET') {
            if (/^[1-9]\d*$/.test(modelId)) {
                url = 'https://market.yandex.ru/product/' + modelId +
                    (/^[1-9]\d*$/.test(sku) ? '?sku=' + sku : '');
                label = 'Открыть на ЯМ';
            } else if (/^[1-9]\d*$/.test(sku)) {
                url = 'https://market.yandex.ru/search?text=' + encodeURIComponent(sku);
                label = 'Найти на ЯМ';
            }
        } else if ((marketplace === 'WB' || !marketplace) && /^[1-9]\d*$/.test(article)) {
            url = 'https://www.wildberries.ru/catalog/' + article + '/detail.aspx';
            label = 'Открыть на WB';
        }
        nodes.drawerProductLink.hidden = !url;
        if (url) {
            nodes.drawerProductLink.href = url;
            nodes.drawerProductLink.innerHTML = escapeHtml(label) + ' <span aria-hidden="true">↗</span>';
            nodes.drawerProductLink.setAttribute('aria-label', label + ' в новой вкладке');
        } else nodes.drawerProductLink.removeAttribute('href');
    }
    function hideDetailLoading() {
        root.classList.remove('is-detail-loading');
        nodes.detailLoading.hidden = true;
    }
    function restoreInterruptedOzonDetail() {
        if (!root.classList.contains('is-detail-loading')) return;
        if (visibleOzonDetail?.id !== state.selected) return closeDetail();
        hideDetailLoading();
        renderDetailHeader(visibleOzonDetail);
        nodes.ozonStockPause.hidden = !visibleOzonDetail.stock_paused;
    }
    function renderDetailHeader(product, loading) {
        renderDrawerMedia(product);
        nodes.drawerTitle.textContent = product.name;
        updateDrawerProductLink(product);
        var meta = escapeHtml(product.store_name) + ' · ' + copyValue('Арт.', product.article, 'Артикул');
        if (!loading) {
            meta += ' · ★ ' + escapeHtml(nullText(product.rating)) +
                ' · ' + escapeHtml(nullText(product.reviews_count)) + ' отзывов';
        }
        nodes.drawerMeta.innerHTML = meta;
    }
    function renderDetailProduct(product, preserveTab) {
        if (config.ozonPreview) visibleOzonDetail = product;
        var activeTab = preserveTab && root.querySelector('[data-detail-tab][aria-selected="true"]');
        var tabName = activeTab && !product.stock_paused ? activeTab.dataset.detailTab : 'economics';
        clearTargetCalculator();
        hideDetailLoading();
        state.selected = product.id;
        renderDetailHeader(product);
        if (placeholderMode) {
            renderPlaceholderDetail(product, preserveTab && config.ozonPreview);
            setDetailTab(tabName);
            Array.prototype.forEach.call(nodes.rows.querySelectorAll('tr'), function (row) {
                row.classList.toggle('is-selected', row.dataset.productId === product.id);
            });
            return;
        }
        syncTaxCalculatorLabel(product);
        if (calculatorSessionProductId !== product.id) {
            fillCalculator(product);
            calculatorSessionProductId = product.id;
            rememberCalculatorDraft();
        } else {
            restoreCalculatorDraft(product);
        }
        updateSaveState(product);
        renderPriceCalculation(product);
        renderParameters(product);
        renderGluedProducts(product);
        renderChart(product);
        loadTargetReportPrice(product);
        if (cardHost) {
            var from = product.advertising?.period_from || config.periodFrom;
            var to = product.advertising?.period_to || config.periodTo;
            var warnings = (product.data_errors || []).join(' · ');
            var periodLabel = id('wb-card-period');
            periodLabel.textContent = 'Экономика за ' + [from, to].map(function (day) {
                return day.split('-').reverse().join('.');
            }).join(' – ') + (warnings ? ' · ' + warnings : '');
            periodLabel.classList.toggle('has-warnings', !!warnings);
            setDetailTab(tabName);
            return;
        }
        setDetailTab(tabName);
        Array.prototype.forEach.call(nodes.rows.querySelectorAll('tr'), function (row) {
            row.classList.toggle('is-selected', row.dataset.productId === product.id);
        });
    }
    async function readProductDetail(product, signal, version) {
        var query = new URLSearchParams({ store: product.store_slug, article: product.article });
        var response = await window.fetch(productsRequestUrl(query), {
            signal: signal, cache: 'no-store',
            headers: { Accept: 'application/json', 'X-Requested-With': 'fetch',
                ...(version && { 'X-Ozon-Report-Version': version }) },
        });
        var result = await response.json();
        if (!response.ok || !result.ok || !result.product) {
            throw Object.assign(new Error(result.error || result.detail || 'Не удалось загрузить карточку товара'), { status: response.status });
        }
        if (cardHost && (result.product.store_slug !== product.store_slug ||
            String(result.product.article) !== product.article || result.product.id !== product.id)) {
            throw new Error('Получены данные другого товара. Повторите загрузку.');
        }
        return config.ozonPreview && window.OzonEconomicsUI
            ? window.OzonEconomicsUI.product(result.product)
            : result.product;
    }
    function loadedDetail(product) {
        if (config.ozonPreview) return ozonDetailsByRow.get(product);
        return product._detailLoaded ? product : null;
    }
    function applyProductDetail(product, detail) {
        if (config.ozonPreview) {
            var card = Object.assign({}, product, detail);
            if (Object.hasOwn(product, 'cabinet')) card.cabinet = product.cabinet;
            ozonDetailsByRow.set(product, card);
            return card;
        }
        Object.assign(product, detail, { _detailLoaded: true });
        productsById[product.id] = product;
        return product;
    }
    async function fetchProductDetail(product, signal) {
        if (placeholderMode && (!config.ozonPreview || product.stock_paused)) return product;
        var detail = await readProductDetail(product, signal, displayedReport?.version);
        if (signal && (signal.aborted || state.selected !== product.id)) return;
        if (config.ozonPreview && productsById[product.id] !== product) return;
        return applyProductDetail(product, detail);
    }
    function cancelDetailRequest() {
        detailRequestId += 1;
        detailController?.abort();
        detailController = null;
    }
    function startDetailRequest() {
        detailController?.abort();
        detailController = new AbortController();
        return detailController.signal;
    }
    function showOzonDetailError(message) {
        nodes.detailLoading.querySelector('i').hidden = true;
        nodes.detailLoading.querySelector('span').textContent = message;
    }
    function refreshPublishedDetail(previous, report) {
        if (!previous || previous.id !== state.selected || !nodes.detail.classList.contains('is-open')) return;
        var row = productsById[previous.id];
        var product = row || previous;
        var requestId = ++detailRequestId;
        var signal = startDetailRequest();
        if (!row) {
            ozonDetailsByRow.delete(product);
            productsById[product.id] = product;
        }
        if (targetCalculatorContext) return;
        if (row?.stock_paused) {
            renderDetailProduct(row, true);
            return;
        }
        function current() {
            return !signal.aborted && requestId === detailRequestId && displayedReport === report &&
                state.selected === product.id && productsById[product.id] === product &&
                nodes.detail.classList.contains('is-open');
        }
        async function refresh(attempt) {
            if (!current()) return;
            var detail;
            try {
                detail = await readProductDetail(product, signal, report.version);
            } catch (error) {
                if (!current()) return;
                if (attempt < 3 && (!error.status || error.status >= 500)) {
                    var timer = window.setTimeout(() => refresh(attempt + 1), 2000);
                    signal.addEventListener('abort', () => window.clearTimeout(timer), { once: true });
                    return;
                }
                if (!row && (error.status === 403 || error.status === 404)) {
                    delete productsById[product.id];
                    selectOzonReplacement(report);
                    return;
                }
                var message = 'Не удалось обновить карточку товара';
                if (nodes.detailLoading.hidden) showToast(message, 'error');
                else showOzonDetailError(message);
                return;
            }
            if (!current() || targetCalculatorContext) return;
            renderDetailProduct(applyProductDetail(product, detail), visibleOzonDetail?.id === product.id);
        }
        void refresh(1);
    }
    async function refreshSelectedDetail() {
        var product = productsById[state.selected];
        if (!product || !nodes.detail.classList.contains('is-open')) return;
        // YM keeps a live scenario in its drawer; background data must not rebuild it.
        if (config.yandexEconomics === true) return;
        if (targetCalculatorContext) return;
        var requestId = detailRequestId;
        var active = document.activeElement;
        if (!product.stock_paused && active && nodes.detail.contains(active) && /^(INPUT|SELECT|TEXTAREA)$/.test(active.tagName))
            return;
        try {
            var detail = await fetchProductDetail(product);
            if (detail && state.selected === product.id && detailRequestId === requestId && !targetCalculatorContext)
                renderDetailProduct(detail);
        } catch (error) {
            /* Keep the last valid detail while a background refresh is unavailable. */
        }
    }
    function prepareDetail(product) {
        clearTargetCalculator();
        state.selected = product.id;
        editedPriceKind = 'retail';
        if (!analyzerCard) root.classList.add('has-detail');
        nodes.detail.classList.add('is-open');
        nodes.detail.setAttribute('aria-hidden', 'false');
        nodes.overlay.classList.add('is-open');
        renderDetailHeader(product, true);
        root.classList.add('is-detail-loading');
        nodes.detailLoading.hidden = false;
        if (cardHost) {
            canEdit = config.canEdit === true && !blockedStores.has(product.store_slug);
            nodes.detailLoading.querySelector('i').hidden = false;
            nodes.detailLoading.querySelector('span').textContent = 'Загружаем расчёты и график…';
            id('ue1c-detail-retry').hidden = true;
            setDetailTab('economics');
        }
        if (config.ozonPreview) {
            nodes.ozonStockPause.hidden = true;
            nodes.detailLoading.querySelector('i').hidden = false;
            nodes.detailLoading.querySelector('span').textContent = 'Загружаем расчёты и график…';
            setDetailTab('economics');
        }
    }
    async function openDetail(product, preset) {
        var requestId = ++detailRequestId;
        prepareDetail(product);
        if (cardHost || config.ozonPreview) startDetailRequest();
        var commissionsLoad = ensureSubjectCommissions();
        try {
            var detail = loadedDetail(product) || await fetchProductDetail(product, detailController?.signal);
            await commissionsLoad;
            if (detail && state.selected === product.id && detailRequestId === requestId) {
                renderDetailProduct(detail, analyzerCard);
                if (preset) applyTargetCalculator(detail, preset);
            }
        } catch (error) {
            if (state.selected !== product.id || detailRequestId !== requestId) return;
            if (cardHost) {
                nodes.detailLoading.querySelector('i').hidden = true;
                nodes.detailLoading.querySelector('span').textContent = error.status
                    ? error.message : 'Не удалось загрузить данные Юнитки.';
                id('ue1c-detail-retry').hidden = error.status === 403 || error.status === 404;
                return;
            }
            if (config.ozonPreview) {
                showOzonDetailError(error.message || 'Не удалось загрузить калькулятор');
                return;
            }
            hideDetailLoading();
            closeDetail();
            showToast(error.message || 'Не удалось загрузить карточку товара', 'error');
        }
    }
    function clearFiltersForProduct() {
        state.query = '';
        nodes.search.value = '';
        state.store = 'all';
        nodes.store.value = 'all';
        if (!config.ozonPreview) state.status = 'all';
        state.tableFilters = {};
        nodes.table._tfFilters = {};
        Array.prototype.forEach.call(root.querySelectorAll('[data-state-filter]'), function (button) {
            button.classList.toggle('is-active', button.dataset.stateFilter === 'all');
        });
        Array.prototype.forEach.call(nodes.table.querySelectorAll('.tf-btn--active'), function (button) {
            button.classList.remove('tf-btn--active');
        });
    }
    function locateProductInTable(product, preset) {
        var filtered = filteredProducts();
        var productIndex = filtered.findIndex(function (item) {
            return item.id === product.id;
        });
        if (productIndex === -1) {
            clearFiltersForProduct();
            filtered = filteredProducts();
            productIndex = filtered.findIndex(function (item) {
                return item.id === product.id;
            });
        }
        if (productIndex === -1) {
            showToast('Не удалось найти связанный товар в таблице', 'error');
            return;
        }
        state.page = Math.floor(productIndex / state.pageSize) + 1;
        renderPage();
        openDetail(product, preset);
        var targetRow = Array.prototype.find.call(nodes.rows.querySelectorAll('tr'), function (row) {
            return row.dataset.productId === product.id;
        });
        if (!targetRow) return;
        window.clearTimeout(rowHighlightTimer);
        targetRow.classList.add('is-located');
        window.requestAnimationFrame(function () {
            targetRow.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'nearest' });
        });
        rowHighlightTimer = window.setTimeout(function () {
            targetRow.classList.remove('is-located');
        }, 5000);
    }
    function clearOzonProductActions() {
        if (window.OzonPriceSaveUI) window.OzonPriceSaveUI.clear(root);
        if (window.OzonPromotionsUI) window.OzonPromotionsUI.clear(root);
        if (window.OzonPricesUI) window.OzonPricesUI.clear(root);
        if (window.OzonLogisticsUI) window.OzonLogisticsUI.clear(root);
        if (window.OzonCalculatorUI) window.OzonCalculatorUI.clear(root);
        if (window.OzonRelatedUI) window.OzonRelatedUI.clear(root);
    }
    function closeDetail() {
        visibleOzonDetail = null;
        if (config.ozonPreview && window.OzonPriceSaveUI) window.OzonPriceSaveUI.clear(root);
        if (config.ozonPreview && window.OzonPromotionsUI) window.OzonPromotionsUI.clear(root);
        if (config.ozonPreview && window.OzonPricesUI) window.OzonPricesUI.clear(root);
        if (config.ozonPreview && window.OzonLogisticsUI) window.OzonLogisticsUI.clear(root);
        if (config.ozonPreview && window.OzonCalculatorUI) window.OzonCalculatorUI.clear(root);
        if (config.ozonPreview && window.OzonRelatedUI) window.OzonRelatedUI.clear(root);
        if (config.ozonPreview && window.OzonHistoryUI) window.OzonHistoryUI.clear(root);
        if (config.ozonPreview && window.OzonWarehousesUI) window.OzonWarehousesUI.clear(root);
        cancelDetailRequest();
        if (cardHost) {
            previewSequence++;
            closePriceConfirmation();
            hideChartSeriesTooltip();
        }
        window.clearTimeout(calculatorVerifyTimer);
        calculatorVerifySequence += 1;
        if (calculatorVerifyController) calculatorVerifyController.abort();
        calculatorVerifyController = null;
        calculatorVerifyPending = null;
        calculatorVerified = null;
        if (targetPriceController) targetPriceController.abort();
        targetPriceController = null;
        targetPriceQuote = null;
        clearTargetCalculator();
        calculatorSessionProductId = null;
        calculatorDraft = null;
        state.selected = null;
        root.classList.remove('has-detail', 'is-detail-loading');
        nodes.detailLoading.hidden = true;
        nodes.detail.classList.remove('is-open');
        nodes.detail.setAttribute('aria-hidden', 'true');
        nodes.overlay.classList.remove('is-open');
        hideChartTooltip();
        if (cardHost) return;
        Array.prototype.forEach.call(nodes.rows.querySelectorAll('tr.is-selected'), function (row) {
            row.classList.remove('is-selected');
        });
    }
    function breakEvenPrice(product, values) {
        var item = product.details || {};
        var commissionPercent = finite(values.commission, null);
        var teamCommissionPercent = finite(values.team, null);
        var vatPercent = finite(values.vat, null);
        var usnPercent = finite(values.usn, null);
        var osnoPercent = finite(values.osno, null);
        var taxSystem = productTaxSystem(product);
        var activeTaxPercent = taxSystem === 'osno' ? osnoPercent : usnPercent;
        var acquiringPercent = finite(values.acquiringPercent, finite(item.acquiring, null));
        var advertisingRub = finite(values.advertisingRub, null);
        var purchase = finite(values.purchase, finite(item.purchase_cost, null));
        var fulfillment = finite(values.fulfillment, null);
        var logistics = finite(values.logistics, null);
        var storageRate = finite(values.storage, null);
        var turnoverDays = finite(item.storage_days, null);
        var storage = finite(
            values.storageTotal,
            storageRate === null || turnoverDays === null ? null : storageRate * turnoverDays,
        );
        if (
            [
                commissionPercent,
                teamCommissionPercent,
                vatPercent,
                activeTaxPercent,
                acquiringPercent,
                advertisingRub,
                purchase,
                fulfillment,
                logistics,
                storage,
            ].some(function (value) {
                return value === null;
            })
        )
            return null;
        var retailValue = finite(values.retail, null);
        var clientValue = finite(values.client, retailValue);
        var walletValue = finite(values.wallet, clientValue);
        var clientPriceFactor =
            retailValue !== null && retailValue > 0 && clientValue !== null
                ? Math.max(clientValue, 0) / retailValue
                : sppPriceFactor(product);
        var walletPriceFactor =
            retailValue !== null && retailValue > 0 && walletValue !== null
                ? Math.max(walletValue, 0) / retailValue
                : clientPriceFactor;
        var vatFactor = vatPercent / (100 + vatPercent);
        var secondaryTaxFactor =
            taxSystem === 'osno' ? osnoPercent / 100 : ((1 - vatFactor) * usnPercent) / 100;
        var variableFactor =
            1 -
            commissionPercent / 100 -
            acquiringPercent / 100 -
            teamCommissionPercent / 100 -
            clientPriceFactor * (vatFactor + secondaryTaxFactor);
        var fixed = purchase + fulfillment + logistics + storage + advertisingRub;
        return {
            retail: Math.ceil(fixed / Math.max(0.01, variableFactor) / 10) * 10,
            clientPriceFactor: clientPriceFactor,
            walletPriceFactor: walletPriceFactor,
        };
    }
    function priceKindLabel(kind) {
        return { retail: 'Цена без СПП', spp: 'Цена с СПП', wallet: 'Цена с WB Кошельком' }[kind] || 'Цена';
    }
    function calculatorTargetKind() {
        return editedPriceKind === 'client' ? 'spp' : editedPriceKind;
    }
    function calculatorTargetValue() {
        var input =
            editedPriceKind === 'client'
                ? nodes.sppPriceInput
                : editedPriceKind === 'wallet'
                  ? nodes.walletPriceInput
                  : nodes.priceInput;
        var value = finite(input.value, null);
        if (value === null) return null;
        return editedPriceKind === 'retail' ? precisePrice(value) : Math.round(value);
    }
    function confirmationRow(label, previousValue, nextValue, suffix) {
        function formatted(value) {
            var parsed = finite(value, null);
            return parsed === null ? '—' : decimal.format(parsed) + (suffix || '');
        }
        return window.CheckStockUI.render('economics/shared/dashboard/confirmation-row', {
            label: label,
            previousValue: formatted(previousValue),
            nextValue: formatted(nextValue),
        });
    }
    function openPriceConfirmation(product, payload, plan) {
        pendingPriceChange = { productId: product.id, payload: payload, plan: plan };
        nodes.confirmProduct.innerHTML =
            escapeHtml(product.store_name) +
            ' · ' +
            copyValue('Арт.', product.article, 'Артикул') +
            ' · ' +
            escapeHtml(product.name);
        nodes.confirmTarget.textContent =
            priceKindLabel(plan.target_kind) + ': ' + decimal.format(plan.target_price) + ' ₽';
        nodes.confirmGrid.innerHTML =
            confirmationRow('Базовая цена WB', plan.previous_base_price, plan.base_price, ' ₽') +
            confirmationRow('Скидка продавца', plan.previous_discount, plan.discount, '%') +
            confirmationRow('Цена без СПП', plan.previous_retail_price, plan.display_retail_price, ' ₽') +
            confirmationRow('Цена с СПП', plan.previous_spp_price, plan.predicted_spp_price, ' ₽') +
            confirmationRow('С WB Кошельком', plan.previous_wallet_price, plan.predicted_wallet_price, ' ₽');
        nodes.confirmWarning.hidden = !plan.quarantine_risk;
        nodes.confirmWarning.textContent = plan.quarantine_risk
            ? 'Новая цена более чем в 3 раза ниже текущей. WB может поместить её в карантин.'
            : '';
        nodes.confirmModal.classList.add('is-open');
        nodes.confirmModal.setAttribute('aria-hidden', 'false');
        nodes.confirmSend.focus();
    }
    function closePriceConfirmation() {
        if (sendingPrice) return;
        if (cardHost && pendingPriceChange) nodes.savePrice.focus({ preventScroll: true });
        pendingPriceChange = null;
        nodes.confirmModal.classList.remove('is-open');
        nodes.confirmModal.setAttribute('aria-hidden', 'true');
    }
    async function previewYandexPrice(product, value) {
        if (!config.canEditYandex || sendingPrice) return;
        if (!Number.isFinite(value) || value <= 0) throw new Error('Укажите цену продавца больше нуля');
        var result = await window.YandexEconomicsFields.request('prices/preview', 'POST', {
            store_slug: product.store_slug,
            article: product.article,
            seller_price: value,
        });
        if (state.selected !== product.id || !nodes.detail.classList.contains('is-open')) return;
        var plan = result.plan;
        pendingPriceChange = {
            productId: product.id,
            payload: { preview_id: result.preview_id },
            plan: plan,
        };
        nodes.confirmProduct.textContent = product.store_name + ' · ' + product.article + ' · ' + product.name;
        nodes.confirmTarget.textContent = 'Цена продавца: ' + decimal.format(plan.price.value) + ' ₽';
        nodes.confirmGrid.innerHTML = confirmationRow('Цена без СПП', plan.previous_price.value, plan.price.value, ' ₽');
        if (plan.price.discountBase != null) {
            nodes.confirmGrid.innerHTML += confirmationRow('Зачёркнутая цена', plan.previous_price.discountBase, plan.price.discountBase, ' ₽');
        }
        if (plan.price.minimumForBestseller != null) {
            nodes.confirmGrid.innerHTML += confirmationRow('Минимум для «Бестселлеров»', plan.previous_price.minimumForBestseller, plan.price.minimumForBestseller, ' ₽');
        }
        nodes.confirmWarning.hidden = false;
        nodes.confirmWarning.textContent = 'Изменится общая цена товара в кабинете Яндекс Маркета ' +
            plan.business_id + ' для FBY и FBS. Индивидуальные цены магазинов и цены акций сохраняются. ' +
            'Цены покупателя и с Пэй определяет Маркет: значения в калькуляторе — прогноз. ' +
            'Применение занимает несколько минут; возможен карантин цены.';
        nodes.confirmModal.classList.add('is-open');
        nodes.confirmModal.setAttribute('aria-hidden', 'false');
        nodes.confirmSend.focus();
    }
    async function saveSelectedPrice() {
        if (config.ozonPreview) {
            if (window.OzonPriceSaveUI) window.OzonPriceSaveUI.preview(root);
            return;
        }
        var product = productsById[state.selected];
        if (!product || !canEdit) {
            if (!canEdit) showToast('Нет права изменять цены');
            return;
        }
        if (analyzerCard && (sendingPrice || nodes.savePrice.disabled || pendingPriceChange || !product._detailLoaded)) return;
        var check = ++previewSequence;
        var targetValue = calculatorTargetValue();
        if (targetValue === null || targetValue <= 0) {
            showToast('Укажите целевую цену больше нуля');
            return;
        }
        var payload = {
            data: [
                {
                    store_slug: product.store_slug,
                    article: product.article,
                    target_kind: calculatorTargetKind(),
                    target_price: targetValue,
                },
            ],
        };
        nodes.savePrice.disabled = true;
        nodes.savePrice.textContent = 'Проверяем…';
        try {
            var response = await window.fetch('/api/unit-economics-1c/prices/preview', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
                body: JSON.stringify(payload),
            });
            var result = await response.json();
            if (analyzerCard && (check !== previewSequence || product.id !== state.selected ||
                targetValue !== calculatorTargetValue() || payload.data[0].target_kind !== calculatorTargetKind())) return;
            if (response.status === 403) blockStoreWrites(product);
            var plan = Array.isArray(result.accepted) ? result.accepted[0] : null;
            if (!response.ok || !plan) {
                var previewError =
                    Array.isArray(result.errors) && result.errors.length
                        ? result.errors[0].error
                        : result.error;
                throw new Error(previewError || 'Не удалось рассчитать параметры WB');
            }
            if (cardHost && (plan.product_id !== product.id || plan.article !== product.article ||
                plan.target_kind !== payload.data[0].target_kind || plan.target_price !== targetValue)) {
                throw new Error('Проверка вернула другой товар или цену. Повторите расчёт.');
            }
            openPriceConfirmation(product, payload, plan);
        } catch (error) {
            if (!analyzerCard || check === previewSequence || (product === productsById[state.selected] && !canEdit))
                showToast(error.message || 'Не удалось рассчитать параметры WB', 'error');
        } finally {
            if (!analyzerCard || check === previewSequence) {
                if (cardHost) updateSaveState();
                else {
                    nodes.savePrice.disabled = false;
                    nodes.savePrice.textContent = 'Сохранить цену';
                }
            }
        }
    }
    async function sendConfirmedPrice() {
        if (!pendingPriceChange || sendingPrice) return;
        var pending = pendingPriceChange;
        var product = productsById[pending.productId];
        if (analyzerCard && (!product || !canEdit || state.selected !== pending.productId ||
            pending.payload.data[0].target_price !== calculatorTargetValue() ||
            pending.payload.data[0].target_kind !== calculatorTargetKind())) {
            closePriceConfirmation();
            showToast('Проверьте цену ещё раз', 'error');
            return;
        }
        sendingPrice = true;
        if (cardHost) cardEdited = false;
        nodes.confirmSend.disabled = true;
        nodes.confirmCancel.disabled = true;
        nodes.confirmClose.disabled = true;
        nodes.confirmSend.textContent = 'Ставим в очередь…';
        if (product && !config.yandexEconomics) updateSaveState(product);
        try {
            var response = await window.fetch(priceApi, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
                body: JSON.stringify(pending.payload),
            });
            var result = await response.json();
            if (response.status === 403) blockStoreWrites(product);
            if (!response.ok || !result.job_id)
                throw new Error(result.error || result.detail || 'Не удалось запустить отправку');
            pendingPriceChange = null;
            nodes.confirmModal.classList.remove('is-open');
            nodes.confirmModal.setAttribute('aria-hidden', 'true');
            savePriceJob(result.job_id, pending.productId);
            showToast(config.yandexEconomics
                ? 'Цена передана на отправку в Яндекс Маркет. Ожидаем приёма запроса.'
                : 'Цена отправляется в фоне — можно продолжать работу');
            pollPriceJob(result.job_id);
        } catch (error) {
            showToast(error.message || 'Не удалось передать цену', 'error');
        } finally {
            sendingPrice = false;
            if (cardHost && !canEdit) closePriceConfirmation();
            nodes.confirmSend.disabled = false;
            nodes.confirmCancel.disabled = false;
            nodes.confirmClose.disabled = false;
            nodes.confirmSend.textContent = 'Подтвердить и отправить';
            if (product && !config.yandexEconomics) updateSaveState(product);
        }
    }
    function savePriceJob(jobId, productId) {
        // The dashboard and Analyzer can be open in different tabs of the same session.
        var jobs = readJson(priceJobsKey, pendingPriceJobs);
        if (Array.isArray(jobs)) pendingPriceJobs = jobs;
        pendingPriceJobs = pendingPriceJobs.filter(function (id) { return id !== jobId; });
        if (productId) pendingPriceJobs.push(jobId);
        else delete sentPriceNotifications[jobId];
        if (!placeholderMode) {
            jobProducts = readJson(jobProductsKey, jobProducts);
            if (productId) jobProducts[jobId] = productId;
            else delete jobProducts[jobId];
            writeJson(jobProductsKey, jobProducts);
        }
        writeJson(priceJobsKey, pendingPriceJobs);
        if (cardHost) updateSaveState();
    }
    async function pollPriceJob(jobId) {
        try {
            var response = await window.fetch(
                priceApi + '/jobs/' + encodeURIComponent(jobId),
                {
                    headers: { Accept: 'application/json', 'X-Requested-With': 'fetch' },
                },
            );
            var job = await response.json();
            if (response.status === 404 || response.status === 403) {
                savePriceJob(jobId);
                if (analyzerCard) showToast('Проверка отправки недоступна. Проверьте цену в кабинете WB', 'error');
                if (config.yandexEconomics) showToast('Проверка отправки недоступна. Проверьте цену в кабинете Маркета', 'error');
                return;
            }
            if (!response.ok) throw new Error(job.error || 'Не удалось проверить отправку цены');
            if (job.status === 'queued' || job.status === 'running') {
                if (config.yandexEconomics && job.sent && !sentPriceNotifications[jobId]) {
                    sentPriceNotifications[jobId] = true;
                    showToast('Цена отправлена в Яндекс Маркет. Ожидаем подтверждения применения.');
                }
                window.setTimeout(function () {
                    pollPriceJob(jobId);
                }, 2500);
                return;
            }
            var accepted = job.result?.accepted_product_ids || [jobProducts[jobId]];
            savePriceJob(jobId);
            var refreshed = cardHost
                ? job.status === 'success' && await refreshAnalyzerProduct(accepted)
                : await loadProducts({ silent: true, refreshDetail: true });
            if (job.status === 'success') {
                if (config.yandexEconomics) {
                    var selectedProduct = productsById[state.selected];
                    var detailVersion = detailRequestId;
                    if (selectedProduct && job.result &&
                        selectedProduct.store_slug === job.result.store_slug &&
                        selectedProduct.article === job.result.article && nodes.detail.classList.contains('is-open')) {
                        try {
                            var updated = await window.YandexEconomicsFields.request('economics/' +
                                encodeURIComponent(selectedProduct.store_slug) + '/' + encodeURIComponent(selectedProduct.article));
                            selectedProduct.ym_economics = updated.economics;
                            if (state.selected === selectedProduct.id && detailRequestId === detailVersion)
                                renderDetailProduct(selectedProduct);
                        } catch (error) { refreshed = false; }
                    }
                }
                var appliedMessage = (config.yandexEconomics ? 'Цена отправлена и применена в ' : 'Цена применена в ') +
                    priceDestination + (refreshed
                        ? ', данные сайта обновлены'
                        : '. Обновите страницу, чтобы увидеть свежие данные');
                var priceWarning = job.result && job.result.warning;
                showToast(
                    config.yandexEconomics || analyzerCard
                        ? appliedMessage + (priceWarning ? '. ' + priceWarning : '')
                        : priceWarning || appliedMessage,
                    refreshed ? undefined : 'error',
                );
            } else {
                showToast(job.error || 'Не удалось подтвердить изменение цены в ' + priceDestination, 'error');
            }
        } catch (error) {
            window.setTimeout(function () {
                pollPriceJob(jobId);
            }, 5000);
        }
    }
    async function refreshAnalyzerProduct(accepted) {
        var product = productsById[state.selected];
        var requestId = detailRequestId;
        try {
            var refreshed = await cardHost.refresh();
            if (!product?._detailLoaded || detailRequestId !== requestId || !accepted.includes(product.id)) return refreshed;
            if (savingSettings.has(product.id)) return false;
            var fresh = await readProductDetail(product, detailController?.signal);
            if (detailRequestId !== requestId) return refreshed;
            if (savingSettings.has(product.id) || settingsEdited || pendingPriceChange) return false;
            Object.assign(product, fresh);
            if (!cardEdited) {
                calculatorSessionProductId = null;
                editedPriceKind = 'retail';
            }
            renderDetailProduct(product, true);
            return refreshed;
        } catch {
            return false;
        }
    }
    async function saveSelectedProductSettings() {
        var product = productsById[state.selected];
        if (!product || !canEdit || savingSettings.has(product.id)) return;
        if (cardHost && !product._detailLoaded) return;
        var payload = { article: product.article };
        var valid = true;
        Array.prototype.forEach.call(
            nodes.parameters.querySelectorAll('[data-product-setting]'),
            function (input) {
                var value = Number(input.value);
                if (!Number.isFinite(value) || value < 0 || (cardHost && (!input.value || value > 1000000))) {
                    valid = false;
                    return;
                }
                payload[input.dataset.productSetting] = value;
            },
        );
        if (!valid) {
            showToast('Проверьте значения параметров');
            return;
        }

        var button = nodes.parameters.querySelector('[data-save-product-settings]');
        var stateNode = nodes.parameters.querySelector('[data-product-settings-state]');
        button.disabled = true;
        button.textContent = 'Сохраняем…';
        savingSettings.add(product.id);
        var fields = nodes.parameters.querySelectorAll('[data-product-setting]');
        if (cardHost) fields.forEach(function (field) { field.readOnly = true; });
        try {
            var response = await window.fetch(
                '/api/unit-economics-1c/product-settings/' + encodeURIComponent(product.store_slug),
                {
                    method: 'PUT',
                    headers: {
                        'Content-Type': 'application/json',
                        Accept: 'application/json',
                        'X-Requested-With': 'fetch',
                    },
                    body: JSON.stringify(payload),
                },
            );
            var result = await response.json();
            if (response.status === 403) blockStoreWrites(product);
            if (!response.ok || !result.ok) throw new Error(result.error || 'Не удалось сохранить параметры');
            var saved = result.settings;
            if (cardHost && (saved.store_slug !== product.store_slug || saved.article !== product.article))
                throw new Error('Параметры другого товара не применены. Обновите карточку.');
            product.product_settings = {
                store_slug: saved.store_slug,
                marketplace: saved.marketplace,
                article: saved.article,
                delivery_wb_rub: saved.delivery_wb_rub,
                return_cost_rub: saved.return_cost_rub,
                volume_l: saved.volume_l,
                storage_wb_rub: saved.storage_wb_rub,
                updated_at: saved.updated_at,
                updated_by_user_id: saved.updated_by_user_id,
                updated_by_name: saved.updated_by_name,
            };
            product.details.delivery_wb_rub = saved.delivery_wb_rub;
            product.details.buyout_percent = saved.buyout_percent;
            product.details.return_cost_rub = saved.return_cost_rub;
            product.details.volume_l = saved.volume_l;
            product.details.storage_wb_rub = saved.storage_wb_rub;
            product.details.paid_acceptance_cost = saved.paid_acceptance_cost;
            product.details.delivery_with_returns = saved.delivery_with_returns;
            product.details.logistics = saved.delivery_with_returns;
            if (cardHost) {
                product.details.storage_sum = product.details.storage_days == null || saved.storage_wb_rub == null
                    ? null : saved.storage_wb_rub * product.details.storage_days;
                var refreshed = await cardHost.refresh();
                if (product !== productsById[state.selected]) return;
                settingsEdited = false;
            }
            renderParameters(product);
            if (cardHost) {
                setCalculatorValue('logistics', saved.delivery_with_returns);
                setCalculatorValue('storage', saved.storage_wb_rub);
                setCalculatorValue('storageTotal', product.details.storage_sum);
                rememberCalculatorDraft();
            }
            renderPriceCalculation(product);
            showToast(cardHost && !refreshed
                ? 'Параметры сохранены. Обновите таблицу, чтобы увидеть изменения.'
                : 'Параметры товара сохранены');
        } catch (error) {
            if (cardHost && product !== productsById[state.selected]) return;
            button.disabled = !canEdit;
            button.textContent = 'Сохранить параметры';
            if (stateNode) stateNode.textContent = 'Не удалось сохранить';
            showToast(error.message || 'Не удалось сохранить параметры');
        } finally {
            savingSettings.delete(product.id);
            if (cardHost) fields.forEach(function (field) { field.readOnly = false; });
        }
    }
    // The Analyzer hosts the same WB card without mounting a second report table.
    function attachAnalyzerCard(host) {
        cardHost = host;
        var notes = host.notes;
        notes.classList.remove('drawer');
        notes.classList.add('wb-card-notes');
        notes.querySelector('.drawer-head').hidden = true;
        notes.setAttribute('role', 'tabpanel');
        nodes.detail.querySelector('.ue1c-drawer-body').append(notes);
        nodes.detailLoading.append(id('wb-detail-status').content);
        nodes.detail.querySelector('.ue1c-drawer-body').prepend(id('wb-card-period'));
        host.workspace.append(root);
        id('ue1c-detail-retry').onclick = function () {
            if (state.selected) openDetail(productsById[state.selected]);
        };
        nodes.detail.addEventListener('input', function (event) {
            if (event.target.matches('[data-product-setting]')) settingsEdited = true;
            if (event.target.closest('.ue1c-calculator')) {
                cardEdited = true;
                previewSequence++;
                updateSaveState();
            }
        });
        root.addEventListener('click', function (event) {
            var copy = event.target.closest('[data-copy-value]');
            if (copy && !nodes.gluedProducts.contains(copy)) copyText(copy);
        });
        pendingPriceJobs.slice().forEach(pollPriceJob);
        return {
            open: function (row, showNotes) {
                if (state.selected !== row.id) {
                    closeDetail();
                    var product = {
                        id: row.id, store_slug: row.store_slug, store_name: row.project,
                        article: row.article, name: row.name, image_url: row.image, marketplace: 'WB',
                    };
                    productsById = { [row.id]: product };
                    cardEdited = false;
                    settingsEdited = false;
                    openDetail(product);
                }
                setDetailTab(showNotes ? 'analyzer' : 'economics');
                root.querySelector('[data-detail-tab][aria-selected="true"]').focus({ preventScroll: true });
                nodes.detail.querySelector('.ue1c-drawer-body').scrollTop = 0;
            },
            close: closeDetail,
        };
    }
    function bindChartPreferences() {
        Array.prototype.forEach.call(root.querySelectorAll('[data-chart-series]'), function (input) {
            input.checked = chartPreferences.series.indexOf(input.dataset.chartSeries) !== -1;
        });
        var compareControl = root.querySelector('[data-chart-compare]');
        if (compareControl) compareControl.checked = chartPreferences.compare;
    }
    function bindTableControls() {
        nodes.search.addEventListener('input', function () {
            state.query = nodes.search.value;
            resetPageAndRender(true);
        });
        if (config.ozonPreview) {
            nodes.table._tfAnchorFilter = window.OzonTableLayout.anchorFilter;
            var narrowOzonLayout = window.matchMedia('(max-width: 1050px)');
            root.insertBefore(nodes.detail, nodes.tableWrap.closest('.ue1c-table-card'));
            nodes.detailClose.hidden = true;
            nodes.search.addEventListener('keydown', function (event) {
                if (event.key !== 'Enter' || !nodes.search.value.trim()) return;
                event.preventDefault();
                resetPageAndRender(true);
                if (state.selected && narrowOzonLayout.matches) nodes.detail.scrollIntoView({ block: 'nearest' });
            });
            nodes.tableHead.addEventListener('pointerdown', function (event) {
                var handle = event.target.closest('[data-column-resize]');
                if (!handle || event.button !== 0) return;
                var start = event.clientX;
                var width = handle.closest('th').getBoundingClientRect().width;
                event.preventDefault();
                handle.setPointerCapture(event.pointerId);
                function resize(move) {
                    if (move.pointerId === event.pointerId) resizeOzonColumn(handle, width + move.clientX - start);
                }
                handle.addEventListener('pointermove', resize);
                handle.addEventListener('lostpointercapture', function () {
                    handle.removeEventListener('pointermove', resize);
                    writeJson(columnsKey, columnPreferences);
                }, { once: true });
            });
            nodes.tableHead.addEventListener('keydown', function (event) {
                var handle = event.target.closest('[data-column-resize]');
                if (!handle || !['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
                event.preventDefault();
                var width = handle.closest('th').getBoundingClientRect().width;
                resizeOzonColumn(handle, width + (event.key === 'ArrowLeft' ? -10 : 10));
                writeJson(columnsKey, columnPreferences);
            });
        }
        nodes.store.addEventListener('change', function () {
            state.store = nodes.store.value;
            resetPageAndRender(true);
        });
        nodes.columnsToggle.addEventListener('click', function () {
            var opening = nodes.columnPanel.hidden;
            nodes.columnPanel.hidden = !opening;
            nodes.columnsToggle.setAttribute('aria-expanded', String(opening));
        });
        nodes.columnList.addEventListener('change', function (event) {
            var option = event.target.closest('[data-column-key]');
            if (!option || event.target.type !== 'checkbox') return;
            var key = option.dataset.columnKey;
            columnPreferences.hidden = columnPreferences.hidden.filter(function (item) {
                return item !== key;
            });
            if (!event.target.checked) columnPreferences.hidden.push(key);
            saveColumnPreferences();
        });
        nodes.columnList.addEventListener('click', function (event) {
            var button = event.target.closest('[data-column-move]');
            var option = event.target.closest('[data-column-key]');
            if (!button || !option) return;
            var index = columnPreferences.order.indexOf(option.dataset.columnKey);
            var next = button.dataset.columnMove === 'up' ? index - 1 : index + 1;
            if (index < 0 || next < 0 || next >= columnPreferences.order.length) return;
            var moved = columnPreferences.order.splice(index, 1)[0];
            columnPreferences.order.splice(next, 0, moved);
            saveColumnPreferences();
        });
        nodes.columnList.addEventListener('dragstart', function (event) {
            var option = event.target.closest('[data-column-key]');
            if (!option) return;
            draggedColumnKey = option.dataset.columnKey;
            option.classList.add('is-dragging');
            option.setAttribute('aria-grabbed', 'true');
            if (event.dataTransfer) {
                event.dataTransfer.effectAllowed = 'move';
                event.dataTransfer.setData('text/plain', draggedColumnKey);
            }
        });
        nodes.columnList.addEventListener('dragover', function (event) {
            var option = event.target.closest('[data-column-key]');
            if (!option || !draggedColumnKey || option.dataset.columnKey === draggedColumnKey) return;
            event.preventDefault();
            option.classList.add('is-drag-target');
            if (event.dataTransfer) event.dataTransfer.dropEffect = 'move';
        });
        nodes.columnList.addEventListener('dragleave', function (event) {
            var option = event.target.closest('[data-column-key]');
            if (option) option.classList.remove('is-drag-target');
        });
        nodes.columnList.addEventListener('drop', function (event) {
            var option = event.target.closest('[data-column-key]');
            if (!option || !draggedColumnKey) return;
            event.preventDefault();
            var from = columnPreferences.order.indexOf(draggedColumnKey);
            var to = columnPreferences.order.indexOf(option.dataset.columnKey);
            if (from >= 0 && to >= 0 && from !== to) {
                var moved = columnPreferences.order.splice(from, 1)[0];
                columnPreferences.order.splice(to, 0, moved);
                saveColumnPreferences();
            }
        });
        nodes.columnList.addEventListener('dragend', function () {
            draggedColumnKey = null;
            Array.prototype.forEach.call(
                nodes.columnList.querySelectorAll('.is-dragging, .is-drag-target'),
                function (item) {
                    item.classList.remove('is-dragging', 'is-drag-target');
                    item.setAttribute('aria-grabbed', 'false');
                },
            );
        });
        Array.prototype.forEach.call(root.querySelectorAll('[data-state-filter]'), function (button) {
            button.addEventListener('click', function () {
                state.status = button.dataset.stateFilter;
                Array.prototype.forEach.call(root.querySelectorAll('[data-state-filter]'), function (item) {
                    item.classList.toggle('is-active', item === button);
                });
                resetPageAndRender(true);
            });
        });
        if (config.ozonPreview) {
            setOzonStatus(state.status);
            nodes.ozonProductFilter.hidden = false;
            nodes.ozonProductFilter.addEventListener('change', function () {
                var previousView = ozonStockView(state.status);
                var next = nodes.ozonProductFilter.value;
                setOzonStatus(next);
                if (previousView === ozonStockView(next)) {
                    resetPageAndRender(true);
                } else {
                    closeDetail();
                    loadProducts({ preserveFilters: true });
                }
            });
        }
        nodes.pageSize.addEventListener('change', function () {
            var value = Number(nodes.pageSize.value);
            state.pageSize = [20, 50, 100].indexOf(value) === -1 ? 20 : value;
            resetPageAndRender();
        });
        function reloadForPeriod() {
            if (config.yandexMetrics === true) {
                var url = new URL(window.location.href);
                ['period_days', 'date_from', 'date_to'].forEach(function (key) { url.searchParams.delete(key); });
                if (state.periodMode === 'custom') {
                    url.searchParams.set('date_from', state.periodFrom);
                    url.searchParams.set('date_to', state.periodTo);
                } else url.searchParams.set('period_days', String(state.periodDays));
                window.history.replaceState(null, '', url);
            }
            state.page = 1;
            state.tableFilters = {};
            if (config.ozonPreview) {
                config.initialProductsUrl = null;
                nodes.table._tfFilters = state.tableFilters;
            }
            renderTableHeader();
            if (window.CheckStockTableFilter && typeof window.CheckStockTableFilter.refresh === 'function') {
                window.CheckStockTableFilter.refresh(nodes.table, { applyFilters: !config.ozonPreview });
            }
            loadProducts();
        }
        function markCustomPeriod() {
            editingPeriod = true;
            nodes.periodDays.value = 'custom';
        }
        function applyCustomPeriod() {
            if (!period.from.reportValidity() || !period.to.reportValidity()) return;
            var dateFrom = String(nodes.periodFrom.value || '');
            var dateTo = String(nodes.periodTo.value || '');
            var days = periodDayCount(dateFrom, dateTo);
            if (!dateFrom || !dateTo) {
                showToast('Укажите начало и конец периода', 'error');
                return;
            }
            if (!days || dateFrom > dateTo) {
                showToast('Дата начала должна быть не позже даты окончания', 'error');
                return;
            }
            if (dateTo > state.lastCompleteDay) {
                showToast('Можно выбрать только завершённые дни — не позднее вчера', 'error');
                return;
            }
            if (days > maxPeriodDays) {
                showToast('Период не может превышать ' + maxPeriodDays + ' дней', 'error');
                return;
            }
            state.periodMode = 'custom';
            state.periodDays = days;
            state.periodFrom = dateFrom;
            state.periodTo = dateTo;
            syncPeriodControls();
            reloadForPeriod();
        }
        nodes.periodDays.addEventListener('change', function () {
            if (nodes.periodDays.value === 'custom') {
                markCustomPeriod();
                return;
            }
            var value = Number(nodes.periodDays.value);
            state.periodMode = 'preset';
            state.periodDays = [7, 14, 30].indexOf(value) !== -1 ? value : 7;
            state.periodTo = state.lastCompleteDay;
            state.periodFrom = shiftIsoDay(state.periodTo, 1 - state.periodDays);
            syncPeriodControls();
            reloadForPeriod();
        });
        period.from.addEventListener('input', markCustomPeriod);
        period.to.addEventListener('input', markCustomPeriod);
        nodes.periodApply.addEventListener('click', applyCustomPeriod);
        [period.from, period.to].forEach(function (input) {
            input.addEventListener('keydown', function (event) {
                if (event.key !== 'Enter') return;
                event.preventDefault();
                applyCustomPeriod();
            });
        });
        nodes.pagePrev.addEventListener('click', function () {
            if (state.page <= 1) return;
            state.page -= 1;
            renderPage();
        });
        nodes.pageNext.addEventListener('click', function () {
            state.page += 1;
            renderPage();
        });
        nodes.pageNumbers.addEventListener('click', function (event) {
            var button = event.target.closest('[data-page]');
            if (!button) return;
            state.page = Number(button.dataset.page) || 1;
            renderPage();
        });
        nodes.productsRetry.addEventListener('click', () => loadProducts(failedOzonLoad));
        nodes.rows.addEventListener('click', function (event) {
            var copy = event.target.closest('[data-copy-value]');
            if (copy) {
                copyText(copy);
                return;
            }
            var opener = event.target.closest('[data-product-open]');
            if (opener && productsById[opener.dataset.productOpen]) {
                openDetail(productsById[opener.dataset.productOpen]);
                if (config.ozonPreview && narrowOzonLayout.matches) nodes.detail.scrollIntoView({ block: 'nearest' });
            }
        });
        nodes.rows.addEventListener('keydown', function (event) {
            var field = event.target.closest('[data-comment-id]');
            if (!field || event.key !== 'Enter' || event.shiftKey) return;
            event.preventDefault();
            field.blur();
        });
        nodes.rows.addEventListener('input', function (event) {
            var field = event.target.closest('[data-comment-id]');
            var product = field && productsById[field.dataset.commentId];
            if (product) comments.edit(product, field.value);
        });
        nodes.rows.addEventListener('focusout', async function (event) {
            var field = event.target.closest('[data-comment-id]');
            var product = field && productsById[field.dataset.commentId];
            if (!product || field.disabled || restoringComment) return;
            try {
                var text = await comments.save(product, field.value);
                var current = nodes.rows.querySelector('[data-comment-id="' + CSS.escape(product.id) + '"]');
                if (current && document.activeElement !== current) current.value = comments.text(product);
                if (text === null) return;
                showToast('Комментарий сохранён');
                if ((state.query || state.tableFilters[1] || state.sortColumn === 1) &&
                    !nodes.rows.contains(document.activeElement)) renderPage();
            } catch {
                showToast('Не удалось сохранить комментарий. Повторите попытку.', 'error');
            }
        });
    }
    if (!analyzerCard) bindTableControls();
    nodes.gluedProducts.addEventListener('click', async function (event) {
        var copy = event.target.closest('[data-copy-value]');
        if (copy) {
            copyText(copy);
            return;
        }
        var opener = event.target.closest('[data-glued-product-open]');
        if (!opener) return;
        var productId = opener.dataset.gluedProductOpen;
        if (cardHost) {
            if (!cardHost.related(productId)) showToast('Связанный товар недоступен', 'error');
            return;
        }
        var product = productsById[productId];
        if (config.ozonPreview && state.status !== 'all' && (!product || !matchesStatus(product))) {
            setOzonStatus('all');
            if (!await loadProducts({ selectFirst: false })) return;
            product = productsById[productId];
        }
        if (!product) {
            showToast('Не удалось найти связанный товар в таблице', 'error');
            return;
        }
        locateProductInTable(product);
    });
    function requestClose() {
        if (nodes.confirmModal.classList.contains('is-open')) closePriceConfirmation();
        else if (cardHost) cardHost.close();
        else closeDetail();
    }
    nodes.detailClose.addEventListener('click', requestClose);
    nodes.overlay.addEventListener('click', requestClose);
    if (analyzerCard) nodes.detail.querySelector('.ue1c-drawer-tabs').append(id('wb-analyzer-tab').content);
    Array.prototype.forEach.call(root.querySelectorAll('[data-detail-tab]'), function (button) {
        button.addEventListener('click', function () {
            setDetailTab(button.dataset.detailTab);
        });
    });
    Array.prototype.forEach.call(nodes.calculatorInputs, function (input) {
        input.addEventListener('input', function () {
            if (config.ozonPreview) return;
            var product = productsById[state.selected];
            if (!product) return;
            var source = input.dataset.calculatorInput;
            if (
                input === nodes.priceInput ||
                input === nodes.sppPriceInput ||
                input === nodes.walletPriceInput
            ) {
                editedPriceKind = source;
                if (nodes.calculatorMode.checked) syncDetailedCalculatorInputs(product, source);
                else {
                    syncLinkedPriceInputs(product, editedPriceKind);
                    syncCompactCalculatorInputs(product);
                    syncDetailedCalculatorInputs(product, source);
                }
                updateSaveState(product);
            } else if (nodes.calculatorMode.checked) {
                syncDetailedCalculatorInputs(product, source);
                if (source === 'spp') editedPriceKind = 'client';
                else if (source === 'walletPercent') editedPriceKind = 'wallet';
                if (source === 'spp' || source === 'walletPercent') updateSaveState(product);
            } else if (source === 'drr' || source === 'buyoutPercent') {
                syncDetailedCalculatorInputs(product, source);
            }
            renderPriceCalculation(product);
            rememberCalculatorDraft();
        });
    });
    nodes.subjectSelect.addEventListener('change', function () {
        if (config.ozonPreview) return;
        var product = productsById[state.selected];
        var selectedSubject = String(nodes.subjectSelect.value || '')
            .trim()
            .toLocaleLowerCase('ru-RU');
        var subject = subjectCommissions.find(function (item) {
            return (
                String(item.category || '')
                    .trim()
                    .toLocaleLowerCase('ru-RU') === selectedSubject
            );
        });
        if (
            !subject &&
            product &&
            String((product.details && product.details.subject) || '')
                .trim()
                .toLocaleLowerCase('ru-RU') === selectedSubject
        ) {
            subject = {
                category: product.details.subject,
                commission_percent: product.details.subject_commission_percent,
            };
        }
        if (!product || !subject) return;
        nodes.subjectSelect.value = subject.category;
        var subjectCommission = finite(subject.commission_percent, 0);
        var extra = finite(product.details && product.details.wb_extra_tariff_percent, 0);
        setCalculatorValue('commission', subjectCommission + extra);
        syncDetailedCalculatorInputs(product, 'commission');
        renderPriceCalculation(product);
        rememberCalculatorDraft();
    });
    nodes.subjectSelect.addEventListener('input', rememberCalculatorDraft);
    [nodes.priceInput, nodes.sppPriceInput, nodes.walletPriceInput].forEach(function (input) {
        input.addEventListener('keydown', function (event) {
            if (event.key !== 'Enter') return;
            event.preventDefault();
            saveSelectedPrice();
        });
    });
    nodes.calculatorMode.addEventListener('change', function () {
        nodes.calculatorFields.classList.toggle('is-expanded', nodes.calculatorMode.checked);
    });
    nodes.breakEven.addEventListener('click', function () {
        if (config.ozonPreview) return window.OzonCalculatorUI.breakEven(root);
        var product = productsById[state.selected];
        if (!product) return;
        var result = breakEvenPrice(product, calculatorValues());
        if (result === null) {
            showToast('Недостаточно реальных данных для расчёта цены без убытка');
            return;
        }
        if (cardHost) {
            cardEdited = true;
            previewSequence++;
        }
        nodes.priceInput.value = String(result.retail);
        editedPriceKind = 'retail';
        if (nodes.calculatorMode.checked) syncDetailedCalculatorInputs(product, editedPriceKind);
        else {
            syncLinkedPriceInputs(product, editedPriceKind);
            syncCompactCalculatorInputs(product);
            syncDetailedCalculatorInputs(product, editedPriceKind);
        }
        updateSaveState(product);
        renderPriceCalculation(product);
        rememberCalculatorDraft();
    });
    nodes.calculatorReset.addEventListener('click', function () {
        var product = config.ozonPreview ? visibleOzonDetail : productsById[state.selected];
        if (!product || (config.ozonPreview && product.id !== state.selected)) return;
        if (config.ozonPreview && window.OzonPricesUI) {
            window.OzonPricesUI.reset(root, product);
            if (window.OzonLogisticsUI) window.OzonLogisticsUI.reset(root, product);
            if (window.OzonCalculatorUI) window.OzonCalculatorUI.reset(root, product);
            if (window.OzonPromotionsUI) window.OzonPromotionsUI.resetPrices(root);
            return;
        }
        clearTargetCalculator();
        if (cardHost) {
            cardEdited = false;
            previewSequence++;
        }
        editedPriceKind = 'retail';
        fillCalculator(product);
        rememberCalculatorDraft();
        updateSaveState(product);
        renderPriceCalculation(product);
        showToast('Параметры возвращены к значениям из базы');
    });
    nodes.savePrice.addEventListener('click', saveSelectedPrice);
    nodes.parameters?.addEventListener('click', function (event) {
        if (event.target.closest('[data-save-product-settings]')) saveSelectedProductSettings();
    });
    nodes.chartWrap.addEventListener('change', function (event) {
        var series = event.target.dataset.chartSeries;
        if (series) {
            chartPreferences.series = chartPreferences.series.filter(function (key) {
                return key !== series;
            });
            if (event.target.checked) chartPreferences.series.push(series);
        } else if (event.target.hasAttribute('data-chart-compare')) {
            chartPreferences.compare = event.target.checked;
        } else return;
        writeJson(chartKey, chartPreferences);
        var product = productsById[state.selected];
        if (product) renderChart(product);
    });
    nodes.chartWrap.addEventListener('mouseleave', hideChartTooltip);
    nodes.confirmClose.addEventListener('click', closePriceConfirmation);
    nodes.confirmCancel.addEventListener('click', closePriceConfirmation);
    nodes.confirmSend.addEventListener('click', sendConfirmedPrice);
    nodes.confirmModal.addEventListener('click', function (event) {
        if (event.target === nodes.confirmModal) closePriceConfirmation();
    });
    document.addEventListener('keydown', function (event) {
        if (event.key !== 'Escape') return;
        if (nodes.confirmModal.classList.contains('is-open')) closePriceConfirmation();
        else if (state.selected && !config.ozonPreview) requestClose();
    });
    bindChartPreferences();
    if (analyzerCard) {
        window.CheckStockAnalyzerCard = attachAnalyzerCard;
        return;
    }
    function refreshProductsIfStale(force) {
        if (document.hidden || state.productsRefreshing) return;
        if (config.ozonPreview) return;
        if (document.activeElement?.matches('[data-comment-id]')) return;
        if (config.yandexMetrics === true && (state.selected ||
            (document.activeElement && root.contains(document.activeElement) &&
             /^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement.tagName)))) return;
        if (!force && Date.now() - lastProductsLoadedAt < AUTO_REFRESH_STALE_MS) return;
        loadProducts({ silent: true, refreshDetail: true });
    }
    document.addEventListener('visibilitychange', function () {
        if (!document.hidden) refreshProductsIfStale(false);
    });
    window.addEventListener('focus', function () {
        refreshProductsIfStale(false);
    });
    window.setInterval(function () {
        refreshProductsIfStale(true);
    }, AUTO_REFRESH_INTERVAL_MS);

    if (placeholderMode) {
        Array.prototype.forEach.call(
            nodes.detail.querySelectorAll('input, select, button:not(.ue1c-close):not(.ue1c-drawer-tab)'),
            function (control) {
                control.disabled = true;
            },
        );
        if (!config.ozonPreview) {
            root.querySelector('[data-detail-tab="params"]').textContent = 'Параметры';
            id('ue1c-panel-params').querySelector('.ue1c-section-head span').textContent = 'данные пока не подключены';
        }
        [nodes.periodDays, nodes.periodFrom, nodes.periodTo, nodes.periodApply].forEach(function (control) {
            if (!config.periodSelection) control.title = 'Выбор периода будет доступен после подключения расчётов';
        });
        Array.prototype.forEach.call(
            root.querySelectorAll('[data-state-filter]:not([data-state-filter="all"])'),
            function (control) {
                if (supportsStateFilter(control.dataset.stateFilter)) return;
                control.title = 'Фильтр будет доступен после подключения расчётов';
            },
        );
    }
    renderStores();
    syncPeriodControls();
    renderTableHeader();
    renderColumnSettings();
    nodes.table._tfAdapter = {
        values: tableFilterValues,
        filter: applyTableFilters,
        sort: applyTableSort,
    };
    renderPage();
    loadProducts().then(function () {
        if (!placeholderMode || config.yandexEconomics) pendingPriceJobs.slice().forEach(pollPriceJob);
    });
})();
