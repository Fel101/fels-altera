const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {webcrypto} = require('node:crypto');

const appSource = fs.readFileSync('static/js/app.js', 'utf8').replace(/\r\n/g, '\n');
const activitySource = fs.readFileSync('static/js/voice-activity.js', 'utf8');
const companionSource = fs.readFileSync('static/js/companions.js', 'utf8').replace(/\r\n/g, '\n');
const tick = () => new Promise(resolve => setImmediate(resolve));
function deferred() {
    let resolve;
    const promise = new Promise(yes => {resolve = yes;});
    return {promise, resolve};
}
function slice(source, from, until) {
    const start = source.indexOf(from), end = source.indexOf(until, start);
    assert.ok(start >= 0 && end > start, `Expected actual source section ${from}`);
    return source.slice(start, end);
}
function oneFunction(source, name) {
    const declaration = source.indexOf(`function ${name}(`);
    assert.ok(declaration >= 0, `Expected actual function ${name}`);
    const start = source.lastIndexOf('\n', declaration) + 1;
    const end = source.indexOf('\n}\n', declaration) + 3;
    assert.ok(end > declaration, `Expected actual function body ${name}`);
    return source.slice(start, end);
}
function target() {
    const handlers = new Map();
    return {
        addEventListener(name, fn) {if (!handlers.has(name)) handlers.set(name, []); handlers.get(name).push(fn);},
        removeEventListener(name, fn) {handlers.set(name, (handlers.get(name) || []).filter(item => item !== fn));},
        dispatch(name, event = {}) {(handlers.get(name) || []).slice().forEach(fn => fn(event));},
    };
}
function element() {
    const classes = new Set();
    return {dataset: {}, style: {}, value: '', children: [], checked: false, disabled: false,
        classList: {add: value => classes.add(value), remove: value => classes.delete(value)},
        setAttribute(name, value) {this[name] = value;},
        querySelector(selector) {return this.children.find(child => '.' + child.className === selector);},
        appendChild(child) {this.children.push(child);},
        append(child) {this.children.push(child);}, replaceChildren(...items) {this.children = items;}, remove() {},
    };
}

