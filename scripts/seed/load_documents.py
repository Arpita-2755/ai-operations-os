"""Load the SYNTHETIC PDF corpus into each tenant via the same ingestion code as the upload API (rules extraction,
chunking, embeddings into pgvector). Usage: python scripts/seed/load_documents.py [--reset]"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "apps/api")]

from app.db import system_session, tenant_session  # noqa: E402
from app.routers.documents import ingest_pdf  # noqa: E402
from app.security import Principal  # noqa: E402
from sqlalchemy import text  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    args = ap.parse_args()
    with system_session() as db:
        tenants = db.execute(
            text("""SELECT t.id, t.slug, u.id, u.email FROM tenants t JOIN users u ON u.tenant_id=t.id
                                     WHERE t.slug IN ('demo','second') AND u.role='analyst_admin'""")
        ).all()
    for tid, slug, uid, email in tenants:
        folder = ROOT / "data/generated" / slug / "documents"
        principal = Principal(uid, tid, "analyst_admin", email)
        t0 = time.time()
        with tenant_session(tid) as db:
            if args.reset:
                db.execute(text("DELETE FROM documents"))
        n = 0
        files = sorted(folder.glob("*.pdf"))
        for i in range(0, len(files), 25):  # batches keep transactions short
            with tenant_session(tid) as db:
                for f in files[i : i + 25]:
                    ingest_pdf(db, principal, f.name, f.read_bytes(), prefer_llm=False)
                    n += 1
        print(f"{slug}: {n} documents in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
