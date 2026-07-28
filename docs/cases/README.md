# Case analyses

Four publicly documented healthcare AI archetypes, run through the tool. The
point of this directory is not the tool output, which you can reproduce in a
second. It is the reasoning about *why* each case lands where it does, and what
that says about where governance effort actually belongs.

Nothing here is proprietary or drawn from any employer's environment. Every
case is built from published sources.

| Case | Device posture | Legal obligations | Hazards |
|---|---|---|---|
| Ambient clinical scribe | Not a device | EU transparency | 1 |
| Imaging triage (LVO) | **Device** | Device pathway | 1 |
| Sepsis early warning | **Device** | ONC source attributes, local validation | 1 |
| Population health on cost | Not a device | Local validation only | **3** |

---

## The finding that matters most

**The case with the worst documented real-world harm is the one every legal
layer in this tool clears.**

The population-health model trained on cost is not a regulated device, triggers
no EU tier, and carries no ONC transparency obligation. It is, as far as the
statutes encoded here are concerned, fine. It also assigned equal risk scores
to Black and white patients who were not equally sick, at scale, across an
estimated 200 million people a year, and remediating its target variable more
than doubled the fraction of Black patients flagged for additional care
([Obermeyer et al., Science, 2019](https://www.science.org/doi/10.1126/science.aax4390)).

A governance programme that only checks statutes would have approved it without
a second meeting.

That is the entire argument for keeping a hazards layer, and for keeping it
visibly separate from the legal layer so that neither one borrows the other's
authority.

---

## Why the four cases were chosen

### Imaging triage: the easy one, and why easy matters

Fails the CDS exclusion on the first criterion, because it analyses a medical
image. No argument, no meeting, no debate. It is included precisely because a
triage tool should dispose of the obvious cases in one line, so that committee
time goes to the genuinely contested ones. A tool that makes every case look
equally hard is not helping.

### Ambient scribe: the boundary

The most widely deployed clinical AI category in US health systems right now,
and genuinely lower risk than the predictive models. It drafts a note a
clinician reviews and signs. Not a device, not decision support, no ONC
predictive-DSI obligation.

But "lower risk" is not "no governance." What it does trigger is **transparency**,
because it records patients, and that is a consent and disclosure question
rather than a safety question. Getting this case *right* matters as much as
catching the dangerous ones: a tool that flags an ambient scribe as a regulated
device teaches its users to ignore it.

This case also caught a real bug. The first draft returned "PCCP candidate"
because the model is retrained periodically, without checking whether it was a
device at all. A Predetermined Change Control Plan is a mechanism for modifying
a *regulated* device; applying it here would have told a committee to build
regulatory machinery it does not need. Now gated, with a regression test.

### Sepsis early warning: the one that was answerable in advance

Every determination the tool returns here was knowable before deployment:
device-positive on unreviewable rationale, ONC source attributes required,
local validation required because sites tuned the threshold while relying on
the vendor's published performance.

The external validation ([Wong et al., JAMA Internal Medicine,
2021](https://jamanetwork.com/journals/jamainternalmedicine/fullarticle/2781307))
came *after* broad deployment and found performance well below the vendor's
claims. Nothing about this required hindsight. It required an intake.

### Population health on cost: the one the law misses

Covered above. The single most instructive case in the set.

---

## What the exercise changed about the tool

Building the cases found two over-firing bugs that the original test suite
missed, because the original tests were written against the same assumptions as
the code.

1. **Opaque score treated as a device regardless of context.** A payer
   population-health ranking is not point-of-care clinical decision support,
   and the CDS exclusion criteria only bite for software making a clinical
   claim about an identified patient.
2. **PCCP applied to non-devices.** Retraining cadence alone is not a device
   trigger.

Both now gated, both covered by regression tests, and one existing test had to
be corrected because it had been pinning the buggy behaviour.

The general lesson is the one worth carrying into any governance programme:
**over-firing is not a safe default.** A screening tool that flags everything
buries the real findings in noise and trains its audience to stop reading. False
positives have a cost, and in a committee setting that cost is paid in
credibility, which is the only currency the function has.
