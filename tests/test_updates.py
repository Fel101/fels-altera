from datetime import UTC, datetime, timedelta
from hashlib import sha256
from io import BytesIO
import json
import subprocess
from threading import Event
from types import SimpleNamespace

import pytest

from core import updates
from scripts import windows_install


def test_release_check_uses_the_published_version_and_exact_installer(monkeypatch):
    release = {'tag_name': 'v1.0.1', 'assets': [{'name': 'FelsAltera-Setup-1.0.1.exe', 'size': 1000},
                                                {'name': 'SHA256SUMS'}]}
    monkeypatch.setattr(updates, 'VERSION', '1.0.0')
    monkeypatch.setattr(updates, 'read_small', lambda url, limit: json.dumps(release).encode())
    assert updates.check_release()[0] == {'version': '1.0.1', 'size': 1000}
    release['assets'][0]['name'] = 'Other-Setup.exe'
    assert updates.check_release()[0]['size'] is None
    release['tag_name'] = 'v0.9.2'
    assert updates.check_release()[0] is None


@pytest.mark.parametrize('url', [
    'http://github.com/Fel101/Altera', 'https://github.com:8080/Fel101/Altera',
    'https://github.com.example.test/Altera', 'https://example.test@github.com/Altera',
])
def test_download_redirects_stay_on_github_https(url):
    with pytest.raises(updates.UpdateError):
        updates.ReleaseRedirects().redirect_request(None, None, 302, '', None, url)


@pytest.mark.parametrize('outcome', ['ok', 'checksum', 'stop'])
def test_download_only_publishes_a_complete_approved_installer(tmp_path, monkeypatch, outcome):
    tmp_path = tmp_path.resolve()
    payload = b'version one installer'
    digest = sha256(payload).hexdigest()
    manifest = f'{digest}  FelsAltera-Setup-1.0.1.exe\n'.encode()
    monkeypatch.setattr(updates, 'read_small', lambda *args: manifest)
    provided = payload if outcome != 'checksum' else b'?' * len(payload)
    monkeypatch.setattr(updates, 'open_release', lambda url: BytesIO(provided))
    stopped = Event()
    release = {'version': '1.0.1', 'size': len(payload)}

    def callback(total):
        if outcome == 'stop':
            stopped.set()

    if outcome == 'checksum':
        with pytest.raises(updates.UpdateError, match='checksum'):
            updates.download_release(tmp_path, release, callback, stopped)
    else:
        assert updates.download_release(tmp_path, release, callback, stopped) == (outcome == 'ok')
    folder = tmp_path / 'update'
    assert not list(folder.glob('*.partial'))
    if outcome == 'ok':
        assert json.loads((folder / 'pending.json').read_text()) == {'version': '1.0.1', 'sha256': digest}
        assert (folder / 'FelsAltera-Setup-1.0.1.exe').read_bytes() == payload
    else:
        assert not list(folder.iterdir())


