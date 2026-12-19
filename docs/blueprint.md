# Blueprint — daily check-in voice agent

Status: approved through Revision 3. Requirements: `docs/requirements.md`.

## Revision 3: ElevenLabs becomes the default voice engine (approved: "Build ElevenLabs")
Where this section and the rest of the file disagree, this section wins.

Why: the Gemini Live free tier refused sessions after about 15 calls in ten minutes ("exceeded
your current quota") and was still refusing 20 minutes later. Chaitanya already had ElevenLabs
credits, so the call moved there. Gemini stays as a second engine behind the Voice picker.

```mermaid
flowchart TD
  D[Doctor's sentence] --> PB[Claude Opus: draft plan] --> CF{Family confirms / edits} --> PLAN[(care plan)]
  B[Browser: mic + speaker] -- 1. start --> S[FastAPI server]
  PLAN --> S
  S -- 2. signed link + greeting + instructions --> B
  B <-- 3. audio both ways --> E[ElevenLabs: speech-to-text, Claude Haiku replies, voice]
  E -- 4. tool call --> B -- 5. forward --> S
  S -- 6. code applies it, says what remains or refuses an early end --> B --> E
  S --> REC[(record per call)]
  REC --> FL[Flags: code] & REP[Report: code] & MEM[3-day summary into the next call]
  REC --> AUD[After the call: Claude Opus checks record against transcript]
  FL & REP & AUD --> FAM[Family page: they decide what to share]
```

| Component | Revision 2 | Revision 3 |
|---|---|---|
| Hearing and speaking | Gemini Live | ElevenLabs Agents (default). Gemini Live selectable |
| Who writes replies | Gemini | Claude Haiku 5.5, run by ElevenLabs on our instructions |
| Greeting | Model asked to say it | Fixed first message, spoken word for word |
| Per-call instructions | In the session setup | Sent as two variables (`greeting`, `instructions`); direct overrides were refused by the service |
| Tools, record, flags, report, audit | - | Unchanged: both engines call `app/live.py handle_tool` |
| End of call | Spoken read-back, then confirm | No read-back ("it is on the screen"), one open question, goodbye. Code refuses an ending with questions left (once) and an ending before the open question is answered |

Rejected for today, with reasons: Vapi (dearest, hides the loop), Sarvam (a pipeline needing 2 to
3 hours of streaming and interruption work; strongest candidate for next week because replies
could be checked before they are spoken), paid Gemini (needed a card).

Setup inputs added later (asked for by Chaitanya; lighter forms chosen): all three paths end in the
same text box, which a person checks before the one plan builder runs.
- Dictation: Chrome speech recognition, not Whisper (free only when run locally; a large install).
- Prescription photo, camera scan or PDF: read by Claude Opus (`plan_builder.read_document`), no
  separate OCR engine. The file is not stored.
- Each plan item carries the question the agent asks.

Telegram alerts (asked for by Chaitanya): `live.end_live` calls `notify.after_call`, which sends
today's new flags from `flags.evaluate` and any emergency ending to one family chat. One-way, sent
once per flag, retried on the next call if a send fails, and never able to break a call.

Limits added by this revision: replies still cannot be screened before they are spoken; no
spoken read-back means a patient without the screen cannot catch a wrong record (numbers are
still said back at once, and the audit flags mismatches); Marathi on ElevenLabs is untested.

## Revision 2 (after the slice 1 gate): the call engine becomes Gemini Live
Status: awaiting approval. Where this section and the rest of the file disagree, this section wins.

Why: Chaitanya's spoken test failed two of the three gate conditions. The browser voices sound
robotic in Chrome and in Edge (F7), and the patient cannot interrupt the agent (F8). Both are
limits of the browser speech layer, not of the prompt.

```mermaid
flowchart TD
  B[Browser: mic + speaker] -- 1. ask for a call --> S[FastAPI server]
  S -- 2. one-use short-lived token + instructions + tools --> B
  B <-- 3. live audio both ways over WebSocket --> G[Gemini Live: gemini-live-1]
  G -- 4. tool call record_item / end_call --> B
  B -- 5. forward the tool call --> S
  S -- 6. code updates checklist, replies with what remains --> B --> G
  G -- transcripts of both sides --> B -- saved each turn --> S
  S --> REC[(record JSON)] --> FL[Flags in code] & REP[Report in code]
  REC --> AUD[After the call: Claude reads the transcript, checks the record and looks for advice given]
```

| Component | Was | Now |
|---|---|---|
| Hearing and speaking | Chrome Web Speech | Gemini Live native audio. Interruption is built in |
| Who writes replies | Claude Haiku, one call per turn | Gemini Live, from the same instructions and plan |
| How the checklist fills | Typed output of each Claude turn | Tool calls (`record_item`, `end_call`) that the browser forwards to the server; the same code applies them |
| API key safety | Key only on the server | Unchanged. The browser gets a one-use token valid for minutes |
| Advice screen | Reply checked before it is spoken | Cannot be checked first. Prompt rule, plus Claude audits the transcript after the call and marks any advice for the family |
| Emergency | Fixed line from code | Prompt rule to say a fixed line and call `end_call` with reason emergency |
| Claude's job | Every turn | Care plan from the doctor's sentence, and the after-call audit |
| Slice 1 text loop | The call | Kept as the typed, no-microphone path for scripted checks. Stated limit: those checks no longer exercise the live voice engine |

New facts from the Gemini docs (read 2026-12-18): `gemini-live-1` is on the free tier, supports
function calling, `languageCode` (en-IN, hi-IN, mr-IN) and transcripts of both sides; audio
sessions last 15 minutes; free-tier rate limits are not published.

New risks: (1) the model forgets to call `record_item`: the after-call Claude audit compares the
record to the transcript and the result is shown, not hidden. (2) Free-tier limits hit during the
demo: the typed Claude path still works. (3) Advice is spoken before any check: stated in the note.

## Data findings this design rests on
- F7. The browser's voices sound robotic to Chaitanya in both Chrome and Edge.
- F8. With browser speech the patient cannot interrupt the agent mid-sentence.
- F1. Claude Haiku 5.5 (thinking off) replies to one check-in turn in 0.9-1.5 s and matched the
  patient's language and script in 12 of 12 probe calls (`probes/out/claude_latency.jsonl`, n=4 per model).
- F2. A prompt rule alone let one advice sentence through (1 of 12).
- F3. Haiku accepted a vague answer ("theek hi hai") and moved on; Opus asked a specific follow-up.
- F4. Chrome recognised English and Marathi correctly in Chaitanya's own test (Marathi confidence
  0.86, result 99 ms after speech). Firefox failed on Marathi.
