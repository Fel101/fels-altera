const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');

const source = fs.readFileSync('static/js/screenshot-questions.js', 'utf8');
const flush = () => new Promise(resolve => setImmediate(resolve));
const deferred = () => {
    let resolve;
    const promise = new Promise(done => { resolve = done; });
    return {promise, resolve};
};
const reply = (value, status = 200) => ({ok: status < 400, status, json: async () => value});

function browser({capture, playing, ocr, engine = 'Windows OCR', answer} = {}) {
    const nodes = {}, requests = [], revoked = [], reloaded = [];
    let serial = 0;
    const file = {size: 250, type: 'image/png'};
    const document = {
        getElementById(id) {
            return nodes[id] ||= {value: '', open: false, listeners: {},
                addEventListener(name, handler) { this.listeners[name] = handler; },
                removeAttribute(name) { delete this[name]; },
                showModal() { this.open = true; },
                close() { this.open = false; this.listeners.close(); }};
        },
        createElement(tag) {
            if (tag === 'video') return {videoWidth: 500, videoHeight: 280, play: () => playing?.promise || Promise.resolve()};
            return {getContext: () => ({drawImage() {}, fillRect() {}}), toBlob: callback => callback(file)};
        }
    };
    const context = vm.createContext({
        document, window: {addEventListener() {}}, navigator: {mediaDevices: {getDisplayMedia: () => capture?.promise}},
        AbortController, crypto: {randomUUID: () => String(++serial).padStart(32, '0')}, setTimeout, clearTimeout,
        AlteraPage: {ready: callback => callback()}, AlteraAPI: {epoch: 'test-epoch'},
        isStreaming: false, recordingStarting: false, isRecording: false, voiceTranscribing: false, pendingForSession: () => null,
        currentSessionId: 5, Companion: {active: {id: 'pal-mio', name: 'Mio'}},
        URL: {createObjectURL: () => 'blob:fictional-preview', revokeObjectURL: url => revoked.push(url)},
        createImageBitmap: async () => ({width: 500, height: 280, close() {}}),
        FileReader: class { readAsDataURL() { this.result = 'data:image/png;base64,screenshot'; this.onloadend(); } abort() {} },
        fetch: async (url, options) => {
            requests.push({url, body: options.body ? JSON.parse(options.body) : undefined, signal: options.signal});
            if (url.endsWith('/context')) return reply({ocr_engine: engine, destination: {model: 'configured-model',
                origin: 'http://127.0.0.1:1234', review: 'fixture-review'}});
            if (url.endsWith('/ocr')) return ocr?.promise || reply({text: 'Quiet M0de', truncated: false});
            if (url.endsWith('/ask')) {
                const {session_id, request_id} = requests.at(-1).body;
                return reply({session_id, request_id, status: 'sending'}, 202);
            }
            if (url.includes('/api/chat/requests/')) return answer.promise;
            throw new Error('Unknown request ' + url);
        },
        loadMessages: async sid => reloaded.push(sid),
    });
    vm.runInContext(source, context);
    const el = name => document.getElementById('screenshot' + name);
    const fire = (name, event, extra = {}) => el(name).listeners[event]({target: el(name), preventDefault() {}, ...extra});
    const click = name => fire(name, 'click');
    const set = (name, value, event = 'input') => { el(name).value = value; fire(name, event); };
    const select = option => set('Mode', option, 'change');
    const choose = selected => { el('File').files = [selected || file]; fire('File', 'change'); };
    const changeChat = () => {
        context.currentSessionId = 6;
        context.Companion.active = {id: 'pal-lin', name: 'Lin'};
        vm.runInContext('ScreenshotQuestions.contextChanged()', context);
    };
    return {el, click, set, select, choose, changeChat, requests, revoked, reloaded};
}

test('discard stops live capture and releases a stream returned by a late picker', async () => {
    for (const late of [true, false]) {
        const capture = deferred(), playing = deferred();
        const app = browser({capture, playing});
        let stops = 0;
        const stream = {getTracks: () => [{stop() { stops++; }}]};
        app.click('Open');
        app.click('Capture');
        if (!late) { capture.resolve(stream); await flush(); }
        app.click('Close');
        if (late) capture.resolve(stream);
        playing.resolve();
        await flush();
        assert.equal(stops, 1);
        assert.deepEqual(app.requests.map(item => item.url), ['/api/screenshots/context']);
        assert.equal(app.el('Preview').hidden, true);
    }
});

test('capture stops after one frame and an oversized replacement cannot reuse the old preview', async () => {
    const capture = deferred();
    const app = browser({capture});
    let stops = 0;
    app.click('Open');
    app.click('Capture');
    capture.resolve({getTracks: () => [{stop() { stops++; }}]});
    await flush();
    assert.equal(stops, 1);
    assert.equal(app.el('Preview').hidden, false);
    app.choose({size: 8 * 1024 * 1024 + 1, type: 'image/png'});
    await flush();
    assert.match(app.el('Status').textContent, /8 MiB/);
    assert.equal(app.el('Preview').hidden, true);
    assert.deepEqual(app.revoked, ['blob:fictional-preview']);
});

test('OCR sends only reviewed text and a late answer does not refresh a different chat', async () => {
    const answer = deferred();
    const app = browser({answer});
    app.click('Open');
    app.choose();
    app.select('ocr');
    await flush();
    app.set('Question', 'What is the label?');
    assert.equal(app.el('Send').disabled, true);
    app.click('Read');
    await flush();
    assert.equal(app.el('Text').value, 'Quiet M0de');
    assert.equal(app.requests.length, 2);
    app.set('Text', 'Quiet Mode');
    app.click('Send');
    await flush();
    const [,, submission, poll] = app.requests;
    assert.equal(submission.body.text, 'Quiet Mode');
    assert.equal(submission.body.session_id, 5);
    assert.equal(Object.hasOwn(submission.body, 'image_png'), false);
    app.changeChat();
    assert.equal(poll.signal.aborted, true);
    answer.resolve(reply({request_id: submission.body.request_id, session_id: 5, status: 'saved'}));
    await flush();
    assert.deepEqual(app.reloaded, []);
    assert.equal(app.el('Dialog').open, false);
});

test('switching chats aborts OCR and a late extraction never reopens the review', async () => {
    const ocr = deferred();
    const app = browser({ocr});
    app.click('Open');
    app.choose();
    app.select('ocr');
    await flush();
    app.click('Read');
    await flush();
    app.changeChat();
    assert.equal(app.requests.at(-1).signal.aborted, true);
    ocr.resolve(reply({text: 'Quiet Mode', truncated: false}));
    await flush();
    assert.equal(app.el('Text').value, '');
    assert.equal(app.el('Dialog').open, false);
    assert.equal(app.requests.some(row => row.url.endsWith('/ask')), false);
});
