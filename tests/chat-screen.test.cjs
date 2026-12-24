// The chat page: how a message is shown, when it scrolls, and how a long chat is opened.
const test = require('node:test'), assert = require('node:assert/strict'), fs = require('node:fs'), page = require('./helpers/main-page.cjs');
// The test page does not build elements out of HTML, so the reply being written is made here.
const REPLY = "var reply = document.createElement('div'), words = document.createElement('div'); reply.id = 'streamingMsg'; reply.className = 'message companion'; "
    + "words.className = 'message-content'; reply.append(words); document.getElementById('messagesContainer').append(reply);";
const show = (f, text) => { f.context.text = text; return f.run('formatMessage(text)'); };

test('the marks people and models write are shown as what they mean', () => {
    const f = page();
    for (const [text, html] of [
        ['**Really** good', '<strong>Really</strong> good'],
        ['*smiles* Hi! *waves back*', '<em>smiles</em> Hi! <em>waves back</em>'],
        ['*a* *b*', '<em>a</em> <em>b</em>'],
        ['***both***', '<strong><em>both</em></strong>'],
        ['**bold with *action* in it**', '<strong>bold with <em>action</em> in it</strong>'],
        ['I _love_ it', 'I <em>love</em> it'],
        ['# Plan\n- eggs\n* milk', '<strong>Plan</strong><br>• eggs<br>• milk'],
        ['use `a * b * c`', 'use <code>a * b * c</code>'],
        ['Look:\n```js\nlet a = **1**;\nb\n```\nok', 'Look:<pre><code>let a = **1**;\nb</code></pre>ok'],
        ['Still writing:\n```\nhalf', 'Still writing:<pre><code>half</code></pre>'],
    ]) assert.equal(show(f, text), html, text);
});

test('what only looks like a mark stays as it was written', () => {
    const f = page();
    for (const text of ['5 * 3 * 2 = 30', '2*3*4', 'some_file_name', 'an asterisk* and another*', '** not bold **', 'half **bold', '*half', '* * *', '---', '#1 fan', '-5 degrees', 'https://example.com/_a_b'])
        assert.equal(show(f, text), text, text);
});

test('a message can never bring its own HTML', () => {
    const f = page();
    for (const text of ['<img src=x onerror=alert(1)>', '**<b>x</b>**', '`<script>`', '```\n<i>x</i>\n```', '*<a href="x">y</a>*', '\u00000\u0000<u>']) {
        const left = show(f, text).replace(/<\/?(?:strong|em|code|pre|br)>/g, '');
        assert.doesNotMatch(left, /[<>]/, text);
    }
    assert.equal(show(f, null), '');
});

test('a picture still takes its place among formatted words', () => {
    const f = page();
    assert.equal(show(f, '*smiles*\n[[photo:p-0123456789]]'), '<em>smiles</em><div class="photo-card" data-photo-id="p-0123456789"></div>');
});

test('Copy and Edit get the words as they were written', () => {
    const f = page();
    f.run(REPLY + "var sent = appendMessage('user', '*waves*\\nhello'); updateStreamingMessage('**Hi**')");
    assert.equal(f.run('sent.writtenText'), '*waves*\nhello');
    assert.equal(f.run("document.getElementById('streamingMsg').writtenText"), '**Hi**');
    const controls = fs.readFileSync('static/js/chat-controls.js', 'utf8');
    assert.match(controls, /content: user\.writtenText \?\?/);
    assert.match(controls, /record\.id \? record\.content : element\.writtenText/);
});

function chat() {
    const f = page(), box = f.nodes.get('messagesContainer');
    Object.assign(box, {scrollHeight: 5000, clientHeight: 500, scrollTop: 4500});
    f.run(REPLY);
    const scrolled = async top => { box.scrollTop = top; await box.fire('scroll'); };
    const settle = async () => { while (await f.fireTimer(50)); };
    return {f, box, scrolled, settle, latest: f.nodes.get('latestBtn')};
}

test('scrolling up while a reply arrives is left alone', async () => {
    const {f, box, scrolled, settle, latest} = chat();
    f.run("updateStreamingMessage('One')"); await settle();
    assert.equal(box.scrollTop, 5000);
    await scrolled(4500); await scrolled(3000);
    assert.equal(latest.hidden, false);
    box.scrollHeight = 5400; f.run("updateStreamingMessage('One two')"); await settle();
    assert.equal(box.scrollTop, 3000);
    await scrolled(4890);                                  // back at the end: it follows again
    assert.equal(latest.hidden, true);
    f.run("updateStreamingMessage('One two three')"); await settle();
    assert.equal(box.scrollTop, 5400);
});

