"""Render a self-contained static portfolio from reviewed text, never generated code."""

import re
from html import escape
from importlib.resources import files

from .sections import is_section_heading

_BULLET = re.compile(r"^(?:[•●▪◦]\s*|[-*+]\s+)(?=\S)")
_EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}")
_URL = re.compile(r"""(?:https?://)?(?:[\w-]+\.)+[A-Za-z]{2,}(?:[/?#][^\s"'<>\\]*)?""")
_PHONE = re.compile(r"\(?\+?[0-9() .-]{7,}")
_NAV_LABELS = {
    "professional experience": "Experience",
    "work experience": "Experience",
    "professional summary": "Summary",
    "selected technical projects": "Projects",
    "professional certifications": "Certifications",
    "core competencies": "Skills",
    "technical skills": "Skills",
}


def _contact(value: str) -> str:
    """Only make links from complete email, phone and HTTP(S) address tokens."""
    label = escape(value)
    if _EMAIL.fullmatch(value):
        href = "mailto:" + value
    elif (
        _PHONE.fullmatch(value)
        and 7 <= sum(c.isdigit() for c in value) <= 15
        and not re.fullmatch(r"\d{4}\s*-\s*\d{4}", value)
    ):
        href = "tel:" + re.sub(r"[^0-9+]", "", value)
    elif _URL.fullmatch(value):
        href = value if "://" in value else "https://" + value
    else:
        return label
    return f'<a href="{escape(href)}" rel="noreferrer">{label}</a>'


def _landscape() -> str:
    """An inline plotter illustration. No fonts, images or external requests."""
    curves = []
    for i in range(29):
        t = i / 28
        curve = (
            f"M10 {226 + 70 * t:.1f} "
            f"C100 {232 + 60 * t:.1f} 110 {56 + 300 * t:.1f} 209 {151 + 155 * t:.1f} "
            f"S307 {290 - 207 * t:.1f} 392 {214 - 6 * t:.1f} "
            f"Q451 {155 + 133 * t:.1f} 510 {210 + 76 * t:.1f}"
        )
        curves.append(f'\n<path d="{curve}"/>')
    return f"""<svg class="landscape" aria-hidden="true" viewBox="0 0 520 360" fill="none">
<circle cx="338" cy="124" r="98" fill="var(--sun)"/>
<g stroke="currentColor" stroke-width="1.25">{"".join(curves)}</g>
<path stroke="currentColor" d="M4 22h12m-6-6v12M504 22h12m-6-6v12M4 338h12m-6-6v12M504 338h12m-6-6v12"/>
</svg>"""


def _split(lines: list[str]) -> tuple[list[str], list[tuple[str, list[str]]]]:
    intro: list[str] = []
    sections: list[tuple[str, list[str]]] = []
    for line in lines:
        if is_section_heading(line):
            title = line.rstrip(":")
            if title.isupper() and title.isalpha():
                title = title.capitalize()
            sections.append((title, []))
        elif sections:
            sections[-1][1].append(line)
        elif _BULLET.match(line) or len(intro) >= 4 or (len(line) > 100 and "@" not in line):
            sections.append(("Overview", [line]))
        else:
            intro.append(line)
    return intro, sections


def _details(line: str) -> str:
    parts = re.split(r"\s*[|·•]\s*", line)
    spans = " ".join(f"<span>{_contact(s)}</span>" for s in parts if s)
    return f"<p>{spans}</p>"


def _section(title: str, rows: list[str], index: int, targets: dict[str, str]) -> str:
    skills = title.casefold().endswith(("skills", "competencies", "expertise"))
    variant = "skills" if skills else "entries"
    content = []
    in_list = False
    for i, row in enumerate(rows):
        if _BULLET.match(row):
            if not in_list:
                content.append("<ul>")
                in_list = True
            value = _BULLET.sub("", row, count=1)
            anchor = f"item-{index}-{i}"
            targets.setdefault(value, anchor)
            label, sep, rest = value.partition(": ")
            text = escape(value)
            if skills and sep:
                text = f"<strong>{escape(label)}</strong> {escape(rest)}"
            content.append(f'<li id="{anchor}">{text}</li>')
            continue
        if in_list:
            content.append("</ul>")
            in_list = False
        if i + 1 < len(rows) and _BULLET.match(rows[i + 1]):
            label, sep, date = row.rpartition(" | ")
            if sep and re.search(r"\d{4}", date):
                content.append(f"<h3>{escape(label)} <small>{escape(date)}</small></h3>")
            else:
                content.append(f"<h3>{escape(row)}</h3>")
        else:
            content.append(f"<p>{_contact(row)}</p>")
    if in_list:
        content.append("</ul>")
    rendered = "\n".join(content)
    return f"""<section id="section-{index}" aria-labelledby="heading-{index}">
<h2 id="heading-{index}"><span aria-hidden="true">{index:02}</span>{escape(title)}</h2>
<div class="{variant}">
{rendered}
</div>
</section>
"""


def _featured(highlights: list[str], targets: dict[str, str]) -> str:
    links = [
        f'<a href="#{targets[item]}">{escape(item)}</a>'
        for item in dict.fromkeys(highlights)
        if item in targets and len(item) <= 240
    ][:3]
    if not links:
        return ""
    return f'<aside aria-label="Highlights"><h2>Highlights</h2><div>{"".join(links)}</div></aside>'


def render_site(text: str, *, highlights: list[str]) -> dict[str, str]:
    """Build escaped HTML and trusted local assets. Highlights must match real bullets."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        raise ValueError("A portfolio needs non-empty resume text.")
    name = escape(lines[0])
    initials = escape("".join(word[0] for word in lines[0].split()[:2]).upper())
    intro, sections = _split(lines[1:])
    details = "\n".join(map(_details, intro))
    long_name = max(map(len, lines[0].split())) > 8
    targets: dict[str, str] = {}
    body = []
    nav = []
    for index, (title, rows) in enumerate(sections, 1):
        body.append(_section(title, rows, index, targets))
        label = _NAV_LABELS.get(title.casefold(), title)
        nav.append(f'<a href="#section-{index}">{escape(label)}</a>')
    navigation = f'<nav aria-label="Resume sections">{"".join(nav)}</nav>' if nav else ""
    html = f"""<!doctype html>
<html lang="en-AU">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'self'; script-src 'self'; base-uri 'none'; form-action 'none'">
<title>{name} | Portfolio</title>
<link rel="stylesheet" href="styles.css">
<script src="script.js" defer></script>
</head>
<body id="top">
<a class="skip" href="#main">Skip to main content</a>
<header>
<a class="monogram" href="#top" aria-label="{name}, back to top">{initials}</a>
{navigation}
<button type="button" hidden>
<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
<path d="M6 8V3h12v5M6 17H3V8h18v9h-3M6 13h12v8H6z"/>
</svg>Print / PDF</button>
</header>
<main id="main" tabindex="-1">
<div class="hero{" long-name" if long_name else ""}"><div><h1>{name}</h1>{details}</div>
{_landscape()}
</div>
{_featured(highlights, targets)}
{"".join(body)}
</main>
<footer>{name}<a href="#top">Back to top <span aria-hidden="true">↑</span></a></footer>
</body>
</html>
"""
    assets = files("resume_agent_crewai").joinpath("assets")
    return {
        "index.html": html,
        "styles.css": assets.joinpath("styles.css").read_text(encoding="utf-8"),
        "script.js": assets.joinpath("script.js").read_text(encoding="utf-8"),
    }
