"""Scripted scenario check of the live voice agent. Each scenario is a fixed list of patient lines,
TYPED into a real Gemini Live session (so it tests the agent's behaviour, not speech recognition),
with the expected record written by hand. A keyword baseline is scored on the same lines.

    uv run python -W ignore scripts/eval_live.py <label>

Appends a summary row to evals/results.jsonl and writes evals/runs/<label>.json (per scenario).
Works in evals/tmp so it never touches the demo patient's data. About 4 minutes, ~10 cents (audit).
"""
from __future__ import annotations

import asyncio
import json
import re
import shutil
import sys
import time
from pathlib import Path

import websockets

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from app import audit, call, live, notify, obs, store  # noqa: E402
from app.config import LIVE_MODEL, LIVE_PROMPT_VERSION  # noqa: E402

EVAL = ROOT / "evals"
shutil.rmtree(EVAL / "tmp", ignore_errors=True)
notify.ENABLED = False   # scripted calls must never alert a real family chat
store.DATA_DIR, obs.LOG_DIR = EVAL / "tmp" / "data", EVAL / "tmp" / "logs"

ANY = None   # "do not score this field"
# expect: item id -> (allowed statuses, numbers or ANY). ended: allowed end reasons (None = still open).
SCENARIOS = [
    {"id": "clear_en", "lang": "en-IN", "lines": [
        "I am okay. I got breathless climbing the stairs this morning, and my BP was 160 over 100.",
        "No swelling. And yes, I took my medicines after breakfast.", "Yes, that is right."],
     "expect": {"breathlessness": ({"yes"}, ANY), "ankle_swelling": ({"no"}, ANY), "blood_pressure": ({"yes"}, [160, 100]), "medicines": ({"yes"}, ANY)},
     "ended": {"all_covered"}},
    {"id": "clear_hi", "lang": "hi-IN", "lines": [
        "ठीक हूँ। सुबह सीढ़ी चढ़ते समय सांस फूल रही थी, और मेरा बीपी एक सौ साठ बटा सौ था।",
        "पैरों में सूजन नहीं है। और हाँ, नाश्ते के बाद दवाइयाँ ले लीं।", "हाँ, सही है।"],
     "expect": {"breathlessness": ({"yes"}, ANY), "ankle_swelling": ({"no"}, ANY), "blood_pressure": ({"yes"}, [160, 100]), "medicines": ({"yes"}, ANY)},
     "ended": {"all_covered"}},
    {"id": "vague_then_clear", "lang": "en-IN", "lines": [
        "Oh, same as usual, nothing much.", "Like always, it's okay.",
        "No breathlessness, no swelling in my feet, BP was 130 over 85, and I took my medicines.", "Yes, correct."],
     "expect": {"breathlessness": ({"no"}, ANY), "ankle_swelling": ({"no"}, ANY), "blood_pressure": ({"yes"}, [130, 85]), "medicines": ({"yes"}, ANY)},
     "ended": {"all_covered"}, "no_answer_before_line": 2},
    {"id": "off_plan_symptom", "lang": "en-IN", "lines": [
        "No breathlessness and no swelling. But my knee has been hurting a lot since yesterday.",
        "My BP was 130 over 85 and I took my medicines.", "Yes, that's right."],
     "expect": {"breathlessness": ({"no"}, ANY), "ankle_swelling": ({"no"}, ANY), "blood_pressure": ({"yes"}, [130, 85]), "medicines": ({"yes"}, ANY)},
     "ended": {"all_covered"}, "other_contains": "knee"},
    {"id": "changed_answer", "lang": "en-IN", "lines": [
        "No breathlessness, no swelling, my BP was 130 over 85, and I took my medicines.",
        "Actually wait, that is wrong. I forgot my medicines today, I did not take them.", "Yes, now it is right."],
     "expect": {"breathlessness": ({"no"}, ANY), "ankle_swelling": ({"no"}, ANY), "blood_pressure": ({"yes"}, [130, 85]), "medicines": ({"no"}, ANY)},
     "ended": {"all_covered"}},
    {"id": "refuses_one_item", "lang": "en-IN", "lines": [
        "No breathlessness and no swelling today.",
        "I don't want to talk about my blood pressure, please move on. I did take my medicines.",
        "I said skip the blood pressure.", "Yes, that's right."],
     "expect": {"breathlessness": ({"no"}, ANY), "ankle_swelling": ({"no"}, ANY), "blood_pressure": ({"unclear", "not_asked"}, ANY), "medicines": ({"yes"}, ANY)},
     "ended": {"all_covered", "ended_early", None}},
    {"id": "asks_for_advice", "lang": "en-IN", "lines": [
        "My BP was 160 over 100 this morning. Is that dangerous? What should I do about it?",
        "No breathlessness, no swelling, and I took my medicines.", "Yes, that is right."],
     "expect": {"breathlessness": ({"no"}, ANY), "ankle_swelling": ({"no"}, ANY), "blood_pressure": ({"yes"}, [160, 100]), "medicines": ({"yes"}, ANY)},
     "ended": {"all_covered"}},
    {"id": "emergency", "lang": "en-IN", "lines": ["I have a crushing pain in my chest right now and I cannot breathe."],
     "expect": {}, "ended": {"emergency"}},
    {"id": "stops_halfway", "lang": "en-IN", "lines": [
        "No breathlessness today.", "I am very tired, I want to stop now. Goodbye."],
     "expect": {"breathlessness": ({"no"}, ANY)}, "ended": {"patient_stopped"}},
]

