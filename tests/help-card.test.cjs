// The help card under a message (core/crisis.py decides when; the page only draws it).
const test = require('node:test'), assert = require('node:assert/strict'), fixture = require('./helpers/main-page.cjs');
const help = {text: 'You <b>matter</b>.', numbers: 'Call 988.', url: 'https://findahelpline.com', link: 'Find a helpline', note: 'From Altera.'};

test('a saved message brings its help card back, as plain words', () => {
    const f = fixture();
    f.context.saved = {role: 'user', content: 'hello', timestamp: '2026-01-01', help};
    const html = f.run('createMessageHTML(saved)');
    assert.match(html, /class="help-card" role="note"/);
    assert.match(html, /You &lt;b&gt;matter&lt;\/b&gt;\./);
    assert.match(html, /<a href="https:\/\/findahelpline\.com" target="_blank" rel="noreferrer">Find a helpline<\/a>/);
    assert.doesNotMatch(f.run("createMessageHTML({role: 'user', content: 'hello', timestamp: '2026-01-01'})"), /help-card/);
});

test('only a plain https address becomes a link', () => {
    const f = fixture();
    for (const url of ['javascript:alert(1)', 'https://x.example/" onclick="alert(1)', 'http://x.example']) {
        f.context.help = {...help, url};
        assert.doesNotMatch(f.run('helpCardHTML(help)'), /<a /);
    }
});

test('a card for the reply goes under the reply', () => {
    const f = fixture(), container = f.nodes.get('messagesContainer');
    f.context.help = help;
    f.run("appendMessage('user', 'hello'); appendMessage('companion', 'Are you thinking about ending your life?').id = 'streamingMsg'; showHelpCard(help, true); showHelpCard(help, true)");
    assert.deepEqual(container.children.slice(-3).map(node => node.id || node.className), ['message user', 'streamingMsg', 'help-card']);
});

test('a reply that is written again takes the card of the old one away and brings its own', () => {
    const f = fixture(), container = f.nodes.get('messagesContainer');
    f.context.help = help;
    f.run("appendMessage('user', 'hello'); var old = appendMessage('companion', 'old'); old.id = 'old'; old.after(newHelpCard(help)); appendMessage('user', 'later')");
    f.run("appendMessage('companion', 'new').id = 'streamingMsg'; showHelpCard(help, true); replaceReply(old, document.getElementById('streamingMsg'))");
    assert.deepEqual(container.children.slice(-4).map(node => node.id || node.className), ['message user', 'streamingMsg', 'help-card', 'message user']);
    f.run("var plain = appendMessage('companion', 'plain'); plain.id = 'plain'; replaceReply(document.getElementById('streamingMsg'), plain)");
    assert.deepEqual(container.children.slice(-3).map(node => node.id || node.className), ['message user', 'plain', 'message user']);
});

test('another answer shows its own card, or takes the card away', () => {
    const f = fixture(), container = f.nodes.get('messagesContainer');
    f.context.help = help;
    f.run("var reply = appendMessage('companion', 'reply'); setHelpCard(reply, help); setHelpCard(reply, help)");
    assert.equal(container.querySelectorAll('.help-card').length, 1);
    f.run('setHelpCard(reply, undefined)');
    assert.equal(container.querySelectorAll('.help-card').length, 0);
});

test('the card goes under the message that was just sent, above the typing dots, and only once', () => {
    const f = fixture(), container = f.nodes.get('messagesContainer');
    f.context.help = help;
    f.run("appendMessage('user', 'hello'); showTypingIndicator(); showHelpCard(help); showHelpCard(help)");
    assert.deepEqual(container.children.slice(-3).map(node => node.id || node.className), ['message user', 'help-card', 'typingIndicator']);
    assert.equal(container.querySelectorAll('.help-card').length, 1);
    f.run("appendMessage('companion', 'I am here'); appendMessage('user', 'thank you'); showHelpCard(help)");
    assert.equal(container.querySelectorAll('.help-card').length, 2);
});
