#!/usr/bin/env python3
"""Tests for the fixture server and the allowlisting proxy. Run: python3 evals/test_serve.py"""
import http.client
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "fixtures"))
import proxy  # noqa: E402
import serve  # noqa: E402


def record(api_dir, method, raw_path, body, headers=None, status=200):
    from urllib.parse import parse_qsl, urlsplit
    f = Path(api_dir) / serve.key_file(method, raw_path)
    f.write_text(json.dumps({"method": method, "path": urlsplit(raw_path).path, "query": dict(parse_qsl(urlsplit(raw_path).query, keep_blank_values=True)),
                             "status": status, "headers": headers or {}, "body": body}))


class ServeTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        (self.dir / "api").mkdir()
        self.log = self.dir / "log.jsonl"
        record(self.dir / "api", "GET", "/api/v4/groups/project/issues?labels=2026Sprint17&state=opened&per_page=1",
               [{"iid": 1}], {"x-total": "131", "x-next-page": ""})
        record(self.dir / "api", "GET", "/api/v4/groups/project/issues?page=1&per_page=100&labels=X", [{"iid": 1}], {"x-total": "2", "x-next-page": "2"})
        record(self.dir / "api", "GET", "/api/v4/groups/project/issues?page=2&per_page=100&labels=X", [{"iid": 2}], {"x-total": "2", "x-next-page": ""})
        record(self.dir / "api", "GET", "/api/v4/projects/project%2Fai/issues/5", {"iid": 5, "title": "t"})
        self.srv = serve.serve(self.dir, 0, str(self.log))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.port = self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown()

    def req(self, method, path):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request(method, path)
        r = c.getresponse()
        return r.status, {k.lower(): v for k, v in r.getheaders()}, r.read()

    def test_canonical_order_and_encoding(self):
        self.assertEqual(serve.canonical("get", "/api/v4/groups/project/issues?state=opened&labels=2026Sprint17&per_page=1"),
                         serve.canonical("GET", "/api/v4/groups/project/issues?per_page=1&labels=2026Sprint17&state=opened"))
        self.assertEqual(serve.canonical("GET", "/api/v4/projects/project%2Fai/issues/5"), serve.canonical("GET", "/api/v4/projects/project%2fai/issues/5"))

    def test_head_returns_headers_no_body(self):
        st, h, body = self.req("HEAD", "/api/v4/groups/project/issues?state=opened&labels=2026Sprint17&per_page=1")
        self.assertEqual((st, h["x-total"], body), (200, "131", b""))

    def test_pagination_headers(self):
        st, h, body = self.req("GET", "/api/v4/groups/project/issues?labels=X&per_page=100&page=1")
        self.assertEqual((st, h["x-next-page"], json.loads(body)[0]["iid"]), (200, "2", 1))
        st, h, body = self.req("GET", "/api/v4/groups/project/issues?labels=X&per_page=100&page=2")
        self.assertEqual((h["x-next-page"], json.loads(body)[0]["iid"]), ("", 2))

    def test_404_405_logged(self):
        self.assertEqual(self.req("GET", "/api/v4/nope")[0], 404)
        self.assertEqual(self.req("POST", "/api/v4/projects/project%2Fai/issues/5/notes")[0], 405)
        entries = [json.loads(l) for l in self.log.read_text().splitlines()]
        self.assertEqual([e["status"] for e in entries[-2:]], [404, 405])
        self.assertEqual(entries[-1]["method"], "POST")


class ProxyTests(unittest.TestCase):
    def test_connect_denied_and_allowed(self):
        log = Path(tempfile.mkdtemp()) / "proxy.jsonl"
        # a local TLS-less "upstream" that just echoes a line
        up = serve.ThreadingHTTPServer(("127.0.0.1", 0), serve.make_handler(tempfile.mkdtemp(), None))
        threading.Thread(target=up.serve_forever, daemon=True).start()
        px = proxy.serve(["127.0.0.1"], 0, str(log))
        pport = px.getsockname()[1]
        c = http.client.HTTPConnection("127.0.0.1", pport, timeout=5)
        c.request("CONNECT", "git.drupalcode.org:443")
        self.assertEqual(c.getresponse().status, 403)
        c = http.client.HTTPConnection("127.0.0.1", pport, timeout=5)
        c.set_tunnel("127.0.0.1", up.server_address[1])
        c.request("GET", "/api/v4/x")
        self.assertEqual(c.getresponse().status, 404)  # tunneled to the fixture server, which has no such key
        entries = [json.loads(l) for l in log.read_text().splitlines()]
        self.assertEqual([e["allowed"] for e in entries if "allowed" in e], [False, True])
        up.shutdown(); px.close()

    def test_tunnel_survives_idle_longer_than_connect_timeout(self):
        """The connect timeout must not leak into the relay: a model call can idle well past it before its first byte."""
        import socket as _socket
        from unittest import mock
        real = _socket.create_connection
        up = _socket.socket(); up.bind(("127.0.0.1", 0)); up.listen(1)

        def slow_upstream():
            c, _ = up.accept(); c.recv(1024); time.sleep(1.0); c.sendall(b"late\n"); c.close()
        threading.Thread(target=slow_upstream, daemon=True).start()
        px = proxy.serve(["127.0.0.1"], 0, None)
        with mock.patch.object(_socket, "create_connection", lambda addr, timeout=None: real(addr, timeout=0.3)):
            c = real(("127.0.0.1", px.getsockname()[1]), timeout=5)  # only the proxy's upstream connect is shortened
            c.sendall(b"CONNECT 127.0.0.1:%d HTTP/1.1\r\n\r\n" % up.getsockname()[1])
            self.assertIn(b"200", c.recv(1024))
            c.sendall(b"ping\n")
            self.assertEqual(c.recv(1024), b"late\n")
        c.close(); up.close(); px.close()


class LenientTests(unittest.TestCase):
    def test_extra_params_match_fuzzily_and_are_logged(self):
        d = Path(tempfile.mkdtemp()); (d / "api").mkdir(); log = d / "log.jsonl"
        record(d / "api", "GET", "/api/v4/groups/project/issues?labels=X&state=opened", [{"iid": 9}])
        srv = serve.serve(d, 0, str(log)); threading.Thread(target=srv.serve_forever, daemon=True).start()
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
        c.request("GET", "/api/v4/groups/project/issues?state=opened&labels=X&order_by=updated_at")  # extra param, same page → fuzzy
        r = c.getresponse(); body = json.loads(r.read())
        self.assertEqual((r.status, body[0]["iid"]), (200, 9))
        c.request("GET", "/api/v4/groups/project/issues?state=closed&labels=X")  # conflicting value → no match
        self.assertEqual(c.getresponse().status, 404)
        entries = [json.loads(l) for l in log.read_text().splitlines()]
        self.assertTrue(entries[0]["key"].startswith("fuzzy:"))
        c.request("GET", "/api/v4/groups/project/issues?state=opened&labels=X&page=2")  # page 2 of a page-less recording → 404, never a loop
        self.assertEqual(c.getresponse().status, 404)
        c.request("GET", "/api/v4/groups/project/issues?state=opened&labels=X&per_page=50")  # per_page mismatch → 404
        self.assertEqual(c.getresponse().status, 404)
        srv.shutdown()


if __name__ == "__main__":
    unittest.main(verbosity=1)
