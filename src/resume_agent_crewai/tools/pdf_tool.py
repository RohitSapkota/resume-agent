"""Extract and render a single-column resume without handing file access to an agent."""

from __future__ import annotations

import os
import re
import unicodedata
from functools import lru_cache
from html import escape
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PyPdfError
from reportlab import __file__ as reportlab_path
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFError, TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate

from resume_agent_crewai.sections import is_section_heading

# Some WinAnsi-encoded PDFs expose the bullet as byte 0x7f through pypdf.
_BULLET = re.compile(r"^(?:[•●◦▪‣◆■\uf0b7\x7f]\s*|[-*+]\s+)(?=\S)")
_DASHES = str.maketrans({c: "-" for c in "‐‑‒–—"})
_ACCENT = HexColor("#006a68")
_YEAR = re.compile(r"\b(?:19|20)\d\d\b")


def _normalise(line: str) -> str:
    text = unicodedata.normalize("NFC", " ".join(line.split())).translate(_DASHES)
    return _BULLET.sub("- ", text)


def _logical_lines(page_text: str) -> list[str]:
    """Rejoin hanging bullet continuations; keep separate roles and headings apart."""
    lines: list[str] = []
    bullet_indent = None
    section = ""
    for raw in page_text.splitlines():
        text = _normalise(raw)
        if not text:
            continue
        indent = len(raw) - len(raw.lstrip())
        if is_section_heading(text):
            section = text.casefold().rstrip(":")
            bullet_indent = None
        elif text.startswith("- "):
            bullet_indent = indent
        elif lines and text.startswith("| ") and _YEAR.search(text):
            lines[-1] += " " + text
            bullet_indent = None
            continue
        elif bullet_indent is not None and indent > bullet_indent:
            # Keep suspended compounds ("data- and AI-driven") separate.
            join = lines[-1].endswith("-") and not text.startswith(("and ", "or "))
            lines[-1] += ("" if join else " ") + text
            continue
        elif (
            lines
            and bullet_indent is None
            and not is_section_heading(lines[-1])
            and (
                (
                    section.endswith(("summary", "profile", "objective"))
                    and not lines[-1].endswith((".", "!", "?"))
                )
                or (
                    section.endswith("skills")
                    and ":" in lines[-1]
                    and ":" not in text
                    and (text.startswith("(") or lines[-1].endswith(","))
                )
            )
        ):
            lines[-1] += " " + text
            continue
        else:
            bullet_indent = None
        lines.append(text)
    return lines


def extract_pdf(data: bytes) -> str:
    """Read a text PDF, failing early if a page needs OCR or decryption."""
    if b"%PDF-" not in data[:1024]:
        raise ValueError("Invalid resume PDF. Select a text-based PDF file.")
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise ValueError("The resume PDF is encrypted. Export an unencrypted copy.")
        lines = []
        for number, page in enumerate(reader.pages, start=1):
            # Layout mode preserves y-coordinates in PDFs that draw one word at a time.
            try:
                text = page.extract_text(
                    extraction_mode="layout", layout_mode_space_vertically=False
                )
            except (PyPdfError, IndexError, KeyError, TypeError, ValueError, ArithmeticError):
                text = ""
            if not text.strip():
                text = page.extract_text() or ""
            if not text.strip() or "\ufffd" in text or "\x00" in text:
                raise ValueError(
                    f"No reliable text on resume page {number}. "
                    "Remove blank pages, run OCR or export a searchable PDF."
                )
            lines.extend(_logical_lines(text))
    except (PyPdfError, IndexError, KeyError, TypeError, ArithmeticError) as exc:
        raise ValueError("Unable to read resume PDF. Re-export the document as a PDF.") from exc
    if not lines:
        raise ValueError("The resume PDF contains no text. Export a searchable PDF.")
    return "\n".join(lines)


@lru_cache(maxsize=8)
def _font(path: Path) -> TTFont:
    face = TTFont(f"Resume-{path.stem}", str(path))
    pdfmetrics.registerFont(face)
    return face