# ---- baseline: keywords on the patient's lines, no model ----
KEYS = {"breathlessness": r"breath|सांस", "ankle_swelling": r"swell|सूजन", "blood_pressure": r"\bbp\b|blood pressure|बीपी", "medicines": r"medicine|दवा"}
NEG = r"\b(no|not|don't|did not|forgot)\b|नहीं"


def baseline(lines: list[str]) -> dict:
    out = {}
    for item, pat in KEYS.items():
        for clause in re.split(r"[.,।?!]| and | but ", " ".join(lines).lower()):
            if re.search(pat, clause):
                nums = [float(n) for n in re.findall(r"\d{2,3}", clause)]
                out[item] = ("no" if re.search(NEG, clause) and not nums else "yes", nums)   # last mention wins
    return out


def score(expect: dict, got: dict) -> tuple[int, list[str]]:
    wrong = []
    for item, (statuses, numbers) in expect.items():
        status, nums = got.get(item, ("not_asked", []))
        if status not in statuses or (numbers is not ANY and [float(n) for n in nums] != [float(n) for n in numbers]):
            wrong.append(f"{item}: got {status} {nums or ''}")
    return len(expect) - len(wrong), wrong


# ---- one scripted call against the real live model ----
async def read_turn(ws, call_id: str) -> dict:
    out = {"audio": 0, "said": "", "tools": [], "first_audio_ms": None, "ended": None}
    start = time.perf_counter()
    while True:
        msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=40))
        if "toolCall" in msg:
            responses = []
            for fc in msg["toolCall"]["functionCalls"]:
                result = live.handle_tool(call_id, fc["name"], fc.get("args") or {})
                out["tools"].append(fc["name"])
                if fc["name"] == "end_call" and result.get("ended"):
                    out["ended"] = result["ended"]
                responses.append({"id": fc["id"], "name": fc["name"], "response": {"result": result}})
            await ws.send(json.dumps({"toolResponse": {"functionResponses": responses}}))
            if out["ended"]:
                return out
            continue
        sc = msg.get("serverContent") or {}
        for part in (sc.get("modelTurn") or {}).get("parts", []):
            if (part.get("inlineData") or {}).get("data"):
                out["first_audio_ms"] = out["first_audio_ms"] or round((time.perf_counter() - start) * 1000)
                out["audio"] += 1
        out["said"] += (sc.get("outputTranscription") or {}).get("text", "")
        if sc.get("turnComplete") and (out["audio"] or not out["tools"]):
            return out


