# Progress

Project: daily check-in voice agent for patients at home (Comsync FDE intern task, Option 1).
Budget: 6 hours. Used: about 6 h of building, spread over a longer evening and night with breaks (see docs/note.md).
2026-12-19: demo is now a researched heart failure profile (6 items, weight in). New rule `rise` (up by X within N days) in app/flags.py; BP and weight charts on Family view and doctor report; Setup table fits without sideways scroll; 44 tests pass. Earlier test calls moved to data/patients/demo/records_archive. Open: palette choice, Telegram PDF + settings, tester session and video.
2026-12-19 (later): Settings page (check-in frequency as a 'due' line, report to Telegram never / when flagged / every call, PDF or text) and 'Send to Telegram' on the Family view. PDF = headless Edge/Chrome printing the report page (app/pdf.py), text fallback. 48 tests pass; PDF made for real (2 pages); no real Telegram send of a report yet.

## Done (with evidence)
- Requirements `docs/requirements.md`; blueprint `docs/blueprint.md` (Revision 3 approved).
- Voice call: ElevenLabs + Claude Haiku (default), Gemini Live (second). `app/eleven.py`,
  `app/live.py`, `web/live.js`. Chaitanya verified spoken calls on both; latest: "Ending works".
- Flags, report, family page, seeded synthetic history (slice 2, ok'd).
- Care plan from doctor's sentence + family confirm (slice 3, ok'd).
- After-call audit, 5/5 hand-labelled cases (slice 4, ok'd).
- Scripted eval, 1 ITERATE round: `evals/results.jsonl` (v1 8/9, v2 6/9 with 3 quota errors).
- Setup page: dictation (Chrome speech), prescription photo/scan/PDF read by Claude, a question per
  item, plan cards. `scripts/try_read.py` on a made-up sample: 5 items, BP above 150/95. NOT yet
  checked by Chaitanya (mic, camera and file picker need his hands).
- Family page: formatted doctor report, Save as PDF, share as text. Voice picker renamed.
- Telegram alerts (`app/notify.py`, hook in `live.end_live`): bot linked to Chaitanya's chat
  (`data/telegram.json`); he confirmed the test message arrived. An alert from a real call is not
  yet seen.
- Setup: clarifying questions for what the note left out (typed answers fill the row, no second
  model call), number boxes per field, "Edit this plan". Tried on a vague note: 3 questions.
- `uv run pytest -q` -> 42 passed.
- WRAP drafts: `README.md`, `docs/note_draft.md`, `docs/verify_checklist.md`, `.env.example`.

## Not done (see docs/verify_checklist.md)
1. Tester session (a person other than Chaitanya) and the video. Only unmet must-have.
2. Scenario check on ElevenLabs / prompt live-v3 (would spend credits; not run).
3. Marathi on ElevenLabs. 4. git init, private repo. 5. EXPLAIN mode walkthrough.

## Open decisions
- Asked for, not built (verdicts given 2026-12-19): send report to Telegram as PDF, and a settings
  section (how often to call, report every call or only on flags, PDF or text).
- ITERATE round 1 (no worry/relief wording): recommended keep; Chaitanya has not said keep or revert.
- Delete the unused ElevenLabs agent `checkin-en` (id ending 0558)? Needs his say-so.
- Camera photo of BP monitor: verdict Adapt, deferred to "next week" in the note.

## Notes for the next session
- Server: `uv run uvicorn app.main:app --host 127.0.0.1 --port 8000` (no auto-reload: it hung;
  restart by hand after code changes, and that interrupts any call in progress).
- Gemini free quota was exhausted on 2026-12-18; do not run `scripts/eval_live.py` casually.
- Each ElevenLabs probe call costs about a minute of his credits. Ask before running several.
- `.env` holds ANTHROPIC, GEMINI and ELEVENLABS keys. Never print values. Nothing committed.
- Tests must not reach real services: `tests/test_eleven.py` blocks the key on purpose.
