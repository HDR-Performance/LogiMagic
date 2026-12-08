"""Unix socket transport for the LogiMagic service."""

from __future__ import annotations

import json
import os
import signal
import socket
import socketserver
import threading
import time
from typing import TYPE_CHECKING, Any

from .config import socket_path

if TYPE_CHECKING:
    from .service import Service


class _Handler(socketserver.StreamRequestHandler):
    server: _Server

    def handle(self) -> None:
        service = self.server.service
        info = {"kind": "cli", "name": "", "since": time.time(), "calls": 0, "last": ""}
        key = id(self)
        with service.clients_lock:
            service.clients[key] = info
        try:
            self._serve(service, info)
        finally:
            with service.clients_lock:
                service.clients.pop(key, None)

    def _serve(self, service: Service, info: dict[str, Any]) -> None:
        for line in self.rfile:
            try:
                request = json.loads(line)
            except ValueError:
                continue
            method = request.get("method")
            if method == "hello":
                params = request.get("params", {})
                info["kind"] = "mcp" if params.get("client") == "mcp" else "gui"
                info["name"] = str(params.get("name", ""))[:80]
                reply = {"id": request.get("id"), "result": {"client": info["kind"]}}
            else:
                info["calls"] += 1
                info["last"] = str(method)
                try:
                    if info["kind"] == "mcp" and not service.settings["mcp"]["enabled"]:
                        raise PermissionError("MCP access is switched off in LogiMagic Settings")
                    result = service.call(method, request.get("params"), info["kind"])
                    reply = {"id": request.get("id"), "result": result}
                except Exception as error:
                    reply = {"id": request.get("id"), "error": f"{type(error).__name__}: {error}"}
            self.wfile.write((json.dumps(reply) + "\n").encode())
            self.wfile.flush()


class _Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    service: Service


def serve(allow_input_s: float = 0) -> None:
    """Start the local server and device workers."""
    from .service import Service

    path = socket_path()
    if os.path.exists(path):
        try:
            with socket.socket(socket.AF_UNIX) as probe:
                probe.connect(path)
            raise SystemExit(f"logimagic: a service is already running on {path}")
        except ConnectionRefusedError:
            os.unlink(path)
    old_umask = os.umask(0o177)  # socket readable and writable by this user only
    try:
        server = _Server(path, _Handler)
    finally:
        os.umask(old_umask)
    server.service = Service(allow_input_s)
    threading.Thread(target=server.service.restore_lighting, daemon=True).start()
    threading.Thread(target=server.service._keeper, daemon=True).start()
    threading.Thread(target=server.service.restore_settings, daemon=True).start()
    threading.Thread(target=server.service.profiles.watch, daemon=True).start()
    g512_worker = threading.Thread(target=server.service._g512_bindings_loop, daemon=True)
    g512_worker.start()

    def stop(*_: object) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    print(f"logimagic service listening on {path}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.service.shutdown_desk()
        server.service.profiles.stop.set()
        server.service.g512_stop.set()
        server.service.g512_reload.set()
        g512_worker.join()
        server.service.stop_bindings({}, "cli")
        server.service._release_dpi_indicator()
        for name in list(server.service.animators):
            server.service._stop_animation(name)
        server.service.output.close()
        server.server_close()
        os.unlink(path)


class Client:
    """Line-JSON client for the service socket."""

    def __init__(self, kind: str = "cli", path: str | None = None, name: str = "") -> None:
        self.sock = socket.socket(socket.AF_UNIX)
        try:
            self.sock.connect(path or socket_path())
            self.file = self.sock.makefile("rwb")
        except OSError:
            self.sock.close()
            raise
        self.next_id = 0
        if kind != "cli":
            try:
                self.call("hello", {"client": kind, "name": name})
            except Exception:
                self.close()
                raise

    def call(self, method: str, params: dict[str, Any] | None = None) -> Any:
        """Send a request and return its decoded result."""
        self.next_id += 1
        self.file.write((json.dumps({"id": self.next_id, "method": method, "params": params or {}}) + "\n").encode())
        self.file.flush()
        reply = json.loads(self.file.readline())
        if "error" in reply:
            raise RuntimeError(reply["error"])
        return reply["result"]

    def close(self) -> None:
        """Release the stream and socket."""
        try:
            self.file.close()
        finally:
            self.sock.close()
