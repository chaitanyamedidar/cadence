"""One-way Telegram alerts to the family. Code decides what is sent: only flags that the doctor's
rules produced for today (app/flags.py), and an emergency ending. The voice agent has no say.
A failed send never breaks a call: the flag is still on the family page."""
from __future__ import annotations

import json
import os
import threading
from datetime import date

import httpx
from dotenv import load_dotenv

from app import flags, obs, pdf, report, store
from app.schemas import CallState, CarePlan

API = "https://api.telegram.org"
BACKGROUND = True   # the report after a call is sent on a side thread, so ending a call never waits for a PDF
ENABLED = True   # tests and the eval script switch this off so they can never message a real chat


def chat_file():
    return store.DATA_DIR / "telegram.json"


def settings() -> tuple[str | None, str | None]:
    """Bot token from .env; the family chat from .env or from scripts/telegram_link.py."""
    load_dotenv()
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat = os.getenv("TELEGRAM_CHAT_ID")
    if not chat and chat_file().exists():
        chat = str(json.loads(chat_file().read_text(encoding="utf-8")).get("chat_id") or "") or None
    return token, chat


def post(token: str, chat_id: str, text: str) -> str:
    """Send one message. Returns 'ok' or a short error kind. The token is part of the URL, so no
    exception text or URL is ever logged or returned."""
    try:
        r = httpx.post(f"{API}/bot{token}/sendMessage", json={"chat_id": chat_id, "text": text}, timeout=6)
    except httpx.TimeoutException:
        return "timeout"
    except httpx.HTTPError:
        return "connection"
    return "ok" if r.status_code == 200 else f"http_{r.status_code}"


def post_document(token: str, chat_id: str, data: bytes, filename: str, caption: str) -> str:
    """Send one file. Same rules as post(): a short error kind, never the URL or exception text."""
    try:
        r = httpx.post(f"{API}/bot{token}/sendDocument", data={"chat_id": chat_id, "caption": caption},
                       files={"document": (filename, data, "application/pdf")}, timeout=30)
    except httpx.TimeoutException:
        return "timeout"
    except httpx.HTTPError:
        return "connection"
    return "ok" if r.status_code == 200 else f"http_{r.status_code}"


def send_report(patient_id: str, days: int, fmt: str, trigger: str) -> dict:
    """Send the doctor report to the family's chat: as a PDF if asked and possible, else as text.
    The family then forwards it, or not. Nothing here goes to a clinic."""
    log = {"step": "report_send", "trigger": trigger, "days": days, "asked": fmt}
    token, chat = settings()
    if not ENABLED or not token or not chat:
        obs.log_event({**log, "outcome": "not_configured"})
        return {"outcome": "not_configured"}
    plan = store.load_plan(patient_id)
    r = report.build_report(plan, store.load_records(patient_id), date.today(), days)
    caption = f"Check-in report for {plan.patient_name}, last {days} days. Reported by the patient; not a diagnosis."
    sent_as, pdf_note, result = "text", None, None
    if fmt == "pdf":
        data, pdf_note = pdf.report_pdf(days)
        if data:
            result = post_document(token, chat, data, f"checkin-report-{date.today().isoformat()}.pdf", caption)
            sent_as = "pdf"
    if result is None:          # text was asked for, or the PDF could not be made
        result = post(token, chat, r["text"][:4000])
    obs.log_event({**log, "outcome": "ok" if result == "ok" else "error", "error_type": None if result == "ok" else result,
                   "sent_as": sent_as, "pdf": pdf_note})
    return {"outcome": result, "sent_as": sent_as, "pdf": pdf_note}


def _nice(day: str) -> str:
    d = date.fromisoformat(day)
    return f"{d.day} {d.strftime('%b')}"


def build_message(plan: CarePlan, day: str, todays: list[flags.Flag], emergency: bool) -> str:
    lines = [f"Check-in alert for {plan.patient_name}, {_nice(day)}"]
    if emergency:
        lines.append("• The call was ended early because something said sounded urgent. "
                     f"{plan.patient_name} was told to call for help. Please check on them now.")
    lines += [f"• {f.label}: {f.detail} (rule: {f.rule})" for f in todays]
    lines.append("This is what was reported on today's automated call. It is not a diagnosis.")
    return "\n".join(lines)


def _sent_file(patient_id: str):
    return store.DATA_DIR / "patients" / patient_id / "alerts_sent.json"


def after_call(state: CallState) -> dict:
    """Called once when a call ends: the alert first, then the report if the family's settings ask for one."""
    result = _alert(state)
    try:
        if ENABLED and not state.synthetic:
            s = store.load_settings(state.patient_id)
            want = s.report_when == "every_call" or (s.report_when == "flagged" and result.get("flags", 0) > 0)
            obs.log_event({"call_id": state.call_id, "step": "report_decision", "setting": s.report_when,
                           "new_flags": result.get("flags", 0), "outcome": "send" if want else "skip"})
            if want:
                args = (state.patient_id, s.report_days, s.report_format, "after_call")
                if BACKGROUND:
                    threading.Thread(target=_report_safely, args=args, daemon=True).start()
                else:
                    _report_safely(*args)
    except Exception as e:   # never break the end of a call
        obs.log_event({"call_id": state.call_id, "step": "report_decision", "outcome": "error", "error_type": type(e).__name__})
    return result


def _report_safely(*args) -> None:
    try:
        send_report(*args)
    except Exception as e:
        obs.log_event({"step": "report_send", "outcome": "error", "error_type": type(e).__name__})


def _alert(state: CallState) -> dict:
    """Sends only what has not been sent before for that day."""
    log = {"call_id": state.call_id, "step": "alert"}
    try:
        if not ENABLED or state.synthetic:
            return {"outcome": "disabled"}
        plan = store.load_plan(state.patient_id)
        todays = [f for f in flags.evaluate(plan, store.load_records(state.patient_id)) if f.date == state.date]
        path = _sent_file(state.patient_id)
        sent: list[str] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        key = lambda f: f"{f.date}|{f.item_id}|{f.detail}"
        new = [f for f in todays if key(f) not in sent]
        urgent = state.emergency and f"{state.date}|emergency|{state.call_id}" not in sent
        if not new and not urgent:
            obs.log_event({**log, "outcome": "nothing_to_send", "flags_today": len(todays)})
            return {"outcome": "nothing_to_send"}
        token, chat = settings()
        if not token or not chat:
            obs.log_event({**log, "outcome": "not_configured", "flags": len(new), "emergency": urgent})
            return {"outcome": "not_configured"}
        result = post(token, chat, build_message(plan, state.date, new, urgent))
        if result == "ok":   # remember only what really went out, so a failed send is retried on the next call
            sent += [key(f) for f in new] + ([f"{state.date}|emergency|{state.call_id}"] if urgent else [])
            path.write_text(json.dumps(sent, indent=1), encoding="utf-8")
        obs.log_event({**log, "outcome": result if result == "ok" else "error", "error_type": None if result == "ok" else result,
                       "flags": len(new), "items": [f.item_id for f in new], "emergency": urgent})
        return {"outcome": result, "flags": len(new)}
    except Exception as e:   # alerts must never break the end of a call
        obs.log_event({**log, "outcome": "error", "error_type": type(e).__name__})
        return {"outcome": "error"}
