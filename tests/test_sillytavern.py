import io
import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from core import companion, companions, kids, lock, pals, sillytavern
from core.app import create_app
from core.datastore import get_datastore


def jsonl(*rows):
    return ('\r\n'.join(json.dumps(row, ensure_ascii=False) for row in rows) + '\r\n').encode()


HEADER = {'user_name': 'unused', 'character_name': 'unused', 'chat_metadata': {'integrity': 'fictional'}}
ASK = {'name': 'João', 'is_user': True, 'send_date': '2026-11-27T14:41:12-05:00', 'mes': '霧の地図？\nWould you show me?'}
REPLY = {'name': 'Captain Vale', 'is_user': False, 'send_date': 1795808580000,
         'mes': 'Here it is.\nLook at **the compass** 🧭', 'swipes': ['Alternate.', 'Displayed'],
         'extra': {'media': [{'url': 'fictional.png'}]}}
SOURCE = b'\xef\xbb\xbf' + jsonl(HEADER, ASK, {'is_system': True, 'mes': 'Hidden'}, REPLY)


@pytest.fixture
def chat_app(altera_config):
    app = create_app(autostart=False, load_addons=False)
    store = get_datastore()
    avatars = companion.get_services().avatars
    person = pals.create(avatars, 'Captain Vale', 'chill')['id']
    other = pals.create(avatars, 'Another Person', 'chill')['id']
    old = store.ensure_avatar_session(person, 'Original conversation')
    store.save_message(old, 'user', 'The old chat stays available.')
    return app, store, person, other, old


def upload(client, owner, *, source=SOURCE, review=None, preview=False):
    data = {'avatar_id': owner, 'file': (io.BytesIO(source), 'Voyage.jsonl')}
    if review is not None:
        data['review'] = review
    return client.post('/api/sessions/import-jsonl' + ('/preview' if preview else ''), data=data)


def test_review_import_retry_and_export_one_chat(chat_app):
    app, store, person, other, old = chat_app
    client = app.test_client()
    preview = upload(client, person, preview=True)
    assert preview.status_code == 200, preview.json
    data = preview.json
    assert (data['user_name'], data['character_name'], data['message_count']) == ('João', 'Captain Vale', 2)
    assert len(data['warnings']) == 4
    assert [session.id for session in store.list_sessions()] == [old]
    assert upload(client, person).status_code == 409
    assert upload(client, other, review=data['review']).status_code == 409
    assert upload(client, person, source=SOURCE + b'\n', review=data['review']).status_code == 409

    imported = upload(client, person, review=data['review'])
    assert imported.status_code == 201
    session_id = imported.json['session_id']
    assert store.get_session(session_id).avatar_id == person
    assert [(m.role, m.content, m.timestamp) for m in store.get_messages(session_id)] == sillytavern.parse(SOURCE).messages
    assert store.get_messages(session_id)[0].timestamp == '2026-11-27T19:41:12Z'
    assert store.get_messages(old)[0].content == 'The old chat stays available.'
    assert client.get(f'/api/companions/current?session_id={old}').json['avatar']['session_id'] == old
    assert f'window.__SESSION_ID__ = {old};' in client.get(f'/?chat={old}').get_data(as_text=True)
    assert {chat['id'] for chat in client.get(f'/api/sessions?avatar_id={person}').json} == {old, session_id}
    assert client.get(f'/api/sessions?avatar_id={other}').json == []
    assert all(item['reply_state'] == 'saved' for item in client.get(f'/api/messages/{session_id}').json)

    retry = upload(client, person, review=data['review'])
    assert retry.status_code == 200 and retry.json == {'created': False, 'session_id': session_id}
    exported = client.get(f'/api/sessions/{session_id}/export-jsonl')
    assert exported.status_code == 200 and exported.headers['Cache-Control'] == 'no-store'
    assert exported.headers['Content-Disposition'].endswith(f'altera-chat-{session_id}.jsonl')
    roundtrip = sillytavern.parse(exported.data)
    assert roundtrip.messages == sillytavern.parse(SOURCE).messages
    assert (roundtrip.user_name, roundtrip.character_name, roundtrip.warnings) == ('João', 'Captain Vale', [])


def test_malformed_and_oversized_uploads_create_no_sessions(chat_app):
    app, store, person, _, old = chat_app
    client = app.test_client()
    malformed = jsonl(HEADER, ASK) + b'{bad-json}\n' + jsonl(REPLY)
    response = upload(client, person, source=malformed, preview=True)
    assert response.status_code == 400 and 'Line 3' in response.json['error']
    assert upload(client, person, source=b'x' * (sillytavern.MAX_BYTES + 1), preview=True).status_code == 413
    assert upload(client, person, source=jsonl(HEADER, ASK, {**REPLY, 'original_avatar': 'group.png'}),
                  preview=True).status_code == 400
    assert [session.id for session in store.list_sessions()] == [old]


def test_displayed_text_and_unrecognized_timestamp():
    source = jsonl(HEADER, ASK, {**REPLY, 'send_date': 'unknown', 'extra': {'display_text': 'A visible reply.\n'}})
    transcript = sillytavern.parse(source)
    assert transcript.messages[-1] == ('assistant', 'A visible reply.\n', '')
    assert any('hidden message text' in warning for warning in transcript.warnings)
    assert any('timestamps will be blank' in warning for warning in transcript.warnings)


def test_simultaneous_retried_imports_publish_one_session(chat_app):
    app, store, person, _, old = chat_app
    review = upload(app.test_client(), person, preview=True).json['review']
    with ThreadPoolExecutor(2) as workers:
        responses = list(workers.map(lambda _: upload(app.test_client(), person, review=review), range(2)))
    assert sorted(result.status_code for result in responses) == [200, 201]
    assert responses[0].json['session_id'] == responses[1].json['session_id'] != old
    assert len(store.list_sessions()) == 2


def test_imported_chat_cannot_be_opened_in_kids_view_after_pal_switch(chat_app):
    app, store, person, _, old = chat_app
    adult = app.test_client()
    review = upload(adult, person, preview=True).json['review']
    imported = upload(adult, person, review=review).json['session_id']
    kids.enable(True)
    pals.update(companion.get_services().avatars, person, kids=True)
    assert companions.open_companion(person, activate=False)['session_id'] == old
    assert store.session_is_imported(imported)
    with app.test_request_context():
        assert not lock.session_is_kids(imported)
        assert lock.session_is_kids(old)
    assert upload(adult, person, preview=True).status_code == 403
