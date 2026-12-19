"""The call loop. Code owns the checklist and decides when the call ends; the model only talks
and reports what it heard."""
from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import datetime

from app import llm, obs, store
from app.config import LIVE_PROMPT_VERSION, MAX_TURNS, MAX_VAGUE_PROBES, PROMPT_VERSION
from app.prompts import build_messages, build_system
from app.schemas import CallState, CarePlan, ItemState, Turn, TurnResult

# Fixed lines are written here, not by the model, so their wording is certain.
GREETING = {
    "en-IN": "Hello {name}. This is your daily check-in. I am an automated assistant, not a doctor, and I share what you tell me with your family. How are you feeling today?",
    "hi-IN": "नमस्ते {name} जी। यह आपका रोज़ का हालचाल कॉल है। मैं एक स्वचालित सहायक हूँ, डॉक्टर नहीं, और आपकी बातें आपके परिवार को बताती हूँ। आज आप कैसा महसूस कर रहे हैं?",
    "mr-IN": "नमस्कार {name}. हा तुमचा रोजचा चौकशीचा कॉल आहे. मी एक स्वयंचलित सहाय्यक आहे, डॉक्टर नाही, आणि तुम्ही सांगितलेले तुमच्या कुटुंबाला कळवते. आज तुम्हाला कसे वाटत आहे?",
}
CLOSING = {
    "en-IN": "Thank you. I have noted everything for your family. Take care, and we will talk again soon.",
    "hi-IN": "धन्यवाद। मैंने सब कुछ आपके परिवार के लिए नोट कर लिया है। अपना ध्यान रखिए, फिर बात करेंगे।",
    "mr-IN": "धन्यवाद. मी सर्व काही तुमच्या कुटुंबासाठी नोंदवले आहे. काळजी घ्या, पुन्हा बोलू.",
}
EMERGENCY = {
    "en-IN": "This sounds urgent. Please call your family or your local emergency number right now. I am noting this for your family.",
    "hi-IN": "यह ज़रूरी लग रहा है। कृपया अभी अपने परिवार को या आपातकालीन नंबर पर फ़ोन कीजिए। मैं यह आपके परिवार के लिए नोट कर रही हूँ।",
    "mr-IN": "हे तातडीचे वाटते. कृपया आत्ताच तुमच्या कुटुंबाला किंवा आपत्कालीन क्रमांकावर फोन करा. मी हे तुमच्या कुटुंबासाठी नोंदवत आहे.",
}
APOLOGY = {
    "en-IN": "I am sorry, I am having trouble right now. I have saved what you told me so far. Please try again a little later.",
    "hi-IN": "माफ़ कीजिए, अभी मुझे कुछ दिक्कत हो रही है। आपने अब तक जो बताया वह मैंने सुरक्षित कर लिया है। कृपया थोड़ी देर बाद फिर कोशिश कीजिए।",
    "mr-IN": "माफ करा, आत्ता मला अडचण येत आहे. तुम्ही आत्तापर्यंत सांगितलेले मी जतन केले आहे. कृपया थोड्या वेळाने पुन्हा प्रयत्न करा.",
}

TurnFn = Callable[[str, list[dict]], tuple[TurnResult, dict]]

# In-memory for the demo. Production would keep this in a shared store so a server restart
# does not drop a call in progress; the record on disk is already written every turn.
_CALLS: dict[str, tuple[CallState, CarePlan]] = {}


def start_call(patient_id: str, language: str | None = None, engine: str = "text") -> CallState:
    """engine: "text" = typed Claude loop (greeting comes from code); "live" = Gemini Live voice
    (the model speaks the greeting, and the transcript fills from what was actually said)."""
    plan = store.load_plan(patient_id)
    lang = language or plan.language
    now = datetime.now()
    version = LIVE_PROMPT_VERSION if engine == "live" else PROMPT_VERSION
    state = CallState(
        call_id=uuid.uuid4().hex[:12], patient_id=patient_id, date=now.date().isoformat(),
        started_at=now.isoformat(timespec="seconds"), language=lang, prompt_version=version, engine=engine,
        items=[ItemState(id=i.id, label=i.label, kind=i.kind) for i in plan.items],
    )
    if engine == "text":
        state.transcript.append(Turn(role="agent", text=GREETING[lang].format(name=plan.patient_name)))
    _CALLS[state.call_id] = (state, plan)
    store.save_record(state)
    obs.log_event({"call_id": state.call_id, "step": "start", "language": lang, "engine": engine,
                   "prompt_version": version})
    return state


