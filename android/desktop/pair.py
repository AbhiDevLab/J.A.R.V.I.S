"""Optional LAN companion. Run interactively from the repository root."""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import ipaddress
import json
import os
import re
import secrets
import sqlite3
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
APPS = {"notepad": "notepad.exe", "calculator": "calc.exe", "explorer": "explorer.exe"}
PRIVATE = [ipaddress.ip_network(n) for n in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")]
LIMIT = 2500000


def credential(host, directory):
    """Short-lived, per-run TLS identity. The phone imports only the public certificate."""
    address = ipaddress.ip_address(host)
    now = dt.datetime.now(dt.timezone.utc)
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Jarvis pairing")])
    cert = (
        x509.CertificateBuilder()
        .subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=5)).not_valid_after(now + dt.timedelta(hours=12))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(address)]), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    pem = Path(directory) / "ephemeral.pem"
    pem.write_bytes(cert.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    try:
        context.load_cert_chain(str(pem))
    finally:
        pem.unlink()
    return context, {"ip": host, "token": secrets.token_urlsafe(32),
                     "cert": base64.b64encode(cert.public_bytes(serialization.Encoding.DER)).decode()}


def valid_id(item):
    value = item.get("id", "")
    if not isinstance(value, str) or not re.fullmatch("[a-zA-Z0-9_-]{1,100}", value):
        raise ValueError("Invalid id")
    return value


def text(item, size):
    value = item.get("text")
    if not isinstance(value, str) or not value.strip() or len(value) > size:
        raise ValueError("Invalid text")
    return value


def snapshot(db, payload):
    """Append unique messages, never delete data on the other end of a sync."""
    chats, notes = payload["chats"], payload["memories"]
    if not isinstance(chats, list) or not isinstance(notes, list) or len(chats) > 20 or len(notes) > 50:
        raise ValueError("Invalid snapshot")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS messages (
            id TEXT PRIMARY KEY, chat TEXT, role TEXT, text TEXT, time INTEGER
        );
        CREATE TABLE IF NOT EXISTS notes (id TEXT PRIMARY KEY, text TEXT UNIQUE);
    """)
    with db:
        for chat in chats:
            cid = valid_id(chat)
            if not isinstance(chat["messages"], list) or len(chat["messages"]) > 40:
                raise ValueError("Invalid messages")
            for msg in chat["messages"]:
                if msg["role"] not in ("assistant", "user") or not 0 < int(msg["time"]) < 10**14:
                    raise ValueError("Invalid role or timestamp")
                db.execute("INSERT OR IGNORE INTO messages VALUES (?,?,?,?,?)",
                           (valid_id(msg), cid, msg["role"], text(msg, 16000), int(msg["time"])))
        for note in notes:
            db.execute("INSERT OR IGNORE INTO notes VALUES (?,?)", (valid_id(note), text(note, 500)))
    result = {"ok": True, "chats": [], "memories": []}
    for (cid,) in db.execute("SELECT chat FROM messages GROUP BY chat ORDER BY max(time) DESC LIMIT 20"):
        rows = db.execute("SELECT id,role,text,time FROM messages WHERE chat=? ORDER BY time DESC LIMIT 40",
                          (cid,)).fetchall()
        result["chats"].append({"id": cid, "messages": [
            dict(id=i, role=r, text=t, time=ms) for i, r, t, ms in reversed(rows)]})
    for i, value in db.execute("SELECT id,text FROM notes ORDER BY rowid DESC LIMIT 50"):
        result["memories"].append(dict(id=i, text=value))
    return result


def desktop_data(db, incoming):
    """Optional adapter for the desktop's enabled semantic memory and MongoDB history."""
    from engine import memory, mongo_store
    # Mobile notes are upserted only if missing. Respect the desktop memory policy.
    known = {m["content"] for m in memory.list_memories(memory_type="semantic", limit=1000)}
    for note in incoming["memories"]:
        if note["text"] not in known:
            memory.remember(note["text"], key="mobile_" + note["id"], source="mobile")
    notes = [{"id": m["id"], "text": m["content"]} for m in
             memory.list_memories(memory_type="semantic", limit=50) if len(m["content"]) <= 500]
    chats = []
    if mongo_store._MONGO_AVAILABLE and mongo_store._collection is not None:
        collection = mongo_store._collection
        for chat in incoming["chats"]:
            if chat["id"].startswith("pc_"):
                continue
            messages = chat["messages"]
            for question, reply in zip(messages, messages[1:]):
                if question["role"] != "user" or reply["role"] != "assistant":
                    continue
                stamp = lambda m: dt.datetime.fromtimestamp(m["time"]/1000, dt.timezone.utc).isoformat()
                document = dict(conversation_id="mobile_" + chat["id"], model="mobile",
                                user_text=question["text"], assistant_text=reply["text"],
                                timestamp=stamp(reply), user_timestamp=stamp(question),
                                assistant_timestamp=stamp(reply))
                collection.update_one({"_id": "mobile_" + reply["id"]}, {"$setOnInsert": document}, upsert=True)
        for item in mongo_store.get_recent_conversations(20, strict=True):
            key = str(item["conversation_id"])
            if key.startswith("mobile_"):
                continue
            stable = lambda value: "pc_" + hashlib.sha256(value.encode()).hexdigest()[:32]
            messages = []
            for turn in mongo_store.get_conversation(key)[-20:]:
                for role in ("user", "assistant"):
                    content = turn.get(role + "_text", "")
                    if not content:
                        continue
                    stamp = turn.get(role + "_timestamp") or turn["timestamp"]
                    ms = int(dt.datetime.fromisoformat(str(stamp).replace("Z","+00:00")).timestamp()*1000)
                    messages.append(dict(id=stable(key+role+str(stamp)), time=ms, role=role, text=content[:4000]))
            if messages:
                chats.append(dict(id=stable(key), messages=messages))
    snapshot(db, {"chats": chats, "memories": notes})


def launch(action):
    if sys.platform != "win32" or action not in APPS:
        return False
    windows = Path(os.environ["SystemRoot"])
    exe = (windows if action == "explorer" else windows / "System32") / APPS[action]
    subprocess.Popen([str(exe)], shell=False)
    return True


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, data):
        raw = json.dumps(data, ensure_ascii=False).encode()
        if len(raw) > LIMIT:
            code, raw = 413, b"{}"
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        s = self.server
        auth = self.headers.get("Authorization", "").encode()
        if (self.path != "/v1" or time.monotonic() >= s.expires or
                not secrets.compare_digest(auth, ("Bearer " + s.token).encode())):
            return self.reply(403, {})
        try:
            length = int(self.headers.get("Content-Length", "-1"))
            if not 0 < length <= LIMIT:
                return self.reply(413, {})
            payload = json.loads(self.rfile.read(length))
            op = payload["op"]
            if op == "ping":
                return self.reply(200, {"ok": True})
            if op == "launch" and payload.get("action") in APPS:
                request = "Open " + APPS[payload["action"]]
            elif op == "sync":
                request = "Exchange recent chats and notes" + (" including desktop data" if s.desktop else "")
            else:
                return self.reply(400, {})
            with s.lock:
                if (time.monotonic() >= s.expires or not s.approve(self.client_address[0], request)
                        or time.monotonic() >= s.expires):
                    return self.reply(403, {})
                if op == "launch":
                    return self.reply(200, {"ok": launch(payload["action"])})
                db = sqlite3.connect(s.database)
                try:
                    result = snapshot(db, payload)
                    if s.desktop:
                        desktop_data(db, payload)
                        result = snapshot(db, {"chats": [], "memories": []})
                finally:
                    db.close()
                return self.reply(200, result)
        except (ValueError, TypeError, AttributeError, KeyError, IndexError, OverflowError):
            return self.reply(400, {})
        except Exception:
            return self.reply(503, {})


