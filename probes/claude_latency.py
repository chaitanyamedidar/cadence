# /// script
# requires-python = ">=3.11"
# dependencies = ["anthropic", "python-dotenv"]
# ///
"""DATA-stage probe: how fast does Claude reply to one check-in turn, in which languages?

Run from the repo root:  uv run probes/claude_latency.py
Writes one JSON line per call to probes/out/claude_latency.jsonl (replies included, no patient data:
all inputs below are made up).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import anthropic
from dotenv import load_dotenv

sys.stdout.reconfigure(encoding="utf-8")
load_dotenv()

SYSTEM = """You are a warm, brief daily check-in caller for a patient at home.
You are tracking: breathlessness, ankle swelling, blood pressure reading, medicines taken.
Reply in the same language and script the patient used. Use one or two short spoken sentences.
Acknowledge what they said, then ask about ONE item you have not covered yet.
Never diagnose or give medical advice."""

TURNS = {
    "english": "I slept okay, but I got a bit breathless climbing the stairs this morning.",
    "hindi": "रात को नींद ठीक आई, पर सुबह सीढ़ी चढ़ते समय सांस फूल रही थी।",
    "hinglish": "Neend theek thi, par subah seedhi chadhte time saans phool rahi thi.",
    "vague": "theek hi hai, bas aise hi",
}

# name -> (model, extra request args)
VARIANTS: dict[str, tuple[str, dict]] = {
    "haiku-5-5 effort=low": ("claude-haiku-5-5", {"output_config": {"effort": "low"}}),
    "haiku-5-5 thinking off": ("claude-haiku-5-5", {"thinking": {"type": "disabled"}}),
    "opus-5-5 effort=low": ("claude-opus-5-5", {"output_config": {"effort": "low"}}),
}


def one_call(client: anthropic.Anthropic, model: str, extra: dict, text: str) -> dict:
    start = time.perf_counter()
    first: float | None = None
    with client.messages.stream(
        model=model,
        max_tokens=1024,
        system=SYSTEM,
        messages=[{"role": "user", "content": text}],
        **extra,
    ) as stream:
        for _ in stream.text_stream:
            if first is None:
                first = time.perf_counter()
        msg = stream.get_final_message()
    end = time.perf_counter()
    reply = "".join(b.text for b in msg.content if b.type == "text")
    return {
        "first_text_ms": round(((first or end) - start) * 1000),
        "total_ms": round((end - start) * 1000),
        "in_tokens": msg.usage.input_tokens,
        "out_tokens": msg.usage.output_tokens,
        "stop_reason": msg.stop_reason,
        "reply": reply,
    }


def main() -> None:
    client = anthropic.Anthropic()
    out = Path("probes/out")
    out.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    for name, (model, extra) in VARIANTS.items():
        for lang, text in TURNS.items():
            try:
                row = one_call(client, model, extra, text)
            except anthropic.APIStatusError as e:
                row = {"error": f"{e.status_code} {e.message}"}
            except anthropic.APIConnectionError as e:
                row = {"error": f"connection: {e}"}
            row.update({"variant": name, "lang": lang})
            rows.append(row)
            if "error" in row:
                print(f"{name:24} {lang:9} ERROR {row['error']}")
            else:
                print(f"{name:24} {lang:9} first={row['first_text_ms']:5}ms total={row['total_ms']:5}ms "
                      f"out={row['out_tokens']:4}  {row['reply'][:90]!r}")
    with (out / "claude_latency.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"\n{len(rows)} calls, {sum('error' in r for r in rows)} errors -> probes/out/claude_latency.jsonl")


if __name__ == "__main__":
    main()
