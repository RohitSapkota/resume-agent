"""Local, evidence-based resume checks. No model, network or inferred fit score."""

import re
from collections.abc import Callable, Iterable, Iterator

from resume_agent_crewai.sections import is_section_heading

# Only treat spelling variants and common abbreviations as equivalent. Knowing
# EC2, for example, does not imply a match for every AWS service.
# fmt: off
_WORDS = [
    "Lambda", "EKS", "EC2", "S3", "Docker", "Terraform", "Pulumi", "Ansible", "Jenkins", "Helm",
    "Git", "GitLab", "GitHub", "Linux", "Windows", "Bash", "PowerShell", "DevOps", "SRE",
    "Grafana", "Prometheus", "OpenTelemetry", "Splunk", "Datadog", "CloudFormation", "ArgoCD",
    "Airflow", "Kafka", "Spark", "Hadoop", "Snowflake", "BigQuery", "Redshift", "dbt",
    "Databricks", "Python", "Java", "Rust", "C", "R", "C++", "C#", "F#", ".NET", "Kotlin", "Scala",
    "Ruby", "Swift", "PHP", "Perl", "MATLAB", "HTML", "CSS", "Angular", "ASP.NET", "Spring",
    "Django", "Flask", "FastAPI", "Express", "Rails", "Redux", "SQL", "NoSQL", "Redis", "SQLite",
    "MySQL", "MongoDB", "DynamoDB", "GraphQL", "gRPC", "OAuth", "Agile", "Scrum", "Kanban", "Jira",
    "Confluence", "Figma", "Excel", "Tableau", "Salesforce", "SAP", "PowerPoint", "Pandas",
    "NumPy", "TensorFlow", "PyTorch", "Keras", "LangChain", "CrewAI", "OpenAI", "Gemini", "MLOps",
    "Networking", "Security", "Automation", "Accessibility", "Testing", "Leadership", "Mentoring",
    "Communication", "Collaboration", "Teamwork", "GitHub Actions", "Spring Boot", "Power BI",
    "SQL Server", "deep learning", "data analysis", "problem solving", "project management",
    "stakeholder management", "customer service",
]
# fmt: on

_VARIANTS = [
    ("Kubernetes", "k8s"),
    ("AWS", "Amazon Web Services"),
    ("GCP", "Google Cloud", "Google Cloud Platform"),
    ("Azure", "Microsoft Azure"),
    (
        "CI/CD",
        "CICD",
        "CI CD",
        "continuous integration and continuous delivery",
        "continuous integration and continuous deployment",
    ),
    ("IaC", "infrastructure as code"),
    ("PostgreSQL", "Postgres"),
    ("Node.js", "NodeJS"),
    ("Next.js", "NextJS"),
    ("React", "React.js", "ReactJS"),
    ("Vue", "Vue.js", "VueJS"),
    ("JavaScript", "JS"),
    ("TypeScript", "TS"),
    ("Go", "Golang"),
    ("REST", "RESTful"),
    ("APIs", "API"),
    ("Microservices", "microservice"),
    ("LLMs", "LLM", "large language model", "large language models"),
    ("ML", "machine learning"),
    ("AI", "artificial intelligence"),
    ("NLP", "natural language processing"),
    ("RAG", "retrieval augmented generation"),
    ("data visualisation", "data visualization"),
]
_ALIASES = {name.casefold(): group for group in _VARIANTS for name in group}
_CASE_SENSITIVE = {"go": "Go", "r": r"R(?!\s*&\s*D)", "c": "C"}


def _term_pattern(names: Iterable[str]) -> re.Pattern[str]:
    # Longest first so that "GitHub Actions" is a single requirement. Keep
    # short ambiguous words case-sensitive, and never match C inside C++.
    choices = []
    for name in sorted(names, key=len, reverse=True):
        term = re.escape(name).replace(r"\ ", r"[-\s]+").replace("/", r"\s*/\s*")
        choices.append(_CASE_SENSITIVE.get(name.casefold(), f"(?i:{term})"))
    return re.compile(rf"(?<![\w+#])(?:{'|'.join(choices)})(?![\w+#])")


