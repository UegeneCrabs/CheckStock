window.OzonHistoryBars = (() => {
    'use strict';
    const format = new Intl.NumberFormat('ru-RU', {maximumFractionDigits: 4});
    const barKeys = ['orders_count', 'sales_units'];
    const defaultHeight = 180, minHeight = 120, maxHeight = 600;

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
        return {min, max: min === max ? 1 : max};
    }
    function layout(days, visibleBars, lines, height = defaultHeight) {
        const bars = barKeys.filter(key => visibleBars.includes(key));
        const counts = days.flatMap(day => bars.map(key => day[key]));
        const previous = lines.find(line => line.key === 'previous_orders');
        const countScale = scale(counts.concat(previous?.values || []));
        const lineScales = {};
        let axis = countScale, unit = 'шт.';
        for (const line of lines) {
            const range = line.key === 'previous_orders' ? countScale : scale(line.values);
            if (!range) continue;
            lineScales[line.key] = range;
            if (!axis) { axis = range; unit = line.unit; }
        }
        const ticks = [];
        if (axis) {
            for (const limit of [axis.min, axis.max]) {
                if (!limit) continue;
                const divisions = unit === 'шт.' ? Math.min(3, Math.abs(limit)) : 3;
                for (let i = 1; i <= divisions; i++) {
                    const value = limit * (i / divisions);
                    ticks.push(unit === 'шт.' ? Math.round(value) : value);
                }
            }
            ticks.push(0);
        }
        const labels = [unit, ...ticks.map(tick => format.format(tick))];
        const left = Math.max(...labels.map(label => label.length)) * 6 + 6;
        const rightInset = 7;
        const minWidth = left + rightInset + days.length * 14;
        const width = Math.max(540, minWidth);
        return {left, right: width - rightInset, top: 20, bottom: height - 30, width, minWidth, bars, countScale, lineScales, axis, ticks, unit};
    }
    function y(bounds, value, range) {
        return bounds.bottom - (Number(value) - range.min) / (range.max - range.min) * (bounds.bottom - bounds.top);
    }
    function draw(group, days, bounds) {
        group.replaceChildren();
        const {left, right, top, bottom, bars, countScale, axis, ticks, unit} = bounds;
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
        for (const tick of ticks) {
            const py = y(bounds, tick, axis);
            add('line', {x1: left, x2: right, y1: py, y2: py, class: 'oz-grid'});
            add('text', {x: left - 5, y: py + 3, 'text-anchor': 'end'}, format.format(tick));
        }
        days.forEach((day, i) => {
            const x = left + (i + 0.5) * step;
            for (const key of bars) {
                if (day[key] == null) continue;
                const sales = key === 'sales_units';
                const inset = sales && bars.includes('orders_count') && day.orders_count > 0 && day[key] >= day.orders_count;
                const barWidth = inset ? width * 0.8 : width;
                const py = y(bounds, day[key], countScale);
                add('rect', {x: x - barWidth / 2, y: py, width: barWidth, height: bottom - py,
                    class: sales ? 'oz-units-sales' : 'oz-units-orders'});
            }
        });
    }
    return {layout, draw, y, bindHeightHandle, defaultHeight};
})();
