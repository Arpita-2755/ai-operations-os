"""Create/inspect Vercel projects and set their environment variables via the REST API (values never printed).

Usage:
  python scripts/deploy/vercel_setup.py ensure <project> <framework|none> <link_dir>
  python scripts/deploy/vercel_setup.py env <project> NAME=ENVVAR_SOURCE ... (value read from this process's env)
  python scripts/deploy/vercel_setup.py env-literal <project> NAME=value ...   (non-secret literal values only)
  python scripts/deploy/vercel_setup.py domain <project>                       (prints the production domain)
Env: VERCEL_TOKEN.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.vercel.com"


def call(method: str, path: str, body: dict | None = None) -> dict:
    for attempt in range(3):
        req = urllib.request.Request(  # noqa: S310 - fixed https host
            API + path,
            method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={
                "Authorization": f"Bearer {os.environ['VERCEL_TOKEN']}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310
                raw = r.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503) and attempt < 2:
                time.sleep(5 * (attempt + 1))
                continue
            detail = e.read().decode(errors="ignore")[:300]
            if e.code == 404:
                return {"_status": 404}
            raise SystemExit(f"Vercel API {method} {path} -> {e.code}: {detail}") from None
        except urllib.error.URLError:
            if attempt < 2:
                time.sleep(5 * (attempt + 1))
                continue
            raise
    return {}


def ensure(name: str, framework: str, link_dir: str) -> None:
    proj = call("GET", f"/v9/projects/{name}")
    if proj.get("_status") == 404:
        body: dict = {"name": name}
        if framework != "none":
            body["framework"] = framework
        proj = call("POST", "/v11/projects", body)
        print(f"created project {name}")
    else:
        print(f"project {name} exists")
    user = call("GET", "/v2/user")["user"]
    link = Path(link_dir) / ".vercel"
    link.mkdir(parents=True, exist_ok=True)
    org = proj.get("accountId") or user["id"]
    (link / "project.json").write_text(json.dumps({"orgId": org, "projectId": proj["id"]}), encoding="utf-8")


def set_env(name: str, pairs: list[str], literal: bool) -> None:
    proj = call("GET", f"/v9/projects/{name}")
    for pair in pairs:
        key, _, src = pair.partition("=")
        value = src if literal else os.environ.get(src, "")
        if not value:
            print(f"skip {key}: source empty")
            continue
        call(
            "POST",
            f"/v10/projects/{proj['id']}/env?upsert=true",
            {"key": key, "value": value, "type": "encrypted", "target": ["production", "preview"]},
        )
        print(f"set {key}")


def domain(name: str) -> None:
    proj = call("GET", f"/v9/projects/{name}")
    doms = call("GET", f"/v9/projects/{proj['id']}/domains").get("domains", [])
    prod = [d["name"] for d in doms if not d.get("redirect")]
    print(prod[0] if prod else "")


if __name__ == "__main__":
    cmd, project, *rest = sys.argv[1:]
    if cmd == "ensure":
        ensure(project, rest[0], rest[1])
    elif cmd == "env":
        set_env(project, rest, literal=False)
    elif cmd == "env-literal":
        set_env(project, rest, literal=True)
    elif cmd == "domain":
        domain(project)
    else:
        raise SystemExit(__doc__)