_TERMS = _term_pattern([*_WORDS, *_ALIASES])
_SKILL_LIST = re.compile(
    r"^(?:(?:technical|required|preferred|key|core) )?(?:skills|tools|technologies|stack|competencies|expertise)\s*:\s*(.+)$",
    re.IGNORECASE,
)
_CONTACT = re.compile(
    r"(?<!\S)\S+@\S+|(?:https?://|www\.|github\.com/|linkedin\.com/)\S+", re.IGNORECASE
)
_BULLET = re.compile(r"^(?:[-*•●▪–]|\d+[.)])\s+")
_WORK = re.compile(
    r"\b(?:experience|history|employment|projects|achievements|accomplishments)\b", re.IGNORECASE
)


def _terms(line: str) -> Iterator[str]:
    for match in _TERMS.finditer(_CONTACT.sub(" ", line)):
        yield match.group()


def _job_terms(job: str) -> Iterator[str]:
    for line in job.splitlines():
        skills = _SKILL_LIST.match(line.strip())
        if not skills:
            yield from _terms(line)
            continue
        # Labelled lists can include niche tools outside our vocabulary.
        for part in re.split(r"[,;|]", skills[1]):
            part = " ".join(part.split()).rstrip(".")
            if _TERMS.fullmatch(part):
                # Keep phrases like "continuous integration and continuous delivery".
                yield part
                continue
            for item in re.split(r"\s+(?:and|or)\s+", part, flags=re.IGNORECASE):
                known = list(_terms(item))
                if known:
                    yield from known
                elif re.fullmatch(r"[^\W\d_][\w+#. -]{1,44}", item):
                    yield item


def _unique_terms(labels: Iterable[str]) -> dict[tuple[str, ...], str]:
    """Keep the first spelling of each term and the order in which it appeared."""
    unique: dict[tuple[str, ...], str] = {}
    for label in labels:
        key = re.sub(r"\s*/\s*", "/", label.casefold())
        key = re.sub(r"[-\s]+", " ", key)
        unique.setdefault(_ALIASES.get(key, (key,)), label)
    return unique


def _compare(lines: list[str], job: str) -> tuple[list[dict[str, str]], list[str]]:
    # Search each requested phrase independently so "GitHub" also matches a
    # line about GitHub Actions. Keep the original evidence, including case.
    candidates = [(line, _CONTACT.sub(" ", line)) for line in lines]
    matched, missing = [], []
    for variants, label in _unique_terms(_job_terms(job)).items():
        pattern = _term_pattern(variants)
        evidence = next((line for line, content in candidates if pattern.search(content)), None)
        if evidence:
            matched.append({"term": label, "evidence": evidence})
        else:
            missing.append(label)
    return matched, missing


def _excerpt(line: str) -> str:
    return line if len(line) <= 96 else line[:95].rsplit(" ", 1)[0] + "…"


def _listing(terms: list[str]) -> str:
    if len(terms) == 1:
        return terms[0]
    return ", ".join(terms[:-1]) + " and " + terms[-1]


_AddFeedback = Callable[[str, str, str, str], None]


def _check_sections(lines: list[str], add: _AddFeedback) -> list[str]:
    """Review the layout and collect verbatim lines for evidence and bullet checks."""
    section = ""
    headings = []
    work_lines = []
    certifications = 0
    consecutive = longest_run = 0
    for line in lines:
        if _BULLET.match(line) and _WORK.search(section):
            work_lines.append(line)
            consecutive += 1
            longest_run = max(longest_run, consecutive)
            continue
        consecutive = 0
        if is_section_heading(line):
            section = line.casefold()
            headings.append(section)
        elif "certification" in section and _BULLET.match(line):
            certifications += 1

    if not any(_WORK.search(title) for title in headings):
        add(
            "structure",
            "high",
            "No experience or project heading was recognised.",
            "Use a standalone heading such as Experience or Projects above the relevant work.",
        )
    elif not work_lines:
        add(
            "formatting",
            "medium",
            "No bullet points were detected under work or project headings.",
            "Separate contributions into short bullets so each action and outcome is easy to find.",
        )
    elif longest_run > 6:
        add(
            "formatting",
            "low",
            f"One block contains {longest_run} consecutive work bullets.",
            "Put the strongest outcome first and group related tasks so it is easier to scan.",
        )
    if certifications > 8:
        add(
            "structure",
            "low",
            f"The certifications section contains {certifications} bullets.",
            "Lead with the credentials most relevant to the role. Consider moving the rest to your portfolio.",
        )
    if not any(
        re.search(r"\b(skills|competencies|technologies|expertise)\b", h) for h in headings
    ) and not any(_SKILL_LIST.match(line) for line in lines):
        tools = _unique_terms(term for line in work_lines for term in _terms(line)).values()
        if len(tools) >= 3:
            # Keep a concrete phrase over its shorter component when both occur.
            examples = [
                term for term in tools if not any(other.startswith(term + " ") for other in tools)
            ]
            add(
                "skills",
                "medium",
                "Several skills are embedded in work examples without a skills heading.",
                f"Consider a Skills section with terms from your work, such as {_listing(examples[:4])}.",
            )

    return work_lines


