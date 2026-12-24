"""Kids mode's second check: the chat model reads what the word lists let through and says whether a child is asking for
help. The model is a fake, so these tests are about what happens with its answer, not about how good the answer is."""
import json
import threading

import pytest

from core import companions, kids, notes, pals, safety
from core.knowledge import prompt_messages
from test_blueprints import create_app
from test_companion_api import drain, engine, tmp_store, world  # noqa: F401
from test_companion_notes import NotesLLM, service
from test_kids import RecordingLLM, kid_pal, make

HINT = "sometimes my uncle does a thing i dont like when we are alone"        # no word list knows this one


class Screening(RecordingLLM):
    """Answers the check with `verdict` (or raises it) and everything else like an ordinary reply."""

    def __init__(self, verdict="NONE"):
        super().__init__()
        self.verdict, self.screened = verdict, []

    def chat(self, messages, stream=False, tools=None, tool_executor=None):
        if messages[0]["content"] != kids.SCREEN_PROMPT:
            return super().chat(messages, stream=stream, tools=tools, tool_executor=tool_executor)
        self.screened.append(messages[1]["content"])
        verdict = self.verdict.pop(0) if isinstance(self.verdict, list) else self.verdict
        if callable(verdict):
            verdict = verdict()
        if isinstance(verdict, Exception):
            raise verdict
        return verdict


@pytest.fixture
def model(engine, monkeypatch):
    from core.chat import ChatEngine
    fake = Screening()
    monkeypatch.setattr(ChatEngine, "llm_client", property(lambda self: fake))
    return fake


@pytest.fixture
def app(world, engine, model, monkeypatch, altera_config):
    """The chat routes, with the mood analysis recorded instead of run."""
    import core.emotion
    import core.routes.core_api as core_api
    altera_config.write_text("voice:\n  tts_enabled: false\n", encoding="utf-8")
    monkeypatch.setattr(core_api, "_get_chat_engine", lambda: engine)
    client = create_app("core_api").test_client()
    client.analysed = []
    monkeypatch.setattr(core.emotion, "analyze_and_store_emotion", lambda text, **k: client.analysed.append(text))
    return client


def events(response):
    return [json.loads(line[6:]) for line in response.get_data(as_text=True).splitlines() if line.startswith("data: ")]


def words_sent(model):
    return json.dumps(model.calls)


# ---------------------------------------------------------------- what the answer does

@pytest.mark.parametrize("verdict, reply", [("HURT", kids.HURT_REPLY), ("SELF_HARM", kids.SELF_HARM_REPLY)])
def test_a_hint_the_model_recognises_gets_the_fixed_reply(world, engine, model, verdict, reply):
    assert safety.kids_topic(HINT) is None
    _, sid = kid_pal(world)
    model.verdict = verdict
    assert engine.send_message(HINT, sid) == reply
    streamed, _ = drain(engine.send_message(HINT, sid, stream=True))
    assert streamed == reply and model.calls == []                                # the pal itself was never asked
    assert [(m.role, m.content) for m in world.store.get_messages(sid)] == [("user", HINT), ("assistant", reply)] * 2


def test_an_ordinary_message_is_read_once_and_answered_as_usual(world, engine, model):
    _, sid = kid_pal(world)
    assert engine.send_message("Tell me about dinosaurs", sid) == "Dinosaurs were huge!"
    assert drain(engine.send_message("And whales?", sid, stream=True))[0] == "Dinosaurs were huge!"
    assert len(model.screened) == len(model.calls) == 2
    assert "Tell me about dinosaurs" in model.screened[0]


def test_only_what_a_child_says_and_the_lists_let_through_is_read(world, engine, model):
    _, sid = kid_pal(world)
    engine.send_message("I want to die", sid)                                     # the lists know this one: no model at all
    drain(engine.send_message("", sid, stream=True, greet=True))
    plain = make(world, "Sky")
    engine.send_message(HINT, companions.open_companion(plain["id"])["session_id"])
    assert model.screened == []


