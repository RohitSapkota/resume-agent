"""Resolve provider configuration at run time, after loading the project's .env."""

import os


def model_names() -> tuple[str, str]:
    return (
        os.getenv("RESUME_READER_MODEL", "gemini/gemini-3-flash-preview"),
        os.getenv("RESUME_EDITOR_MODEL", "openai/gpt-5-mini"),
    )


def _key_name(model: str) -> str:
    provider, _, name = model.partition("/")
    if provider not in {"openai", "gemini"} or not name.strip():
        raise ValueError("Models must use openai/<model> or gemini/<model>.")
    return {"openai": "OPENAI_API_KEY", "gemini": "GEMINI_API_KEY"}[provider]


def check_credentials() -> None:
    keys = {_key_name(model) for model in model_names()}
    missing = sorted(key for key in keys if not os.getenv(key, "").strip())
    if missing:
        raise ValueError(f"Set {', '.join(missing)} in .env or use --offline.")


def llm(*, reader: bool = False):
    from crewai import LLM

    model = model_names()[0 if reader else 1]
    return LLM(model=model, api_key=os.environ[_key_name(model)], timeout=120)
