"""Alerts: code decides what is sent, nothing is sent twice, and a failure never breaks a call."""
from __future__ import annotations

import pytest

from app import call, live, notify, obs, store


@pytest.fixture(autouse=True)
def tmp_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(obs, "LOG_DIR", tmp_path / "logs")


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(notify, "settings", lambda: ("TOKEN", "42"))
    monkeypatch.setattr(notify, "post", lambda token, chat, text: sent.append((chat, text)) or "ok")
    return sent


def run_call(bp, breathless="no", end="patient_stopped"):
    cid = call.start_call("demo", engine="live").call_id
    live.handle_tool(cid, "record_item", {"item_id": "breathlessness", "status": breathless, "quote": "words"})
    live.handle_tool(cid, "record_item", {"item_id": "blood_pressure", "status": "yes", "numbers": bp, "quote": "bp"})
    live.end_live(cid, end)
    return cid


def test_reading_above_the_limit_is_sent_once(outbox):
    run_call([160, 100])
    assert len(outbox) == 1 and outbox[0][0] == "42"
    text = outbox[0][1]
    assert "reading 160/100" in text and "flag above 150/95" in text and "not a diagnosis" in text
    assert "Breathlessness" not in text                      # answered no, so no rule fired
    run_call([160, 100])                                     # same flag later the same day
    assert len(outbox) == 1


def test_nothing_is_sent_when_no_rule_fires(outbox):
    run_call([130, 85])
    assert outbox == []


def test_emergency_ending_is_sent(outbox):
    run_call([130, 85], end="emergency")
    assert len(outbox) == 1 and "sounded urgent" in outbox[0][1]


def test_failed_send_does_not_break_the_call_and_is_retried(monkeypatch, outbox):
    monkeypatch.setattr(notify, "post", lambda *a: "timeout")
    cid = run_call([160, 100])
    assert call.get_call(cid)[0].ended_reason == "patient_stopped"     # the call still ended normally
    monkeypatch.setattr(notify, "post", lambda token, chat, text: outbox.append((chat, text)) or "ok")
    run_call([160, 100])
    assert len(outbox) == 1                                            # sent on the next call instead


def test_without_a_token_nothing_is_sent_and_the_call_ends():
    cid = run_call([160, 100])                                         # conftest: no token, real post forbidden
    assert call.get_call(cid)[0].ended_reason == "patient_stopped"


# ---- settings and the report ----
from datetime import date, timedelta   # noqa: E402

from fastapi.testclient import TestClient   # noqa: E402

from app import main, pdf, report   # noqa: E402
from app.schemas import FamilySettings   # noqa: E402


@pytest.fixture
def files(monkeypatch):
    got = []
    monkeypatch.setattr(notify, "post_document", lambda token, chat, data, name, caption: got.append((name, data, caption)) or "ok")
    return got


def test_report_follows_the_settings(outbox, files, monkeypatch):
    monkeypatch.setattr(pdf, "report_pdf", lambda days: (b"%PDF-fake", "ok"))
    import shutil
    def fresh_day():   # calls in one test start in the same second; clear the day so the newest one is the day's record
        shutil.rmtree(store.DATA_DIR / "patients" / "demo" / "records", ignore_errors=True)
    run_call([120, 80])                                           # default: alerts only, and nothing was flagged
    assert outbox == [] and files == []
    store.save_settings("demo", FamilySettings(report_when="flagged"))
    run_call([121, 80])                                           # still nothing flagged
    assert outbox == [] and files == []
    fresh_day()
    run_call([160, 100])                                          # flagged: the alert as text, then the report as a PDF
    assert len(outbox) == 1 and len(files) == 1 and files[0][0].endswith(".pdf") and "not a diagnosis" in files[0][2]
    store.save_settings("demo", FamilySettings(report_when="every_call", report_format="text"))
    fresh_day()
    run_call([118, 78])
    assert len(files) == 1 and len(outbox) == 2 and "Blood pressure" in outbox[1][1]


def test_pdf_that_cannot_be_made_falls_back_to_text(outbox, files, monkeypatch):
    monkeypatch.setattr(pdf, "report_pdf", lambda days: (None, "no_browser"))
    got = notify.send_report("demo", 7, "pdf", "button")
    assert got == {"outcome": "ok", "sent_as": "text", "pdf": "no_browser"} and files == [] and len(outbox) == 1


def test_settings_api_saves_validates_and_refuses_to_send_when_not_linked():
    client = TestClient(main.app)
    assert client.get("/api/settings/demo").json()["settings"]["report_when"] == "off"
    saved = client.post("/api/settings/demo", json={"call_every_days": 2, "report_when": "every_call", "report_format": "text"}).json()
    assert saved["settings"]["call_every_days"] == 2 and saved["telegram_linked"] is False
    assert client.post("/api/settings/demo", json={"call_every_days": 0}).status_code == 422
    assert client.post("/api/report/send/demo").status_code == 409


def test_due_line_counts_from_the_last_check_in():
    today = date(2026, 12, 19)
    rec = lambda ago: type("R", (), {"date": (today - timedelta(days=ago)).isoformat()})()
    assert report.due_status([], 1, today)["state"] == "due"
    assert report.due_status([rec(0)], 1, today)["state"] == "not_due"
    assert report.due_status([rec(1)], 1, today)["state"] == "due"
    assert report.due_status([rec(3)], 1, today)["state"] == "overdue" and "2 days overdue" in report.due_status([rec(3)], 1, today)["text"]
    assert report.due_status([rec(3)], 7, today)["next"] == "2026-12-23"
