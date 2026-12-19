"""Typed data at every boundary: the care plan, what the model returns, and the saved record."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Language = Literal["en-IN", "hi-IN", "mr-IN"]
# yes = symptom felt / medicine taken / reading given. no = the opposite.
Status = Literal["yes", "no", "unclear", "not_asked"]


class FlagRule(BaseModel):
    """When the family should be alerted. Set by the doctor, applied by code (app/flags.py)."""
    kind: Literal["if_yes", "if_no_days", "above", "rise"]
    limits: list[float] = []   # "above": e.g. blood pressure [150, 95]. "rise": [amount], e.g. weight [2]
    days: int = 1              # "if_no_days": consecutive days missed. "rise": the window, e.g. within 7 days


class PlanItem(BaseModel):
    id: str
    label: str
    kind: Literal["symptom", "measurement", "medicine"]
    question: str = ""         # how the agent asks it, in plain English; the agent says it in the call's language
    flag: FlagRule | None = None


class CarePlan(BaseModel):
    patient_id: str
    patient_name: str
    language: Language = "en-IN"
    background: str = ""
    items: list[PlanItem]
    confirmed: bool = False


# ---- what the plan builder returns for a doctor's note (every field required) ----

class DraftItem(BaseModel):
    label: str = Field(description="short plain-English name of the thing to track")
    kind: Literal["symptom", "measurement", "medicine"]
    question: str = Field(description="one short, neutral question to ask the patient about it today")
    flag_kind: Literal["none", "if_yes", "if_no_days", "above", "rise"]
    limits: list[float] = Field(description="'above': the limit, e.g. blood pressure [150, 95]. 'rise': [amount], e.g. [2]. Else empty")
    days: int = Field(description="'if_no_days': consecutive days. 'rise': the window in days, e.g. 7. Else 1")
    source_phrase: str = Field(description="the doctor's exact words this item comes from")
    missing: Literal["none", "limit", "days", "when_to_alert"] = Field(
        description="what the note left out for this item's alert: limit = no number given; days = no "
                    "number of days given; when_to_alert = asked to watch it but not when to alert; none = complete")
    clarify: str = Field(description="if missing is not none: one short question to the family that gets the "
                                     "missing piece, e.g. 'What blood sugar reading should alert the family?'; else empty")


class DocRead(BaseModel):
    """What was read off a photo, scan or PDF of a prescription or doctor's note."""
    instructions: str = Field(description="what the doctor asks to watch or report, copied as written; empty if none")
    medicines: list[str] = Field(description="one line per prescribed medicine: name, strength, when to take, as written")
    unreadable: list[str] = Field(description="parts that could not be read with confidence, one short sentence each")


class PlanDraft(BaseModel):
    items: list[DraftItem]
    unclear: list[str] = Field(description="parts of the note that were ambiguous or had no clear threshold, one sentence each")


# ---- what the model returns each turn (every field required: it is a structured-output schema) ----

class ItemUpdate(BaseModel):
    item_id: str = Field(description="id of a checklist item the patient just spoke about")
    status: Literal["yes", "no", "unclear"]
    numbers: list[float] = Field(description="reading as digits, e.g. [140, 90]; empty if none")
    quote: str = Field(description="the patient's own words about this item, unchanged")


class TurnResult(BaseModel):
    reply: str = Field(description="what to say aloud next, in the patient's language")
    updates: list[ItemUpdate]
    other_mentions: list[str] = Field(description="health complaints not on the checklist, in the patient's words")
    emergency: bool
    patient_done: bool


# ---- call state, which is also the saved daily record ----

class ItemState(BaseModel):
    id: str
    label: str
    kind: str
    status: Status = "not_asked"
    numbers: list[float] = []
    quote: str = ""
    confidence: float | None = None   # speech-recognition confidence of the turn it came from
    turn: int | None = None
    probes: int = 0                   # how many times we re-asked after a vague answer


class Turn(BaseModel):
    role: Literal["agent", "patient"]
    text: str
    confidence: float | None = None


class CallState(BaseModel):
    call_id: str
    patient_id: str
    date: str
    started_at: str
    language: Language
    items: list[ItemState]
    other_mentions: list[str] = []
    transcript: list[Turn] = []
    turns: int = 0
    emergency: bool = False
    complete: bool = False
    ended_reason: str | None = None
    prompt_version: str = ""
    engine: str = "text"              # "live" = Gemini Live voice call, "text" = typed Claude loop
    early_end_refusals: int = 0       # times code refused "finished" while items remained
    audit: dict | None = None        # after-call check of the record against the transcript
    synthetic: bool = False          # True for made-up demo history
    covered_at_turn: int | None = None # patient turn count when the checklist first became complete


class FamilySettings(BaseModel):
    """What the family chose on the Settings page. Alerts on a doctor's rule are always sent; these
    settings only add to that."""
    call_every_days: int = Field(default=1, ge=1, le=7)          # there is no dialler: this drives the "due" line
    report_when: Literal["off", "flagged", "every_call"] = "off"  # send the full report to Telegram too?
    report_format: Literal["text", "pdf"] = "pdf"
    report_days: int = Field(default=7, ge=1, le=31)
