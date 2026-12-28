"""Run the real FastAPI app in-process, with no server and no threads.

This powers the GitHub Pages live demo: the frontend loads Pyodide (CPython
compiled to WebAssembly) in a Web Worker, mounts this backend package, calls
`boot()` once, and then routes every API request through `handle()`. The
request goes through the same routes, services, signals, aggregator and
economics code as the Docker/server build, so the browser produces the same
scores. Only the transport differs: an in-memory ASGI call instead of HTTP.

Two adaptations make that possible in a browser:

* Pyodide has no threads, so `anyio.to_thread.run_sync` (which FastAPI and
  Starlette use to run sync endpoints and dependencies) is replaced with an
  inline call. See `install_inline_threadpool()`.
* Storage is the worker's in-memory filesystem: the SQLite database, uploaded
  evidence and catalog images live only as long as the browser tab.
"""
from __future__ import annotations

import asyncio
import os
from typing import Any

_app: Any = None


def install_inline_threadpool() -> None:
    """Run "threadpool" work inline on the event loop (no threads in Pyodide)."""
    import anyio.to_thread

    async def run_sync(func, *args, abandon_on_cancel=False, cancellable=None, limiter=None):
        return func(*args)

    anyio.to_thread.run_sync = run_sync


def boot(data_dir: str = "/home/pyodide/rei-data") -> None:
    """Configure storage, create the database and seed the demo catalog.

    Must run before `app` is imported anywhere: settings and the SQLAlchemy
    engine are created at import time from these environment variables.
    """
    global _app
    if _app is not None:
        return
    os.makedirs(data_dir, exist_ok=True)
    os.environ.setdefault("APP_ENV", "browser-demo")
    os.environ.setdefault("LOG_LEVEL", "WARNING")
    os.environ.setdefault("DATABASE_URL", f"sqlite:///{data_dir}/app.db")
    os.environ.setdefault("EVIDENCE_STORAGE_DIR", f"{data_dir}/evidence")
    os.environ.setdefault("CATALOG_STORAGE_DIR", f"{data_dir}/catalog")
    install_inline_threadpool()

    from app.db import init_db
    from app.main import app

    init_db()
    _app = app


async def handle(
    method: str,
    path: str,
    headers: list[tuple[str, str]],
    body: bytes = b"",
    app: Any = None,
) -> tuple[int, list[tuple[str, str]], bytes]:
    """Send one HTTP-shaped request to the ASGI app and collect the response."""
    target = app if app is not None else _app
    if target is None:
        raise RuntimeError("browser_runtime.boot() has not been called")

    raw_path, _, query = path.partition("?")
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": raw_path,
        "raw_path": raw_path.encode("utf-8"),
        "query_string": query.encode("latin-1"),
        "root_path": "",
        "headers": [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in headers],
        "client": ("127.0.0.1", 0),
        "server": ("browser-demo", 80),
        "state": {},
    }

    request_sent = False
    response_done = asyncio.Event()

    async def receive() -> dict:
        nonlocal request_sent
        if not request_sent:
            request_sent = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}
        await response_done.wait()
        return {"type": "http.disconnect"}

    status = 500
    response_headers: list[tuple[str, str]] = []
    chunks: list[bytes] = []

    async def send(message: dict) -> None:
        nonlocal status, response_headers
        if message["type"] == "http.response.start":
            status = message["status"]
            response_headers = [
                (k.decode("latin-1"), v.decode("latin-1")) for k, v in message.get("headers", [])
            ]
        elif message["type"] == "http.response.body":
            chunks.append(message.get("body", b""))
            if not message.get("more_body", False):
                response_done.set()

    try:
        await target(scope, receive, send)
    except Exception:
        # Starlette's ServerErrorMiddleware sends the 500 JSON response and
        # then re-raises for the server to log. A real server would swallow
        # it after logging; do the same once a response has been sent.
        if not response_done.is_set():
            raise
    response_done.set()
    return status, response_headers, b"".join(chunks)
