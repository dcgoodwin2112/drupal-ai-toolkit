#!/usr/bin/env python3
"""Record live GitLab responses for a scenario.

  record.py <scenario-dir> [--glab] [--shuffle-seed N]

Reads <scenario>/manifest.txt: one request per line, `GET|HEAD <path-and-query>` relative to /api/v4 (a `#` starts a
comment). Writes <scenario>/api/<key>.json (method, path, query, status, headers, body), index.json (key → request), and
manifest.json (recorded date, count). `--glab` fetches with an authenticated glab for paths that need it (note bodies).
Arrays in bodies are shuffled with a fixed seed so nothing downstream can depend on API order.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import random
import subprocess
import sys
import urllib.request
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from serve import canonical, key_file  # noqa: E402

API = "https://git.drupalcode.org/api/v4"
KEEP = ("content-type", "x-total", "x-total-pages", "x-next-page", "x-prev-page", "x-page", "x-per-page")


def fetch(method, rel, use_glab):
    url = API + "/" + rel.lstrip("/")
    if use_glab and method == "GET":
        out = subprocess.run(["glab", "api", "-i", rel.lstrip("/")], capture_output=True, text=True, env=dict(os.environ, GITLAB_HOST="git.drupalcode.org"))
        if out.returncode != 0:
            raise RuntimeError(out.stderr.strip()[:200])
        head, _, body = out.stdout.partition("\n\n")
        status = int(head.split()[1]) if head.startswith("HTTP") else 200
        headers = {l.split(":", 1)[0].strip().lower(): l.split(":", 1)[1].strip() for l in head.splitlines()[1:] if ":" in l}
        return status, headers, json.loads(body) if body.strip() else None
    import time
    import urllib.error
    for attempt in range(6):
        req = urllib.request.Request(url, method=method, headers={"User-Agent": "evals-record"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                headers = {k.lower(): v for k, v in r.headers.items()}
                body = json.loads(r.read().decode()) if method == "GET" else None
                return r.status, headers, body
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 5:
                wait = int((e.headers.get("Retry-After") or "30").strip() or 30) if (e.headers.get("Retry-After") or "").strip().isdigit() else 30
                print("429 — waiting %ds" % wait, file=sys.stderr); time.sleep(wait); continue
            raise
    raise RuntimeError("gave up after 429s")


def shuffle(body, rnd):
    if isinstance(body, list):
        rnd.shuffle(body)
    return body


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scenario"); ap.add_argument("--glab", action="store_true"); ap.add_argument("--shuffle-seed", type=int, default=17)
    ap.add_argument("--until", help="drop list items whose created_at/updated_at is after this UTC date (freezes the scenario)")
    ap.add_argument("--force", action="store_true", help="re-record keys that already exist (default: resume)")
    a = ap.parse_args()
    scen = Path(a.scenario).resolve()
    if scen.is_relative_to(Path(__file__).resolve().parents[2]):
        ap.error("live recordings require a private directory outside the toolkit")
    api = scen / "api"
    if api.is_symlink():
        ap.error("refusing a linked recording directory")
    os.umask(0o077)
    api.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(a.shuffle_seed)
    index, n = {}, 0
    for line in (scen / "manifest.txt").read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        method, rel = line.split(None, 1)
        raw_path = "/api/v4/" + rel.lstrip("/")
        key = key_file(method.upper(), raw_path)
        if (api / key).exists() and not a.force:
            index[key] = canonical(method.upper(), raw_path); n += 1
            continue
        status, headers, body = fetch(method.upper(), rel, a.glab)
        if a.until and isinstance(body, list):
            body = [x for x in body if not (isinstance(x, dict) and (x.get("created_at") or "")[:10] > a.until)]
        rec = {"method": method.upper(), "path": urlsplit(raw_path).path, "query": dict(parse_qsl(urlsplit(raw_path).query, keep_blank_values=True)),
               "status": status, "headers": {k: v for k, v in headers.items() if k in KEEP}, "body": shuffle(body, rnd)}
        key = key_file(method.upper(), raw_path)
        (api / key).write_text(json.dumps(rec, indent=1))
        index[key] = canonical(method.upper(), raw_path); n += 1
        print("%s %s → %s (%s)" % (method.upper(), rel[:90], key, status))
    (api / "index.json").write_text(json.dumps(index, indent=1))
    (scen / "manifest.json").write_text(json.dumps({"recorded": dt.date.today().isoformat(), "until": a.until, "requests": n, "shuffle_seed": a.shuffle_seed}, indent=1))
    print("recorded %d request(s) on %s" % (n, dt.date.today().isoformat()))


if __name__ == "__main__":
    main()
