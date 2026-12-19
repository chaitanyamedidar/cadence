"""ElevenLabs engine: what we send it, with the HTTP calls replaced by a fake. No network."""
from __future__ import annotations

import pytest

from app import call, eleven, live, obs, store


@pytest.fixture(autouse=True)
def tmp_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(eleven, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(obs, "LOG_DIR", tmp_path / "logs")
    # Tests must never reach the real service: no key from the environment or from .env.
    monkeypatch.setattr(eleven, "load_dotenv", lambda *a, **k: None)
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)


@pytest.fixture
def fake_api(monkeypatch):
    calls = []

    def fake(method, path, **kw):
        calls.append((method, path, kw))
        return {"agent_id": "agent_1"} if path == "/agents/create" else {"signed_url": "wss://example.test/signed"}

    monkeypatch.setattr(eleven, "_request", fake)
    return calls


def test_start_creates_the_agent_once_and_sends_per_call_instructions(fake_api):
    out = eleven.start("demo", "hi-IN")
    assert out["ws_url"] == "wss://example.test/signed" and out["engine"] == "elevenlabs"
    variables = out["init"]["dynamic_variables"]
    assert variables["greeting"].startswith("नमस्ते Asha") and variables["greeting"] == out["greeting"]
    prompt = variables["instructions"]
    assert "blood_pressure" in prompt and "Do not greet again" in prompt and "Start by saying" not in prompt
    created = fake_api[0][2]["json"]
    assert created["conversation_config"]["agent"]["language"] == "hi"
    assert [t["name"] for t in created["conversation_config"]["agent"]["prompt"]["tools"]] == ["record_item", "note_other", "end_call"]
    assert created["conversation_config"]["agent"]["prompt"]["prompt"] == "{{instructions}}"
    assert created["conversation_config"]["agent"]["first_message"] == "{{greeting}}"
    state = call.get_call(out["call_id"])[0]
    assert state.engine == "elevenlabs" and state.transcript == []   # the greeting arrives from the service

    eleven.start("demo", "hi-IN")                                  # second call reuses the agent
    assert [c[1] for c in fake_api].count("/agents/create") == 1


def test_tool_calls_go_through_the_same_code_as_the_other_engine(fake_api):
    cid = eleven.start("demo", "en-IN")["call_id"]
    r = live.handle_tool(cid, "record_item", {"item_id": "blood_pressure", "status": "yes", "numbers": [160, 100], "quote": "160 over 100"})
    assert r["ok"] and call.get_call(cid)[0].items[2].numbers == [160, 100]


def test_missing_key_is_a_clear_error(monkeypatch):
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    with pytest.raises(eleven.ElevenError) as e:
        eleven.start("demo", "en-IN")
    assert e.value.kind == "no_key"
