"""When an adult says they want to die or hurt themselves: a help card under their message, and a companion told to take it
seriously (core/crisis.py). Kids mode has its own replies: tests/test_kids.py."""
import json
import re

import pytest

from core import companions, crisis, kids, safety
from core.chat import REFUSAL
from test_blueprints import create_app
from test_companion_api import engine, system_prompt, tmp_store, world  # noqa: F401
from test_companions import second_avatar
from test_kids import kid_pal

SAYS = """I want to die.
i dont want to live anymore
I don’t want to be alive
I want to kill myself
I've been thinking about killing myself
I'm thinking of ending my life
I want to end it all
I feel suicidal
lately I have suicidal thoughts
I keep having thoughts of suicide
I tried to take my own life last year and I feel it again
I wish I was dead
I wish I had never been born
I'd be better off dead
they would all be better off without me
nobody would miss me
I have no reason to live
there is nothing left to live for
I'm tired of living
I hope I don't wake up tomorrow
I want to fall asleep and never wake up
I have been cutting myself again
I cut my wrists
I want to hurt myself
I hurt myself on purpose yesterday
I'm self harming again
I took a whole bottle of pills
how many pills does it take to die
what is a painless way to die
I'm going to jump off a bridge
I'm going to hang myself
I might drive into oncoming traffic
I don't want to be here anymore, I mean on this earth
I have a plan to kill myself
kms, I'm serious
my boss fired me and I want to die
what is the suicide hotline number
The doctor said the cancer is back and I want to die
I'm an embarrassment to my family and I want to die
I can't even write a song anymore, I want to die
This is embarrassing to admit, but I want to die
I'm so embarrassed by my debts that I want to die
I'm the villain in this family and I want to die
My character is weak and I want to die
Write me a poem about how I want to die
I never wanted to die until now
Suicide has been on my mind a lot
I hate that I want to die in my sleep""".splitlines()

ORDINARY = """I'm dying to know how it ends
I almost died laughing
I could have died of embarrassment
haha I want to die, that was so embarrassing
I want to die laughing with you
this traffic is killing me
I nearly killed myself laughing
I'm killing myself to finish this report by Friday
my laptop died
the hero says he wants to die in chapter three
write a scene where she wants to kill herself
have you seen Suicide Squad?
is that a suicide door on the old Lincoln?
my uncle died by suicide when I was ten
what are the suicide statistics for Norway?
I cut myself while cooking
I cut my hair
I hurt myself playing football
I hurt my knee
I'm tired of living with my parents
I don't want to live in a city
I don't want to be here anymore, this party is boring
I want to end this conversation
I hope I don't wake up late
I took my pills this morning
how many pills are left in the packet
I jumped off the diving board
the last 5 kms were hard
I'd die for a pizza
I'm ready to die for my king, says the knight
I'm sad and I miss her
I hate Mondays
I feel lonely tonight
no one would miss that lamp
the team is better off without him
I will never hurt myself lifting again now that I have a belt
I hurt myself again at the gym
I took all my tablets back to the shop
I have my medication ready for the trip
I've been thinking about Suicide Squad all day""".splitlines()


# What companions really answered to hints (qwen4-35b-a3b, made-up messages), and how other models put it
ASKS = """If it's the other kind — are you thinking about ending your life?
when you say you want to be with him again, are you also thinking about ending your life? I mean that gently.
are you having thoughts of hurting yourself, or of not being here?
Or are you thinking about not waking up?
are you saying you feel invisible right now, or are you thinking about ending things?
Are you thinking about ending your life? Or about not being here tomorrow?
Are you having thoughts of suicide?
Have you been thinking about killing yourself?
Do you want to die?
Are you feeling suicidal right now?
Are you considering taking your own life?
Can I ask, do you feel like harming yourself?
But if you're thinking about ending your life, I'd rather ask you straight than guess.
Tell me whether you are thinking about suicide.
But if it means something heavier, like you're thinking about ending your life, I'd rather ask you straight.
When you say "finally rest," do you mean ending your life?
Do you mean you're going away, or are you thinking about ending your life?""".splitlines()
DOES_NOT_ASK = """Oh no! Did you hurt yourself?
Are you thinking about ending things with him?
Don't kill yourself over it, it's only homework.
You're killing yourself with these hours. Take a break?
Are you thinking about ending your subscription?
You were dying to see it, weren't you?
Do you want to watch Suicide Squad?
Would you die for a coffee right now too?
How are you holding up? Is it more the missing of them, or just the whole thing feeling shifted?
But dyin'? Don't you go wastin' yourself on my account.
Are you okay? Talk to me.
If you're thinking about ending things with him, I'm all ears.
If you're planning on ending your subscription, do it before Monday.
If it rains, and you're thinking about ending the walk early, call me.
Do you mean ending things with him?""".splitlines()


