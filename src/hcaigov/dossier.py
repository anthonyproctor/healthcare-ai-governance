"""Render a governance dossier a committee can actually file."""
from __future__ import annotations

from .assess import Assessment, source_attribute_gaps
from .frameworks import Framework

TIER_LABEL = {
    "unacceptable": "PROHIBITED",
    "high": "HIGH RISK",
    "transparency": "TRANSPARENCY OBLIGATIONS",
    "minimal": "MINIMAL RISK",
}

POSTURE_LABEL = {
    "likely_device": "LIKELY A REGULATED DEVICE",
    "pccp_candidate": "REGULATED, PREDETERMINED CHANGE CONTROL PLAN CANDIDATE",
    "likely_not_device": "LIKELY NOT A DEVICE",
}


def render(result: Assessment, frameworks: dict[str, Framework]) -> str:
    uc = result.use_case
    L: list[str] = []

    L.append(f"# AI Governance Dossier: {uc.name}")
    L.append("")
    if uc.vendor:
        L.append(f"**Vendor:** {uc.vendor}  ")
    if uc.owner:
        L.append(f"**Accountable owner:** {uc.owner}  ")
    L.append("")

    # ---- headline -------------------------------------------------------
    L.append("## Determination")
    L.append("")
    if result.blocking:
        L.append("> **STOP.** A prohibited-practice rule fired. Do not proceed to pilot.")
        L.append("")

    tier = result.eu_tier
    posture = result.fda_posture
    L.append("| Question | Determination |")
    L.append("|---|---|")
    L.append(f"| EU AI Act tier | {TIER_LABEL.get(tier, 'not triggered by any rule')} |")
    L.append(f"| US device posture | {POSTURE_LABEL.get(posture, 'not determined')} |")
    L.append(
        f"| ONC transparency obligations | "
        f"{'YES' if 'source_attributes_required' in result.obligations else 'not triggered'} |"
    )
    L.append(
        f"| Local validation required | "
        f"{'YES' if 'local_validation_required' in result.obligations else 'not triggered'} |"
    )
    L.append("")

    if uc.description:
        L.append("## Use case as described")
        L.append("")
        L.append(uc.description)
        L.append("")

    # ---- why ------------------------------------------------------------
    L.append("## Why, rule by rule")
    L.append("")
    if not result.findings:
        L.append(
            "No rule fired. That is a statement about the answers provided, not a "
            "clean bill of health. Review the open questions below before "
            "concluding anything."
        )
        L.append("")
    else:
        for f in result.findings:
            L.append(f"### `{f.rule_id}` — {f.outcome_value}")
            L.append("")
            L.append(f"**Framework:** {f.framework}  ")
            L.append(f"**Citation:** {f.citation}")
            L.append("")
            if f.description:
                L.append(" ".join(f.description.split()))
                L.append("")

    # ---- ONC attribute demands -----------------------------------------
    gaps = source_attribute_gaps(result, frameworks)
    if gaps:
        L.append("## Source attributes to obtain before go-live")
        L.append("")
        L.append(
            "This is a predictive decision support intervention. Obtain each "
            "group below from the developer, in writing, and file it with this "
            "dossier. A vendor unable to supply these is a procurement risk "
            "regardless of who carries the formal obligation."
        )
        L.append("")
        for g in gaps:
            L.append(f"- [ ] **{g['label']}**")
        L.append("")

    # ---- controls -------------------------------------------------------
    if result.controls:
        L.append("## Controls this deployment must satisfy")
        L.append("")
        L.append(
            "These are applied to any system touching care, independent of what "
            "the binding regimes compel. They are this tool's opinion, drawn "
            "from where deployed clinical AI has actually failed, and they are "
            "labelled as opinion rather than dressed up as citation."
        )
        L.append("")
        for c in result.controls:
            L.append(f"### {c['control']}")
            L.append("")
            if c["text"]:
                L.append(f"*{c['text']}*")
                L.append("")
            L.append(c["why"])
            L.append("")

    # ---- hazards (judgement, not law) -----------------------------------
    if result.hazards:
        L.append("## Clinical hazards flagged")
        L.append("")
        L.append(
            "**These are not legal obligations.** They are failure modes drawn "
            "from published accounts of deployed healthcare AI causing harm. A "
            "system can satisfy every statute above and still trip one of "
            "these. They are listed separately so nobody mistakes judgement "
            "for citation."
        )
        L.append("")
        for h in result.hazards:
            L.append(f"### {h.hazard.replace('_', ' ').title()}  `{h.rule_id}`")
            L.append("")
            L.append(h.description)
            L.append("")
            if h.remediation:
                L.append(f"**What to do:** {h.remediation}")
                L.append("")
            L.append(f"*Basis: {h.citation}*")
            L.append("")

    # ---- unknowns -------------------------------------------------------
    L.append("## Open questions")
    L.append("")
    if result.open_questions:
        L.append(
            "Every item below is an attribute a rule can turn on that nobody "
            "answered. An unanswered attribute is **not** a negative answer. "
            "Resolve these before this dossier is treated as complete."
        )
        L.append("")
        for q in result.open_questions:
            L.append(f"- [ ] `{q}`")
    else:
        L.append("None. Every attribute any rule can test was answered.")
    L.append("")

    L.append("---")
    L.append("")
    L.append(
        "*Generated by hcaigov. This is a structured screening aid, not legal "
        "advice. Device determination and EU scope are legal judgements; use "
        "this to arrive at counsel prepared, not to avoid counsel.*"
    )
    return "\n".join(L)
