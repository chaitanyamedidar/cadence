"""The only place that talks to Claude. Timeout, bounded retries, and one typed error to route on."""
from __future__ import annotations

import time
from functools import lru_cache

import anthropic
from dotenv import load_dotenv

from app.config import LLM_MAX_RETRIES, LLM_TIMEOUT_S, TURN_MODEL
from app.obs import cost_usd
from app.schemas import TurnResult

load_dotenv()


class LLMError(Exception):
    def __init__(self, kind: str, detail: str = "") -> None:
        super().__init__(f"{kind}: {detail}")
        self.kind = kind


@lru_cache(maxsize=1)
def _client() -> anthropic.Anthropic:
    return anthropic.Anthropic(timeout=LLM_TIMEOUT_S, max_retries=LLM_MAX_RETRIES)


def run_turn(system: str, messages: list[dict]) -> tuple[TurnResult, dict]:
    """One conversational turn. Returns the typed result and the numbers for the log."""
    start = time.perf_counter()
    try:
        resp = _client().messages.parse(
            model=TURN_MODEL,
            max_tokens=700,
            thinking={"type": "disabled"},   # measured faster, and it kept the rules (blueprint F1)
            system=system,
            messages=messages,
            output_format=TurnResult,
        )
    except anthropic.RateLimitError as e:
        raise LLMError("rate_limit", str(e)) from e
    except anthropic.APIStatusError as e:
        raise LLMError(f"http_{e.status_code}", e.message) from e
    except anthropic.APIConnectionError as e:   # includes timeouts
        raise LLMError("connection", str(e)) from e
    if resp.stop_reason != "end_turn" or resp.parsed_output is None:
        raise LLMError("bad_output", f"stop_reason={resp.stop_reason}")
    meta = {
        "model": TURN_MODEL,
        "latency_ms": round((time.perf_counter() - start) * 1000),
        "in_tokens": resp.usage.input_tokens,
        "out_tokens": resp.usage.output_tokens,
        "cost_usd": cost_usd(TURN_MODEL, resp.usage.input_tokens, resp.usage.output_tokens),
    }
    return resp.parsed_output, meta
