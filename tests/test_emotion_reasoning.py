"""Mood analysis with a reasoning model: room to think, its JSON read past the thinking, and run after the reply is done."""
import threading

import pytest

from core import emotion
from core.constants import LLM_MAX_TOKENS_DEFAULT
from core.llm import ANSWER_ROOM
from test_companion_api import active_avatar, engine, tmp_store, world  # noqa: F401


class Model:
    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def chat(self, messages, stream=False):
        self.calls.append(messages)
        return self.answer


@pytest.mark.parametrize("answer", [
    '{"primary_emotion": "anxious", "intensity": 0.6, "valence": -0.2}',
    '<think>They want reassurance. {"not": "this"}?</think>\n{"primary_emotion": "anxious", "intensity": 0.6, "valence": -0.2}',
    '```json\n{"primary_emotion": "anxious", "intensity": 0.6, "valence": -0.2}\n```',
    'Here you go: {"primary_emotion": "anxious", "intensity": 0.6, "valence": -0.2} Hope that helps.',
])
def test_the_json_is_read_past_thinking_fences_and_chatter(answer):
    found = emotion.detect_emotion("do you love me?", llm_client=Model(answer))
    assert found["primary_emotion"] == "anxious" and found["intensity"] == 0.6 and found["valence"] == -0.2


@pytest.mark.parametrize("answer", ["", "<think>still thinking when the tokens ran out", "[1, 2]"])
def test_no_usable_answer_falls_back_to_the_keywords(answer):
    text = "I am so happy today"
    assert emotion.detect_emotion(text, llm_client=Model(answer)) == emotion._default_emotion(text)


def test_the_model_gets_room_to_think_before_it_answers(monkeypatch):
    made = []

    class Client:
        def __init__(self, **kwargs):
            made.append(kwargs)

        def chat(self, messages, stream=False):
            return '{"primary_emotion": "calm"}'
    import core.llm
    monkeypatch.setattr(core.llm, "LLMClient", Client)
    monkeypatch.setattr(emotion.emotional_store, "add_emotional_context", lambda *a, **k: None)
    assert emotion.analyze_and_store_emotion("fine", session_id=1)["primary_emotion"] == "calm"
    assert made[0]["max_tokens"] == LLM_MAX_TOKENS_DEFAULT + ANSWER_ROOM


def test_after_a_reply_the_mood_is_analysed_in_the_background(monkeypatch):
    monkeypatch.setattr(emotion, "RUN_INLINE", False)
    started, release, seen = threading.Event(), threading.Event(), []

    def slow(text, session_id=None, role="user", message=None):
        started.set()
        release.wait(5)
        seen.append((text, session_id, role))
    monkeypatch.setattr(emotion, "analyze_and_store_emotion", slow)
    emotion.analyze_later("hello", session_id=7)               # returns while the analysis is still running
    assert started.wait(5) and seen == []
    release.set()
    for _ in range(100):
        if seen:
            break
        threading.Event().wait(0.05)
    assert seen == [("hello", 7, "user")]


def test_a_failing_analysis_in_the_background_is_only_logged(monkeypatch, caplog):
    def broken(*a, **k):
        raise RuntimeError("synthetic")
    monkeypatch.setattr(emotion, "analyze_and_store_emotion", broken)
    emotion.analyze_later("hello", session_id=7)                # inline in tests: nothing is raised
    assert "Emotion analysis error after the reply" in caplog.text


# ---------------------------------------------------------------- where the mood goes

SAD = '{"primary_emotion": "sad", "intensity": 0.8, "valence": -0.7}'


@pytest.fixture
def sad_model(monkeypatch):
    import core.llm
    monkeypatch.setattr(core.llm, "LLMClient", lambda **kwargs: Model(SAD))


def mood_of(world, message_id):
    return emotion.mood_label(world.store.get_message(message_id).mood)


def test_the_mood_of_the_last_message_reaches_the_companions_prompt(world, engine, sad_model):
    sid = world.store.ensure_avatar_session(active_avatar(world)["id"], "Mara")
    world.store.save_message(sid, "user", "I had an awful day")
    emotion.analyze_later("I had an awful day", session_id=sid)
    assert "recent mood has been: sad" in engine.build_context(sid).system_prompt


