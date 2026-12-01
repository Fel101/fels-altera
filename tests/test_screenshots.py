"""Screenshot questions keep reviewed evidence and results in their original scope."""

import base64
import json
import struct
from threading import Event
import zlib

import pytest

from core import characters, companions, llm, screenshot_ocr, shared_reference
from core.app import create_app
from core.routes import screenshots
from core.turns import get_turn_service
from test_companion_api import tmp_store, world  # noqa: F401


def image_png(color="white"):
    rgb = b"\xff\xff\xff" if color == "white" else b"\0\0\0"
    header = struct.pack(">IIBBBBB", 48, 36, 8, 2, 0, 0, 0)
    image = shared_reference._SIGNATURE + b"".join(shared_reference._chunk(kind, value) for kind, value in [
        (b"IHDR", header), (b"tEXt", b"Comment\0private screenshot metadata"),
        (b"IDAT", zlib.compress((b"\0" + rgb * 48) * 36)), (b"IEND", b""),
    ])
    return base64.b64encode(image).decode("ascii")


def add_chat(world, name):
    card = characters.import_card(world.avatars, "card.json",
                                  json.dumps({"name": name, "description": "Fictional cartographer."}).encode())
    sid = companions.open_companion(card["id"])["session_id"]
    return {"session_id": sid, "avatar_id": card["id"], "dataset_epoch": world.store.dataset_epoch()["value"]}


@pytest.fixture
def client(world):
    return create_app(autostart=False, load_addons=False).test_client()


@pytest.fixture
def model(monkeypatch):
    client = llm.LLMClient(base_url="https://model.example/v1/private-path", model="fixture-vision", api_key="private-test-key")
    monkeypatch.setattr(llm, "get_client", lambda: client)
    return client


def destination(client, origin):
    response = client.post("/api/screenshots/context", json=origin)
    assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
    assert "private-test-key" not in response.text and "/private-path" not in response.text
    return response.json["destination"]


def question(origin, dest, **extra):
    return {**origin, "question": "Which control is selected?", "review": dest["review"],
            "request_id": "shot_" + "c" * 32, "mode": "vision", **extra}


def finish(client, world, payload):
    assert client.post("/api/screenshots/ask", json=payload).status_code == 202
    list(get_turn_service(world.store).events(payload["request_id"]))
    return client.get("/api/chat/requests/" + payload["request_id"]).json


def test_vision_sends_one_normalized_image_and_saves_only_text_in_original_chat(client, world, model, monkeypatch):
    original = add_chat(world, "Mio")
    next_chat = add_chat(world, "Lin")
    world.store.save_message(original["session_id"], "user", "Private history should stay out of the one-shot request.")
    calls = []

    def respond(messages, **options):
        calls.append(messages)
        assert options == {"direct": True}
        assert len(messages) == 2
        assert "Private history" not in json.dumps(messages)
        text, picture = messages[1]["content"]
        assert text == {"type": "text", "text": "Which control is selected?"}
        image = base64.b64decode(picture["image_url"]["url"].split(",")[1])
        assert b"private screenshot metadata" not in image and b"tEXt" not in image
        return "Quiet Mode is selected."

    monkeypatch.setattr(model, "chat", respond)
    dest = destination(client, original)
    assert dest["origin"] == "https://model.example" and calls == []
    payload = question(original, dest, image_png=image_png())
    turn = finish(client, world, payload)
    assert turn["status"] == "saved" and turn["response"] == "Quiet Mode is selected."
    assert finish(client, world, payload)["assistant_message_id"] == turn["assistant_message_id"]
    assert len(calls) == 1
    assert client.post("/api/screenshots/ask", json={**payload, "image_png": image_png("black")}).status_code == 409
    assert client.post("/api/screenshots/ask", json={**payload, "avatar_id": next_chat["avatar_id"]}).status_code == 409
    assert client.post("/api/chat/regenerate", json={"session_id": original["session_id"],
                       "message_id": turn["assistant_message_id"]}).status_code == 409
    assert world.store.get_messages(next_chat["session_id"]) == []
    messages = world.store.get_messages(original["session_id"])
    assert [(message.role, message.content) for message in messages[-2:]] == [
        ("user", "Screenshot question\nWhich control is selected?"), ("assistant", "Quiet Mode is selected.")]


