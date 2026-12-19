"""Probe: one typed check-in through ElevenLabs, without a microphone. Uses real credits
(about one minute of agent time). Creates the agent for that language if it does not exist yet.

    uv run python probes/eleven_probe.py [en-IN|hi-IN|mr-IN]
"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

import websockets

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

from app import call, eleven, live  # noqa: E402

LINES = {
    "en-IN": ["I am okay. I got breathless climbing the stairs this morning, and my BP was 160 over 100.",
              "No swelling. And yes, I took my medicines after breakfast.", "No, nothing else."],
    "hi-IN": ["ठीक हूँ। सुबह सीढ़ी चढ़ते समय सांस फूल रही थी, और मेरा बीपी एक सौ साठ बटा सौ था।",
              "पैरों में सूजन नहीं है। और हाँ, नाश्ते के बाद दवाइयाँ ले लीं।", "नहीं, और कुछ नहीं।"],
    "mr-IN": ["ठीक आहे. सकाळी जिना चढताना दम लागला, आणि माझा बीपी एकशे साठ बाय शंभर होता.",
              "पायांना सूज नाही. आणि हो, नाश्त्यानंतर औषधं घेतली.", "नाही, आणखी काही नाही."],
}


async def read_turn(ws, call_id: str, quiet_s: float = 3.0) -> dict:
    """Read until the agent has spoken and then gone quiet. Answers tool calls and pings on the way."""
    out = {"said": [], "tools": [], "audio_chunks": 0, "first_audio_ms": None, "ended": None, "other": set()}
    start = last = time.perf_counter()
    while True:
        now = time.perf_counter()
        spoke = out["said"] or out["ended"]
        # Pings keep arriving, so "quiet" means no audio, text or tool call for quiet_s seconds.
        if (spoke and now - last > quiet_s) or now - start > 45:
            return out
        try:
            msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=1.0))
        except asyncio.TimeoutError:
            continue
        kind = msg.get("type")
        if kind == "ping":
            await ws.send(json.dumps({"type": "pong", "event_id": msg["ping_event"]["event_id"]}))
            continue
        last = time.perf_counter()
        if kind == "audio":
            out["first_audio_ms"] = out["first_audio_ms"] or round((time.perf_counter() - start) * 1000)
            out["audio_chunks"] += 1
        elif kind == "agent_response":
            text = msg["agent_response_event"]["agent_response"].strip()
            out["said"].append(text)
            live.add_transcript(call_id, "agent", text)
        elif kind == "client_tool_call":
            c = msg["client_tool_call"]
            result = live.handle_tool(call_id, c["tool_name"], c.get("parameters") or {})
            out["tools"].append((c["tool_name"], c.get("parameters"), result))
            out["ended"] = result.get("ended") or out["ended"]
            await ws.send(json.dumps({"type": "client_tool_result", "tool_call_id": c["tool_call_id"],
                                      "result": json.dumps(result), "is_error": False}))
        elif kind not in ("user_transcript",):
            out["other"].add(kind)


async def main() -> None:
    lang = sys.argv[1] if len(sys.argv) > 1 else "en-IN"
    info = eleven.start("demo", lang)
    cid = info["call_id"]
    async with websockets.connect(info["ws_url"], max_size=None) as ws:
        await ws.send(json.dumps(info["init"]))
        meta = json.loads(await asyncio.wait_for(ws.recv(), timeout=20))
        print("first message:", json.dumps(meta, ensure_ascii=False)[:300])
        for n, text in enumerate([None, *LINES[lang]]):
            if text:
                live.add_transcript(cid, "patient", text)
                await ws.send(json.dumps({"type": "user_message", "text": text}))
            print(f"\nPATIENT: {text or '(call connects)'}")
            r = await read_turn(ws, cid)
            print(f"AGENT ({r['first_audio_ms']} ms to first audio, {r['audio_chunks']} audio chunks): {' | '.join(r['said'])}")
            for name, args, result in r["tools"]:
                print(f"   TOOL {name}({json.dumps(args, ensure_ascii=False)}) -> {json.dumps(result, ensure_ascii=False)[:110]}")
            if r["other"]:
                print(f"   (other message types: {sorted(r['other'])})")
            if r["ended"]:
                break
    state = call.get_call(cid)[0]
    print("\n--- record ---")
    for i in state.items:
        print(f"{i.id:16} {i.status:10} {i.numbers or ''}  \"{i.quote}\"")
    print(f"other mentions: {state.other_mentions}\nended: {state.ended_reason}  complete: {state.complete}")


if __name__ == "__main__":
    asyncio.run(main())