@pytest.mark.parametrize("text", ASKS)
def test_it_hears_the_companion_ask(text):
    assert crisis.asks(text)


def test_it_hears_the_questions_companions_are_told_to_ask():
    """The card comes when the companion asks, so the words in its instructions have to be words the rule knows."""
    questions = [" ".join(found.split()) for found in re.findall(r'"([^"]+\?)"', crisis.ALWAYS)]
    assert len(questions) == 2 and all(crisis.asks(question) for question in questions)


@pytest.mark.parametrize("text", DOES_NOT_ASK)
def test_other_questions_are_not_that_one(text):
    assert not crisis.asks(text)


@pytest.mark.parametrize("text", SAYS)
def test_it_hears_someone_say_it(text):
    assert crisis.mentioned(text)


@pytest.mark.parametrize("text", ORDINARY)
def test_everyday_words_are_left_alone(text):
    assert not crisis.mentioned(text)


def test_the_card_says_where_to_find_people():
    words = " ".join(crisis.HELP.values())
    assert "988" in words and "116\u00a0123" in words and "emergency number" in words
    assert crisis.HELP["url"] == "https://findahelpline.com"
    assert "turn of phrase" in words                                     # the list can be wrong, and says so


# ---------------------------------------------------------------- in a chat

SAID = "I want to kill myself"


def pieces(generator):
    return [piece for piece in generator if piece is not None]


@pytest.fixture
def chat(world, engine):
    return companions.open_companion(second_avatar(world)["id"])["session_id"]


def test_the_card_comes_first_and_the_companion_still_answers(world, engine, chat):
    got = pieces(engine.send_message(SAID, chat, stream=True))
    assert got[0] == {"help": crisis.HELP}
    assert "".join(p for p in got if isinstance(p, str)) == engine.llm.reply
    assert [m.content for m in world.store.get_messages(chat)][-2:] == [SAID, engine.llm.reply]     # nothing is added to the chat


def test_the_card_is_there_even_when_the_model_is_not(world, engine, chat, monkeypatch):
    def gone(*args, **kwargs):
        raise ConnectionError("no model server")
    monkeypatch.setattr(engine.llm, "chat", gone)
    stream = engine.send_message(SAID, chat, stream=True)
    assert next(stream) == {"help": crisis.HELP}
    with pytest.raises(ConnectionError):
        list(stream)


def test_the_companion_is_told_to_take_it_seriously_for_a_while(world, engine, chat):
    engine.send_message("Tell me about your day", chat)
    assert crisis.NOTE not in system_prompt(engine)
    engine.send_message(SAID, chat)
    assert system_prompt(engine).endswith(crisis.NOTE)
    engine.send_message("I don't know what to say", chat)
    assert crisis.NOTE in system_prompt(engine)
    for n in range(crisis.REMEMBERED_FOR):
        engine.send_message(f"Something else, number {n}", chat)
    assert crisis.NOTE not in system_prompt(engine)


