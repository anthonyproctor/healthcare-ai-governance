"""Assessment: turn a use case into findings, obligations, and open questions.

Design rule, stated once and enforced everywhere below: this module produces
determinations ONLY from fired YAML rules. It never infers, never softens, and
never fills a gap with a plausible guess. An attribute nobody answered comes
back as an open question, because "we did not ask" and "the answer is no" are
different facts and conflating them is how governance theatre happens.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .frameworks import Framework, Rule, evaluate, known_attributes


@dataclass
class UseCase:
    name: str
    description: str = ""
    owner: str = ""
    vendor: str = ""
    attributes: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "UseCase":
        return cls(
            name=d.get("name", "(unnamed)"),
            description=(d.get("description") or "").strip(),
            owner=d.get("owner", ""),
            vendor=d.get("vendor", ""),
            attributes=d.get("attributes", {}) or {},
        )


@dataclass
class Finding:
    framework: str
    rule_id: str
    citation: str
    outcome_key: str
    outcome_value: str
    description: str


@dataclass
class Hazard:
    rule_id: str
    hazard: str
    citation: str
    description: str
    remediation: str


@dataclass
class Assessment:
    use_case: UseCase
    findings: list[Finding] = field(default_factory=list)
    hazards: list[Hazard] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    controls: list[dict[str, str]] = field(default_factory=list)

    # -- derived views -----------------------------------------------------
    @property
    def eu_tier(self) -> str | None:
        tiers = [f.outcome_value for f in self.findings if f.outcome_key == "tier"]
        if not tiers:
            return None
        order = {"unacceptable": 4, "high": 3, "transparency": 2, "minimal": 1}
        return max(tiers, key=lambda t: order.get(t, 0))

    @property
    def fda_posture(self) -> str | None:
        postures = [f.outcome_value for f in self.findings if f.outcome_key == "posture"]
        if not postures:
            return None
        # Being a device dominates. If any rule says device, it is a device
        # question, regardless of what a softer rule also matched.
        for p in ("likely_device", "pccp_candidate", "likely_not_device"):
            if p in postures:
                return p
        return postures[0]

    @property
    def obligations(self) -> list[str]:
        return sorted({f.outcome_value for f in self.findings if f.outcome_key == "obligation"})

    @property
    def blocking(self) -> bool:
        return self.eu_tier == "unacceptable"


def assess(use_case: UseCase, frameworks: dict[str, Framework]) -> Assessment:
    result = Assessment(use_case=use_case)
    attrs = use_case.attributes
    missing: set[str] = set()

    for fw in frameworks.values():
        advisory = bool(fw.raw.get("is_advisory"))
        for rule in fw.rules:
            fired, miss = evaluate(rule, attrs)
            missing.update(miss)
            if not fired:
                continue
            if advisory:
                # Judgement, not law. Kept out of `findings` entirely so it can
                # never be mistaken for a regulatory determination.
                raw = next(r for r in fw.raw.get("rules", []) if r["id"] == rule.id)
                result.hazards.append(
                    Hazard(
                        rule_id=rule.id,
                        hazard=rule.outcome_value,
                        citation=" ".join((rule.citation or "").split()),
                        description=" ".join(rule.description.split()),
                        remediation=" ".join((raw.get("remediation") or "").split()),
                    )
                )
                continue
            result.findings.append(
                    Finding(
                        framework=fw.name,
                        rule_id=rule.id,
                        citation=rule.citation,
                        outcome_key=rule.outcome_key,
                        outcome_value=rule.outcome_value,
                        description=rule.description,
                    )
                )

    # Anything a rule could have asked about but the intake never answered.
    unanswered = (known_attributes(frameworks) - set(attrs)) | missing
    result.open_questions = sorted(unanswered)

    result.controls = _required_controls(result, frameworks)
    return result


def _required_controls(result: Assessment, frameworks: dict[str, Framework]) -> list[dict[str, str]]:
    """NIST controls this deployment must satisfy.

    The clinical non-negotiables always apply to anything touching care. They
    are not derived from a binding rule; they are the ones whose absence has
    repeatedly produced real harm in deployed healthcare AI, so this tool is
    opinionated about them on purpose and says so in the output.
    """
    nist = frameworks.get("nist_ai_rmf")
    if not nist:
        return []

    text_by_id: dict[str, str] = {}
    for fn in nist.raw.get("functions", []):
        for c in fn.get("controls", []):
            text_by_id[c["id"]] = c["text"]

    out: list[dict[str, str]] = []
    clinical = bool(result.use_case.attributes.get("makes_clinical_claim")) or bool(
        result.findings
    )
    if clinical:
        for item in nist.raw.get("clinical_nonnegotiables", []):
            cid = item["control"]
            out.append(
                {
                    "control": cid,
                    "text": text_by_id.get(cid, ""),
                    "why": " ".join(item.get("because", "").split()),
                    "source": "opinionated baseline (not a citation)",
                }
            )
    return out


def source_attribute_gaps(result: Assessment, frameworks: dict[str, Framework]) -> list[dict[str, str]]:
    """ONC source attribute groups to demand, when the DSI rule fired."""
    if "source_attributes_required" not in result.obligations:
        return []
    onc = frameworks.get("onc_hti1")
    if not onc:
        return []
    return [
        {"id": g["id"], "label": g["label"]}
        for g in onc.raw.get("source_attribute_groups", [])
    ]
