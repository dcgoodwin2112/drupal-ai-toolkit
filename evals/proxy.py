#!/usr/bin/env python3
"""Allowlisting CONNECT proxy for eval sandboxes (stdlib).

  proxy.py --allow host1,host2 [--port 0] [--log FILE]   prints "PORT <n>" when ready

CONNECT to an allowed host is tunneled; anything else (other hosts, plain-HTTP absolute URIs) gets 403
and a log line. Set HTTPS_PROXY/HTTP_PROXY to it and NO_PROXY=127.0.0.1,localhost for the fixture server.
"""
import argparse
import json
import socket
import threading
import time


def _log(path, entry):
    if path:
        with open(path, "a") as f:
            f.write(json.dumps(entry) + "\n")


def _pipe(a, b):
    try:
        while True:
            data = a.recv(65536)
            if not data:
                break
            b.sendall(data)
    except OSError:
        pass
    finally:
        for s in (a, b):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def _allowed(host, allow):
    """Exact host, or suffix match for entries starting with '.' (e.g. '.githubcopilot.com')."""
    return any(host == a or (a.startswith(".") and host.endswith(a)) for a in allow)


def handle(client, allow, log_path):
    try:
        client.settimeout(10)
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = client.recv(4096)
            if not chunk:
                return
            head += chunk
        line = head.split(b"\r\n", 1)[0].decode(errors="replace")
        method, target = (line.split(" ") + ["", ""])[:2]
        host = target.split(":")[0] if method == "CONNECT" else target.split("/")[2].split(":")[0] if "://" in target else ""
        if method != "CONNECT" or not _allowed(host, allow):
            _log(log_path, {"ts": time.time(), "method": method, "target": target, "allowed": False})
            client.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            return
        port = int(target.split(":")[1]) if ":" in target else 443
        _log(log_path, {"ts": time.time(), "method": method, "target": target, "allowed": True})
        upstream = socket.create_connection((host, port), timeout=15)
        upstream.settimeout(None)  # connect timeout only; a streaming model call can idle >15s before its first byte
        client.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
        client.settimeout(None)
        t = threading.Thread(target=_pipe, args=(upstream, client), daemon=True)
        t.start()
        _pipe(client, upstream)
    except Exception as ex:  # noqa: BLE001
        _log(log_path, {"ts": time.time(), "error": str(ex)})
    finally:
        try:
            client.close()
        except OSError:
            pass


def serve(allow, port=0, log_path=None):
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", port))
    srv.listen(64)

    def loop():
        while True:
            try:
                c, _ = srv.accept()
            except OSError:
                return
            threading.Thread(target=handle, args=(c, set(allow), log_path), daemon=True).start()

    threading.Thread(target=loop, daemon=True).start()
    return srv


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--allow", default="")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--log", default=None)
    a = ap.parse_args()
    srv = serve([h for h in a.allow.split(",") if h], a.port, a.log)
    print("PORT %d" % srv.getsockname()[1], flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
