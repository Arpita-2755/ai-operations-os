"""Small load smoke test against the LIVE API (free-tier friendly: ~300 requests, concurrency 8).

python tests/load/load_smoke.py [--base https://aiops-api-phi.vercel.app] -> results/load_smoke.json
Measures latency percentiles, throughput and error rate per endpoint under a modest concurrent workload.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
ENDPOINTS = [
    "/health",
    "/analytics/kpis",
    "/analytics/exceptions",
    "/inventory/risk?min_risk=0.5&limit=20",
    "/customers/risk?min_prob=0.3&limit=20",
    "/actions?limit=20",
    "/forecasts/P0072",
]


async def main(base: str, total: int, conc: int) -> None:
    async with httpx.AsyncClient(base_url=base, timeout=60) as c:
        tok = (
            await c.post("/auth/login", json={"email": "owner@demo.aiops-demo.com", "password": "Demo@2026!"})
        ).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}
        for ep in (
            ENDPOINTS
        ):  # warm-up (cold start excluded from the steady-state measurement, reported separately)
            await c.get(ep, headers=h)
        lat: dict[str, list[float]] = {e: [] for e in ENDPOINTS}
        errors: dict[str, int] = {e: 0 for e in ENDPOINTS}
        sem = asyncio.Semaphore(conc)

        async def one(i: int) -> None:
            ep = ENDPOINTS[i % len(ENDPOINTS)]
            async with sem:
                t = time.perf_counter()
                try:
                    r = await c.get(ep, headers=h)
                    ok = r.status_code == 200
                except httpx.HTTPError:
                    ok = False
                lat[ep].append((time.perf_counter() - t) * 1000)
                errors[ep] += 0 if ok else 1

        t0 = time.perf_counter()
        await asyncio.gather(*(one(i) for i in range(total)))
        wall = time.perf_counter() - t0
    allv = sorted(v for vs in lat.values() for v in vs)

    def pct(vs: list[float], p: float) -> float:
        s = sorted(vs)
        return round(s[min(len(s) - 1, int(p * len(s)))], 1)

    res = {
        "target": base,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "script": "python tests/load/load_smoke.py",
        "requests": total,
        "concurrency": conc,
        "wall_seconds": round(wall, 1),
        "throughput_rps": round(total / wall, 2),
        "error_rate": round(sum(errors.values()) / total, 4),
        "latency_ms": {
            "p50": pct(allv, 0.5),
            "p95": pct(allv, 0.95),
            "max": round(allv[-1], 1),
            "mean": round(statistics.mean(allv), 1),
        },
        "per_endpoint": {
            e: {"n": len(v), "p50": pct(v, 0.5), "p95": pct(v, 0.95), "errors": errors[e]}
            for e, v in lat.items()
        },
        "note": "Free-tier serverless (Vercel Hobby) + Neon free Postgres; small workload by design; warm instances.",
    }
    (ROOT / "results/load_smoke.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("throughput_rps", "error_rate", "latency_ms")}))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="https://aiops-api-phi.vercel.app")
    ap.add_argument("--n", type=int, default=280)
    ap.add_argument("--c", type=int, default=8)
    a = ap.parse_args()
    asyncio.run(main(a.base, a.n, a.c))
