#!/usr/bin/env python3
"""Run an isolated full-stack smoke test (disposable Postgres + fake LLM + FastAPI + built UI).

Never reads or modifies backend/.env or any developer database.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
FRONTEND_DIR = ROOT / "frontend"
POSTGRES_IMAGE = "tensorchord/vchord-postgres:pg18-v1.1.1"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_for_url(url: str, timeout: float = 30.0) -> None:
    deadline = time.monotonic() + timeout
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2.0) as resp:
                if 200 <= resp.status < 300:
                    return
        except Exception as err:
            last_err = err
        time.sleep(0.25)
    raise RuntimeError(f"Timed out waiting for {url}: {last_err}")


class FakeLMStudioHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, _format: str, *_args: object) -> None:
        return

    def do_GET(self) -> None:
        print(f"[fake-llm] GET {self.path}", flush=True)
        if self.path.startswith("/api/v1/models"):
            body = json.dumps(
                {
                    "models": [
                        {
                            "type": "llm",
                            "key": "smoke-model",
                            "display_name": "Smoke Model",
                            "loaded_instances": [{"id": "smoke-model"}],
                        }
                    ]
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.send_header("Connection", "close")
        self.end_headers()

    def do_POST(self) -> None:
        print(f"[fake-llm] POST {self.path}", flush=True)
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length) or b"{}")
        if self.path.startswith("/v1/chat/completions"):
            if payload.get("stream"):
                chunks = [
                    {"choices": [{"delta": {"role": "assistant", "content": "The tavern "}}]},
                    {"choices": [{"delta": {"content": "door creaks open."}}]},
                    {"choices": [{"delta": {}, "finish_reason": "stop"}]},
                ]
                body = "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks).encode()
                body += b"data: [DONE]\n\n"
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(body)
                self.wfile.flush()
                return

            body = json.dumps(
                {
                    "id": "smoke-completion",
                    "object": "chat.completion",
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": "Smoke Tale"},
                            "finish_reason": "stop",
                        }
                    ],
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.send_header("Connection", "close")
        self.end_headers()


def main() -> int:
    container_name: str | None = None
    backend_proc: subprocess.Popen[bytes] | None = None
    frontend_proc: subprocess.Popen[bytes] | None = None
    storage_dir = Path(tempfile.mkdtemp(prefix="tbm-smoke-"))

    llm_server = ThreadingHTTPServer(("127.0.0.1", 0), FakeLMStudioHandler)
    llm_port = llm_server.server_address[1]
    llm_thread = threading.Thread(target=llm_server.serve_forever, daemon=True)
    llm_thread.start()

    try:
        db_url = os.environ.get("SMOKE_DATABASE_URL")
        if not db_url:
            container_name = f"tbm-smoke-pg-{os.getpid()}"
            subprocess.run(
                [
                    "docker",
                    "run",
                    "--rm",
                    "-d",
                    "--name",
                    container_name,
                    "-e",
                    "POSTGRES_USER=tbm_smoke",
                    "-e",
                    "POSTGRES_PASSWORD=tbm_smoke",
                    "-e",
                    "POSTGRES_DB=tbm_smoke",
                    "-p",
                    "127.0.0.1::5432",
                    POSTGRES_IMAGE,
                ],
                check=True,
                stdout=subprocess.DEVNULL,
            )
            port_out = subprocess.check_output(
                ["docker", "port", container_name, "5432/tcp"], text=True
            ).strip()
            pg_port = port_out.splitlines()[0].rsplit(":", 1)[1]
            db_url = f"postgresql://tbm_smoke:tbm_smoke@127.0.0.1:{pg_port}/tbm_smoke"

            deadline = time.monotonic() + 30.0
            while time.monotonic() < deadline:
                probe = subprocess.run(
                    ["docker", "exec", container_name, "pg_isready", "-U", "tbm_smoke", "-d", "tbm_smoke"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                if probe.returncode == 0:
                    break
                time.sleep(0.3)
            else:
                raise RuntimeError("Disposable PostgreSQL container did not become ready")

        backend_bin = BACKEND_DIR / ".venv" / "bin"
        python_cmd = str(backend_bin / "python") if (backend_bin / "python").exists() else sys.executable
        alembic_cmd = str(backend_bin / "alembic") if (backend_bin / "alembic").exists() else "alembic"

        be_port = free_port()
        fe_port = free_port()

        be_env = {
            **os.environ,
            "DATABASE_URL": db_url,
            "STORAGE_PATH": str(storage_dir),
            "ENVIRONMENT": "development",
            "API_HOST": "127.0.0.1",
            "API_PORT": str(be_port),
            "LMSTUDIO_HOST": f"http://127.0.0.1:{llm_port}",
            "HF_HUB_OFFLINE": "1",
            "RAG__ENABLED": "false",
            "RAG__RERANK__ENABLED": "false",
            "RAG__VECTORIZE_MESSAGES": "false",
            "LOGGING__AUDIT_ENABLED": "false",
        }

        subprocess.run(
            [alembic_cmd, "upgrade", "head"],
            cwd=BACKEND_DIR,
            env=be_env,
            check=True,
        )

        backend_proc = subprocess.Popen(
            [python_cmd, "-m", "uvicorn", "src.main:app", "--host", "127.0.0.1", "--port", str(be_port)],
            cwd=BACKEND_DIR,
            env=be_env,
        )
        wait_for_url(f"http://127.0.0.1:{be_port}/health", timeout=30.0)

        fe_env = {
            **os.environ,
            "VITE_USE_MOCKS": "false",
            "VITE_API_TARGET": f"http://127.0.0.1:{be_port}",
            "SMOKE_BASE_URL": f"http://127.0.0.1:{fe_port}",
        }
        subprocess.run(["bun", "run", "build"], cwd=FRONTEND_DIR, env=fe_env, check=True)
        frontend_proc = subprocess.Popen(
            ["bun", "run", "preview", "--host", "127.0.0.1", "--port", str(fe_port), "--strictPort"],
            cwd=FRONTEND_DIR,
            env=fe_env,
            start_new_session=True,
        )
        wait_for_url(f"http://127.0.0.1:{fe_port}/", timeout=30.0)

        result = subprocess.run(
            ["bunx", "playwright", "test", "--config", "playwright.smoke.config.ts"],
            cwd=FRONTEND_DIR,
            env=fe_env,
        )
        return result.returncode
    finally:
        if frontend_proc and frontend_proc.poll() is None:
            try:
                os.killpg(os.getpgid(frontend_proc.pid), signal.SIGTERM)
                frontend_proc.wait(timeout=5)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                try:
                    os.killpg(os.getpgid(frontend_proc.pid), signal.SIGKILL)
                except ProcessLookupError:
                    pass
        if backend_proc and backend_proc.poll() is None:
            backend_proc.terminate()
            try:
                backend_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                backend_proc.kill()
        llm_server.shutdown()
        llm_server.server_close()
        if container_name:
            subprocess.run(
                ["docker", "rm", "-f", container_name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        shutil.rmtree(storage_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
