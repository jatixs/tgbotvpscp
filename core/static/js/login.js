/* /core/static/js/login.js */

let enteringDashboard = false;

function allowLoginMotion() {
    return !document.documentElement.matches('.perf-mode, .a11y-mode') &&
        !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

function enterDashboard(profile) {
    if (enteringDashboard) return;
    enteringDashboard = true;
    const navigate = () => window.location.replace('/');
    if (!allowLoginMotion() || document.hidden) return navigate();
    const card = document.getElementById('main-card');
    const template = document.getElementById('welcome-template');
    if (!card || !template || !profile?.name) return navigate();

    const content = template.content.cloneNode(true);
    const avatar = content.querySelector('.welcome-avatar');
    const name = profile.name.trim();
    content.querySelector('.welcome-hello').textContent = document.documentElement.lang === 'ru' ? 'Привет' : 'Hello';
    content.querySelector('bdi').textContent = name;
    avatar.querySelector('span').textContent = Array.from(name)[0]?.toUpperCase() || '?';
    if (profile.avatar) {
        const image = new Image();
        image.alt = '';
        image.referrerPolicy = 'no-referrer';
        image.onload = () => image.classList.add('is-ready');
        image.src = profile.avatar;
        avatar.append(image);
    }
    // Keep the glass card and its surrounding controls in place.
    if (!card.dataset.welcome) card.style.minHeight = card.offsetHeight + 'px';
    card.replaceChildren(content);
    card.classList.add('is-welcoming');
    window.setTimeout(() => {
        document.body.classList.add('auth-complete');
        window.setTimeout(navigate, 260);
    }, 1550);
}

function initPasswordLogin() {
    const form = document.getElementById('credentials-form');
    if (!form) return;
    const id = form.elements.user_id;
    const password = form.elements.password;
    const submit = form.querySelector('button[type="submit"]');
    const error = document.getElementById('credentials-error');
    form.noValidate = true;

    function clearError() {
        error.classList.add('hidden');
        error.textContent = '';
        delete error.dataset.i18n;
        for (const field of [id, password]) field.removeAttribute('aria-invalid');
    }

    function showError(key, fields = []) {
        error.dataset.i18n = key;
        error.textContent = window.I18N[key] || window.I18N.login_unavailable;
        error.classList.remove('hidden');
        for (const field of fields) field.setAttribute('aria-invalid', 'true');
        fields[0]?.focus();
        if (fields.length && allowLoginMotion()) {
            form.animate?.([0, -6, 5, -3, 2, 0].map(x => ({ transform: `translateX(${x}px)` })),
                { duration: 360, easing: 'ease-in-out' });
        }
    }

    form.addEventListener('input', clearError);
    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (submit.disabled || enteringDashboard) return;
        clearError();
        id.value = id.value.trim();
        if (!/^[1-9][0-9]*$/.test(id.value) || !Number.isSafeInteger(Number(id.value))) {
            return showError('login_invalid_id', [id]);
        }
        if (!password.value) return showError('login_missing_password', [password]);

        submit.disabled = true;
        id.readOnly = password.readOnly = true;
        form.setAttribute('aria-busy', 'true');
        try {
            const response = await fetch(form.action, {
                method: 'POST', headers: { Accept: 'application/json' },
                body: new FormData(form), redirect: 'error'
            });
            if (response.status === 429) return showError('login_rate_limited');
            const data = await response.json();
            if (response.ok && data.status === 'ok') {
                password.value = '';
                enterDashboard(data.welcome);
            } else if (response.status === 403 && data.error === 'invalid_credentials') {
                id.value = password.value = '';
                showError('login_invalid_credentials', [id, password]);
            } else if (data.error === 'telegram_only') {
                password.value = '';
                showError('login_telegram_only');
            } else {
                showError('login_unavailable');
            }
        } catch {
            showError('login_unavailable');
        } finally {
            form.removeAttribute('aria-busy');
            id.readOnly = password.readOnly = false;
            submit.disabled = enteringDashboard;
        }
    });
}

// --- Cookie Management ---
function acceptCookies() {
    localStorage.setItem('cookie_consent', 'true');
    const banner = document.getElementById('cookieConsent');
    if (banner) banner.classList.add('translate-y-full');
}

