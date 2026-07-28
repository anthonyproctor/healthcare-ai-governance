# Roadmap

## Phase 1 — done
Deterministic rule engine, four frameworks encoded, dossier renderer, CLI,
24 tests, one worked case.

## Phase 2 — the part that proves judgment (next)
Add four more publicly documented cases. Each gets a `cases/*.yaml` plus a
short write-up in `docs/cases/`:

- [ ] Ambient clinical documentation (scribe). Tests the "clinician reviews
      before it enters the record" boundary.
- [ ] Imaging triage (e.g. LVO or intracranial haemorrhage detection). Should
      come back device-positive immediately on the imaging criterion.
- [ ] Payer-side utilisation / prior authorisation model. The one where the
      fairness question is sharpest, and where the EU essential-services rule
      would bite in scope.
- [ ] Readmission risk stratification with a cost proxy. The documented
      mechanism by which healthcare models encode access inequity.

The write-ups matter more than the code. The tool proves you can build; the
case analysis proves you can judge.

## Phase 3 — optional
- LLM intake assistant: read a vendor datasheet, propose attribute values,
  never decide. Must show its proposed values for human confirmation.
- ISO/IEC 42001 Annex A control mapping alongside NIST.
- State law layer (Colorado SB 26-189 takes effect 2027-01-01).