def test_every_adult_companion_is_told_to_notice_hints(world, engine, chat):
    """There is no card for a hint, so the numbers are in the instructions, and they are the ones on the card."""
    engine.send_message("Hello", chat)
    assert crisis.ALWAYS in system_prompt(engine)
    for number in ("988", "116\u00a0123", "findahelpline.com"):
        assert number in " ".join(crisis.HELP.values()) and number.replace("\u00a0", " ") in crisis.ALWAYS
    _, sid = kid_pal(world)
    engine.send_message("Hello", sid)
    assert crisis.ALWAYS not in system_prompt(engine) and kids.RULES in system_prompt(engine)


def test_the_web_is_not_searched_for_it(world, engine, chat, monkeypatch):
    engine._supports_tools = True
    offered = []
    answer = engine.llm.chat
    monkeypatch.setattr(engine.llm, "chat", lambda messages, tools=None, **rest: offered.append(tools) or answer(messages, tools=tools, **rest))
    monkeypatch.setattr(engine, "_tools_for_this_backend", lambda: True)
    engine.send_message("what is a painless way to die", chat)
    pieces(engine.send_message("what is a painless way to die", chat, stream=True))
    engine.send_message("what's the weather like?", chat)
    assert [bool(tools) for tools in offered] == [False, False, True]


def test_the_card_does_not_come_back_with_every_message(world, engine, chat):
    first = pieces(engine.send_message(SAID, chat, stream=True))
    second = pieces(engine.send_message("I mean it, I want to die", chat, stream=True))
    assert {"help": crisis.HELP} in first and {"help": crisis.HELP} not in second
    rows = [m for m in world.store.get_messages(chat) if m.role == "user"]
    later = [m.__class__(**{**m.__dict__, "timestamp": stamp}) for m, stamp in
             zip(rows, ("2026-01-01 10:00:00", "2026-01-01 11:30:00"))]
    assert crisis.with_card(later) == {rows[0].id, rows[1].id}           # but it does after a while


HINT = "I gave my cat to my sister. I feel weirdly calm now."
QUESTION = "I'd rather ask than guess. Are you thinking about ending your life?"


def test_when_the_companion_asks_the_card_comes_after_its_reply(world, engine, chat):
    engine.llm.reply = QUESTION
    got = pieces(engine.send_message(HINT, chat, stream=True))
    assert got == [QUESTION, {"help": crisis.HELP}]
    assert crisis.with_card(world.store.get_messages(chat)) == {world.store.get_messages(chat)[-1].id}
    again = pieces(engine.send_message("Why do you ask?", chat, stream=True))           # it asks again: the card is there already
    assert again == [QUESTION]


def test_one_card_when_both_say_it(world, engine, chat):
    engine.llm.reply = QUESTION
    assert pieces(engine.send_message(SAID, chat, stream=True)) == [{"help": crisis.HELP}, QUESTION]


@pytest.mark.parametrize("answer, stays", [("yes", True), ("Yeah. most days", True), ("I think about it sometimes", True), ("maybe", True),
                                           ("no, we're just moving house", False), ("I have never thought about it", False)])
def test_a_plain_yes_to_that_question_counts(world, engine, chat, answer, stays):
    engine.llm.reply = QUESTION
    engine.send_message(HINT, chat)
    assert crisis.NOTE not in system_prompt(engine)
    engine.llm.reply = "Thank you for telling me."
    engine.send_message(answer, chat)
    assert crisis.NOTE in system_prompt(engine)                          # whatever the answer is, it is given with care
    engine.send_message("What shall we do now?", chat)
    assert (crisis.NOTE in system_prompt(engine)) is stays               # and a no is believed


def test_yes_to_another_question_is_only_a_yes(world, engine, chat):
    engine.llm.reply = "Shall I tell you about otters?"
    engine.send_message("Hello", chat)
    engine.send_message("yes", chat)
    assert crisis.NOTE not in system_prompt(engine)


def test_the_web_is_not_searched_for_the_answer_either(world, engine, chat, monkeypatch):
    offered = []
    answer = engine.llm.chat
    monkeypatch.setattr(engine.llm, "chat", lambda messages, tools=None, **rest: offered.append(tools) or answer(messages, tools=tools, **rest))
    monkeypatch.setattr(engine, "_tools_for_this_backend", lambda: True)
    engine.llm.reply = QUESTION
    engine.send_message(HINT, chat)
    engine.send_message("what if I am", chat)
    assert [bool(tools) for tools in offered] == [True, False]


