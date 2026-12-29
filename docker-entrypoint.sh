#!/bin/sh
set -eu
umask 077

if [ "${1:-}" != "serve" ]; then
    exec "$@"
fi

# Only the offline operator can associate a legacy ledger with its owner.
python - <<'PYTHON'
import sqlite3
from finance_app.database import database_path
from finance_app.portability.backup import require_initialized
try:
    require_initialized(database_path())
except (ValueError, OSError, sqlite3.Error):
    raise SystemExit(
        "O serviço exige uma cópia 0007 inicializada e íntegra. "
        "Confira o volume e o guia docs/MIGRATION_MULTIUSER.md. "
        "O servidor não migra o banco automaticamente."
    ) from None
PYTHON
set -- uvicorn finance_app.main:app --host 0.0.0.0 --port 8000 --workers 1 --no-proxy-headers --no-access-log
if [ "${FINANCE_ENV:-local}" = production ] || [ -n "${FINANCE_ORIGIN:-}" ]; then
    if [ ! -r /run/tls/fullchain.pem ] || [ ! -r /run/tls/privkey.pem ]; then
        echo "HTTPS exige certificado e chave legíveis em /run/tls." >&2
        exit 1
    fi
    set -- "$@" --ssl-certfile /run/tls/fullchain.pem --ssl-keyfile /run/tls/privkey.pem
fi
exec "$@"
