window.OzonTableLayout = (() => {
    function anchorFilter(button, menu, close) {
        const viewport = button.closest('.ue1c-table-wrap');
        const productHeader = viewport.querySelector('thead th[data-column-group="product"]');
        menu.classList.add('ozon-column-filter');

        function position(anchor, bounds) {
            const left = Math.max(4, bounds.left);
            const right = Math.min(window.innerWidth - 4, bounds.left + viewport.clientWidth);
            const below = window.innerHeight - anchor.bottom - 8;
            const above = anchor.top - 8;
            const openAbove = below < 180 && above > below;
            menu.style.maxWidth = Math.max(0, right - left) + 'px';
            menu.style.maxHeight = Math.max(0, openAbove ? above : below) + 'px';
            menu.style.left = Math.max(left, Math.min(anchor.left, right - menu.offsetWidth)) + 'px';
            menu.style.top = openAbove ? 'auto' : anchor.bottom + 4 + 'px';
            menu.style.bottom = openAbove ? window.innerHeight - anchor.top + 4 + 'px' : 'auto';
        }

        function follow() {
            const anchor = button.getBoundingClientRect();
            const bounds = viewport.getBoundingClientRect();
            const visibleLeft = productHeader && !productHeader.contains(button) ? productHeader.getBoundingClientRect().right : bounds.left;
            if (!button.isConnected || anchor.right <= Math.max(0, visibleLeft) ||
                anchor.left >= Math.min(window.innerWidth, bounds.right) ||
                anchor.bottom <= Math.max(0, bounds.top) || anchor.top >= Math.min(window.innerHeight, bounds.bottom)) {
                close();
                return;
            }
            position(anchor, bounds);
        }

        function onScroll(event) {
            if (!menu.contains(event.target)) follow();
        }

        function onTransitionEnd(event) {
            if (event.target.contains(button)) follow();
        }

        position(button.getBoundingClientRect(), viewport.getBoundingClientRect());
        const observer = new ResizeObserver(follow);
        observer.observe(viewport);
        observer.observe(button.closest('th'));
        window.addEventListener('resize', follow);
        window.addEventListener('scroll', onScroll, true);
        document.addEventListener('transitionend', onTransitionEnd);
        return () => {
            observer.disconnect();
            window.removeEventListener('resize', follow);
            window.removeEventListener('scroll', onScroll, true);
            document.removeEventListener('transitionend', onTransitionEnd);
            menu.classList.remove('ozon-column-filter');
            for (const property of ['left', 'top', 'bottom', 'max-width', 'max-height']) menu.style.removeProperty(property);
        };
    }

    function resizedColumnUnits(heading, totalUnits, pixels) {
        const table = heading.closest('table');
        const available = table.parentElement.clientWidth;
        const unit = parseFloat(getComputedStyle(table).minWidth) / totalUnits;
        const currentUnits = Math.round(totalUnits * heading.getBoundingClientRect().width / table.getBoundingClientRect().width);
        const otherUnits = totalUnits - currentUnits;
        if (otherUnits > 0 && pixels < available - otherUnits * unit) {
            return pixels * otherUnits / (available - pixels);
        }
        return pixels / unit;
    }

    return {anchorFilter, resizedColumnUnits};
})();