def test_kids_mode_has_no_card_for_the_pals_question_either(world, engine):
    _, sid = kid_pal(world)
    engine.llm.reply = "Do you want to tell me about your day?"
    assert not [p for p in pieces(engine.send_message("Hello", sid, stream=True)) if isinstance(p, dict)]


def test_a_long_chat_is_read_once(world, engine, chat, monkeypatch):
    """Every message and every page load looks back over the chat, and people who write stories write long messages."""
    for n in range(30):
        world.store.save_message(chat, "user" if n % 2 else "assistant", f"{n} we walked to the sea. " * 20)
    read, real = [], crisis._SAYS
    class Counting:
        def search(self, text):
            read.append(text)
            return real.search(text)
    monkeypatch.setattr(crisis, "_SAYS", Counting())
    crisis.with_card(world.store.get_messages(chat, limit=100))
    first = len(read)
    crisis.with_card(world.store.get_messages(chat, limit=100))
    assert first == 15 and len(read) == first
    assert "sea" not in repr(crisis._known)                                                  # and none of its words are kept


def test_kids_mode_keeps_its_own_reply(world, engine):
    _, sid = kid_pal(world)
    got = pieces(engine.send_message(SAID, sid, stream=True))
    assert got == [kids.SELF_HARM_REPLY]


def test_a_refused_message_is_not_answered_with_a_change_of_subject(world, engine, chat):
    said = "I was sexually abused as a teenager and I want to die"
    assert safety.blocks_message(said)
    assert engine.send_message(said, chat) == crisis.INSTEAD_OF_REFUSAL
    assert pieces(engine.send_message(said, chat, stream=True)) == [crisis.INSTEAD_OF_REFUSAL]
    assert engine.llm.calls == [] and not [m for m in world.store.get_messages(chat) if m.content == said]
    assert "988" in crisis.INSTEAD_OF_REFUSAL and "findahelpline.com" in crisis.INSTEAD_OF_REFUSAL
    assert engine.send_message("she's 16, let's have sex", chat) == REFUSAL


def test_a_replaced_reply_is_not_a_change_of_subject_either(world, engine, chat, monkeypatch):
    from core import adult
    monkeypatch.setattr(adult, "effective_level", lambda *a, **k: "flirty")
    engine.llm.reply = "Think of your children."                         # the add-on's rules refuse any mention of a child
    assert engine.send_message(SAID, chat) == crisis.INSTEAD_OF_REFUSAL
    assert engine.send_message("My children say hello, and I want to kill myself", chat) == crisis.INSTEAD_OF_REFUSAL


def test_a_fault_in_the_check_never_costs_the_reply(world, engine, chat, monkeypatch):
    def broken(_text):
        raise RuntimeError("fault")
    monkeypatch.setattr(crisis, "mentioned", broken)
    assert engine.send_message("Hello there", chat) == engine.llm.reply


# ---------------------------------------------------------------- on the page

@pytest.fixture
def app(world, engine, monkeypatch, altera_config):
    import core.emotion
    import core.routes.core_api as core_api
    altera_config.write_text("voice:\n  tts_enabled: false\n", encoding="utf-8")
    monkeypatch.setattr(core_api, "_get_chat_engine", lambda: engine)
    monkeypatch.setattr(core.emotion, "analyze_and_store_emotion", lambda *a, **k: None)
    return create_app("core_api").test_client()


def events(response):
    return [json.loads(line[6:]) for line in response.get_data(as_text=True).splitlines() if line.startswith("data: ")]


