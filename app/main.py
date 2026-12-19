"""HTTP entry point. Run from the repo root:  uv run uvicorn app.main:app --port 8000"""
from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import audit, call, eleven, live, notify, obs, pdf, plan_builder, report, store
from app.llm import LLMError
from app.schemas import CarePlan, FamilySettings, Language

app = FastAPI(title="Daily check-in agent")


class StartRequest(BaseModel):
    patient_id: str = "demo"
    language: Language | None = None


class TurnRequest(BaseModel):
    call_id: str
    text: str = Field(min_length=1, max_length=2000)
    confidence: float | None = Field(default=None, ge=0, le=1)


@app.post("/api/call/start")
def start(req: StartRequest) -> dict:
    try:
        state = call.start_call(req.patient_id, req.language)
    except (FileNotFoundError, ValueError) as e:
        raise HTTPException(404, str(e)) from e
    return call.start_response(state)


@app.post("/api/call/turn")
def turn(req: TurnRequest) -> dict:
    try:
        return call.handle_turn(req.call_id, req.text.strip(), req.confidence)
    except KeyError as e:
        raise HTTPException(404, "unknown call id") from e
    except ValueError as e:
        raise HTTPException(409, str(e)) from e


class LiveToolRequest(BaseModel):
    call_id: str
    name: str
    args: dict = {}


class LiveTranscriptRequest(BaseModel):
    call_id: str
    role: Literal["agent", "patient"]
    text: str = Field(min_length=1, max_length=4000)


class LiveEndRequest(BaseModel):
    call_id: str
    reason: Literal["user_ended", "connection_lost", "mic_unavailable"]


@app.post("/api/live/start")
def live_start(req: StartRequest) -> dict:
    try:
        return live.start_live(req.patient_id, req.language)
    except (FileNotFoundError, ValueError) as e:
        raise HTTPException(404, str(e)) from e
    except Exception as e:  # token minting failed: bad key, rate limit, network
        obs.log_event({"step": "live_start", "outcome": "error", "error_type": type(e).__name__})
        raise HTTPException(502, f"could not start the voice session: {type(e).__name__}") from e


@app.post("/api/eleven/start")
def eleven_start(req: StartRequest) -> dict:
    try:
        return eleven.start(req.patient_id, req.language)
    except (FileNotFoundError, ValueError) as e:
        raise HTTPException(404, str(e)) from e
    except eleven.ElevenError as e:
        raise HTTPException(502, f"could not start the ElevenLabs session ({e.kind}): {e.detail}") from e


@app.post("/api/live/tool")
def live_tool(req: LiveToolRequest) -> dict:
    try:
        result = live.handle_tool(req.call_id, req.name, req.args)
        return {"result": result, **live.snapshot(call.get_call(req.call_id)[0])}
    except KeyError as e:
        raise HTTPException(404, "unknown call id") from e


@app.post("/api/live/transcript")
def live_transcript(req: LiveTranscriptRequest) -> dict:
    try:
        live.add_transcript(req.call_id, req.role, req.text.strip())
    except KeyError as e:
        raise HTTPException(404, "unknown call id") from e
    return {"ok": True}


@app.post("/api/live/end")
def live_end(req: LiveEndRequest) -> dict:
    try:
        return live.end_live(req.call_id, req.reason)
    except KeyError as e:
        raise HTTPException(404, "unknown call id") from e


@app.post("/api/audit/{call_id}")
def audit_call(call_id: str, patient_id: str = "demo") -> dict:
    try:
        return audit.audit_call(patient_id, call_id)
    except KeyError as e:
        raise HTTPException(404, "unknown call id") from e
    except LLMError as e:   # the record stays as it is, just without the extra check
        obs.log_event({"call_id": call_id, "step": "audit", "outcome": "error", "error_type": e.kind})
        raise HTTPException(502, f"audit unavailable ({e.kind})") from e


class PlanDraftRequest(BaseModel):
    doctor_text: str = Field(min_length=3, max_length=3000)
    patient_name: str = Field(default="", max_length=80)
    language: Language = "en-IN"
    background: str = Field(default="", max_length=1000)


@app.get("/api/plan/{patient_id}")
def get_plan(patient_id: str) -> dict:
    try:
        return store.load_plan(patient_id).model_dump()
    except (FileNotFoundError, ValueError) as e:
        raise HTTPException(404, str(e)) from e