// --- Telegram Auth Widget (OIDC / Legacy) ---
async function onTelegramAuth(data) {
    if (!data) return;
    if (data.error) {
        if (data.error === 'popup_closed') {
            console.log("Telegram login popup closed by user.");
            return;
        }
        console.error("Telegram Auth error:", data.error);
        const errTitle = (typeof window.I18N !== 'undefined' && window.I18N.web_error_short) ? window.I18N.web_error_short : "Auth Error";
        if (window.showModalAlert) await window.showModalAlert("Error: " + data.error, errTitle);
        else alert(errTitle + ": " + data.error);
        return;
    }
    console.log("Telegram Auth", data);
    acceptCookies();
    try {
        const payload = data.id_token ? { id_token: data.id_token, user: data.user } : data;
        const response = await fetch('/api/auth/telegram', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(payload)
        });
        
        const d = await response.json();
        if (response.ok && d.status === 'ok') {
            enterDashboard(d.welcome);
        } else {
            const userObj = (data && data.user) ? data.user : (data || {});
            const uid = userObj.id || userObj.sub || "";
            const uname = userObj.preferred_username || userObj.username || uid;
            
            if (response.status === 403) {
                const title = (typeof window.I18N !== 'undefined' && window.I18N.login_access_denied) ? window.I18N.login_access_denied : "Access Denied";
                const rawTemplate = (typeof window.I18N !== 'undefined' && window.I18N.login_unauthorized)
                    ? window.I18N.login_unauthorized.replace(/<br\s*\/?>/gi, '\n').replace(/<\/?b>/gi, '')
                    : "User @{username} is not authorized.\n\nPlease ask the administrator to add your ID: {id}";
                const alertMessage = rawTemplate
                    .replace('{username}', String(uname))
                    .replace('{id}', String(uid));

                if (window.showModalAlert) {
                    await window.showModalAlert(alertMessage, title);
                } else {
                    alert(`${title}\n\n${alertMessage}`);
                }
            } else {
                const errTitle = (typeof window.I18N !== 'undefined' && window.I18N.web_error_short) ? window.I18N.web_error_short : "Auth Error";
                if (window.showModalAlert) await window.showModalAlert("Error: " + (d.error || "Unknown"), errTitle);
                else alert(errTitle + ": " + (d.error || "Unknown"));
            }
        }
    } catch (e) {
        console.error(e);
        const errTitle = (typeof window.I18N !== 'undefined' && window.I18N.web_conn_error_short) ? window.I18N.web_conn_error_short : "Conn Error";
        if (window.showModalAlert) await window.showModalAlert(String(e), errTitle);
    }
}
window.onTelegramAuth = onTelegramAuth;

let magicIdModeActive = false;

function hasTelegramAuthWidget() {
    const container = document.getElementById('telegram-widget-container');
    return Boolean(
        (typeof window.TG_CLIENT_ID !== 'undefined' && window.TG_CLIENT_ID) ||
        (container && container.querySelector('script'))
    );
}

function toggleTelegramLoginMode(mode) {
    if (localStorage.getItem('telegram_only_mode') === '1' || (typeof window.TELEGRAM_ONLY_MODE !== 'undefined' && window.TELEGRAM_ONLY_MODE)) {
        return;
    }
    const container = document.getElementById('telegram-widget-container');
    const magicForm = document.getElementById('magic-link-form');
    const switchToIdBtn = document.getElementById('switch-to-id-btn');
    const loginOrSeparator = document.getElementById('login-or-separator');
    const passwordLoginToggleBtn = document.getElementById('password-login-toggle-btn');
    const backArrow = document.getElementById('back-arrow');
    if (!container || !magicForm) return;

    if (mode === 'id') {
        magicIdModeActive = true;
        container.classList.add('hidden');
        if (switchToIdBtn) switchToIdBtn.classList.add('hidden');
        if (loginOrSeparator) loginOrSeparator.classList.add('hidden');
        if (passwordLoginToggleBtn) passwordLoginToggleBtn.classList.add('hidden');
        showFormElement(magicForm);
        if (backArrow) {
            backArrow.classList.remove('hidden');
            backArrow.onclick = () => toggleTelegramLoginMode('widget');
        }
    } else {
        magicIdModeActive = false;
        magicForm.classList.add('hidden');
        if (backArrow) {
            backArrow.classList.add('hidden');
            backArrow.onclick = null;
        }
        showFormElement(container);
        if (loginOrSeparator) showFormElement(loginOrSeparator);
        if (switchToIdBtn) showFormElement(switchToIdBtn);
        if (passwordLoginToggleBtn) showFormElement(passwordLoginToggleBtn);
    }
}
window.toggleTelegramLoginMode = toggleTelegramLoginMode;

