(() => {
    const text = document.getElementById('agent-instruction-text');
    const status = document.getElementById('agent-instruction-status');
    const viewer = document.getElementById('agent-instruction-viewer');
    if (viewer) {
        const controls = Array.from(document.querySelectorAll('#agent-instruction-sections button'));
        const heading = document.getElementById('agent-instruction-heading');
        const panel = document.getElementById('agent-instruction-panel');
        fetch(viewer.dataset.instructionUrl, { cache: 'no-store' })
            .then(response => { if (!response.ok) throw new Error('load'); return response.text(); })
            .then(value => {
                const sections = CheckStockInstructionSections.parse(value);
                const show = control => {
                    text.textContent = sections.get(control.dataset.section);
                    heading.textContent = control.textContent;
                    controls.forEach(item => item.setAttribute('aria-pressed', String(item === control)));
                    text.scrollTop = 0;
                };
                controls.forEach(control => { control.disabled = false; control.onclick = () => show(control); });
                show(controls[0]);
                panel.setAttribute('aria-busy', 'false');
                status.textContent = '';
            })
            .catch(() => {
                panel.setAttribute('aria-busy', 'false');
                status.textContent = 'Не удалось загрузить инструкцию. Обновите страницу.';
            });
    }
})();
