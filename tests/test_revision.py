import unittest

from resume_agent_crewai.revision import (
    Addition,
    Edit,
    Feedback,
    Proposal,
    Selection,
    apply_proposal,
    local_highlights,
    parse_response,
    select_highlights,
)


class RevisionTests(unittest.TestCase):
    source = (
        "Alex Example\nalex@example.com\nExperience\nEngineer | 2022 - Present\n"
        "- Helped the team reduce latency by ~20% with Python.\n"
        "- Built and maintained tests for the billing service.\nCertifications"
    )

    def setUp(self):
        self.proposal = Proposal(
            feedback_items=[
                Feedback(
                    category="impact", severity="low", issue="Scope", recommendation="Check impact"
                )
            ],
            edits=[],
        )

    def test_only_supported_edits_are_applied(self):
        for line, value in [
            (1, "Someone Else"),
            (2, "else@example.test"),
            (3, "Projects"),
            (4, "Engineer | 2019 - Present"),
            (100, "New line"),
            (5, "Helped the team reduce latency by ~90% with Python."),
            (5, "Helped the team reduce latency by 20% with Python."),
            (5, "Helped the team reduce latency by ~20% with Python and Kubernetes."),
            (5, "Reduce latency by ~20% with Python."),
            (6, "Built tests.\n- Added a line."),
            (6, "- Built tests for the billing service."),
        ]:
            with self.subTest(line=line, replacement=value):
                self.proposal.edits = [Edit(line=line, replacement=value, reason="Test")]
                revised, changes = apply_proposal(self.source, "", self.proposal)
                self.assertEqual(revised, self.source)
                self.assertTrue(changes[0]["blocked"])

    def test_duplicate_edit_is_ambiguous(self):
        edit = Edit(line=6, replacement="Built tests for the billing service.", reason="Shorter")
        self.proposal.edits = [edit, edit]
        self.assertEqual(apply_proposal(self.source, "", self.proposal)[0], self.source)

    def test_only_explicit_additions_and_stable_line_numbers(self):
        self.proposal.additions = [
            Addition(section_line=3, quote="Migrated an API"),
            Addition(section_line=7, quote="Certificate A"),
            Addition(section_line=7, quote="Certificate B"),
            Addition(section_line=7, quote="Certificate A"),
            Addition(section_line=4, quote="Other"),
        ]
        revised, changes = apply_proposal(
            self.source,
            "Add: Migrated an API\nInclude: Certificate A\nDo not add Certificate B\nAdd: Other",
            self.proposal,
        )
        self.assertIn("Experience\n- Migrated an API\nEngineer", revised)
        self.assertTrue(revised.endswith("Certifications\n- Certificate A"))
        self.assertEqual(sum(bool(c["blocked"]) for c in changes), 3)

    def test_strict_schema_and_no_pii_in_errors(self):
        fenced = "```json\n" + self.proposal.model_dump_json() + "\n```"
        self.assertEqual(parse_response(fenced, Proposal, "Review"), self.proposal)
        for raw in (
            "[]",
            'junk {"lines":[]}',
            '{"lines":["2"]}',
            '{"lines":[0]}',
            '{"lines":[],"private@example.com":"data"}',
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError) as exc:
                parse_response(raw, Selection, "Website")
            self.assertNotIn("private@example.com", str(exc.exception))

    def test_only_verbatim_highlights(self):
        self.assertEqual(
            local_highlights(self.source, []), select_highlights(self.source, Selection(lines=[5]))
        )
        for ids in ([1], [2], [100], [5, 5]):
            with self.assertRaises(ValueError):
                select_highlights(self.source, Selection(lines=ids))
