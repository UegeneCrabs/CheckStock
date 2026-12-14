(() => {
    function displayDate(iso) {
        const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || '');
        return match ? `${match[3]}.${match[2]}.${match[1]}` : '';
    }
    function isoDate(value) {
        const match = /^(\d{2})\.(\d{2})\.(\d{4})$/.exec((value || '').trim());
        if (!match) return null;
        const iso = `${match[3]}-${match[2]}-${match[1]}`;
        const parsed = new Date(`${iso}T12:00:00Z`);
        return !Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === iso ? iso : null;
    }
    function selectOnEntry(input) {
        // A mouse click can move the caret after focus. Keep a drag or a second click intact.
        let entering = false;
        input.addEventListener('pointerdown', () => {
            entering = document.activeElement !== input;
        });
        input.addEventListener('focus', () => {
            if (!entering) input.select();
        });
        input.addEventListener('click', () => {
            if (entering && input.selectionStart === input.selectionEnd) input.select();
            entering = false;
        });
        input.addEventListener('blur', () => { entering = false; });
        input.addEventListener('pointercancel', () => { entering = false; });
    }

    function connectPicker(input, native, button) {
        selectOnEntry(input);
        button.addEventListener('click', () => {
            native.value = isoDate(input.value) || '';
            if (native.showPicker) {
                native.showPicker();
                return;
            }
            // Older browsers may ignore click() on an invisible date input.
            native.removeAttribute('aria-hidden');
            native.setAttribute('aria-label', button.getAttribute('aria-label'));
            native.classList.add('report-date-fallback');
            native.addEventListener('blur', () => {
                native.classList.remove('report-date-fallback');
                native.setAttribute('aria-hidden', 'true');
            }, { once: true });
            native.focus();
            native.click();
        });
        native.addEventListener('change', event => {
            event.stopPropagation();
            input.value = displayDate(native.value);
            input.dispatchEvent(new Event('input', { bubbles: true }));
            input.dispatchEvent(new Event('change', { bubbles: true }));
        });
    }

    function bindDatePicker(input) {
        connectPicker(input, document.getElementById(input.id + '-native'), input.parentElement.querySelector('button'));
    }

    function enhanceDate(native, label) {
        if (native.parentElement.classList.contains('report-date')) return native.parentElement;
        const wrap = document.createElement('span');
        wrap.className = 'report-date';
        const text = document.createElement('input');
        text.type = 'text';
        text.placeholder = 'ДД.ММ.ГГГГ';
        text.autocomplete = 'off';
        text.setAttribute('aria-label', label);
        text.required = native.required;
        native.required = false;
        native.tabIndex = -1;
        native.setAttribute('aria-hidden', 'true');
        const button = document.createElement('button');
        button.type = 'button';
        button.setAttribute('aria-label', 'Открыть календарь. ' + label);
        native.before(wrap);
        wrap.append(text, button, native);
        text.value = displayDate(native.value);
        text.disabled = button.disabled = native.disabled;
        text.addEventListener('input', () => {
            native.value = isoDate(text.value) || '';
            text.setCustomValidity(text.value && !native.value ? 'Введите дату в формате ДД.ММ.ГГГГ' : '');
        });
        connectPicker(text, native, button);
        return wrap;
    }

    // Only the original ISO controls have names. The visible fields own focus and validation.
    function bindPeriod(start, end) {
        const first = enhanceDate(start, 'Начало периода');
        const last = enhanceDate(end, 'Конец периода');
        const from = first.querySelector('input[type=text]');
        const to = last.querySelector('input[type=text]');
        return {
            from, to,
            set(startDay, endDay) {
                start.value = startDay;
                end.value = endDay;
                from.value = displayDate(start.value);
                to.value = displayDate(end.value);
                from.setCustomValidity('');
                to.setCustomValidity('');
            },
            disable(disabled) {
                for (const field of [first, last]) {
                    field.querySelectorAll('input, button').forEach(control => { control.disabled = disabled; });
                }
            },
        };
    }

    document.querySelectorAll('form[data-report-period]').forEach(form => {
        bindPeriod(form.elements.date_from, form.elements.date_to);
    });

    function segments(days, value, start, end) {
        const result = [];
        let current = [];
        for (let index = start; index <= end; index++) {
            const measured = value(days[index]);
            if (measured === null || measured === undefined) {
                if (current.length) result.push(current);
                current = [];
            } else current.push({ index, value: measured });
        }
        if (current.length) result.push(current);
        return result;
    }
    window.CheckStockReportDaily = { displayDate, isoDate, bindDatePicker, bindPeriod, segments };
})();
