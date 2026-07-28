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
        uc = UseCase(name="opaque score", attributes={"rationale_reviewable": False})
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
