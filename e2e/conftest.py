import os
import secrets
import shutil
import socket
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from webdriver import Browser, request, wait_for

from finance_app.auth.bootstrap import bootstrap_owner

ROOT = Path(__file__).resolve().parents[1]


def local_port() -> int:
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        return int(server.getsockname()[1])


@contextmanager
def process(args: list[str], **kwargs: object) -> Iterator[None]:
    with subprocess.Popen(args, **kwargs) as proc:
        try:
            yield
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)


@pytest.fixture
def downloads(tmp_path: Path) -> Path:
    directory = tmp_path / "downloads"
    directory.mkdir()
    return directory


@pytest.fixture
def login_credentials() -> tuple[str, str]:
    return "browser@example.org", secrets.token_urlsafe(28)


@pytest.fixture
def browser(
    tmp_path: Path, downloads: Path, login_credentials: tuple[str, str]
) -> Iterator[Browser]:
    if not (ROOT / "frontend/dist/index.html").is_file():
        pytest.fail("Execute npm run build em frontend/ antes do E2E.")
    gecko = os.environ.get("FINANCE_E2E_GECKODRIVER") or shutil.which("geckodriver")
    firefox = os.environ.get("FINANCE_E2E_FIREFOX") or shutil.which("firefox")
    if not gecko or not firefox:
        pytest.fail(
            "Instale Firefox e geckodriver ou informe FINANCE_E2E_FIREFOX e FINANCE_E2E_GECKODRIVER."
        )
    app_port, driver_port = local_port(), local_port()
    while driver_port == app_port:
        driver_port = local_port()
    app = f"http://127.0.0.1:{app_port}"
    driver = f"http://127.0.0.1:{driver_port}"
    env = {**os.environ, "FINANCE_DB_PATH": str(tmp_path / "synthetic.db")}
    backend = ROOT / "backend"

    bootstrap_owner(
        tmp_path / "synthetic.db",
        None,
        login_credentials[0],
        "Titular sintético",
        login_credentials[1],
    )
    with (
        process(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "finance_app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(app_port),
                "--no-proxy-headers",
                "--no-access-log",
            ],
            cwd=backend,
            env=env,
        ),
        process(
            [gecko, "--port", str(driver_port), "--profile-root", str(tmp_path)],
            stdout=subprocess.DEVNULL,
        ),
    ):
        wait_for(lambda: request(app + "/api/v1/ready"), "API pronta")
        wait_for(
            lambda: request(driver + "/status")["value"]["ready"],
            "Firefox WebDriver pronto",
        )
        driver_session = Browser(
            driver,
            app,
            {
                "browserName": "firefox",
                "moz:firefoxOptions": {
                    "binary": firefox,
                    "args": ["-headless"],
                    "prefs": {
                        "browser.download.folderList": 2,
                        "browser.download.dir": str(downloads),
                        "browser.download.useDownloadDir": True,
                        "browser.helperApps.neverAsk.saveToDisk": "text/csv,application/vnd.sqlite3",
                        "browser.download.always_ask_before_handling_new_types": False,
                    },
                },
            },
        )
        try:
            driver_session.command("/window/rect", {"width": 1100, "height": 860})
            yield driver_session
        finally:
            driver_session.close()
