#!/usr/bin/env python3
"""online/tools/matchlocal.py -- a local stand-in for the NetLink matchmaker (match_service.php), for testing Aether
Online before a real lobby ID is assigned. It answers the same GET requests sbhelper's HttpMatchmaker sends:

  action=wait     gameID, client_ip (12 digits), port   -> {"status": "waiting for a match"}
  action=match    gameID, client_ip, port               -> {"status": "found opponent", "opponent ip_address": [ip12, port]}
  action=status   gameID, client_ip                     -> {"status": "matched", "opponent ip_address": [...]} once, else "waiting"
  action=timeout  gameID, client_ip                     -> {"status": "removed"}

A request without a browser User-Agent gets HTTP 406, as the real server does; a wrong key gets "bad key".
Several helpers on one host are told apart by their port. In memory only; Python 3.5+, stdlib only.

  python matchlocal.py [--host 0.0.0.0] [--port 8069]
"""
import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

KEY = "mySuperSecretSaturnKey1234"


class Book:
    def __init__(self):
        self.lock = threading.Lock()
        self.waiting = {}   # gameID -> [(ip12, port), ...] in arrival order
        self.matched = {}   # (gameID, ip12) -> [(ip12, port) of the caller who matched them, ...]

    def wait(self, game, ip, port):
        with self.lock:
            q = self.waiting.setdefault(game, [])
            if (ip, port) not in q:
                q.append((ip, port))
        return {"status": "waiting for a match"}

    def match(self, game, ip, port):
        with self.lock:
            q = self.waiting.get(game, [])
            for i, (wip, wport) in enumerate(q):
                if (wip, wport) != (ip, port):
                    del q[i]
                    self.matched.setdefault((game, wip), []).append((ip, port))
                    return {"status": "found opponent", "opponent ip_address": [wip, wport]}
        return {"status": "no match"}

    def status(self, game, ip):
        with self.lock:
            told = self.matched.get((game, ip))
            if told:
                caller = told.pop(0)
                return {"status": "matched", "opponent ip_address": [caller[0], caller[1]]}
        return {"status": "waiting"}

    def timeout(self, game, ip):
        with self.lock:
            q = self.waiting.get(game, [])
            self.waiting[game] = [w for w in q if w[0] != ip]
            self.matched.pop((game, ip), None)
        return {"status": "removed"}


class Handler(BaseHTTPRequestHandler):
    book = None

    def log_message(self, fmt, *args):   # quiet; sbhelper logs the outcome
        pass

    def do_GET(self):
        ua = self.headers.get("User-Agent", "")
        if "Mozilla" not in ua:
            self.send_response(406)
            self.end_headers()
            return
        q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        if q.get("key") != KEY:
            out = {"status": "bad key"}
        else:
            game, ip, act = q.get("gameID", ""), q.get("client_ip", ""), q.get("action", "")
            port = int(q.get("port", "0") or 0)
            if act == "wait":
                out = self.book.wait(game, ip, port)
            elif act == "match":
                out = self.book.match(game, ip, port)
            elif act == "status":
                out = self.book.status(game, ip)
            elif act == "timeout":
                out = self.book.timeout(game, ip)
            else:
                out = {"status": "unknown action"}
        body = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def make_server(host="0.0.0.0", port=8069):
    handler = type("BoundHandler", (Handler,), {"book": Book()})
    return HTTPServer((host, port), handler)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8069)
    a = ap.parse_args()
    srv = make_server(a.host, a.port)
    print("matchlocal on http://%s:%d/match_service.php" % (a.host, srv.server_address[1]))
    srv.serve_forever()


if __name__ == "__main__":
    main()
