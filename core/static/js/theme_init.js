/* /core/static/js/theme_init.js */

(function() {
    const originalWarn = console.warn;
    console.warn = function(...args) {
        if (args[0] && typeof args[0] === 'string' && /\bcdn\.tailwindcss\.com\b/.test(args[0])) {
            return;
        }
        originalWarn.apply(console, args);
    };
})();

window.tailwind = window.tailwind || {};
window.tailwind.config = {
    darkMode: 'class',
    theme: {
        extend: {
            colors: {
                gray: {
                    850: '#1f2937',
                    900: '#111827',
                    950: '#0b0f19',
                }
            }
        }
    }
};


(function() {
    try {
        // Apply navigation geometry before the first paint, including direct page loads.
        const sidebar = localStorage.getItem('panel_sidebar');
        const dock = localStorage.getItem('panel_dock');
        document.documentElement.dataset.sidebar = ['hover', 'icons'].includes(sidebar) ? sidebar : 'expanded';
        document.documentElement.dataset.dock = ['auto', 'icons'].includes(dock) ? dock : 'fixed';

        let theme = localStorage.getItem('theme');
        if (!theme || theme === 'system') {
            theme = window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
        }
        const isDark = theme === 'dark' || theme === 'amoled';
        if (isDark) {
            document.documentElement.classList.add('dark');
        } else {
            document.documentElement.classList.remove('dark');
        }

        if (theme === 'amoled') {
            document.documentElement.classList.add('amoled');
        } else {
            document.documentElement.classList.remove('amoled');
        }

        const perfMode = localStorage.getItem('perf_mode') === '1';
        if (perfMode) {
            document.documentElement.classList.add('perf-mode');
        }

        const a11yMode = localStorage.getItem('a11y_mode') === '1';
        if (a11yMode) {
            document.documentElement.classList.add('a11y-mode');
        }
    } catch (e) {
        console.error(e);
    }
})();
