"""Load the generated SYNTHETIC datasets into the demo and second tenants through the real ingestion pipeline.

Usage: python scripts/seed/load_demo.py [--reset] [--data data/generated]
--reset deletes the tenants' business data first (owner session; audit purge flag set explicitly).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "apps/api")]

from app.db import system_session, tenant_session  # noqa: E402
from sqlalchemy import text  # noqa: E402

from data.pipeline.ingest import LOAD_ORDER, ingest_bytes  # noqa: E402
from scripts.seed.seed_tenants import main as seed_tenants  # noqa: E402

BUSINESS_TABLES = [
    "copilot_messages",
    "document_chunks",
    "documents",
    "action_items",
    "predictions",
    "jobs",
    "rejected_rows",
    "uploads",
    "sales",
    "purchase_orders",
    "inventory_snapshots",
    "products",
    "customers",
    "suppliers",
]


def reset(tenant_id: object) -> None:
    with system_session() as db:
        for t in BUSINESS_TABLES:
            db.execute(text(f"DELETE FROM {t} WHERE tenant_id = :t"), {"t": str(tenant_id)})
        db.execute(text("SET LOCAL app.allow_audit_purge = 'on'"))
        db.execute(text("DELETE FROM audit_log WHERE tenant_id = :t"), {"t": str(tenant_id)})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--data", default=str(ROOT / "data/generated"))
    args = ap.parse_args()
    tenants = seed_tenants()
    summary = {}
    for slug, tid in tenants.items():
        if args.reset:
            reset(tid)
        folder = Path(args.data) / slug
        summary[slug] = {}
        for entity in LOAD_ORDER:
            path = folder / f"{entity}.csv"
            t0 = time.time()
            with tenant_session(tid) as db:  # RLS-enforced even for seeding
                out = ingest_bytes(db, tid, path.read_bytes(), path.name, entity=entity)
            r = out.result.report
            summary[slug][entity] = {
                "written": out.rows_written,
                "rejected": r["rows_rejected"],
                "dq": r["dq_score"],
                "s": round(time.time() - t0, 1),
            }
            print(slug, entity, summary[slug][entity], flush=True)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
