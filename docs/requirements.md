# Requirements — daily check-in voice agent for patients at home

Task type: agent / tool flow (conversational voice agent) with a structured report at the end.
Chosen option from the brief: Option 1, voice agent. Time budget: 6 hours maximum.

## Problem in one sentence
Patients with slow-moving conditions feel symptoms (pain, nausea, breathlessness, low mood) between
appointments that nobody records, so the family and the doctor learn about them late.

## Users
- **Patient**: speaks to the agent once or more a day. May be elderly, may not type or read English.
- **Family member**: sets the patient up, reads the record and the flags, decides what to share.
- **Doctor**: gives the family a sentence or two on what to watch for. Never uses the app directly.

## Must-haves (from the brief)
1. Holds a real spoken conversation, in the language(s) we choose.
2. Does something useful at the end, not just chat.
3. At least one person other than Chaitanya has tried it.

## Must-haves (our design)
4. **Care plan from the doctor's words**: free text in, a typed plan out (symptoms to track, felt or
   measured, when to flag). The family confirms the plan before it is used.
5. **Check-in conversation driven by the plan**: asks about each tracked symptom in a natural way,
   leaves room for the patient to mention anything else, and refers to recent days where relevant.
6. **Daily record**: per symptom a status of felt / not felt / not asked / unclear, any value given
   (a BP reading, a pain score), and the patient's own words.
7. **Flags decided in code** from the plan's rules, never by the model's judgement.
8. **Insight report** over a chosen period: per symptom, counts and dates, each line traceable to
   the day and answer behind it. Missing days shown as "no record".

## Recommended (if time remains)
- Marathi or Punjabi tried once and the result reported honestly.
- Family view showing the last days at a glance.
- A scripted tool-failure scenario shown in the demo.

## Stretch / one more week
- Real outbound phone calls on a schedule.
- Doctor-facing export, multiple patients, login.

## Rules we set for ourselves
- The agent records and flags. It never diagnoses, advises treatment or acts as a therapist.
- Not an emergency tool. If the patient describes an emergency, it says to call for help now and
  tells them to contact family; this is stated in the note.
- Nothing is sent to anyone automatically. The family decides what to share with the clinic.
- Counting and flag logic are done in code.
- No real patient data in the repo, logs or fixtures. Demo history is synthetic and labelled so.

## Deliverables
- Video under 5 minutes of a real person using it, or a live link.
- Repo with code, prompts and configs; README a stranger can run from; `.env.example`.
- Short note in Chaitanya's words: who it is for and why, what broke and the fix, what the tester
  said or did, next week's plan, tools and AI systems used.

## What the reviewers weigh (no numeric weights given)
Use case and why · creativity · works for a real person · trade-offs and deliberate cuts · honesty
about failures. Chaitanya must explain, change and debug any part live.

## Edge cases to run
- Vague answer ("okay, I guess") and a one-word answer.
- Patient mentions a symptom that is not in the plan.
- Patient changes an answer mid-call.
- A spoken number (BP "one forty over ninety") is misheard or unclear.
- Patient stops halfway; the partial record is kept and marked incomplete.
- Speech or model service fails mid-call.
- Doctor's sentence is ambiguous or has no clear threshold.

## Assumptions
- Languages: English and Hindi, including mixed speech. Others untested unless noted.
- The "call" is a browser link the patient or family opens; cadence is a setting, not a scheduler.
- One patient, stored locally. Tester and their language still to be named.

## Out of scope
Diagnosis, trend interpretation, telephony, authentication, hospital system integration.

## Acceptance checks
1. A doctor sentence such as "watch for breathlessness, ankle swelling, flag BP above 150/95"
   produces a valid typed plan with those three items and the BP threshold.
2. A spoken check-in in English and one in Hindi each produce a daily record covering every
   symptom in the plan, with no symptom silently missing.
3. A record with BP 160/100 raises a flag; one with 130/85 does not; the flag names its rule.
4. The report for a 7-day period shows counts that match the stored records exactly, and marks
   days with no check-in as "no record".
5. Killing the network mid-call leaves a saved partial record and a clear message, not a crash.
6. One person other than Chaitanya completes a check-in unaided.
