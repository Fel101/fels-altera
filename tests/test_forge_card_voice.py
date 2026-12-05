"""The voice NPC Forge gives a character reaches Altera as an offer, reviewed like a card's (the RTX 5070 laptop, 2026-12-04:
Lucia came over from NPC Forge without her voice, and her voice had to be set by hand)."""
import json
from hashlib import sha256

import pytest

from core import card_voice, characters, fels_suite, forge, voicelab
from core.avatars import _write_json
from test_blueprints import create_app
from test_characters import V2, png, text_chunk
from test_companion_api import tmp_store, world  # noqa: F401
from test_suite_cards import ID, LAB, NPC, card

CAST = {"file": True, "name": "Bram", "model": "turbo", "cloned_from_person": False}
PRESET = {"name": "af_bella", "model": "kokoro", "preset": "af_bella", "cloned_from_person": False}
CHARX = f"/api/npcs/{NPC}/card.charx"


def forge_png(voice):
    """NPC Forge's PNG card: it names the voice and never carries a file (character_card.build)."""
    voice = voice and {"name": voice["name"], "model": voice["model"], "preset": voice.get("preset"), "file": None,
                       "cloned_from_person": voice.get("cloned_from_person") is True}
    data = {**V2["data"], "extensions": {"fels": {"contract": 1, "voice": voice, "ai_generated": True}}}
    return png(text_chunk("ccv3", {"spec": "chara_card_v3", "spec_version": "3.0", "data": data}))


@pytest.fixture
def forge_voice(world, monkeypatch):
    """A running NPC Forge whose character has state["voice"] (the card builder's form); asked lists (path, timeout)."""
    state, asked = {"voice": CAST}, []

    def request(self, url, method, path, body=None, timeout=None, *, binary_limit=None):
        asked.append((path, timeout))
        if path.startswith("/api/health"):
            return {"fels": fels_suite.health_block("npc-forge", "1.1.0", 48)}
        if path == CHARX + "?voice=0":
            return card()
        if path == f"/api/npcs/{NPC}/card.png":
            if state.get("png_error"):
                raise state["png_error"]
            return forge_png(state["voice"])
        if path == CHARX:
            if state.get("charx_error"):
                raise state["charx_error"]
            return card(voice=state["voice"])
        pytest.fail(path)

    monkeypatch.setattr(forge.ForgeClient, "_request_at", request)
    world.avatars.forge_client = lambda: forge.ForgeClient()
    return state, asked


@pytest.fixture
def lab(monkeypatch):
    """A Voice Lab whose Cast holds Bram, the voice the Forge card's file was exported from."""
    calls = []

    def read(url, endpoint, *, data=None, **_):
        calls.append(endpoint)
        if endpoint == "/api/health":
            result = {"app": "Fel's Voice Lab", "lab_id": "test-library"}
        elif endpoint == "/api/portable/preview":
            result = {"archive": {"title": "Bram", "kind": "persona", "archive_sha256": sha256(data).hexdigest(),
                      "voices": [{"id": ID, "engine_id": "turbo", "model_installed": True,
                                  "sample": {"source_type": "designed"}}]}}
        elif endpoint == "/api/voices":
            result = {"voices": [{"name": "Bram", "kind": "cast", "model": "turbo", "identity_id": ID, "ready": True}]}
        else:
            pytest.fail(endpoint)
        return json.dumps(result).encode()

    monkeypatch.setenv("VOICE_LAB_URL", LAB)
    monkeypatch.setattr(voicelab.voice_http, "read", read)
    return calls