// --- UI Logic: Language & Slider ---

function updateLangSlider(lang) {
    const slider = document.getElementById('lang-slider-bg');
    const btnRu = document.getElementById('btn-ru');
    const btnEn = document.getElementById('btn-en');

    if (slider) {
        slider.style.transition = 'transform 0.6s cubic-bezier(0.34, 1.56, 0.64, 1)';
        slider.style.willChange = 'transform';

        if (lang === 'en') {
            slider.style.transform = 'translate3d(100%, 0, 0)';
        } else {
            slider.style.transform = 'translate3d(0, 0, 0)';
        }
    }

    if (btnRu && btnEn) {
        btnRu.style.outline = 'none';
        btnEn.style.outline = 'none';

        const transition = 'all 0.4s ease';
        btnRu.style.transition = transition;
        btnEn.style.transition = transition;

        if (lang === 'ru') {
            btnRu.style.opacity = '1';
            btnRu.style.transform = 'scale(1.1)';
            btnRu.style.filter = 'drop-shadow(0 0 8px rgba(255,255,255,0.3))';

            btnEn.style.opacity = '0.4';
            btnEn.style.transform = 'scale(0.9)';
            btnEn.style.filter = 'none';

            btnRu.querySelector('span')?.classList.add('font-bold');
            btnEn.querySelector('span')?.classList.remove('font-bold');
        } else {
            btnEn.style.opacity = '1';
            btnEn.style.transform = 'scale(1.1)';
            btnEn.style.filter = 'drop-shadow(0 0 8px rgba(255,255,255,0.3))';

            btnRu.style.opacity = '0.4';
            btnRu.style.transform = 'scale(0.9)';
            btnRu.style.filter = 'none';

            btnEn.querySelector('span')?.classList.add('font-bold');
            btnRu.querySelector('span')?.classList.remove('font-bold');
        }
    }
}
window.updateLangSlider = updateLangSlider;

function setLoginLanguage(lang) {
    document.cookie = "guest_lang=" + lang + "; path=/; max-age=31536000";
    updateLangSlider(lang);

    const selectedDict = typeof window.I18N_ALL !== 'undefined' ? Reflect.get(window.I18N_ALL, lang) : null;
    if (selectedDict) {
        window.I18N = selectedDict;

        const elements = document.querySelectorAll('[data-i18n]');
        elements.forEach(el => {
            el.style.transition = 'opacity 0.2s ease';
            el.style.opacity = '0';
        });

        setTimeout(() => {
            elements.forEach(el => {
                const key = el.getAttribute('data-i18n');
                const translated = key ? Reflect.get(selectedDict, key) : null;
                if (translated) {
                    if (el.tagName === 'INPUT') el.placeholder = translated;
                    else window.setSafeHTML(el, translated);
                }
                el.style.opacity = '1';
            });

            const webTitle = Reflect.get(selectedDict, 'web_title');
            if (webTitle) document.title = webTitle;

            const gh = document.querySelector('a[title="GitHub"]');
            const ghTooltip = Reflect.get(selectedDict, 'login_github_tooltip');
            if (gh && ghTooltip) gh.title = ghTooltip;

            const sp = document.querySelector('button[title="Support"]');
            const spTooltip = Reflect.get(selectedDict, 'login_support_tooltip');
            if (sp && spTooltip) sp.title = spTooltip;
        }, 200);
    }
}
window.setLoginLanguage = setLoginLanguage;

// --- UI Logic: Modals ---
function openSupportModal() {
    const modal = document.getElementById('support-modal');
    if (modal) {
        modal.classList.remove('hidden');
        modal.classList.add('flex');
        document.body.style.overflow = 'hidden';
    }
}

function closeSupportModal() {
    const modal = document.getElementById('support-modal');
    if (modal) {
        modal.classList.add('hidden');
        modal.classList.remove('flex');
        document.body.style.overflow = '';
    }
}
window.openSupportModal = openSupportModal;
window.closeSupportModal = closeSupportModal;

function showFormElement(el) {
    if (!el) return;
    el.classList.remove('hidden');
    el.classList.remove('animate-fade-in-up');
    void el.offsetWidth; // trigger reflow
    el.classList.add('animate-fade-in-up');
}