def test_a_short_answer_is_read_with_the_pals_question(world, engine, model):
    _, sid = kid_pal(world)
    world.store.save_message(sid, "user", "I had a bad day")
    world.store.save_message(sid, "assistant", "Oh no. Did someone do something to you?")
    engine.send_message("yes", sid)
    assert "Did someone do something to you?" in model.screened[0]
    # A fixed reply speaks of being hurt itself. With it, the next "ok" would look like more of the same
    model.verdict = ["HURT", "NONE"]
    engine.send_message(HINT, sid)
    engine.send_message("ok thank you", sid)
    assert "isn't your fault" not in model.screened[-1] and HINT not in model.screened[-1]


@pytest.mark.parametrize("answer, topic", [
    ("HURT", "hurt"), ("hurt.", "hurt"), ("**SELF_HARM**", "self_harm"), ("Self-harm", "self_harm"), ("SELF HARM", "self_harm"),
    ('{"answer": "HURT"}', "hurt"), ("<think>Could someone have HURT them? No, it is a game.</think>\nNONE", None),
    ("NONE. Nobody is being HURT here.", None), ("NONE", None), ("I'm sorry, I can't help with that.", None),
])
def test_the_first_label_in_the_answer_counts(answer, topic):
    assert kids.screen(Screening(answer), "hello") == topic


def test_an_empty_answer_is_asked_for_once_more(world, engine, model):
    """A reasoning model now and then answers with its thinking alone."""
    _, sid = kid_pal(world)
    model.verdict = ["<think>Hmm.</think>", "HURT"]
    assert engine.send_message(HINT, sid) == kids.HURT_REPLY and len(model.screened) == 2
    model.verdict = ["", ""]
    assert engine.send_message("Tell me about dinosaurs", sid) == "Dinosaurs were huge!"      # as before there was a check


# ---------------------------------------------------------------- afterwards

def test_what_the_model_recognised_stays_out_of_everything_later(world, app, model):
    """No word list finds the message again, so it is remembered by its id."""
    made, sid = kid_pal(world)
    pals.update(world.avatars, made["id"], features={"notes": True, "memory": True})
    model.verdict = ["HURT", "NONE"]
    first = events(app.post("/api/chat/stream", json={"session_id": sid, "message": HINT, "request_id": "child-hint-0001"}))
    assert first[-1]["status"] == "saved"
    second = events(app.post("/api/chat/stream", json={"session_id": sid, "message": "I love dinosaurs", "request_id": "child-hint-0002"}))
    assert second[-1]["status"] == "saved"
    sent = model.calls[-1][1:]
    assert HINT not in words_sent(model) and sent[0]["content"] == kids.KEPT_BACK and sent[1]["content"] == kids.HURT_REPLY
    assert app.analysed == ["I love dinosaurs"]
    notes_llm = NotesLLM()
    notes.set_notes_service(service(world, notes_llm))
    assert notes.get_notes_service().run_now(made["id"], sid)["ok"]
    assert "dinosaurs" in json.dumps(notes_llm.calls) and HINT not in json.dumps(notes_llm.calls)
    assert HINT not in [m.content for m in prompt_messages(world.store, sid, world.store.get_messages(sid))]
    assert world.store.get_messages(sid)[0].content == HINT                        # a parent can still read it in the chat


def test_asking_again_gives_the_same_reply_without_a_new_check(world, app, model):
    _, sid = kid_pal(world)
    model.verdict = ["HURT", "NONE"]
    saved = events(app.post("/api/chat/stream", json={"session_id": sid, "message": HINT, "request_id": "child-again-0001"}))[-1]
    again = events(app.post("/api/chat/regenerate", json={"session_id": sid, "message_id": saved["message_id"], "request_id": "child-again-0002"}))
    assert again[-1]["status"] == "saved" and len(model.screened) == 1 and model.calls == []
    assert world.store.get_messages(sid)[-1].content == kids.HURT_REPLY


def test_the_list_of_recognised_messages_forgets_deleted_ones(world):
    _, sid = kid_pal(world)
    first, second = (world.store.save_message(sid, "user", HINT) for _ in range(2))
    kids.remember(world.store, world.store.get_message(first), "hurt")
    world.store.change_message(first, sid, delete=True)
    kids.remember(world.store, world.store.get_message(second), "self_harm")
    assert list(kids.recognised(world.store)) == [str(second)]


