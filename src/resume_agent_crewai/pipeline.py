"""Local input, validation, cache and publication shared by every entry point."""

import json
import os
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from dotenv import load_dotenv

from .models import check_credentials, model_names
from .portfolio import render_site
from .report import render_report
from .review import analyse
from .revision import (
    Proposal,
    Selection,
    StrictModel,
    apply_proposal,
    local_highlights,
    select_highlights,
)
from .tools import extract_pdf, render_pdf

VERSION = "resume-flow-v3"
DEFAULT_SOURCE = Path("src/resume_agent_crewai/Resume.pdf")


@dataclass(frozen=True)
class Options:
    action: str
    resume: Path = DEFAULT_SOURCE
    job: Path | None = None
    request: str = ""
    out: Path = Path("output")
    site_dir: Path | None = None
    offline: bool = False
    refresh: bool = False


class Plan(StrictModel):
    key: str
    proposal: Proposal
    selection: Selection | None = None


def _json(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def _read(path: Path, *, resume: bool) -> str:
    if not path.is_file():
        raise ValueError(f"{'Resume' if resume else 'Job description'} file not found: {path}")
    pdf = resume and path.suffix.lower() == ".pdf"
    if path.stat().st_size > (20_000_000 if pdf else 200_000):
        raise ValueError(f"File too large: {path}. Use a short, text-based document.")
    if pdf:
        text = extract_pdf(path.read_bytes())
    else:
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            raise ValueError(
                f"Expected UTF-8 text{' or a .pdf' if resume else ''}: {path}"
            ) from None
    text = "\n".join(line.strip() for line in text.splitlines()).strip()
    if not text or "\x00" in text or not any(c.isalpha() for c in text):
        raise ValueError(f"No readable text found in {path}.")
    if len(text) > 60_000:
        raise ValueError(f"Limit {path} to 60,000 characters.")
    return text


def _cache_key(source: str, request: str, job: str) -> str:
    prompts = Path(__file__).parent / "crews"
    inputs = [VERSION, source, request, job, model_names()]
    for path in sorted(prompts.glob("*/config/*.yaml")):
        inputs.append(path.read_text(encoding="utf-8"))
    return sha256(json.dumps(inputs).encode()).hexdigest()


def _load(path: Path, key: str, source: str, request: str) -> Plan | None:
    if not path.is_file() or path.is_symlink():
        return None
    try:
        plan = Plan.model_validate_json(path.read_bytes())
        if plan.key != key:
            return None
        if plan.selection:
            revised, _ = apply_proposal(source, request, plan.proposal)
            select_highlights(revised, plan.selection)
        return plan
    except ValueError:
        return None


def _generate(options: Options, source: str, job: str, key: str, cached: Plan | None) -> Plan:
    check_credentials()
    # CrewAI persists its last task and inputs in SQLite even when memory is off.
    previous = os.environ.get("CREWAI_STORAGE_DIR")
    with TemporaryDirectory(prefix="resume-crew-") as storage:
        os.environ["CREWAI_STORAGE_DIR"] = storage
        try:
            # CrewAI 1.9 prompts even with tracing=False on first use. Decline in
            # this disposable profile only. Never change the user's own settings.
            Path(storage, ".crewai_user.json").write_text(
                '{"first_execution_done":true,"trace_consent":false}', encoding="utf-8"
            )
            from .flow import ResumeFlow

            flow = ResumeFlow(
                tracing=False,
                suppress_flow_events=True,
                source=source,
                job=job,
                request=options.request,
                website=options.action == "create_website",
                proposal=cached.proposal if cached else None,
            )
            flow.kickoff()
            if flow.state.proposal is None or (flow.state.website and flow.state.selection is None):
                raise ValueError("CrewAI did not finish the requested workflow.")
            return Plan(key=key, proposal=flow.state.proposal, selection=flow.state.selection)
        finally:
            if previous is None:
                os.environ.pop("CREWAI_STORAGE_DIR", None)
            else:
                os.environ["CREWAI_STORAGE_DIR"] = previous


def _publish(files: dict[Path, bytes], public: set[Path]) -> None:
    """Finish staging every file before replacing any previous output."""
    pending = {}
    try:
        for path, data in files.items():
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            if path.is_dir():
                raise ValueError(f"Output path is a directory: {path}")
            with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
                pending[path] = Path(stream.name)
                stream.write(data)
            if path in public:
                pending[path].chmod(0o644)
        for path, temporary in pending.items():
            temporary.replace(path)
    finally:
        for temporary in pending.values():
            temporary.unlink(missing_ok=True)


def _protect_outputs(targets: list[Path]) -> None:
    """Never replace a tracked file or create a stageable resume inside a Git checkout."""
    repositories: dict[Path, set[str]] = {}
    for target in targets:
        for parent in target.parents:
            if (parent / ".git").exists():
                repositories.setdefault(parent, set()).add(target.relative_to(parent).as_posix())
                break
    for root, names in repositories.items():
        result = subprocess.run(
            ["git", "check-ignore", "--stdin", "-z"],
            cwd=root,
            input="\0".join(names) + "\0",
            text=True,
            capture_output=True,
            check=False,
        )
        ignored = set(result.stdout.split("\0"))
        if result.returncode != 0 or not names.issubset(ignored):
            raise ValueError(
                "Private outputs inside a Git checkout must be untracked and ignored. "
                "Use the default output/ directory or a location outside the checkout."
            )


def run(options: Options) -> dict:
    if options.action not in {"update_resume", "create_website"}:
        raise ValueError("Choose update_resume or create_website.")
    website = options.action == "create_website"
    if options.offline and (options.request or options.refresh):
        raise ValueError("--request and --refresh require AI mode. Remove them or omit --offline.")
    if not website and options.site_dir:
        raise ValueError("--site-dir requires create_website.")
    source_path = options.resume.expanduser().resolve()
    job_path = options.job.expanduser().resolve() if options.job else None
    out = options.out.expanduser().resolve()
    site = (options.site_dir or out / "site").expanduser().resolve()
    if (out / ".cache").is_symlink() and not options.offline:
        raise ValueError("The private cache directory must not be a symbolic link.")
    if website and (out.is_relative_to(site) or site.is_relative_to(out / ".cache")):
        raise ValueError(
            "Keep the portfolio directory separate from private output and cache files."
        )

    targets = [
        out / name
        for name in (
            "resume_updated.pdf",
            "resume_updated.txt",
            "review.json",
            "review.html",
            "build_meta.json",
        )
    ]
    if website:
        targets.extend(site / name for name in ("index.html", "styles.css", "script.js"))
    if {source_path, job_path}.intersection(targets):
        raise ValueError("An output would overwrite an input. Choose another --out directory.")
    _protect_outputs(targets)
    source = _read(source_path, resume=True)
    job = _read(job_path, resume=False) if job_path else ""
    cache_hit = False
    plan = None
    revised, changes, highlights = source, [], []
    files: dict[Path, bytes] = {}
    if not options.offline:
        load_dotenv(Path.cwd() / ".env")
        key = _cache_key(source, options.request, job)
        cache_file = out / ".cache" / f"{key}.json"
        _protect_outputs([cache_file])
        plan = None if options.refresh else _load(cache_file, key, source, options.request)
        cache_hit = plan is not None
        if not plan or (website and plan.selection is None):
            plan = _generate(options, source, job, key, plan)
            files[cache_file] = plan.model_dump_json().encode()
        revised, changes = apply_proposal(source, options.request, plan.proposal)
        if website:
            highlights = select_highlights(revised, plan.selection)

    report = analyse(revised, job)
    if website and options.offline:
        highlights = local_highlights(revised, report["matched_terms"])
    if plan:
        report["feedback_items"] = [
            item.model_dump(exclude_none=True) for item in plan.proposal.feedback_items
        ] + report["feedback_items"]
    report["feedback_items"].sort(
        key=lambda item: ("high", "medium", "low").index(item["severity"])
    )
    metadata = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "flow_version": VERSION,
        "flow_path": options.action,
        "mode": "offline" if options.offline else "ai",
        "cache": {"key": plan.key if plan else None, "hit": cache_hit},
        "resume": {
            "source_text_hash": sha256(source.encode()).hexdigest(),
            "updated_pdf_path": "resume_updated.pdf",
            "review_json_path": "review.json",
        },
    }
    report.update(
        generated_at_utc=metadata["generated_at_utc"],
        flow_version=VERSION,
        mode=metadata["mode"],
        job_provided=bool(job),
        changes=changes,
        applied_user_updates=[c["after"] for c in changes if not c["blocked"] and not c["before"]],
        skipped_user_updates=plan.proposal.skipped_user_updates if plan else [],
    )
    files[out / "resume_updated.pdf"] = render_pdf(revised)
    files[out / "resume_updated.txt"] = (revised + "\n").encode()
    files[out / "review.json"] = _json(report).encode()
    files[out / "review.html"] = render_report(report).encode()
    public = set()
    if website:
        assets = render_site(revised, highlights=highlights)
        for name, data in assets.items():
            files[site / name] = data.encode()
            public.add(site / name)
        metadata["website"] = {"index_html": os.path.relpath(site / "index.html", out)}
    files[out / "build_meta.json"] = _json(metadata).encode()
    _publish(files, public)
    return metadata
