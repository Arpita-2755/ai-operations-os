"""CLI: python -m data.generator [--out data/generated] -> writes demo + second tenant datasets (SYNTHETIC)."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from data.generator.synthetic import DEMO, SECOND, Generator


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/generated")
    args = ap.parse_args()
    for cfg in (DEMO, SECOND):
        t0 = time.time()
        m = Generator(cfg).run(Path(args.out) / cfg.tenant)
        rows = {k: v["rows"] for k, v in m["tables"].items()}  # type: ignore[index, union-attr]
        print(f"{cfg.tenant}: {json.dumps(rows)} in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