// --- UI Logic: Forms Switcher ---
function toggleForms(target) {
    const magic = document.getElementById('magic-form');
    const password = document.getElementById('password-form');
    const reset = document.getElementById('reset-form');
    const setPass = document.getElementById('set-password-form');
    const errorBlock = document.getElementById('reset-error-block');
    const backArrow = document.getElementById('back-arrow');

    [magic, password, reset, setPass].forEach(el => { el?.classList.add('hidden'); });
    if (errorBlock) errorBlock.classList.add('hidden');

    // Show/Hide Back Arrow based on context
    if (backArrow) {
        if (target === 'password') {
            backArrow.classList.remove('hidden');
            backArrow.onclick = () => toggleForms('magic');
        } else if (target === 'reset') {
            backArrow.classList.remove('hidden');
            backArrow.onclick = () => toggleForms('password');
        } else {
            backArrow.classList.add('hidden');
        }
    }

    if (target === 'password') showFormElement(password);
    else if (target === 'reset') showFormElement(reset);
    else if (target === 'set-password') showFormElement(setPass);
    else showFormElement(magic);
}

// --- API: Reset Password Request ---
async function requestPasswordReset() {
    const userIdInput = document.getElementById('reset_user_id');
    const btn = document.getElementById('btn-reset-send');
    const errorBlock = document.getElementById('reset-error-block');
    const adminLinkBtn = document.getElementById('admin-link-btn');
    const container = document.getElementById('forms-container');
    const backArrow = document.getElementById('back-arrow');

    if (!userIdInput || !btn) return;

    const userId = userIdInput.value.trim();
    if (!userId) {
        userIdInput.focus();
        return;
    }

    const btnLabel = btn.querySelector('[data-i18n]') || btn;
    const originalText = btnLabel.textContent;
    btn.disabled = true;
    btnLabel.textContent = "...";
    if (errorBlock) errorBlock.classList.add('hidden');

    try {
        const response = await fetch('/api/login/reset', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                user_id: userId
            })
        });

        const data = await response.json();

        if (response.ok) {
            // Hide back arrow on success screen
            if (backArrow) backArrow.classList.add('hidden');

            const title = (window.I18N && window.I18N.login_link_sent_title) || "Link Sent!";
            const desc = (window.I18N && window.I18N.login_link_sent_desc) || "Check your Telegram messages.";
            const btnText = (window.I18N && window.I18N.login_go_to_bot) || "Go to Bot";
            const botLink = (typeof window.BOT_USERNAME !== 'undefined' && window.BOT_USERNAME) ? `https://t.me/${window.BOT_USERNAME}` : "#";

            window.setSafeHTML(container, `
                <div class="text-center py-8 animate-fade-in-up">
                    <div class="w-16 h-16 bg-blue-500/10 rounded-full flex items-center justify-center mx-auto mb-4 border border-blue-500/20">
                        <svg class="w-8 h-8 text-blue-500 ml-[-2px] mt-[2px]" fill="currentColor" viewBox="0 0 24 24">
                            <path d="M20.665 3.717l-17.73 6.837c-1.21.486-1.203 1.161-.222 1.462l4.552 1.42 10.532-6.645c.498-.303.953-.14.579.192l-8.533 7.701h-.002l.002.001-.314 4.692c.46 0 .663-.211.921-.46l2.211-2.15 4.599 3.397c.848.467 1.457.227 1.668-.785l3.019-14.228c.309-1.239-.473-1.8-1.282-1.434z"></path>
                        </svg>
                    </div>
                    <h3 class="text-lg font-bold text-gray-900 dark:text-white mb-2">${title}</h3>
                    <p class="text-sm text-gray-500 dark:text-gray-400">${desc}</p>
                    <a href="${botLink}" target="_blank" class="inline-block mt-6 px-6 py-3 bg-blue-600 hover:bg-blue-500 text-white rounded-xl font-bold transition shadow-lg shadow-blue-500/20">${btnText}</a>
                </div>
            `);
        } else {
            if (data.error === 'not_found' && errorBlock) {
                const errMsg = (window.I18N && window.I18N.login_error_user_not_found) || "User not found.";
                const errP = errorBlock.querySelector('p');
                if (errP) errP.textContent = errMsg;

                errorBlock.classList.remove('hidden');
                if (data.admin_url && adminLinkBtn) {
                    adminLinkBtn.href = data.admin_url;
                }
            } else {
                const errTitle = (typeof window.I18N !== 'undefined' && window.I18N.web_error_short) ? window.I18N.web_error_short : "Error";
                if (window.showModalAlert) await window.showModalAlert("Error: " + (data.error || "Unknown"), errTitle);
                else alert(errTitle + ": " + (data.error || "Unknown"));
            }
        }
    } catch (e) {
        const netErrTitle = (typeof window.I18N !== 'undefined' && window.I18N.web_conn_error_short) ? window.I18N.web_conn_error_short : "Conn Error";
        const netErrMsg = (typeof window.I18N !== 'undefined' && window.I18N.web_conn_error) ? window.I18N.web_conn_error.replace('{error}', e) : "Connection error: " + e;
        if (window.showModalAlert) await window.showModalAlert(netErrMsg, netErrTitle);
    } finally {
        if (btn) {
            btn.disabled = false;
            btnLabel.textContent = originalText;
        }
    }
}