test('a small scroll up is enough, also when the next words are already on their way', async () => {
    const {f, box, scrolled, settle} = chat();
    await scrolled(4500);
    f.run("updateStreamingMessage('One')");
    await scrolled(4470); await settle();
    assert.equal(box.scrollTop, 4470);
});

test('your own message and the Latest button go to the end', async () => {
    const {f, box, scrolled, settle, latest} = chat();
    await scrolled(4500); await scrolled(1000);
    f.run("appendMessage('user', 'hello')"); await settle();
    assert.equal(box.scrollTop, 5000);
    await scrolled(4500); await scrolled(1000);
    assert.equal(latest.hidden, false);
    f.run('showLatest()'); await settle();
    assert.equal(box.scrollTop, 5000); assert.equal(latest.hidden, true);
});

test('dots that disappear at the end do not count as scrolling up', async () => {
    const {f, box, scrolled, settle} = chat();
    await scrolled(4500);
    box.scrollHeight = 4940; await scrolled(4440);         // the page got shorter, and the browser moved with it
    f.run("updateStreamingMessage('One')"); await settle();
    assert.equal(box.scrollTop, 4940);
});

function saved(messages, earlier) {
    return {ok: true, status: 200, headers: {get: name => name === 'X-Earlier-Messages' ? (earlier ? '1' : '0') : null}, json: async () => messages};
}
const row = id => ({id, role: id % 2 ? 'user' : 'assistant', content: `message ${id}`, timestamp: '2026-01-01', reply_state: 'saved'});

test('a long chat opens with its newest messages and offers the earlier ones', async () => {
    const asked = [];
    const f = page({intercept: call => { if (call.url.startsWith('/api/messages/')) { asked.push(call.url); return saved([row(301), row(302)], true); } }});
    await f.run('currentSessionId = 7; loadMessages(7)');
    assert.deepEqual(asked, ['/api/messages/7?limit=100']);
    const html = f.nodes.get('messagesContainer').innerHTML;
    assert.ok(html.indexOf('Show earlier messages') >= 0 && html.indexOf('Show earlier messages') < html.indexOf('message 301'));
});

test('a short chat has nothing to offer', async () => {
    const f = page({intercept: call => call.url.startsWith('/api/messages/') ? saved([row(1)], false) : undefined});
    await f.run('currentSessionId = 7; loadMessages(7)');
    assert.doesNotMatch(f.nodes.get('messagesContainer').innerHTML, /Show earlier/);
});

function openChat(answer) {
    const asked = [];
    const f = page({intercept: call => { if (call.url.startsWith('/api/messages/')) { asked.push(call.url); return answer(call); } }});
    const box = f.nodes.get('messagesContainer');
    f.run(`currentSessionId = 7;
        var button = document.createElement('button'); button.id = 'earlierMessages';
        var first = document.createElement('div'); first.className = 'message'; first.dataset.messageId = '301';
        document.getElementById('messagesContainer').append(button, first)`);
    Object.assign(box, {scrollHeight: 2000, clientHeight: 500, scrollTop: 10});
    return {f, box, asked, button: f.run('button')};
}

test('the earlier messages come before the first one, and the button goes with the last of them', async () => {
    const {f, asked, button} = openChat(() => saved([row(299), row(300)], false));
    await f.run('showEarlierMessages()');
    assert.deepEqual(asked, ['/api/messages/7?limit=100&before=301']);
    assert.equal(button.isConnected, false);
});

test('while there are more, the button stays; when it fails, it says so', async () => {
    let fine = true;
    const {f, button} = openChat(() => fine ? saved([row(299)], true) : {...saved({error: 'no'}, false), ok: false});
    await f.run('showEarlierMessages()');
    assert.ok(button.isConnected && !button.disabled); assert.equal(button.textContent, 'Show earlier messages');
    fine = false; await f.run('showEarlierMessages()');
    assert.ok(button.isConnected && !button.disabled); assert.match(button.textContent, /Try again/);
});

test('earlier messages of a chat that was left are not shown in the next one', async () => {
    let answer;
    const {f, button} = openChat(() => new Promise(resolve => { answer = resolve; }));
    const loading = f.run('showEarlierMessages()'); await f.tick();
    f.run('currentSessionId = 8'); answer(saved([row(299)], false)); await loading;
    assert.ok(button.isConnected);
});
