// Settings: the version, the daily check and the dot that says an update is out (static/js/updates.js).
const test = require('node:test'), assert = require('node:assert/strict'), fs = require('node:fs'), page = require('./helpers/main-page.cjs');
const script = fs.readFileSync('static/js/updates.js', 'utf8'), template = fs.readFileSync('templates/index.html', 'utf8');

async function open(answer) {
    const sent = [];
    const f = page({intercept: call => { if (call.url === '/api/updates') { if (call.method) sent.push(call.body); return answer(call); } }});
    const button = f.run("var settings = document.createElement('button'); settings.setAttribute('data-settings-toggle', ''); document.body.append(settings); settings");
    const all = f.context.document.querySelectorAll;
    f.context.document.querySelectorAll = selector => selector === '[data-settings-toggle]' ? [button] : all(selector);
    f.nodes.get('updatesNews').hidden = f.nodes.get('updatesDailyRow').hidden = true;
    f.run(script); await f.tick(); await f.tick();
    return {f, sent, button, node: name => f.nodes.get('updates' + name)};
}
const state = changes => ({ok: true, status: 200, json: async () => ({current: '1.3.1', phase: 'idle', daily: false, newer: null, ...changes})});

test('a newer version is announced in Settings and on its button, once', async () => {
    const {f, button, node} = await open(() => state({newer: '1.4.0', daily: true}));
    assert.equal(node('News').hidden, false); assert.match(node('News').textContent, /1\.4\.0 is out/);
    assert.equal(node('Daily').checked, true);
    await f.fireTimer(6 * 3600 * 1000); await f.tick(); await f.tick();
    assert.equal(button.children.length, 1); assert.equal(button.children[0].attributes['aria-label'], 'An update is out');
});

test('nothing is announced without one, and the page itself never asks for a check', async () => {
    const {button, sent, node} = await open(() => state({}));
    assert.equal(node('News').hidden, true); assert.equal(button.children.length, 0);
    assert.equal(node('DailyRow').hidden, false); assert.deepEqual(sent, []);
});

test('where updates cannot be managed, the switch stays away', async () => {
    const {node} = await open(() => ({ok: false, status: 403, json: async () => ({error: 'no'})}));
    assert.equal(node('DailyRow').hidden, true);
});

test('the switch saves the choice, and goes back when that fails', async () => {
    let works = true;
    const {node, sent} = await open(call => call.method && !works ? {ok: false, status: 409, json: async () => ({})} : state({daily: works && sent?.length > 0}));
    node('Daily').checked = true; await node('Daily').fire('change');
    assert.deepEqual(sent, [{action: 'daily', on: true}]);
    works = false; node('Daily').checked = true; await node('Daily').fire('change');
    assert.equal(node('Daily').checked, false); assert.match(node('News').textContent, /could not be saved/);
});

test('the version and the update button come first in Settings', () => {
    const settings = template.slice(template.indexOf('class="settings-content"'));
    assert.ok(settings.indexOf('id="updatesOpen"') < settings.indexOf('id="settingsPerson"'));
    assert.ok(settings.indexOf('id="settingsPerson"') < settings.indexOf('id="replySettings"'));
    assert.equal(template.split('id="updatesOpen"').length, 2);
});

test('Settings names the person whose chat is open', () => {
    const source = fs.readFileSync('static/js/companions.js', 'utf8');
    const f = page();
    f.run('var byId = id => document.getElementById(id);' + source.slice(source.indexOf('function renderSettingsPerson('), source.indexOf('\nfunction renderPortraitPanel(')));
    const text = name => f.nodes.get(name).textContent;
    f.nodes.get('settingsPersonName').textContent = 'Altera'; f.nodes.get('settingsPersonTraits').textContent = 'warm, curious';
    f.run("renderSettingsPerson({name: 'Juniper', traits: ['sunny', 'silly']})");
    assert.deepEqual([text('settingsPersonName'), text('settingsPersonTraits')], ['Juniper', 'sunny, silly']);
    assert.equal(f.nodes.get('settingsSpeech').hidden, true);
    f.run("renderSettingsPerson({name: 'Sky'})");
    assert.equal(f.nodes.get('settingsPersonTraits').hidden, true);
    f.run('renderSettingsPerson(null)');
    assert.deepEqual([text('settingsPersonName'), text('settingsPersonTraits')], ['Altera', 'warm, curious']);
    assert.equal(f.nodes.get('settingsSpeech').hidden, false);
});
