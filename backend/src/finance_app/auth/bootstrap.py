"""Prepare a separate, validated database. Never replace an installed database."""

import os
import sqlite3
import time
import unicodedata
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from alembic.config import Config

from alembic import command
from finance_app.auth.passwords import HASHER, normalize_email, validate_password
from finance_app.portability.backup import (
    copy_database,
    create_backup,
    private_file,
    read_database,
    require_initialized,
    revision_of_copy,
    validate_restore_source,
)


def registration_fields(email: str, display_name: str) -> dict[str, str]:
    email = unicodedata.normalize("NFC", email.strip())
    display_name = display_name.strip()
    normalized = normalize_email(email)
    if not 1 <= len(display_name) <= 100 or any(
        unicodedata.category(c) == "Cc" for c in display_name
    ):
        raise ValueError("Confira o nome de exibição.")
    return {
        "email": email,
        "normalized_email": normalized,
        "display_name": display_name,
    }


def owner_credentials(
    email: str, display_name: str, password: str
) -> dict[str, str | int]:
    fields = registration_fields(email, display_name)
    validate_password(password)
    return {
        **fields,
        "password_hash": HASHER.hash(password),
        "now": int(time.time()),
    }


@contextmanager
def maintenance_lock(directory: Path) -> Iterator[None]:
    lock = directory / ".bootstrap-owner.lock"
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise ValueError(
            "Inicialização concorrente ou manutenção interrompida."
        ) from None
    try:
        yield
    finally:
        os.close(descriptor)
        lock.unlink()


def migrate(path: Path, owner: dict[str, str | int]) -> None:
    cfg = Config()
    cfg.set_main_option(
        "script_location", str(Path(__file__).resolve().parents[3] / "alembic")
    )
    cfg.attributes["staging_path"] = path
    cfg.attributes["initial_owner"] = owner
    command.upgrade(cfg, "head")


def bootstrap_owner(
    destination: Path, source: Path | None, email: str, display_name: str, password: str
) -> Path | None:
    """Exclusive publication by hard link in the destination directory, never overwrite."""
    destination = destination.absolute()
    if source is not None and (
        not source.is_file() or source.resolve() == destination.resolve()
    ):
        raise ValueError("Escolha uma origem existente e um destino novo.")
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (
        maintenance_lock(destination.parent),
        private_file(destination.parent, ".bootstrap-") as stage,
    ):
        if (
            destination.is_symlink()
            or destination.exists()
            or any(
                Path(str(destination) + suffix).exists()
                for suffix in ("-wal", "-journal", "-shm")
            )
        ):
            raise ValueError("O destino já existe ou tem arquivos auxiliares.")
        owner = owner_credentials(email, display_name, password)
        backup = None
        if source is not None:
            validate_restore_source(source)
            if revision_of_copy(source) not in {"0002", "0003", "0004", "0005", "0006"}:
                raise ValueError("A origem deve ser uma instalação anterior à 0007.")
            backup = create_backup(source)
            validate_restore_source(backup)
            copy_database(backup, stage)
        # A source using WAL must still produce a self-contained, publishable file.
        with closing(sqlite3.connect(stage)) as offline:
            if offline.execute("PRAGMA journal_mode=DELETE").fetchone() != ("delete",):
                raise ValueError("Não foi possível preparar a cópia offline.")
        # Alembic attributes stay in-process, never in argv, environment or logs.
        migrate(stage, owner)
        require_initialized(stage)
        with closing(read_database(stage)) as db:
            if db.execute(
                "SELECT count(*) FROM users WHERE role='admin' AND is_active=1"
            ).fetchone() != (1,):
                raise ValueError("Proprietário inicial inválido.")
        if any(
            Path(str(stage) + suffix).exists()
            for suffix in ("-journal", "-wal", "-shm")
        ):
            raise ValueError("Arquivos SQLite auxiliares ativos no preparo.")
        os.link(stage, destination)
        return backup
