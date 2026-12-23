"""A self-contained, printable review that keeps private notes off the portfolio."""

from html import escape
from importlib.resources import files


def _changes(report: dict) -> str:
    if report["mode"] == "offline":
        return ""
    items = []
    for change in report["changes"]:
        blocked = change["blocked"]
        status = "Held for review" if blocked else "Applied"
        before = f"<del>{escape(change['before'])}</del>" if change["before"] else ""
        items.append(
            f"<article><strong>{status} · Line {change['line']}</strong>"
            f"{before}<p>{escape(change['after'])}</p>"
            f"<small>{escape(blocked or change['reason'])}</small></article>"
        )
    for reason in report["skipped_user_updates"]:
        items.append(f"<p>Skipped request · {escape(reason)}</p>")
    return (
        "<section><h2>Edits</h2>" + ("".join(items) or "<p>No changes proposed.</p>") + "</section>"
    )


def _matches(report: dict) -> str:
    if not report["job_provided"]:
        return ""
    rows = "".join(
        f"<dt>{escape(row['term'])}</dt><dd>{escape(row['evidence'])}</dd>"
        for row in report["matched_terms"]
    )
    gaps = "".join(f"<li>{escape(item)}</li>" for item in report["missing_terms"])
    return f"""<section>
<h2>Job description</h2>
<p>These checks recognise selected terms and common spellings. An absent term may reflect
different wording. Only add experience you can support.</p>
<h3>Not found in the resume</h3>
{f"<ul>{gaps}</ul>" if gaps else "<p>No unmatched terms detected.</p>"}
<h3>Matches with evidence</h3>
{f"<dl>{rows}</dl>" if rows else "<p>No matching terms detected.</p>"}
</section>"""


def render_report(report: dict) -> str:
    feedback = []
    for item in report["feedback_items"]:
        example = item.get("example_rewrite")
        quote = f"<blockquote>{escape(example)}</blockquote>" if example else ""
        severity = escape(item["severity"])
        feedback.append(
            f'<article><small class="{severity}">{severity} · {escape(item["category"])}</small>'
            f"<h3>{escape(item['issue'])}</h3><p>{escape(item['recommendation'])}</p>{quote}</article>"
        )
    mode = "Local checks" if report["mode"] == "offline" else "AI review and local checks"
    css = files("resume_agent_crewai").joinpath("assets", "review.css").read_text(encoding="utf-8")
    return f"""<!doctype html>
<html lang="en-AU"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Resume review</title><style>{css}</style></head>
<body><main>
<header><small>{mode} · Private</small><h1>Resume review</h1>
<p>Check the wording and facts before sharing. Keep this report private.</p>
<nav><a href="resume_updated.pdf">Open PDF</a><a href="resume_updated.txt">View plain text</a></nav></header>
<section><h2>Priorities</h2>{"".join(feedback)}</section>
{_matches(report)}{_changes(report)}
</main></body></html>"""