def _font_pair(text: str) -> tuple[str, str]:
    """Embed fonts with a Unicode mapping; never silently produce missing-glyph boxes."""
    bundled = Path(reportlab_path).parent / "fonts"
    supplemental = Path("/System/Library/Fonts/Supplemental")
    dejavu = Path("/usr/share/fonts/truetype/dejavu")
    windows = Path("C:/Windows/Fonts")
    candidates = [
        (bundled / "Vera.ttf", bundled / "VeraBd.ttf"),
        (dejavu / "DejaVuSans.ttf", dejavu / "DejaVuSans-Bold.ttf"),
        (supplemental / "Arial.ttf", supplemental / "Arial Bold.ttf"),
        (windows / "arial.ttf", windows / "arialbd.ttf"),
        (supplemental / "Arial Unicode.ttf", None),
        (windows / "arialuni.ttf", None),
    ]
    override = os.environ.get("RESUME_FONT_PATH")
    if override:
        candidates = [(Path(override).expanduser(), None)]
    required = set(map(ord, text))
    for regular, bold in candidates:
        if not regular.is_file():
            continue
        try:
            normal = _font(regular)
            if not all(normal.face.charToGlyph.get(code) for code in required):
                continue
            strong = _font(bold) if bold and bold.is_file() else normal
            if not all(strong.face.charToGlyph.get(code) for code in required):
                strong = normal
            return normal.fontName, strong.fontName
        except TTFError:
            continue
    raise ValueError(
        "No available font covers all resume characters. "
        "Set RESUME_FONT_PATH to a TrueType (.ttf) font supporting this text."
    )


def _styles(regular: str, bold: str) -> dict[str, ParagraphStyle]:
    body = ParagraphStyle(
        "body",
        fontName=regular,
        fontSize=10.5,
        leading=14.7,
        spaceAfter=4.5,
        textColor=HexColor("#26394b"),
        allowWidows=0,
        spaceShrinkage=0,
    )
    strong = ParagraphStyle(
        "role",
        parent=body,
        fontName=bold,
        fontSize=10.7,
        leading=15.1,
        textColor=HexColor("#10273d"),
        spaceBefore=8,
        keepWithNext=True,
    )
    return {
        "body": body,
        "role": strong,
        "title": ParagraphStyle("title", parent=strong, fontSize=24, leading=29),
        "contact": ParagraphStyle(
            "contact",
            parent=body,
            fontSize=9.5,
            textColor=HexColor("#43586a"),
        ),
        "heading": ParagraphStyle(
            "heading",
            parent=strong,
            fontSize=12.5,
            leading=16,
            spaceBefore=13,
            textColor=_ACCENT,
        ),
        "bullet": ParagraphStyle("bullet", parent=body, firstLineIndent=-8, leftIndent=8),
    }


def _paragraph(index: int, lines: list[str], styles: dict[str, ParagraphStyle]) -> Paragraph:
    text = lines[index]
    safe = escape(text, quote=False)
    if text.startswith("- "):
        return Paragraph(safe, styles["bullet"])
    if index == 0 and len(text) <= 70 and "@" not in text and "|" not in text:
        return Paragraph(safe, styles["title"])
    if is_section_heading(text):
        return Paragraph(safe, styles["heading"])
    if index < 4 and any(token in text for token in ("@", "linkedin.", "http", "github.")):
        return Paragraph(safe, styles["contact"])
    role, _, dates = safe.rpartition(" | ")
    if role and len(dates) <= 40 and _YEAR.search(dates):
        # Keep the entire date range on one line, including its separator.
        period = ("| " + dates).replace(" ", "\u00a0")
        return Paragraph(f'{role} <font size="9.5" color="#006a68">{period}</font>', styles["role"])
    if len(text) <= 130 and index + 1 < len(lines) and lines[index + 1].startswith("- "):
        return Paragraph(safe, styles["role"])
    return Paragraph(safe, styles["body"])


def _page_rule(canvas, document) -> None:
    canvas.setStrokeColor(_ACCENT)
    canvas.setLineWidth(2)
    canvas.line(44, A4[1] - 32, A4[0] - 44, A4[1] - 32)


def render_pdf(text: str) -> bytes:
    """Typeset factual text in reading order using measured wrapping and pagination."""
    lines = [_normalise(line) for line in text.splitlines() if line.strip()]
    if not lines:
        raise ValueError("Cannot render an empty resume.")
    styles = _styles(*_font_pair("".join(lines)))
    story = [_paragraph(i, lines, styles) for i in range(len(lines))]
    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        leftMargin=38,
        rightMargin=38,
        topMargin=37,
        bottomMargin=32,
        title="Resume",
        invariant=1,
        pageCompression=1,
    )
    document.build(story, onFirstPage=_page_rule, onLaterPages=_page_rule)
    return output.getvalue()