// --- API: Submit New Password (Reset) ---
async function submitNewPassword() {
    const p1 = document.getElementById('new_pass').value;
    const p2 = document.getElementById('confirm_pass').value;
    const btn = document.getElementById('btn-save-pass');
    const container = document.getElementById('forms-container');
    const urlParams = new URLSearchParams(window.location.search);
    const token = urlParams.get('token');

    const errTitle = (typeof window.I18N !== 'undefined' && window.I18N.web_error_short) ? window.I18N.web_error_short : "Error";

    if (!p1 || p1.length < 4) {
        const msg = (typeof window.I18N !== 'undefined' && window.I18N.pass_req_length) ? window.I18N.pass_req_length : "Password too short (min 4 chars).";
        if (window.showModalAlert) await window.showModalAlert(msg, errTitle);
        return;
    }
    if (p1 !== p2) {
        const msg = (typeof window.I18N !== 'undefined' && window.I18N.pass_match_error) ? window.I18N.pass_match_error : "Passwords do not match.";
        if (window.showModalAlert) await window.showModalAlert(msg, errTitle);
        return;
    }

    const btnLabel = btn.querySelector('[data-i18n]') || btn;
    btn.disabled = true;
    btnLabel.textContent = (typeof window.I18N !== 'undefined' && window.I18N.web_saving_btn) ? window.I18N.web_saving_btn : "Saving...";

    try {
        const res = await fetch('/api/reset/confirm', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                token: token,
                password: p1
            })
        });

        const data = await res.json();
        if (res.ok) {
            const title = (window.I18N && window.I18N.reset_success_title) || "Success!";
            const desc = (window.I18N && window.I18N.reset_success_desc) || "Password changed successfully.";
            const btnText = (window.I18N && window.I18N.web_login_btn) || "Login";

            window.setSafeHTML(container, `
                <div class="text-center py-8 animate-fade-in-up">
                    <div class="w-16 h-16 bg-green-500/20 rounded-full flex items-center justify-center mx-auto mb-4 border border-green-500/30">
                        <svg class="w-8 h-8 text-green-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"></path></svg>
                    </div>
                    <h3 class="text-lg font-bold text-white mb-2">${title}</h3>
                    <p class="text-sm text-gray-300">${desc}</p>
                    <a href="/login" class="w-full flex items-center justify-center gap-2 mt-6 py-3 bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 rounded-xl font-bold text-white shadow-lg transition">
                        <svg aria-hidden="true" class="h-5 w-5 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                            <path d="M14 3h5a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-5M3 12h12m-5-5 5 5-5 5"/>
                        </svg>
                        ${btnText}
                    </a>
                </div>
            `);
            window.history.replaceState({}, document.title, "/login");
        } else {
            const errMsg = (typeof window.I18N !== 'undefined' && window.I18N.web_error) ? window.I18N.web_error.replace('{error}', data.error) : "Error: " + data.error;
            if (window.showModalAlert) await window.showModalAlert(errMsg, errTitle);
            btn.disabled = false;
            btnLabel.textContent = (typeof window.I18N !== 'undefined' && window.I18N.web_save_btn) ? window.I18N.web_save_btn : "Save Password";
        }
    } catch (e) {
        const connErrMsg = (typeof window.I18N !== 'undefined' && window.I18N.web_conn_error) ? window.I18N.web_conn_error.replace('{error}', e) : "Network error: " + e;
        if (window.showModalAlert) await window.showModalAlert(connErrMsg, errTitle);
        btn.disabled = false;
        btnLabel.textContent = (typeof window.I18N !== 'undefined' && window.I18N.web_save_btn) ? window.I18N.web_save_btn : "Save Password";
    }
}