function integrated(options = {}) {
    const ids = ['autoInterruptToggle', 'autoInterruptStatus', 'micBtn', 'sendBtn', 'statusText', 'waveformCanvas',
        'messageInput', 'messagesContainer', 'replyNotice', 'callBtn', 'callStatus', 'streamingMsg'];
    const elements = new Map(ids.map(id => [id, element()]));
    const document = Object.assign(target(), {hidden: false,
        getElementById: id => elements.get(id) || null, createElement: () => element(), querySelectorAll: () => []});
    const streams = [], contexts = [], nodes = [], requests = [], notices = [], drafts = [], sent = [], values = new Map(), timers = new Map();
    const replies = [], stopped = [], clips = [];
    let speech = true;
    let timerId = 0, manualRecorders = 0;
    const node = () => Object.assign(target(), {connect() {}, disconnect() {}});
    class AudioContext {
        constructor() {this.sampleRate = 16000; this.state = 'running'; this.audioWorklet = {addModule: async () => {}}; this.destination = {}; contexts.push(this);}
        createMediaStreamSource(stream) {this.stream = stream; return node();}
        createAnalyser() {return {};}
        createGain() {return Object.assign(node(), {gain: {value: 1}});}
        async resume() {}
        async close() {this.state = 'closed';}
    }
    class WorkletNode {
        constructor(context) {Object.assign(this, node()); this.context = context; this.port = {onmessage: null}; nodes.push(this);}
    }
    class MediaRecorder {constructor() {manualRecorders++; throw new Error('Automatic handoff must not create a MediaRecorder');}}
    class Audio {
        constructor() { clips.push(this); }
        play() { this.played = true; return Promise.resolve(); }
        pause() { this.paused = true; }
    }
    const sandbox = vm.createContext(Object.assign(target(), {
        document, Float32Array, Int16Array, Uint8Array, DataView, Blob, FormData, AbortController, crypto: webcrypto, console,
        AudioWorkletNode: WorkletNode, AudioContext, MediaRecorder, Audio,
        currentSessionId: 1, isStreaming: false, activeChatTurn: options.turn || null,
        AlteraAPI: {epoch: 'original-data'}, Companion: {active: options.defaultOwner ? null : {id: 7}, current: {id: 7}}, speechAudio: {},
        navigator: {onLine: true, mediaDevices: {
            getSupportedConstraints: () => ({echoCancellation: true}),
            getUserMedia: async () => {
                if (options.permission) await options.permission;
                const track = Object.assign(target(), {stops: 0, stop() {this.stops++;}, getSettings: () => ({echoCancellation: true})});
                const stream = {getTracks: () => [track], getAudioTracks: () => [track], track}; streams.push(stream); return stream;
            },
        }},
        setTimeout: (fn, delay) => {const id = ++timerId; timers.set(id, {fn, delay}); return id;}, clearTimeout: id => timers.delete(id),
        sessionStorage: {getItem: key => values.get(key), setItem: (key, value) => values.set(key, value), removeItem: key => values.delete(key)},
        ChatControls: {stop: async id => {stopped.push(id); return true;}, sync() {}, hydrate() {}, prepareNavigation: async () => true},
        pendingForSession: () => null,
        suppressSpeech: () => sandbox.run('voiceActivity?.setSpeaking(false)'),
        stopSpeech: () => sandbox.run('voiceActivity?.setSpeaking(false)'),
        updateSendButton() { if (options.call) sandbox.run('syncCall()'); },
        updateCompanionState() { if (options.call) sandbox.run('syncCall()'); },
        drawWaveform() {}, cancelAnimationFrame() {}, connectionStatusText: () => 'Connected',
        alert: text => notices.push(text), showTypingIndicator() {}, hideTypingIndicator() {},
        appendMessage() {}, autoResize() {},
        restoreBrowserDrafts: async items => drafts.push(...items),
        showReplyNotice: text => notices.push(text),
        runChatStream: async payload => {
            sent.push(payload);
            if (!options.call) return;
            const reply = deferred();
            const turn = {id: payload.request_id, payload, terminal: null, settled: false, finished: reply.promise};
            sandbox.activeChatTurn = turn;
            replies.push(status => {
                turn.terminal = status; turn.settled = true;
                sandbox.activeChatTurn = null;
                reply.resolve({terminal: status});
            });
            await reply.promise;
        },
        applyActiveAvatar() {}, loadCompanions() {}, refreshCompanionStatus() {}, updateSessionSignal() {}, scrollToBottom() {},
        retainNotesDraft: async () => {}, retainPhotoPrompt: async () => {}, resetCompanionEditors() {},
        resumePendingTurn: async () => {}, byId: id => elements.get(id),
        fetch: async (url, init = {}) => {
            requests.push({url, ...init});
            if (url.startsWith('/api/voice/activity')) return {ok: true, json: async () => ({available: true, speech,
                sample_rate: 16000, samples: 5120, session_id: 1,
                avatar_id: options.serverOwner === undefined ? options.defaultOwner ? null : 7 : options.serverOwner})};
            if (url === '/api/voice/stt') return options.sttResponse || {ok: true, json: async () => ({text: 'Words from this recording'})};
            if (url.startsWith('/api/messages/')) return {ok: true, json: async () => []};
            throw new Error(`Unexpected URL ${url}`);
        },
    }));
    sandbox.window = sandbox;
    require('./helpers/ordinary-page.cjs')(sandbox);
    sandbox.run = code => vm.runInContext(code, sandbox);
    vm.runInContext(activitySource, sandbox);
    vm.runInContext(slice(appSource, 'let voiceEnabled', '// Initialization'), sandbox);
    vm.runInContext(slice(appSource, 'function voiceContext', 'function drawWaveform'), sandbox);
    if (options.call) {
        vm.runInContext(slice(appSource, 'let speechQueue', '// Appearance: theme'), sandbox);
        vm.runInContext(slice(appSource, 'const suppressedSpeechRequests', 'function keepPendingTurn'), sandbox);
    }
    // The application listener above is registered before the engine's lifecycle listener is created.
    vm.runInContext(oneFunction(appSource, 'loadMessages'), sandbox);
    vm.runInContext(slice(appSource, 'const messageHistoryRequests', '\nfunction createMessageHTML'), sandbox);
    vm.runInContext(oneFunction(companionSource, 'enterCompanion'), sandbox);
    sandbox.run('voiceEnabled = true; callTranscriptionReady = true;');
    return {
        sandbox, streams, contexts, nodes, requests, notices, drafts, sent, values, elements, document, timers, replies, stopped, clips,
        manualRecorders: () => manualRecorders,
        state: code => sandbox.run(code),
        async begin() {
            await sandbox.toggleAutoInterruption(true); await tick();
            await this.audio(5120, 0.5); await this.audio(5120, 0.75);
            assert.equal(this.state('isRecording'), true, 'actual adapter accepted the engine handoff');
        },
        async audio(count = 5120, value = 0.25, voiced = true) {
            speech = voiced;
            const worklet = nodes.at(-1);
            worklet?.port.onmessage?.({data: {samples: new Float32Array(count).fill(value), sampleRate: 16000}});
            await tick();
        },
        async stop() {sandbox.stopRecording(); await tick();},
        hidden() {document.hidden = true; document.dispatch('visibilitychange');},
        sttRequests: () => requests.filter(item => item.url === '/api/voice/stt'),
    };
}

