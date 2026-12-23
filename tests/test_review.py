import unittest

from resume_agent_crewai.review import analyse


class ReviewTests(unittest.TestCase):
    def test_evidence_prefers_work_and_preserves_the_source(self):
        evidence = "● Built Kubernetes clusters on Amazon Web Services for 12 teams."
        text = f"Lee\nlee@example.org\nSkills\n- AWS, k8s\nExperience\n{evidence}"
        result = analyse(text, "K8s, Azure, AWS, Kubernetes, Terraform, aws.")
        self.assertEqual(
            result["matched_terms"],
            [{"term": "K8s", "evidence": evidence}, {"term": "AWS", "evidence": evidence}],
        )
        self.assertEqual(result["missing_terms"], ["Azure", "Terraform"])
        self.assertEqual(result["feedback_items"][0]["category"], "ats")
        self.assertIn("Azure", result["feedback_items"][0]["issue"])

    def test_technical_punctuation_and_word_boundaries(self):
        text = "Experience\n- Built software using JavaScript, C++, C#, .NET, GitHub Actions and NoSQL."
        result = analyse(text, "Java, JavaScript, C, C++, C#, .NET, GitHub, Git, SQL, NoSQL.")
        self.assertEqual(result["missing_terms"], ["Java", "C", "Git", "SQL"])
        self.assertEqual(
            [m["term"] for m in result["matched_terms"]],
            ["JavaScript", "C++", "C#", ".NET", "GitHub", "NoSQL"],
        )

    def test_aliases_spacing_and_spelling(self):
        result = analyse(
            "Projects\n- Used IaC, CI/CD, Postgres and Google Cloud for data visualisation.",
            "Infrastructure-as-code, CI / CD, PostgreSQL, GCP, data visualization",
        )
        self.assertEqual(result["missing_terms"], [])
        self.assertEqual(len(result["matched_terms"]), 5)

    def test_niche_terms_from_explicit_skill_lists(self):
        result = analyse(
            "Experience\n- Designed fixtures in Onshape.",
            "Preferred skills: Onshape, Autodesk Inventor and Python.",
        )
        self.assertEqual([m["term"] for m in result["matched_terms"]], ["Onshape"])
        self.assertEqual(result["missing_terms"], ["Autodesk Inventor", "Python"])

    def test_contacts_and_urls_are_not_skill_evidence(self):
        result = analyse(
            "java@example.org | https://github.com/rust\nI go to R&D meetings.",
            "Java, Rust, GitHub, R, Go",
        )
        self.assertEqual(result["matched_terms"], [])
        self.assertEqual(result["missing_terms"], ["Java", "Rust", "GitHub", "R", "Go"])

    def test_experience_does_not_borrow_metrics_from_credentials(self):
        text = (
            "Terry\nterry@example.org\nWork Experience\n"
            "- Responsible for customer support in 2024.\n"
            "Certifications\n- Level 2 support (2024)"
        )
        result = analyse(text)
        self.assertEqual(
            {item["category"] for item in result["feedback_items"]}, {"impact", "clarity"}
        )
        self.assertEqual(result["matched_terms"], [])
        self.assertEqual(result["missing_terms"], [])

    def test_duplicate_feedback_refers_to_original_bullet(self):
        result = analyse("Projects\n- Tested 12 releases.\n- tested  12 releases")
        issues = [item["issue"] for item in result["feedback_items"]]
        self.assertTrue(
            any("repeated" in issue and "tested  12 releases" in issue for issue in issues)
        )
        self.assertTrue(any("email" in issue for issue in issues))

    def test_dense_roles_and_credentials_have_separate_counts(self):
        work = "\n".join(f"- Improved service {i}." for i in range(7))
        credentials = "\n".join(f"- Training {i}" for i in range(9))
        result = analyse(f"Professional Experience\n{work}\nCertifications\n{credentials}")
        issues = [item["issue"] for item in result["feedback_items"]]
        self.assertTrue(any("7 consecutive" in issue for issue in issues))
        self.assertTrue(any("9 bullets" in issue for issue in issues))

    def test_skill_advice_requires_distinct_terms(self):
        base = "Experience\n- Used Kubernetes, K8s, kubernetes and AWS."
        report = analyse(base)
        self.assertFalse(any(i["category"] == "skills" for i in report["feedback_items"]))
        report = analyse(base + "\n- Wrote tests in Python.")
        self.assertTrue(any(i["category"] == "skills" for i in report["feedback_items"]))

    def test_listing_a_skill_alone_is_different_from_demonstrating_it(self):
        text = (
            "Sam\nsam@example.org\nSkills: Docker, Python\nExperience\n- Tested 3 Python modules."
        )
        result = analyse(text, "Docker and Python")
        issue = result["feedback_items"][0]["issue"]
        self.assertIn("Docker", issue)
        self.assertNotIn("Python", issue)

    def test_unrecognised_job_returns_explanation(self):
        result = analyse("Experience\n- Delivered 4 releases.", "Punctual and driven.")
        self.assertTrue(any(item["category"] == "ats" for item in result["feedback_items"]))
        self.assertEqual(result["matched_terms"], [])
        self.assertEqual(result["missing_terms"], [])

    def test_clean_resume_has_actionable_review_and_no_invented_score(self):
        text = "Kim\nkim@example.org\nSelected projects\n- Reduced errors by 32% with Python."
        result = analyse(text, "Python")
        self.assertEqual(set(result), {"feedback_items", "matched_terms", "missing_terms"})
        self.assertEqual(len(result["feedback_items"]), 1)
        self.assertEqual(result["feedback_items"][0]["severity"], "low")
        self.assertIn("32%", result["feedback_items"][0]["issue"])

    def test_empty_text(self):
        with self.assertRaisesRegex(ValueError, "resume text"):
            analyse("  \n ")
