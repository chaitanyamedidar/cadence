"""Tool-call handling for the live voice engine. No network: the call is started without a token."""
from __future__ import annotations

import pytest

from app import call, live, obs, store


@pytest.fixture(autouse=True)
def tmp_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(obs, "LOG_DIR", tmp_path / "logs")


def start():
    return call.start_call("demo", "en-IN", engine="live").call_id


def rec(cid, item_id, status="yes", numbers=None, quote="q"):
    args = {"item_id": item_id, "status": status, "quote": quote}
    if numbers is not None:
        args["numbers"] = numbers
    return live.handle_tool(cid, "record_item", args)


def cover_all(cid):
    rec(cid, "breathlessness", "no")
    rec(cid, "ankle_swelling", "no")
    rec(cid, "blood_pressure", "yes", [160, 100], "160 over 100")
    return rec(cid, "medicines", "yes")


def test_record_item_updates_checklist_and_reports_what_remains():
    cid = start()
    r = rec(cid, "blood_pressure", "yes", [160, 100], "160 over 100")
    assert r == {"ok": True, "remaining": ["breathlessness", "ankle_swelling", "medicines"]}
    bp = call.get_call(cid)[0].items[2]
    assert bp.status == "yes" and bp.numbers == [160, 100] and bp.quote == "160 over 100"
    assert store.load_records("demo")[0].items[2].numbers == [160, 100]     # saved straight away


def test_missing_numbers_is_fine_but_bad_status_is_rejected():
    cid = start()
    assert rec(cid, "medicines")["ok"]
    bad = live.handle_tool(cid, "record_item", {"item_id": "medicines", "status": "maybe", "quote": "x"})
    assert bad["ok"] is False


def test_unknown_item_is_rejected_and_nothing_changes():
    cid = start()
    r = rec(cid, "made_up")
    assert r["ok"] is False and len(r["remaining"]) == 4


def test_cannot_finish_before_patient_has_heard_the_recap():
    cid = start()
    live.add_transcript(cid, "patient", "all fine")
    last = cover_all(cid)
    assert last["remaining"] == [] and "anything else to note" in last["next"]
    refused = live.handle_tool(cid, "end_call", {"reason": "finished"})
    assert refused["ok"] is False and call.get_call(cid)[0].ended_reason is None
    live.add_transcript(cid, "patient", "yes that is right")            # patient answers the recap
    done = live.handle_tool(cid, "end_call", {"reason": "finished"})
    assert done == {"ok": True, "ended": "all_covered"}
    assert store.load_records("demo")[0].complete


def test_finishing_with_items_left_is_refused_once_then_recorded_as_ended_early():
    cid = start()
    rec(cid, "medicines")
    first = live.handle_tool(cid, "end_call", {"reason": "finished"})
    assert first["ok"] is False and "blood_pressure" in first["error"]
    assert call.get_call(cid)[0].ended_reason is None                     # the call goes on
    r = live.handle_tool(cid, "end_call", {"reason": "finished"})
    assert r["ended"] == "ended_early" and not call.get_call(cid)[0].complete


def test_emergency_and_patient_stop_end_at_once():
    cid = start()
    assert live.handle_tool(cid, "end_call", {"reason": "emergency"})["ended"] == "emergency"
    assert call.get_call(cid)[0].emergency
    cid2 = start()
    assert live.handle_tool(cid2, "end_call", {"reason": "patient_stopped"})["ended"] == "patient_stopped"


def test_note_other_keeps_patient_words_once():
    cid = start()
    live.handle_tool(cid, "note_other", {"text": "my knee hurts"})
    live.handle_tool(cid, "note_other", {"text": "my knee hurts"})
    assert call.get_call(cid)[0].other_mentions == ["my knee hurts"]


def test_setup_message_carries_language_tools_and_fixed_lines():
    plan = store.load_plan("demo")
    setup = live.build_setup(plan, "hi-IN")["setup"]
    assert setup["generationConfig"]["speechConfig"]["languageCode"] == "hi-IN"
    names = [d["name"] for d in setup["tools"][0]["functionDeclarations"]]
    assert names == ["record_item", "note_other", "end_call"]
    text = setup["systemInstruction"]["parts"][0]["text"]
    assert "डॉक्टर नहीं" in text and "blood_pressure" in text