test('hiding the tab, losing the device and opening another chat all end the call until another click', async () => {
    for (const cause of ['hidden', 'device', 'switch', 'hang up']) {
        const a = integrated({call: true});
        a.state('speechAudio = null');
        await a.sandbox.toggleCall();
        assert.equal(a.streams.length, 1, cause);
        if (cause === 'hidden') a.hidden();
        else if (cause === 'device') a.streams[0].track.dispatch('ended');
        else if (cause === 'switch') a.state('endAutomaticRecordingForContextChange()');
        else await a.sandbox.toggleCall();
        assert.equal(a.streams[0].track.stops, 1, cause);
        assert.equal(a.state('callSession'), null, cause);
        a.document.hidden = false;
        a.document.dispatch('visibilitychange');
        await a.audio();
        assert.equal(a.streams.length, 1, cause);
        assert.equal(a.elements.get('callBtn').textContent, 'Call', cause);
        assert.equal(a.sent.length, 0, cause);
    }
});

test('actual automatic adapter keeps the same stream and onset PCM in a local-only WAV transcription', async () => {
    const a = integrated(); await a.begin(); await a.audio(1600, -0.5);
    assert.equal(a.streams.length, 1, 'automatic recording must not reacquire permission or a second mic stream');
    assert.equal(a.contexts[1].stream, a.streams[0], 'the waveform uses the handed stream');
    assert.equal(a.manualRecorders(), 0);
    await a.stop();
    assert.equal(a.sttRequests().length, 1);
    const body = a.sttRequests()[0].body, file = body.get('file');
    assert.equal(body.get('offline_only'), 'true');
    assert.equal(file.name, 'recording.wav');
    assert.equal(file.type, 'audio/wav');
    const buffer = await file.arrayBuffer(), wav = new DataView(buffer);
    assert.equal(Buffer.from(buffer, 0, 4).toString(), 'RIFF');
    assert.equal(wav.getUint32(24, true), 16000);
    assert.equal(wav.getUint32(40, true), (5120 * 2 + 1600) * 2);
    assert.equal(wav.getInt16(44, true), 16384, 'the first detected voice frame remains in the final WAV');
    assert.equal(wav.getInt16(44 + 5120 * 2, true), 24575);
    assert.equal(wav.getInt16(buffer.byteLength - 2, true), -16384);
    assert.equal(a.sent.length, 1);
    assert.equal(a.sent[0].session_id, 1);
    assert.equal(a.sent[0].dataset_epoch, 'original-data');
});

async function feedCall(a, ...frames) {
    for (const voiced of frames) await a.audio(5120, voiced ? 0.5 : 0, voiced);
}

test('Call ignores silence, tolerates a pause, and listens again on the same stream after two spoken replies', async () => {
    const a = integrated({call: true});
    await a.sandbox.toggleCall();
    assert.equal(a.elements.get('callBtn').textContent, 'Hang up');
    await feedCall(a, false, false, false, true, true, false, false);
    assert.equal(a.sttRequests().length, 0);
    assert.equal(a.state('isRecording'), true);
    await feedCall(a, true, false, false, false, false);
    assert.equal(a.sttRequests().length, 1);
    assert.equal(a.sttRequests()[0].body.get('offline_only'), 'true');
    assert.match(a.elements.get('callStatus').textContent, /Processing/);
    const pausedRequests = a.requests.length;
    await feedCall(a, true, true);
    assert.equal(a.requests.length, pausedRequests, 'VAD pauses while the reply is being prepared');
    for (let turn = 0; turn < 2; turn++) {
        a.sandbox.queueSpeech('/synthetic-clip', a.sent[turn].request_id);
        assert.match(a.elements.get('callStatus').textContent, /Altera is speaking/);
        a.replies[turn]('saved'); await tick();
        a.clips.at(-1).onended();
        assert.match(a.elements.get('callStatus').textContent, /^Listening/);
        if (turn === 0) await feedCall(a, true, false, false, false);
    }
    assert.equal(a.sent.length, 2);
    assert.equal(a.streams.length, 1);
    assert.equal(a.streams[0].track.stops, 0);
    await a.sandbox.toggleCall();
    assert.equal(a.streams[0].track.stops, 1);
    assert.equal(a.elements.get('callBtn').textContent, 'Call');
});

