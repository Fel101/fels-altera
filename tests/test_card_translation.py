"""Read-only card previews with fictional Japanese and Chinese text."""

import json
import re

import openai
import pytest
from openai import OpenAI as RealOpenAI

from core import card_translation, characters, companions, llm
from core.routes.lock import install_lock_guard
from test_blueprints import create_app
from test_companion_api import engine, tmp_store, world  # noqa: F401
from test_voice_http import recipients  # noqa: F401

JP = {
    "name": "星野 澪",
    "description": "星野 澪は港で地図を描く。<em>海図</em>",
    "personality": "穏やかで、好奇心が強い。",
    "first_mes": "{{char}}が顔を上げる。\n「{{user}}さん、潮の音が聞こえますか？」",
}
ZH = {
    "name": "林舟",
    "description": "林舟在山上的车站修钟。",
    "personality": "安静又细心。",
    "first_mes": "{{char}}拨正时针。\n“{{user}}，下一班车快到了。”",
}
MARKER = re.compile(r"\[\[ALTR_[a-f0-9]+_[a-z_]+\d+\]\]")


@pytest.fixture
def client(world):
    app = create_app("companions", "lock")
    install_lock_guard(app)
    return app.test_client()


def add_card(world, card):
    data = {"spec": "chara_card_v2", "data": {
        **card, "creator_notes": "Private creator note.", "system_prompt": "Private roleplay instruction.",
        "scenario": "Private scenario.", "alternate_greetings": ["Private alternative."],
    }}
    raw = json.dumps(data, ensure_ascii=False, indent=2).encode()
    avatar_id = characters.import_card(world.avatars, "card.json", raw)["id"]
    return avatar_id, raw


@pytest.mark.parametrize("card,language,translated", [
    (JP, "en", {
        "description": "{} draws maps at the harbor. <think>Nautical chart</think>",
        "personality": "Calm and curious.",
        "first_mes": "{} looks up.\n“{}, can you hear the tide?”",
    }),
    (ZH, "ja", {
        "description": "{}は山の駅で時計を修理する。",
        "personality": "物静かで几帳面。",
        "first_mes": "{}は時計の針を合わせる。\n「{}、次の列車がもうすぐ来るよ」",
    }),
])
def test_translate_only_the_reviewed_text_and_preserve_card_and_chat(client, world, engine, monkeypatch,
                                                              card, language, translated):
    avatar_id, raw = add_card(world, card)
    url = f"/api/characters/{avatar_id}/card-translation"
    sid = companions.open_companion(avatar_id)["session_id"]
    path = world.avatars.root / avatar_id / "avatar.json"
    record_bytes = path.read_bytes()
    prompt = engine.build_context(sid).system_prompt
    original_greeting = engine._character_greeting(world.avatars.get(avatar_id))
    calls = []
    model = llm.LLMClient(base_url="https://inference.example/v1/opaque-path", model="configured-model", api_key="private-key")
    monkeypatch.setattr(llm, "get_client", lambda: model)

    def complete(messages, **options):
        calls.append(messages)
        assert options == {"direct": True}
        assert card_translation.LANGUAGES[language] in messages[0]["content"]
        source = json.loads(messages[1]["content"])
        assert set(source) == set(translated)
        assert all(card["name"] not in text and "{{" not in text for text in source.values())
        assert "Private" not in messages[1]["content"]
        reply = {key: template.format(*MARKER.findall(source[key])) for key, template in translated.items()}
        return "<think>Internal reasoning.</think>\n```json\n" + json.dumps(reply) + "\n```"

    monkeypatch.setattr(model, "chat", complete)
    read = client.get(url)
    assert read.status_code == 200 and read.headers["Cache-Control"] == "no-store" and calls == []
    view = read.json
    assert view["original"] == {key: card[key] for key in translated}
    assert view["destination"] == {"model": "configured-model", "origin": "https://inference.example"}
    assert "private-key" not in read.text and "opaque-path" not in read.text
    result = client.post(url, json={"language": language, "review": view["review"]})
    assert result.status_code == 200 and len(calls) == 1
    assert result.json == {"id": avatar_id, "language": language, "translation": {
        "description": translated["description"].format(card["name"]),
        "personality": translated["personality"], "first_mes": translated["first_mes"].format("{{char}}", "{{user}}"),
    }}
    assert (characters.originals_dir(world.avatars) / f"{avatar_id}.json").read_bytes() == raw
    assert path.read_bytes() == record_bytes
    assert engine.build_context(sid).system_prompt == prompt
    assert world.store.get_messages(sid) == []
    assert engine.send_message("", sid, greet=True) == original_greeting
    assert engine.llm.calls == []


