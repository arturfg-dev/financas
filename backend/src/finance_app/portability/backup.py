import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from tempfile import mkstemp
from time import monotonic
from uuid import uuid4

from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.script.revision import RevisionError
from alembic.util import CommandError


def read_database(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=5)


def backup_directory(database: Path) -> Path:
    return database.parent / "backups"


@contextmanager
def private_file(directory: Path, prefix: str) -> Iterator[Path]:
    descriptor, filename = mkstemp(dir=directory, prefix=prefix)
    os.close(descriptor)
    path = Path(filename)
    try:
        yield path
    finally:
        path.unlink(missing_ok=True)


def copy_database(source: Path, target: Path) -> None:
    deadline = monotonic() + 30

    def check_time(_status: int, _remaining: int, _total: int) -> None:
        if monotonic() > deadline:
            raise TimeoutError(
                "O SQLite não conseguiu concluir a cópia no tempo esperado."
            )

    with (
        closing(read_database(source)) as original,
        closing(sqlite3.connect(target, timeout=5)) as copy,
    ):
        original.backup(copy, pages=256, progress=check_time, sleep=0.1)


def create_backup(database: Path) -> Path:
    directory = backup_directory(database)
    directory.mkdir(mode=0o700, exist_ok=True)
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    filename = f"financas-{timestamp}-{uuid4().hex[:12]}.sqlite3"
    target = directory / filename
    with private_file(directory, ".backup-") as temporary:
        copy_database(database, temporary)
        temporary.replace(target)
    return target


def require_initialized(database: Path) -> None:
    """Validate the exact supported revision before serving or publishing a copy."""
    validate_restore_source(database)
    if revision_of_copy(database) != "0007":
        raise ValueError("Use bootstrap-owner offline para preparar a revisão 0007.")


def validate_restore_source(database: Path) -> None:
    migrations = Config()
    repository = Path(__file__).resolve().parents[3] / "alembic"
    migrations.set_main_option("script_location", str(repository))
    scripts = ScriptDirectory.from_config(migrations)
    with closing(read_database(database)) as connection:
        connection.execute("PRAGMA trusted_schema=OFF")
        if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("A verificação de integridade do backup falhou.")
        if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("O backup contém referências inválidas.")
        try:
            versions = connection.execute(
                "SELECT version_num FROM alembic_version"
            ).fetchall()
            if versions == [("0007",)]:
                settings = connection.execute(
                    """SELECT 1 WHERE EXISTS (SELECT 1 FROM users WHERE role='admin' AND is_active=1)
                    AND NOT EXISTS (SELECT 1 FROM users u LEFT JOIN user_settings s
                                    ON s.user_id=u.id WHERE s.id IS NULL)"""
                ).fetchone()
            else:
                settings = connection.execute(
                    "SELECT id FROM user_settings WHERE id = 1"
                ).fetchone()
        except sqlite3.Error as error:
            raise ValueError(
                "O arquivo não é um backup da aplicação Finanças."
            ) from error
        if len(versions) != 1 or settings is None:
            raise ValueError("O arquivo não é um backup da aplicação Finanças.")
        version = versions[0][0]
        try:
            revision = scripts.get_revision(version)
        except (CommandError, RevisionError) as error:
            raise ValueError(
                "A versão do backup não é reconhecida por esta instalação."
            ) from error
        if revision is None or revision.revision != version:
            raise ValueError(
                "A versão do backup não é reconhecida por esta instalação."
            )


def revision_of_copy(path: Path) -> str:
    with closing(read_database(path)) as db:
        return str(db.execute("SELECT version_num FROM alembic_version").fetchone()[0])


def restore_database(source: Path, database: Path) -> Path | None:
    """Replace an offline database after staging and checking the restored copy."""
    if source.resolve() == database.resolve():
        raise ValueError("Escolha um backup diferente do banco de destino.")
    database.parent.mkdir(parents=True, exist_ok=True)
    with private_file(database.parent, ".restore-") as temporary:
        copy_database(source, temporary)
        validate_restore_source(temporary)
        if revision_of_copy(temporary) == "0007":
            with closing(sqlite3.connect(temporary)) as restored:
                restored.execute("PRAGMA trusted_schema=OFF")
                restored.execute("PRAGMA foreign_keys=ON")
                restored.execute("BEGIN IMMEDIATE")
                for table in (
                    "auth_sessions",
                    "auth_pre_sessions",
                    "user_invitations",
                    "password_reset_tokens",
                ):
                    restored.execute(f"DELETE FROM {table}")
                restored.commit()
            validate_restore_source(temporary)
        previous = None
        if database.exists():
            with closing(sqlite3.connect(database, timeout=5)) as original:
                # Recover any journal and ensure WAL data is in the main file before replacement.
                original.execute("SELECT name FROM sqlite_master LIMIT 1").fetchone()
                if original.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]:
                    raise ValueError(
                        "O banco está ocupado. Pare a aplicação antes de restaurar."
                    )
            previous = create_backup(database)
        sidecars = [
            database.with_name(database.name + suffix)
            for suffix in ("-wal", "-shm", "-journal")
        ]
        if any(path.exists() for path in sidecars):
            raise ValueError(
                "O banco tem arquivos auxiliares ativos. Feche todas as conexões SQLite antes de restaurar."
            )
        temporary.replace(database)
    return previous
