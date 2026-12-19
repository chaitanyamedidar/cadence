# Progress

Project: daily check-in voice agent for patients at home (Comsync FDE intern task, Option 1).
Time: budget 6 h; about 6 h of building (session logs, pauses over 20 min left out), spread over 18 Dec 5:30 pm to 19 Dec 6:30 am with long breaks. Stated in `docs/note.md`.
State on 2026-12-20: built, committed and pushed. Repo `chaitanyamedidar/cadence` (private), branch `main`, 13 commits.

## Done (with evidence)
- Voice call on ElevenLabs (Claude Haiku replies), Gemini Live as backup. Fixed workflow, three tools,
  code owns the checklist. Real spoken calls in English, Hindi and Marathi by Chaitanya, his mother, his sister.
- Setup: typed, dictated or scanned prescription to a typed plan, clarifying questions, human approval.
  Saving a plan keeps the id of an item whose label is unchanged (`store.keep_ids`).
- Rules in code (`app/flags.py`), including `rise` (up by X within N days). Family view with BP and
  weight charts, doctor report, after-call audit.
- Telegram alerts; report to Telegram as PDF (`app/pdf.py`, headless Edge or Chrome) with text fallback;
  Settings page (check-in frequency as a "due" line, report never / when flagged / every call).
- Demo: researched heart failure profile, 6 items, 5 made-up days (`scripts/seed_demo.py`).
- `uv run pytest -q` gives 49 passed. Docs: `README.md`, `docs/note.md`, `docs/prompts.md`.
- Video recorded by Chaitanya; Loom link and image are in the README.

## Open
1. README line 6 says the agent "phones a patient". It does not; the call starts from a web page.
2. `docs/note.md`: confirm which call the "not sure, then no" medicines correction happened in
   (a Marathi call on 19 Dec is recorded missed, a Hindi one taken).
3. Add the reviewer as collaborator on the private repo; check the Loom link opens when signed out.
4. Not proven by a run: a real report send to Telegram, the automatic send after a call, the scenario
   eval on ElevenLabs and prompt `live-v3`, Setup's camera capture.
5. Palette: two are switchable through the temporary `web/theme.js`; none chosen.
6. Unused ElevenLabs agent `checkin-en` (id ending 0558) still exists; deleting it needs his say-so.
7. Older versions of this file and `verify_checklist.md` in history still mention the path
   `docs/note_draft.md` (the file itself is gone from history).
8. `docs/verify_checklist.md` predates the last day's work. EXPLAIN-mode walkthrough not done.

## Notes for the next session
- Server: `uv run uvicorn app.main:app --host 127.0.0.1 --port 8000`. No auto-reload: restart by hand
  after Python changes (that cuts any call in progress); static files need Ctrl+Shift+R.
- Saving a plan in Setup replaces the demo plan; `uv run python scripts/seed_demo.py` restores it,
  and `--archive-calls` also moves real test calls into `records_archive/`.
- Each ElevenLabs call spends credits; Gemini's free tier ran out on 18 Dec. Ask before running several.
- Tests must never reach real services (`tests/conftest.py` blocks Telegram, `test_eleven.py` the key).
- `.env`, `data/`, `logs/`, PDFs, `AGENTS.md` and `.claude/` are ignored and must stay out of git.
