"""Flags are decided here, in plain code, from the rules the doctor set. No model is involved."""
from __future__ import annotations

from datetime import date, timedelta

from pydantic import BaseModel

from app.schemas import CallState, CarePlan, ItemState


class Flag(BaseModel):
    date: str
    item_id: str
    label: str
    rule: str      # the rule in words, so the family sees why it fired
    detail: str    # what was recorded
    call_id: str


def by_day(records: list[CallState]) -> dict[str, CallState]:
    """One record per day: the latest call that day in which anything was answered."""
    days: dict[str, CallState] = {}
    for r in sorted(records, key=lambda r: r.started_at):
        answered = any(i.status != "not_asked" for i in r.items)
        if answered or r.date not in days:
            days[r.date] = r
    return days


def _item(record: CallState, item_id: str) -> ItemState | None:
    return next((i for i in record.items if i.id == item_id), None)


def evaluate(plan: CarePlan, records: list[CallState]) -> list[Flag]:
    days = by_day(records)
    flags: list[Flag] = []
    for item in plan.items:
        rule = item.flag
        if rule is None:
            continue
        for day in sorted(days):
            rec = days[day]
            st = _item(rec, item.id)
            if st is None:
                continue
            if rule.kind == "if_yes" and st.status == "yes":
                flags.append(Flag(date=day, item_id=item.id, label=item.label, call_id=rec.call_id,
                                  rule="flag whenever reported", detail=f'said: "{st.quote}"'))
            elif rule.kind == "above" and st.numbers:
                over = [n > lim for n, lim in zip(st.numbers, rule.limits)]
                if any(over):
                    fmt = lambda xs: "/".join(f"{x:g}" for x in xs)
                    flags.append(Flag(date=day, item_id=item.id, label=item.label, call_id=rec.call_id,
                                      rule=f"flag above {fmt(rule.limits)}", detail=f"reading {fmt(st.numbers)}"))
            elif rule.kind == "rise" and st.numbers and rule.limits:
                # Compare today's reading with the lowest one in the window before it (weight gain).
                start = (date.fromisoformat(day) - timedelta(days=rule.days)).isoformat()
                earlier = [(d, s.numbers[0]) for d in days if start <= d < day
                           for s in [_item(days[d], item.id)] if s and s.numbers]
                if earlier:
                    low_day, low = min(earlier, key=lambda x: x[1])
                    gain = round(st.numbers[0] - low, 2)
                    if gain > rule.limits[0]:
                        flags.append(Flag(date=day, item_id=item.id, label=item.label, call_id=rec.call_id,
                                          rule=f"flag a rise of more than {rule.limits[0]:g} within {rule.days} days",
                                          detail=f"reading {st.numbers[0]:g}, up {gain:g} from {low:g} on {low_day[5:]}"))
            elif rule.kind == "if_no_days" and st.status == "no":
                streak, d = 0, date.fromisoformat(day)
                while True:   # count back over consecutive calendar days answered "no"
                    prev = days.get(d.isoformat())
                    prev_item = _item(prev, item.id) if prev else None
                    if prev_item is None or prev_item.status != "no":
                        break
                    streak, d = streak + 1, d - timedelta(days=1)
                if streak >= rule.days:
                    flags.append(Flag(date=day, item_id=item.id, label=item.label, call_id=rec.call_id,
                                      rule=f"flag when 'no' for {rule.days} days running",
                                      detail=f"'no' for {streak} days running"))
    return sorted(flags, key=lambda f: (f.date, f.item_id), reverse=True)