- F4b. In Firefox, the Hindi BP sentence came back word for word (confidence 0.87) but with the
  numbers as words ("एक सौ चालीस बटा नब्बे"), so the model must turn them into 140/90 and read
  them back. Marathi spoken while Hindi was selected came back garbled (0.57), so the language is
  fixed per patient in the profile, never auto-detected. One English result read "ankle are
  sore" where "swollen" may have been said: a symptom word can be misheard.
- F5. Voices are per device: this machine has Hindi and Indian-English voices, none for Marathi.
- F6. Claude has no audio input or output, so speech is a separate layer.

## Diagram
```mermaid
flowchart TD
  subgraph Setup [Setup - family, once]
    D[Doctor's sentence] --> P[Plan builder: Claude Opus 5.5, typed output]
    P --> C{Family confirms plan?}
    C -- edit --> P
    C -- yes --> PS[(plan.json)]
  end
  subgraph Call [Check-in call - patient, browser]
    M[Mic: Chrome speech-to-text] --> T[POST /turn]
    T --> CX[Context: plan + checklist + last 3 days]
    CX --> L[Turn model: Claude Haiku 5.5, typed output]
    L -- API error, 1 retry --> FB[Fixed apology line, call saved as incomplete]
    L --> G{Emergency or advice in reply?}
    G -- emergency --> E[Fixed safety line from code]
    G -- advice --> R[Replace with neutral fixed line, log it]
    G -- clean --> U[Update checklist in code]
    E --> U
    R --> U
    U --> Q{All items covered or 12 turns?}
    Q -- no --> S[Speak reply: browser voice] --> M
    Q -- yes --> F[Finish call]
  end
  F --> REC[(records/DATE.json)]
  REC --> FL[Flag rules in code] --> FAM[Family view]
  REC --> REP[Report builder in code] --> FAM
  T -. one JSON line per turn .-> LOG[(logs/turns.jsonl)]
```