def test_a_forge_cast_voice_is_offered_then_reviewed_like_a_cards_and_kept_on_refresh(world, forge_voice, lab):
    state, asked = forge_voice
    client = create_app("companions", "companion").test_client()
    made = client.post("/api/avatars/import", json={"npc_id": NPC})
    assert made.status_code == 200 and made.json["card_voice"] == {"name": "Bram"}
    assert world.avatars.get(NPC)["card_voice"] == {"name": "Bram", "model": "turbo", "preset": "", "archive": True,
                                                     "cloned": False, "forge": True}
    assert all(path != CHARX for path, _ in asked)                      # importing never makes Voice Lab speak
    assert client.get(f"/api/companions/{NPC}").json["card_voice"]["name"] == "Bram"

    url = f"/api/characters/{NPC}/card-voice"
    review = client.post(url, json={"action": "preview"}).json
    assert review["in_lab"] is True and review["cloned"] is False
    assert [timeout for path, timeout in asked if path == CHARX] == [card_voice.FORGE_VOICE_TIMEOUT]
    assert client.post(url, json={"action": "use", "review": review["review"]}).status_code == 409   # still asks
    used = client.post(url, json={"action": "use", "review": review["review"], "permission": True})
    assert used.json["name"] == "Bram" and world.avatars.get(NPC)["voice"] == "Bram"
    assert sum(path == CHARX for path, _ in asked) == 1                  # asked for once, then kept for the yes
    assert "/api/portable/import" not in lab and not any(call.startswith("/api/identities/") for call in lab)

    kept = characters.forge_voice_path(world.avatars, NPC)
    assert client.post("/api/avatars/import", json={"npc_id": NPC}).status_code == 200    # a refresh from NPC Forge
    again = world.avatars.get(NPC)
    assert again["voice"] == "Bram" and again["card_voice"]["name"] == "Bram" and kept.is_file()
    state["voice"] = {**CAST, "name": "Wren"}
    assert client.post("/api/avatars/import", json={"npc_id": NPC}).status_code == 200
    again = world.avatars.get(NPC)
    assert again["voice"] == "Bram" and again["card_voice"]["name"] == "Wren" and not kept.exists()
    assert client.post(f"/api/companions/{NPC}/open").json["id"] == NPC


@pytest.mark.parametrize("given, offer", [
    (PRESET, {"name": "af_bella", "model": "kokoro", "preset": "af_bella", "archive": False, "cloned": False}),
    # No voice in NPC Forge, or one made from a person's recording: NPC Forge leaves that out of every card it is
    # asked for, and sends it only from its own card dialog, with permission, to Altera's inbox.
    (None, {}),
])
def test_a_forge_preset_is_offered_and_a_character_without_a_voice_offers_none(world, forge_voice, given, offer):
    state, asked = forge_voice
    state["voice"] = given
    client = create_app("companions", "companion").test_client()
    made = client.post("/api/avatars/import", json={"npc_id": NPC})
    assert made.status_code == 200 and made.json.get("card_voice") == ({"name": offer["name"]} if offer else None)
    assert world.avatars.get(NPC)["card_voice"] == offer
    status = client.post(f"/api/characters/{NPC}/card-voice", json={"action": "preview"}).status_code
    assert status != 404 if offer else status == 404
    assert all(path != CHARX for path, _ in asked)


def test_when_forge_cannot_say_the_import_goes_on_and_an_earlier_offer_stays(world, forge_voice):
    state, _ = forge_voice
    client = create_app("companions", "companion").test_client()
    state["png_error"] = forge.ForgeHTTPError(500)
    assert client.post("/api/avatars/import", json={"npc_id": NPC}).status_code == 200
    assert world.avatars.get(NPC)["card_voice"] == {}
    state.pop("png_error")
    assert client.post("/api/avatars/import", json={"npc_id": NPC}).status_code == 200
    _write_json(world.avatars.root / NPC / "avatar.json", {**world.avatars.get(NPC), "voice": "Chosen before"})
    state["png_error"] = forge.ForgeHTTPError(500)
    assert client.post("/api/avatars/import", json={"npc_id": NPC}).status_code == 200
    record = world.avatars.get(NPC)
    assert record["card_voice"]["name"] == "Bram" and record["voice"] == "Chosen before"


def test_a_review_says_what_to_do_when_forge_cannot_send_the_voice_or_it_changed(world, forge_voice, lab):
    state, _ = forge_voice
    client = create_app("companions", "companion").test_client()
    assert client.post("/api/avatars/import", json={"npc_id": NPC}).status_code == 200
    url = f"/api/characters/{NPC}/card-voice"
    state["charx_error"] = forge.ForgeHTTPError(502)                        # NPC Forge could not reach Voice Lab
    answer = client.post(url, json={"action": "preview"})
    assert answer.status_code == 409 and "Start Voice Lab with the library the voice was made in" in answer.json["error"]
    assert not characters.forge_voice_path(world.avatars, NPC).exists()
    state.pop("charx_error")
    state["voice"] = {**CAST, "name": "Wren"}                               # changed in NPC Forge since the import
    answer = client.post(url, json={"action": "preview"})
    assert answer.status_code == 409 and "now gives this character Wren" in answer.json["error"]
    assert world.avatars.get(NPC)["card_voice"]["name"] == "Wren"
    assert not characters.forge_voice_path(world.avatars, NPC).exists()