@app.post("/api/plan/draft")
def plan_draft(req: PlanDraftRequest) -> dict:
    try:
        return plan_builder.draft_plan(req.doctor_text, req.patient_name, req.language, req.background)
    except LLMError as e:
        obs.log_event({"step": "plan_draft", "outcome": "error", "error_type": e.kind})
        raise HTTPException(502, f"could not read the note right now ({e.kind}). Nothing was saved.") from e


class PlanReadRequest(BaseModel):
    data: str = Field(min_length=100, max_length=11_000_000)   # base64, about 8 MB of file
    media_type: str = Field(max_length=40)


@app.post("/api/plan/read")
def plan_read(req: PlanReadRequest) -> dict:
    """Read a photo, scan or PDF of a prescription. The file is not stored anywhere."""
    try:
        return plan_builder.read_document(req.data, req.media_type)
    except LLMError as e:
        obs.log_event({"step": "plan_read_document", "outcome": "error", "error_type": e.kind})
        if e.kind == "bad_file_type":
            raise HTTPException(415, "Use a photo (JPG or PNG) or a PDF.") from e
        raise HTTPException(502, f"could not read the document right now ({e.kind}).") from e


@app.post("/api/plan/confirm")
def plan_confirm(plan: CarePlan) -> dict:
    """The family has checked and edited the draft. Only now does it become the plan."""
    if not plan.items:
        raise HTTPException(422, "a plan needs at least one item")
    ids = [i.id for i in plan.items]
    if len(ids) != len(set(ids)) or not all(i.isidentifier() for i in ids):
        raise HTTPException(422, "item ids must be unique simple names")
    for i in plan.items:
        if i.flag and i.flag.kind in ("above", "rise") and not i.flag.limits:
            raise HTTPException(422, f"'{i.label}': this alert needs a number")
    plan.patient_id, plan.confirmed = "demo", True
    kept = store.keep_ids(plan)   # same label as before -> same id, so past days stay attached
    store.save_plan(plan)
    obs.log_event({"step": "plan_confirm", "items": len(plan.items), "ids_kept": kept, "outcome": "ok"})
    return plan.model_dump()


@app.get("/api/family/{patient_id}")
def family(patient_id: str, days: int = Query(default=7, ge=1, le=31)) -> dict:
    try:
        plan = store.load_plan(patient_id)
    except (FileNotFoundError, ValueError) as e:
        raise HTTPException(404, str(e)) from e
    return {"plan": plan.model_dump(), "report": report.build_report(plan, store.load_records(patient_id), date.today(), days)}


def _settings_view(patient_id: str) -> dict:
    s = store.load_settings(patient_id)
    token, chat = notify.settings()
    return {"settings": s.model_dump(), "telegram_linked": bool(token and chat), "pdf_available": pdf.find_browser() is not None,
            "due": report.due_status(store.load_records(patient_id), s.call_every_days, date.today())}


@app.get("/api/settings/{patient_id}")
def get_settings(patient_id: str) -> dict:
    return _settings_view(patient_id)


@app.post("/api/settings/{patient_id}")
def save_settings(patient_id: str, settings: FamilySettings) -> dict:
    store.save_settings(patient_id, settings)
    obs.log_event({"step": "settings_save", "outcome": "ok", **settings.model_dump()})
    return _settings_view(patient_id)


@app.post("/api/report/send/{patient_id}")
def send_report(patient_id: str, days: int = Query(default=7, ge=1, le=31)) -> dict:
    """The family pressed 'Send to Telegram'. It goes to their own linked chat, in the format they chose."""
    try:
        store.load_plan(patient_id)
    except (FileNotFoundError, ValueError) as e:
        raise HTTPException(404, str(e)) from e
    result = notify.send_report(patient_id, days, store.load_settings(patient_id).report_format, "button")
    if result["outcome"] == "not_configured":
        raise HTTPException(409, "Telegram is not linked yet (see the README, step 6)")
    if result["outcome"] != "ok":
        raise HTTPException(502, f"Telegram did not accept it ({result['outcome']})")
    return result


app.mount("/", StaticFiles(directory="web", html=True), name="web")
