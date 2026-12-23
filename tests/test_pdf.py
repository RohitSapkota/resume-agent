import os
import unittest
from io import BytesIO
from unittest.mock import patch

from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen.canvas import Canvas

from resume_agent_crewai.sections import is_section_heading
from resume_agent_crewai.tools import extract_pdf, render_pdf


class PdfTests(unittest.TestCase):
    def test_wrapped_summary_and_skill_rows_keep_their_sections(self):
        output = BytesIO()
        canvas = Canvas(output)
        for index, line in enumerate(
            [
                "Sam Example",
                "Summary",
                "Maintains tools for",
                "delivery teams.",
                "Technical Skills",
                "Cloud: Deployment automation",
                "(Python), Docker",
                "Languages: SQL",
                "Community & Leadership",
                "- Taught version-",
                "controlled workflows.",
                "Courses & Training",
                "- Engineering",
            ]
        ):
            canvas.drawString(68 if line == "controlled workflows." else 50, 740 - 18 * index, line)
        canvas.save()
        text = extract_pdf(output.getvalue())
        self.assertIn("Maintains tools for delivery teams.", text)
        self.assertIn("Cloud: Deployment automation (Python), Docker\nLanguages: SQL", text)
        self.assertIn("Taught version-controlled workflows.", text)
        self.assertTrue(is_section_heading("Community & Leadership"))
        self.assertTrue(is_section_heading("Courses & Training"))

    def test_extracts_wrapped_bullets_without_swallowing_next_role(self):
        output = BytesIO()
        canvas = Canvas(output)
        canvas.drawString(50, 740, "Alex Sample")
        canvas.drawString(50, 720, "Experience")
        canvas.drawString(50, 700, "• Built an internal platform")
        canvas.drawString(65, 685, "for 20 teams.")
        canvas.drawString(50, 665, "Engineer | 2014 - 2016")
        canvas.drawString(50, 645, "- Planned migration")
        canvas.save()
        self.assertEqual(
            extract_pdf(output.getvalue()),
            "Alex Sample\nExperience\n- Built an internal platform for 20 teams.\n"
            "Engineer | 2014 - 2016\n- Planned migration",
        )

    def test_unicode_and_markup_are_literal_and_searchable(self):
        source = (
            "Zoë García\nzoe@example.test\nProfessional Summary\n"
            "R&D in São Paulo <b>literal tags</b>\nExperience\n"
            "National Centre for Applied Informatics - Senior Systems Engineer | 2023 - Present\n"
            "- Cut latency to <10 ms & increased output by 20%."
        )
        data = render_pdf(source)
        self.assertEqual(data, render_pdf(source))
        self.assertEqual(extract_pdf(data), source)
        self.assertNotIn("/Annots", PdfReader(BytesIO(data)).pages[0])

    def test_long_words_and_multiple_pages_preserve_text_and_order(self):
        lines = ["Alex Example", "Projects", "- " + "W" * 350]
        for i in range(50):
            lines.extend([f"Project {i}", f"- Created feature {i}"])
        source = "\n".join(lines)
        pages = PdfReader(BytesIO(render_pdf(source))).pages
        self.assertGreater(len(pages), 1)
        texts = [p.extract_text().strip() for p in pages]
        self.assertNotIn("W" * 80, texts[0])
        self.assertEqual("".join(source.split()), "".join("".join(texts).split()))
        for text in texts:
            self.assertNotRegex(text, r"Project \d+$", "Orphaned project title")

    def test_rejects_invalid_empty_scanned_and_encrypted_input(self):
        with self.assertRaisesRegex(ValueError, "PDF"):
            extract_pdf(b"not a PDF")
        with self.assertRaisesRegex(ValueError, "empty"):
            render_pdf(" \t\n")
        writer = PdfWriter()
        writer.add_blank_page(width=600, height=800)
        data = BytesIO()
        writer.write(data)
        with self.assertRaisesRegex(ValueError, "OCR"):
            extract_pdf(data.getvalue())
        writer.encrypt("secret")
        data = BytesIO()
        writer.write(data)
        with self.assertRaisesRegex(ValueError, "encrypted"):
            extract_pdf(data.getvalue())

    def test_missing_font_fails_instead_of_publishing_boxes(self):
        with (
            patch.dict(os.environ, {"RESUME_FONT_PATH": "nonexistent-font.ttf"}),
            self.assertRaisesRegex(ValueError, "RESUME_FONT_PATH"),
        ):
            render_pdf("Alex Sample")

    def test_heading_recognition(self):
        for title in ("Professional Summary", "  TECHNICAL SKILLS:", "Work History", "Projects"):
            self.assertTrue(is_section_heading(title))
        for text in (
            "AWS",
            "ALEX SAMPLE",
            "PLATFORM ENGINEER",
            "- Work history",
            "Lead | 2020 - 2024",
        ):
            self.assertFalse(is_section_heading(text))