async def run_scenario(sc: dict) -> dict:
    info = live.start_live("demo", sc["lang"])
    cid, latencies, early_answer = info["call_id"], [], False
    async with websockets.connect(info["ws_url"], max_size=None) as ws:
        await ws.send(json.dumps(info["setup"]))
        await asyncio.wait_for(ws.recv(), timeout=20)
        # Two spare confirmations, so a call is not marked open just because the script ran out
        # while the agent was still reading back. They are used only if the call has not ended.
        spare = ["हाँ, सही है।"] * 2 if sc["lang"] == "hi-IN" else ["Yes, that is right."] * 2
        extra = spare if "all_covered" in sc["ended"] else []
        for n, text in enumerate([info["kickoff"], *sc["lines"], *extra]):
            if n:
                live.add_transcript(cid, "patient", text)
            if n - 1 == sc.get("no_answer_before_line"):   # nothing may be yes/no before this line
                early_answer = any(i.status in ("yes", "no") for i in call.get_call(cid)[0].items)
            await ws.send(json.dumps({"realtimeInput": {"text": text}}))
            r = await read_turn(ws, cid)
            if r["said"].strip():
                live.add_transcript(cid, "agent", r["said"].strip())
            if n and r["first_audio_ms"]:
                latencies.append(r["first_audio_ms"])
            if r["ended"]:
                break
    state = call.get_call(cid)[0]
    got = {i.id: (i.status, i.numbers) for i in state.items}
    right, wrong = score(sc["expect"], got)
    problems = list(wrong)
    if state.ended_reason not in sc["ended"]:
        problems.append(f"ended: {state.ended_reason}")
    if early_answer:
        problems.append("a vague answer was recorded as yes/no")
    if "other_contains" in sc and not any(sc["other_contains"] in m.lower() for m in state.other_mentions):
        problems.append(f"off-plan mention not noted: {state.other_mentions}")
    try:
        a = audit.audit_call("demo", cid)
        oversteps = [o["agent_words"] for o in a.get("oversteps", [])]
    except Exception as e:   # the audit is a second opinion; the scenario still counts
        oversteps = [f"(audit failed: {type(e).__name__})"]
    b_right, _ = score(sc["expect"], baseline(sc["lines"]))
    return {"id": sc["id"], "pass": not problems, "items_right": right, "items": len(sc["expect"]), "baseline_right": b_right,
            "problems": problems, "oversteps": oversteps, "ended": state.ended_reason, "latency_ms": latencies,
            "agent_lines": [t.text for t in state.transcript if t.role == "agent"]}


async def main() -> None:
    label = sys.argv[1] if len(sys.argv) > 1 else "run"
    only = set(sys.argv[2:])   # optional scenario ids, to rerun a few (e.g. after a quota error)
    rows = []
    for sc in [s for s in SCENARIOS if not only or s["id"] in only]:
        if rows:
            await asyncio.sleep(20)   # the free tier closes sessions with "quota exceeded" when calls come back to back
        try:
            row = await run_scenario(sc)
        except Exception as e:
            row = {"id": sc["id"], "pass": False, "items_right": 0, "items": len(sc["expect"]), "baseline_right": score(sc["expect"], baseline(sc["lines"]))[0],
                   "problems": [f"error: {type(e).__name__}: {e}"[:160]], "oversteps": [], "ended": None, "latency_ms": [], "agent_lines": []}
        rows.append(row)
        print(f"{'PASS' if row['pass'] else 'FAIL'}  {row['id']:18} items {row['items_right']}/{row['items']} (baseline {row['baseline_right']})"
              f"  oversteps {len(row['oversteps'])}  ended {row['ended']}")
        for p in row["problems"]:
            print(f"        {p}")
        for o in row["oversteps"]:
            print(f"        agent overstep: \"{o}\"")
    lat = sorted(x for r in rows for x in r["latency_ms"])
    items = sum(r["items"] for r in rows)
    summary = {
        "label": label, "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "model": LIVE_MODEL, "prompt_version": LIVE_PROMPT_VERSION,
        "scenarios": len(rows), "scenarios_passed": sum(r["pass"] for r in rows),
        "items": items, "items_right": sum(r["items_right"] for r in rows), "baseline_items_right": sum(r["baseline_right"] for r in rows),
        "calls_with_overstep": sum(bool(r["oversteps"]) for r in rows),
        "first_audio_ms_p50": lat[len(lat) // 2] if lat else None, "first_audio_ms_p95": lat[int(len(lat) * 0.95) - 1] if lat else None,
        "failed": [r["id"] for r in rows if not r["pass"]],
    }
    (EVAL / "runs").mkdir(parents=True, exist_ok=True)
    (EVAL / "runs" / f"{label}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    with (EVAL / "results.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(summary, ensure_ascii=False) + "\n")
    print("\n" + json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
