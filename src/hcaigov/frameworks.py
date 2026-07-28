"""Framework loading and rule evaluation.

The whole point of this module is that a regulatory determination is produced
by data a compliance officer can read, not by a model's opinion. Rules live in
frameworks/*.yaml with a citation attached to each one. This file only knows
how to evaluate them.

A rule's `when` clause is an `all`/`any` block of simple predicates:

    when:
      all:
        - attribute: is_medical_device
          equals: true
        - attribute: clinical_function
          in: [emergency_triage, dispatch_prioritization]

Deliberately not a general expression language. Anything a reviewer cannot read
at a glance does not belong in a compliance artifact.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

FRAMEWORKS_DIR = Path(__file__).resolve().parents[2] / "frameworks"

# A predicate whose attribute is absent from the use case is UNKNOWN, not False.
# This matters: silently treating "we never asked" as "no" is how a screening
# tool tells you that you are exempt from something you never evaluated.
UNKNOWN = object()


@dataclass
class Rule:
    id: str
    framework_id: str
    citation: str
    description: str
    when: dict[str, Any]
    # Whatever consequence the framework attaches: tier, obligation, posture.
    outcome_key: str
    outcome_value: str


@dataclass
class Framework:
    id: str
    name: str
    raw: dict[str, Any]
    rules: list[Rule] = field(default_factory=list)


OUTCOME_KEYS = ("tier", "obligation", "posture", "hazard")


def load_frameworks(directory: Path | None = None) -> dict[str, Framework]:
    directory = directory or FRAMEWORKS_DIR
    out: dict[str, Framework] = {}
    for path in sorted(directory.glob("*.yaml")):
        raw = yaml.safe_load(path.read_text())
        if not isinstance(raw, dict) or "id" not in raw:
            raise ValueError(f"{path.name}: framework file needs a top-level 'id'")
        fw = Framework(id=raw["id"], name=raw.get("name", raw["id"]), raw=raw)
        for r in raw.get("rules", []) or []:
            outcome_key = next((k for k in OUTCOME_KEYS if k in r), None)
            if outcome_key is None:
                raise ValueError(
                    f"{path.name}: rule {r.get('id')} has no outcome "
                    f"(expected one of {OUTCOME_KEYS})"
                )
            fw.rules.append(
                Rule(
                    id=r["id"],
                    framework_id=fw.id,
                    citation=r.get("citation", ""),
                    description=(r.get("description") or "").strip(),
                    when=r.get("when") or {},
                    outcome_key=outcome_key,
                    outcome_value=r[outcome_key],
                )
            )
        out[fw.id] = fw
    return out


def _predicate(pred: dict[str, Any], attrs: dict[str, Any]):
    """Evaluate one predicate. Returns True, False, or UNKNOWN."""
    name = pred.get("attribute")
    if name not in attrs or attrs[name] is None:
        return UNKNOWN
    value = attrs[name]
    if "equals" in pred:
        return value == pred["equals"]
    if "in" in pred:
        return value in pred["in"]
    if "not_in" in pred:
        return value not in pred["not_in"]
    raise ValueError(f"unsupported predicate on '{name}': {pred}")


def evaluate(rule: Rule, attrs: dict[str, Any]) -> tuple[bool, list[str]]:
    """Return (fired, missing_attributes).

    A rule fires only on definite truth. If a predicate is UNKNOWN the rule
    does not fire, and the attribute is reported so the intake can chase it.
    Unknowns are surfaced, never assumed.
    """
    missing: list[str] = []

    def one(p: dict[str, Any]) -> bool:
        """A single predicate, or a nested any_of group."""
        if "any_of" in p:
            sub = []
            for q in p["any_of"]:
                r = _predicate(q, attrs)
                if r is UNKNOWN:
                    missing.append(q["attribute"])
                    sub.append(False)
                else:
                    sub.append(r)
            return any(sub)
        r = _predicate(p, attrs)
        if r is UNKNOWN:
            missing.append(p["attribute"])
            return False
        return r

    def run(block: dict[str, Any]) -> bool:
        if "all" in block:
            return all(one(p) for p in [*block["all"]])
        if "any" in block:
            results = []
            for p in block["any"]:
                r = _predicate(p, attrs)
                if r is UNKNOWN:
                    missing.append(p["attribute"])
                    results.append(False)
                else:
                    results.append(r)
            return any(results)
        raise ValueError(f"rule {rule.id}: 'when' needs an 'all' or 'any' block")

    if not rule.when:
        return False, missing
    return run(rule.when), missing


def known_attributes(frameworks: dict[str, Framework]) -> set[str]:
    """Every attribute any rule can ask about. Drives the intake questionnaire."""
    names: set[str] = set()
    for fw in frameworks.values():
        for rule in fw.rules:
            for block in rule.when.values():
                for pred in block:
                    if not isinstance(pred, dict):
                        continue
                    if "attribute" in pred:
                        names.add(pred["attribute"])
                    for q in pred.get("any_of", []):
                        if isinstance(q, dict) and "attribute" in q:
                            names.add(q["attribute"])
    return names
