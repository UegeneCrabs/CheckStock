window.OzonHistoryBars = (() => {
    'use strict';
    const format = new Intl.NumberFormat('ru-RU', {maximumFractionDigits: 4});
    const barKeys = ['orders_count', 'sales_units'];
    const defaultHeight = 180, minHeight = 120, maxHeight = 600;
    const negativeShare = 0.2;
    const negativeRatio = negativeShare / (1 - negativeShare);

    function bindHeightHandle(handle, plot, onHeight) {
        const graph = () => plot.querySelector('svg');
        const height = () => graph()?.viewBox.baseVal.height || defaultHeight;
        handle.tabIndex = 0;
        handle.setAttribute('role', 'separator');
        handle.setAttribute('aria-orientation', 'horizontal');
        handle.setAttribute('aria-label', 'Высота графика');
        handle.setAttribute('aria-controls', plot.id);
        handle.setAttribute('aria-valuemin', minHeight);
        handle.setAttribute('aria-valuemax', maxHeight);
        handle.setAttribute('aria-valuenow', height());
        function adjust(value) {
            const next = Math.max(minHeight, Math.min(maxHeight, Math.round(value)));
            if (next === height()) return;
            handle.setAttribute('aria-valuenow', next);
            onHeight(next);
        }
        let drag;
        handle.onpointerdown = e => {
            const scale = graph()?.getScreenCTM()?.d;
            if (!e.isPrimary || e.button !== 0 || !scale) return;
            handle.setPointerCapture(e.pointerId);
            drag = {id: e.pointerId, y: e.clientY, height: height(), scale};
        };
        handle.onpointermove = e => {
            if (drag?.id === e.pointerId) adjust(drag.height + (e.clientY - drag.y) / drag.scale);
        };
        handle.onlostpointercapture = () => { drag = null; };
        handle.onkeydown = e => {
            const targets = {ArrowUp: height() - 10, ArrowDown: height() + 10, Home: minHeight, End: maxHeight};
            if (!Object.hasOwn(targets, e.key)) return;
            e.preventDefault();
            adjust(targets[e.key]);
        };
    }

    function scale(values) {
        const observed = values.filter(v => v != null).map(Number).filter(Number.isFinite);
        if (!observed.length) return null;
        const min = Math.min(0, ...observed), max = Math.max(0, ...observed);
        const lower = min < 0 ? Math.min(min, -max * negativeRatio) : 0;
        return {min: lower, max: min === max ? 1 : max};
    }
    function layout(days, visibleBars, lines, height = defaultHeight) {
        const bars = barKeys.filter(key => visibleBars.includes(key));
        const counts = days.flatMap(day => bars.map(key => day[key]));
        const previous = lines.find(line => line.key === 'previous_orders');
        const countScale = scale(counts.concat(previous?.values || []));
        const lineScales = {};
        let axis = countScale, unit = 'шт.';
        let lowerAxis = countScale?.min < 0 ? countScale : null, lowerUnit = unit;
        for (const line of lines) {
            const range = line.key === 'previous_orders' ? countScale : scale(line.values);
            if (!range) continue;
            lineScales[line.key] = range;
            if (!axis) { axis = range; unit = line.unit; }
            if (!lowerAxis && range.min < 0) { lowerAxis = range; lowerUnit = line.unit; }
        }
        if (!axis && lines.some(line => line.hasDetails)) { axis = {min: 0, max: 0}; unit = ''; }
        const top = 20, bottom = height - 30;
        const zero = lowerAxis ? bottom - (bottom - top) * negativeShare : bottom;
        const lowerLabel = lowerAxis ? (format.format(lowerAxis.min) + ' ' + lowerUnit).trim() : '';
        const ticks = [];
        if (axis?.max > 0) {
            const divisions = unit === 'шт.' ? Math.min(3, axis.max) : 3;
            for (let i = 1; i <= divisions; i++) {
                const value = axis.max * (i / divisions);
                ticks.push(unit === 'шт.' ? Math.round(value) : value);
            }
        }
        const labels = [unit, '0', lowerLabel, ...ticks.map(tick => format.format(tick))];
        const left = Math.max(...labels.map(label => label.length)) * 6 + 6;
        const rightInset = 7;
        const minWidth = left + rightInset + days.length * 14;
        const width = Math.max(540, minWidth);
        return {left, right: width - rightInset, top, bottom, zero, width, minWidth, bars, countScale, lineScales, axis, ticks, unit, lowerLabel};
    }
    function y(bounds, value, range) {
        const n = Number(value);
        if (n === 0) return bounds.zero;
        return n < 0
            ? bounds.zero + n / range.min * (bounds.bottom - bounds.zero)
            : bounds.zero - n / range.max * (bounds.zero - bounds.top);
    }
    function draw(group, days, bounds) {
        group.replaceChildren();
        const {left, right, top, bottom, zero, bars, countScale, axis, ticks, unit, lowerLabel} = bounds;
        if (!axis) return;
        function add(tag, attrs, text) {
            const node = document.createElementNS(group.namespaceURI, tag);
            Object.entries(attrs).forEach(([key, value]) => node.setAttribute(key, value));
            if (text !== undefined) node.textContent = text;
            group.append(node);
        }
        const step = (right - left) / Math.max(1, days.length);
        const width = step - 2;
        if (unit) add('text', {x: left - 5, y: top - 8, 'text-anchor': 'end'}, unit);
        function mark(py, label, cls = 'oz-grid') {
            add('line', {x1: left, x2: right, y1: py, y2: py, class: cls});
            add('text', {x: left - 5, y: py + 3, 'text-anchor': 'end'}, label);
        }
        for (const tick of ticks) mark(y(bounds, tick, axis), format.format(tick));
        if (lowerLabel) mark(bottom, lowerLabel);
        days.forEach((day, i) => {
            const x = left + (i + 0.5) * step;
            for (const key of bars) {
                if (day[key] == null) continue;
                const sales = key === 'sales_units';
                const inset = sales && bars.includes('orders_count') && day.orders_count > 0 && day[key] >= day.orders_count;
                const barWidth = inset ? width * 0.8 : width;
                const py = y(bounds, day[key], countScale);
                add('rect', {x: x - barWidth / 2, y: py, width: barWidth, height: zero - py,
                    class: sales ? 'oz-units-sales' : 'oz-units-orders'});
            }
        });
        mark(zero, '0', 'oz-zero');
    }
    return {layout, draw, y, bindHeightHandle, defaultHeight};
})();
