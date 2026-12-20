"""Standalone CLI script to initialize/seed the demo workspace."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.demo.seed import DEMO_EMAIL, DEMO_PASSWORD, seed_demo_workspace  # noqa: E402


def main() -> None:
    from app.core.config import settings
    if not settings.sandbox:
        raise SystemExit("Demo seed disabled")
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        res = seed_demo_workspace(db)
    print(f"Seed result: {res} | demo login: {DEMO_EMAIL} / {DEMO_PASSWORD}")


if __name__ == "__main__":
    main()