class Companion(ThreadingHTTPServer):
    daemon_threads = True
    def __init__(self, address, context, token, database, approve, desktop=False):
        super().__init__(address, Handler)
        self.context, self.token, self.database = context, token, database
        self.approve, self.desktop = approve, desktop
        self.lock = threading.Lock()
        self.expires = time.monotonic() + 12*3600

    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(10)
        return self.context.wrap_socket(sock, server_side=True), addr


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True, help="Your PC's private LAN IPv4 address")
    parser.add_argument("--desktop-data", action="store_true",
                        help="Include desktop semantic memory and available MongoDB history")
    options = parser.parse_args()
    if not any(ipaddress.ip_address(options.host) in r for r in PRIVATE):
        parser.error("Use a private LAN address")
    home = Path.home() / ".jarvis-mobile"
    home.mkdir(mode=0o700, exist_ok=True)
    def approve(peer, description):
        start = time.monotonic()
        choice = input(f"{peer} requests '{description}'. Type yes within 55 seconds to approve [no] ")
        return choice.strip().lower() == "yes" and time.monotonic() - start < 55
    with tempfile.TemporaryDirectory(dir=home) as directory:
        context, pair = credential(options.host, directory)
        with Companion((options.host, 8743), context, pair["token"],
                       home / "synced.sqlite", approve, options.desktop) as server:
            file = Path(directory) / "jarvis-pair.json"
            file.write_text(json.dumps(pair), encoding="utf-8")
            print(f"Privately transfer {file} to your phone. Import in Settings, then remove the transferred copy.")
            print(f"Approved exchanges persist in {database}. Use this profile only with your own phone.")
            print("Approve requests here. Ctrl+C revokes this session. Credentials expire after 12 hours.")
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
