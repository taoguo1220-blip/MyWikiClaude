"""Small CLI environment helpers."""
from __future__ import annotations

import os
import sys


def require_api_key() -> None:
    """Exit with a friendly message if ANTHROPIC_API_KEY is not configured."""
    if not os.getenv("ANTHROPIC_API_KEY"):
        print(
            "Error: ANTHROPIC_API_KEY is not set.\n"
            "Copy .env.example to .env and add your key, or set the "
            "ANTHROPIC_API_KEY environment variable.",
            file=sys.stderr,
        )
        raise SystemExit(1)
