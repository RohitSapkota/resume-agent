"""Treat model output as proposals. Only this module can change resume text."""

import re
from collections import Counter
from typing import Annotated, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from .sections import is_section_heading

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)]
LineNumber = Annotated[int, Field(ge=1)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Feedback(StrictModel):
    category: Text
    severity: Literal["high", "medium", "low"]
    issue: Text
    recommendation: Text
    example_rewrite: Text | None = None


class Edit(StrictModel):
    line: LineNumber
    replacement: Text
    reason: Text


class Addition(StrictModel):
    section_line: LineNumber
    quote: Text


class Proposal(StrictModel):
    feedback_items: list[Feedback] = Field(min_length=1, max_length=18)
    edits: list[Edit] = Field(max_length=60)
    additions: list[Addition] = Field(default_factory=list, max_length=10)
    skipped_user_updates: list[Text] = Field(default_factory=list, max_length=20)


class Selection(StrictModel):
    lines: list[LineNumber] = Field(max_length=3)


T = TypeVar("T", bound=StrictModel)


def parse_response(raw: str, schema: type[T], name: str) -> T:
    """Accept plain or fenced JSON, never scrape a partial object out of prose."""
    fenced = re.fullmatch(r"\s*```(?:json)?\s*(.*?)\s*```\s*", raw, re.S | re.I)
    try:
        return schema.model_validate_json(fenced[1] if fenced else raw)
    except ValidationError as exc:
        # Pydantic errors include the raw model response, which can contain personal data.
        first = exc.errors(include_input=False)[0]
        field = (
            str(first["loc"][0])
            if first["loc"] and first["loc"][0] in schema.model_fields
            else "response"
        )
        raise ValueError(f"{name} returned invalid JSON at {field} ({first['type']}).") from None


_BULLET = re.compile(r"^[-*•●▪◦]\s+")
_NUMBER = re.compile(r"(?<!\w)(?:[~<>±+\-$£€¥]+\s*)?\d+(?:[.,:/-]\d+)*(?:%|\+|\w+)?|\d+")
_WORD = re.compile(r"[\w]+(?:[./-]\w+)*(?:\+\+|#)?", re.UNICODE)
_CONTACT = re.compile(r"@|https?://|www\.|linkedin\.com|github\.com", re.I)
# Allow small grammatical edits. Job descriptions, even when supplied, are never evidence.
_GLUE = set(
    "a an the and or to of on for by with from into in at as is are was were that using via".split()
)
_QUALIFIERS = set(
    (
        "not no never without approximately about nearly roughly up under over more less "
        "assisted helped supported contributed team jointly co-led collaborated estimated projected "
        "trial pilot prototype per monthly annual annually million billion thousand"
    ).split()
)
_ADD = re.compile(r"^(?:add|include)(?:\s*:\s*|\s+)(.+)$", re.IGNORECASE)


def _block_reason(original: str, replacement: str) -> str:
    if (
        len(replacement.splitlines()) != 1
        or _BULLET.match(replacement)
        or is_section_heading(replacement)
    ):
        return "Expected a single line without a bullet marker."
    if _CONTACT.search(original) or _CONTACT.search(replacement):
        return "Contact details and links are protected."
    if _NUMBER.findall(original) != _NUMBER.findall(replacement):
        return "Numbers, dates or metrics changed."
    before = Counter(_WORD.findall(original.casefold()))
    after = Counter(_WORD.findall(replacement.casefold()))
    if set(after - before) - _GLUE:
        return "New wording needs confirmation against the source."
    if any(before[w] != after[w] for w in _QUALIFIERS):
        return "A qualification or attribution changed."
    if not after or not (set(after) - _GLUE):
        return "No substantive wording remains."
    if sum((before & after).values()) < 0.6 * sum(before.values()):
        return "Too much of the source line would be removed."
    return ""


def apply_proposal(source: str, request: str, proposal: Proposal) -> tuple[str, list[dict]]:
    """Line numbers always refer to the immutable input, even after insertions."""
    original = source.splitlines()
    lines = original.copy()
    changes = []
    counts = Counter(edit.line for edit in proposal.edits)
    for edit in proposal.edits:
        previous = original[edit.line - 1] if edit.line <= len(original) else ""
        bullet = _BULLET.match(previous)
        body = _BULLET.sub("", previous)
        if counts[edit.line] != 1:
            blocked = "Multiple edits target the same line."
        elif (
            edit.line == 1
            or not body
            or is_section_heading(previous)
            or (not bullet and ("|" in body or len(body.split()) < 8))
        ):
            blocked = "Only existing bullets and descriptive sentences can be edited."
        else:
            blocked = _block_reason(body, edit.replacement)
        updated = (bullet[0] if bullet else "") + edit.replacement
        if not blocked:
            if updated == previous:
                continue
            lines[edit.line - 1] = updated
        changes.append(
            dict(
                line=edit.line, before=previous, after=updated, reason=edit.reason, blocked=blocked
            )
        )

    # Insert only verbatim, user-supplied facts. Never trust the model to cite its own sources.
    insertions: dict[int, list[str]] = {}
    allowed = {m[1] for line in request.splitlines() if (m := _ADD.fullmatch(line.strip()))}
    seen = {_BULLET.sub("", line).casefold() for line in lines}
    for addition in proposal.additions:
        number, quote = addition.section_line, addition.quote
        blocked = ""
        if number <= 1 or number > len(original) or not is_section_heading(original[number - 1]):
            blocked = "Target section was not found."
        elif quote not in allowed or len(quote) < 2 or _BULLET.match(quote):
            blocked = "For a new fact, write Add: followed by the exact text on its own line."
        elif quote.casefold() in seen:
            blocked = "Already present."
        else:
            insertions.setdefault(number, []).append("- " + quote)
            seen.add(quote.casefold())
        changes.append(
            dict(
                line=number,
                before="",
                after="- " + quote,
                reason="User-supplied addition",
                blocked=blocked,
            )
        )
    for number in sorted(insertions, reverse=True):
        lines[number:number] = insertions[number]
    return "\n".join(lines), changes


def candidates(text: str) -> dict[int, str]:
    """Only existing bullets can be featured. The site crew receives no contact header."""
    return {
        i: _BULLET.sub("", line)
        for i, line in enumerate(text.splitlines(), 1)
        if _BULLET.match(line) and not _CONTACT.search(line) and 20 <= len(line) <= 242
    }


def local_highlights(text: str, matches: list[dict]) -> list[str]:
    """Feature measured outcomes and job evidence, never dates or credential lists alone."""
    evidence = Counter(_BULLET.sub("", item["evidence"]) for item in matches)
    scores = {}
    for bullet in candidates(text).values():
        if len(bullet.split()) < 6:
            continue
        metric = re.search(r"\b(?!(?:19|20)\d{2}\b)\d+(?:[.,]\d+)?(?:%|\b)", bullet)
        if metric or evidence[bullet]:
            scores[bullet] = (bool(metric), evidence[bullet])
    return sorted(scores, key=scores.get, reverse=True)[:2]


def select_highlights(text: str, selection: Selection) -> list[str]:
    choices = candidates(text)
    if len(set(selection.lines)) != len(selection.lines) or not all(
        i in choices for i in selection.lines
    ):
        raise ValueError("Website crew selected duplicate or unknown resume lines.")
    return [choices[i] for i in selection.lines]
