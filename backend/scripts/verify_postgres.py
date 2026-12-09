"""Verify Alembic migrations + demo seed + analytics queries against real PostgreSQL (pgserver)."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pgserver
from alembic import command
from alembic.config import Config
from sqlalchemy import text

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))


def main() -> None:
    tmp_dir = Path(tempfile.mkdtemp(prefix="rev_pg_"))
    print(f"Starting embedded PostgreSQL in {tmp_dir}...")
    with pgserver.get_server(tmp_dir) as pg:
        uri = pg.get_uri()
        os.environ["DATABASE_URL"] = uri
        from app.core.config import get_settings
        get_settings.cache_clear()
        from app.core import database as db_mod
        db_mod.rebind(uri.replace("postgresql://", "postgresql+psycopg://"))

        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        command.upgrade(cfg, "head")
        print("Alembic upgrade head on PostgreSQL: OK")

        from app.demo.seed import seed_demo_workspace
        from app.services.analytics import overview_metrics

        with db_mod.SessionLocal() as db:
            res = seed_demo_workspace(db)
            print(f"Demo seed on PostgreSQL: {res}")
            org_id = res["organization_id"]
            import uuid
            ov = overview_metrics(db, uuid.UUID(org_id))
            print(f"PostgreSQL overview metrics: prospects={ov['total_prospects']}, pipeline=${ov['pipeline_value']}, won=${ov['won_revenue']}")
            cnt = db.execute(text("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'")).scalar()
            print(f"PostgreSQL public tables created: {cnt}")


if __name__ == "__main__":
    main()
