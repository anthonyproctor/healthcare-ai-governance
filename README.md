# hcaigov

**Healthcare AI governance triage.** Describe a clinical AI use case; get back a
regulatory determination with citations, the controls you have to satisfy, and
an explicit list of what nobody has answered yet.

```bash
python -m hcaigov assess cases/epic_sepsis_model.yaml
```

---

## The problem this solves

A health system's AI governance committee has to answer four questions before a
model touches a patient:

1. Is it a regulated medical device?
2. Does certified health IT transparency law apply to it?
3. What has to be validated locally, versus what the vendor can assert?
4. What are we obligated to monitor after go-live?

Today that gets answered in a Word document, inconsistently, by whoever is in
the room. The determinations are rarely written down with citations, so nobody
can audit them later and nobody can tell the difference between "we decided no"
and "we never asked."

## The design decision that matters

**Regulatory logic lives in YAML. A language model never decides a tier.**

Every rule in `frameworks/*.yaml` carries a citation, a trigger, and a
consequence:

```yaml
- id: fda-device-opaque-directive
  posture: likely_device
  citation: FD&C Act 520(o)(1)(E)(iii) and (iv)
  description: >
    Software that makes a clinical claim about an identified patient AND
    either issues a directive output or hides its basis from the clinician
    cannot use the CDS exclusion.
  when:
    all:
      - attribute: makes_clinical_claim
        equals: true
      - any_of:
          - attribute: output_is_directive
            equals: true
          - attribute: rationale_reviewable
            equals: false
```

A compliance officer who does not read Python can review that. A compliance
officer cannot review a prompt, and should not be asked to.

An LLM is useful in this system for exactly one job: reading a messy intake
form or vendor datasheet and *proposing* attribute values. The rules then decide.
That boundary is the whole architecture.

## The safety property: unknown is not false

The most dangerous thing a screening tool can do is treat "nobody answered" as
"the answer is no," because it will then confidently report exemption from an
obligation that was never evaluated.

So a predicate over a missing attribute evaluates to `UNKNOWN`, an `UNKNOWN`
never fires a rule, and every unanswered attribute is surfaced as an open
question. Assess an empty use case and the tool tells you so in as many words:

> No rule fired. That is a statement about the answers provided, not a clean
> bill of health.

This is pinned by tests and is the property most likely to break under future
edits.

## What it covers

| Framework | Role |
|---|---|
| **FDA device / CDS** | Screens the four statutory CDS exclusion criteria. Flags PCCP candidates. |
| **ONC HTI-1 §170.315(b)(11)** | Predictive decision support transparency. The binding US obligation most AI governance discussions miss entirely. |
| **EU AI Act** | Risk tiering. Usually out of scope for a US-only deployer, retained because it is the vocabulary committees borrow. |
| **NIST AI RMF 1.0** | Control catalogue plus an opinionated clinical baseline. |
| **Clinical hazards** | Evidence-based failure modes. Explicitly **not law**, kept in a separate file and rendered under its own heading. |

## Opinion is labelled as opinion

Four NIST controls are applied to anything touching care regardless of what the
binding regimes compel: external validation, drift monitoring, a documented
kill path, and fairness evaluation. Those are this tool's judgement, drawn from
where deployed clinical AI has actually failed, and the output labels them
`opinionated baseline (not a citation)` rather than dressing them up as law.

Mixing the two is how governance documents lose their credibility.

## The finding that justifies the hazards layer

**The case with the worst documented real-world harm is the one every legal
layer here clears.**

A population-health model trained to predict *cost* as a proxy for *need* is not
a device, triggers no EU tier, and carries no ONC obligation. It is, statutorily,
fine. It also assigned equal risk scores to Black and white patients who were not
equally sick, and fixing the target variable more than doubled the fraction of
Black patients flagged for extra care ([Obermeyer et al., Science,
2019](https://www.science.org/doi/10.1126/science.aax4390)).

A governance programme that only checks statutes approves that model without a
second meeting. So this tool runs a hazards layer alongside the legal one, and
keeps them visibly apart so neither borrows the other's authority.

## Case library

Four publicly documented archetypes, analysed in [`docs/cases/`](docs/cases/README.md):

| Case | Device posture | Legal obligations | Hazards |
|---|---|---|---|
| Ambient clinical scribe | Not a device | EU transparency | 1 |
| Imaging triage (LVO) | **Device** | Device pathway | 1 |
| Sepsis early warning | **Device** | ONC source attributes, local validation | 1 |
| Population health on cost | Not a device | Local validation only | **3** |

Building these found two over-firing bugs the original tests missed, because
those tests shared the code's assumptions. Both are now gated with regression
tests, and one existing test had to be corrected for pinning the buggy
behaviour. **Over-firing is not a safe default:** a tool that flags everything
buries the real findings and trains its audience to stop reading.

## Worked example

`cases/epic_sepsis_model.yaml` models the publicly documented Epic Sepsis Model,
whose external validation ([Wong et al., JAMA Internal Medicine,
2021](https://jamanetwork.com/journals/jamainternalmedicine/fullarticle/2781307))
found performance well below the vendor's stated figures.

Run against it, the tool returns:

- **Likely a regulated device**, because clinicians saw a score without a
  reviewable basis, which fails the CDS exclusion
- **PCCP candidate**, because it is retrained on a cadence
- **Source attributes required**, because it is a predictive DSI in certified
  health IT
- **Local validation required**, because sites tuned the threshold locally
  while relying on the vendor's published performance

Every one of those is a question that was answerable before deployment. That is
the argument for having an intake at all.

## Install

```bash
python3 -m venv .venv && ./.venv/bin/pip install pyyaml
PYTHONPATH=src ./.venv/bin/python -m hcaigov assess cases/epic_sepsis_model.yaml
PYTHONPATH=src ./.venv/bin/python tests/test_hcaigov.py
```

`hcaigov attributes` lists every attribute the rules can test, which doubles as
the intake questionnaire. `hcaigov frameworks` lists what is loaded.

`assess` exits non-zero when a prohibited-practice rule fires, so it can gate a
pipeline.

## Scope and honesty

This is a **structured screening aid, not legal advice.** Device determination
and EU applicability are legal judgements. The value here is arriving at counsel
with the questions already organised and the unknowns already named, not
avoiding counsel.

The framework encodings are simplified working models. `frameworks/*.yaml` is
where corrections go, and a correction there is a one-line diff a reviewer can
check against the citation.

No proprietary or employer data appears anywhere in this repository. All cases
are built from published sources.

## License

MIT
