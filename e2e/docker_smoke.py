"""Exercise the production image with disposable Compose projects and synthetic data."""

import json
import os
import secrets
import socket
import subprocess
from http.cookiejar import CookieJar
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import (
    HTTPCookieProcessor,
    ProxyHandler,
    Request,
    build_opener,
    urlopen,
)
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]


def local_port() -> int:
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        return int(server.getsockname()[1])


class Compose:
    def __init__(self, project: str, overlay: Path | None = None) -> None:
        self.http = build_opener(ProxyHandler({}), HTTPCookieProcessor(CookieJar()))
        self.port = local_port()
        self.url = f"http://127.0.0.1:{self.port}"
        self.env = {
            **os.environ,
            "FINANCE_PORT": str(self.port),
            "FINANCE_ENV": "local",
            "FINANCE_ORIGIN": "",
        }
        self.command = ["docker", "compose", "-p", project, "-f", "docker-compose.yml"]
        if overlay:
            self.command.extend(["-f", str(overlay)])

    def run(
        self, *args: str, input_data: bytes | None = None, capture: bool = False
    ) -> str:
        result = subprocess.run(
            [*self.command, *args],
            cwd=ROOT,
            env=self.env,
            input=input_data,
            check=True,
            stdout=subprocess.PIPE if capture else None,
        )
        return result.stdout.decode().strip() if capture else ""

    def api(self, path: str, payload: dict | None = None) -> dict | list:
        headers = {"Origin": self.url, "Content-Type": "application/json"}
        if payload is not None:
            headers["X-CSRF-Token"] = self.api("/auth/csrf")["csrf_token"]
        req = Request(
            self.url + "/api/v1" + path,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers=headers,
        )
        with self.http.open(req, timeout=10) as response:
            return json.load(response)

    def login(self, password: str) -> None:
        assert (
            self.api(
                "/auth/login", {"email": "synthetic@example.org", "password": password}
            )["role"]
            == "admin"
        )

    def assert_ready(self) -> None:
        assert self.run("port", "app", "8000", capture=True) == f"127.0.0.1:{self.port}"
        assert self.run("exec", "-T", "app", "id", "-u", capture=True) == "10001"
        assert self.api("/ready") == {"status": "ok"}
        with urlopen(self.url, timeout=5) as response:
            assert b'id="root"' in response.read()
        for asset in ("/favicon.png", "/financas-icon.png"):
            with urlopen(self.url + asset, timeout=5) as response:
                assert response.headers.get_content_type() == "image/png"
                assert response.read(8) == b"\x89PNG\r\n\x1a\n"


def main() -> None:
    project = f"financas-fase6-{uuid4().hex[:10]}"
    app = Compose(project)
    with TemporaryDirectory(prefix="financas-compose-") as directory:
        overlay = Path(directory) / "restore.yml"
        overlay.write_text(
            f"services:\n  app:\n    image: {project}-app\n    pull_policy: never\n"
        )
        restored = Compose(f"{project}-restaurado", overlay)
        try:
            app.run("build", "app")
            subprocess.run(
                [
                    "docker",
                    "run",
                    "--rm",
                    "--entrypoint",
                    "sh",
                    f"{project}-app",
                    "-ec",
                    (
                        'test "$(id -u)" = 10001; test ! -e /app/data/finance.db; '
                        'test -z "$(find /app -type f \\( -name ".env*" -o -name "*.db" -o -name "*.sqlite*" -o -name "*.key" \\) -print -quit)"'
                    ),
                ],
                check=True,
            )
            password = secrets.token_urlsafe(32)
            app.run(
                "run",
                "--rm",
                "--no-deps",
                "-T",
                "app",
                "python",
                "-c",
                "import sys; from finance_app.auth.bootstrap import bootstrap_owner; from finance_app.database import database_path; bootstrap_owner(database_path(),None,'synthetic@example.org','Sintético',sys.stdin.read())",
                input_data=password.encode(),
            )
            app.run("up", "-d", "--wait", "--wait-timeout", "60", "app")
            app.assert_ready()
            app.login(password)
            account = app.api(
                "/accounts",
                {
                    "name": "Conta sintética",
                    "kind": "cash",
                    "opening_balance_minor": 12345,
                    "opening_balance_date": "2020-01-01",
                },
            )
            app.api(
                "/transactions",
                {
                    "description": "Operação sintética",
                    "amount_minor": 2345,
                    "transaction_date": "2025-01-01",
                    "settlement_date": "2025-01-01",
                    "kind": "expense",
                    "account_id": account["id"],
                    "payment_method": "pix",
                    "status": "settled",
                },
            )
            initial = app.api("/transactions")
            filename = app.run(
                "exec",
                "-T",
                "app",
                "python",
                "-m",
                "finance_app.portability",
                "backup",
                capture=True,
            )
            backup = subprocess.run(
                [*app.command, "exec", "-T", "app", "cat", filename],
                cwd=ROOT,
                env=app.env,
                check=True,
                stdout=subprocess.PIPE,
            ).stdout
            assert backup.startswith(b"SQLite format 3\0")

            app.run("restart", "app")
            app.run("up", "-d", "--wait", "--wait-timeout", "60", "app")
            assert app.api("/transactions") == initial
            app.run("build", "app")
            app.run(
                "up", "-d", "--force-recreate", "--wait", "--wait-timeout", "60", "app"
            )
            app.assert_ready()
            assert app.api("/transactions") == initial

            restored.run(
                "run",
                "--rm",
                "-T",
                "--no-deps",
                "app",
                "python",
                "-m",
                "finance_app.portability",
                "restore",
                "--offline",
                "-",
                input_data=backup,
            )
            restored.run("up", "-d", "--wait", "--wait-timeout", "60", "app")
            restored.assert_ready()
            restored.login(password)
            assert restored.api("/transactions") == initial
            assert restored.api("/accounts")[0]["balance_minor"] == "10000"
            print(
                "Docker validado: imagem limpa, usuário não-root, porta local, persistência e restauração em volume novo."
            )
        finally:
            for compose in (restored, app):
                subprocess.run(
                    [*compose.command, "down", "-v"],
                    cwd=ROOT,
                    env=compose.env,
                    check=False,
                )


if __name__ == "__main__":
    main()