function applyTelegramOnlyMode(enabled) {
    const loginOrSeparator = document.getElementById('login-or-separator');
    const passwordLoginToggleBtn = document.getElementById('password-login-toggle-btn');
    const switchToIdBtn = document.getElementById('switch-to-id-btn');
    const backArrow = document.getElementById('back-arrow');
    const cont = document.getElementById('telegram-widget-container');
    const mForm = document.getElementById('magic-link-form');

    if (enabled) {
        magicIdModeActive = false;
        if (loginOrSeparator) loginOrSeparator.classList.add('hidden');
        if (passwordLoginToggleBtn) passwordLoginToggleBtn.classList.add('hidden');
        if (switchToIdBtn) switchToIdBtn.classList.add('hidden');
        if (mForm) mForm.classList.add('hidden');
        if (cont) cont.classList.remove('hidden');
        if (backArrow) backArrow.classList.add('hidden');
        return;
    }

    if (magicIdModeActive && hasTelegramAuthWidget()) {
        if (loginOrSeparator) loginOrSeparator.classList.add('hidden');
        if (passwordLoginToggleBtn) passwordLoginToggleBtn.classList.add('hidden');
        if (switchToIdBtn) switchToIdBtn.classList.add('hidden');
        return;
    }

    if (loginOrSeparator) {
        loginOrSeparator.classList.remove('hidden');
    }
    if (passwordLoginToggleBtn) {
        passwordLoginToggleBtn.classList.remove('hidden');
    }
    if (switchToIdBtn) {
        const widgetVisible = Boolean(cont && !cont.classList.contains('hidden'));
        switchToIdBtn.classList.toggle('hidden', !widgetVisible);
    }
}

async function refreshTelegramOnlyMode() {
    try {
        const data = await window.sseRequest('/api/security/telegram_only_mode', 'telegram_only_mode');
        const enabled = Boolean(data && data.enabled);
        applyTelegramOnlyMode(enabled);
        localStorage.setItem('telegram_only_mode', enabled ? '1' : '0');
    } catch (e) {
        console.error('Failed to refresh telegram-only mode on login page:', e);
    }
}

// --- Brand Favicon Fallback ---
function initLoginBrandFaviconFallback() {
    const img = document.getElementById('login-brand-favicon');
    const badge = document.getElementById('login-brand-badge');
    const fallback = document.getElementById('login-brand-fallback');
    if (!img || !badge || !fallback) return;

    function showFallback() {
        img.classList.add('hidden');
        fallback.classList.remove('hidden');
        badge.classList.remove('bg-white/60', 'dark:bg-white/10', 'border', 'border-white/20', 'dark:border-white/10');
        badge.classList.add('bg-gradient-to-tr', 'from-blue-500', 'to-purple-600');
    }

    if (img.complete && img.naturalWidth === 0) {
        showFallback();
    } else {
        img.addEventListener('error', showFallback, { once: true });
    }
}

