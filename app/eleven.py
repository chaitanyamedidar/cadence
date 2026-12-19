"""The voice call on ElevenLabs Agents. ElevenLabs does speech-to-text, runs Claude Haiku on our
instructions, and speaks the reply. Our server only: (1) creates the agent once per language,
(2) hands the browser a short-lived signed link plus this call's instructions, (3) applies the
tool calls, exactly as for the Gemini engine (app/live.py handle_tool)."""
from __future__ import annotations

import datetime as dt
import json
import os

import httpx
from dotenv import load_dotenv

from app import call, live, obs, report, store
from app.config import DATA_DIR, ELEVEN_LLM, ELEVEN_TTS_MODEL, LIVE_PROMPT_VERSION

load_dotenv()

API = "https://api.elevenlabs.io/v1/convai"
LANG = {"en-IN": "en", "hi-IN": "hi", "mr-IN": "mr"}   # ElevenLabs uses two-letter codes

# The greeting is spoken by ElevenLabs as a fixed first message, so the model must not repeat it.
ALREADY_GREETED = "1. You have already greeted the patient and asked how they feel. Do not greet again."


class ElevenError(Exception):
    def __init__(self, kind: str, detail: str = "") -> None:
        super().__init__(f"{kind}: {detail}")
        self.kind, self.detail = kind, detail


def _headers() -> dict:
    load_dotenv()   # read again, so a key added to .env works without restarting the server
    key = os.getenv("ELEVENLABS_API_KEY", "").strip()
    if not key:
        raise ElevenError("no_key", "ELEVENLABS_API_KEY is not set in .env")
    return {"xi-api-key": key}


def _request(method: str, path: str, **kw) -> dict:
    try:
        r = httpx.request(method, API + path, headers=_headers(), timeout=20, **kw)
    except httpx.HTTPError as e:
        raise ElevenError("connection", type(e).__name__) from e
    if r.status_code >= 400:
        raise ElevenError(f"http_{r.status_code}", r.text[:300])
    return r.json()


def _tool(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {"type": "client", "name": name, "description": description, "expects_response": True,
            "response_timeout_secs": 10,
            "parameters": {"type": "object", "properties": properties, "required": required}}


TOOLS = [
    _tool("record_item", "Save what the patient just said about one checklist item.", {
        "item_id": {"type": "string", "description": "The checklist item id, exactly as listed in your instructions."},
        "status": {"type": "string", "enum": ["yes", "no", "unclear"], "description": "yes, no or unclear, as defined in your instructions."},
        "numbers": {"type": "array", "description": "A reading as digits, e.g. [140, 90]. Empty if there is none.",
                    "items": {"type": "number", "description": "One number of the reading."}},
        "quote": {"type": "string", "description": "The patient's own words about this item."},
    }, ["item_id", "status", "quote"]),
    _tool("note_other", "Save a health complaint the patient mentioned that is not on the checklist.",
          {"text": {"type": "string", "description": "The patient's own words."}}, ["text"]),
    _tool("end_call", "End the call after you have said goodbye.",
          {"reason": {"type": "string", "enum": ["finished", "patient_stopped", "emergency"], "description": "Why the call is ending."}},
          ["reason"]),
]


def agent_config(language: str) -> dict:
    """Everything fixed about the agent. The per-call prompt and greeting are sent as overrides."""
    return {
        "name": f"checkin-{LANG[language]}",
        "conversation_config": {
            "agent": {
                "language": LANG[language],
                # Filled in per call from "dynamic variables" (ElevenLabs refused direct overrides
                # of these two fields on the signed link, even with overrides switched on).
                "first_message": "{{greeting}}",
                "prompt": {"prompt": "{{instructions}}", "llm": ELEVEN_LLM, "temperature": 0.2, "tools": TOOLS},
            },
            "tts": {"model_id": ELEVEN_TTS_MODEL},
            "conversation": {"max_duration_seconds": 420, "client_events": [
                "conversation_initiation_metadata", "ping", "audio", "interruption", "user_transcript",
                "agent_response", "client_tool_call", "client_error"]},
        },
    }


CONFIG_VERSION = 2   # bump when agent_config changes, so existing agents are updated


def _agents_file():
    return DATA_DIR / "elevenlabs_agents.json"


def ensure_agent(language: str) -> str:
    """One agent per language, created the first time that language is used. Ids are kept locally."""
    path = _agents_file()
    known = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    entry = known.get(language)
    if isinstance(entry, str):          # file written before versions were tracked
        entry = {"id": entry, "version": 1}
    if entry and entry["version"] == CONFIG_VERSION:
        return entry["id"]
    if entry:                           # same agent, new settings
        _request("PATCH", f"/agents/{entry['id']}", json=agent_config(language))
        agent_id = entry["id"]
    else:
        agent_id = _request("POST", "/agents/create", json=agent_config(language))["agent_id"]
    known[language] = {"id": agent_id, "version": CONFIG_VERSION}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(known, indent=2), encoding="utf-8")
    obs.log_event({"step": "eleven_agent_updated" if entry else "eleven_agent_created", "language": language, "outcome": "ok"})
    return agent_id


def call_prompt(plan, language: str, recent: str) -> str:
    text = live.system_text(plan, language, recent)
    first_step = text[text.index("1. Start by saying"):text.index("2. Go through")]
    return text.replace(first_step, ALREADY_GREETED + "\n")


def start(patient_id: str, language: str | None = None) -> dict:
    state = call.start_call(patient_id, language, engine="elevenlabs")
    _, plan = call.get_call(state.call_id)
    try:
        agent_id = ensure_agent(state.language)
        signed = _request("GET", "/conversation/get-signed-url", params={"agent_id": agent_id})["signed_url"]
    except ElevenError as e:
        obs.log_event({"call_id": state.call_id, "step": "eleven_start", "outcome": "error", "error_type": e.kind})
        raise
    recent = report.recent_summary(plan, store.load_records(patient_id), dt.date.fromisoformat(state.date))
    greeting = call.GREETING[state.language].format(name=plan.patient_name)
    obs.log_event({"call_id": state.call_id, "step": "eleven_start", "outcome": "ok", "language": state.language,
                   "model": ELEVEN_LLM, "prompt_version": LIVE_PROMPT_VERSION})
    return {
        "engine": "elevenlabs", "call_id": state.call_id, "ws_url": signed, "language": state.language,
        "greeting": greeting, "items": [i.model_dump() for i in state.items],
        "init": {"type": "conversation_initiation_client_data", "dynamic_variables": {
            "greeting": greeting, "instructions": call_prompt(plan, state.language, recent)}},
    }
