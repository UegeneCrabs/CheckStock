(function () {
    'use strict';

    var FILTER_ICON = window.CheckStockUI.render('common/table-filter/filter_icon');

    var popover = null;
    var current = null;

    function ensurePopover() {
        if (popover) return popover;
        popover = document.createElement('div');
        popover.className = 'tf-popover';
        document.body.appendChild(popover);
        popover.addEventListener('click', function (e) {
            e.stopPropagation();
        });
        return popover;
    }

    function isEmptyTable(table) {
        return !!table.querySelector('tbody tr.empty-row');
    }

    function dataRows(table) {
        return Array.prototype.filter.call(table.querySelectorAll('tbody tr'), function (tr) {
            return !tr.classList.contains('empty-row');
        });
    }

    var COLOR_COL = 'color';
    var COLOR_RED = 'Красные (нет в продаже)';
    var COLOR_NONE = 'Без выделения';

    function cellValue(row, colIndex) {
        if (colIndex === COLOR_COL) {
            return row.classList.contains('row-alert') ? COLOR_RED : COLOR_NONE;
        }
        var cell = row.children[colIndex];
        if (!cell) return '';
        if (cell.hasAttribute('data-filter-value')) return cell.getAttribute('data-filter-value');
        return cell.textContent.trim();
    }

    function isNumericColumn(table, colIndex, values) {
        var cell = table.querySelector('thead [data-filter-column="' + colIndex + '"]');
        if (!cell) {
            var header = table.querySelector('thead tr');
            cell = header && header.children[colIndex];
        }
        if (cell && cell.getAttribute('data-filter-type') === 'number') return true;
        return isNumericSeries(values);
    }

    function isNumericSeries(values) {
        var real = values.filter(function (v) {
            return v !== '' && v !== '—';
        });
        if (!real.length) return false;
        return real.every(function (v) {
            return numericValue(v) !== null;
        });
    }

    function numericValue(value) {
        var normalized = value.replace(/[\s\u00a0\u202f]/g, '').replace(',', '.');
        if (!/^-?\d+(\.\d+)?$/.test(normalized)) return null;
        return Number(normalized);
    }

    function compareValues(va, vb, numeric) {
        if (numeric) {
            var na = numericValue(va);
            var nb = numericValue(vb);
            if (na === null) na = -Infinity;
            if (nb === null) nb = -Infinity;
            return na - nb;
        }
        return (va === '—' ? '' : va).localeCompare(vb === '—' ? '' : vb, 'ru');
    }

    function uniqueValues(table, colIndex) {
        var seen = {};
        var out = [];
        var values =
            table._tfAdapter && typeof table._tfAdapter.values === 'function'
                ? table._tfAdapter.values(colIndex)
                : dataRows(table).map(function (row) {
                      return cellValue(row, colIndex);
                  });
        values.forEach(function (value) {
            var v = String(value === null || value === undefined ? '' : value);
            if (!Object.prototype.hasOwnProperty.call(seen, v)) {
                seen[v] = true;
                out.push(v);
            }
        });

        var numeric = isNumericColumn(table, colIndex, out);
        out.sort(function (a, b) {
            return compareValues(a, b, numeric);
        });
        return out;
    }

    function applyAllFilters(table) {
        var filters = table._tfFilters || {};
        var activeCols = Object.keys(filters);
        var query = table._tfSearch || '';

        if (table._tfAdapter && typeof table._tfAdapter.filter === 'function') {
            table._tfAdapter.filter(filters, query);
            table.dispatchEvent(new CustomEvent('tablefilterchange'));
            return;
        }

        dataRows(table).forEach(function (row) {
            var visible = row.dataset.externalHidden !== 'true';

            for (var i = 0; i < activeCols.length; i++) {
                var col = activeCols[i];
                if (!filters[col].has(cellValue(row, col))) {
                    visible = false;
                    break;
                }
            }

            if (visible && query) {
                visible =
                    (row.textContent + ' ' + (row.dataset.searchAliases || ''))
                        .toLowerCase()
                        .indexOf(query) !== -1;
            }

            row.style.display = visible ? '' : 'none';
        });
        table.dispatchEvent(new CustomEvent('tablefilterchange'));
    }

    function updateButtonState(table, colIndex, button) {
        var active = table._tfFilters && Object.prototype.hasOwnProperty.call(table._tfFilters, colIndex);
        button.classList.toggle('tf-btn--active', !!active);
    }

    function sortColumn(table, colIndex, dir) {
        if (table._tfAdapter && typeof table._tfAdapter.sort === 'function') {
            table._tfAdapter.sort(colIndex, dir);
            table.dispatchEvent(new CustomEvent('tablefilterchange'));
            return;
        }
        var tbody = table.querySelector('tbody');
        var rows = Array.prototype.slice.call(tbody.querySelectorAll('tr'));
        var values = rows.map(function (r) {
            return cellValue(r, colIndex);
        });
        var numeric = isNumericColumn(table, colIndex, values);

        rows.sort(function (a, b) {
            var cmp = compareValues(cellValue(a, colIndex), cellValue(b, colIndex), numeric);
            return dir === 'desc' ? -cmp : cmp;
        });

        rows.forEach(function (row) {
            tbody.appendChild(row);
        });
        table.dispatchEvent(new CustomEvent('tablefilterchange'));
    }

    function closePopover() {
        if (!popover) return;
        popover.classList.remove('open');
        if (current) {
            if (current.releasePosition) current.releasePosition();
            current.button.classList.remove('tf-btn--menu-open');
        }
        current = null;
    }

    function renderPopoverContent(table, colIndex) {
        var values = uniqueValues(table, colIndex);
        var existing = table._tfFilters ? table._tfFilters[colIndex] : null;
        var numeric = isNumericColumn(table, colIndex, values);
        var ascLabel = numeric ? 'По возрастанию' : 'Сортировать А &rarr; Я';
        var descLabel = numeric ? 'По убыванию' : 'Сортировать Я &rarr; А';

        var itemsHtml = values
            .map(function (v) {
                var checked = !existing || existing.has(v);
                var label = v === '' ? '(пусто)' : v;
                return window.CheckStockUI.render('common/table-filter/items-html', {
                    v: v,
                    content: checked ? ' checked' : '',
                    label: label,
                });
            })
            .join('');

        popover.innerHTML = window.CheckStockUI.render('common/table-filter/render-popover-content-2', {
            ascLabel: ascLabel,
            descLabel: descLabel,
            length: values.length,
            content: itemsHtml || window.CheckStockUI.render('common/table-filter/render-popover-content'),
        });

        wirePopover(table, colIndex);
        updateShownCount();
    }

    var escapeHtml = window.CheckStockUI.escapeHtml;

    var escapeAttr = window.CheckStockUI.escapeHtml;

    function updateShownCount() {
        var checked = popover.querySelectorAll('.tf-value-item input[type=checkbox]:checked').length;
        var el = popover.querySelector('.tf-shown-count');
        if (el) el.textContent = String(checked);
    }

    function wirePopover(table, colIndex) {
        popover.querySelectorAll('.tf-value-item input[type=checkbox]').forEach(function (cb) {
            cb.addEventListener('change', updateShownCount);
        });

        var search = popover.querySelector('.tf-search-input');
        search.addEventListener('input', function () {
            var q = search.value.trim().toLowerCase();
            popover.querySelectorAll('.tf-value-item').forEach(function (item) {
                var text = item.textContent.trim().toLowerCase();
                item.style.display = !q || text.indexOf(q) !== -1 ? '' : 'none';
            });
        });

        popover.querySelectorAll('.tf-sort-btn').forEach(function (btn) {
            btn.addEventListener('click', function () {
                closePopover();
                sortColumn(table, colIndex, btn.getAttribute('data-dir'));
            });
        });

        popover.querySelector('[data-action="select-all"]').addEventListener('click', function () {
            popover.querySelectorAll('.tf-value-item input[type=checkbox]').forEach(function (cb) {
                cb.checked = true;
            });
            updateShownCount();
        });

        popover.querySelector('[data-action="reset"]').addEventListener('click', function () {
            popover.querySelectorAll('.tf-value-item input[type=checkbox]').forEach(function (cb) {
                cb.checked = false;
            });
            updateShownCount();
        });

        popover.querySelector('[data-action="cancel"]').addEventListener('click', closePopover);

        popover.querySelector('[data-action="ok"]').addEventListener('click', function () {
            var boxes = Array.prototype.slice.call(
                popover.querySelectorAll('.tf-value-item input[type=checkbox]'),
            );
            var selected = boxes
                .filter(function (cb) {
                    return cb.checked;
                })
                .map(function (cb) {
                    return cb.value;
                });

            table._tfFilters = table._tfFilters || {};
            if (selected.length === boxes.length) {
                delete table._tfFilters[colIndex];
            } else {
                table._tfFilters[colIndex] = new Set(selected);
            }

            updateButtonState(table, colIndex, current.button);
            closePopover();
            applyAllFilters(table);
        });
    }

    function positionPopover(button) {
        popover.style.visibility = 'hidden';
        popover.classList.add('open');

        var rect = button.getBoundingClientRect();
        var pw = popover.offsetWidth;
        var ph = popover.offsetHeight;

        var boundary = button.closest('[data-filter-boundary]');
        var bounds = boundary && boundary.getBoundingClientRect();
        var leftEdge = Math.max(8, bounds ? bounds.left : 0);
        var rightEdge = Math.min(window.innerWidth - 8, bounds ? bounds.right : window.innerWidth);
        var left = Math.max(leftEdge, Math.min(rect.left, rightEdge - pw));

        var top = rect.bottom + 6;
        if (top + ph > window.innerHeight - 8) {
            top = rect.top - ph - 6;
            if (top < 8) top = 8;
        }

        popover.style.left = left + 'px';
        popover.style.top = top + 'px';
        popover.style.visibility = 'visible';
    }

    function openFilter(table, colIndex, button) {
        ensurePopover();
        if (current && current.button === button) {
            closePopover();
            return;
        }
        closePopover();
        current = { table: table, colIndex: colIndex, button: button };
        button.classList.add('tf-btn--menu-open');
        renderPopoverContent(table, colIndex);
        if (table._tfAnchorFilter) {
            popover.classList.add('open');
            current.releasePosition = table._tfAnchorFilter(button, popover, closePopover);
        } else {
            positionPopover(button);
        }
    }

    function buildHeaderButton(th, table, colIndex) {
        if (th.querySelector('.tf-th-inner')) return;

        var inner = document.createElement('span');
        inner.className = 'tf-th-inner';

        var label = document.createElement('span');
        label.className = 'tf-th-label';
        label.innerHTML = th.innerHTML;

        var btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'tf-btn';
        btn.innerHTML = FILTER_ICON;
        btn.setAttribute('aria-label', 'Фильтр по столбцу');
        btn.addEventListener('click', function (e) {
            e.stopPropagation();
            openFilter(table, colIndex, btn);
        });

        inner.appendChild(label);
        inner.appendChild(btn);
        th.innerHTML = '';
        th.appendChild(inner);
        updateButtonState(table, colIndex, btn);
    }

    function headerColumn(th) {
        var key = th.getAttribute('data-filter-column');
        return /^\d+$/.test(key) ? Number(key) : key;
    }

    function buildToolbar(table) {
        var wrap = table.closest('.table-wrap');
        if (!wrap || !wrap.parentNode) return;
        if (wrap.previousElementSibling && wrap.previousElementSibling.classList.contains('tf-toolbar'))
            return;

        var bar = document.createElement('div');
        bar.className = 'tf-toolbar';

        var search = document.createElement('input');
        search.type = 'search';
        search.className = 'tf-search';
        search.placeholder = 'Поиск по таблице';
        search.autocomplete = 'off';

        var found = document.createElement('span');
        found.className = 'tf-found';

        search.addEventListener('input', function () {
            table._tfSearch = search.value.trim().toLowerCase();
            applyAllFilters(table);

            var rows = dataRows(table);
            var visible = rows.filter(function (r) {
                return r.style.display !== 'none';
            }).length;
            found.textContent = table._tfSearch ? 'найдено: ' + visible + ' из ' + rows.length : '';
        });

        bar.appendChild(search);
        bar.appendChild(found);

        if (table.hasAttribute('data-color-filter')) {
            var btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'tf-btn tf-btn--color';
            btn.innerHTML = window.CheckStockUI.render('common/table-filter/build-toolbar', {
                FILTER_ICON: FILTER_ICON,
            });
            btn.addEventListener('click', function (e) {
                e.stopPropagation();
                openFilter(table, COLOR_COL, btn);
            });
            bar.appendChild(btn);
        }

        wrap.parentNode.insertBefore(bar, wrap);
    }

    function initTable(table) {
        if (table.hasAttribute('data-no-filter')) return;
        if (isEmptyTable(table)) return;
        var headerRow = table.querySelector('thead tr');
        if (!headerRow) return;

        var explicitHeaders = table.querySelectorAll('thead th[data-filter-column]');
        if (explicitHeaders.length) {
            Array.prototype.forEach.call(explicitHeaders, function (th) {
                if (th.classList.contains('col-filler')) return;
                buildHeaderButton(th, table, headerColumn(th));
            });
        } else {
            Array.prototype.forEach.call(headerRow.children, function (th, colIndex) {
                if (th.classList.contains('col-filler')) return;
                buildHeaderButton(th, table, colIndex);
            });
        }

        buildToolbar(table);
        applyAllFilters(table);
    }

    (document.readyState === 'loading' ? callback => document.addEventListener('DOMContentLoaded', callback) : callback => callback())( function () {
        document.querySelectorAll('table.data-table').forEach(initTable);
    });

    document.addEventListener('click', function (e) {
        if (popover && popover.classList.contains('open') && !popover.contains(e.target)) {
            closePopover();
        }
    });

    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') closePopover();
    });

    window.addEventListener(
        'scroll',
        function (e) {
            if (current && !current.releasePosition && popover && !popover.contains(e.target)) closePopover();
        },
        true,
    );

    window.CheckStockTableFilter = {
        refresh: function (table, options) {
            if (!table) return;
            closePopover();
            table.querySelectorAll('thead th[data-filter-column]').forEach(function (th) {
                if (th.classList.contains('col-filler') || th.querySelector('.tf-th-inner')) return;
                buildHeaderButton(th, table, headerColumn(th));
            });
            buildToolbar(table);
            if (!options || options.applyFilters !== false) applyAllFilters(table);
        },
    };
})();