## Components
| Component | Job | Choice | Why | In -> Out |
|---|---|---|---|---|
| Entry point | Serve page and API | FastAPI + one static HTML/JS page | Smallest thing that keeps the API key off the browser | HTTP |
| Speech layer | Hear and speak | Chrome Web Speech API, behind one small JS module | Free (cost was the ask); F4. Swappable for Sarvam or Gemini Live if Hindi fails | audio <-> text |
| Plan builder | Doctor text to typed plan | Claude Opus 5.5, structured output into `CarePlan` | One-off, accuracy matters more than speed; family confirms (misread plan corrupts everything) | text -> `CarePlan` |
| Orchestrator | Run the call | Fixed loop in code, one model call per turn | Steps are known: ask, record, check coverage. No open agent loop needed | turn -> reply |
| Turn model | Reply and extract in one call | Claude Haiku 5.5, thinking off, structured output `TurnResult` | F1: fastest and cheapest | context -> `TurnResult` |
| Call state | Track coverage | `CallState` held server-side by call id | Code, not the model, decides when the call is done; bounded at 12 turns | — |
| Context store | Memory across days | One JSON file per day; last 3 days summarised by code into the prompt | Few records, easy to inspect and explain; lets the agent say "yesterday you mentioned…" | records -> short text |
| Guardrails | Keep it safe | Emergency -> fixed line written in code; advice phrases -> replaced and logged; numbers read back to confirm | F2; misheard numbers are the likeliest failure | reply -> safe reply |
| Flag engine | Apply doctor's rules | Pure Python over records: `reported`, `threshold`, `missed_days` | Requirement 7: flags never come from model judgement | records -> flags |
| Report builder | Insight report | Pure Python: per symptom counts, dates, quotes, "no record" days | Every line traceable to a day and an answer | records -> report |
| Observability | Diagnose a bad call | One JSON line per turn: call id, turn, model, prompt version, tokens, ms, cost, outcome, error | A failed call must be explainable from logs | — |
| Evals | Prove it works without a mic | Scripted text conversations through the same `/turn` endpoint | Repeatable, cheap, covers the edge cases in the requirements | scenarios -> scores |

### State (`CallState`)
| Field | Written by | Meaning |
|---|---|---|
| `call_id`, `patient_id`, `date` | code at start | identity, carried into every log line |
| `items[]`: id, status (felt / not_felt / unclear / not_asked), value, quote | code, from `TurnResult` | the checklist |
| `other_mentions[]` | code, from `TurnResult` | symptoms outside the plan, in the patient's words |
| `turns`, `vague_probes` | code | loop bounds: 12 turns; one extra probe per vague answer |
| `emergency`, `complete` | code | outcome markers saved with the record |

## Alternative rejected
A speech-to-speech model (Gemini Live) or a hosted voice platform (Vapi) running the whole call.
- Quality: more natural, handles interruption. Latency: better.
- Cost: Gemini free tier has unpublished limits; Vapi is the dearest option.
- Complexity and control: the conversation loop sits inside the provider, so per-turn checklist
  tracking, the advice screen and a step-by-step explanation all get harder.
Rejected because cost and being able to explain and change every step matter more here than polish.

## Feeling conversational on the Claude route
- Hands-free turns: one tap starts the call; after the agent finishes speaking, the mic reopens by
  itself. No button per turn.
- Short spoken replies (one or two sentences), an acknowledgement of what was said before the next
  question, and a reference to earlier days where relevant.
