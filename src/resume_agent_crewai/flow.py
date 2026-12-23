"""Online-only CrewAI orchestration. The local path never imports this module."""

import json
import os

os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")

from crewai.flow import Flow, listen, router, start
from pydantic import BaseModel

from .crews.resume_crew.resume_crew import ResumeCrew
from .crews.website_crew.website_crew import WebsiteCrew
from .revision import (
    Proposal,
    Selection,
    apply_proposal,
    candidates,
    parse_response,
    select_highlights,
)


class ResumeState(BaseModel):
    source: str = ""
    request: str = ""
    job: str = ""
    website: bool = False
    proposal: Proposal | None = None
    selection: Selection | None = None
    revised: str = ""


def _ask(crew, document: dict) -> str:
    # One interpolation variable prevents input containing braces from expanding other fields.
    inputs = {"document": json.dumps(document, ensure_ascii=False)}
    try:
        return crew().crew().kickoff(inputs=inputs).raw
    except Exception as exc:
        # Provider exceptions can contain document excerpts or credentials.
        raise ValueError(
            f"{crew.__name__} failed ({type(exc).__name__}). "
            "Check connectivity, API credentials and model access, or use --offline."
        ) from None


class ResumeFlow(Flow[ResumeState]):
    @start()
    def review(self):
        if self.state.proposal is None:
            result = _ask(
                ResumeCrew,
                {
                    "lines": dict(enumerate(self.state.source.splitlines(), start=1)),
                    "request": self.state.request,
                    "job": self.state.job,
                },
            )
            self.state.proposal = parse_response(result, Proposal, "Resume crew")

    @listen(review)
    def verify_edits(self):
        self.state.revised, _ = apply_proposal(
            self.state.source, self.state.request, self.state.proposal
        )

    @router(verify_edits)
    def route(self):
        return "create_website" if self.state.website else "update_resume"

    @listen("create_website")
    def curate_portfolio(self):
        choices = candidates(self.state.revised)
        if not choices:
            self.state.selection = Selection(lines=[])
            return
        result = _ask(WebsiteCrew, {"lines": choices, "job": self.state.job})
        selection = parse_response(result, Selection, "Website crew")
        select_highlights(self.state.revised, selection)
        self.state.selection = selection
