import argparse
import shutil
import sqlite3
import sys
from pathlib import Path

from finance_app.database import database_path
from finance_app.portability.backup import (
    create_backup,
    private_file,
    require_initialized,
    restore_database,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Operações locais de backup do Finanças."
    )
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("backup", help="Criar cópia privada no servidor.")
    restore = subcommands.add_parser(
        "restore", help="Restaurar com a aplicação parada."
    )
    restore.add_argument(
        "source", help="Backup SQLite ou - para ler da entrada padrão."
    )
    restore.add_argument(
        "--offline",
        action="store_true",
        required=True,
        help="Confirma que a aplicação e outros clientes SQLite estão parados.",
    )
    arguments = parser.parse_args()
    database = database_path()
    try:
        if arguments.command == "backup":
            require_initialized(database)
            print(create_backup(database))
            return
        if arguments.source == "-":
            database.parent.mkdir(parents=True, exist_ok=True)
            with private_file(database.parent, ".upload-") as source:
                with source.open("wb") as destination:
                    shutil.copyfileobj(sys.stdin.buffer, destination)
                previous = restore_database(source, database)
        else:
            previous = restore_database(Path(arguments.source), database)
    except ValueError as error:
        parser.exit(1, f"Operação cancelada. {error}\n")
    except (OSError, sqlite3.Error):
        parser.exit(
            1,
            "Operação cancelada. Confira o arquivo, as permissões e se a aplicação está parada.\n",
        )
    if previous is not None:
        print(f"Cópia do banco anterior: {previous}")
    print(
        f"Banco restaurado em {database}. Execute as migrações ao iniciar a aplicação."
    )


if __name__ == "__main__":
    main()