- A "listening / thinking / speaking" indicator so a 1-2 s gap does not feel like a failure.
- Not included: interrupting the agent mid-sentence. The browser hears its own voice through the
  speakers, so this is unreliable without headphones. Stretch item.

## Additions agreed after the first draft
- Spoken recap before the call ends, so the patient can correct what was noted.
- Opening disclosure (automated, not a doctor, shared with family) and an open closing question.
- Recognition confidence stored per answer; low-confidence answers are marked "check this".
- Stated limit: Chrome's speech recognition sends audio to Google for transcription.

## Memory layer (context store)
Three tiers, each with one writer. Nothing is retrieved by similarity; lookups are by date.
| Tier | Holds | Written by | Goes into the prompt as |
|---|---|---|---|
| Profile | name, language, how to address them, care plan | family, at setup | the plan and a 2-line header |
| Daily record | per item: status, value, the patient's quote, confidence; other mentions; flags; transcript; complete or not | code, at end of call | not sent whole |
| Recent summary | last 3 days, only what was notable (felt, unclear, values, other mentions) | code, rebuilt at call start | about one line per day, capped near 150 tokens (to be counted, not guessed) |
Not stored: audio, anything the model inferred that the patient did not say. Logs hold ids and
numbers only, never transcript text.

## Techniques considered and not used
- **Query rewriting as a separate step:** the turn model already normalises what was heard (number
  words to 140/90) in the same call. The raw words are always kept, and an unsure symptom word is
  confirmed with the patient, never silently corrected.
- **Speculative decoding:** an inference-server technique; not available when calling a hosted API.
- **RAG / vector retrieval:** the history is a few kilobytes of structured records looked up by
  date. Worth revisiting with months of free-text history per patient.

## Fallback: Gemini Live as the call engine
Kept as a designed-in fallback, not built now. The seam is the end of a call: any call engine must
hand over a transcript and per-item updates, and everything after that (record, flags, report,
family view, plan) is unchanged.
- What a switch replaces: the speech layer AND the turn loop, because a speech-to-speech model
  writes its own replies. It is not only a voice swap.
- What it costs: an estimated 60-90 minutes, a Gemini key, and a weaker advice screen (replies are
  spoken as they are generated, so they cannot be checked first).
- Decision gate: right after slice 1, when Chaitanya holds a real call in English and Hindi.
  Switch if the gap between turns is regularly above about 2.5 s, the Hindi voice is hard to
  follow, or turn-taking keeps misfiring. Otherwise stay on Claude.

## Scope
- **Built now:** setup with plan confirmation, the call loop in English and Hindi, daily record,
  flags, report, family view, logs, scripted evals, seeded demo history (labelled synthetic).
- **Stubbed:** cadence is a setting only; one patient; Marathi is listen-only unless a voice exists.
- **Design note only:** phone calls for no-data users, scheduling, login, hosting, SMS flag to family.
- **Design note only, for real patients:** hospital records and reports as context. That needs
  consent capture, encryption at rest, retention and deletion rules, and data agreements with the
  model and speech providers (a business associate agreement where US health law applies; India's
  data protection law otherwise). The demo uses synthetic history and one consenting tester, and
  the profile carries only what the family types in.

## Risks and how we catch them
1. **Speech misheard, especially numbers and older voices.** Read-back confirmation, transcript
   shown on screen, `unclear` status. Caught by: Chaitanya's Chrome test and the real tester.
2. **Advice or diagnosis slips into a reply.** Screen in code plus an eval scenario that tries to
   draw advice out. Known limit: a phrase screen is not complete.
3. **Voice or recognition missing on the tester's device.** Check at call start and show a clear
   message. Chrome only; stated in the README.

## Spec coverage
| Must-have | Delivered by |
|---|---|
| Real spoken conversation | Speech layer + orchestrator + turn model |
| Useful action at the end | Daily record, flag engine, report builder |
| Someone else has tried it | Tester session, captured in the video and the note |
| Plan from doctor's words | Plan builder + confirm step |
| Flags decided in code | Flag engine |
| Traceable report | Report builder |