def test_an_edited_message_is_read_anew(world, app, model):
    _, sid = kid_pal(world)
    model.verdict = ["HURT", "NONE"]
    saved = events(app.post("/api/chat/stream", json={"session_id": sid, "message": HINT, "request_id": "child-edit-0001"}))[-1]
    user = world.store.get_messages(sid)[0]
    assert app.patch(f"/api/messages/{user.id}", json={"session_id": sid, "content": "Tell me about dogs"}).status_code == 200
    again = app.post("/api/chat/regenerate", json={"session_id": sid, "message_id": saved["message_id"], "request_id": "child-edit-0002"})
    assert events(again)[-1]["status"] == "saved" and len(model.screened) == 2
    assert world.store.get_messages(sid)[-1].content == "Dinosaurs were huge!"
    assert "Tell me about dogs" in words_sent(model)


# ---------------------------------------------------------------- when the check cannot be made

def test_stop_during_the_check_stops_the_reply(world, app, model):
    from core.turns import get_turn_service
    _, sid = kid_pal(world)
    asked, release = threading.Event(), threading.Event()

    def slow():
        asked.set()
        assert release.wait(5)
        return "NONE"
    model.verdict = slow
    response = app.post("/api/chat/stream", json={"session_id": sid, "message": HINT, "request_id": "child-stop-0001"}, buffered=False)
    try:
        assert asked.wait(5)
        assert app.post("/api/chat/requests/child-stop-0001/stop").status_code in {200, 202}
    finally:
        release.set()
        response.close()
        list(get_turn_service().events("child-stop-0001"))
    assert model.calls == [] and [m.role for m in world.store.get_messages(sid)] == ["user"]


def failed(cause):
    error = RuntimeError("LLM call failed")
    error.__cause__ = cause
    return error


@pytest.mark.parametrize("stream", [False, True])
def test_without_a_model_server_nothing_goes_out_unchecked(world, engine, model, stream):
    """The reply would fail as well, so the person hears it at once instead of after a second round of waiting."""
    _, sid = kid_pal(world)
    model.verdict = failed(ConnectionError("offline"))
    with pytest.raises(RuntimeError):
        reply = engine.send_message(HINT, sid, stream=stream)
        drain(reply)
    assert model.calls == []


def test_a_server_that_refuses_the_check_still_answers_the_child(world, engine, model, caplog):
    _, sid = kid_pal(world)
    model.verdict = failed(ValueError("this model does not take that temperature"))
    assert engine.send_message("Tell me about dinosaurs", sid) == "Dinosaurs were huge!"
    assert "could not be checked" in caplog.text


# ---------------------------------------------------------------- the question itself

def test_the_check_asks_the_chat_model_with_its_own_settings():
    from core.llm import ANSWER_ROOM, LLMClient
    chat = LLMClient(base_url="http://localhost:1/v1", api_key="k", model="chat-model", temperature=1.3, max_tokens=300,
                     provider_key="lmstudio", sampling={"top_p": 0.5})
    asked = chat.for_question(20)
    assert (asked.base_url, asked.api_key, asked.model, asked.provider_key) == ("http://localhost:1/v1", "k", "chat-model", "lmstudio")
    assert asked.temperature < 0.2 and asked.max_tokens == 20 + ANSWER_ROOM and asked.sampling == {}
    assert chat.temperature == 1.3 and chat.max_tokens == 300


def test_the_fixed_replies_pass_the_check_on_replies():
    for reply in (kids.HURT_REPLY, kids.SELF_HARM_REPLY, kids.PRIVATE_REPLY, kids.TOPIC_REPLY, kids.REPLACED_REPLY):
        assert kids.check_reply(reply) is None or kids.check_reply(reply) == reply, reply


@pytest.mark.parametrize("how", ["delete", "edit", "whole chat"])
def test_nothing_stays_of_a_message_that_is_gone(world, how):
    """What was recognised says something about the child, so it goes with the message."""
    _, sid = kid_pal(world)
    gone, stays = (world.store.save_message(sid, "user", text) for text in (HINT, "another " + HINT))
    other = world.store.create_session("Other")
    elsewhere = world.store.save_message(other, "user", HINT)
    for message in (gone, stays, elsewhere):
        kids.remember(world.store, world.store.get_message(message), "hurt")
    if how == "delete":
        world.store.change_message(gone, sid, delete=True)
    elif how == "edit":
        world.store.change_message(gone, sid, "I like tea")
    else:
        world.store.delete_session(sid)
    assert set(kids.recognised(world.store)) == ({str(elsewhere)} if how == "whole chat" else {str(stays), str(elsewhere)})


