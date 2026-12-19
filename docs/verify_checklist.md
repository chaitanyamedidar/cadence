# Final check against the spec (2026-12-18)

Met = shown by a run in this session. "Chaitanya" = he checked it by hand and said so.

## Must-haves

| Item | Status | Evidence |
|---|---|---|
| A real spoken conversation | Met | Chaitanya's spoken calls on Gemini ("All four worked") and on ElevenLabs ("Ending works") |
| Does something useful at the end | Met | Record per call, flags, family page, copyable summary: `/family.html`; 8 flag/report tests |
| One other person has tried it | **Missing** | No tester session yet. This is the only unmet must-have |

## Deliverables

| Item | Status | Evidence |
|---|---|---|
| Video under 5 minutes, or live link | **Missing** | Outline in `docs/note_draft.md`. Needs the tester |
| Code, prompts, configs | Partial | All in this folder. Not a git repo yet; nothing committed |
| Short note in his own words | Partial | Draft in `docs/note_draft.md`; the tester section is his to write |

## Acceptance checks from `docs/requirements.md`

| Check | Status | Evidence |
|---|---|---|
| Doctor's sentence becomes a typed plan with the BP threshold | Met | `scripts/try_plan.py`: `above limits=[150.0, 95.0]`; Chaitanya ok'd slice 3 |
| English and Hindi spoken check-in covers every item | Met | Typed probes on both engines; spoken by Chaitanya |
| BP 160/100 flags, 130/85 does not | Met | `tests/test_flags_report.py` (also 150/95 exactly does not) |
| 7-day report counts match records; missing days say "no record" | Met | Same test file; family page shows 12-14 as "no record" |
| A dropped connection leaves a partial record | Partial | Every tool call saves at once (tested). Not tested by pulling the network during an ElevenLabs call |
| Another person completes a check-in unaided | **Missing** | No tester yet |

## Edge cases the requirements name

| Case | Status | What happened |
|---|---|---|
| Vague answer | Met | Scripted scenario: nothing recorded as yes/no until a clear answer (Gemini) |
| Off-plan symptom | Met on v1 | "knee" noted under Also mentioned (Gemini v1). Not re-measured after the prompt changes |
| Changed answer | Met | Scripted scenario: medicines corrected to "no" |
| Misheard number | Partial | Agent says numbers back; audit catches a mismatch (made-up case). No spoken-number test |
| Stops halfway | Met | Scripted: ended `patient_stopped`, partial record kept |
| Service failure | Met | Gemini quota error shown on the page; missing ElevenLabs key gives a clear message |
| Ambiguous doctor sentence | Met | "sugar gets high": no alert set, "please check" note |
| Emergency | Met on v1 | Fixed line, ended `emergency` (Gemini v1). Not re-run on ElevenLabs |

## Gaps, ranked by what they put at risk

1. **No tester, no video.** Two of three must-haves' evidence and one deliverable. Nothing else matters as much.
2. **Scenario check not re-run on ElevenLabs or on the final prompt (v3).** Emergency, off-plan and refusal behaviour are unmeasured on the engine now in use.
3. **Marathi untested on ElevenLabs.** Matters if the tester speaks Marathi.
4. **Not a git repo.** "Clone and run" cannot be shown until it is one.
5. **Time: about 7 h against the spec's 6 h.** Say so in the note.
6. **One unused agent** (`checkin-en`, id ending `0558`) in the ElevenLabs account, created by a test that has since been fixed.
