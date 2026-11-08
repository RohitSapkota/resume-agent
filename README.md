# Resume Agent

**A multi-agent AI workflow that reviews and rewrites a resume — and turns it into a portfolio website — without inventing a single fact.**

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white) ![crewAI](https://img.shields.io/badge/crewAI-1.9.3-FF5A50) ![License](https://img.shields.io/badge/license-MIT-green)

## Why I built it

Most AI resume tools happily make things up — new skills, inflated metrics, roles you never had. I wanted to see whether a team of specialised agents, checking each other's work, could improve a resume for hiring and ATS quality while staying strictly truthful. It's also a hands-on experiment in multi-model orchestration with crewAI, using Gemini and OpenAI models side by side.

## What it does

| Path | Input | Output |
|---|---|---|
| `update_resume` | `Resume.pdf` | Improved `resume_updated.pdf` + review notes (`artifacts/review.json`) |
| `create_website` | Runs `update_resume` first | Responsive static site in `docs/` (HTML/CSS/JS), ready for GitHub Pages |

## The agents

**Resume crew**
- **Resume reader/writer** — extracts the PDF and writes the revised version (Gemini)
- **Resume reviewer** — assesses content quality, hiring signal and ATS readiness (GPT)
- **Hiring manager** — critiques from the employer's point of view (GPT)

**Website crew**
- **Content strategist** — builds the site outline from the reviewed resume (Gemini)
- **Website engineer** — generates semantic, responsive HTML/CSS/JS (GPT)

## How it works

```mermaid
flowchart TD
    A[Resume.pdf] --> B[Fingerprint + cache check]
    B --> C[Read PDF]
    C --> D[Review: quality, hiring signal, ATS]
    D --> E[Revise + write resume_updated.pdf]
    E --> F[Save feedback + metadata]
    E -->|create_website| G[Content outline]
    G --> H[Generate HTML/CSS/JS]
    H --> I[Validate + publish to docs/]
```

**Guardrails**
- Factual-integrity checks — no invented experience, skills or metrics
- Schema validation on JSON and tool outputs
- Content-overlap check before publishing generated website content
- Caching keyed on a fingerprint of the resume and request, so unchanged inputs aren't reprocessed

## Quick start

Requires Python 3.10–3.13 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
```

Add your API keys to `.env`:

```env
GEMINI_API_KEY=your_key_here
OPENAI_API_KEY=your_key_here
```

Place your resume at `src/resume_agent_crewai/Resume.pdf`, then run:

```bash
uv run crewai run    # interactive: choose update_resume or create_website
```

Or run non-interactively with a JSON payload:

```bash
uv run run_with_trigger '{"user_path":"update_resume","user_request":"tighten bullet points for impact"}'
uv run run_with_trigger '{"user_path":"create_website","user_request":"include my latest certification if present"}'
```

## Project structure

```
src/resume_agent_crewai/
  main.py                 Flow routing, validation, caching, artifact writing
  crews/resume_crew/      Resume agents + tasks
  crews/website_crew/     Website agents + tasks
  tools/pdf_tool.py       PDF read/write tools
  artifacts/              Review + build metadata
docs/                     Generated static website
```

## Customise

- Agent roles and behaviour: `crews/*/config/agents.yaml`
- Task prompts and outputs: `crews/*/config/tasks.yaml`
- Model selection: `crews/*/*_crew.py`

## Tech stack

Python · crewAI (flows + crews) · Gemini · OpenAI GPT · pypdf · uv

## License

MIT
