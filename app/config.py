"""All settings in one place."""
from pathlib import Path

PROMPT_VERSION = "turn-v1"

TURN_MODEL = "claude-haiku-5-5"   # live turns: fastest and cheapest (see docs/blueprint.md, F1)
PLAN_MODEL = "claude-opus-5-5"    # one-off care plan parsing: accuracy over speed

ELEVEN_LLM = "claude-haiku-5-5"        # writes the replies inside ElevenLabs; fast and cheap (probe F1)
ELEVEN_TTS_MODEL = "eleven_v4_turbo"   # ElevenLabs' default agent voice model
PLAN_PROMPT_VERSION = "plan-v4"   # v2: a question per item; reads prescriptions. v3: clarifying questions
AUDIT_PROMPT_VERSION = "audit-v1"
AUDIT_MODEL = "claude-opus-5-5"   # judgement step, run once per call
LIVE_PROMPT_VERSION = "live-v3"   # v2: no worry/relief reactions. v3: no spoken read-back, open closing question, short replies
LIVE_MODEL = "gemini-live-1"      # speech-to-speech call engine (blueprint, Revision 2)
LIVE_VOICE = "Kore"

MAX_TURNS = 12         # hard stop for the call loop
MAX_VAGUE_PROBES = 1    # extra attempts on an item answered vaguely
RECENT_DAYS = 3         # days of history summarised into the prompt
LLM_TIMEOUT_S = 20.0
LLM_MAX_RETRIES = 1

DATA_DIR = Path("data")
BASE_URL = "http://127.0.0.1:8000"   # where this app is served; the PDF maker opens the report page here
LOG_DIR = Path("logs")

# USD per million tokens (input, output). Source: Anthropic price list, checked 2026-12-18.
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-opus-5-5": (4.00, 20.00),
}

LANGUAGE_NAMES = {
    "en-IN": "English",
    "hi-IN": "Hindi, written in Devanagari script",
    "mr-IN": "Marathi, written in Devanagari script",
}
