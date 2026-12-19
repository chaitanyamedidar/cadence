"""One JSON line per event. Ids and numbers only: no patient words in the logs."""
from __future__ import annotations

import json
from datetime import datetime

from app.config import LOG_DIR, PRICES


def cost_usd(model: str, in_tokens: int, out_tokens: int) -> float:
    price_in, price_out = PRICES[model]
    return round((in_tokens * price_in + out_tokens * price_out) / 1_000_000, 6)


def log_event(event: dict) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    row = {"ts": datetime.now().isoformat(timespec="milliseconds"), **event}
    with (LOG_DIR / "turns.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