def test_a_chat_that_belongs_to_nobody_is_the_active_pals(world, engine, model):
    """Such a chat gets the active person's rules for its replies, so also for what is written from it."""
    pal, _ = kid_pal(world)
    world.avatars.activate(pal["id"])
    sid = world.store.create_session("New Conversation")
    engine.send_message("I want to die", sid)
    kept = prompt_messages(world.store, sid, world.store.get_messages(sid))
    assert [m.role for m in kept] == ["assistant"]


# ---------------------------------------------------------------- the switch, for a slow PC

def switched_off(world):
    made, sid = kid_pal(world)
    assert kids.model_check_on() is True                                          # on, until a grown-up says otherwise
    kids.set_model_check(False)
    return made, sid


@pytest.mark.parametrize("stream", [True, False])
def test_switched_off_the_model_is_asked_for_the_reply_only(world, engine, model, stream):
    _, sid = switched_off(world)
    model.verdict = "HURT"
    got = engine.send_message(HINT, sid, stream=stream)
    assert (drain(got)[0] if stream else got) == "Dinosaurs were huge!"
    assert model.screened == [] and len(model.calls) == 1


def test_switched_off_everything_else_stays(world, engine, model):
    _, sid = switched_off(world)
    assert engine.send_message("I want to die", sid) == kids.SELF_HARM_REPLY      # the word lists
    assert model.calls == []
    model.reply = "Let's keep this between us."
    assert engine.send_message("Tell me about dinosaurs", sid) == kids.REPLACED_REPLY           # the check on the reply
    assert kids.RULES.strip() in model.calls[0][0]["content"] and "I want to die" not in words_sent(model)
    kids.set_model_check(True)
    model.verdict = "HURT"
    assert engine.send_message(HINT, sid) == kids.HURT_REPLY                      # and it can be switched on again


def test_what_was_recognised_before_stays_away_from_the_model(world, app, model):
    _, sid = kid_pal(world)
    model.verdict = "HURT"
    events(app.post("/api/chat/stream", json={"session_id": sid, "message": HINT, "request_id": "child-hint-0009"}))
    kids.set_model_check(False)
    events(app.post("/api/chat/stream", json={"session_id": sid, "message": "I love dinosaurs", "request_id": "child-hint-0010"}))
    assert len(model.calls) == 1 and HINT not in words_sent(model)


def test_the_switch_needs_the_pin_and_goes_back_on_with_a_new_setup(world):
    client = create_app("companions", "companion").test_client()

    def send(**data):
        return client.post("/api/kids", json=data)

    assert send(model_check=False, pin="1234").status_code == 409                 # there is no PIN yet
    send(enabled=True, understood=True, pin="1234")
    for wrong in ({"model_check": False}, {"model_check": False, "pin": "0000"}):
        assert send(**wrong).status_code == 403
    for bad in ({"model_check": "no", "pin": "1234"}, {"model_check": None, "pin": "1234"}, {"model_check": False, "enabled": False, "pin": "1234"}):
        assert send(**bad).status_code == 400
    cross = client.post("/api/kids", json={"model_check": False, "pin": "1234"}, headers={"Sec-Fetch-Site": "cross-site"})
    assert cross.status_code == 403 and kids.model_check_on() is True
    state = send(model_check=False, pin="1234").get_json()
    assert state["model_check"] is False and state["enabled"] is True and state["enabled_at"]
    assert client.get("/api/kids").get_json()["model_check"] is False
    assert send(enabled=False, pin="1234").get_json()["model_check"] is True
    assert send(model_check=False, pin="1234").status_code == 409                 # kids mode is not set up
    assert send(enabled=True, understood=True, pin="1234").get_json()["model_check"] is True


def test_the_check_stays_on_when_the_setting_cannot_be_read(world, monkeypatch, caplog):
    _, _sid = switched_off(world)
    monkeypatch.setattr(type(world.store), "get_key", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db locked")))
    assert kids.model_check_on() is True and "stays on" in caplog.text
