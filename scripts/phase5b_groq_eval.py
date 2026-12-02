"""Run the Phase 5B prompts on the 17 synthetic fixtures via Groq.

Does not open PostgreSQL, IMAP, or Zoho. Sends only synthetic fixture text.
Writes docs/PHASE5B_GROQ_EVALUATION.md.

From the backend directory:

    .\\.venv\\Scripts\\python.exe ..\\scripts\\phase5b_groq_eval.py
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1] / "backend"
REPO_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.ai.groq_provider import GroqProvider  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.evaluation.groq_synthetic import (  # noqa: E402
    REQUIRED_MODEL,
    evaluate_cases,
    render_markdown,
)
from app.evaluation.synthetic_cases import synthetic_cases  # noqa: E402


def main() -> None:
    settings = get_settings()
    if not settings.groq_api_key:
        raise SystemExit("GROQ_API_KEY is missing. Refusing to fall back to the mock provider.")
    provider = GroqProvider(
        api_key=settings.groq_api_key,
        model=REQUIRED_MODEL,
        base_url=settings.groq_base_url or "https://api.groq.com",
        timeout_seconds=settings.ai_timeout_seconds,
        max_retries=settings.ai_max_retries,
        backoff_seconds=settings.ai_retry_backoff_seconds,
        temperature=settings.ai_temperature,
    )
    report = evaluate_cases(synthetic_cases(), provider, pause_seconds=1.5)
    if report["provider"] != "groq" or report["model"] != REQUIRED_MODEL:
        raise SystemExit("Evaluation did not use the required Groq model.")
    destination = REPO_ROOT / "docs" / "PHASE5B_GROQ_EVALUATION.md"
    destination.write_text(render_markdown(report), encoding="utf-8")
    print(
        "Wrote",
        destination.name,
        "category",
        report["category_correct"],
        "/",
        report["classification_valid"],
        "failures",
        len(report["failures"]),
    )


if __name__ == "__main__":
    main()