// --- Initialization ---
document.addEventListener("DOMContentLoaded", () => {
    const welcome = document.getElementById('main-card')?.dataset.welcome;
    if (welcome) return enterDashboard(JSON.parse(welcome));
    initLoginBrandFaviconFallback();
    const urlParams = new URLSearchParams(window.location.search);
    const loggedOut = urlParams.get('logged_out') === '1';
    if (loggedOut) {
        try {
            sessionStorage.removeItem('session_expired_popup');
            localStorage.removeItem('session_expired_popup');
        } catch { /* Storage may be disabled. */ }
    }
    // Explicit sign-out must not trigger immediate Mini App authorization.
    if (!loggedOut && window.Telegram && window.Telegram.WebApp && window.Telegram.WebApp.initData) {
        const initData = window.Telegram.WebApp.initData;
        const mainCard = document.getElementById('main-card');
        if (mainCard) {
            window.setSafeHTML(mainCard, `
                <div class="flex flex-col items-center justify-center py-12">
                    <div class="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-500 mb-4"></div>
                    <p class="text-gray-500 dark:text-gray-400 font-medium">${(typeof window.I18N !== 'undefined' && window.I18N.web_logging_in) ? window.I18N.web_logging_in : "Authenticating via Telegram..."}</p>
                </div>
            `);
        }
        fetch('/api/auth/webapp', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ initData: initData })
        }).then(res => res.json().then(data => ({ status: res.status, ok: res.ok, body: data })))
          .then(res => {
            if (res.ok && res.body.status === 'ok') {
                enterDashboard(res.body.welcome);
            } else {
                const failMsg = (typeof window.I18N !== 'undefined' && window.I18N.login_webapp_auth_failed) ? window.I18N.login_webapp_auth_failed : "Web App auth failed";
                throw new Error(res.body.error || failMsg);
            }
        }).catch(e => {
            console.error(e);
            const errTitle = (typeof window.I18N !== 'undefined' && window.I18N.login_webapp_auth_error) ? window.I18N.login_webapp_auth_error : "Web App Auth Error";
            if (window.showModalAlert) window.showModalAlert(String(e), errTitle);
            else alert(errTitle + ": " + e);
            setTimeout(() => window.location.reload(), 3000); // Reload to show normal form
        });
        return; // Prevent other initialization if we are authenticating via Web App
    }

    initPasswordLogin();
    applyTelegramOnlyMode(Boolean(window.TELEGRAM_ONLY_MODE));
    refreshTelegramOnlyMode();

    if (typeof window.CURRENT_LANG !== 'undefined' && typeof updateLangSlider === 'function') {
        updateLangSlider(window.CURRENT_LANG);
    }

    if (typeof window.I18N !== 'undefined' && window.I18N.web_title) {
        document.title = window.I18N.web_title;
    }

    window.parsePageEmojis();

    if (typeof window.I18N !== 'undefined') {
        document.querySelectorAll('[data-i18n]').forEach(el => {
            const key = el.getAttribute('data-i18n');
            const i18nVal = Reflect.get(window.I18N, key);
            if (i18nVal) {
                if (el.tagName === 'INPUT') el.placeholder = i18nVal;
                else window.setSafeHTML(el, i18nVal);
            }
            if (el.title && i18nVal) el.title = i18nVal;
        });

        const gh = document.querySelector('a[title="GitHub"]');
        const ghTooltip = Reflect.get(window.I18N, 'login_github_tooltip');
        if (gh && ghTooltip) gh.title = ghTooltip;
        const sp = document.querySelector('button[title="Support"]');
        const spTooltip = Reflect.get(window.I18N, 'login_support_tooltip');
        if (sp && spTooltip) sp.title = spTooltip;
    }

    // 4. Handle URL Params
    const formsContainer = document.getElementById('forms-container');
    const backArrow = document.getElementById('back-arrow');

    if (urlParams.get('sent') === 'true' && formsContainer) {
        if (backArrow) backArrow.classList.add('hidden'); // Hide arrow on success

        const title = (window.I18N && window.I18N.login_link_sent_title) || "Magic Link Sent!";
        const desc = (window.I18N && window.I18N.login_link_sent_desc) || "Check your Telegram messages.";
        const btnText = (window.I18N && window.I18N.login_go_to_bot) || "Go to Bot";
        const botLink = (typeof window.BOT_USERNAME !== 'undefined' && window.BOT_USERNAME) ? `https://t.me/${window.BOT_USERNAME}` : "#";

        window.setSafeHTML(formsContainer, `
            <div class="text-center py-8 animate-fade-in-up">
                <div class="w-16 h-16 bg-blue-500/10 rounded-full flex items-center justify-center mx-auto mb-4 border border-blue-500/20">
                    <svg class="w-8 h-8 text-blue-500 ml-[-2px] mt-[2px]" fill="currentColor" viewBox="0 0 24 24">
                        <path d="M20.665 3.717l-17.73 6.837c-1.21.486-1.203 1.161-.222 1.462l4.552 1.42 10.532-6.645c.498-.303.953-.14.579.192l-8.533 7.701h-.002l.002.001-.314 4.692c.46 0 .663-.211.921-.46l2.211-2.15 4.599 3.397c.848.467 1.457.227 1.668-.785l3.019-14.228c.309-1.239-.473-1.8-1.282-1.434z"></path>
                    </svg>
                </div>
                <h3 class="text-lg font-bold text-gray-900 dark:text-white mb-2">${title}</h3>
                <p class="text-sm text-gray-500 dark:text-gray-400">${desc}</p>
                <a href="${botLink}" target="_blank" class="inline-block mt-6 px-6 py-3 bg-blue-600 hover:bg-blue-500 text-white rounded-xl font-bold transition shadow-lg shadow-blue-500/20">${btnText}</a>
            </div>
        `);
    } else if (urlParams.get('token')) {
        toggleForms('set-password');
    }

    // 4.1. Check Session Expired parameter or storage flag
    const isSessionExpired = urlParams.get('expired') === '1' || urlParams.get('reason') === 'expired' || sessionStorage.getItem('session_expired_popup') === '1';
    if (isSessionExpired) {
        sessionStorage.removeItem('session_expired_popup');
        localStorage.removeItem('session_expired_popup');
        if (urlParams.has('expired') || urlParams.has('reason')) {
            const cleanUrl = window.location.pathname;
            window.history.replaceState({}, document.title, cleanUrl);
        }
        const expiredTitle = (typeof window.I18N !== 'undefined' && window.I18N.web_session_expired) ? window.I18N.web_session_expired : "Сессия истекла";
        const expiredMsg = (typeof window.I18N !== 'undefined' && window.I18N.web_session_expired_desc) 
            ? window.I18N.web_session_expired_desc 
            : ((typeof window.I18N !== 'undefined' && window.I18N.web_please_relogin) ? window.I18N.web_please_relogin : "Время вашей сессии истекло или доступ был отозван. Пожалуйста, выполните вход повторно.");
        setTimeout(() => {
            if (window.showModalAlert) {
                window.showModalAlert(expiredMsg, expiredTitle);
            } else {
                alert(`${expiredTitle}\n\n${expiredMsg}`);
            }
        }, 150);
    }

    // 5. Check Cookie Consent
    if (!localStorage.getItem('cookie_consent')) {
        setTimeout(() => {
            const banner = document.getElementById('cookieConsent');
            if (banner && !enteringDashboard && !localStorage.getItem('cookie_consent')) {
                banner.classList.remove('translate-y-full');
            }
        }, 1000);
    }

    // 6. Init Telegram Login
    const tgClientId = (typeof window.TG_CLIENT_ID !== 'undefined' && window.TG_CLIENT_ID) ? window.TG_CLIENT_ID : "";
    const botUsername = (typeof window.BOT_USERNAME !== 'undefined') ? window.BOT_USERNAME : "";
    const container = document.getElementById('telegram-widget-container');
    const magicForm = document.getElementById('magic-link-form');
    const switchToIdBtn = document.getElementById('switch-to-id-btn');

    const hostParts = window.location.hostname.split('.');
    const isIp = hostParts.length === 4 && hostParts.every(part => part.length > 0 && part.length <= 3 && [...part].every(ch => ch >= '0' && ch <= '9'));
    const isLocalhost = window.location.hostname === 'localhost';
    const isHttps = window.location.protocol === 'https:';

    if (tgClientId && container && magicForm) {
        container.classList.remove('hidden');
        magicForm.classList.add('hidden');
        if (switchToIdBtn) switchToIdBtn.classList.remove('hidden');
    } else if (botUsername && !isIp && !isLocalhost && isHttps && container && magicForm) {
        const script = document.createElement('script');
        script.async = true;
        script.src = container.dataset.widgetSrc;
        script.setAttribute('data-telegram-login', botUsername);
        script.setAttribute('data-size', 'large');
        script.setAttribute('data-radius', '12');
        script.setAttribute('data-onauth', 'onTelegramAuth(user)');
        script.setAttribute('data-request-access', 'write');
        container.appendChild(script);
        container.classList.remove('hidden');
        magicForm.classList.add('hidden');
        if (switchToIdBtn) switchToIdBtn.classList.remove('hidden');
    }

    const serverTelegramOnly = (typeof window.TELEGRAM_ONLY_MODE !== 'undefined') ? Boolean(window.TELEGRAM_ONLY_MODE) : false;
    const storedMode = localStorage.getItem('telegram_only_mode');
    if (serverTelegramOnly) {
        applyTelegramOnlyMode(true);
        localStorage.setItem('telegram_only_mode', '1');
    } else if (storedMode === '1' || storedMode === '0') {
        applyTelegramOnlyMode(storedMode === '1');
    }

    refreshTelegramOnlyMode();
    setInterval(refreshTelegramOnlyMode, 5000);

    document.addEventListener('visibilitychange', () => {
        if (!document.hidden) {
            refreshTelegramOnlyMode();
        }
    });

    window.addEventListener('storage', (event) => {
        if (event.key === 'telegram_only_mode' && event.newValue !== null) {
            applyTelegramOnlyMode(event.newValue === '1');
        }
    });
});
window.requestPasswordReset = requestPasswordReset;

window.submitNewPassword = submitNewPassword;
