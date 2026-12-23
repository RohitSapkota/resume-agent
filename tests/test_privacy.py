"""Regression checks for the public demo and private build destinations."""

import subprocess
import tempfile
import unittest
from pathlib import Path

from resume_agent_crewai.pipeline import Options, run

ROOT = Path(__file__).resolve().parents[1]


class PrivacyTests(unittest.TestCase):
    def test_git_guard_blocks_tracked_or_stageable_outputs(self):
        with tempfile.TemporaryDirectory() as name:
            base = Path(name)
            subprocess.run(["git", "init", "--quiet", str(base)], check=True)
            (base / ".gitignore").write_text("output/\n", encoding="utf-8")
            site = base / "docs"
            site.mkdir()
            index = site / "index.html"
            index.write_text("Public page", encoding="utf-8")
            subprocess.run(["git", "add", "docs/index.html"], cwd=base, check=True)
            for dest in (site, base / "new-site"):
                with self.assertRaisesRegex(ValueError, "untracked and ignored"):
                    run(
                        Options(
                            "create_website",
                            ROOT / "examples/resume.txt",
                            offline=True,
                            out=base / "output",
                            site_dir=dest,
                        )
                    )
            self.assertEqual(index.read_text(encoding="utf-8"), "Public page")
            self.assertFalse((base / "output").exists())
            run(
                Options(
                    "create_website",
                    ROOT / "examples/resume.txt",
                    offline=True,
                    out=base / "output",
                )
            )
            visible = subprocess.check_output(
                ["git", "ls-files", "--others", "--exclude-standard", "output"], cwd=base
            )
            self.assertEqual(visible, b"")

    @unittest.skipUnless((ROOT / "docs/index.html").exists(), "No public demo in installed package")
    def test_public_demo_is_generated_only_from_the_fictional_example(self):
        with tempfile.TemporaryDirectory() as name:
            out = Path(name)
            run(
                Options(
                    "create_website",
                    ROOT / "examples/resume.txt",
                    job=ROOT / "examples/job.txt",
                    offline=True,
                    out=out,
                )
            )
            for asset in (out / "site").iterdir():
                self.assertTrue(
                    asset.read_text(encoding="utf-8")
                    == (ROOT / "docs" / asset.name).read_text(encoding="utf-8"),
                    f"{asset.name} differs from the public example. Check for personal data.",
                )