def test_different_card_or_destination_requires_a_fresh_review(client, world, monkeypatch):
    model = llm.LLMClient(base_url="https://inference.example/v1", model="fixture")
    monkeypatch.setattr(llm, "get_client", lambda: model)
    monkeypatch.setattr(model, "chat", lambda *args, **kw: pytest.fail("an unreviewed destination got card text"))
    first, _ = add_card(world, JP)
    second, _ = add_card(world, ZH)
    url = f"/api/characters/{first}/card-translation"
    other = f"/api/characters/{second}/card-translation"
    request = {"language": "en", "review": client.get(url).json["review"]}
    assert client.post(other, json=request).status_code == 409
    assert client.post(url, json={**request, "language": []}).status_code == 400
    assert client.post(url, json={**request, "text": "arbitrary"}).status_code == 400
    assert client.post(url, json=request, headers={"Origin": "https://elsewhere.example"}).status_code == 403
    model.base_url += "/new-tenant"
    assert client.post(url, json=request).status_code == 409
    assert client.get(url).json["review"] != request["review"]
    model.model = ""
    assert "destination" not in client.get(url).json
    assert client.get("/api/characters/chr-missing-aaaaaa/card-translation").status_code == 404
    with client.session_transaction() as session:
        session["kids_view"] = True
    assert client.get(url).status_code == client.post(url, json=request).status_code == 403


def test_too_long_card_still_shows_the_full_original(client, world, monkeypatch):
    long = "地図" * (card_translation.MAX_SOURCE_CHARS // 2)
    avatar_id, _ = add_card(world, {**JP, "description": long})
    monkeypatch.setattr(llm, "get_client", lambda: pytest.fail("an oversized card should not look up the model"))
    view = client.get(f"/api/characters/{avatar_id}/card-translation").json
    assert view["original"]["description"] == long
    assert "8,000" in view["reason"] and "review" not in view


def test_model_failure_and_missing_markers_leave_the_original_available(client, world, monkeypatch):
    avatar_id, _ = add_card(world, JP)
    url = f"/api/characters/{avatar_id}/card-translation"
    model = llm.LLMClient(base_url="https://inference.example/v1", model="fixture")
    monkeypatch.setattr(llm, "get_client", lambda: model)
    before = client.get(url).json
    request = {"language": "en", "review": before["review"]}
    monkeypatch.setattr(model, "chat", lambda *args, **kw: json.dumps({
        "description": "A cartographer.", "personality": "Curious.", "first_mes": "Hello!",
    }))
    result = client.post(url, json=request)
    assert result.status_code == 502 and "complete" in result.json["error"]

    def fail(*args, **kw):
        raise RuntimeError("provider returned private payload details")

    monkeypatch.setattr(model, "chat", fail)
    result = client.post(url, json=request)
    assert result.status_code == 502 and "private payload" not in result.text
    assert client.get(url).json == before


def test_model_payload_goes_directly_to_the_shown_host_without_following_redirect(client, world, recipients, monkeypatch):
    avatar_id, _ = add_card(world, JP)
    url = f"/api/characters/{avatar_id}/card-translation"
    sink = recipients()
    destination = recipients(status=307, location=sink.url)
    model = llm.LLMClient(base_url=destination.url + "/v1", model="fixture")
    monkeypatch.setattr(llm, "get_client", lambda: model)
    monkeypatch.setattr(openai, "OpenAI", RealOpenAI)
    for key in ("ALL_PROXY", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "http_proxy", "https_proxy"):
        monkeypatch.setenv(key, sink.url)
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    view = client.get(url).json
    assert view["destination"]["origin"] == destination.url and not destination.received
    result = client.post(url, json={"language": "en", "review": view["review"]})
    assert result.status_code == 502 and not sink.received
    (method, path, data), = destination.received
    assert (method, path) == ("POST", "/v1/chat/completions")
    body = json.loads(data)
    assert body["model"] == "fixture" and "tools" not in body
