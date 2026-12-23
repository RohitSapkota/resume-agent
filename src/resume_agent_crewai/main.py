"""Command-line and JSON entry points. Neither imports CrewAI for offline runs."""

import argparse
import json
import re
from pathlib import Path

from .pipeline import DEFAULT_SOURCE, Options, run


def _action(value: str) -> str:
    normal = re.sub(r"[_-]+", " ", value.casefold())
    if re.search(r"\b(?:website|portfolio(?: site)?|createwebsite)\b", normal):
        return "create_website"
    if re.search(r"\b(?:resume|cv|updateresume)\b", normal):
        return "update_resume"
    raise ValueError("Choose update_resume or create_website.")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="resume-agent",
        description="Review a resume and build a PDF or portfolio. Omit the action for interactive mode.",
    )
    parser.add_argument("action", choices=("update_resume", "create_website"), nargs="?")
    parser.add_argument(
        "--resume",
        type=Path,
        default=DEFAULT_SOURCE,
        help=f"PDF or UTF-8 text (default: {DEFAULT_SOURCE})",
    )
    parser.add_argument("--job", type=Path, help="compare against a UTF-8 job description")
    parser.add_argument(
        "--request", default="", help="editing instructions or new facts for the AI crew"
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("output"),
        help="private output directory (default: output)",
    )
    parser.add_argument("--site-dir", type=Path, help="portfolio destination (default: <out>/site)")
    parser.add_argument(
        "--offline",
        action="store_true",
        help="use local checks and formatting only, without API calls",
    )
    parser.add_argument(
        "--refresh", action="store_true", help="ignore the saved AI review and request a new one"
    )
    return parser


def _trigger(raw: str) -> Options:
    try:
        trigger = json.loads(raw)
    except json.JSONDecodeError:
        raise ValueError("Expected a JSON object as the trigger argument.") from None
    if not isinstance(trigger, dict):
        raise ValueError("The trigger must be a JSON object.")
    for name, value in trigger.items():
        expected = bool if name in {"offline", "refresh"} else str
        if not isinstance(value, expected):
            raise ValueError(f"Invalid trigger field {name}. Expected {expected.__name__}.")
    request = trigger.get("user_request") or trigger.get("user_action", "")
    route = trigger.get("user_path") or trigger.get("path") or trigger.get("action") or request
    return Options(
        action=_action(route),
        request=request.strip(),
        resume=Path(trigger.get("resume") or DEFAULT_SOURCE),
        job=Path(trigger["job"]) if trigger.get("job") else None,
        out=Path(trigger.get("out") or "output"),
        site_dir=Path(trigger["site_dir"]) if trigger.get("site_dir") else None,
        offline=trigger.get("offline", False),
        refresh=trigger.get("refresh", False),
    )


def _execute(options: Options) -> None:
    metadata = run(options)
    out = options.out.expanduser().resolve()
    label = "Local checks" if options.offline else "AI review"
    if metadata["cache"]["hit"]:
        label += " (resume cache hit)"
    print(f"{label} complete")
    print(f"Resume  {out / 'resume_updated.pdf'}")
    print(f"Review  {out / 'review.html'}")
    if "website" in metadata:
        print(f"Site    {(out / metadata['website']['index_html']).resolve()}")
        print("Check personal details before publishing. Share only the site files.")


def kickoff() -> None:
    parser = _parser()
    args = parser.parse_args()
    try:
        if not args.action:
            args.action = _action(input("Choose update_resume or create_website\n> "))
            if not args.offline and not args.request:
                args.request = input("Optional changes or new facts (Enter to skip)\n> ").strip()
        _execute(Options(**vars(args)))
    except EOFError:
        parser.error("No input. Pass update_resume or create_website as an argument.")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


def run_with_trigger() -> None:
    parser = argparse.ArgumentParser(prog="run_with_trigger")
    parser.add_argument("payload", help="JSON object with user_path and optional user_request")
    try:
        _execute(_trigger(parser.parse_args().payload))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


def plot() -> None:
    from .flow import ResumeFlow

    ResumeFlow(tracing=False).plot()


if __name__ == "__main__":
    kickoff()
