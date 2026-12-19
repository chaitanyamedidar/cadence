"""Print the parts of our ElevenLabs agent's stored settings that matter. No secrets are printed.

    uv run python probes/eleven_agent_show.py [en-IN]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

from app import eleven  # noqa: E402

lang = sys.argv[1] if len(sys.argv) > 1 else "en-IN"
agent = eleven._request("GET", f"/agents/{eleven.ensure_agent(lang)}")
cc, ps = agent.get("conversation_config", {}), agent.get("platform_settings", {})
prompt = cc.get("agent", {}).get("prompt", {})
print("name:", agent.get("name"), "| language:", cc.get("agent", {}).get("language"))
print("llm:", prompt.get("llm"), "| tools:", [t.get("name") for t in prompt.get("tools", [])], "| tool_ids:", prompt.get("tool_ids"))
print("tts:", {k: cc.get("tts", {}).get(k) for k in ("model_id", "voice_id", "agent_output_audio_format")})
print("client_events:", cc.get("conversation", {}).get("client_events"))
print("overrides:", json.dumps(ps.get("overrides"), indent=1)[:1500])