test('Call speech interrupts playback and Hang up suppresses later clips from that call', async () => {
    const a = integrated({call: true});
    await a.sandbox.toggleCall();
    await feedCall(a, true, true, false, false, false);
    const first = a.sent[0].request_id;
    a.sandbox.queueSpeech('/first-clip', first);
    await feedCall(a, true);
    assert.equal(a.clips[0].paused, undefined, 'over playback a single positive frame does not interrupt');
    await feedCall(a, true);
    assert.equal(a.clips[0].paused, true);
    assert.deepEqual(a.stopped, [first]);
    a.sandbox.queueSpeech('/late-first-clip', first);
    assert.equal(a.clips.length, 1);
    await feedCall(a, false, false, false);
    assert.equal(a.sent.length, 1, 'the interrupted turn must settle first');
    a.replies[0]('interrupted'); await tick();
    const second = a.sent[1].request_id;
    a.sandbox.queueSpeech('/second-clip', second);
    await a.sandbox.toggleCall();
    a.sandbox.queueSpeech('/late-second-clip', second);
    assert.equal(a.clips.length, 2);
    assert.equal(a.clips[1].paused, true);
    assert.deepEqual(a.stopped, [first, second]);
    assert.equal(a.streams[0].track.stops, 1);
    a.replies[1]('interrupted'); await tick();
});

test('Hang up discards a recording and aborts transcription even if the result arrives late', async () => {
    const recording = integrated({call: true});
    await recording.sandbox.toggleCall();
    await feedCall(recording, true, true);
    await recording.sandbox.toggleCall();
    await feedCall(recording, false, false, false);
    assert.equal(recording.sttRequests().length, 0);
    assert.equal(recording.streams[0].track.stops, 1);

    const stt = deferred(), a = integrated({call: true, sttResponse: stt.promise});
    await a.sandbox.toggleCall();
    await feedCall(a, true, true, false, false, false);
    await a.sandbox.toggleCall();
    assert.equal(a.sttRequests()[0].signal.aborted, true);
    stt.resolve({ok: true, json: async () => ({text: 'Too late'})}); await tick();
    assert.equal(a.sent.length, 0);
    assert.equal(a.drafts.length, 0);
    assert.equal(a.streams[0].track.stops, 1);
});

test('Call navigation keeps the original transcript for review and closes the microphone', async () => {
    const a = integrated({call: true});
    await a.sandbox.toggleCall();
    await feedCall(a, true, true);
    await a.sandbox.enterCompanion({id: 8, session_id: 2, messages: 1}); await tick();
    assert.equal(a.sandbox.currentSessionId, 2);
    assert.equal(a.sent.length, 0);
    assert.equal(a.drafts[0].session_id, 1);
    assert.equal(a.streams[0].track.stops, 1);
    assert.equal(a.elements.get('callBtn').textContent, 'Call');
});

test('Hang up discards a transcript that is waiting for an interrupted reply to settle', async () => {
    const a = integrated({call: true});
    await a.sandbox.toggleCall();
    await feedCall(a, true, false, false, false);
    a.sandbox.queueSpeech('/first-clip', a.sent[0].request_id);
    await feedCall(a, true, true, false, false, false);
    assert.equal(a.state('voiceTranscribing'), true);
    await a.sandbox.toggleCall();
    a.replies[0]('interrupted'); await tick();
    assert.equal(a.sent.length, 1);
    assert.equal(a.drafts.length, 0);
    assert.equal(a.values.has('altera_restored_drafts'), false);
    assert.equal(a.streams[0].track.stops, 1);
});

test('a microphone stream that opens after Hang up is released without starting the call', async () => {
    const permission = deferred(), a = integrated({call: true, permission: permission.promise});
    const starting = a.sandbox.toggleCall();
    await a.sandbox.toggleCall();
    permission.resolve(); await starting;
    assert.equal(a.streams[0].track.stops, 1);
    assert.equal(a.nodes.length, 0);
    assert.equal(a.elements.get('callBtn').textContent, 'Call');
});

