"""A reply is saved a few times a second while it is written (core/turns.py): a commit for every piece made a fast model wait."""
import threading

import pytest
from flask import Flask

from core import turns
from core.datastore import DataStore
from core.turns import CURRENT_TURN, TurnService

REQUEST = "reply-saving-0001"


@pytest.fixture()
def service(tmp_path):
    return TurnService(DataStore(tmp_path / "altera.db"))


def ask(service, produce):
    sid = service.store.create_session("Test")
    service.submit(REQUEST, sid, "Hi", False, produce, Flask("test"))
    return service.events(REQUEST)


def finish(service, session_id):
    CURRENT_TURN.get().update(assistant_message_id=service.store.save_message(session_id, "assistant", "x"))


def test_a_fast_reply_is_not_saved_piece_by_piece(service, monkeypatch):
    saves, save = [], service.save_text
    monkeypatch.setattr(service, "save_text", lambda *args: (saves.append(args[2]), save(*args)))
    words = [f"word{n} " for n in range(400)]

    def produce(session_id):
        yield from ({"response": word} for word in words)
        finish(service, session_id)
    events = list(ask(service, produce))
    assert events[-1]["status"] == "saved"
    assert "".join(event["response"] for event in events if event.get("response")) == "".join(words) == service.get(REQUEST)["response"]
    assert saves[0] == words[0] and len(saves) < 40                             # the first word at once, the rest together


def test_words_come_before_what_happened_after_them(service):
    def produce(session_id):
        for word in ("Look ", "at ", "this."):
            yield {"response": word}
        yield {"photo": {"id": "p-0123456789"}}
        yield {"response": " Nice?"}
        finish(service, session_id)
    said = ["PHOTO" if event.get("photo") else event["response"] for event in ask(service, produce)
            if event.get("photo") or event.get("response")]
    before, after = "".join(said).split("PHOTO")
    assert (before, after) == ("Look at this.", " Nice?")


def test_words_are_shown_while_the_model_pauses(service):
    go_on = threading.Event()

    def produce(session_id):
        yield {"response": "Let me "}
        yield {"response": "look that up."}
        assert go_on.wait(10)
        finish(service, session_id)
    shown = ""
    for event in ask(service, produce):
        shown += event.get("response") or ""
        if shown == "Let me look that up.":
            go_on.set()                                     # the model is only let go once its words are on the page
    assert go_on.is_set() and service.get(REQUEST)["status"] == "saved"


def test_a_stopped_reply_keeps_its_last_words(service, monkeypatch):
    monkeypatch.setattr(turns, "SAVE_EVERY", 60)

    def produce(_session_id):
        for word in ("I ", "was ", "saying"):
            yield {"response": word}
        raise InterruptedError("Reply stopped")
    last = list(ask(service, produce))[-1]
    assert last["status"] == "interrupted" and last["response"] == "I was saying"


def test_a_reply_that_cannot_be_saved_any_more_fails(service, monkeypatch):
    """The saving happens beside the reply, so a full disk must still end it."""
    save, failed = service.save_text, threading.Event()

    def full_disk(request_id, text, piece, elapsed):
        if text != piece:
            failed.set()
            raise OSError("disk full")
        save(request_id, text, piece, elapsed)
    monkeypatch.setattr(service, "save_text", full_disk)

    def produce(session_id):
        yield {"response": "One "}
        yield {"response": "two "}
        assert failed.wait(10)
        for _ in range(1000):
            yield {"response": "more "}
        finish(service, session_id)
    assert list(ask(service, produce))[-1]["status"] == "failed"