def _check_bullets(bullets: list[str], add: _AddFeedback) -> None:
    seen = set()
    for bullet in bullets:
        key = " ".join(bullet.casefold().split()).rstrip(".")
        if key in seen:
            add(
                "clarity",
                "medium",
                f"A bullet is repeated. “{_excerpt(bullet)}”",
                "Keep the strongest occurrence or explain the distinct contribution in each role.",
            )
            break
        seen.add(key)
    weak = next(
        (
            b
            for b in bullets
            if re.match(r"(?:responsible for|helped with|worked on)\b", b, re.IGNORECASE)
        ),
        None,
    )
    if weak:
        add(
            "clarity",
            "medium",
            f"The opening leaves your specific contribution unclear. “{_excerpt(weak)}”",
            "Lead with the action you personally took and preserve the team's role in the result.",
        )
    if bullets:
        longest = max(bullets, key=lambda b: len(b.split()))
        count = len(longest.split())
        if count > 35:
            add(
                "clarity",
                "low",
                f"One bullet runs to {count} words. “{_excerpt(longest)}”",
                "Keep one outcome in the opening clause and move unrelated work to a separate bullet.",
            )
        if not any(re.search(r"(?<!\w)(?!(?:19|20)\d{2}\b)\d", b) for b in bullets):
            add(
                "impact",
                "medium",
                f"Consider adding evidence of scale to “{_excerpt(bullets[0])}”.",
                "If records are available, include a verified volume, time saved or before-and-after result. Otherwise describe the observed change in words.",
            )


def analyse(text: str, job_description: str = "") -> dict:
    """Review observable features and return job terms with verbatim evidence."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        raise ValueError("Provide some resume text to review.")

    feedback: list[dict[str, str]] = []

    def add(category: str, severity: str, issue: str, recommendation: str) -> None:
        feedback.append(
            {
                "category": category,
                "severity": severity,
                "issue": issue,
                "recommendation": recommendation,
            }
        )

    if not re.search(r"(?<![\w.+-])[\w.+-]+@[\w.-]+\.\w+", text):
        add(
            "structure",
            "high",
            "No email address was detected in the extracted text.",
            "Check that your preferred email is visible as plain text in the header.",
        )

    work_lines = _check_sections(lines, add)
    bullets = [_BULLET.sub("", line) for line in work_lines]
    _check_bullets(bullets, add)

    # An achievement is usually better evidence than a skills list.
    matched, missing = (
        _compare(work_lines + lines, job_description) if job_description.strip() else ([], [])
    )
    if missing:
        add(
            "ats",
            "medium",
            f"Job terms without a recognised match include {_listing(missing[:5])}.",
            "Check the job context. Include a term only where it accurately describes your own work.",
        )
    elif job_description.strip() and not matched:
        add(
            "ats",
            "low",
            "No comparable terms were recognised in the job description.",
            "Compare the requirements manually or provide a comma-separated list under Skills.",
        )
    outside = [match["term"] for match in matched if match["evidence"] not in work_lines]
    if work_lines and outside:
        add(
            "experience",
            "low",
            f"Work and project bullets omit some terms listed elsewhere, including {_listing(outside[:4])}.",
            "If you used these skills on a project, connect them to a specific action and outcome there.",
        )
    if not feedback:
        add(
            "experience",
            "low",
            f"Verify the scope of this example before sharing. “{_excerpt(bullets[0])}”",
            "Check that the action, scale and outcome can all be supported in an interview.",
        )

    return {"feedback_items": feedback, "matched_terms": matched, "missing_terms": missing}
