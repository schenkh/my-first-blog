"""Approval screen: read a ticket, check the draft, approve, edit, reject or escalate.

    python -m supportkit.web --engine claude

Local only. It never sends anything: connecting a helpdesk is pilot work.
"""
import argparse
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import log
from .agent import handle
from .engines import ENGINES, EngineError, make_engine
from .store import DEFAULT, Store, StoreError
from .taxonomy import TYPES


class Queue:
    def __init__(self, tickets, engine, log_path):
        self.engine, self.log_path, self.lock = engine, log_path, threading.Lock()
        self.items = {t["id"]: {"ticket": t, "result": None, "error": None, "decision": None} for t in tickets}

    def prepare(self):
        for item in self.items.values():
            try:
                item["result"] = handle(item["ticket"], self.engine)
                log.append(self.log_path, [log.drafted(item["ticket"], item["result"])])
            except Exception as err:  # one failed ticket must not hide the rest of the queue
                item["error"] = f"No draft: {err}" if isinstance(err, EngineError) else f"No draft ({type(err).__name__}). Handle this one by hand."
                print(f"{item['ticket']['id']}: {type(err).__name__}: {err}", file=sys.stderr)

    def decide(self, ticket_id, decision, reply, seconds):
        with self.lock:
            item = self.items[ticket_id]
            if item["decision"]:
                raise ValueError("already decided")
            if not item["result"]:
                raise ValueError("there is no draft to decide on")
            if decision == "approved" and reply.strip() != item["result"]["reply"].strip():
                decision = "edited"
            log.append(self.log_path, [log.decided(ticket_id, decision, min(max(seconds, 0), 3600))])
            item["decision"], item["final"] = decision, reply
            return item

    def view(self):
        return {"engine": self.engine.name, "model": self.engine.model, "items": list(self.items.values()),
                "types": {k: t.name for k, t in TYPES.items()}, "kb": self.engine.store.kb, "store": self.engine.store.name}


def make_handler(queue, port):
    page = (Path(__file__).parent / "approve.html").read_bytes()
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, body, kind="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.headers.get("Host") not in hosts:  # blocks DNS rebinding
                return self.reply(403, {"error": "forbidden"})
            if self.path == "/":
                return self.reply(200, page, "text/html")
            if self.path == "/api/queue":
                return self.reply(200, queue.view())
            self.reply(404, {"error": "not found"})

        def do_POST(self):
            # A JSON content type cannot be sent cross-site without a preflight, which this server never grants.
            if self.headers.get("Host") not in hosts or self.headers.get("Content-Type") != "application/json":
                return self.reply(403, {"error": "forbidden"})
            if self.path != "/api/decide":
                return self.reply(404, {"error": "not found"})
            try:
                length = int(self.headers.get("Content-Length", 0))
                if length > 100_000:
                    return self.reply(413, {"error": "too large"})
                data = json.loads(self.rfile.read(length))
                self.reply(200, queue.decide(data["id"], data["decision"], str(data["reply"]), float(data["seconds"])))
            except (KeyError, TypeError, ValueError) as err:
                self.reply(400, {"error": str(err)})

        def log_message(self, *args):
            pass

    return Handler


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--engine", choices=ENGINES, default="rules")
    p.add_argument("--model")
    p.add_argument("--port", type=int, default=8020)
    p.add_argument("--store", default=str(DEFAULT), help="store folder")
    p.add_argument("--tickets", help="default: demo-tickets.json in the store folder")
    p.add_argument("--log", default="runs/agent-log.jsonl")
    args = p.parse_args()
    try:
        store = Store(args.store)
        engine = make_engine(args.engine, args.model, store)
        tickets = json.loads(Path(args.tickets or store.folder / "demo-tickets.json").read_text(encoding="utf-8"))
        if not tickets:
            raise StoreError("there are no tickets to show; add some to demo-tickets.json or pass --tickets")
    except (EngineError, StoreError, OSError) as err:
        sys.exit(f"error: {err}")
    queue = Queue(tickets, engine, args.log)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(queue, args.port))
    threading.Thread(target=queue.prepare, daemon=True).start()
    print(f"http://127.0.0.1:{args.port}  engine: {engine.name}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
