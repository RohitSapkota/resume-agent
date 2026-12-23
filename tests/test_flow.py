"""Exercise actual CrewAI tasks, contexts and flow routing without provider calls."""

import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import httpx

from resume_agent_crewai.pipeline import Options, run


class FlowTests(unittest.TestCase):
    def test_both_crews_with_simulated_providers(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(
                os.environ,
                {
                    "OPENAI_API_KEY": "fake",
                    "GEMINI_API_KEY": "fake",
                    "RESUME_READER_MODEL": "gemini/gemini-3-flash-preview",
                    "RESUME_EDITOR_MODEL": "openai/gpt-5-mini",
                    "CREWAI_DISABLE_TELEMETRY": "true",
                    "CREWAI_TRACING_ENABLED": "false",
                    "CREWAI_STORAGE_DIR": directory,
                    "OTEL_SDK_DISABLED": "true",
                    "PYTHON_DOTENV_DISABLED": "1",
                },
            ),
        ):
            root = Path(directory)
            resume = root / "resume.txt"
            resume.write_text(
                "Alex Morgan\nalex@example.com\nExperience\n"
                "- Built and maintained automated tests for 5 teams.\n"
                "- Reduced deployment time by 20% using Python.\n"
                "Certifications\n- Computing fundamentals",
                encoding="utf-8",
            )
            proposal = json.dumps(
                {
                    "feedback_items": [
                        {
                            "category": "clarity",
                            "severity": "high",
                            "issue": "Repetition",
                            "recommendation": "Explain what changed. <script>alert(1)</script>",
                        }
                    ],
                    "edits": [
                        {
                            "line": 4,
                            "replacement": "Built automated tests for 5 teams.",
                            "reason": "Shorten",
                        },
                        {
                            "line": 5,
                            "replacement": "Reduced deployment time by 90% using Python.",
                            "reason": "Unsupported",
                        },
                    ],
                    "additions": [{"section_line": 6, "quote": "New credential 2025"}],
                    "skipped_user_updates": [],
                }
            )
            opts = Options(
                "update_resume", resume, out=root / "result", request="Add New credential 2025"
            )
            replies = iter(["Draft", "Review", proposal, "Top two", '{"lines":[4]}'])

            def reply(request, **kwargs):
                answer = "Final Answer: " + next(replies)
                if request.url.host == "generativelanguage.googleapis.com":
                    payload = {
                        "candidates": [
                            {
                                "content": {"role": "model", "parts": [{"text": answer}]},
                                "finishReason": "STOP",
                            }
                        ]
                    }
                elif request.url.host == "api.openai.com":
                    payload = {
                        "id": "mock",
                        "model": "gpt-5-mini",
                        "object": "chat.completion",
                        "created": 1,
                        "choices": [
                            {
                                "index": 0,
                                "message": {"role": "assistant", "content": answer},
                                "finish_reason": "stop",
                            }
                        ],
                    }
                else:
                    self.fail(f"Unexpected provider {request.url.host}")
                return httpx.Response(200, json=payload, request=request)

            with patch.object(httpx.Client, "send", side_effect=reply) as calls:
                self.assertFalse(run(opts)["cache"]["hit"])
                self.assertEqual(calls.call_count, 3)
                site = replace(opts, action="create_website")
                self.assertTrue(run(site)["cache"]["hit"])
                self.assertEqual(calls.call_count, 5)
                self.assertTrue(run(site)["cache"]["hit"])
                self.assertEqual(calls.call_count, 5)
            result = (opts.out / "site/index.html").read_text(encoding="utf-8")
            self.assertIn("Built automated tests for 5 teams.", result)
            self.assertIn("Highlights", result)
            self.assertIn("New credential 2025", result)
            self.assertIn("20%", result)
            self.assertNotIn("90%", result)
            notes = (opts.out / "review.html").read_text(encoding="utf-8")
            self.assertNotIn("<script>", notes)
            self.assertIn("Held for review", notes)
            self.assertIn("90%", notes)
            self.assertEqual(os.environ["CREWAI_STORAGE_DIR"], directory)
