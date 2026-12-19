"""Probe: does our Gemini Live setup work end to end, without a microphone?

Mints a token the way the browser flow does, opens the raw WebSocket, sends our real setup
message, then types two patient lines and answers the tool calls through app.live.handle_tool.

    uv run python probes/gemini_live_probe.py [en-IN|hi-IN|mr-IN]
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

from app import live  # noqa: E402

LINES = {
    "en-IN": ["I am okay. I got breathless climbing the stairs this morning, and my BP was 160 over 100.",
              "No swelling. And yes, I took my medicines after breakfast.",
              "Yes, that is right."],
    "hi-IN": ["ठीक हूँ। सुबह सीढ़ी चढ़ते समय सांस फूल रही थी, और मेरा बीपी एक सौ साठ बटा सौ था।",
              "पैरों में सूजन नहीं है। और हाँ, नाश्ते के बाद दवाइयाँ ले लीं।",
              "हाँ, सही है।"],
}


async def read_turn(ws, call_id: str) -> dict:
    """Read until the model finishes its turn. Answers tool calls on the way."""
    out = {"audio_bytes": 0, "said": "", "tools": [], "first_audio_ms": None, "ended": None}
    start = time.perf_counter()
    while True:
        raw = await asyncio.wait_for(ws.recv(), timeout=40)
        msg = json.loads(raw)
        if "toolCall" in msg:
            responses = []
            for fc in msg["toolCall"]["functionCalls"]:
                result = live.handle_tool(call_id, fc["name"], fc.get("args") or {})
                out["tools"].append((fc["name"], fc.get("args"), result))
                if fc["name"] == "end_call":
                    out["ended"] = result.get("ended")
                responses.append({"id": fc["id"], "name": fc["name"], "response": {"result": result}})
            await ws.send(json.dumps({"toolResponse": {"functionResponses": responses}}))
            if out["ended"]:
                return out
            continue
        sc = msg.get("serverContent")
        if not sc:
            other = [k for k in msg if k not in ("usageMetadata",)]
            if other:
                print(f"   (message keys: {other})")
            continue
        for part in (sc.get("modelTurn") or {}).get("parts", []):
            data = (part.get("inlineData") or {}).get("data")
            if data:
                if out["first_audio_ms"] is None:
                    out["first_audio_ms"] = round((time.perf_counter() - start) * 1000)
                out["audio_bytes"] += len(data) * 3 // 4
        out["said"] += (sc.get("outputTranscription") or {}).get("text", "")
        # After a tool call the model speaks in a follow-up turn, so a silent turnComplete that
        # only carried tool calls is not the end of its reply. Keep reading until it has spoken.
        if sc.get("turnComplete") and (out["audio_bytes"] or not out["tools"]):
            return out


async def main() -> None:
    lang = sys.argv[1] if len(sys.argv) > 1 else "en-IN"
    info = live.start_live("demo", lang)
    call_id = info["call_id"]
    async with websockets.connect(info["ws_url"], max_size=None) as ws:
        await ws.send(json.dumps(info["setup"]))
        first = json.loads(await asyncio.wait_for(ws.recv(), timeout=20))
        print(f"setup reply keys: {list(first)}")

        async def say(text: str) -> dict:
            if text != info["kickoff"]:
                live.add_transcript(call_id, "patient", text)   # the browser does this from the live transcript
            await ws.send(json.dumps({"realtimeInput": {"text": text}}))
            return await read_turn(ws, call_id)

        steps = [("(kickoff)", info["kickoff"])] + [(l, l) for l in LINES[lang]]
        for shown, text in steps:
            print(f"\nPATIENT: {shown}")
            r = await say(text)
            print(f"AGENT ({r['first_audio_ms']} ms to first audio, {r['audio_bytes'] // 48000} s of audio): {r['said'].strip()}")
            for name, args, result in r["tools"]:
                print(f"   TOOL {name}({json.dumps(args, ensure_ascii=False)}) -> {json.dumps(result, ensure_ascii=False)[:110]}")
            if r["ended"]:
                break

    state, _ = live.call.get_call(call_id)
    print("\n--- record ---")
    for i in state.items:
        print(f"{i.id:16} {i.status:10} {i.numbers or ''}  \"{i.quote}\"")
    print(f"other mentions: {state.other_mentions}\nended: {state.ended_reason}  complete: {state.complete}")


if __name__ == "__main__":
    asyncio.run(main())
