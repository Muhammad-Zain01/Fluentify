"""Coaching validation, evidence provenance and recurrence across conversations."""

import unittest
from uuid import uuid4

from app.domain.progress import SKILL_KEYS, AnalysedSegment, SegmentAnalysis
from app.domain.progress_coaching import CoachingReport, ReportDraft, coaching_evidence, report_json_schema


def segment(session_id, *, mistakes=None, weaknesses=None):
    raw = {
        "evidence": "high",
        "skills": {key: {"score": 55, "cefr": 3.2, "note": "An observed skill."} for key in SKILL_KEYS},
        "strengths": [],
        "weaknesses": weaknesses or [],
        "mistakes": mistakes or [],
        "vocabulary_notes": [],
        "topics": ["work"],
        "summary": "Connected explanations.",
    }
    return AnalysedSegment(200, SegmentAnalysis.model_validate(raw), session_id)


def mistake(quote="he work", pattern="subject_verb_agreement"):
    return {"pattern": pattern, "said": quote, "better": "he works", "why": "Match the subject and verb."}


def draft(key="pattern:subject_verb_agreement"):
    return {
        "summary": "You can explain familiar ideas. Agreement errors recur in everyday sentences.",
        "skill_notes": {key: "An observed skill." for key in SKILL_KEYS},
        "priorities": [
            {
                "evidence_key": key,
                "title": "Match the subject and verb in everyday descriptions",
                "rationale": "Repeated agreement errors affect sentences you use across topics.",
                "practice_steps": [
                    "Describe ten things a teammate does.",
                    "Review each verb, then retry without hints.",
                ],
                "minutes": 5,
                "target": {
                    "attempts": 10,
                    "successes": 8,
                    "criterion": "Use agreement correctly without hints.",
                },
                "next_check": "Describe another person's weekend and check ten new sentences.",
            }
        ],
    }


class CoachingEvidenceTests(unittest.TestCase):
    def test_distinct_examples_and_sessions_are_counted_without_double_counting_weaknesses(self):
        first, second = uuid4(), uuid4()
        evidence = coaching_evidence(
            [
                segment(
                    first,
                    mistakes=[mistake(), mistake()],
                    weaknesses=[
                        {
                            "skill": "grammar",
                            "quote": "he work",
                            "better": "he works",
                            "note": "Agreement.",
                        }
                    ],
                ),
                segment(first, mistakes=[mistake(), mistake("she play")]),
                segment(second, mistakes=[mistake()]),
            ],
            previous_keys={"pattern:subject_verb_agreement"},
        )
        self.assertEqual(list(evidence), ["pattern:subject_verb_agreement"])
        item = evidence["pattern:subject_verb_agreement"]
        self.assertEqual((item.detected_examples, item.session_count), (3, 2))
        self.assertTrue(item.seen_previously)
        self.assertEqual({example.session_id for example in item.examples}, {first, second})

    def test_broader_fluency_and_coherence_observations_are_supported(self):
        evidence = coaching_evidence(
            [
                segment(
                    uuid4(),
                    weaknesses=[
                        {
                            "skill": "coherence",
                            "quote": "one idea another idea",
                            "better": "One idea leads to another.",
                            "note": "Ideas need a clear connection.",
                        }
                    ],
                )
            ],
            previous_keys=set(),
        )
        item = evidence["skill:coherence"]
        self.assertEqual((item.skill, item.kind, item.session_count), ("coherence", "skill_observation", 1))
        self.assertFalse(item.seen_previously)
        self.assertEqual(item.examples[0].quote, "one idea another idea")

    def test_resolved_priorities_use_authoritative_evidence(self):
        session_id = uuid4()
        evidence = coaching_evidence([segment(session_id, mistakes=[mistake()])], previous_keys=set())
        report = ReportDraft.model_validate(draft()).resolve(evidence)
        priority = report.priorities[0]
        self.assertEqual(priority.evidence.examples[0].session_id, session_id)
        self.assertEqual(priority.evidence.detected_examples, 1)
        self.assertEqual((priority.target.successes, priority.target.attempts), (8, 10))

    def test_unknown_duplicate_and_missing_evidence_are_rejected(self):
        evidence = coaching_evidence([segment(uuid4(), mistakes=[mistake()])], previous_keys=set())
        with self.assertRaises(ValueError):
            ReportDraft.model_validate(draft("invented")).resolve(evidence)
        repeated = draft()
        repeated["priorities"] *= 2
        with self.assertRaises(ValueError):
            ReportDraft.model_validate(repeated).resolve(evidence)
        for invalid in [dict(draft(), priorities=[]), dict(draft(), skill_notes={})]:
            with self.assertRaises(ValueError):
                ReportDraft.model_validate(invalid).resolve(evidence)
        with self.assertRaises(ValueError):
            ReportDraft.model_validate(draft()).resolve({})

    def test_no_evidence_allows_no_plan_without_fabricating_advice(self):
        report = ReportDraft.model_validate(dict(draft(), priorities=[])).resolve({})
        self.assertEqual(report.priorities, [])

    def test_impossible_targets_unbounded_plans_and_invented_counts_are_rejected(self):
        for update in [
            {"target": {"attempts": 5, "successes": 8, "criterion": "Correct without hints."}},
            {"target": {"attempts": 0, "successes": 0, "criterion": "Correct without hints."}},
            {"minutes": 90},
            {"minutes": "5"},
            {"practice_steps": ["Practise more."]},
            {"detected_examples": 99},
        ]:
            invalid = draft()
            invalid["priorities"][0].update(update)
            with self.subTest(update=update), self.assertRaises(ValueError):
                ReportDraft.model_validate(invalid)
        too_many = draft()
        too_many["priorities"] *= 3
        with self.assertRaises(ValueError):
            ReportDraft.model_validate(too_many)

    def test_generated_schema_requires_all_fields_and_forbids_unknown_fields(self):
        schema = report_json_schema()
        for model in [schema, *schema["$defs"].values()]:
            if model.get("type") == "object":
                self.assertFalse(model["additionalProperties"])
                self.assertEqual(set(model["required"]), set(model["properties"]))
        self.assertEqual(schema["properties"]["priorities"]["maxItems"], 2)

    def test_new_overviews_are_concise_without_restricting_historical_report_content(self):
        for field, length in [("summary", 241), ("title", 81), ("rationale", 161)]:
            invalid = draft()
            if field == "summary":
                invalid[field] = "x" * length
            else:
                invalid["priorities"][0][field] = "x" * length
            with self.subTest(field=field), self.assertRaises(ValueError):
                ReportDraft.model_validate(invalid)
        evidence = coaching_evidence([segment(uuid4(), mistakes=[mistake()])], previous_keys=set())
        historical = ReportDraft.model_validate(draft()).resolve(evidence).model_dump(mode="json")
        historical["summary"] = "Original assessment. " * 30
        historical["priorities"][0]["title"] = "x" * 100
        historical["priorities"][0]["rationale"] = ("Original rationale. " * 20).strip()
        saved = CoachingReport.model_validate(historical)
        self.assertEqual(saved.summary, historical["summary"])
        self.assertEqual(saved.priorities[0].rationale, historical["priorities"][0]["rationale"])
