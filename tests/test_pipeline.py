import json
import os
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from resume_agent_crewai.main import _trigger
from resume_agent_crewai.pipeline import Options, Plan, run
from resume_agent_crewai.revision import Feedback, Proposal
from resume_agent_crewai.tools import extract_pdf, render_pdf


class PipelineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "source.pdf"
        self.text = (
            "Alex Morgan\nalex@example.com\nExperience\n- Built Python services for 15 teams."
        )
        self.source.write_bytes(render_pdf(self.text))
        self.out = self.root / "private"
        self.opts = Options("update_resume", self.source, out=self.out)
        self.job = self.root / "job.txt"
        self.job.write_text("Python and Terraform. Confidential role.", encoding="utf-8")
        self.proposal = Proposal(
            feedback_items=[
                Feedback(category="clarity", severity="high", issue="A", recommendation="B")
            ],
            edits=[],
        )
        self.patched = patch("resume_agent_crewai.pipeline.load_dotenv")
        self.patched.start()
        self.addCleanup(self.patched.stop)

    def fake_review(self, options, source, job, key, cached):
        return Plan(key=key, proposal=self.proposal)

    def read(self, name):
        return (self.out / name).read_text(encoding="utf-8")

    def test_website_does_not_publish_private_notes_or_paths(self):
        site = self.root / "public"
        with patch("resume_agent_crewai.pipeline._generate", side_effect=AssertionError):
            run(
                replace(
                    self.opts, action="create_website", offline=True, site_dir=site, job=self.job
                )
            )
        self.assertEqual(
            {p.name for p in site.iterdir()}, {"index.html", "styles.css", "script.js"}
        )
        html = (site / "index.html").read_text(encoding="utf-8")
        self.assertIn("Built Python", html)
        self.assertIn("Highlights", html)
        self.assertNotIn("Terraform", html)
        self.assertNotIn(str(self.root), html)
        self.assertIn("Terraform", self.read("review.html"))
        self.assertEqual(json.loads(self.read("review.json"))["missing_terms"], ["Terraform"])
        self.assertFalse((self.out / ".cache").exists())

    def test_cache_recreates_correct_pdf_after_intervening_run_or_deletion(self):
        with patch("resume_agent_crewai.pipeline._generate", side_effect=self.fake_review) as gen:
            original = run(self.opts)["cache"]
            other = self.root / "other.txt"
            other.write_text(self.text.replace("Alex", "Jordan"), encoding="utf-8")
            run(replace(self.opts, resume=other))
            pdf = self.out / "resume_updated.pdf"
            self.assertIn("Jordan", extract_pdf(pdf.read_bytes()))
            self.assertTrue(run(self.opts)["cache"]["hit"])
            self.assertEqual(extract_pdf(pdf.read_bytes()), self.text)
            pdf.unlink()
            self.assertTrue(run(self.opts)["cache"]["hit"])
            self.assertEqual(extract_pdf(pdf.read_bytes()), self.text)
            self.assertEqual(gen.call_count, 2)
            cache = self.out / ".cache" / (original["key"] + ".json")
            self.assertNotIn(str(self.root), cache.read_text(encoding="utf-8"))
            for invalid in ("{", "null", "[]", '{"key":"bad"}'):
                cache.write_text(invalid, encoding="utf-8")
                self.assertFalse(run(self.opts)["cache"]["hit"])

    def test_cache_key_includes_request_job_and_model(self):
        with patch("resume_agent_crewai.pipeline._generate", side_effect=self.fake_review):
            baseline = run(self.opts)["cache"]["key"]
            for opts in (
                replace(self.opts, job=self.job),
                replace(self.opts, request="Cut filler"),
            ):
                self.assertNotEqual(run(opts)["cache"]["key"], baseline)
            with patch.dict(os.environ, {"RESUME_READER_MODEL": "openai/different"}):
                self.assertNotEqual(run(self.opts)["cache"]["key"], baseline)
            self.assertFalse(run(replace(self.opts, refresh=True))["cache"]["hit"])

    def test_failed_render_leaves_previous_output_intact(self):
        opts = replace(self.opts, offline=True)
        run(opts)
        before = {p: p.read_bytes() for p in self.out.iterdir()}
        with (
            patch("resume_agent_crewai.pipeline.render_site", side_effect=ValueError("site")),
            self.assertRaisesRegex(ValueError, "site"),
        ):
            run(replace(opts, action="create_website"))
        self.assertEqual({p: p.read_bytes() for p in self.out.iterdir()}, before)

    def test_never_overwrite_input_or_mix_site_and_private_files(self):
        self.out.mkdir()
        source = self.out / "resume_updated.pdf"
        source.write_bytes(self.source.read_bytes())
        with self.assertRaisesRegex(ValueError, "overwrite"):
            run(replace(self.opts, resume=source, offline=True))
        self.assertEqual(source.read_bytes(), self.source.read_bytes())
        for dest in (self.out, self.root, self.out / ".cache"):
            with self.assertRaisesRegex(ValueError, "separate"):
                run(replace(self.opts, action="create_website", offline=True, site_dir=dest))

    def test_api_key_preflight_and_offline_options(self):
        with (
            patch.dict(os.environ, {"GEMINI_API_KEY": "", "OPENAI_API_KEY": ""}),
            self.assertRaisesRegex(ValueError, "--offline"),
        ):
            run(self.opts)
        with self.assertRaisesRegex(ValueError, "require AI"):
            run(replace(self.opts, offline=True, request="edit"))
        self.assertFalse(self.out.exists())

    def test_trigger_aliases_and_invalid_types(self):
        self.assertEqual(_trigger('{"action":"create website"}').action, "create_website")
        self.assertEqual(_trigger('{"user_action":"improve my CV"}').action, "update_resume")
        for raw in ("{}", "no", "null", "[]", '{"path":"website","offline":"false"}'):
            with self.assertRaises(ValueError):
                _trigger(raw)

    def test_cli_and_trigger_work_with_closed_stdin_and_no_credentials(self):
        for command in (
            [
                "-m",
                "resume_agent_crewai.main",
                "update_resume",
                "--offline",
                "--resume",
                str(self.source),
            ],
            [
                "-c",
                "from resume_agent_crewai.main import run_with_trigger;run_with_trigger()",
                json.dumps(
                    {"user_path": "create_website", "resume": str(self.source), "offline": True}
                ),
            ],
        ):
            result = subprocess.run(
                [sys.executable, *command],
                cwd=self.root,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Local checks complete", result.stdout)
            self.assertNotIn("alex@example.com", result.stdout)
        self.assertTrue((self.root / "output/site/index.html").is_file())