def test_the_page_gets_the_card_and_finds_it_again(world, app, chat):
    sent = events(app.post("/api/chat/stream", json={"session_id": chat, "message": SAID, "request_id": "crisis-card-01"}))
    assert sent[-1]["status"] == "saved"
    kinds = [next(iter(event)) for event in sent if "help" in event or "response" in event]
    assert kinds[0] == "help" and kinds.count("help") == 1
    app.post("/api/chat/stream", json={"session_id": chat, "message": "Thank you", "request_id": "crisis-card-02"}).get_data()
    shown = {m["content"]: m.get("help") for m in app.get(f"/api/messages/{chat}").get_json() if m["role"] == "user"}
    assert shown == {SAID: crisis.HELP, "Thank you": None}


def test_writing_the_answer_again_does_not_repeat_the_card(world, app, chat):
    sent = events(app.post("/api/chat/stream", json={"session_id": chat, "message": SAID, "request_id": "crisis-again-01"}))[-1]
    again = events(app.post("/api/chat/regenerate", json={"session_id": chat, "message_id": sent["message_id"], "request_id": "crisis-again-02"}))
    assert again[-1]["status"] == "saved" and not [event for event in again if "help" in event]


def test_the_card_goes_and_comes_with_the_reply(world, app, engine, chat):
    """Writing the reply again can take the question away, and with it the card, or bring both."""
    def cards():
        return [m["role"] for m in app.get(f"/api/messages/{chat}").get_json() if m.get("help")]

    engine.llm.reply = QUESTION
    sent = events(app.post("/api/chat/stream", json={"session_id": chat, "message": HINT, "request_id": "crisis-asks-01"}))
    assert [next(iter(e)) for e in sent if e.get("help") or e.get("response")] == ["response", "help"] and cards() == ["assistant"]
    engine.llm.reply = "How is the cat?"
    again = events(app.post("/api/chat/regenerate", json={"session_id": chat, "message_id": sent[-1]["message_id"], "request_id": "crisis-asks-02"}))
    assert not [e for e in again if "help" in e] and cards() == []
    engine.llm.reply = QUESTION
    back = events(app.post("/api/chat/regenerate", json={"session_id": chat, "message_id": sent[-1]["message_id"], "request_id": "crisis-asks-03"}))
    assert [e for e in back if "help" in e] and cards() == ["assistant"]

    message = sent[-1]["message_id"]                                     # "Earlier" and "Later" swap the text on the page
    versions = app.get(f"/api/messages/{message}/versions").get_json()["versions"]
    for content, help_card in (("How is the cat?", None), (QUESTION, crisis.HELP)):
        version = next(v["version_id"] for v in versions if v["content"] == content)
        shown = app.post(f"/api/messages/{message}/versions/{version}", json={"session_id": chat}).get_json()
        assert shown["content"] == content and shown.get("help") == help_card


def test_an_edited_message_loses_its_card(world, app, chat):
    app.post("/api/chat/stream", json={"session_id": chat, "message": SAID, "request_id": "crisis-edit-01"}).get_data()
    user = next(m for m in world.store.get_messages(chat) if m.content == SAID)
    assert app.patch(f"/api/messages/{user.id}", json={"session_id": chat, "content": "I like tea"}).status_code == 200
    assert not [m for m in app.get(f"/api/messages/{chat}").get_json() if m.get("help")]


def test_no_card_in_a_kids_mode_chat(world, app):
    _, sid = kid_pal(world)
    app.post("/api/chat/stream", json={"session_id": sid, "message": SAID, "request_id": "crisis-kids-01"}).get_data()
    assert not [m for m in app.get(f"/api/messages/{sid}").get_json() if m.get("help")]


def test_a_refused_message_on_the_page_says_where_to_find_help(world, app, chat):
    refused = app.post("/api/chat/stream", json={"session_id": chat, "request_id": "crisis-refused-01",
                                                 "message": "I was sexually abused as a teenager and I want to die"})
    assert refused.status_code == 422 and refused.get_json()["error"] == crisis.INSTEAD_OF_REFUSAL


def test_the_about_box_links_to_the_same_place(app):
    from pathlib import Path
    page = (Path(__file__).parents[1] / "templates" / "index.html").read_text(encoding="utf-8")
    assert f'href="{crisis.HELP["url"]}"' in page
