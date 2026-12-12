window.OzonCalculatorHelpContent = (() => {
    'use strict';
    const numbers = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 6 });
    const days = new Intl.DateTimeFormat('ru-RU', { timeZone: 'Europe/Moscow' });
    const moments = new Intl.DateTimeFormat('ru-RU', {
        timeZone: 'Europe/Moscow', dateStyle: 'short', timeStyle: 'short',
    });
    const n = value => value == null || value === '' ? '—' : numbers.format(Number(value));
    const rub = value => n(value) + ' ₽';
    const pct = value => n(value) + '%';
    const lines = (...values) => values.filter(Boolean).join('\n');
    const orderBasis = '((заказано FBO − отменено FBO) × процент выкупа / 100)';
    const orderCost = (expenses, basis, value) => rub(expenses) + ' / ((' + n(basis?.ordered) + ' − ' + n(basis?.cancelled) + ') × ' + n(basis?.buyout_percent) + ' / 100) = ' + rub(value);
    const priceNames = { base_price: 'Предельная цена без акций', seller_price: 'Цена с учётом акции', black_price: 'Цена с СПП', green_price: 'Цена с Кошельком' };
    const priceKeys = Object.keys(priceNames);
    const discountKeys = ['action_discount_percent', 'spp_percent', 'wallet_percent'];
    const discountNames = ['Скидка акции', 'СПП', 'Скидка Кошелька'];
    const missing = 'Не рассчитано: не хватает исходных данных или база не позволяет выполнить расчёт.';

    function date(value, time = false) {
        if (!value) return 'не передана';
        const parsed = new Date(/^\d{4}-\d{2}-\d{2}$/.test(value) ? value + 'T12:00:00+03:00' : value);
        return Number.isNaN(parsed.getTime()) ? 'не передана' : (time ? moments : days).format(parsed) + (time ? ' МСК' : '');
    }

    function stamp(label, value) { return label + ': ' + date(value, true) + '.'; }
    function period(start, end) { return 'Период: ' + date(start) + '–' + date(end) + '.'; }
    function state(source = {}) {
        source = source || {};
        return lines(source.stale && 'Данные устарели.', source.error && 'Последнее обновление завершилось ошибкой.',
            source.state === 'conflict' && 'Источники расходятся; значение не выбрано.',
            source.state === 'partial' && 'Данные периода неполные.',
            source.state === 'missing' && 'Источник ещё не загружен.',
            source.state === 'error' && 'Ошибка загрузки источника.');
    }

    function priceSource(product, key) {
        const source = product.price?.[key] || {};
        const fields = { base_price: 'price.price', seller_price: 'price.marketing_seller_price', black_price: 'website_prices.black_price', green_price: 'website_prices.green_price' };
        return lines(priceNames[key] + ': Ozon Seller API, ' + (source.source || 'метод не передан') + ', поле ' + fields[key] + '.',
            source.scheme && 'Схема: ' + source.scheme + '.', source.action_ids?.length && 'Акции: ' + source.action_ids.join(', ') + '.', state(source));
    }

    function priceDates(product, keys) {
        return keys.map(key => stamp(priceNames[key], product.price?.[key]?.received_at)).join('\n');
    }

    function sheet(product, column) {
        const data = product.details || {};
        return 'Google Sheets, колонка «' + column + '», лист «' + (data.source_sheet_title || 'не передан') + '», строка ' + (data.source_row ?? 'не передана') + '.';
    }

    function buyoutSource(product) {
        const b = product.calculator?.buyout || product.cabinet?.buyout || {};
        return lines('Заказы Ozon FBO + FBS и клиентские возвраты /v1/returns/list. Отбор по исходной дате заказа; товары в пути исключены.',
            b.default_applied && 'Применён выкуп по умолчанию из настроек кабинета. Фактический: ' + pct(b.actual_percent) + '.', state(b));
    }

    function buyoutDates(product) {
        const b = product.calculator?.buyout || product.cabinet?.buyout || {};
        return lines(period(b.period_from, b.period_to), '30 завершённых дней без сегодня.', stamp('Выкуп обновлён', b.observed_at));
    }

    function advertisingDates(product, week, prefix) {
        const c = product.calculator || {};
        return lines(period(week?.period.start, week?.period.end), '7 завершённых дней без сегодня.',
            (!prefix || prefix === 'click') && stamp('Расходы за клики', c.click_updated_at),
            (!prefix || prefix === 'order') && stamp('Расходы за заказы', c.order_updated_at),
            stamp('База заказов', week?.orders_updated_at), buyoutDates(product));
    }

    function advertisingWeekDates(product) {
        const week = product.calculator?.advertising_week;
        return lines(period(week?.period.start, week?.period.end), '7 завершённых дней без сегодня.',
            stamp('Самый ранний снимок рекламы за период', week?.advertising_updated_at),
            stamp('Самое раннее обновление заказов периода', week?.orders_updated_at),
            'Процент выкупа:', buyoutDates(product));
    }

    function finish(data, value, status, manual = false, missingReason = missing) {
        if (manual) data.source = lines('Задано вручную в текущем сценарии.', 'Исходный источник:', data.source);
        if (status) data.calculation = status;
        else if (value == null) data.calculation = lines(data.calculation, missingReason);
        return data;
    }

    function calculator(session, key, title) {
        const v = session.values, p = session.product;
        const prefix = key.split('_')[0];
        const adModified = ['click', 'order'].includes(prefix) &&
            ['drr', 'spend', 'per_unit'].some(field => session.modified.has(prefix + '_' + field));
        const modified = key === 'total_drr' ? Boolean(v.total_drr_manual) : key === 'advertising_amount' ? Boolean(v.advertising_manual || v.total_drr_manual) : session.modified.has(key) || session.modified.has(prefix + '_percent') || session.modified.has(prefix + '_amount') || adModified;
        const d = { title, formula: '', calculation: '', source: '', dates: '', note: '' };
        let missingReason = missing;
        const value = ['margin', 'margin_percent', 'roi'].includes(key) ? v.result?.[key] : v[key];
        if (['acquiring', 'team', 'unallocated'].includes(prefix)) {
            const amountBasis = v[prefix + '_basis'] === 'amount';
            const acquiring = prefix === 'acquiring';
            const cabinetRate = prefix !== 'team';
            const base = acquiring ? v.wallet_price : v.seller_price;
            const priceKey = acquiring ? 'green_price' : 'seller_price';
            const priceLabel = acquiring ? 'цена с Кошельком' : 'цена с учётом акции';
            d.formula = amountBasis ? 'Ставка = сумма / ' + priceLabel + ' × 100.' : 'Сумма = ' + priceLabel + ' × ставка / 100.';
            d.calculation = amountBasis ? rub(v[prefix + '_amount']) + ' / ' + rub(base) + ' × 100 = ' + pct(v[prefix + '_percent'])
                : rub(base) + ' × ' + n(v[prefix + '_percent']) + ' / 100 = ' + rub(v[prefix + '_amount']);
            d.source = lines(cabinetRate ? 'Ставка: настройки кабинета «' + (p.store_name || p.store_slug || 'не указан') + '».' : sheet(p, 'ДРР %'), priceSource(p, priceKey));
            d.dates = lines(cabinetRate ? stamp('Настройки сохранены', session.expensesUpdatedAt) : stamp('Загрузка Sheets', p.details?.source_synced_at), priceDates(p, [priceKey]));
        } else if (['vat', 'usn'].includes(prefix)) {
            const amountBasis = v[prefix + '_basis'] === 'amount';
            if (prefix === 'vat') {
                d.formula = amountBasis ? 'Ставка НДС = сумма НДС / (цена с СПП − сумма НДС) × 100.' : 'НДС = цена с СПП × ставка НДС / (100 + ставка НДС).';
                d.calculation = amountBasis ? rub(v.vat_amount) + ' / (' + rub(v.buyer_price) + ' − ' + rub(v.vat_amount) + ') × 100 = ' + pct(v.vat_percent)
                    : rub(v.buyer_price) + ' × ' + n(v.vat_percent) + ' / (100 + ' + n(v.vat_percent) + ') = ' + rub(v.vat_amount);
            } else {
                d.formula = amountBasis ? 'Ставка УСН = сумма УСН / (цена с СПП − НДС) × 100.' : 'УСН = (цена с СПП − НДС) × ставка УСН / 100.';
                d.calculation = amountBasis ? rub(v.usn_amount) + ' / (' + rub(v.buyer_price) + ' − ' + rub(v.vat_amount) + ') × 100 = ' + pct(v.usn_percent)
                    : '(' + rub(v.buyer_price) + ' − ' + rub(v.vat_amount) + ') × ' + n(v.usn_percent) + ' / 100 = ' + rub(v.usn_amount);
                d.note = v.vat_basis === 'percent' ? 'В базе УСН сервер использует НДС без промежуточного округления; здесь сумма НДС показана до копеек.' : '';
            }
            if (!amountBasis && Number(v[prefix + '_percent']) === 0 && v[prefix + '_percent'] != null) d.calculation = 'Ставка 0% → налог 0 ₽, даже если цена неизвестна.';
            d.source = lines('Ставки: настройки кабинета «' + (p.store_name || p.store_slug || 'не указан') + '».', priceSource(p, 'black_price'));
            d.dates = lines(stamp('Настройки сохранены', session.expensesUpdatedAt), priceDates(p, ['black_price']));
        } else if (['purchase', 'fulfillment'].includes(key)) {
            d.formula = 'Готовый расход на одну штуку; дополнительного расчёта нет.';
            d.calculation = rub(value) + '/шт.';
            d.source = sheet(p, key === 'purchase' ? 'Себес, руб' : 'Проч.затр, руб');
            d.dates = stamp('Загрузка Sheets', p.details?.source_synced_at);
        } else if (key === 'buyout_percent') {
            const b = p.calculator?.buyout || p.cabinet?.buyout || {};
            d.formula = '(Получено − клиентские возвраты) / (получено + отменено после передачи в доставку) × 100.';
            d.calculation = modified ? 'Выкуп задан вручную: ' + pct(value) : b.default_applied ? 'Подстановка из настроек: ' + pct(value) + '; фактический выкуп: ' + pct(b.actual_percent)
                : '(' + n(b.received) + ' − ' + n(b.returned) + ') / (' + n(b.received) + ' + ' + n(b.cancelled) + ') × 100 = ' + pct(value);
            d.source = buyoutSource(p);
            if (!modified && b.unknown_cancelled) d.note = 'При расчёте по подтверждённым исходам исключено ' + n(b.unknown_cancelled) + ' шт. с неизвестным моментом отмены.';
            d.dates = buyoutDates(p);
        } else if (key === 'advertising_amount') {
            const week = v.advertising_week;
            const buyout = p.calculator?.buyout || p.cabinet?.buyout;
            const coverage = lines(
                week?.missing_dates?.length > 0 && 'Нет полных данных за ' + week.missing_dates.map(day => date(day)).join(', ') + '.',
                week?.partial_dates?.length > 0 && 'Неполные или устаревшие данные за ' + week.partial_dates.map(day => date(day)).join(', ') + '.'
            );
            if (!v.advertising_manual && !v.total_drr_manual) {
                missingReason = lines(
                    v.buyout_percent == null && buyout?.unknown_cancelled > 0 && 'Для процента выкупа недостаточно подтверждённых исходов за 30 дней.',
                    coverage,
                    week?.orders_count === 0 && 'За неделю в расчёте осталось 0 заказанных штук.',
                    v.buyout_percent != null && Number(v.buyout_percent) === 0 && 'При выкупе 0% ожидаемое количество выкупленных штук равно нулю.'
                ) || missing;
            }
            d.formula = 'Рекламные расходы за 7 дней / (заказанные штуки после исключения ранних и неуточнённых отмен × выкуп / 100).';
            d.calculation = v.advertising_manual ? 'Задано на одну штуку: ' + rub(value)
                : rub(v.click_spend != null && v.order_spend != null && week?.other_spend != null ? Number(v.click_spend) + Number(v.order_spend) + Number(week.other_spend) : week?.spend) + ' / (' + n(week?.orders_count) + ' × ' + n(v.buyout_percent) + ' / 100) = ' + rub(value);
            d.source = lines('Ozon Performance API: клики, заказы и известные расходы прочих видов рекламы, распределённые на этот товар. Заказы FBO + FBS без отмен до передачи в доставку, по исходной дате заказа в Москве.', buyoutSource(p));
            d.dates = advertisingWeekDates(p);
            d.note = lines('Расходы и заказы берутся за последние 7 завершённых дней независимо от периода таблицы. Правки расходов за клики и заказы пересчитывают рекламу на штуку. Процент выкупа — текущее значение калькулятора.',
                week?.unknown_cancelled > 0 && 'Из недельной базы исключены отмены с неизвестным моментом передачи — ' + n(week.unknown_cancelled) + ' шт.',
                buyout?.unknown_cancelled > 0 && !session.modified.has('buyout_percent') && 'Из исходов для выкупа за 30 дней исключены отмены с неизвестным моментом передачи — ' + n(buyout.unknown_cancelled) + ' шт.',
                (value != null || v.advertising_manual) && coverage,
                week?.other_incomplete && 'В прочей рекламе учтена известная часть; неизвестные категории не считаются подтверждённым нулём.',
                week?.complete && 'Подтверждённый нулевой расход за неделю даёт 0 ₽ даже при нулевом количестве ожидаемых выкупов.');
        } else if (key === 'storage_amount') {
            const source = p.storage || {}, s = source.snapshot;
            const estimate = v.new_product_costs?.storage;
            const report = estimate?.period || s?.period || source.report_period;
            if (estimate) {
                d.formula = 'Расходы на хранение магазина / сумму ожидаемых выкупов по его товарам.';
                d.calculation = rub(estimate.expenses) + ' / ' + n(estimate.expected_units) + ' = ' + rub(value);
                d.source = 'Оценка хранения новинки по полному снимку размещения её магазина.';
            } else {
                d.formula = 'Расходы хранения / ' + orderBasis + '.';
                d.calculation = orderCost(s?.expenses, s?.cost_basis, value);
                d.source = lines('Расходы из последнего успешного отчёта Ozon о размещении. Количество заказанных и отменённых штук FBO и процент выкупа взяты за период этого отчёта.', state(source), state(s), s?.state === 'insufficient' && 'Недостаточно данных для положительного количества ожидаемых выкупов.');
            }
            d.dates = report ? lines(period(report.start, report.end), 'Дата отчёта: ' + date(report.day) + '.') : 'Успешного отчёта о хранении пока нет.';
            if (modified && (!estimate || v.storage_manual)) d.calculation = 'Задано на одну штуку: ' + rub(value);
        } else if (['margin', 'margin_percent', 'roi'].includes(key)) {
            const costs = ['purchase', 'fulfillment', 'commission_amount', 'logistics_amount', 'storage_amount', 'advertising_amount', 'acquiring_amount', 'team_amount', 'unallocated_amount', 'vat_amount', 'usn_amount'];
            d.formula = key === 'roi' ? 'ROI = чистая прибыль на штуку / закупочная стоимость × 100.'
                : 'Цена с учётом акции − закупка − ФФ − комиссия Ozon − логистика − хранение − реклама − эквайринг − комиссия компании − прочее нераспределённое − НДС − УСН.';
            d.calculation = key === 'roi' ? rub(v.result?.margin) + ' / ' + rub(v.purchase) + ' × 100 = ' + pct(value)
                : [v.seller_price, ...costs.map(field => v[field])].map(rub).join(' − ') + ' = ' + rub(value);
            if (key === 'margin_percent') {
                d.formula = 'Доля чистой прибыли = чистая прибыль на штуку / цена с учётом акции × 100.';
                d.calculation = rub(v.result?.margin) + ' / ' + rub(v.seller_price) + ' × 100 = ' + pct(v.result?.margin_percent);
            }
            d.source = 'Серверный расчёт из текущих полей калькулятора. Ручные значения имеют приоритет. Источник каждого расхода показан в подсказке его поля.';
            d.dates = lines(priceDates(p, ['seller_price', 'black_price', 'green_price']), stamp('Загрузка Sheets', p.details?.source_synced_at), stamp('Настройки сохранены', session.expensesUpdatedAt), advertisingWeekDates(p),
                period(p.logistics?.snapshot?.period.start, p.logistics?.snapshot?.period.end), stamp('Логистика', p.logistics?.snapshot?.observed_at), stamp('Хранение', p.storage?.snapshot?.observed_at));
            d.note = lines((v.result?.missing || []).length ? 'Не хватает: ' + v.result.missing.map(field => window.OzonEconomicsUI.marginLabels[field] || field).join(', ') + '.' : '',
                !session.changed && p.current_economics?.calculation?.issues?.filter(field => !['orders_partial', 'advertising_partial'].includes(field)).map(field => window.OzonEconomicsUI.marginLabels[field] || field).join('. '));
            if (key === 'roi') d.note = lines(d.note, 'Введите ROI, чтобы подобрать цену с текущими расходами и скидками. Сервер пересчитает связанные цены и тариф комиссии Ozon. Фактический ROI не ниже заданного; округление цены и смена тарифа комиссии могут дать превышение. Следующая правка расходов пересчитывает ROI обычным способом.');
            else d.note = lines(d.note, 'Введите чистую прибыль в рублях или процентах, чтобы подобрать связанные цены с текущими расходами и скидками. Допустимы отрицательные значения. Подбор выполняется по последнему изменённому полю: сумма прибыли, процент прибыли или ROI. Фактический результат не ниже заданного; округление и смена тарифа комиссии могут дать превышение.');
        } else {
            if (key === 'total_drr') {
                const spend = '(' + rub(v.click_spend) + ' + ' + rub(v.order_spend) + ' + ' + rub(v.other_spend) + ')';
                d.formula = '(Расходы за клики + за заказы + прочая реклама) / (ТО заказов без отмен до доставки × выкуп (%) / 100) × 100%.';
                d.calculation = spend + ' / (' + rub(v.turnover) + ' × ' + n(v.buyout_percent) + ' / 100) × 100 = ' + pct(value);
            } else if (['click', 'order'].includes(prefix) &&
                (key.endsWith('_per_unit') || key.endsWith('_spend') && v[prefix + '_basis'] === 'per_unit')) {
                const units = n(v.advertising_week ? v.advertising_week.net_order_units : v.orders_count) + ' × ' + n(v.buyout_percent) + ' / 100';
                const channel = prefix === 'click' ? 'Расходы за клики' : 'Расходы за заказы';
                if (key.endsWith('_per_unit')) {
                    d.formula = channel + ' / ((заказано за неделю − все отменённые штуки) × выкуп / 100).';
                    d.calculation = rub(v[prefix + '_spend']) + ' / (' + units + ') = ' + rub(value);
                } else {
                    d.formula = channel + ' на штуку × (заказано за неделю − все отменённые штуки) × выкуп / 100.';
                    d.calculation = rub(v[prefix + '_per_unit']) + ' × (' + units + ') = ' + rub(value);
                }
            } else {
                const rateBasis = v[prefix + '_basis'] === 'percent';
                d.formula = rateBasis ? 'Расходы = ДРР (%) / 100 × ТО заказов без отмен до доставки × выкуп (%) / 100.' : 'ДРР (%) = расходы / (ТО заказов без отмен до доставки × выкуп (%) / 100) × 100.';
                d.calculation = rateBasis ? n(v[prefix + '_drr']) + ' / 100 × ' + rub(v.turnover) + ' × ' + n(v.buyout_percent) + ' / 100 = ' + rub(v[prefix + '_spend'])
                    : rub(v[prefix + '_spend']) + ' / (' + rub(v.turnover) + ' × ' + n(v.buyout_percent) + ' / 100) × 100 = ' + pct(v[prefix + '_drr']);
            }
            d.source = lines('Ozon Performance API: клики (CPC), заказы (CPO выбранных товаров, всех товаров и Комбо), прочие виды рекламы. Только расходы, распределённые на этот товар.', buyoutSource(p));
            const week = v.advertising_week;
            d.dates = advertisingDates(p, week, ['click', 'order'].includes(prefix) ? prefix : null);
            d.note = lines(d.note, 'Расходы и ТО после отмен берутся за один период.',
                week?.missing_dates?.length && 'Нет полных данных за ' + week.missing_dates.map(day => date(day)).join(', ') + '.',
                week?.partial_dates?.length && 'Неполные или устаревшие данные за ' + week.partial_dates.map(day => date(day)).join(', ') + '.',
                'Прочая реклама включает известные расходы.',
                (v.other_breakdown || []).some(item => item.stale || item.state !== 'ready' || item.amount == null) && 'В составе прочей рекламы есть неполные или устаревшие данные.');
        }
        if (v.total_drr_manual && ['total_drr', 'advertising_amount'].includes(key)) {
            d.formula = 'Реклама на штуку = цена с учётом акции × общий ДРР с выкупом / 100.';
            d.calculation = rub(v.seller_price) + ' × ' + n(v.total_drr) + ' / 100 = ' + rub(v.advertising_amount);
            d.source = 'Общий ДРР задан вручную в открытой карточке. Выкуп уже учтён в ставке; повторно не применяется.';
            d.dates = priceDates(p, ['seller_price']);
            d.note = 'Ставка сохраняется при изменении цены и подборе ROI. Правка выкупа или составляющих рекламы возвращает расчёт по недельным данным. Правка рекламы на штуку задаёт фиксированную сумму.';
        } else if (key === 'total_drr') d.note = lines(d.note, 'Введите общий ДРР для локального расчёта рекламы на штуку, чистой прибыли и ROI. Ставка применяется к цене с учётом акции.');
        if (session.changed) d.note = lines(d.note, 'Показан текущий сценарий. Даты относятся к исходным данным; правки не сохраняются в Ozon.');
        if (session.settingsError) d.note = lines(d.note, session.settingsError);
        const status = session.error || (session.invalid.size ? 'Проверьте введённые значения.' : session.pending || session.pricePending || !session.initialized ? 'Пересчитываем…' : '');
        return finish(d, value, status, modified || key === 'advertising_amount' && v.advertising_manual, missingReason);
    }

    function adCosts(session, channel, title) {
        const drr = calculator(session, channel + '_drr', title);
        const unit = calculator(session, channel + '_per_unit', title);
        return { ...drr, formula: lines(drr.formula, unit.formula),
            calculation: drr.calculation === unit.calculation ? drr.calculation
                : lines(drr.calculation, unit.calculation, 'Всего за неделю — ' + rub(session.values[channel + '_spend']) + '.') };
    }

    function prices(product, session, key, title) {
        const v = session.values, category = session.category || {};
        const d = { title, formula: '', calculation: '', source: '', dates: '', note: '' };
        let keys = [key], manual = false;
        if (priceKeys.includes(key)) {
            const index = priceKeys.indexOf(key), anchor = priceKeys.indexOf(session.helpPriceAnchor);
            manual = session.helpPriceManual === key;
            if (manual || !session.helpPriceAnchor || !session.helpPriceManual && index <= anchor) {
                d.formula = manual ? 'Опорная цена задана вручную. Остальные цены пересчитываются с сохранением скидок.'
                    : session.helpPriceAnchor ? 'Цена сохранена при изменении скидки ниже по цепочке.' : 'Готовая цена из API Ozon.';
                d.calculation = rub(v[key]);
            } else {
                const backwards = anchor > index;
                const parent = priceKeys[backwards ? index + 1 : index - 1];
                const discount = backwards ? index : index - 1;
                keys = [parent, key];
                d.formula = priceNames[parent] + (backwards ? ' / ' : ' × ') + '(1 − ' + discountNames[discount] + ' / 100).';
                d.calculation = rub(v[parent]) + (backwards ? ' / ' : ' × ') + '(1 − ' + n(v[discountKeys[discount]]) + ' / 100) = ' + rub(v[key]);
                if (backwards && Number(v[discountKeys[discount]]) === 100) d.calculation = 'При скидке 100% обратное деление невозможно; сервер сохраняет предыдущую базу: ' + rub(v[key]);
            }
        } else if (key === 'spp_percent' || key === 'wallet_percent') {
            keys = key === 'spp_percent' ? ['seller_price', 'black_price'] : ['black_price', 'green_price'];
            manual = session.helpDiscounts?.has(key);
            d.formula = '(1 − ' + priceNames[keys[1]] + ' / ' + priceNames[keys[0]] + ') × 100.';
            d.calculation = manual ? 'Скидка задана вручную: ' + pct(v[key]) : '(1 − ' + rub(v[keys[1]]) + ' / ' + rub(v[keys[0]]) + ') × 100 = ' + pct(v[key]);
        } else {
            keys = ['seller_price'];
            manual = v.commission_mode === 'manual';
            const amountBasis = manual && session.helpCommissionBasis === 'commission_amount';
            d.formula = amountBasis ? 'Ставка = комиссия в рублях / цена с учётом акции × 100.' : 'Комиссия = цена с учётом акции × ставка FBO / 100.';
            d.calculation = amountBasis ? rub(v.commission_amount) + ' / ' + rub(v.seller_price) + ' × 100 = ' + pct(v.commission_percent)
                : rub(v.seller_price) + ' × ' + n(v.commission_percent) + ' / 100 = ' + rub(v.commission_amount);
            d.source = lines('Исходная ставка: Ozon /v5/product/info/prices, commissions.sales_percent_fbo.',
                category.selected && 'Категория справочника: ' + category.text + '.',
                category.catalog && 'Справочник: ' + category.catalog.source_url,
                'Автоматический режим: до 100 ₽ — 17%, свыше 100 до 300 ₽ — 23%, с исключениями категории; выше 300 ₽ — обычная ставка товара или выбранной категории.', state(product.commission));
            d.dates = lines(stamp('Ставка из API', product.commission?.received_at), category.catalog && 'Тариф действует с ' + date(category.catalog.effective_from) + '; проверен ' + date(category.catalog.verified_on) + '.');
        }
        d.source = lines(d.source, keys.map(field => priceSource(product, field)).join('\n'));
        d.dates = lines(d.dates, priceDates(product, keys));
        d.note = lines('Вычисления выполняет сервер. Пояснение показывает до 6 знаков; денежный результат округляется до копеек.',
            session.modified && 'Текущий сценарий открытой карточки. Даты относятся к исходным данным.', category.error,
            category.categoryError && 'Категория товара не загружена.');
        return finish(d, v[key], session.helpError || (session.invalid.size ? 'Проверьте введённые значения.' : session.helpPending || !session.initialized ? 'Пересчитываем…' : ''), manual);
    }

    function category(session) {
        const c = session.category || {};
        return { title: 'Категория / тип Ozon', formula: 'Категория и ценовой диапазон определяют тариф комиссии FBO.',
            calculation: c.text || 'Категория не выбрана.',
            source: lines(c.touched ? 'Категория выбрана вручную для сценария.' : 'Категория товара: Ozon /v3/product/info/list и /v1/description-category/tree.', c.catalog?.source_url, c.error, c.categoryError && 'Не удалось загрузить категорию карточки.'),
            dates: lines(stamp('Категория получена', c.identity?.received_at), 'Тариф действует с ' + date(c.catalog?.effective_from) + '; проверен ' + date(c.catalog?.verified_on) + '.'),
            note: 'Выбор не изменяет категорию товара в Ozon.' };
    }

    function logistics(session, key, title) {
        if (session.estimateSource && !['actual', 'modeled'].includes(key)) {
            return estimatedLogistics(session, key, title);
        }
        const s = session.snapshot, c = session.changed;
        const manual = Object.hasOwn(c, key);
        const inputs = session.result?.inputs || s?.inputs || {};
        const get = field => Object.hasOwn(c, field) ? c[field] : field === 'markup' && !s ? 0 : field === 'buyout_percent' ? session.baseBuyout : inputs[field];
        const value = key === 'actual' ? s?.actual_per_unit : key === 'modeled' ? s?.modeled_per_unit
            : key === 'total' ? manual ? c.total : Object.keys(c).length ? session.result?.total : s?.actual_per_unit
            : key === 'volume_l' ? Number(s?.volume_l) > 0 ? s.volume_l : null : get(key);
        const d = { title, formula: '', calculation: '',
            source: lines('Ozon FBO: /v1/finance/accrual/postings, отправления /v3/posting/fbo/list и возвраты /v1/returns/list.', state(session.source), state(s)),
            dates: lines(period(s?.period.start, s?.period.end), '30 завершённых дней без сегодня.', stamp('Снимок логистики', s?.observed_at)), note: '' };
        if (key === 'volume_l') {
            d.formula = 'Объём упаковки = ширина × высота × глубина (мм) / 1 000 000.';
            d.calculation = n(value) + ' л. Исходные размеры отдельно в калькулятор не передаются.';
            d.source = 'Ozon /v4/product/info/attributes, габариты упаковки.';
            d.note = 'Справочный объём из дневного снимка. Логистика рассчитана по начислениям Ozon; объём здесь не редактируется.';
        } else if (key === 'buyout_percent') {
            d.formula = '(Получено − клиентские возвраты) / (получено + отмены после передачи в доставку) × 100.';
            d.calculation = pct(value);
            d.note = 'Общий выкуп товара по FBO и FBS за 30 завершённых дней.';
        } else if (key === 'actual' || key === 'total' && Object.keys(c).every(field => field === 'buyout_percent')) {
            const groups = s?.cohorts, basis = s?.cost_basis;
            const percent = key === 'total' && Object.hasOwn(c, 'buyout_percent') ? c.buyout_percent : basis?.buyout_percent;
            d.formula = 'Доставка и возвраты завершённых отправлений / фактические выкупы этих отправлений + упаковка и забор / ожидаемые выкупы отправлений с этими услугами.';
            if (!groups) {
                d.calculation = 'Для расчёта нужен снимок с детализацией по отправлениям.';
            } else if (!groups.quantities_known || !groups.retained_units) {
                d.calculation = !groups.quantities_known ? 'Количество единиц с начислениями не подтверждено.' : 'В завершённой выборке нет оставленных покупателями единиц.';
            } else if (Number(groups.early_expenses) !== 0 && groups.early_units > 0 && groups.early_units === groups.early_cancelled_units) {
                d.formula = '(Доставка и возвраты завершённых отправлений + упаковка и забор отменённых единиц) / фактические выкупы.';
                d.calculation = '(' + rub(groups.completed_expenses) + ' + ' + rub(groups.early_expenses) + ') / ' + n(groups.retained_units) + ' шт. = ' + rub(value);
            } else if (Number(groups.early_expenses) !== 0 && (!groups.early_units || !(Number(percent) > 0))) {
                d.calculation = 'Для распределения расходов на упаковку и забор недостаточно данных об ожидаемых выкупах.';
            } else {
                d.calculation = lines(
                    'Доставка и возвраты: ' + rub(groups.completed_expenses) + ' / ' + n(groups.retained_units) + ' шт.',
                    Number(groups.early_expenses) === 0 ? 'Упаковка и забор: 0 ₽.'
                        : 'Упаковка и забор: ' + rub(groups.early_expenses) + ' / ((' + n(groups.early_units) + ' − ' + n(groups.early_cancelled_units) + ') × ' + n(percent) + ' / 100).',
                    'Итого на штуку: ' + rub(value)
                );
            }
            d.note = lines('Клиентские возвраты вычтены из полученных штук.',
                groups?.early_units > groups?.early_cancelled_units && Number(groups.early_expenses) !== 0 && Number(percent) > 0
                    && (key === 'total' && Object.hasOwn(c, 'buyout_percent') ? 'Для ранних услуг применён введённый процент выкупа.' : 'Для ранних услуг применён процент выкупа карточки за период снимка.'),
                Number(groups?.pending_delivery_expenses) ? 'Расходы доставки по незавершённым отправлениям исключены: ' + rub(groups.pending_delivery_expenses) + '.' : '');
        } else if (key === 'total' || key === 'modeled') {
            const v = key === 'modeled' ? s?.inputs || {} : { ...inputs, ...c };
            d.formula = '(Туда + наценка) / доля выкупа + (обратно + обработка) × (1 − доля выкупа) / доля выкупа + до места выдачи + прочие. Доля выкупа = выкуп / 100.';
            d.calculation = '(' + rub(v.forward) + ' + ' + rub(v.markup) + ') / (' + n(v.buyout_percent) + ' / 100) + (' + rub(v.reverse) + ' + ' + rub(v.handling) + ') × (1 − ' + n(v.buyout_percent) + ' / 100) / (' + n(v.buyout_percent) + ' / 100) + ' + rub(v.last_mile) + ' + ' + rub(v.extra) + ' = ' + rub(value);
            if (Number(v.buyout_percent) === 100) d.calculation = rub(v.forward) + ' + ' + rub(v.markup) + ' + ' + rub(v.last_mile) + ' + ' + rub(v.extra) + ' = ' + rub(value) + '. При выкупе 100% обратные расходы не требуются.';
            d.note = 'Оценка моделирует обратную перевозку для каждой неоставленной единицы; она может отличаться от фактических начислений.';
        } else if (key === 'markup') {
            d.formula = 'Дополнительная наценка на доставку для сценария. Исходно 0 ₽.';
            d.calculation = rub(value);
        } else {
            const counts = { forward: 'forward_units', reverse: 'reverse_units', handling: 'reverse_units', last_mile: 'retained_units', extra: 'retained_units' };
            const labels = { forward: 'оплаченные единицы туда', reverse: 'оплаченные единицы обратно', handling: 'обратные перевозки', last_mile: 'оставленные покупателями единицы', extra: 'оставленные покупателями единицы' };
            d.formula = 'Сумма начислений этой составляющей / ' + labels[key] + '.';
            const charges = s?.charges.filter(item => item.part === key) || [];
            d.calculation = '(' + (charges.length ? charges.map(item => rub(item.amount)).join(' + ') : s ? '0 ₽' : '—') + ') / ' + n(s?.[counts[key]]) + ' = ' + rub(value);
            if (key === 'handling') d.note = 'Обработка распределяется на обратные перевозки; фиксированные 15 ₽ автоматически не добавляются.';
        }
        if (manual) d.calculation = 'Задано вручную: ' + (key === 'buyout_percent' ? pct(value) : rub(value));
        d.note = lines(d.note, key !== 'volume_l' && session.helpMessage, 'В пояснении до 6 знаков; поле калькулятора показывает до 2 знаков.');
        const reference = ['actual', 'modeled', 'volume_l'].includes(key);
        return finish(d, value,
            !reference && session.helpMessage && !session.result && Object.keys(c).length ? session.helpMessage : '', manual);
    }

    function estimatedLogistics(session, key, title) {
        const source = session.estimateSource;
        const result = session.result;
        const locality = source.locality;
        const known = locality.local + locality.nonlocal_count;
        const share = known ? locality.local / known : null;
        const value = key === 'volume_l' ? source.volume_l : key === 'total' ? result?.total : result?.inputs[key];
        const manual = Object.hasOwn(session.changed, key);
        const usesLocality = key === 'forward' || key === 'total';
        const formulas = {
            volume_l: 'Объём упаковки из габаритов товара в Ozon.',
            forward: 'Локальный тариф × доля локальных отправлений + нелокальный тариф × доля нелокальных.',
            reverse: 'Локальный тариф из таблицы по объёму упаковки и цене продавца с учётом акции.',
            handling: '15 ₽ за обработку возврата в ПВЗ. В расчёте на выкуп начисляется с долей возвратов и невыкупов.',
            last_mile: 'Оценка 25 ₽ за доставку до места выдачи на один выкуп.',
            buyout_percent: 'Общий процент выкупа для рекламы и логистики.',
            total: '(Туда + наценка) / доля выкупа + (обратно + обработка) × (1 − доля выкупа) / доля выкупа + до места выдачи + прочие.',
        };
        const calculation = manual && key !== 'volume_l'
            ? 'Задано вручную: ' + (key === 'buyout_percent' ? pct(session.changed[key]) : rub(session.changed[key]))
            : key === 'forward' && share !== null && result?.local_tariff != null
            ? rub(result.local_tariff) + ' × ' + pct(share * 100) + ' + ' + rub(result.nonlocal_tariff) + ' × ' + pct((1 - share) * 100) + ' = ' + rub(value)
            : key === 'volume_l' ? n(value) + ' л' : key === 'buyout_percent' ? pct(value) : rub(value);
        return finish({
            title, formula: formulas[key] || '', calculation,
            source: usesLocality ? 'Тарифная таблица и отправления FBO магазина с известным маршрутом.' : 'Тарифная оценка для новинки.',
            dates: usesLocality ? period(locality.period.start, locality.period.end) : '',
            note: lines(result?.upper_l != null && 'Верхняя граница объёма: ' + n(result.upper_l) + ' л.',
                result?.up_to_price_limit != null && 'Цена продавца ' + (result.up_to_price_limit ? 'до ' + rub(result.price_limit) + ' включительно.' : 'выше ' + rub(result.price_limit) + '.'),
                key === 'reverse' && 'Доли местных и дальних отправлений применяются к расчёту «Туда».',
                usesLocality && locality.covered_days < 30 && 'Подтверждены ' + locality.covered_days + ' из 30 дней.',
                usesLocality && locality.unknown > 0 && 'Отправлений без известного маршрута: ' + locality.unknown + '.'),
        }, value, value == null ? session.helpMessage : '', manual);
    }

    return { calculator, adCosts, prices, category, logistics };
})();
