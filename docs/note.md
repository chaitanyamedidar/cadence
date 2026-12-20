# Note

## Who it is for and why

The idea is my own. Think of an older patient at home with a condition that changes slowly, looked
after by family who are at work all day. The doctor says "watch for breathlessness, tell me if her
BP goes above 150/95", and then nobody writes anything down. By the next visit the family
remembers the last two days at best.

So the agent checks in once a day by voice, asks only what the doctor said to watch, and keeps a
record. The family sees alerts and the week at a glance, and they decide what to send to the
doctor. It records and flags. It does not diagnose or advise.

I chose this over a voice tutor idea because a wrong answer here has a clear shape (a wrong
record) that I could check in code, and because the result is concrete: an alert and a report a
family can act on.

## What I built

- **Setup.** The doctor's words, typed, dictated or read from a scanned prescription, become a
  typed plan: what to track, the question to ask, and when to alert. The model may not invent a
  number; if one is missing it asks me. Nothing is used until a person approves it.
- **The call.** Spoken, interruptible, in English, Hindi and Marathi. The model has three tools
  (record an answer, note something extra, end the call). My code owns the checklist and decides
  when the call may end.
- **The record.** One file per call, with the status, the numbers and the patient's own words.
- **Alerts and report.** Plain code checks the doctor's limits against the record, so every alert
  points to a rule, a reading and a day. Readings are charted against the limits.
- **A second look.** After each call another model compares the record with the transcript and
  reports mismatches. It cannot change the record.
- **Delivery.** Alerts go to the family on Telegram. The report can be sent there as a PDF, and a
  settings page controls how often.

The part I am proudest of is the path from an unstructured sentence to a decision. The doctor's
sentence becomes typed fields, a person approves them, the approved plan drives the questions, the
answers go into a store that persists between calls, and fixed thresholds in code decide the
alerts. There is a human in the loop before anything goes live, and no alert depends on a model's
opinion.

## How the time went

The brief asks for 4 to 6 hours. I spent about 6 hours building. They were spread over one evening
and night, from 5:30 pm to about 6:30 am, because I stopped for long stretches for other urgent
work and came back to it. The figures below come from the session logs of my coding assistant,
with every pause longer than 20 minutes left out. They do not count time away from the keyboard.

| Stage, in order | About |
|---|---|
| Choosing the use case; checking that the gap between appointments is real | 55 min |
| Requirements, testing speech recognition in Hindi and Marathi, the design, a first call with the browser's built-in voice | 45 min |
| Voice call on Gemini Live, alerts and report, plan setup, the after-call check, scripted evaluation | 55 min |
| Choosing a replacement voice engine, rebuilding the call on ElevenLabs, fixing how calls end | 1 h |
| Dictation, prescription reading, clarifying questions, Telegram alerts, interface | 35 min |
| Heart failure demo profile from research, the weight-gain rule, charts, settings, PDF report | 45 min |
| Fixes, the repo, this note | 1 h 15 min |

The call, the record and the alerts already worked on the first voice engine; switching engines
cost about an hour. The commits were all made at the end, so their timestamps show when I
committed, not when I built.

## What broke and how I fixed it

1. **The first voice was robotic and could not be interrupted.** It passed my typed tests and
   failed the moment I spoke to it.
   *Fix:* dropped the browser's built-in voice and moved to a speech-to-speech model.
2. **The free limit ran out mid-evaluation.** Gemini refused new sessions and stayed blocked.
   *Fix:* moved the call to ElevenLabs with a small Claude model writing the replies. The record,
   alerts and family page did not change, because both engines go through the same tool-handling
   code.
3. **The agent ended calls when it should not.** Once it hung up after one question. Asking in the
   prompt was not enough.
   *Fix:* code now owns the checklist and refuses an ending while items are still open.
4. **It kept talking after I interrupted.** Audio arrives faster than it plays, and my page played
   the leftovers.
   *Fix:* the page drops any audio that belongs to an interrupted reply.
5. **The end of the call was too long.** It recited every answer back.
   *Fix:* changed the prompt. It now says the answers are on the screen, asks one open question
   and says goodbye.