test('background listener finishes the WAV before engine cleanup and keeps its transcript for review', async () => {
    const a = integrated(); await a.begin(); a.hidden(); await tick();
    assert.equal(a.sttRequests().length, 1, 'the root listener must finish PCM before the engine cancels it');
    assert.equal(a.sttRequests()[0].body.get('offline_only'), 'true');
    assert.equal(a.state('isRecording'), false);
    assert.equal(a.state('voiceActivity.getState().enabled'), false);
    assert.equal(a.sent.length, 0);
    assert.equal(a.drafts.length, 1);
    assert.equal(a.drafts[0].session_id, 1);
});

test('backgrounding after automatic recording stops still marks its pending STT transcript for review', async () => {
    const stt = deferred(); const a = integrated({sttResponse: stt.promise});
    await a.begin(); await a.stop();
    assert.equal(a.state('isRecording'), false);
    assert.equal(a.state('voiceTranscribing'), true);
    a.hidden();
    stt.resolve({ok: true, json: async () => ({text: 'Still the original foreground recording'})}); await tick();
    assert.equal(a.sent.length, 0);
    assert.equal(a.drafts.length, 1);
    assert.equal(a.drafts[0].message, 'Still the original foreground recording');
});

test('review-only is rechecked after the previous reply finishes while the page is hidden', async () => {
    const stopped = deferred();
    const turn = {payload: {}, terminal: null, settled: false, finished: stopped.promise};
    const a = integrated({turn}); await a.begin(); await a.stop();
    assert.equal(a.state('voiceTranscribing'), true);
    a.hidden(); turn.terminal = 'interrupted'; turn.settled = true;
    stopped.resolve({terminal: 'interrupted'}); await tick();
    assert.equal(a.sent.length, 0);
    assert.equal(a.drafts.length, 1);
});

test('companion navigation finalizes the original automatic capture before assigning the new session', async () => {
    const a = integrated(); await a.begin();
    const activityCapture = a.state('voiceCapture.activityCapture');
    const originalFinish = activityCapture.finish, sessionsAtFinish = [];
    activityCapture.finish = () => {sessionsAtFinish.push(a.sandbox.currentSessionId); return originalFinish();};
    await a.sandbox.enterCompanion({id: 8, session_id: 2, messages: 1}); await tick();
    assert.deepEqual(sessionsAtFinish, [1]);
    assert.equal(a.sandbox.currentSessionId, 2);
    assert.equal(a.state('isRecording'), false);
    assert.equal(a.state('voiceActivity.getState().enabled'), false);
    assert.equal(a.sent.length, 0);
    assert.equal(a.drafts.length, 1);
    assert.equal(a.drafts[0].session_id, 1);
});

test('loading a different session ends automatic capture for review before replacing displayed messages', async () => {
    const a = integrated(); await a.begin();
    await a.sandbox.loadMessages(2); await tick();
    assert.equal(a.state('isRecording'), false);
    assert.equal(a.state('voiceActivity.getState().enabled'), false);
    assert.equal(a.sent.length, 0);
    assert.equal(a.drafts.length, 1);
    assert.equal(a.drafts[0].session_id, 1);
});

test('turning automatic interruption off before Stop handles an already-cancelled capture safely', async () => {
    const a = integrated(); await a.begin();
    await a.sandbox.toggleAutoInterruption(false); await a.stop();
    assert.equal(a.state('isRecording'), false);
    assert.equal(a.state('voiceTranscribing'), false);
    assert.equal(a.sttRequests().length, 0);
    assert.equal(a.sent.length, 0);
    assert.equal(a.streams[0].track.stops > 0, true);
});

test('the default conversation accepts the server default owner without inventing an avatar', async () => {
    const a = integrated({defaultOwner: true}); await a.begin();
    await a.stop();
    assert.equal(a.sent.length, 1);
    assert.equal(a.state('voiceActivity.getState().enabled'), true);
});

test('a server avatar cannot be mistaken for the default conversation during detector response validation', async () => {
    const a = integrated({defaultOwner: true, serverOwner: 7});
    await a.sandbox.toggleAutoInterruption(true); await tick(); await a.audio();
    assert.equal(a.state('isRecording'), false);
    assert.equal(a.state('voiceActivity.getState().enabled'), false);
    assert.equal(a.sttRequests().length, 0);
    assert.match(a.elements.get('autoInterruptStatus').textContent, /invalid or changed conversation/);
});
