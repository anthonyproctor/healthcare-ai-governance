#!/usr/bin/env python3
"""Tests for hcaigov.

The tests that matter most are the ones pinning UNKNOWN handling. A screening
tool that treats "nobody answered" as "no" will cheerfully tell a committee it
is exempt from an obligation it never evaluated, which is worse than having no
tool at all.

    python -m pytest tests/ -q        (or)      python tests/test_hcaigov.py
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hcaigov.assess import UseCase, assess  # noqa: E402
from hcaigov.dossier import render  # noqa: E402
from hcaigov.frameworks import (  # noqa: E402
    UNKNOWN,
    _predicate,
    evaluate,
    known_attributes,
    load_frameworks,
)

FWS = load_frameworks(ROOT / "frameworks")


class TestFrameworkIntegrity(unittest.TestCase):
    """Every rule must be auditable: it needs a citation and a real outcome."""

    def test_all_frameworks_load(self):
        self.assertIn("eu_ai_act", FWS)
        self.assertIn("fda_samd", FWS)
        self.assertIn("onc_hti1", FWS)
        self.assertIn("nist_ai_rmf", FWS)

    def test_every_rule_has_a_citation(self):
        for fw in FWS.values():
            for rule in fw.rules:
                with self.subTest(rule=rule.id):
                    self.assertTrue(
                        rule.citation.strip(),
                        f"{rule.id} has no citation; an uncitable rule is an opinion",
                    )

    def test_every_rule_has_a_description(self):
        for fw in FWS.values():
            for rule in fw.rules:
                with self.subTest(rule=rule.id):
                    self.assertTrue(rule.description.strip())

    def test_rule_ids_are_globally_unique(self):
        seen = [r.id for fw in FWS.values() for r in fw.rules]
        self.assertEqual(len(seen), len(set(seen)))


class TestUnknownIsNotFalse(unittest.TestCase):
    """The core safety property of the whole tool."""

    def test_missing_attribute_is_unknown(self):
        self.assertIs(_predicate({"attribute": "x", "equals": True}, {}), UNKNOWN)

    def test_explicit_none_is_unknown(self):
        self.assertIs(_predicate({"attribute": "x", "equals": True}, {"x": None}), UNKNOWN)

    def test_unknown_does_not_fire_a_rule(self):
        rule = FWS["fda_samd"].rules[0]
        fired, missing = evaluate(rule, {})
        self.assertFalse(fired)
        self.assertTrue(missing, "an unknown must be reported, not silently dropped")

    def test_empty_use_case_reports_every_attribute_as_open(self):
        result = assess(UseCase(name="blank"), FWS)
        self.assertEqual(result.findings, [])
        self.assertEqual(set(result.open_questions), known_attributes(FWS))

    def test_blank_dossier_refuses_to_imply_a_clean_bill(self):
        result = assess(UseCase(name="blank"), FWS)
        text = render(result, FWS)
        self.assertIn("not a clean bill of health", text)


class TestFdaScreening(unittest.TestCase):
    def test_imaging_is_a_device(self):
        uc = UseCase(name="imaging triage", attributes={"processes_medical_images": True})
        self.assertEqual(assess(uc, FWS).fda_posture, "likely_device")

    def test_unreviewable_rationale_is_a_device(self):
        """Updated 2026-07: this test originally omitted makes_clinical_claim and
        so pinned the over-firing bug. The CDS exclusion criteria only bite for
        software making a clinical claim about an identified patient."""
        uc = UseCase(
            name="opaque score",
            attributes={"makes_clinical_claim": True, "rationale_reviewable": False},
        )
        self.assertEqual(assess(uc, FWS).fda_posture, "likely_device")

    def test_admin_tool_is_not_a_device(self):
        uc = UseCase(
            name="scheduling",
            attributes={
                "makes_clinical_claim": False,
                "processes_medical_images": False,
                "processes_device_signals": False,
            },
        )
        self.assertEqual(assess(uc, FWS).fda_posture, "likely_not_device")

    def test_device_posture_dominates_when_rules_conflict(self):
        """A softer rule must never mask a device determination."""
        uc = UseCase(
            name="mixed",
            attributes={
                "makes_clinical_claim": False,
                "processes_medical_images": True,
                "processes_device_signals": False,
            },
        )
        self.assertEqual(assess(uc, FWS).fda_posture, "likely_device")


class TestOverFiringRegressions(unittest.TestCase):
    """Both of these shipped broken in the first draft and were caught by
    running real cases through the tool. Over-firing a device determination is
    not a safe default: it buries the genuine device cases in noise and trains
    a committee to stop reading the output."""

    def test_opaque_score_without_clinical_claim_is_not_a_device(self):
        """A payer population-health ranking is not point-of-care CDS."""
        uc = UseCase(
            name="payer ranking",
            attributes={
                "makes_clinical_claim": False,
                "rationale_reviewable": False,
                "processes_medical_images": False,
                "processes_device_signals": False,
            },
        )
        self.assertEqual(assess(uc, FWS).fda_posture, "likely_not_device")

    def test_opaque_score_with_clinical_claim_is_a_device(self):
        uc = UseCase(
            name="bedside score",
            attributes={"makes_clinical_claim": True, "rationale_reviewable": False},
        )
        self.assertEqual(assess(uc, FWS).fda_posture, "likely_device")

    def test_retraining_alone_is_not_a_pccp_candidate(self):
        """PCCP is a mechanism for modifying a REGULATED device."""
        uc = UseCase(
            name="ambient scribe",
            attributes={
                "retrained_periodically": True,
                "is_medical_device": False,
                "processes_medical_images": False,
                "processes_device_signals": False,
                "makes_clinical_claim": False,
            },
        )
        self.assertEqual(assess(uc, FWS).fda_posture, "likely_not_device")

    def test_retraining_a_device_is_a_pccp_candidate(self):
        uc = UseCase(
            name="imaging model",
            attributes={"retrained_periodically": True, "processes_medical_images": True},
        )
        self.assertIn(
            assess(uc, FWS).fda_posture, {"likely_device", "pccp_candidate"}
        )


class TestHazardsAreNotLaw(unittest.TestCase):
    """The credibility property: judgement must never render as citation."""

    def test_hazards_are_kept_out_of_legal_findings(self):
        uc = UseCase(name="proxy", attributes={"target_is_proxy": True})
        result = assess(uc, FWS)
        self.assertTrue(result.hazards)
        for f in result.findings:
            self.assertNotIn("hazard", f.rule_id)

    def test_every_hazard_citation_disclaims_itself(self):
        for rule in FWS["clinical_hazards"].rules:
            with self.subTest(rule=rule.id):
                self.assertIn("NOT A LEGAL CITATION", rule.citation.upper())

    def test_cost_proxy_fires_the_obermeyer_hazard(self):
        uc = UseCase(name="cost model", attributes={"target_variable": "cost"})
        ids = {h.rule_id for h in assess(uc, FWS).hazards}
        self.assertIn("hazard-proxy-target", ids)

    def test_dossier_labels_hazards_as_not_obligations(self):
        uc = UseCase(name="proxy", attributes={"target_is_proxy": True})
        text = render(assess(uc, FWS), FWS)
        self.assertIn("These are not legal obligations", text)


class TestCaseLibrary(unittest.TestCase):
    """Every shipped case must load, assess, and render."""

    def _cases(self):
        import yaml
        for path in sorted((ROOT / "cases").glob("*.yaml")):
            yield path, yaml.safe_load(path.read_text())

    def test_all_cases_assess_and_render(self):
        for path, raw in self._cases():
            with self.subTest(case=path.name):
                result = assess(UseCase.from_dict(raw), FWS)
                self.assertTrue(render(result, FWS))

    def test_cases_produce_differentiated_postures(self):
        """If every case returns the same answer the tool is not discriminating."""
        postures = set()
        for _, raw in self._cases():
            postures.add(assess(UseCase.from_dict(raw), FWS).fda_posture)
        self.assertGreaterEqual(len(postures), 2)

    def test_cost_proxy_is_legally_clear_but_hazardous(self):
        """The case that justifies the hazards layer existing at all."""
        import yaml
        raw = yaml.safe_load((ROOT / "cases" / "population_health_risk_cost_proxy.yaml").read_text())
        result = assess(UseCase.from_dict(raw), FWS)
        self.assertEqual(result.fda_posture, "likely_not_device")
        self.assertIsNone(result.eu_tier)
        self.assertGreaterEqual(len(result.hazards), 3)


class TestOncObligations(unittest.TestCase):
    def test_predictive_dsi_triggers_source_attributes(self):
        uc = UseCase(
            name="predictive",
            attributes={"surfaced_in_certified_health_it": True, "is_predictive_model": True},
        )
        self.assertIn("source_attributes_required", assess(uc, FWS).obligations)

    def test_local_tuning_triggers_local_validation(self):
        uc = UseCase(name="tuned", attributes={"locally_tuned": True})
        self.assertIn("local_validation_required", assess(uc, FWS).obligations)

    def test_not_in_certified_health_it_does_not_trigger(self):
        uc = UseCase(
            name="standalone",
            attributes={"surfaced_in_certified_health_it": False, "is_predictive_model": True},
        )
        self.assertNotIn("source_attributes_required", assess(uc, FWS).obligations)


class TestEuTiering(unittest.TestCase):
    def test_emergency_triage_is_high_risk(self):
        uc = UseCase(name="triage", attributes={"clinical_function": "emergency_triage"})
        self.assertEqual(assess(uc, FWS).eu_tier, "high")

    def test_prohibited_dominates_high(self):
        uc = UseCase(
            name="both",
            attributes={
                "clinical_function": "emergency_triage",
                "performs_social_scoring": True,
            },
        )
        result = assess(uc, FWS)
        self.assertEqual(result.eu_tier, "unacceptable")
        self.assertTrue(result.blocking)

    def test_blocking_case_says_stop_at_the_top(self):
        uc = UseCase(name="banned", attributes={"performs_social_scoring": True})
        text = render(assess(uc, FWS), FWS)
        self.assertIn("STOP.", text)


class TestRealCase(unittest.TestCase):
    """The Epic sepsis archetype must reproduce the known governance failures."""

    def setUp(self):
        import yaml
        raw = yaml.safe_load((ROOT / "cases" / "epic_sepsis_model.yaml").read_text())
        self.result = assess(UseCase.from_dict(raw), FWS)

    def test_flags_device_question(self):
        self.assertEqual(self.result.fda_posture, "likely_device")

    def test_demands_source_attributes_and_local_validation(self):
        self.assertIn("source_attributes_required", self.result.obligations)
        self.assertIn("local_validation_required", self.result.obligations)

    def test_requires_external_validation_and_drift_controls(self):
        ids = {c["control"] for c in self.result.controls}
        self.assertIn("MEASURE-2.3", ids, "external validation was the documented failure")
        self.assertIn("MANAGE-4.1", ids, "drift monitoring")
        self.assertIn("MANAGE-2.4", ids, "must be able to turn it off")

    def test_opinionated_controls_are_labelled_as_opinion(self):
        for c in self.result.controls:
            self.assertEqual(c["source"], "opinionated baseline (not a citation)")

    def test_dossier_renders(self):
        text = render(self.result, FWS)
        self.assertIn("AI Governance Dossier", text)
        self.assertIn("not legal advice", text)


class TestDocsDoNotDrift(unittest.TestCase):
    """The README quotes a live rule. A quoted rule that has drifted from the
    real one is the exact failure this whole project is about, so it is pinned
    rather than trusted."""

    def test_readme_snippet_matches_the_real_rule(self):
        readme = (ROOT / "README.md").read_text()
        rule = next(r for r in FWS["fda_samd"].rules if r.id == "fda-device-opaque-directive")
        # The gate is the part that drifted once already.
        self.assertIn("makes_clinical_claim", readme)
        self.assertIn("makes_clinical_claim", str(rule.when))
        self.assertIn("any_of", readme)
        self.assertIn("any_of", str(rule.when))

    def test_case_table_row_count_matches_case_files(self):
        n_cases = len(list((ROOT / "cases").glob("*.yaml")))
        readme = (ROOT / "README.md").read_text()
        table = readme[readme.index("| Case | Device posture"):]
        rows = [l for l in table.splitlines() if l.startswith("| ") and "---" not in l]
        self.assertEqual(len(rows) - 1, n_cases, "README case table is out of sync")


if __name__ == "__main__":
    unittest.main(verbosity=2)
