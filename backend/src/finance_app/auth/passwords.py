"""Shared bootstrap and online credential policy. Secrets are never trimmed."""

import re
import secrets
import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager
from threading import BoundedSemaphore

from pwdlib.exceptions import HashVerificationError
from pwdlib.hashers.argon2 import Argon2Hasher


def normalize_email(email: str) -> str:
    email = unicodedata.normalize("NFC", email.strip())
    local, _, domain = email.partition("@")
    if not domain or "@" in domain:
        raise ValueError("Endereço de e-mail inválido.")
    domain = domain.encode("idna").decode("ascii").lower()
    normalized = unicodedata.normalize("NFC", local.casefold()) + "@" + domain
    if (
        not 1 <= len(local.encode()) <= 64
        or max(len(normalized), len(email)) > 254
        or not re.fullmatch(r"[^@\s.]+(?:\.[^@\s.]+)*", local)
        or not all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
            for label in domain.split(".")
        )
        or any(unicodedata.category(c) == "Cc" for c in email)
    ):
        raise ValueError("Confira o nome e o endereço de e-mail.")
    return normalized


def validate_password(password: str) -> None:
    if not 15 <= len(password) <= 128:
        raise ValueError("A senha deve ter entre 15 e 128 caracteres.")


HASHER = Argon2Hasher(memory_cost=65536, time_cost=3, parallelism=1)
# Equal-cost verification for absent and inactive accounts. Never used as a login.
DUMMY_HASH = HASHER.hash(secrets.token_urlsafe(32))
slots = BoundedSemaphore(2)


class HashBusy(Exception):
    pass


@contextmanager
def hash_slot() -> Iterator[None]:
    if not slots.acquire(blocking=False):
        raise HashBusy
    try:
        yield
    finally:
        slots.release()


def verify(password: str, encoded: str) -> bool:
    try:
        return HASHER.verify(password, encoded)
    except (HashVerificationError, ValueError):
        HASHER.verify(password, DUMMY_HASH)
        return False
