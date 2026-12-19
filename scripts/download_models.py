"""Download separation models and PDF fonts into data/models (same code path as the in-app screen).

Usage: uv run --project backend python scripts/download_models.py [--fast-only]
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.audio import models  # noqa: E402


def main() -> None:
    fast_only = "--fast-only" in sys.argv
    for m in models.registry():
        if fast_only and m.purpose != "2stem_fast":
            continue
        if models.is_downloaded(m.name):
            print(f"✓ {m.label} already downloaded")
            continue
        print(f"↓ {m.label} (~{m.size_mb} MB)…", flush=True)
        models.download_model(m.name)
        print(f"✓ {m.label}")
    print("↓ fonts…", flush=True)
    models.download_fonts()
    print("✓ all done")


if __name__ == "__main__":
    main()