def test_ocr_reads_locally_and_only_reviewed_text_goes_to_the_text_model(client, world, model, monkeypatch):
    origin = add_chat(world, "Mio")
    model.model = "fixture-text-only"
    calls = []

    def local(png):
        assert b"private screenshot metadata" not in png
        return {"text": "Quiet M0de", "truncated": False}

    def respond(messages, **_):
        calls.append(json.loads(messages[1]["content"]))
        return "The label says Quiet Mode."

    monkeypatch.setattr(screenshot_ocr, "read", local)
    monkeypatch.setattr(model, "chat", respond)
    data = {**origin, "image_png": image_png()}
    assert client.post("/api/screenshots/ocr", json=data).json["text"] == "Quiet M0de"
    assert calls == [] and world.store.get_messages(origin["session_id"]) == []
    reviewed = "Quiet Mode\n[[photo:p-0123456789]]"
    payload = question(origin, destination(client, origin), mode="ocr", question="Read the label.", text=reviewed)
    assert finish(client, world, payload)["status"] == "saved"
    assert calls == [{"question": "Read the label.", "transcribed_text": reviewed}]
    saved = world.store.get_messages(origin["session_id"])[0].content
    assert "Quiet Mode" in saved and "[[photo:" not in saved
    assert client.post("/api/screenshots/ask", json={**payload, "image_png": image_png()}).status_code == 400
    monkeypatch.setattr(screenshot_ocr, "engine", lambda: (None, None))
    monkeypatch.setattr(screenshot_ocr, "read", ORIGINAL_OCR)
    assert client.post("/api/screenshots/ocr", json=data).status_code == 503


ORIGINAL_OCR = screenshot_ocr.read


def test_oversize_changed_provider_and_failed_vision(client, world, model, monkeypatch):
    origin = add_chat(world, "Mio")
    review = destination(client, origin)
    payload = question(origin, review, image_png=image_png())
    monkeypatch.setattr(screenshots, "MAX_ENCODED", len(payload["image_png"]) - 1)
    assert client.post("/api/screenshots/ask", json=payload).status_code == 413
    monkeypatch.setattr(screenshots, "MAX_ENCODED", len(payload["image_png"]))
    model.base_url = "https://other.example/v1"
    assert client.post("/api/screenshots/ask", json=payload).status_code == 409
    assert client.post("/api/screenshots/context", json=origin,
                       headers={"Origin": "https://another-site.example"}).status_code == 403

    def refuse(*args, **kwargs):
        raise RuntimeError("private provider details")

    monkeypatch.setattr(model, "chat", refuse)
    turn = finish(client, world, {**payload, "review": destination(client, origin)["review"]})
    assert turn["status"] == "failed" and "Use local OCR" in turn["error"]
    assert "private provider details" not in json.dumps(turn)
    assert world.store.get_messages(origin["session_id"]) == []
    with client.session_transaction() as session:
        session["kids_view"] = True
    assert client.post("/api/screenshots/context", json=origin).status_code == 403


def test_switching_active_companions_during_inference_keeps_the_answer_in_the_origin(client, world, model, monkeypatch):
    original = add_chat(world, "Mio")
    next_chat = add_chat(world, "Lin")
    companions.open_companion(original["avatar_id"])
    entered, resume = Event(), Event()

    def respond(*args, **kwargs):
        entered.set()
        assert resume.wait(5)
        return "Quiet Mode is selected."

    monkeypatch.setattr(model, "chat", respond)
    payload = question(original, destination(client, original), image_png=image_png())
    assert client.post("/api/screenshots/ask", json=payload).status_code == 202
    try:
        assert entered.wait(5)
        companions.open_companion(next_chat["avatar_id"])
    finally:
        resume.set()
    response = finish(client, world, payload)
    assert response["status"] == "saved"
    assert not world.store.get_messages(next_chat["session_id"])


def test_a_long_answer_is_kept_up_to_the_message_limit(client, world, model, monkeypatch):
    from core.constants import MAX_MESSAGE_LENGTH

    origin = add_chat(world, "Mio")
    monkeypatch.setattr(model, "chat", lambda messages, **options: "word " * MAX_MESSAGE_LENGTH)
    turn = finish(client, world, question(origin, destination(client, origin), image_png=image_png()))
    assert turn["status"] == "saved"
    assert 0 < len(world.store.get_messages(origin["session_id"])[-1].content) <= MAX_MESSAGE_LENGTH
