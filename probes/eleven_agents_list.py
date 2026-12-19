"""List the agents in the ElevenLabs account and mark which ones this project uses. Read-only.

    uv run python probes/eleven_agents_list.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import eleven  # noqa: E402

path = eleven._agents_file()
ours = {v["id"] if isinstance(v, dict) else v: k for k, v in (json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}).items()}
for a in eleven._request("GET", "/agents", params={"page_size": 50}).get("agents", []):
    print(f"{a.get('agent_id')}  {a.get('name'):14}  {'in use: ' + ours[a['agent_id']] if a.get('agent_id') in ours else 'NOT used by this project'}")
