"""Study plan validation, evidence provenance, time shares and recurrence across conversations."""

import unittest
from uuid import uuid4

from app.domain.progress import SKILL_KEYS, SKILLS, AnalysedSegment, SegmentAnalysis, SkillResult
from app.domain.progress_coaching import (
    StudyPlanDraft,
    coaching_evidence,
    report_json_schema,
    skill_plan,
    strength_evidence,
)

SCORES = [SkillResult(skill.key, skill.label, 55, 3.2) for skill in SKILLS]


def segment(session_id, *, mistakes=None, weaknesses=None, strengths=None):
    raw = {
        "evidence": "high",
        "skills": {key: {"score": 55, "cefr": 3.2, "note": "An observed skill."} for key in SKILL_KEYS},
        "strengths": strengths or [],
        "weaknesses": weaknesses or [],
        "mistakes": mistakes or [],
        "vocabulary_notes": [],
        "topics": ["work"],
        "summary": "Connected explanations.",
    }
    return AnalysedSegment(200, SegmentAnalysis.model_validate(raw), session_id)


def mistake(quote="he work", pattern="subject_verb_agreement"):
    return {"pattern": pattern, "said": quote, "better": "he works", "why": "Match the subject and verb."}


STRENGTH = {"skill": "vocabulary", "quote": "edge cases", "note": "Precise."}


def draft(keys=("pattern:subject_verb_agreement",), **overrides):
    value = {
        "summary": "You explain familiar ideas well. Small grammar slips make some sentences harder to follow.",
        "skills": {
            key: {"note": "An observed skill.", "action": "Keep practising it."} for key in SKILL_KEYS
        },
        "strengths": [
            {"skill": "vocabulary", "title": "Precise work vocabulary", "detail": "You name things exactly."}
        ],
        "focus_areas": [
            {
                "skill": "grammar",
                "title": "Keep everyday sentences grammatically complete",
                "why": "Listeners follow who did what without guessing.",
                "practice": [
                    "Describe a teammate's day in five sentences.",
                    "Check each verb and small word, then say it again.",
                ],
                "evidence_keys": list(keys),
            }
        ],
    }
    value.update(overrides)
    return value


def resolve(raw, segments):
    return StudyPlanDraft.model_validate(raw).resolve(
        SCORES, coaching_evidence(segments, previous_keys=set()), strength_evidence(segments)
    )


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

    def test_focus_areas_group_related_findings_with_authoritative_evidence(self):
        session_id = uuid4()
        segments = [
            segment(
                session_id,
                mistakes=[mistake(), mistake("a engineer", "articles")],
                strengths=[STRENGTH],
            )
        ]
        plan = resolve(draft(("pattern:subject_verb_agreement", "pattern:articles")), segments)
        area = plan.focus_areas[0]
        self.assertEqual(
            [item.key for item in area.evidence], ["pattern:subject_verb_agreement", "pattern:articles"]
        )
        self.assertEqual(area.evidence[0].examples[0].session_id, session_id)
        self.assertEqual(plan.strengths[0].quotes[0].quote, "edge cases")
        self.assertEqual(plan.skill_notes["grammar"], "An observed skill.")

    def test_skill_plan_gives_focus_the_most_time_and_strengths_the_least(self):
        actions = {key: "Do it." for key in SKILL_KEYS}
        plan = skill_plan(SCORES, actions, ["grammar", "fluency"], ["vocabulary"])
        self.assertEqual(sum(item.time_share for item in plan), 100)
        self.assertEqual(
            [(item.skill, item.role) for item in plan[:2]], [("grammar", "focus"), ("fluency", "focus")]
        )
        self.assertEqual((plan[-1].skill, plan[-1].role), ("vocabulary", "strength"))
        tied = skill_plan(SCORES, actions, ["grammar", "fluency", "naturalness"], [])
        self.assertEqual([item.skill for item in tied[:3]], ["grammar", "fluency", "naturalness"])
        self.assertTrue(all(item.time_share % 5 == 0 for item in plan))
        even = skill_plan(SCORES, actions, [], [])
        self.assertEqual({item.time_share for item in even}, {20})
        self.assertEqual({item.role for item in even}, {"steady"})

    def test_invented_reused_or_contradictory_choices_are_rejected(self):
        segments = [segment(uuid4(), mistakes=[mistake()], strengths=[STRENGTH])]
        invalid = [
            draft(("invented",)),
            draft(focus_areas=[draft()["focus_areas"][0]] * 2),
            draft(focus_areas=[]),
            draft(skills={}),
            draft(strengths=[{"skill": "grammar", "title": "Grammar", "detail": "Also a focus."}]),
            draft(strengths=[{"skill": "fluency", "title": "Fluent", "detail": "No quotes for it."}]),
        ]
        for raw in invalid:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                resolve(raw, segments)

    def test_no_evidence_allows_no_focus_without_fabricating_advice(self):
        plan = resolve(draft(focus_areas=[], strengths=[]), [segment(uuid4())])
        self.assertEqual((plan.focus_areas, plan.strengths), ([], []))
        self.assertEqual({item.role for item in plan.skill_plan}, {"steady"})

    def test_overviews_stay_short_and_bounded(self):
        for update in [
            {"summary": "x" * 241},
            {"focus_areas": [dict(draft()["focus_areas"][0], title="x" * 81)]},
            {"focus_areas": [dict(draft()["focus_areas"][0], practice=["Practise more."])]},
            {"focus_areas": [draft()["focus_areas"][0]] * 4},
        ]:
            with self.subTest(update=list(update)), self.assertRaises(ValueError):
                StudyPlanDraft.model_validate(draft(**update))

    def test_generated_schema_requires_all_fields_and_forbids_unknown_fields(self):
        schema = report_json_schema()
        for model in [schema, schema["properties"]["skills"], *schema["$defs"].values()]:
            if model.get("type") == "object":
                self.assertFalse(model["additionalProperties"])
                self.assertEqual(set(model["required"]), set(model["properties"]))
        self.assertEqual(schema["properties"]["focus_areas"]["maxItems"], 3)
