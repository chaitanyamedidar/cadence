# Prompts

Two kinds of prompt shaped this project: the ones I gave the AI coding assistant while building,
and the ones the product itself sends to its models. Both are here.

## 1. The prompts I built with

These are the messages that set the direction. They are my own words, mostly dictated, trimmed
where marked `[…]` and otherwise left as said. Small follow-ups ("ok", "done", "slice 2 ok") are
left out.

### The idea

> Another one that I was thinking of was for the patients and for tracking them. So, let's say I
> have an elderly patient in my household or at the neighbor's household […] a call will be made,
> and on that call few questions will be asked based on the current context of the patient. […]
> So basically like a tracker and a record keeper. So in case any symptoms are found […] we could
> work on it proactively rather than waiting. But I also know that […] for a cardiac arrest or
> heart attack, it normally happens within 5 minutes or 10 minutes […] But something that keeps on
> going […] We could work on it.

### The boundary: record, do not diagnose

> By the way, I am not saying that we will be spotting the trend and we will be acting like a
> doctor. No, we are just the ones who are keeping the record and finding the analysis based on
> the insights, drafting our insights so that it could be sent to the clinic or to the doctor that
> they are associated or affiliated to. That's it.

### Who sets the rules, who decides, and "is the gap real?"

> We'll first in the setup, the doctor will tell what to look for, and when to flag, like if the
> BP is high, if there's some sort of pain […] these all data will be given to or provided to the
> patient's family, direct family. And in case of that, it is up to the direct family if they want
> to act on it and if they want to share just the insights to their doctor or the clinic. […]
> But I want you to do research as to, if there is this actually a big gap. […] the symptoms are
> into two parts, one that could be recorded, and the one that is just felt. […] someone could
> capture my temperature and tell me that I have fever. But what if I'm feeling nauseous? […] That
> can't be measured, and that is something that could be understood only after a conversation. So
> I want to know if there is actually this gap […] And second one was if there are patients that
> already have someone like a nurse or something.

### The architecture, in one message

> So the doctor will send a sentence, and then we have to rewrite it and get a structured type
> fields as to BP high, whatever it is. Okay, so to keep a template or a framework of that
> particular patient. Then on everyday call, we talk with the patient and we ask questions based
> on the context and on the flag or the framework that we have created personally for the patient.
> And based on that, we have a certain context store that holds on to the context as to how the
> patient felt, etc. And then one insight report that marks what were the symptoms, or what are
> the status of the symptoms, felt, not felt, etc. So we could do this weekly, bi-weekly, or every
> day, or twice a day, anyway we require it.

### Rejecting the first voice

> It still feels robotic. And one more thing, I won't be able to break it off. Like the agent will
> complete its text and only then I'd be able to. And wasn't the project about voice based agent?
> So let's stick to voice, right?

This is what moved the call from browser speech to a streaming voice engine with barge-in.

### Fixing the end of the call after using it

> In the check-in call, at the end, it keeps on repeating until it is not clear […] even if, when
> I say that to move ahead, it is still talking. That is just losing credits. I think we should
> say that, okay, all that you have said is present on the interface. […] Next was that in the
> end, the last question that it should be asking, that should I be taking note of anything that
> has happened or you are feeling, and then the last sentence.

### Setup: dictation, typed fields, scanned prescriptions

> In the setup, the check-in for background, what the doctor said, both should be using or having
> a transcriber […] And use the sentence and then convert it into proper typed fields as to what
> should be the questions that should be asked and when to flag it, like what should be the
> threshold, so to show it in a proper dashboard. Additionally, I think we should be able to add
> OCR here and extract the fields out of that as well if there is any prescription, and also be
> able to ingest a hard copy via scanning or a soft copy.

### Editable fields and clarifying questions

> I want the ability to even modify or edit the structured fields according to the data types
> present. Like for blood pressure, what do you mean by high? Like what should be the actual
> value? So the agent should ask, the clarifying questions at once that are relevant, in case of
> any ambiguity.

### Choosing the demo patient from evidence

> Let's take one profile as a heart patient, or the best profile or the best illness for which we
> could portray our product. […] research first and then come up with the profile.

### Ideas I raised and then cut

I also asked about query rewriting, a retrieval layer, storing hospital documents (with encryption
and a business associate agreement) and reading vitals from a camera image. Each was weighed
against the time and the use case and left out; the README and my note say why.

## 2. The prompts the product uses

All are in the code, versioned in `app/config.py`, and each version is stamped on the logs.

| Prompt | What it does | Where |
|---|---|---|
| Plan builder (`plan-v4`) | Turns the doctor's words into typed plan items. May not invent a number; a missing one becomes a clarifying question. | `PLAN_SYSTEM` in `app/plan_builder.py` |
| Document reader | Reads a scanned or photographed prescription into plain text and a medicine list, and says what it could not read. | `READ_SYSTEM` in `app/plan_builder.py` |
| Voice call (`live-v3`) | Runs the check-in: asks the plan's questions, records answers through three tools, never advises or diagnoses, no spoken read-back, one closing question. | `LIVE_SYSTEM` in `app/live.py` |
| After-call audit (`audit-v1`) | Compares the saved record with the transcript and reports mismatches, missed mentions and any advice the agent gave. Cannot change the record. | `AUDIT_SYSTEM` in `app/audit.py` |
