"""Call-loop checks with a fake model, so they run offline and cost nothing."""
from __future__ import annotations

import json

import pytest

from app import call, config, llm, obs, store
from app.schemas import ItemUpdate, TurnResult

META = {"model": "fake", "latency_ms": 1, "in_tokens": 1, "out_tokens": 1, "cost_usd": 0.0}


@pytest.fixture(autouse=True)
def tmp_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(obs, "LOG_DIR", tmp_path / "logs")
    return tmp_path


def result(updates=(), reply="ok", emergency=False, done=False, other=()):
    return TurnResult(
        reply=reply, emergency=emergency, patient_done=done, other_mentions=list(other),
        updates=[ItemUpdate(item_id=i, status=s, numbers=list(n), quote=q) for i, s, n, q in updates],
    )


def scripted(*results):
    it = iter(results)
    return lambda system, messages: (next(it), META)


def item(resp, item_id):
    return next(i for i in resp["items"] if i["id"] == item_id)


def test_start_greets_and_saves_partial_record():
    state = call.start_call("demo", "hi-IN")
    assert state.transcript[0].text.startswith("नमस्ते")
    assert len(store.load_records("demo")) == 1
    assert all(i.status == "not_asked" for i in state.items)


def test_full_call_covers_every_item_and_completes():
    s = call.start_call("demo")
    fn = scripted(
        result([("breathlessness", "yes", [], "breathless on the stairs")]),
        result([("ankle_swelling", "no", [], "no swelling")]),
        result([("blood_pressure", "yes", [140, 90], "one forty over ninety")]),
        result([("medicines", "yes", [], "took them")], reply="Thank you, goodbye."),
    )
    r = None
    for text in ["a", "b", "c", "d"]:
        r = call.handle_turn(s.call_id, text, 0.9, fn)
    assert r["done"] and r["ended_reason"] == "all_covered"
    assert item(r, "blood_pressure")["numbers"] == [140, 90]
    saved = store.load_records("demo")[0]
    assert saved.complete and saved.turns == 4 and len(saved.transcript) == 9


def test_all_covered_wins_over_model_saying_patient_done():
    s = call.start_call("demo")
    everything = [("breathlessness", "no", [], "x"), ("ankle_swelling", "no", [], "x"),
                  ("blood_pressure", "no", [], "x"), ("medicines", "yes", [], "x")]
    r = call.handle_turn(s.call_id, "a", 0.9, scripted(result(everything, reply="bye", done=True)))
    assert r["ended_reason"] == "all_covered" and r["reply"] == "bye"
    assert store.load_records("demo")[0].complete


def test_vague_answer_is_probed_once_then_left_unclear():
    s = call.start_call("demo")
    everything_else = [("ankle_swelling", "no", [], "x"), ("blood_pressure", "no", [], "x"), ("medicines", "yes", [], "x")]
    fn = scripted(
        result(everything_else + [("breathlessness", "unclear", [], "theek hai")]),
        result([("breathlessness", "unclear", [], "bas aise hi")]),
    )
    r1 = call.handle_turn(s.call_id, "theek hai", 0.8, fn)
    assert not r1["done"]                                  # one probe is still owed
    r2 = call.handle_turn(s.call_id, "bas aise hi", 0.8, fn)
    assert r2["done"] and item(r2, "breathlessness")["status"] == "unclear"


def test_later_answer_replaces_earlier_one():
    s = call.start_call("demo")
    fn = scripted(result([("medicines", "yes", [], "took them")]),
                  result([("medicines", "no", [], "actually I forgot")]))
    call.handle_turn(s.call_id, "a", 0.9, fn)
    r = call.handle_turn(s.call_id, "b", 0.6, fn)
    m = item(r, "medicines")
    assert m["status"] == "no" and m["quote"] == "actually I forgot" and m["confidence"] == 0.6


def test_unknown_item_id_is_dropped_and_off_plan_mention_kept():
    s = call.start_call("demo")
    fn = scripted(result([("made_up", "yes", [], "x")], other=["my knee hurts"]))
    r = call.handle_turn(s.call_id, "a", 0.9, fn)
    assert all(i["status"] == "not_asked" for i in r["items"])
    assert r["other_mentions"] == ["my knee hurts"]


def test_emergency_uses_fixed_line_and_ends_call():
    s = call.start_call("demo")
    r = call.handle_turn(s.call_id, "chest pain", 0.9, scripted(result(reply="model text", emergency=True)))
    assert r["done"] and r["emergency"] and r["reply"] == call.EMERGENCY["en-IN"]


def test_loop_stops_at_max_turns():
    s = call.start_call("demo")
    fn = lambda system, messages: (result(), META)
    r = None
    for _ in range(config.MAX_TURNS):
        r = call.handle_turn(s.call_id, "hmm", 0.9, fn)
    assert r["done"] and r["ended_reason"] == "max_turns" and r["reply"] == call.CLOSING["en-IN"]
    with pytest.raises(ValueError):
        call.handle_turn(s.call_id, "more", 0.9, fn)


def test_model_failure_keeps_partial_record_and_logs_error(tmp_dirs):
    s = call.start_call("demo")
    call.handle_turn(s.call_id, "a", 0.9, scripted(result([("medicines", "yes", [], "took them")])))

    def boom(system, messages):
        raise llm.LLMError("connection", "network down")

    r = call.handle_turn(s.call_id, "b", 0.9, boom)
    assert r["done"] and r["ended_reason"] == "error" and r["reply"] == call.APOLOGY["en-IN"]
    saved = store.load_records("demo")[0]
    assert not saved.complete and saved.items[3].status == "yes"      # what was said is kept
    rows = [json.loads(l) for l in (tmp_dirs / "logs" / "turns.jsonl").read_text(encoding="utf-8").splitlines()]
    assert rows[-1]["error_type"] == "connection"
    assert "took them" not in (tmp_dirs / "logs" / "turns.jsonl").read_text(encoding="utf-8")  # no patient words in logs
