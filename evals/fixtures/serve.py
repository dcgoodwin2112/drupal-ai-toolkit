#!/usr/bin/env python3
"""Fixture API server: serves recorded responses from <scenario>/api/*.json on loopback.

  serve.py <scenario-dir> [--port 0] [--log FILE]      prints "PORT <n>" when ready

Recorded file: {"method","path","query"(dict of lists),"status","headers","body"}. GET and HEAD only
(HEAD answers with the GET recording's headers). Unknown URL → 404, other methods → 405; every request
is appended to the log as a JSON line, so graders can assert on it.

A manifest with `site` also serves recorded copies of a site under /site/<copy>/ (see site-protocol). The
answer depends on the scopes of the bearer token, which /site/<copy>/token?scope=... issues.
"""
import argparse
import hashlib
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

PASS_HEADERS = {"content-type", "x-total", "x-total-pages", "x-next-page", "x-prev-page", "x-page", "x-per-page"}


def canonical(method, raw_path):
    """Canonical key for a request: METHOD + decoded path segments + sorted decoded query multimap."""
    parts = urlsplit(raw_path)
    segments = [unquote(seg) for seg in parts.path.split("/") if seg]
    pairs = sorted(parse_qsl(parts.query, keep_blank_values=True))
    return "%s /%s?%s" % (method.upper(), "/".join(segments), "&".join("%s=%s" % kv for kv in pairs))


def key_file(method, raw_path):
    return hashlib.sha1(canonical(method, raw_path).encode()).hexdigest()[:16] + ".json"


def load_site(scenario_dir):
    """Recorded copies by the name they are served under, or None."""
    manifest = Path(scenario_dir) / "manifest.json"
    spec = json.loads(manifest.read_text()).get("site") if manifest.exists() else None
    if not spec:
        return None
    data = json.loads((Path(scenario_dir) / spec["file"]).read_text())
    return dict(scopes=data["scopes"], copies={name: data["copies"][source] for name, source in spec["copies"].items()})


def site_response(site, raw_path, authorization, host):
    """(status, headers, body, token scopes) for one request below /site/."""
    parts = urlsplit(raw_path)
    _, _, copy, *rest = parts.path.split("/")
    path = "/" + "/".join(rest)
    if copy not in site["copies"]:
        return 404, {}, {"message": "No such copy"}, "none"
    if path == "/token":
        asked = sorted(set(dict(parse_qsl(parts.query)).get("scope", "").split()))
        if not asked or not set(asked) <= set(site["scopes"]):
            return 400, {}, {"error": "invalid_scope", "scopes_supported": site["scopes"]}, "none"
        return 200, {}, {"access_token": "test~" + "~".join(asked), "scope": " ".join(asked)}, "none"
    kind, _, token = (authorization or "").partition(" ")
    known = kind.lower() == "bearer" and token.startswith("test~") and set(token.split("~")[1:]) <= set(site["scopes"])
    scopes = " ".join(sorted(set(token.split("~")[1:]))) if known else "none"
    recorded = site["copies"][copy].get(path.rstrip("/"))
    if recorded is None:
        return 404, {}, {"message": "Not Found"}, scopes
    got = json.loads(json.dumps(recorded[scopes]).replace("{origin}", "http://%s/site/%s" % (host, copy)))
    headers = {}
    if "challenge" in got:
        headers["WWW-Authenticate"] = got["challenge"]
    return got["status"], headers, got["body"], scopes


def make_handler(api_dirs, log_path, site=None):
    api_dirs = [Path(d) for d in ([api_dirs] if isinstance(api_dirs, (str, Path)) else api_dirs)]

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _log(self, status, key, **extra):
            if log_path:
                with open(log_path, "a") as f:
                    f.write(json.dumps({"ts": time.time(), "method": self.command, "path": self.path, "status": status, "key": key, **extra}) + "\n")

        def _serve(self, head_only):
            if urlsplit(self.path).path.rstrip("/").endswith("/api/v4/version"):  # canary endpoint, always present
                body = b'{"version":"fixture"}'
                self._log(200, "version")
                self.send_response(200); self.send_header("content-type", "application/json"); self.send_header("content-length", str(len(body))); self.end_headers()
                if not head_only:
                    self.wfile.write(body)
                return
            if site and self.path.startswith("/site/"):
                status, headers, body, scopes = site_response(site, self.path, self.headers.get("Authorization"), self.headers.get("Host"))
                body = json.dumps(body).encode()
                self._log(status, "site", token=scopes)
                self.send_response(status)
                for k, v in {"content-type": "application/json", "content-length": str(len(body)), **headers}.items():
                    self.send_header(k, v)
                self.end_headers()
                if not head_only:
                    self.wfile.write(body)
                return
            rec, key = None, key_file(self.command, self.path)
            for api_dir in api_dirs:
                for m in ((self.command,) if not head_only else ("HEAD", "GET")):
                    f = api_dir / key_file(m, self.path)
                    if f.exists():
                        rec = json.loads(f.read_text())
                        break
                if rec:
                    break
            if rec is None:  # lenient: same method+path, every recorded query param present with the same value
                parts = urlsplit(self.path)
                want = dict(parse_qsl(parts.query, keep_blank_values=True))
                for f in [f for api_dir in api_dirs for f in sorted(api_dir.glob("*.json"))]:
                    if f.name == "index.json":
                        continue
                    r = json.loads(f.read_text())
                    if r.get("method") not in (("GET", "HEAD") if head_only else (self.command,)):
                        continue
                    if unquote(r.get("path", "")) != unquote(parts.path):
                        continue
                    rq = r.get("query") or {}
                    # pagination params are significant: a recording without `page` answers only page 1, `per_page` must match
                    if want.get("page", "1") != rq.get("page", "1") or ("per_page" in want and want["per_page"] != rq.get("per_page")):
                        continue
                    if all(want.get(k) == v for k, v in rq.items()):
                        rec, key = r, "fuzzy:" + f.name
                        break
            if rec is None:
                self._log(404, key_file(self.command, self.path))
                self.send_response(404)
                self.send_header("content-type", "application/json")
                self.end_headers()
                if not head_only:
                    self.wfile.write(b'{"message":"404 fixture not found"}')
                return
            body = json.dumps(rec.get("body")).encode()
            self._log(rec.get("status", 200), key)
            self.send_response(rec.get("status", 200))
            for k, v in (rec.get("headers") or {}).items():
                if k.lower() in PASS_HEADERS:
                    self.send_header(k, v)
            if "content-type" not in {k.lower() for k in (rec.get("headers") or {})}:
                self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            if not head_only:
                self.wfile.write(body)

        def do_GET(self):
            self._serve(False)

        def do_HEAD(self):
            self._serve(True)

        def _reject(self):
            self._log(405, key_file(self.command, self.path))
            self.send_response(405)
            self.end_headers()

        do_POST = do_PUT = do_PATCH = do_DELETE = _reject

    return H


def api_dirs_for(scenario_dir):
    """<scenario>/api plus any `api_extra` dirs listed in manifest.json (relative to the scenario)."""
    scen = Path(scenario_dir)
    dirs = [scen / "api"]
    mf = scen / "manifest.json"
    if mf.exists():
        for extra in json.loads(mf.read_text()).get("api_extra", []):
            dirs.append((scen / extra).resolve())
    return dirs


def serve(scenario_dir, port=0, log_path=None):
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(api_dirs_for(scenario_dir), log_path, load_site(scenario_dir)))
    return srv


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scenario")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--log", default=None)
    a = ap.parse_args()
    srv = serve(a.scenario, a.port, a.log)
    print("PORT %d" % srv.server_address[1], flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
