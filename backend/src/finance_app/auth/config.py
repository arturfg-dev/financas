"""The only plaintext transport supported is local loopback development."""

import os
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from fastapi import Request


@dataclass(frozen=True)
class Policy:
    origin: str | None
    idle: int
    absolute: int

    def accepts(self, request: Request) -> bool:
        hosts = request.headers.getlist("host")
        if len(hosts) != 1:
            return False
        host = hosts[0]
        if not host.isascii() or len(host) > 260 or any(ch in host for ch in "/@#?[]"):
            return False
        if ":" in host:
            port = host.partition(":")[2]
            if not port.isdigit() or len(port) > 5 or int(port) > 65535:
                return False
        if self.origin:
            return request.url.scheme == "https" and "https://" + host == self.origin
        return request.url.scheme in ("http", "https") and bool(
            re.fullmatch(r"(localhost|127\.0\.0\.1)(?::[1-9][0-9]{0,4})?", host)
        )


def load_policy() -> Policy:
    environment = os.getenv("FINANCE_ENV", "local")
    origin = os.getenv("FINANCE_ORIGIN", "")
    if environment not in {"production", "local"}:
        raise RuntimeError("Ambiente inválido.")
    if environment == "production" or origin:
        url = urlsplit(origin)
        if (
            not url.hostname
            or url.scheme != "https"
            or url.username is not None
            or not re.fullmatch(r"[a-z0-9.-]+(?::[1-9][0-9]{0,4})?", url.netloc)
            or origin != "https://" + url.netloc
            or url.port == 443
        ):
            raise RuntimeError(
                "Configure uma origem HTTPS canônica, sem caminho ou barra final."
            )
    idle = int(os.getenv("FINANCE_SESSION_IDLE_SECONDS", "86400"))
    absolute = int(os.getenv("FINANCE_SESSION_ABSOLUTE_SECONDS", "604800"))
    if not 60 <= idle <= absolute <= 30 * 86400:
        raise RuntimeError("Validades de sessão incompatíveis.")
    return Policy(origin or None, idle, absolute)
