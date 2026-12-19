# Daily check-in voice agent
<img width="1014" height="610" alt="Recording 2026-12-19 061055" src="https://github.com/user-attachments/assets/21e3349c-44b8-4698-a7cc-873f995c8ec2" />

Full Video : https://www.loom.com/share/ebe3e5060799403fb4cf94090ad71499

A voice agent that phones a patient at home once a day, asks the few things their doctor said to
watch, and keeps a record the family can act on.

It is for people with slow-moving conditions (heart failure, high blood pressure) who are looked
after by family, not a nurse. The agent **records and flags. It never diagnoses or advises, and it
is not an emergency service.**

## What it does

1. **Setup.** The family types or dictates what the doctor said, or reads it off a prescription
   (a photo, a camera scan or a PDF). An example of a doctor's note: ("flag BP above 150/95, tell me if she misses
   medicines two days running"). Claude turns that into a typed checklist: what to track, the
   question the agent asks, and the alert rule. Where the note leaves something out
   ("tell me if his sugar gets high"), the page asks for it and never guesses a number. The
   family checks and edits every field. Nothing is saved until they confirm.
2. **The call.** A spoken conversation in English or Hindi (Marathi is wired but untested on the
   default voice). You can interrupt it. Each answer is saved the moment it is given.
3. **Flags.** Plain Python applies the doctor's rules. No model decides what is worth an alert.
4. **Family page.** Flags, a day-by-day grid, the patient's own words on hover, and a plain-text
   summary the family can copy to the doctor if they choose.
5. **Telegram alert (optional).** When a call ends and one of the doctor's rules fired that day,
   code sends the family one short message. It also sends one if a call ended as an emergency.
6. **Second check.** After each call a second model compares the record with the transcript and
   lists anything worth a second look, including advice the agent should not have given.

## Setup