def test_a_mood_saved_by_an_earlier_version_still_counts(world, engine):
    sid = world.store.ensure_avatar_session(active_avatar(world)["id"], "Mara")
    world.store.save_message(sid, "user", "I had an awful day", mood={"emotion": "sad", "intensity": 0.8})
    assert "recent mood has been: sad" in engine.build_context(sid).system_prompt


def test_a_mood_from_days_ago_is_not_their_mood_now(world, engine):
    sid = world.store.ensure_avatar_session(active_avatar(world)["id"], "Mara")
    mid = world.store.save_message(sid, "user", "I had an awful day", mood={"primary_emotion": "sad"})
    conn = world.store._connect()
    with conn:
        conn.execute("UPDATE messages SET timestamp=datetime('now', '-3 days') WHERE id=?", (mid,))
    conn.close()
    assert "recent mood" not in engine.build_context(sid).system_prompt


def test_a_slow_analysis_marks_the_message_it_read_not_the_newest(world, monkeypatch):
    import core.llm
    from core.state_gate import STATE
    started, release = threading.Event(), threading.Event()

    class Slow(Model):
        def chat(self, messages, stream=False):
            started.set()
            assert release.wait(5)
            return self.answer
    monkeypatch.setattr(core.llm, "LLMClient", lambda **kwargs: Slow(SAD))
    monkeypatch.setattr(emotion, "RUN_INLINE", False)
    sid = world.store.create_session("t")
    first = world.store.save_message(sid, "user", "I had an awful day")
    emotion.analyze_later("I had an awful day", session_id=sid)
    assert started.wait(5)
    second = world.store.save_message(sid, "user", "What should I cook?")
    release.set()
    assert STATE.join_jobs(timeout=5)
    assert mood_of(world, first) == "sad" and mood_of(world, second) == ""


def test_a_message_edited_during_the_analysis_does_not_get_the_old_texts_mood(world):
    sid = world.store.create_session("t")
    mid = world.store.save_message(sid, "user", "I had a lovely day")
    assert not world.store.update_message_mood(mid, "I had an awful day", {"primary_emotion": "sad"})
    assert mood_of(world, mid) == ""


def test_the_timeline_shows_the_moods_saved_with_the_messages(world):
    sid = world.store.create_session("t")
    for text, mood in (("rough start", "sad"), ("still rough", "anxious"), ("better now", "happy"), ("great evening", "excited")):
        world.store.save_message(sid, "user", text, mood={"primary_emotion": mood, "intensity": 0.6})
    world.store.save_message(sid, "user", "not analysed")
    history = emotion.emotional_store.get_emotional_history(limit=3)
    assert [(item["emotion"], item["message_preview"]) for item in history] == [
        ("excited", "great evening"), ("happy", "better now"), ("anxious", "still rough")]
    assert history[0]["timestamp"].endswith("+00:00")                      # the page shows it in the reader's own time
    trend = emotion.emotional_store.get_mood_trend()
    assert trend["trend"] == "improving" and trend["count"] == 4 and trend["breakdown"]["sad"] == 1


def test_search_filters_by_mood_and_names_it(world):
    sid = world.store.create_session("t")
    world.store.ensure_fts_table()
    world.store.save_message(sid, "user", "dinner was sad", mood={"primary_emotion": "sad", "intensity": 0.8})
    world.store.save_message(sid, "user", "dinner was fun", mood={"emotion": "happy"})      # an earlier version's
    world.store.save_message(sid, "user", "dinner was food")
    assert {row["content"]: row["mood"] for row in world.store.fts_search("dinner")} == {
        "dinner was sad": "sad", "dinner was fun": "happy", "dinner was food": None}
    assert [row["content"] for row in world.store.fts_search("dinner", mood="sad")] == ["dinner was sad"]
    assert [row["content"] for row in world.store.search_by_mood("happy")] == ["dinner was fun"]
    assert world.store.get_search_stats()["mood_distribution"] == {"sad": 1, "happy": 1}
