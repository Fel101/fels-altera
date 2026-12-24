"""A long chat is opened with its newest messages; the page asks for the earlier ones (GET /api/messages/<chat>)."""
import pytest

from core import companions, crisis
from core.turns import get_turn_service
from test_companion_api import engine, tmp_store, world  # noqa: F401
from test_crisis import app  # noqa: F401
from test_pals import make


@pytest.fixture()
def chat(world):
    sid = companions.open_companion(make(world, "Sky")["id"])["session_id"]
    for n in range(1, 251):
        world.store.save_message(sid, "user" if n % 2 else "assistant", f"message {n}")
    return sid


def part(app, sid, query=""):
    response = app.get(f"/api/messages/{sid}{query}")
    assert response.status_code == 200
    return response.get_json(), response.headers["X-Earlier-Messages"] == "1"


def test_the_parts_together_are_the_whole_chat(app, chat):
    whole, more = part(app, chat)
    assert len(whole) == 250 and not more
    found, query = [], "?limit=100"
    sizes = []
    while True:
        messages, more = part(app, chat, query)
        found, sizes = messages + found, sizes + [len(messages)]
        if not more:
            break
        query = f"?limit=100&before={messages[0]['id']}"
    assert sizes == [100, 100, 50] and found == whole


def test_a_chat_that_just_fits_offers_nothing_earlier(app, chat):
    assert [part(app, chat, f"?limit={n}")[1] for n in (249, 250, 251)] == [True, False, False]


@pytest.mark.parametrize("query", ["?limit=0", "?limit=-5", "?limit=99999999999999999999", "?limit=5&before=0", "?limit=5&before=-1",
                                   "?limit=5&before=99999999999999999999999", "?limit=x&before=y"])
def test_odd_numbers_are_no_trouble(app, chat, query):
    part(app, chat, query)


def test_a_failed_reply_is_shown_only_under_its_own_message(app, world, chat):
    messages, _ = part(app, chat)
    asked = messages[40]["id"]                                              # an early message whose reply failed
    service = get_turn_service(world.store)
    with service.connection() as conn:
        conn.execute("INSERT INTO chat_turns (request_id,fingerprint,session_id,status,response,error,user_message_id,process_id) "
                     "VALUES ('failed-early-1','x',?,'failed','','It failed',?,'x')", (chat, asked))
        conn.execute("INSERT INTO chat_turns (request_id,fingerprint,session_id,status,response,error,process_id) "
                     "VALUES ('failed-alone-1','x',?,'failed','','Nothing was saved','x')", (chat,))

    def drafts(query):
        return [m["request_id"] for m in part(app, chat, query)[0] if m.get("draft")]
    newest = part(app, chat, "?limit=100")[0]
    assert drafts("?limit=100") == ["failed-alone-1"]                       # belongs to no message: with the newest ones
    assert drafts(f"?limit=100&before={newest[0]['id']}") == []
    assert drafts(f"?limit=100&before={messages[60]['id']}") == ["failed-early-1"]


def test_help_cards_are_the_same_in_parts_as_in_the_whole(app, world, chat):
    world.store.save_message(chat, "user", "I want to die")
    world.store.save_message(chat, "user", "I still want to die")
    for n in range(6):
        world.store.save_message(chat, "user", f"later {n}")

    def cards(query):
        return {m["content"] for m in part(app, chat, query)[0] if m.get("help")}
    assert cards("") == {"I want to die"} == cards("?limit=50")
    assert cards("?limit=7") == set()                                       # its first mention, with the card, is earlier
    assert crisis.LOOK_BACK > 100