def test_failed_setup_keeps_the_active_release_and_undo_keeps_instance_data(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    for version in ['1.0.0', '1.0.1']:
        path = windows_install.installed_python(windows_install.release_path(root, version), windowless=True)
        path.parent.mkdir(parents=True)
        path.touch()
    monkeypatch.setattr(windows_install.subprocess, 'run', lambda *args, **kwargs: SimpleNamespace(returncode=0))
    windows_install.finish_install(root, '1.0.0', root / 'wheels')
    saved = root / 'instance' / 'saved-chat.txt'
    saved.write_text('Keep this conversation.', encoding='utf-8')
    with monkeypatch.context() as fail:
        fail.setattr(windows_install.subprocess, 'run', lambda *args, **kwargs: SimpleNamespace(returncode=1))
        with pytest.raises(ValueError, match='required packages'):
            windows_install.finish_install(root, '1.0.1', root / 'wheels')
    assert windows_install.read_installation(root) == {'current': '1.0.0', 'previous': None}
    windows_install.finish_install(root, '1.0.1', root / 'wheels')
    assert windows_install.read_installation(root) == {'current': '1.0.1', 'previous': '1.0.0'}
    with pytest.raises(ValueError, match='newer'):
        windows_install.plan_install(root, '1.0.0')
    windows_install.undo(root)
    assert windows_install.read_installation(root) == {'current': '1.0.0', 'previous': None}
    assert saved.read_text(encoding='utf-8') == 'Keep this conversation.'


@pytest.mark.parametrize('upgrade', [False, True])
def test_optional_failures_leave_core_available_and_can_be_retried(tmp_path, monkeypatch, upgrade):
    root = tmp_path.resolve()
    old, new = '1.0.0', '1.0.1'
    for version in (old, new):
        python = windows_install.installed_python(windows_install.release_path(root, version), windowless=True)
        python.parent.mkdir(parents=True)
        python.touch()
    if upgrade:
        monkeypatch.setattr(windows_install.subprocess, 'run', lambda *args, **kwargs: SimpleNamespace(returncode=0))
        windows_install.finish_install(root, old, root / 'wheels')
    expected = {'current': new, 'previous': old if upgrade else None}
    calls = []
    fail = True

    def run(command, *, timeout, **kwargs):
        if '--offline' in command:
            calls.append('core')
        else:
            assert windows_install.read_installation(root) == expected
            calls.append(command[-1] if '--download-model' in command else 'kokoro')
            if fail and calls[-1] == 'memory':
                return SimpleNamespace(returncode=1)
            if fail and calls[-1] == 'kokoro':
                raise subprocess.TimeoutExpired(command, timeout)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(windows_install.subprocess, 'run', run)
    warnings = windows_install.finish_install(root, new, root / 'wheels', models=True, voice=True)
    assert calls == ['core', 'memory', 'speech', 'kokoro']
    assert windows_install.read_installation(root) == expected
    assert len(warnings) == 2
    assert 'MiniLM memory model could not be installed' in warnings[0]
    assert 'Kokoro voice timed out' in warnings[1]
    assert all('Run Setup again' in warning for warning in warnings)
    assert (root / windows_install.WARNINGS_FILE).is_file()
    fail = False
    assert windows_install.finish_install(root, new, root / 'wheels', models=True, voice=True) == []
    assert windows_install.read_installation(root) == expected
    assert not (root / windows_install.WARNINGS_FILE).exists()
    assert not (root / windows_install.NOTICE_FILE).exists()


def test_source_copy_checks_on_request_and_refuses_install(monkeypatch):
    from core.app import create_app

    checked = Event()

    def check_release():
        checked.set()
        return None, 'No Altera release.'

    monkeypatch.setattr(updates, 'check_release', check_release)
    client = create_app(autostart=False).test_client()
    assert client.get('/api/updates').json['managed'] is False
    assert not checked.is_set()
    assert client.post('/api/updates', json={'action': 'check'},
                       headers={'Origin': 'https://example.test'}).status_code == 403
    assert not checked.is_set()
    assert client.post('/api/updates', json={'action': 'check'}).status_code == 200
    assert checked.wait(3)
    assert client.post('/api/updates', json={'action': 'install'}).status_code == 409


class Store(dict):
    def get_key(self, key):
        return self.get(key)

    def set_key(self, key, value):
        self[key] = value


@pytest.fixture()
def looks(monkeypatch):
    """How often GitHub was asked; found[0] is what it answers."""
    looks = SimpleNamespace(count=0, found=[None], done=Event())

    def check_release():
        looks.count += 1
        looks.done.set()
        if isinstance(looks.found[0], Exception):
            raise looks.found[0]
        return ({'version': looks.found[0], 'size': None} if looks.found[0] else None), 'Checked.'
    monkeypatch.setattr(updates, 'check_release', check_release)
    return looks


def look(service, store):
    """What the page gets, once a check that this started is done."""
    service.overview(store)
    for _ in range(300):
        if service.status()['phase'] == 'idle':
            return service.overview(store)
        Event().wait(.01)
    raise AssertionError('The check did not end.')


def test_github_is_not_asked_unless_daily_checks_are_on(looks):
    service, store = updates.UpdateService(None), Store()
    assert look(service, store)['daily'] is False and looks.count == 0
    service.set_daily(store, True)
    looks.found[0] = '99.0.0'
    assert look(service, store)['newer'] == '99.0.0' and looks.count == 1
    assert look(service, store)['newer'] == '99.0.0' and looks.count == 1                # once a day, not at every page
    again = updates.UpdateService(None)                                                    # Altera was started again
    assert look(again, store)['newer'] == '99.0.0' and looks.count == 1
    service.set_daily(store, False)
    assert look(again, store)['newer'] == '99.0.0'


def test_a_day_later_it_looks_again(looks):
    service, store = updates.UpdateService(None), Store()
    service.set_daily(store, True)
    look(service, store)
    yesterday = datetime.now(UTC) - timedelta(days=1, minutes=1)
    service.checked_at = service.tried_at = yesterday
    store[updates.CHECKS_KEY]['checked_at'] = yesterday.isoformat()
    look(service, store)
    assert looks.count == 2


def test_without_a_connection_it_waits_before_trying_again(looks):
    service, store = updates.UpdateService(None), Store()
    service.set_daily(store, True)
    looks.found[0] = OSError('offline')
    look(service, store), look(service, store)
    assert looks.count == 1 and 'checked_at' not in store[updates.CHECKS_KEY]
    service.tried_at -= timedelta(hours=1, minutes=1)
    look(service, store)
    assert looks.count == 2


def test_the_news_ends_when_that_version_is_installed(monkeypatch, looks):
    store = Store({updates.CHECKS_KEY: {'daily': False, 'checked_at': datetime.now(UTC).isoformat(), 'newer': '99.0.0'}})
    assert updates.UpdateService(None).overview(store)['newer'] == '99.0.0'
    monkeypatch.setattr(updates, 'VERSION', '99.0.0')
    assert updates.UpdateService(None).overview(store)['newer'] is None
    for odd in (None, 5, 'x', '', ['1.0.0']):
        store[updates.CHECKS_KEY]['newer'] = odd
        assert updates.UpdateService(None).overview(store)['newer'] is None


def test_the_daily_check_is_turned_on_from_the_page(looks):
    from core.app import create_app
    client = create_app(autostart=False).test_client()
    assert client.get('/api/updates').json['daily'] is False
    assert client.post('/api/updates', json={'action': 'daily', 'on': 'yes'}).status_code == 400
    assert client.post('/api/updates', json={'action': 'daily', 'on': True}).json['daily'] is True
    assert looks.done.wait(3)
    assert client.post('/api/updates', json={'action': 'daily', 'on': False}).json['daily'] is False
    assert client.get('/api/updates').json['daily'] is False