Needs Python 3.13 and [uv](https://docs.astral.sh/uv/). Use Chrome.

```powershell
Copy-Item .env.example .env
```

Fill in `.env`:

| Key | Used for | Needed |
|---|---|---|
| `ANTHROPIC_API_KEY` | Care plan from the doctor's note; after-call check | yes |
| `ELEVENLABS_API_KEY` | The voice call (default engine). Needs Agents access | yes |
| `GEMINI_API_KEY` | Second voice engine | optional |
| `TELEGRAM_BOT_TOKEN` | Alerts to the family. Make a bot with @BotFather, message it once from the family's Telegram, then run `uv run python scripts/telegram_link.py` | optional |

## Run

```powershell
uv run python scripts/seed_demo.py
```

```powershell
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/`. The first command writes five days of **made-up** history for the
demo patient so the family page has something to show; the page labels it as demo data.

- `/` the call. Pick a language, press Start call, allow the microphone. Headphones help.
- `/family.html` flags, grid, summary.
- `/setup.html` turn a doctor's sentence into a plan.
- `/settings.html` how often a check-in is due, and whether the report also goes to the family's
  Telegram chat (never, on flagged days, or after every call) as a PDF or as text.

The first call in each language creates one agent in your ElevenLabs account (`checkin-en`,
`checkin-hi`). Their ids are kept in `data/elevenlabs_agents.json`.

## Checks

```powershell
uv run pytest -q
```

42 tests, no network, no keys needed. These cost money or credits, so run them deliberately:

| Command | What it checks | Cost |
|---|---|---|
| `uv run python scripts/try_plan.py` | A clear and a vague doctor's note | about 2 cents |
| `uv run python scripts/try_read.py evals/samples/prescription.png` | Reading a made-up prescription, then drafting a plan | about 3 cents |
| `uv run python scripts/try_audit.py` | The after-call check on 5 hand-labelled made-up calls | about 5 cents |
| `uv run python probes/eleven_probe.py en-IN` | One typed call through ElevenLabs | about 1 minute of credits |
| `uv run python -W ignore scripts/eval_live.py <label>` | 9 scripted scenarios on Gemini Live | free tier, and it exhausts it |

Results so far are in `evals/results.jsonl`.

## How it is put together

| File | Job |
|---|---|
| `app/plan_builder.py` | Doctor's sentence to a draft plan (Claude Opus 5.5), checked in code |
| `app/eleven.py` | ElevenLabs engine: agent, signed link, per-call instructions |
| `app/live.py` | The agent's instructions, the three tools, and the rules code enforces on them. Also the Gemini engine |
| `app/call.py` | Call state, the checklist, fixed lines (greeting, emergency) |
| `app/flags.py`, `app/report.py` | Flags, the report, and the 3-day summary fed into the next call |
| `app/audit.py` | After-call check of the record against the transcript |
| `app/store.py`, `app/obs.py` | JSON files per patient; one log line per step in `logs/turns.jsonl` |
| `web/live.js` | Microphone, playback, interruption, and an adapter per voice service |

The browser talks to the voice service directly with a short-lived link, so no API key ever
reaches the browser. The voice model can only call three tools; our code owns the record and
decides when a call may end. Design and the choices behind it: `docs/blueprint.md`.

## Known limits

Most of these are cuts made to fit the time, not walls. Where there is a known way to close one, it
is named.

- **Early warning, not emergency response.** The point is to catch slow changes days before they
  become an emergency. If the patient says something that sounds urgent, the agent tells them to
  call for help, ends the call and alerts the family. It does not call an ambulance or anyone else.
- **No dialler.** A check-in starts from the web page; the app does not phone the patient. This was
  a time cut. A telephony service such as Twilio can place the call and connect it to the same
  agent. Until then the frequency setting only shows when the next check-in is due.
- **A "call" is a browser page, for one patient, with no sign-in.** Saving a plan in Setup replaces
  the current one (`scripts/seed_demo.py` puts the demo back). Several patients and logins are the
  next step, not a redesign.
- **Replies are not checked before they are spoken.** The model is instructed not to advise, and an
  after-call check reports it if it did, but speech cannot be stopped mid-sentence. In my own calls
  and the scripted ones on the final prompt it did not advise.
- **No spoken read-back.** The agent says "it is on the screen" instead of reciting the answers,
  to keep calls short. A patient with no screen cannot catch a wrong record that way. Numbers are
  still said back when given.
- **The PDF report needs Edge or Chrome on the machine running the server.** The server asks that
  browser to print the report page, so the file always matches the page. Without one, the report
  is sent as text. A hosted version would bundle a headless browser.
- **Dictation on the Setup page is Chrome's speech service**, not Whisper. It is free and needs no
  install, but the audio goes to Google and it only works in Chrome.
- **Prescription reading is meant for printed or typed pages**, scanned or photographed. It was
  tested on one made-up page in four forms (image and PDF; clean, and a grey, blurred scan).
  Handwriting is not a goal and was not tested. The text always lands in a box for the family to
  check first; the file is sent to Claude and not stored.
- **Telegram messages are not end-to-end encrypted.** They are encrypted in transit (HTTPS), but
  Telegram's servers can read bot messages, and they carry the patient's first name and the
  flagged reading. For real use the message should say only "there is a new alert" and link to a
  signed-in page, with the records encrypted on disk under a managed key.
- **Audio goes to ElevenLabs (or Google), and records sit in plain files.** No real patient records
  from a clinic were used. Real use needs consent, a data agreement with each provider and
  encryption at rest.
- **Evidence is small.** English, Hindi and Marathi were each tried in real spoken calls by me and
  by my mother. The scripted checks (9 call scenarios, 5 audit cases) were run once or twice, and
  the call scenarios ran on the backup voice engine, not the final one. Treat the numbers as
  indicative.
- **The backup voice (Gemini) is on a free tier** that ran out after about 15 calls in ten minutes.
