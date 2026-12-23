# Resume Agent

Review a resume against a job description, produce a searchable PDF and build a responsive portfolio. Start offline with no API keys. Enable CrewAI for suggested edits and a hiring review.

## Try it locally

Install [uv](https://docs.astral.sh/uv/) and use Python 3.10–3.13. From the project root, run

```sh
uv sync --locked
uv run resume-agent create_website --offline --resume examples/resume.txt --job examples/job.txt
```

Open `output/site/index.html` for the fictional example. The [live portfolio](https://rohitsapkota.github.io/resume-agent/) is published separately from `docs/`.

| File | What it contains |
| --- | --- |
| `review.html` | Printable priorities, job terms with matching excerpts, and any applied or held AI edits |
| `resume_updated.pdf` | Single-column A4 resume with embedded fonts and selectable text |
| `resume_updated.txt` | Editable text used to build the PDF and portfolio |
| `review.json`, `build_meta.json` | Structured review and run metadata |
| `site/` | Standalone HTML, CSS and JavaScript for `create_website` |

## Review your own resume

Keep personal inputs in the ignored `private/` directory. Use a text-based PDF or a UTF-8 text file. For best results, put your name first, use standalone headings such as Experience and Skills, and begin each bullet with `- `. Scans need OCR first. Check the reading order for multi-column PDFs.

```sh
uv run resume-agent update_resume --offline --resume private/resume.pdf --job private/job.txt
```

Offline mode formats the source and runs local checks without loading CrewAI or calling any providers. The job description is optional. Matching recognises a curated vocabulary, common aliases and labelled skills lists. It can miss unfamiliar terms. An unmatched term is a prompt to check your wording, not evidence of a skill gap.

To make corrections, edit the plain text and rebuild into a different directory so the input is preserved.

```sh
uv run resume-agent create_website --offline --resume output/resume_updated.txt --out output/revised
```

Set `RESUME_FONT_PATH` in your shell to a compatible TrueType font if the available fonts cannot display your characters.

## Optional AI review

**AI runs send resume text, editing instructions and any job description to the configured providers.** Set the relevant keys in a local `.env` file. See [.env.example](.env.example) for model settings. Both roles can use the same provider by selecting two `openai/...` models or two `gemini/...` models.

```sh
uv run resume-agent update_resume --resume private/resume.pdf --job private/job.txt \
  --request "Shorten repetitive bullets and emphasise delivery outcomes."
```

The editor proposes line-specific changes, the reviewer checks them, and the hiring manager prioritises feedback. The application checks references, numbers, contact details, qualifiers and unfamiliar words before applying revisions. For a new credential, write `Add: ` followed by the exact fact on its own line. A new fact needs a matching section. Job requirements alone cannot authorise an addition.

The portfolio crew selects existing achievements by line number. Local code renders escaped content using fixed assets. Models never choose paths, write files, or supply executable code. **Review every change before sharing.** Automated checks cannot prove that an edit preserves the meaning of a sentence.

AI proposals are cached privately under `<out>/.cache/` by source text, request, job, model names, prompts and workflow version. A cache hit still rebuilds the outputs. Use `--refresh` to request a fresh review. Offline runs bypass the cache entirely.

## Commands and privacy

- Run `uv run resume-agent --help` for flags. Omitting the action prompts interactively. `uv run crewai run` and `uv run run_crew` also start the interactive flow. The legacy default input is `src/resume_agent_crewai/Resume.pdf`.
- `--out` sets the private output directory. `--site-dir` sets the portfolio destination. Inside a Git checkout, generated files must be ignored and untracked. GitHub Pages serves `docs/` on `main`. To update it, review the local preview and copy only `index.html`, `styles.css` and `script.js` into `docs/` before committing. The visible resume text and contact details will be public.
- Keep your source, reviews, build metadata and cache private. The portfolio includes contact details from the resume. Inspect it before sharing any site files. No command deploys a site.
- Ignore rules do not remove previously committed content from Git history. Check your index and history separately before making a repository public.

For a non-interactive run, pass a JSON object to the trigger. A missing request never prompts for input.

```sh
uv run run_with_trigger '{"user_path":"create_website","resume":"examples/resume.txt","offline":true}'
```

## Development

```sh
uv run ruff check src tests
uv run ruff format --check src tests
uv run python -m unittest discover -s tests
```

Tests use synthetic resumes. The integration test runs both CrewAI crews and mocks the HTTP responses from the model providers. No live keys are needed.

[MIT licence](LICENSE)
