(() => {
    const root = document.querySelector('.agent-page');
    if (!root) return;
    const message = document.getElementById('agent-message');
    const form = document.getElementById('agent-create');
    const secret = document.getElementById('agent-secret');
    const token = document.getElementById('agent-token');
    const tell = (text) => {
        message.textContent = text;
    };
    async function api(path, options = {}) {
        const response = await fetch('/api/ai-agents/keys' + path, {
            ...options,
            credentials: 'same-origin',
            cache: 'no-store',
            headers: {
                'Content-Type': 'application/json',
                Accept: 'application/json',
                'X-Agent-Management': '1',
            },
        });
        if (response.status === 204) return null;
        const data = await response.json();
        if (!response.ok)
            throw new Error(
                typeof data.detail === 'string'
                    ? data.detail
                    : data.error || 'Не удалось выполнить запрос. Проверьте данные и повторите.',
            );
        return data;
    }
    async function load() {
        const data = await api('');
        const body = document.getElementById('agent-keys');
        body.replaceChildren();
        document.getElementById('agent-empty').hidden = data.keys.length !== 0;
        for (const key of data.keys) {
            const row = document.createElement('tr');
            for (const value of [
                key.name,
                key.id,
                new Date(key.expires_at).toLocaleString('ru-RU'),
                key.active ? 'Активен' : 'Истёк',
            ]) {
                const cell = document.createElement('td');
                cell.textContent = value;
                row.append(cell);
            }
            const cell = document.createElement('td');
            const button = document.createElement('button');
            button.textContent = 'Отозвать';
            button.setAttribute('aria-label', 'Отозвать ключ ' + key.name);
            button.onclick = async () => {
                if (!window.confirm('Отозвать ключ «' + key.name + '»? Подключение потеряет доступ.')) return;
                button.disabled = true;
                try {
                    await api('/' + encodeURIComponent(key.id), { method: 'DELETE' });
                    token.value = '';
                    secret.hidden = true;
                    await load();
                    tell('Ключ отозван.');
                } catch (error) {
                    tell(error.message);
                    button.disabled = false;
                }
            };
            cell.append(button);
            row.append(cell);
            body.append(row);
        }
    }
    if (form) form.onsubmit = async (event) => {
        event.preventDefault();
        const submit = form.querySelector('button');
        submit.disabled = true;
        token.value = '';
        secret.hidden = true;
        try {
            const data = await api('', {
                method: 'POST',
                body: JSON.stringify({
                    name: form.elements.name.value.trim(),
                    days: Number(form.elements.days.value),
                }),
            });
            token.value = data.token;
            secret.hidden = false;
            token.focus();
            tell('Подключение создано. Сохраните ключ.');
            await load();
        } catch (error) {
            tell(error.message);
        } finally {
            submit.disabled = false;
        }
    };
    const copy = text => window.CheckStockAgentClipboard(text, message);
    if (document.getElementById('agent-copy-key')) document.getElementById('agent-copy-key').onclick = () => copy(token.value);
    if (document.getElementById('agent-hide-key')) document.getElementById('agent-hide-key').onclick = () => {
        token.value = '';
        secret.hidden = true;
        tell('');
    };
    if (document.getElementById('agent-refresh')) document.getElementById('agent-refresh').onclick = () => load().catch((error) => tell(error.message));
    if (form) window.addEventListener('pagehide', () => {
        token.value = '';
        secret.hidden = true;
        tell('');
    });
    if (form) load().catch((error) => tell(error.message));
})();