6. **It mis-recorded two answers in my own Marathi call.** "Earlier but not now" became a plain
   yes.
   *Fix:* only partly. The after-call check caught both and reported them, but the live call can
   still make this mistake.
7. **Saving a new plan hid the weight chart.** History was matched to the plan by an id that
   changed on save.
   *Fix:* an item whose label is unchanged now keeps its id, with a test for it.
8. **My first screen recording lost the agent's voice.** Only the microphone was captured.
   *Fix:* recorded again with the system sound on; the video says so.

## Who tried it

- **My mother**, on my laptop, in Hindi and in Marathi. All I told her was that an agent would ask
  some questions about her health and she should talk to it. She completed the calls without help.
  I did ask her to try one thing on purpose: to say she was not sure whether she had taken her
  medicines, and then correct herself to "no". The record changed to "missed", as it should.
- **My sister**, in English. The agent held the conversation and recorded her answers.

Neither call had misheard words, long pauses or repeated questions, and the ending was quick. My
mother's words afterwards were: "This can save a life."

Two honest limits on this. Part of my mother's call was something I asked her to do, so it was not
a fully unprompted test. And both testers were on my laptop with me in the room; nobody has used
it alone. What their calls changed in my plan is the next section's first item.

## What I chose not to build

- **Real phone calls.** A browser page was enough to test the conversation in the time I had.
- **Retrieval, query rewriting, a vector store.** There is one small plan per patient and a fixed
  checklist, so there is nothing to search.
- **Hospital records.** They need encryption and a data agreement.
- **Trends or advice.** Deliberately. The report counts and charts; a doctor interprets.
- **Sign-in and many patients.** One demo patient.

## The weakest parts

- **The data is sensitive and it is not protected enough.** Records sit in plain files on disk.
  Audio goes to the voice provider, and alerts pass through Telegram, whose servers can read bot
  messages. Before any real use I would encrypt the records at rest, send only "there is a new
  alert" on Telegram with the details behind a sign-in, and get consent and data agreements.
- **There is no real SOS.** If something urgent is said, the agent tells the patient to call for
  help, ends the call and alerts the family. It does not call anyone. The product is early
  warning, days before an emergency, and should not be mistaken for emergency response.
- **Replies are not checked before they are spoken.** The check happens after the call.
- **The checklist on the call screen stays in English.** In a Hindi or Marathi call the agent
  speaks the patient's language, but the screen still shows the item names and "yes", "no" and
  "unclear" in English. The agent tells the patient their answers are on the screen, so a patient
  who does not read English cannot check them there. I did not get to this in the 6 hours. The fix
  is to keep a translated name with each plan item and to translate the three answer words.

## With one more week

1. **Real phone calls.** The people this is for should not need a laptop. It should be as easy as
   answering the phone.
2. **Visual input.** A photo of the BP monitor so numbers are read, not heard, and photos of
   visible signs such as yellowing eyes or swollen feet, kept for the doctor to look at.
3. **A doctor's view.** When a family chooses to share, the doctor sees that patient among their
   other patients, with the alerts and the record behind each one.
4. **A proper evaluation by voice.** My scripted check types the patient's lines, so it says
   nothing about speech recognition.

## Honest numbers

- 49 automated tests of the code around the models. They use fakes and never call a real service.
- 9 scripted call scenarios on the first voice engine: 29 of 29 items recorded correctly, against
  27 of 29 for a keyword baseline. After one prompt change, 6 re-ran correctly and 3 could not run
  because the free limit ran out. This check was not repeated on the final voice engine.
- After-call check: 5 of 5 hand-labelled made-up calls judged correctly. Five is a small number.
- Real spoken calls: three people (me, my mother, my sister) across three languages. I did not
  count or score them.
- The history on the family page is made up for the demo and labelled as such on the page.

## Tools and AI used

Claude Code as a pair programmer for most of the code, the tests and the first draft of this note.
Claude Opus 5.5 for the plan and the after-call check, Claude Haiku 5.5 for the replies in the
call, ElevenLabs Agents for voice, Gemini Live as the backup voice, Telegram for alerts, Loom for
the recording. FastAPI, plain HTML and JavaScript, pytest. My prompts are in `docs/prompts.md`.
