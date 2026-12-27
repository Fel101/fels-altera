// The database saves times in UTC without saying so. Every page that shows one must show it on this computer's clock.
process.env.TZ = 'America/New_York';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {savedTime} = require('../static/js/browser-state.js');
const ordinaryPage = require('./helpers/ordinary-page.cjs');
const mainPage = require('./helpers/main-page.cjs');

test('a saved time is read as UTC, and a time with a T or a zone keeps its own meaning', () => {
    assert.equal(savedTime('2026-12-26 23:56:31').toISOString(), '2026-12-26T23:56:31.000Z');
    assert.equal(savedTime('2026-12-26 23:56:31.250').toISOString(), '2026-12-26T23:56:31.250Z');
    assert.equal(savedTime('2026-12-26 23:56').toISOString(), '2026-12-26T23:56:00.000Z');
    assert.equal(savedTime('2026-12-26T23:56:31Z').toISOString(), '2026-12-26T23:56:31.000Z');
    assert.equal(savedTime('2026-12-26T18:56:31-05:00').toISOString(), '2026-12-26T23:56:31.000Z');
    assert.equal(savedTime('2026-12-26T18:56:31').toISOString(), '2026-12-26T23:56:31.000Z');      // written by Python in local time
    for (const nothing of ['', null, undefined, 'bad-date', '<img src=x>']) assert.ok(Number.isNaN(savedTime(nothing).getTime()), String(nothing));
});

test('a message in the chat shows the time it was sent here', () => {
    const page = mainPage();
    page.context.msg = {role: 'user', content: 'Hello', timestamp: '2026-12-26 23:56:31', reply_state: 'saved'};
    assert.match(page.run('createMessageHTML(msg)'), /<div class="message-time">0?6:56\sPM<\/div>/);
    page.context.msg.timestamp = '';
    assert.match(page.run('createMessageHTML(msg)'), /<div class="message-time"><\/div>/);
});

test('the start screen shows the day of the last message here', () => {
    const window = {};
    ordinaryPage(window);
    vm.runInNewContext(fs.readFileSync('static/js/home.js', 'utf8'), {window, Object, Number, Date, String, Promise, URLSearchParams});
    assert.match(window.HomePage.describe({kind: 'pal', messages: 1, last_at: '2026-12-27 02:10:00'}), /last Dec 26, 2026$/);
});
