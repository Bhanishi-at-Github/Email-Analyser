"""Print the Phase 5B synthetic evaluation report.

Read-only. Does not connect to PostgreSQL, call Groq, or classify stored mail.

From the backend directory:

    python ../scripts/phase5b_eval.py
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.evaluation.score import format_report, score_cases  # noqa: E402
from app.evaluation.synthetic_cases import synthetic_cases  # noqa: E402


def main() -> None:
    print(format_report(score_cases(synthetic_cases())))


if __name__ == "__main__":
    main()