def get_call(call_id: str) -> tuple[CallState, CarePlan]:
    return _CALLS[call_id]


def remaining(state: CallState) -> list[ItemState]:
    """Items still worth asking about: never asked, or vague with a probe left."""
    return [i for i in state.items
            if i.status == "not_asked" or (i.status == "unclear" and i.probes < MAX_VAGUE_PROBES)]


def apply_result(state: CallState, result: TurnResult, confidence: float | None) -> list[str]:
    """Fold the model's report into the checklist. Returns ids the model made up (dropped)."""
    by_id = {i.id: i for i in state.items}
    unknown: list[str] = []
    for u in result.updates:
        item = by_id.get(u.item_id)
        if item is None:
            unknown.append(u.item_id)
            continue
        if u.status == "unclear" and item.status == "unclear":
            item.probes += 1          # still vague after we re-asked
        item.status = u.status        # a later answer replaces an earlier one
        item.numbers = u.numbers
        item.quote = u.quote
        item.confidence = confidence
        item.turn = state.turns
    for m in result.other_mentions:
        if m and m not in state.other_mentions:
            state.other_mentions.append(m)
    return unknown


def end_reason(state: CallState, result: TurnResult) -> str | None:
    if result.emergency:
        return "emergency"
    if not remaining(state):          # a fact code can compute beats a flag the model sets
        return "all_covered"
    if result.patient_done:
        return "patient_stopped"
    if state.turns >= MAX_TURNS:
        return "max_turns"
    return None


def handle_turn(call_id: str, text: str, confidence: float | None, turn_fn: TurnFn | None = None) -> dict:
    if call_id not in _CALLS:
        raise KeyError(call_id)
    state, plan = _CALLS[call_id]
    if state.ended_reason:
        raise ValueError("call already ended")
    turn_fn = turn_fn or llm.run_turn
    lang = state.language
    state.turns += 1
    state.transcript.append(Turn(role="patient", text=text, confidence=confidence))
    remaining_before = [i.id for i in remaining(state)]
    log = {"call_id": call_id, "step": "turn", "turn": state.turns, "prompt_version": PROMPT_VERSION,
           "confidence": confidence, "remaining_before": remaining_before}

    try:
        result, meta = turn_fn(build_system(plan, lang), build_messages(state, remaining_before))
    except llm.LLMError as e:
        state.ended_reason = "error"
        state.transcript.append(Turn(role="agent", text=APOLOGY[lang]))
        store.save_record(state)
        obs.log_event({**log, "outcome": "error", "error_type": e.kind, "ended": "error"})
        return _response(state, APOLOGY[lang], done=True)

    unknown = apply_result(state, result, confidence)
    reason = end_reason(state, result)
    reply = result.reply
    if reason == "emergency":
        state.emergency = True
        reply = EMERGENCY[lang]
    elif reason in ("patient_stopped", "max_turns"):
        reply = CLOSING[lang]
    if reason:
        state.ended_reason = reason
        state.complete = reason == "all_covered"
    state.transcript.append(Turn(role="agent", text=reply))
    store.save_record(state)   # written every turn, so a dropped call still leaves a partial record
    obs.log_event({**log, **meta, "outcome": "ok", "updated": [u.item_id for u in result.updates],
                   "unknown_ids": unknown, "other_mentions": len(result.other_mentions),
                   "remaining_after": [i.id for i in remaining(state)], "ended": reason})
    return _response(state, reply, done=reason is not None)


def _response(state: CallState, reply: str, done: bool) -> dict:
    return {
        "call_id": state.call_id, "reply": reply, "done": done, "ended_reason": state.ended_reason,
        "emergency": state.emergency, "language": state.language,
        "items": [i.model_dump() for i in state.items], "other_mentions": state.other_mentions,
    }


def start_response(state: CallState) -> dict:
    return _response(state, state.transcript[0].text, done=False)
