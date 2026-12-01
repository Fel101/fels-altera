"""Limits on the model's tool rounds and on the workspace drawer's paths and addresses."""

import json
import types

import pytest

from core import llm as llm_module
from core.llm import LLMClient
from core.turns import CURRENT_TURN
from test_blueprints import create_app
from test_review_regressions import FakeDelta, FakeStreamChunk, FakeToolCallFragment, enabled_tools_config  # noqa: F401


def streaming_client(rounds):
    """A fake model whose every round asks for the calls `rounds(n)` returns."""
    calls = []

    class Completions:
        def create(self, **kwargs):
            calls.append(kwargs)
            return iter([FakeStreamChunk(FakeDelta(tool_calls=rounds(len(calls))))])

    return types.SimpleNamespace(chat=types.SimpleNamespace(completions=Completions())), calls


def test_the_last_round_offers_no_tools_and_an_empty_answer_says_why():
    client, calls = streaming_client(lambda n: [FakeToolCallFragment(0, f"call_{n}", "web_search", "{}")])
    chunks = list(LLMClient(base_url="x", api_key="y", model="m")._chat_stream(
        client, [{"role": "user", "content": "hi"}], tools=[{"type": "function"}], tool_executor=lambda n, a: "{}"))
    assert len(calls) == llm_module.MAX_TOOL_ROUNDS + 1
    assert all("tools" in call for call in calls[:-1]) and "tools" not in calls[-1]
    assert chunks[-1] == llm_module.TOOL_LIMIT_REPLY


def test_a_round_with_too_many_calls_runs_none_of_them():
    many = [FakeToolCallFragment(i, f"call_{i}", "web_search", "{}") for i in range(llm_module.MAX_TOOL_CALLS + 2)]
    client, calls = streaming_client(lambda n: many)
    executed = []
    chunks = list(LLMClient(base_url="x", api_key="y", model="m")._chat_stream(
        client, [{"role": "user", "content": "hi"}], tools=[{"type": "function"}],
        tool_executor=lambda n, a: executed.append(n) or "{}"))
    assert executed == [] and len(calls) == 1
    assert chunks[-1] == llm_module.TOOL_LIMIT_REPLY


@pytest.mark.parametrize("arguments", ["[1, 2]", '"text"', "{not json", "{" + '"q": "' + "x" * llm_module.MAX_TOOL_ARGUMENTS + '"}'])
def test_arguments_that_are_not_a_bounded_object_never_reach_the_tool(arguments):
    executed = []
    output = LLMClient._tool_output(lambda n, a: executed.append(a) or "{}", None, "web_search", arguments)
    assert executed == []
    assert "JSON object" in json.loads(output)["error"]


def test_a_stopped_turn_ends_between_tool_rounds():
    class Turn:
        stopped = False
        metrics = {}
        upstream = None

        def check_cancelled(self):
            if self.stopped:
                raise InterruptedError("Reply stopped")

    turn = Turn()

    def executor(name, arguments):
        turn.stopped = True          # Stop pressed while the tool ran
        return "{}"

    client, calls = streaming_client(lambda n: [FakeToolCallFragment(0, f"call_{n}", "web_search", "{}")])
    token = CURRENT_TURN.set(turn)
    try:
        with pytest.raises(InterruptedError):
            list(LLMClient(base_url="x", api_key="y", model="m")._chat_stream(
                client, [{"role": "user", "content": "hi"}], tools=[{"type": "function"}], tool_executor=executor))
    finally:
        CURRENT_TURN.reset(token)
    assert len(calls) == 1          # no second model round after Stop


@pytest.mark.parametrize("path", ["config.yaml:$DATA", "workspace/notes.txt:hidden", "workspace/CON", "workspace/aux.txt",
                                  "workspace/notes.", "workspace/dir /notes.txt", "workspace/a|b.txt"])
def test_windows_stream_device_and_trailing_dot_names_are_refused(tmp_path, monkeypatch, enabled_tools_config, path):
    import core.routes.agent_tools as agent_tools

    monkeypatch.setattr(agent_tools, "PROJECT_ROOT", tmp_path)
    (tmp_path / "workspace").mkdir()
    (tmp_path / "config.yaml").write_text("api_key: fixture", encoding="utf-8")
    (tmp_path / "workspace" / "notes.txt").write_text("kept", encoding="utf-8")
    client = create_app("agent_tools").test_client()

    assert client.get("/api/tools/file", query_string={"path": path}).status_code == 400
    assert client.post("/api/tools/file", json={"path": path, "content": "changed"}).status_code == 400
    assert (tmp_path / "workspace" / "notes.txt").read_text(encoding="utf-8") == "kept"


def test_a_write_replaces_the_file_whole_and_leaves_no_temporary_file(tmp_path, monkeypatch, enabled_tools_config):
    import core.routes.agent_tools as agent_tools

    monkeypatch.setattr(agent_tools, "PROJECT_ROOT", tmp_path)
    client = create_app("agent_tools").test_client()
    for content in ("first version\nwith two lines\n", "second"):
        response = client.post("/api/tools/file", json={"path": "workspace/draft.txt", "content": content})
        assert response.status_code == 200
        assert client.get("/api/tools/file?path=workspace/draft.txt").get_json()["content"] == content
    assert [p.name for p in (tmp_path / "workspace").iterdir()] == ["draft.txt"]
    assert client.post("/api/tools/file", json={"path": "workspace", "content": "x"}).status_code == 400
    assert client.post("/api/tools/file", json=["workspace/draft.txt"]).status_code == 400


def test_fetch_refuses_addresses_with_credentials_or_spaces(enabled_tools_config):
    client = create_app("agent_tools").test_client()
    for url in ("https://user:pass@example.com/", "https://example.com/a b", "https://example.com/\x7f"):
        response = client.post("/api/tools/fetch", json={"url": url})
        assert response.status_code == 400, url
        assert "credentials" in response.get_json()["error"], url


def test_a_write_keeps_crlf_text_as_one_line_break(tmp_path, monkeypatch, enabled_tools_config):
    import core.routes.agent_tools as agent_tools

    monkeypatch.setattr(agent_tools, "PROJECT_ROOT", tmp_path)
    client = create_app("agent_tools").test_client()
    assert client.post("/api/tools/file", json={"path": "workspace/crlf.txt", "content": "a\r\nb\rc\nd"}).status_code == 200
    assert b"\r\r" not in (tmp_path / "workspace" / "crlf.txt").read_bytes()
    assert client.get("/api/tools/file?path=workspace/crlf.txt").get_json()["content"] == "a\nb\nc\nd"
