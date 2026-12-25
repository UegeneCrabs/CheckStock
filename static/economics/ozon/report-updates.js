window.OzonReportUpdates = (() => {
    'use strict';
    function stamp(report) {
        const time = report?.published_at || '';
        const fraction = (time.match(/\.(\d+)/) || [])[1] || '';
        return Date.parse(time) * 1000 + Number(fraction.padEnd(6, '0').slice(3, 6));
    }

    function newer(next, current) {
        return Boolean(next?.version && (!current?.version || (next.version !== current.version && stamp(next) >= stamp(current))));
    }

    function watch(url, shown, apply, { credentials, onUnauthorized } = {}) {
        const controller = new AbortController();
        let wanted = null;
        let loading = false;
        let checking = false;
        let retry;
        async function flush() {
            if (controller.signal.aborted || loading || document.hidden || !newer(wanted, shown())) return;
            loading = true;
            try {
                await apply(wanted, controller.signal);
            } catch {
            } finally {
                loading = false;
                if (!controller.signal.aborted && newer(wanted, shown())) {
                    clearTimeout(retry);
                    retry = setTimeout(flush, 2000);
                }
            }
        }
        function announce(report) {
            if (newer(report, wanted)) wanted = report;
            void flush();
        }
        async function check() {
            if (document.hidden || checking) return;
            checking = true;
            try {
                const response = await fetch(url, { signal: controller.signal, credentials, cache: 'no-store', headers: { Accept: 'application/json' } });
                if (response.status === 401 && !controller.signal.aborted) onUnauthorized?.();
                if (response.ok) announce(await response.json());
            } catch {
            } finally {
                checking = false;
            }
        }
        let stream;
        function connect() {
            if (stream || document.hidden || !window.EventSource) return;
            stream = new EventSource(url.replace('/table-version?', '/table-events?'), { withCredentials: credentials === 'include' });
            stream.onmessage = event => announce(JSON.parse(event.data));
        }
        function visibilityChanged() {
            if (document.hidden) {
                stream?.close();
                stream = null;
            } else {
                connect();
                void check();
            }
        }
        connect();
        const timer = setInterval(check, 30000);
        window.addEventListener('focus', check);
        window.addEventListener('online', check);
        document.addEventListener('visibilitychange', visibilityChanged);
        void check();
        return () => {
            controller.abort();
            stream?.close();
            clearTimeout(retry);
            clearInterval(timer);
            window.removeEventListener('focus', check);
            window.removeEventListener('online', check);
            document.removeEventListener('visibilitychange', visibilityChanged);
        };
    }
    return { watch, newer };
})();
