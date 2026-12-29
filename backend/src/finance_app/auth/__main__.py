import argparse
import getpass
import sqlite3
import sys
import warnings
from pathlib import Path

from alembic.util import CommandError
from sqlalchemy.exc import SQLAlchemyError

from finance_app.auth.bootstrap import bootstrap_owner
from finance_app.auth.recovery import recover_admin


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Preparar uma instalação isolada do Finanças."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    bootstrap = commands.add_parser("bootstrap-owner")
    recovery = commands.add_parser("recover-admin")
    for cmd in (bootstrap, recovery):
        cmd.add_argument("--offline", action="store_true", required=True)
    recovery.add_argument("--database", type=Path, required=True)
    origin = bootstrap.add_mutually_exclusive_group(required=True)
    origin.add_argument("--new", action="store_true")
    origin.add_argument("--source", type=Path)
    bootstrap.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if not sys.stdin.isatty():
        parser.exit(1, "Use um terminal interativo protegido.\n")
    try:
        email = input("E-mail do titular: ")
        name = input("Nome do titular: ") if args.command == "bootstrap-owner" else ""
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("Senha (15 a 128 caracteres): ")
            if password != getpass.getpass("Repita a senha: "):
                parser.exit(1, "As senhas não coincidem.\n")
        if args.command == "recover-admin":
            saved = recover_admin(args.database, email, password)
            print(
                f"Senha administrativa redefinida. Cópia privada preservada em {saved}."
            )
            return
        backup = bootstrap_owner(args.output, args.source, email, name, password)
    except (KeyboardInterrupt, EOFError, getpass.GetPassWarning):
        parser.exit(1, "Operação cancelada. Use um terminal sem eco.\n")
    except (
        OSError,
        sqlite3.Error,
        SQLAlchemyError,
        CommandError,
        RuntimeError,
        ValueError,
        KeyError,
        TimeoutError,
    ):
        # SQL errors and validation exceptions can contain user input.
        parser.exit(
            1,
            "Operação interrompida. Verifique a revisão, o backup, a integridade dos recibos, os dados de cadastro e as permissões.\n",
        )
    if backup:
        print(f"Backup preservado: {backup}")
    print(
        f"Cópia offline validada em {args.output}. Acesso financeiro exige autenticação."
    )


if __name__ == "__main__":
    main()
