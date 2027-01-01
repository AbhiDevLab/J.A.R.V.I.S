"""Bind Eel to this launch and the local browser which opened the dashboard."""
import os
from pathlib import Path
import secrets
import socket
import subprocess
import webbrowser

import bottle
import eel
import gevent


def local_app(port, token):
    app = bottle.Bottle()
    host = f"127.0.0.1:{port}"
    cookie = f"jarvis_{port}"

    @app.get("/launch/" + token)
    def launch():
        bottle.response.set_cookie(cookie, token, path="/eel", httponly=True, samesite="strict")
        bottle.redirect("/index.html")

    @app.hook("before_request")
    def restrict_bridge():
        req = bottle.request
        if req.get_header("Host") != host:
            bottle.abort(403)
        if req.path.rstrip("/") == "/eel" or req.environ.get("wsgi.websocket") is not None:
            if (req.get_header("Origin") != "http://" + host or req.path != "/eel"
                    or req.get_cookie(cookie) != token):
                bottle.abort(403)

    @app.hook("after_request")
    def protect_pages():
        bottle.response.set_header("X-Frame-Options", "DENY")
        bottle.response.set_header("Referrer-Policy", "no-referrer")
    return app


def _open(url):
    for suffix in ("BraveSoftware/Brave-Browser/Application/brave.exe",
                   "Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"):
        for name in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            if not os.getenv(name):
                continue
            binary = Path(os.environ[name]) / suffix
            if binary.is_file():
                try:
                    subprocess.Popen([str(binary), "--app=" + url])
                    return
                except OSError:
                    continue
    webbrowser.open(url)


def serve():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    token = secrets.token_urlsafe(32)
    app = local_app(port, token)
    gevent.spawn_later(0.25, _open, f"http://127.0.0.1:{port}/launch/{token}")
    eel.start("index.html", host="127.0.0.1", port=port, app=app, mode=None)
