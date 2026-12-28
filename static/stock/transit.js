(function () {
    'use strict';

    var panel = document.querySelector('[data-stock-transit-panel]');
    if (!panel) return;

    var list = panel.querySelector('[data-stock-transit-list]');
    var status = panel.querySelector('[data-stock-transit-status]');
    var refreshButton = panel.querySelector('[data-stock-transit-refresh]');
    var kindButtons = panel.querySelectorAll('[data-stock-transit-kind]');
    var fboControls = panel.querySelectorAll('[data-stock-transit-fbo-only]');
    var ffControls = panel.querySelectorAll('[data-stock-transit-ff-only]');
    var viewButtons = panel.querySelectorAll('[data-stock-transit-view]');
    var filters = panel.querySelector('[data-stock-transit-filters]');
    var shortageFilter = panel.querySelector('[name="shortage_only"]');
    var filterCount = panel.querySelector('[data-stock-transit-count]');
    var expansionButtons = panel.querySelectorAll('[data-stock-transit-expand]');
    var currentData = null;
    var layout = document.getElementById('store-layout');
    var reopenDialog = document.querySelector('[data-stock-transit-reopen-dialog]');
    var reopenForm = document.querySelector('[data-stock-transit-reopen-form]');
    var reopenReason = document.querySelector('[data-stock-transit-reopen-reason]');
    var reopenDescription = document.querySelector('[data-stock-transit-reopen-description]');
    var reopenQuantity = document.querySelector('[data-stock-transit-reopen-quantity]');
    var reopenEffect = document.querySelector('[data-stock-transit-reopen-effect]');
    var reopenError = document.querySelector('[data-stock-transit-reopen-error]');
    var reopenSubmit = document.querySelector('[data-stock-transit-reopen-submit]');
    var pathParts = window.location.pathname.split('/').filter(Boolean);
    var storeSlug = pathParts[0] === 'stock' ? pathParts[1] : '';
    var requestNumber = 0;
    var loading = false;
    var supplyRefreshPending = false;
    var currentView = 'active';
    var currentKind = 'fbo_shipment';
    var filtersByKind = new Map();
    var supplyExpansion = new Map();
    var supplyTableFilters = new Map();
    var supplyDrafts = new Map();
    var pendingSupplyControls = new Map();
    var supplyRetries = new WeakMap();
    var reopenContext = null;
    var reopenBusy = false;
    var numberFormat = new Intl.NumberFormat('ru-RU');
    var fboErrors = {
        fbo_invalid_fulfillment: 'ФФ не найден. Обновите список и выберите ФФ заново.',
        fbo_fulfillment_required: 'Выберите ФФ и дождитесь проверки остатков.',
        fbo_wms_request_number_required: 'Укажите номер заявки ВМС',
        fbo_fulfillment_locked: 'Поставка уже проведена. Изменить ФФ списания нельзя.',
        fbo_fulfillment_status: 'На текущем этапе выбор ФФ недоступен. Обновите список поставок.',
        fbo_invalid_request: 'Не удалось определить запрос. Обновите страницу и повторите.',
        fbo_request_conflict: 'Данные изменились во время операции. Обновите движения и повторите.',
        fbo_supply_missing: 'Поставка не найдена в текущем снимке.',
        fbo_supply_unconfirmed: 'Статус поставки не подтверждён. Обновите поставки FBO.',
        fbo_invalid_link: 'Состав выбранных отгрузок должен точно совпадать с поставкой.',
        fbo_invalid_return: 'Возврат доступен только после подтверждённой отмены поставки.',
        fbo_manual_disabled: 'FBO закрывается автоматически по статусу поставки маркетплейса.',
    };

    function marketplace() {
        return layout ? layout.getAttribute('data-marketplace') || 'WB' : 'WB';
    }

    function el(tag, className, text) {
        var node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        return node;
    }

    function formatDate(value) {
        if (!value) return '—';
        var date = new Date(value);
        if (Number.isNaN(date.getTime())) return value;
        return new Intl.DateTimeFormat('ru-RU', {
            day: '2-digit',
            month: '2-digit',
            year: 'numeric',
            hour: '2-digit',
            minute: '2-digit',
            timeZone: 'Europe/Moscow',
        }).format(date);
    }

    function message(text, isError) {
        status.textContent = text || '';
        status.classList.toggle('ff-select-status--bad', Boolean(isError));
    }

    function request(url, options) {
        return window.CheckStockMutation.fetch(url, options).then(function (response) {
            return response
                .json()
                .catch(function () {
                    return {};
                })
                .then(function (data) {
                    if (!response.ok || data.ok === false) {
                        if (fboErrors[data.code || data.error]) throw new Error(fboErrors[data.code || data.error]);
                        throw new Error(window.CheckStockOperations.errorMessage(data.code || data.error || data.detail, 'Не удалось выполнить действие'));
                    }
                    return data;
                });
        });
    }

    function reloadStocks() {
        if (window.stockTable && window.stockTable.refresh) window.stockTable.refresh();
    }

    function renderItem(batch, item, canReceive) {
        var row = el('div', 'stock-transit-item' + (canReceive ? '' : ' stock-transit-item--readonly'));
        var identity = el('div', 'stock-transit-item-identity');
        identity.appendChild(el('strong', '', item.name || item.to_article));
        identity.appendChild(el('small', '', 'Арт. ' + item.to_article));
        row.appendChild(identity);

        var quantities = el('div', 'stock-transit-item-quantities');
        quantities.appendChild(el('span', '', 'Отправлено ' + numberFormat.format(item.sent_quantity || 0)));
        quantities.appendChild(el('span', '', 'Принято ' + numberFormat.format(item.received_quantity || 0)));
        if (item.cancelled_quantity > 0) {
            quantities.appendChild(
                el('span', '', 'Возвращено ' + numberFormat.format(item.cancelled_quantity || 0)),
            );
        }
        if (currentView === 'active') {
            quantities.appendChild(
                el('b', '', 'Осталось ' + numberFormat.format(item.remaining_quantity || 0)),
            );
        }
        row.appendChild(quantities);

        if (canReceive && item.remaining_quantity > 0) {
            var input = el('input', 'select-control stock-transit-quantity');
            input.type = 'number';
            input.min = '0';
            input.max = String(item.remaining_quantity);
            input.step = '1';
            input.value = String(item.remaining_quantity);
            input.setAttribute('aria-label', 'Принять количество для артикула ' + item.to_article);
            input.setAttribute('data-transit-item-id', item.id);
            input.setAttribute('data-transit-max', item.remaining_quantity);
            row.appendChild(input);
        }
        return row;
    }

    function statusLabel(value) {
        return (
            {
                in_transit: 'В пути',
                partial: 'Расхождение / частично',
                received: 'Принято',
                cancelled: 'Отменено',
            }[value] || value
        );
    }

    function timelineEvent(className, title, meta, note, details) {
        var event = el('div', 'stock-transit-event stock-transit-event--' + className);
        var marker = el('span', 'stock-transit-event-marker');
        marker.setAttribute('aria-hidden', 'true');
        event.appendChild(marker);
        var content = el('div', 'stock-transit-event-content');
        content.appendChild(el('strong', '', title));
        content.appendChild(el('small', '', meta));
        if (details) content.appendChild(el('span', 'stock-transit-event-details', details));
        if (note) content.appendChild(el('span', 'stock-transit-event-note', note));
        event.appendChild(content);
        return event;
    }

    function receiptDetails(receipt) {
        return (receipt.items || [])
            .map(function (item) {
                return item.article + ' × ' + numberFormat.format(item.quantity || 0);
            })
            .join(', ');
    }

    function renderTimeline(batch) {
        var timeline = el('div', 'stock-transit-timeline');
        timeline.appendChild(
            timelineEvent(
                'sent',
                'Отправлено ' + numberFormat.format(batch.sent_units || 0) + ' ед.',
                formatDate(batch.sent_at) + ' · ' + (batch.sent_by_name || 'пользователь'),
                batch.note || '',
                '',
            ),
        );
        (batch.receipts || []).forEach(function (receipt) {
            timeline.appendChild(
                timelineEvent(
                    'received',
                    'Принято ' + numberFormat.format(receipt.received_units || 0) + ' ед.',
                    formatDate(receipt.received_at) + ' · ' + (receipt.user_name || 'пользователь'),
                    receipt.note || '',
                    receiptDetails(receipt),
                ),
            );
        });
        if (batch.status === 'cancelled') {
            timeline.appendChild(
                timelineEvent(
                    'cancelled',
                    'Возвращено на исходный ФФ ' + numberFormat.format(batch.cancelled_units || 0) + ' ед.',
                    formatDate(batch.cancelled_at) + ' · ' + (batch.cancelled_by_name || 'пользователь'),
                    batch.cancellation_reason || '',
                    '',
                ),
            );
        }
        return timeline;
    }

    function receive(batch, card, button) {
        var items = [];
        card.querySelectorAll('[data-transit-item-id]').forEach(function (input) {
            var quantity = Number(input.value);
            var maximum = Number(input.getAttribute('data-transit-max'));
            if (!Number.isInteger(quantity) || quantity < 0 || quantity > maximum) {
                input.classList.add('input-error');
                return;
            }
            input.classList.remove('input-error');
            if (quantity > 0) {
                items.push({
                    item_id: Number(input.getAttribute('data-transit-item-id')),
                    quantity: quantity,
                });
            }
        });
        if (card.querySelector('.input-error')) {
            message('Проверьте количество принимаемого товара', true);
            return;
        }
        if (!items.length) {
            message('Укажите хотя бы одну принимаемую единицу', true);
            return;
        }
        var note = card.querySelector('[data-transit-receive-note]');
        button.disabled = true;
        message('Принимаем партию №' + batch.id + '...', false);
        request('/stock/' + storeSlug + '/transfers/' + batch.id + '/receive', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
            body: JSON.stringify({ items: items, note: note ? note.value.trim() : '' }),
        })
            .then(function (data) {
                message(
                    data.status === 'received'
                        ? 'Партия принята полностью'
                        : 'Часть партии принята, остаток отмечен как расхождение',
                    false,
                );
                reloadStocks();
                return refresh();
            })
            .catch(function (error) {
                message('Ошибка: ' + error.message, true);
            })
            .finally(function () {
                button.disabled = false;
            });
    }

    function cancel(batch, card, button) {
        var reasonInput = card.querySelector('[data-transit-cancel-reason]');
        var reason = reasonInput ? reasonInput.value.trim() : '';
        if (!reason) {
            message('Для отмены обязательно укажите причину', true);
            if (reasonInput) reasonInput.focus();
            return;
        }
        if (!window.confirm('Отменить остаток партии №' + batch.id + ' и вернуть его на исходный ФФ?'))
            return;
        button.disabled = true;
        message('Отменяем остаток партии №' + batch.id + '...', false);
        request('/stock/' + storeSlug + '/transfers/' + batch.id + '/cancel', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
            body: JSON.stringify({ reason: reason }),
        })
            .then(function () {
                message('Непринятый остаток возвращён на исходный ФФ', false);
                reloadStocks();
                return refresh();
            })
            .catch(function (error) {
                message('Ошибка: ' + error.message, true);
            })
            .finally(function () {
                button.disabled = false;
            });
    }

    function showReopenError(text) {
        if (!reopenError) return;
        reopenError.textContent = text || '';
        reopenError.hidden = !text;
    }

    function openReopenForm(batch, button) {
        if (
            !reopenDialog ||
            !reopenForm ||
            !reopenReason ||
            !reopenDescription ||
            !reopenQuantity ||
            !reopenSubmit
        ) {
            message('Не удалось открыть форму возврата приёмки', true);
            return;
        }
        reopenContext = { batch: batch, button: button };
        reopenForm.reset();
        showReopenError('');
        reopenDescription.textContent =
            'Партия №' +
            batch.id +
            ' вернётся в статус «В пути». ' +
            batch.to_fulfillment +
            ' · ' +
            batch.to_marketplace;
        reopenQuantity.textContent = numberFormat.format(batch.received_units || 0) + ' ед.';
        if (reopenEffect) {
            reopenEffect.textContent =
                batch.kind === 'fbo_shipment'
                    ? 'Вернётся в путь без изменения остатков ФФ и FBO'
                    : 'Со склада назначения будет снято';
        }
        reopenDialog.showModal();
        window.setTimeout(function () {
            reopenReason.focus();
        }, 0);
    }

    function submitReopenForm(event) {
        event.preventDefault();
        if (!reopenContext || reopenBusy) return;
        var reason = reopenReason.value.trim();
        if (!reason) {
            showReopenError('Укажите причину возврата приёмки в путь');
            reopenReason.focus();
            return;
        }

        var context = reopenContext;
        reopenBusy = true;
        context.button.disabled = true;
        reopenSubmit.disabled = true;
        reopenReason.disabled = true;
        showReopenError('');
        message('Возвращаем приёмку партии №' + context.batch.id + ' в путь...', false);
        request('/stock/' + storeSlug + '/transfers/' + context.batch.id + '/reopen', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
            body: JSON.stringify({ reason: reason }),
        })
            .then(function () {
                reopenBusy = false;
                reopenDialog.close();
                message('Приёмка отменена, товар снова числится в пути', false);
                reloadStocks();
                return refresh();
            })
            .catch(function (error) {
                showReopenError(error.message);
                message('Ошибка: ' + error.message, true);
            })
            .finally(function () {
                reopenBusy = false;
                context.button.disabled = false;
                reopenSubmit.disabled = false;
                reopenReason.disabled = false;
            });
    }

    function renderBatch(batch) {
        var card = el('article', 'stock-transit-card');
        var head = el('div', 'stock-transit-card-head');
        var title = el('div');
        var isFbo = batch.kind === 'fbo_shipment';
        title.appendChild(
            el('strong', '', (isFbo ? 'Отгрузка на FBO' : 'Перемещение между ФФ') + ' · партия №' + batch.id),
        );
        title.appendChild(
            el('small', '', formatDate(batch.sent_at) + ' · ' + (batch.sent_by_name || 'пользователь')),
        );
        head.appendChild(title);
        head.appendChild(
            el('span', 'stock-transit-state stock-transit-state--' + batch.status, statusLabel(batch.status)),
        );
        card.appendChild(head);
        card.appendChild(
            el(
                'div',
                'stock-transit-route',
                batch.from_fulfillment +
                    ' · ' +
                    batch.from_marketplace +
                    ' → ' +
                    batch.to_fulfillment +
                    ' · ' +
                    batch.to_marketplace,
            ),
        );
        if (batch.note && currentView === 'active')
            card.appendChild(el('p', 'stock-transit-note', batch.note));
        if (isFbo) {
            card.appendChild(
                el(
                    'p',
                    'stock-transit-note',
                    'Ранее созданная отгрузка. Свяжите её с поставкой маркетплейса, чтобы статус обновлялся автоматически.',
                ),
            );
        }

        var summary = el('div', 'stock-transit-summary');
        summary.appendChild(el('span', '', 'Отправлено: ' + numberFormat.format(batch.sent_units || 0)));
        summary.appendChild(el('span', '', 'Принято: ' + numberFormat.format(batch.received_units || 0)));
        if (batch.cancelled_units > 0) {
            summary.appendChild(
                el('span', '', 'Возвращено: ' + numberFormat.format(batch.cancelled_units || 0)),
            );
        }
        summary.appendChild(
            el(
                'b',
                '',
                currentView === 'active'
                    ? 'В пути: ' + numberFormat.format(batch.remaining_units || 0)
                    : batch.status === 'received'
                      ? 'Закрыто: принято полностью'
                      : 'Закрыто: остаток возвращён',
            ),
        );
        card.appendChild(summary);

        if (currentView === 'history') card.appendChild(renderTimeline(batch));

        var items = el('div', 'stock-transit-items');
        (batch.items || []).forEach(function (item) {
            if (currentView === 'history' || item.remaining_quantity > 0 || item.received_quantity > 0) {
                items.appendChild(renderItem(batch, item, batch.can_receive));
            }
        });
        card.appendChild(items);

        if (batch.can_receive) {
            var receiveActions = el('div', 'stock-transit-actions');
            var note = el('input', 'select-control');
            note.type = 'text';
            note.maxLength = 200;
            note.placeholder = 'Примечание к приёмке (необязательно)';
            note.setAttribute('data-transit-receive-note', '');
            var receiveButton = el('button', 'btn-primary', 'Принять указанное');
            receiveButton.type = 'button';
            receiveButton.addEventListener('click', function () {
                receive(batch, card, receiveButton);
            });
            receiveActions.appendChild(note);
            receiveActions.appendChild(receiveButton);
            card.appendChild(receiveActions);
        }

        if (batch.can_reopen) {
            var reopenActions = el(
                'div',
                'stock-transit-actions stock-transit-actions--cancel stock-transit-actions--reopen',
            );
            var reopenButton = el('button', 'btn-secondary stock-transit-cancel', 'Вернуть приёмку в путь');
            reopenButton.type = 'button';
            reopenButton.addEventListener('click', function () {
                openReopenForm(batch, reopenButton);
            });
            reopenActions.appendChild(reopenButton);
            card.appendChild(reopenActions);
        }

        if (batch.can_cancel) {
            var cancelActions = el('div', 'stock-transit-actions stock-transit-actions--cancel');
            var reason = el('input', 'select-control');
            reason.type = 'text';
            reason.maxLength = 200;
            reason.placeholder = 'Причина отмены обязательна';
            reason.setAttribute('data-transit-cancel-reason', '');
            var cancelButton = el('button', 'btn-secondary stock-transit-cancel', 'Отменить остаток');
            cancelButton.type = 'button';
            cancelButton.addEventListener('click', function () {
                cancel(batch, card, cancelButton);
            });
            cancelActions.appendChild(reason);
            cancelActions.appendChild(cancelButton);
            card.appendChild(cancelActions);
        }
        return card;
    }

    function disableSupplyControls(key, root) {
        var controls = root.querySelectorAll(
            ':is(.stock-fbo-fulfillment, .stock-fbo-alert) :is(select, input, button):enabled'
        );
        pendingSupplyControls.set(key, controls);
        controls.forEach(function (control) { control.disabled = true; });
    }

    function supplyNotice(action, result) {
        if (action === 'select_fulfillment' && result.fulfillment) {
            return { text: 'ФФ и номер заявки ВМС сохранены.', error: false };
        }
        if (result.shortages.length) {
            return { text: 'Остатков на выбранном ФФ не хватает. Подробности — внутри поставки.', error: true };
        }
        if (action === 'select_fulfillment') return { text: 'ФФ и номер заявки ВМС сброшены.', error: false };
        if (result.issue) return { text: 'Поставка не проведена. Проверьте сообщение внутри.', error: true };
        return { text: 'Движение поставки обновлено.', error: false };
    }

    function supplyUrl(supply, mp) {
        return '/stock/' + storeSlug + '/fbo-stock?supply=' +
            encodeURIComponent(supply.key) + '&mp=' + encodeURIComponent(mp);
    }

    function supplyBody(supply, mp, change) {
        return JSON.stringify({ marketplace: mp, supply_key: supply.key,
            action: change.action, batch_ids: change.batch_ids || [],
            fulfillment: change.fulfillment, wms_request_number: change.wms_request_number });
    }

    async function prepareSupplyRetry(movement, mp, fulfillments) {
        var supply = movement.supply;
        var url = supplyUrl(supply, mp);
        var mutation = window.CheckStockMutation;
        if (!mutation.hasPending(url)) return;
        var clear = { action: 'select_fulfillment', fulfillment: '', wms_request_number: '' };
        if (await mutation.matchesPendingJson(url, supplyBody(supply, mp, clear))) {
            supplyRetries.set(movement, clear);
            return;
        }
        var sources = new Set([movement.fulfillment, movement.checked_fulfillment].concat(fulfillments));
        for (var source of sources) {
            if (!source) continue;
            var post = { action: 'post', fulfillment: source };
            if (await mutation.matchesPendingJson(url, supplyBody(supply, mp, post))) {
                supplyRetries.set(movement, post);
                return;
            }
        }
        supplyRetries.set(movement, null);
    }

    async function supplyAction(movement, button, change) {
        var mp = marketplace();
        var key = supplyIdentity(movement.supply);
        if (pendingSupplyControls.has(key)) return;
        disableSupplyControls(key, button.closest('.stock-fbo-card'));
        var action = change.action;
        var result;
        try {
            var data = await request(supplyUrl(movement.supply, mp), {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
                body: supplyBody(movement.supply, mp, change),
                pendingOnly: supplyRetries.has(movement),
            });
            result = data.movement;
        } catch (error) {
            pendingSupplyControls.get(key).forEach(function (control) { control.disabled = false; });
            if (currentKind === 'fbo_shipment' && mp === marketplace()) {
                var row = currentData && currentData.fbo.movements.find(function (item) {
                    return item.supply.key === movement.supply.key;
                });
                if (row && supplyRetries.has(row) && !window.CheckStockMutation.hasPending(supplyUrl(row.supply, mp))) {
                    supplyRetries.delete(row);
                    var card = Array.from(list.querySelectorAll('[data-fbo-supply-key]')).find(function (node) {
                        return node.dataset.fboSupplyKey === key;
                    });
                    var section = card && card.querySelector('.stock-fbo-fulfillment');
                    if (section) section.replaceWith(renderFulfillment(row));
                }
                message(error.message, true);
            }
            return;
        } finally {
            pendingSupplyControls.delete(key);
        }
        supplyDrafts.delete(key);
        if (action !== 'select_fulfillment') reloadStocks();
        if (currentKind !== 'fbo_shipment' || mp !== marketplace()) return;
        if (currentData) {
            currentData.fbo.movements = currentData.fbo.movements.map(function (row) {
                return row.supply.key === movement.supply.key ? result : row;
            });
            renderFiltered();
        }
        var notice = supplyNotice(action, result);
        message(notice.text, notice.error);
        await refresh(notice.text);
    }

    function supplyIdentity(supply) {
        return storeSlug + '|' + marketplace() + '|' + supply.key;
    }

    function renderFulfillment(movement) {
        var section = el('div', 'stock-fbo-fulfillment');
        var supply = movement.supply;
        var key = supplyIdentity(supply);
        var retry = supplyRetries.get(movement);
        var pending = supplyRetries.has(movement);
        var post;
        if (movement.can_post && !retry) {
            post = el('button', 'btn-primary', 'Провести');
            post.type = 'button';
            post.addEventListener('click', function () {
                supplyAction(movement, post, { action: 'post', fulfillment: movement.fulfillment });
            });
        }
        if (movement.can_select_fulfillment) {
            var draft = supplyDrafts.get(key) || movement;
            var label = el('label');
            label.appendChild(el('span', '', 'ФФ для поставки №' + (supply.number || supply.supply_id)));
            var select = el('select');
            var empty = el('option', '', 'Выберите ФФ');
            empty.value = '';
            select.appendChild(empty);
            var fulfillments = currentData ? currentData.fbo.fulfillments || [] : [];
            fulfillments.forEach(function (name) {
                var option = el('option', '', name);
                option.value = name;
                select.appendChild(option);
            });
            if (draft.fulfillment && !fulfillments.includes(draft.fulfillment)) {
                var previous = el('option', '', draft.fulfillment);
                previous.disabled = true;
                select.appendChild(previous);
            }
            select.value = draft.fulfillment || '';
            label.appendChild(select);
            section.appendChild(label);
            var numberLabel = el('label');
            numberLabel.appendChild(el('span', '', 'Номер заявки ВМС *'));
            var number = el('input');
            number.type = 'text';
            number.autocomplete = 'off';
            number.value = draft.wms_request_number || '';
            numberLabel.appendChild(number);
            section.appendChild(numberLabel);
            var save = el('button', 'btn-primary', 'Сохранить');
            save.type = 'button';
            section.appendChild(save);
            var hint = el('p', 'stock-fbo-choice-hint');
            hint.setAttribute('role', 'status');
            function clearing() {
                return movement.fulfillment && !select.value;
            }
            function updateChoice() {
                var changed = select.value !== movement.fulfillment || number.value !== (movement.wms_request_number || '');
                if (changed) supplyDrafts.set(key, { fulfillment: select.value, wms_request_number: number.value });
                else supplyDrafts.delete(key);
                if (post) post.disabled = changed || pending;
                save.disabled = !select.value && !number.value && !movement.fulfillment;
                number.required = !clearing();
                hint.textContent = clearing() ? 'При сохранении будут сброшены и ФФ, и номер заявки ВМС.' : '';
                if (pending && !retry && !pendingSupplyControls.has(key) && movement.issue !== 'legacy_review') {
                    hint.textContent = 'Результат сохранения неизвестен. Укажите прежние ФФ и номер заявки ВМС и нажмите «Сохранить».';
                }
                hint.classList.remove('ff-select-status--bad');
            }
            select.addEventListener('change', updateChoice);
            number.addEventListener('input', updateChoice);
            save.addEventListener('click', function () {
                var value = clearing() ? '' : number.value.trim();
                if (!clearing() && (!select.value || !value)) {
                    hint.textContent = !select.value ? 'Выберите ФФ' : 'Укажите номер заявки ВМС';
                    hint.classList.add('ff-select-status--bad');
                    (select.value ? number : select).focus();
                    return;
                }
                supplyAction(movement, save, { action: 'select_fulfillment',
                    fulfillment: select.value, wms_request_number: value });
            });
            updateChoice();
            if (retry) select.disabled = number.disabled = save.disabled = true;
            if (!fulfillments.length) section.appendChild(el('p', '', 'В справочнике пока нет ФФ.'));
        } else if (movement.fulfillment) {
            section.appendChild(el('strong', '', 'ФФ: ' + movement.fulfillment));
            if (movement.wms_request_number) {
                section.appendChild(el('span', 'stock-fbo-wms-number', 'Номер заявки ВМС: ' + movement.wms_request_number));
            }
        }
        if (post) section.appendChild(post);
        if (hint) section.appendChild(hint);
        if (retry) {
            var repeat = el('button', 'btn-secondary', retry.action === 'post' ? 'Повторить проведение' : 'Повторить сброс');
            repeat.type = 'button';
            repeat.addEventListener('click', function () { supplyAction(movement, repeat, retry); });
            section.appendChild(repeat);
            section.appendChild(el('p', 'stock-fbo-choice-hint',
                'Ответ не получен. Повторите исходное действие' +
                (retry.fulfillment ? ' для ФФ «' + retry.fulfillment + '»' : '') + ', чтобы узнать результат.'));
        }
        if (movement.shortages && movement.shortages.length) {
            var errors = el('div', 'stock-fbo-shortage-errors');
            errors.setAttribute('role', 'alert');
            errors.appendChild(el('strong', '', 'Проверка ФФ: ' + (movement.fulfillment || movement.checked_fulfillment)));
            movement.shortages.forEach(function (shortage) {
                errors.appendChild(el('p', '', 'Товар ' + shortage.article + ': не хватает для проведения поставки ' +
                    numberFormat.format(shortage.missing) + ' шт.'));
            });
            if (!movement.fulfillment) errors.appendChild(el('p', '', 'Выбор ФФ сброшен. Выберите ФФ заново.'));
            section.appendChild(errors);
        }
        return section;
    }

    function supplyRows(movement) {
        var rows = new Map();
        (movement.supply.items || []).forEach(function (item, index) {
            var key = item.article || item.sku || item.barcode || String(index);
            var row = rows.get(key);
            if (!row) {
                row = { key: key, article: item.article, name: item.name, barcodes: new Set(), quantity: 0,
                    accepted: 0, allocations: [] };
                rows.set(key, row);
            }
            if (item.barcode) row.barcodes.add(item.barcode);
            if (!row.name) row.name = item.name;
            row.quantity += item.quantity;
            row.accepted = row.accepted == null || item.accepted_quantity == null ? null :
                row.accepted + item.accepted_quantity;
        });
        movement.allocations.forEach(function (part) {
            var row = rows.get(part.article);
            if (!row) {
                row = { key: part.article, article: part.article, name: part.name, barcodes: new Set(), quantity: 0,
                    accepted: null, allocations: [] };
                if (part.barcode) row.barcodes.add(part.barcode);
                rows.set(part.article, row);
            }
            row.allocations.push(part);
        });
        return Array.from(rows.values());
    }

    function renderSupplyBody(movement, rows, legacy) {
        var supply = movement.supply;
        var body = el('div', 'inbound-card-body');
        var meta = [];
        if (supply.campaign_name) meta.push(supply.campaign_name);
        if (supply.checked_at) meta.push('Проверено: ' + formatDate(supply.checked_at));
        if (movement.posted_at) meta.push('Проведена: ' + formatDate(movement.posted_at));
        if (meta.length) body.appendChild(el('p', 'inbound-card-note', meta.join(' · ')));
        if (supply.warning) body.appendChild(el('p', 'inbound-card-warning', supply.warning));
        if (supply.note) body.appendChild(el('p', 'inbound-card-note', supply.note));
        if (movement.state === 'historical') body.appendChild(el('p', 'inbound-card-note',
            'Историческая поставка: завершена до включения автоматического учёта. Повторного списания нет.'));
        body.appendChild(renderFulfillment(movement));
        var acceptance = movement.wb_acceptance;
        if (acceptance && acceptance.has_shortage) {
            var alert = el('div', 'stock-fbo-alert');
            alert.setAttribute('role', 'alert');
            alert.appendChild(el('strong', '', 'Расхождение приёмки WB'));
            alert.appendChild(el('p', '', 'Приёмка завершена. По товарным строкам WB не принято: ' +
                numberFormat.format(acceptance.shortage_quantity) + ' шт.'));
            body.appendChild(alert);
        }
        var scroll = el('div', 'inbound-table-scroll stock-fbo-table-scroll');
        scroll.tabIndex = 0;
        scroll.setAttribute('role', 'region');
        scroll.setAttribute('aria-label', 'Товары поставки №' + (supply.number || supply.supply_id));
        var table = el('table', 'inbound-table stock-fbo-table');
        var tableKey = supplyIdentity(supply);
        table._tfFilters = supplyTableFilters.get(tableKey) || {};
        table.addEventListener('tablefilterchange', function () { supplyTableFilters.set(tableKey, table._tfFilters); });
        var head = el('thead');
        var headers = el('tr');
        var columns = ['Артикул', 'Баркод', 'Название', 'Списание по ФФ', 'В поставке', 'Принято'];
        if (marketplace() === 'WB') columns.push('Не принято WB');
        columns.push('В пути', 'Не хватает на ФФ, шт.');
        columns.forEach(function (label, index) {
            var th = el('th', index >= 4 ? 'inbound-num' : '', label);
            th.scope = 'col';
            th.setAttribute('data-filter-column', String(index));
            if (index >= 4) th.setAttribute('data-filter-type', 'number');
            headers.appendChild(th);
        });
        head.appendChild(headers);
        table.appendChild(head);
        var tbody = el('tbody');
        var shortages = new Map((movement.shortages || []).map(function (item) { return [item.article, item]; }));
        var unaccepted = new Map((acceptance ? acceptance.items : []).map(function (item) {
            return [item.key, item.unaccepted_quantity];
        }));
        rows.forEach(function (item) {
            var shortage = shortages.get(item.article);
            var checked = movement.stock_checked;
            var missing = checked ? (shortage ? shortage.missing : 0) : null;
            var notAccepted = unaccepted.get(item.key);
            var acceptanceShortage = acceptance && acceptance.has_shortage && notAccepted > 0;
            var row = el('tr', missing > 0 || acceptanceShortage ? 'stock-fbo-row--shortage' : '');
            row.appendChild(el('td', 'stock-fbo-code', item.article || '—'));
            row.appendChild(el('td', 'stock-fbo-code', Array.from(item.barcodes).join(', ') || '—'));
            row.appendChild(el('td', 'stock-fbo-name', item.name || '—'));
            var sources = el('td', 'stock-fbo-sources');
            var remaining = 0;
            item.allocations.forEach(function (part) {
                remaining += part.remaining_quantity;
                var source = el('span', 'stock-fbo-source');
                source.appendChild(el('span', '', part.fulfillment));
                source.appendChild(el('b', '', numberFormat.format(part.quantity)));
                sources.appendChild(source);
            });
            if (!item.allocations.length) sources.textContent = '—';
            row.appendChild(sources);
            row.appendChild(el('td', 'inbound-num', numberFormat.format(item.quantity)));
            row.appendChild(el('td', 'inbound-num', item.accepted == null ? '—' : numberFormat.format(item.accepted)));
            if (marketplace() === 'WB') {
                var unacceptedCell = el('td', 'inbound-num stock-fbo-shortage',
                    notAccepted == null ? '—' : numberFormat.format(notAccepted));
                unacceptedCell.title = notAccepted == null ? 'Количество принятого WB неизвестно.' :
                    'Количество в поставке за вычетом принятого WB.' +
                    (acceptance.completed ? '' : ' Приёмка ещё не завершена.');
                row.appendChild(unacceptedCell);
            }
            row.appendChild(el('td', 'inbound-num stock-fbo-in-transit',
                numberFormat.format(remaining)));
            var availability = el('td', 'inbound-num stock-fbo-shortage', missing == null ? '—' : numberFormat.format(missing));
            availability.title = shortage ? 'Нужно: ' + numberFormat.format(shortage.required) +
                ', доступно с учётом уже списанного: ' + numberFormat.format(shortage.available) :
                missing == null ? (movement.fulfillment ? 'Состав поставки пока не подтверждён.' :
                    'Выберите ФФ для проверки остатков.') : 'Нехватки нет';
            row.appendChild(availability);
            tbody.appendChild(row);
        });
        if (!rows.length) {
            var empty = el('tr', 'empty-row');
            var cell = el('td', '', 'Состав поставки пока не получен');
            cell.colSpan = columns.length;
            empty.appendChild(cell);
            tbody.appendChild(empty);
        }
        table.appendChild(tbody);
        scroll.appendChild(table);
        body.appendChild(scroll);
        if (window.CheckStockTableFilter) window.CheckStockTableFilter.refresh(table);
        body.appendChild(el('p', 'inbound-card-note stock-fbo-table-hint',
            '«В пути» показывает списанное с ФФ количество за вычетом принятого площадкой.'));
        if (movement.issue) body.appendChild(renderSupplyIssue(movement, legacy));
        var key = supplyIdentity(supply);
        if (pendingSupplyControls.has(key)) disableSupplyControls(key, body);
        return body;
    }

    function renderSupply(movement, legacy) {
        var supply = movement.supply;
        var rows = supplyRows(movement);
        var card = el('article', 'inbound-card stock-fbo-card');
        var details = el('details', 'inbound-card stock-fbo-details');
        var key = supplyIdentity(supply);
        details.setAttribute('data-fbo-supply-key', key);
        details.open = supplyExpansion.get(key) === true;
        var head = el('summary');
        var title = el('div');
        title.appendChild(el('strong', 'inbound-card-title', 'Поставка №' + (supply.number || supply.supply_id)));
        var mpLabel = { WB: 'Wildberries', OZON: 'Ozon', 'YANDEX MARKET': 'Яндекс Маркет' };
        title.appendChild(el('small', '', (mpLabel[marketplace()] || marketplace()) + ' · FBO · Позиций: ' + rows.length));
        head.appendChild(title);
        var route = el('div', 'inbound-card-route');
        route.appendChild(el('span', '', supply.direction || 'Направление не указано'));
        if (supply.transit_warehouse) route.appendChild(el('small', '', 'Через: ' + supply.transit_warehouse));
        if (supply.planned_at) route.appendChild(el('small', '', 'План: ' + formatDate(supply.supply_date)));
        else if (supply.created_at) route.appendChild(el('small', '', 'Создана: ' + formatDate(supply.created_at)));
        else if (supply.updated_at) route.appendChild(el('small', '', 'Обновлена: ' + formatDate(supply.updated_at)));
        head.appendChild(route);
        var state = el('div');
        var stage = supply.unavailable ? 'unknown' : supply.stage;
        state.appendChild(el('span', 'inbound-badge inbound-badge--' + stage, supply.status_label || supply.status));
        state.appendChild(el('small', 'stock-fbo-processing', movement.processed ? 'Обработанная' : 'Необработанная'));
        if (movement.fulfillment) state.appendChild(el('small', '', 'ФФ: ' + movement.fulfillment));
        else if (movement.allocations.length) state.appendChild(el('small', '', 'ФФ: ' +
            Array.from(new Set(movement.allocations.map(function (row) { return row.fulfillment; }))).join(', ')));
        var acceptanceShortage = movement.wb_acceptance && movement.wb_acceptance.has_shortage;
        if (movement.issue || acceptanceShortage) state.appendChild(el('small', 'stock-fbo-needs-action', 'Требует внимания'));
        else if (movement.state === 'historical') state.appendChild(el('small', '', 'Историческая поставка'));
        else state.appendChild(el('small', '', movement.posted_at ? 'Проведена' : 'Ещё не проведена'));
        head.appendChild(state);
        var summary = el('div', 'inbound-card-numbers');
        summary.appendChild(el('strong', '', numberFormat.format(supply.quantity || 0) + ' шт. в поставке'));
        var allocated = movement.allocations.reduce(function (sum, row) { return sum + row.quantity; }, 0);
        summary.appendChild(el('small', '', 'Списано с ФФ: ' + numberFormat.format(allocated)));
        summary.appendChild(el('span', 'stock-fbo-in-transit',
            'В пути: ' + numberFormat.format(movement.remaining_quantity || 0)));
        if (acceptanceShortage) summary.appendChild(el('small', 'stock-fbo-needs-action',
            'Не принято WB: ' + numberFormat.format(movement.wb_acceptance.shortage_quantity)));
        head.appendChild(summary);
        var toggle = el('span', 'stock-fbo-toggle');
        toggle.appendChild(el('span', 'stock-fbo-show', 'Показать товары'));
        toggle.appendChild(el('span', 'stock-fbo-hide', 'Скрыть товары'));
        var chevron = el('span', 'inbound-chevron', '›');
        chevron.setAttribute('aria-hidden', 'true');
        toggle.appendChild(chevron);
        head.appendChild(toggle);
        details.appendChild(head);
        var body = null;
        if (details.open) {
            body = renderSupplyBody(movement, rows, legacy);
            details.appendChild(body);
        }
        details.addEventListener('toggle', function () {
            if (!details.isConnected) return;
            supplyExpansion.set(key, details.open);
            if (details.open && !body) {
                body = renderSupplyBody(movement, rows, legacy);
                details.appendChild(body);
            }
        });
        card.appendChild(details);
        return card;
    }

    function renderSupplyIssue(movement, legacy) {
        var supply = movement.supply;
        var alert = el('div', movement.issue === 'shortage' ? 'stock-fbo-actions' : 'stock-fbo-alert');
        alert.setAttribute('role', 'alert');
        var labels = {
            shortage: movement.shortages.length ? 'Проведение недоступно: на выбранном ФФ не хватает остатков.' : 'Проверьте ФФ перед проведением поставки.',
            legacy_review: 'Есть ранее списанные отгрузки. Свяжите их с поставкой, чтобы избежать повторного списания.',
            unconfirmed: 'Данные поставки не подтверждены. Проверка ФФ использует сохранённый состав. Проведение недоступно до подтверждения данных.',
            cancelled_review: 'Поставка отменена площадкой. Подтвердите возврат товара на ФФ после фактического возврата.',
        };
        alert.appendChild(el('strong', '', labels[movement.issue] || movement.issue));
        if (movement.issue === 'cancelled_review') {
            var returned = el('button', 'btn-secondary', 'Товар вернулся — вернуть на ФФ');
            returned.type = 'button';
            returned.addEventListener('click', function () { supplyAction(movement, returned, { action: 'return' }); });
            alert.appendChild(returned);
        }
        if (movement.issue === 'legacy_review') {
            var selectors = [];
            var articles = new Set((supply.items || []).map(function (row) { return row.article; }));
            legacy.filter(function (batch) { return batch.items.some(function (row) { return articles.has(row.article); }); })
                .forEach(function (batch) {
                    var label = el('label', 'stock-fbo-link');
                    var check = el('input');
                    check.type = 'checkbox';
                    check.value = batch.id;
                    selectors.push(check);
                    label.appendChild(check);
                    label.appendChild(el('span', '', 'Отгрузка №' + batch.id + ' · ' + batch.fulfillment + ' · ' +
                        batch.items.map(function (row) { return row.article + ' × ' + numberFormat.format(row.quantity); }).join(', ')));
                    alert.appendChild(label);
                });
            if (selectors.length) {
                var link = el('button', 'btn-secondary', 'Учесть выбранные отгрузки');
                link.type = 'button';
                link.addEventListener('click', function () {
                    var ids = selectors.filter(function (input) { return input.checked; })
                        .map(function (input) { return Number(input.value); });
                    if (!ids.length) { message('Выберите отгрузки для этой поставки.', true); return; }
                    supplyAction(movement, link, { action: 'link', batch_ids: ids });
                });
                alert.appendChild(link);
            }
        }
        return alert;
    }

    function filterValue(name) {
        return filters ? filters.elements.namedItem(name).value.trim() : '';
    }

    function filterDate(value) {
        if (!value) return '';
        if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value;
        var date = new Date(value);
        if (Number.isNaN(date.getTime())) return '';
        var parts = new Intl.DateTimeFormat('en-CA', {
            year: 'numeric', month: '2-digit', day: '2-digit', timeZone: 'Europe/Moscow',
        }).formatToParts(date);
        var part = function (type) { return parts.find(function (item) { return item.type === type; }).value; };
        return part('year') + '-' + part('month') + '-' + part('day');
    }

    function matchesFilters(date, numbers, destination, state) {
        var from = filterValue('date_from');
        var to = filterValue('date_to');
        var day = filterDate(date);
        if ((from || to) && !day) return false;
        if (from && day < from || to && day > to) return false;
        var term = filterValue('number').toLocaleLowerCase('ru');
        if (term && !numbers.some(function (value) { return String(value || '').toLocaleLowerCase('ru').includes(term); })) return false;
        return (!filterValue('destination') || filterValue('destination') === destination) &&
            (!filterValue('status') || filterValue('status') === state);
    }

    function fillFilter(name, values, emptyLabel) {
        if (!filters) return;
        var select = filters.elements.namedItem(name);
        var selected = select.value;
        if (selected && !values.has(selected)) values.set(selected, select.selectedOptions[0].textContent);
        select.replaceChildren(el('option', '', emptyLabel));
        select.options[0].value = '';
        Array.from(values).sort(function (a, b) { return a[1].localeCompare(b[1], 'ru'); }).forEach(function (entry) {
            var option = el('option', '', entry[1]);
            option.value = entry[0];
            select.appendChild(option);
        });
        select.value = selected;
    }

    function compareSupplies(a, b) {
        if (currentView === 'history') {
            return filterDate(supplyDate(b.supply)).localeCompare(filterDate(supplyDate(a.supply))) ||
                a.supply.key.localeCompare(b.supply.key);
        }
        var processed = Number(Boolean(a.processed)) - Number(Boolean(b.processed));
        if (processed) return processed;
        var today = Date.parse(filterDate(new Date().toISOString()));
        var first = filterDate(supplyDate(a.supply));
        var second = filterDate(supplyDate(b.supply));
        var distanceA = first ? Math.abs(Date.parse(first) - today) : Infinity;
        var distanceB = second ? Math.abs(Date.parse(second) - today) : Infinity;
        return distanceA - distanceB || first.localeCompare(second) || a.supply.key.localeCompare(b.supply.key);
    }

    function supplyDate(supply) {
        return supply.supply_date;
    }

    function filterOptions(batches, fbo) {
        var destinations = new Map();
        var states = new Map();
        (fbo.movements || []).forEach(function (movement) {
            var supply = movement.supply;
            if (supply.direction) destinations.set(supply.direction, supply.direction);
            states.set('supply:' + supply.status, supply.status_label || supply.status);
        });
        var linked = new Set(fbo.linked_batch_ids || []);
        batches.filter(function (batch) { return !linked.has(batch.id); }).forEach(function (batch) {
            if (batch.to_fulfillment) destinations.set(batch.to_fulfillment, batch.to_fulfillment);
            var label = currentKind === 'fbo_shipment' ? 'Ручная отгрузка · ' : '';
            states.set('batch:' + batch.status, label + statusLabel(batch.status));
        });
        fillFilter('destination', destinations, 'Все направления');
        fillFilter('status', states, 'Все статусы');
    }

    function renderFiltered() {
        if (currentData) render(currentData.batches, currentData.fbo);
    }

    function rememberExpansion() {
        list.querySelectorAll('[data-fbo-supply-key]').forEach(function (details) {
            supplyExpansion.set(details.getAttribute('data-fbo-supply-key'), details.open);
        });
    }

    function render(batches, fbo) {
        rememberExpansion();
        list.innerHTML = '';
        var linked = new Set(fbo.linked_batch_ids || []);
        batches = batches.filter(function (batch) { return !linked.has(batch.id); });
        var supplies = (fbo.movements || []).filter(function (movement) {
            var closed = movement.supply.archived || !movement.supply.listed_status;
            return currentView === 'history' ? closed : !closed;
        }).sort(compareSupplies);
        var total = supplies.length + batches.length;
        var onlyShortages = currentKind === 'fbo_shipment' && shortageFilter.checked;
        supplies = supplies.filter(function (movement) {
            var supply = movement.supply;
            return (!onlyShortages || (movement.shortages || []).some(function (item) { return item.missing > 0; }) ||
                movement.wb_acceptance && movement.wb_acceptance.has_shortage) &&
                matchesFilters(supplyDate(supply),
                [supply.number, supply.supply_id, supply.order_id], supply.direction, 'supply:' + supply.status);
        });
        batches = batches.filter(function (batch) {
            return !onlyShortages && matchesFilters(batch.sent_at, [batch.id], batch.to_fulfillment, 'batch:' + batch.status);
        });
        var invalidDates = filterValue('date_from') && filterValue('date_to') && filterValue('date_from') > filterValue('date_to');
        if (filterCount) filterCount.textContent = invalidDates ? 'Дата «от» должна быть не позже даты «до».' :
            'Показано: ' + numberFormat.format(supplies.length + batches.length) + ' из ' + numberFormat.format(total);
        expansionButtons.forEach(function (button) { button.disabled = !supplies.length; });
        supplies.forEach(function (movement) { list.appendChild(renderSupply(movement, fbo.legacy || [])); });
        if (!batches.length && !supplies.length) {
            var empty = currentKind === 'fbo_shipment'
                ? (currentView === 'history' ? 'История поставок на FBO пуста' : 'Нет поставок на FBO в пути')
                : (currentView === 'history' ? 'История перемещений между ФФ пуста' : 'Нет перемещений между ФФ в пути');
            list.appendChild(
                el(
                    'div',
                    'stock-transit-empty',
                    total ? 'По выбранным фильтрам ничего не найдено' : empty,
                ),
            );
            return;
        }
        batches.forEach(function (batch) {
            list.appendChild(renderBatch(batch));
        });
    }

    function refresh(confirmedNotice) {
        if (!storeSlug) return Promise.resolve();
        var currentRequest = ++requestNumber;
        var mp = encodeURIComponent(marketplace());
        loading = true;
        if (!confirmedNotice) {
            currentData = null;
            rememberExpansion();
            list.replaceChildren();
            if (filterCount) filterCount.textContent = '';
            expansionButtons.forEach(function (button) { button.disabled = true; });
            message(currentView === 'history' ? 'Загружаем историю...' : 'Загружаем партии...', false);
        }
        if (refreshButton) refreshButton.disabled = true;
        return Promise.all([
            request('/stock/' + storeSlug + '/transfers/in-transit?mp=' + mp +
                '&view=' + encodeURIComponent(currentView) + '&kind=' + encodeURIComponent(currentKind)),
            currentKind === 'fbo_shipment' ? request('/stock/' + storeSlug + '/fbo-stock?mp=' + mp) : {},
        ])
            .then(async function (data) {
                if (currentRequest !== requestNumber) return;
                var movements = data[1].movements || [];
                await Promise.all(movements.map(function (row) {
                    return prepareSupplyRetry(row, marketplace(), data[1].fulfillments || []);
                }));
                if (currentRequest !== requestNumber) return;
                currentData = { batches: data[0].batches || [], fbo: data[1] };
                movements.forEach(function (movement) {
                    var key = supplyIdentity(movement.supply);
                    if (!movement.can_select_fulfillment || supplyRetries.get(movement) ||
                        (supplyRetries.has(movement) && !movement.fulfillment && movement.checked_fulfillment)) {
                        supplyDrafts.delete(key);
                    }
                });
                filterOptions(currentData.batches, currentData.fbo);
                renderFiltered();
                if (!confirmedNotice) message('', false);
            })
            .catch(function (error) {
                if (currentRequest !== requestNumber) return;
                if (confirmedNotice && currentData) {
                    message(confirmedNotice + ' Список не удалось обновить. ' + error.message, true);
                    return;
                }
                list.innerHTML = '';
                list.appendChild(
                    el(
                        'div',
                        'stock-transit-empty stock-transit-empty--error',
                        'Не удалось загрузить партии',
                    ),
                );
                message('Ошибка: ' + error.message, true);
            })
            .finally(function () {
                if (currentRequest !== requestNumber) return;
                loading = false;
                if (refreshButton) refreshButton.disabled = currentKind === 'fbo_shipment' && supplyRefreshPending;
            });
    }

    async function syncSupplies() {
        if (supplyRefreshPending) return;
        supplyRefreshPending = true;
        refreshButton.disabled = true;
        var mp = marketplace();
        var attempt = currentData && currentData.fbo.supply_last_attempt;
        message('Обновляем поставки с площадки…', false);
        try {
            var response = await fetch('/stock/inbound/sync', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
                body: JSON.stringify({ store: storeSlug, marketplace: mp }),
            });
            if (!response.ok && response.status !== 409) throw new Error('Не удалось запустить обновление поставок.');
            var path = '/stock/' + storeSlug + '/fbo-stock?mp=' + encodeURIComponent(mp);
            var deadline = Date.now() + 120000;
            var startDeadline = Date.now() + 8000;
            do {
                await new Promise(function (resolve) { setTimeout(resolve, 2000); });
                if (marketplace() !== mp) return;
                var report = await request(path);
                if (!report.supply_refreshing && (report.supply_last_attempt !== attempt || Date.now() >= startDeadline)) break;
            } while (Date.now() < deadline);
            reloadStocks();
            if (currentKind === 'fbo_shipment') {
                await refresh();
                if (currentKind === 'fbo_shipment' && report.supply_refreshing) {
                    message('Площадка ещё обновляет поставки. Проверьте список позже.', false);
                }
            }
        } catch (error) {
            if (currentKind === 'fbo_shipment') message(error.message, true);
        } finally {
            supplyRefreshPending = false;
            if (currentKind === 'fbo_shipment') refreshButton.disabled = loading;
        }
    }

    function selectKind(kind) {
        if (kind === currentKind) return;
        var fields = Array.from(filters.elements).filter(function (field) { return field.name; });
        var previous = new Map();
        fields.forEach(function (field) {
            var value = field.value;
            if (field.type === 'checkbox') value = field.checked;
            else if (field.tagName === 'SELECT') value = field.value ? field.selectedOptions[0].cloneNode(true) : null;
            previous.set(field.name, value);
        });
        filtersByKind.set(currentKind, previous);
        var saved = filtersByKind.get(kind);
        fields.forEach(function (field) {
            var value = saved && saved.get(field.name);
            if (field.type === 'checkbox') field.checked = Boolean(value);
            else if (field.tagName === 'SELECT') {
                field.replaceChildren(field.options[0]);
                if (value) field.appendChild(value);
                field.value = value ? value.value : '';
            } else field.value = value || '';
        });
        currentKind = kind;
        kindButtons.forEach(function (button) {
            var selected = button.dataset.stockTransitKind === kind;
            button.classList.toggle('is-active', selected);
            button.setAttribute('aria-pressed', String(selected));
        });
        var isFbo = kind === 'fbo_shipment';
        fboControls.forEach(function (control) { control.hidden = !isFbo; });
        ffControls.forEach(function (control) { control.hidden = isFbo; });
        refresh();
    }

    kindButtons.forEach(function (button) {
        button.addEventListener('click', function () { selectKind(button.dataset.stockTransitKind); });
    });
    expansionButtons.forEach(function (button) {
        button.addEventListener('click', function () {
            var open = button.getAttribute('data-stock-transit-expand') === 'true';
            list.querySelectorAll('[data-fbo-supply-key]').forEach(function (details) {
                supplyExpansion.set(details.getAttribute('data-fbo-supply-key'), open);
                details.open = open;
            });
        });
    });
    viewButtons.forEach(function (button) {
        button.addEventListener('click', function () {
            var nextView = button.getAttribute('data-stock-transit-view');
            if (!nextView || nextView === currentView) return;
            currentView = nextView;
            viewButtons.forEach(function (item) {
                var selected = item.getAttribute('data-stock-transit-view') === currentView;
                item.classList.toggle('is-active', selected);
                item.setAttribute('aria-selected', selected ? 'true' : 'false');
            });
            refresh();
        });
    });
    if (filters) {
        filters.addEventListener('submit', function (event) { event.preventDefault(); renderFiltered(); });
        filters.addEventListener('input', renderFiltered);
        filters.addEventListener('change', renderFiltered);
        filters.addEventListener('reset', function (event) {
            event.preventDefault();
            Array.from(filters.elements).forEach(function (field) {
                if (field.type === 'checkbox') field.checked = false;
                else if (field.name) field.value = '';
            });
            renderFiltered();
        });
    }
    if (reopenForm) reopenForm.addEventListener('submit', submitReopenForm);
    if (reopenDialog) {
        reopenDialog.querySelectorAll('[data-stock-transit-reopen-close]').forEach(function (button) {
            button.addEventListener('click', function () {
                if (!reopenBusy) reopenDialog.close();
            });
        });
        reopenDialog.addEventListener('cancel', function (event) {
            if (reopenBusy) event.preventDefault();
        });
        reopenDialog.addEventListener('click', function (event) {
            if (event.target === reopenDialog && !reopenBusy) reopenDialog.close();
        });
        reopenDialog.addEventListener('close', function () {
            var trigger = reopenContext && reopenContext.button;
            reopenContext = null;
            showReopenError('');
            if (trigger && trigger.isConnected) trigger.focus();
        });
    }
    if (refreshButton) refreshButton.addEventListener('click', function () {
        if (currentKind === 'fbo_shipment') syncSupplies();
        else refresh();
    });
    window.stockTransit = { refresh: refresh };
    refresh();
})();
