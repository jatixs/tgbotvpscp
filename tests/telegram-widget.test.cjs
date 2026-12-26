const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const source = fs.readFileSync(path.join(__dirname, '../core/static/vendor/telegram-widget.js'), 'utf8');

function loadWidget(attrs) {
    const listeners = {};
    const users = [];
    const location = new URL('https://panel.example/login');
    const script = {
        tagName: 'SCRIPT',
        src: 'https://panel.example/static/vendor/telegram-widget.js',
        getAttribute: name => attrs[name] ?? null,
        hasAttribute: name => Object.hasOwn(attrs, name),
    };
    const document = {
        currentScript: script,
        getElementById: () => null,
        querySelectorAll: () => [],
        createElement(tag) {
            assert.equal(tag, 'iframe');
            return { style: {}, contentWindow: {}, addEventListener() {}, setAttribute() {} };
        }
    };
    const window = {
        onTelegramAuth: user => users.push(user.id),
        addEventListener: (name, fn) => { listeners[name] = fn; },
    };
    vm.runInNewContext(source, { window, document, location, URL });
    const frame = script._iframe;
    function auth(origin, sender = frame.contentWindow) {
        listeners.message({ origin, source: sender, data: JSON.stringify({
            event: 'auth_user', auth_data: { id: 42 }
        }) });
    }
    return { frame, users, auth, location };
}

const telegram = 'https://oauth.telegram.org';

test('panel login accepts only its Telegram frame and expected origin', () => {
    const { frame, users, auth } = loadWidget({
        'data-telegram-login': 'Demo_Bot', 'data-onauth': 'onTelegramAuth(user)'
    });
    const url = new URL(frame.src);
    assert.equal(url.origin, telegram);
    assert.equal(url.pathname, '/embed/Demo_Bot');
    assert.equal(url.searchParams.get('return_to'), 'https://panel.example/login');
    auth('https://other.example');
    auth(telegram, {});
    assert.deepEqual(users, []);
    auth(telegram);
    assert.deepEqual(users, [42]);
});

test('the local widget ignores redirect and arbitrary callback attributes', () => {
    for (const attr of ['data-auth-url', 'data-onauth']) {
        const { auth, users, location } = loadWidget({
            'data-telegram-login': 'Demo_Bot',
            [attr]: attr === 'data-auth-url' ? '/other' : 'window.onTelegramAuth(user)'
        });
        auth(telegram);
        assert.equal(location.href, 'https://panel.example/login');
        assert.deepEqual(users, []);
    }
});

test('login rejects invalid names and post paths keep query data separate', () => {
    assert.equal(loadWidget({ 'data-telegram-login': 'bad/name' }).frame, undefined);
    for (const kind of ['post', 'discussion']) {
        const { frame } = loadWidget({
            ['data-telegram-' + kind]: 'channel/12?extra=1',
            'data-page-url': 'https://panel.example/page'
        });
        const url = new URL(frame.src);
        assert.equal(url.origin, 'https://t.me');
        assert.equal(url.pathname, '/channel/12%3Fextra%3D1');
        assert.equal(url.searchParams.get('embed'), '1');
        assert.equal(url.searchParams.has('extra'), false);
    }
});
