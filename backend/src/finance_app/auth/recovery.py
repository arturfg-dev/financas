"""Server operator procedure for an initialized, stopped installation."""

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from finance_app.auth import revocation, service, sessions
from finance_app.auth.bootstrap import maintenance_lock
from finance_app.auth.models import User
from finance_app.auth.passwords import HASHER, normalize_email, validate_password
from finance_app.database import create_database_engine
from finance_app.portability.backup import create_backup, require_initialized


def recover_admin(database: Path, email: str, password: str) -> Path:
    if database.is_symlink() or not database.is_file():
        raise ValueError("Base indisponível.")
    normalized = normalize_email(email)
    validate_password(password)
    encoded = HASHER.hash(password)
    with maintenance_lock(database.parent):
        require_initialized(database)
        engine = create_database_engine(database)
        try:
            with Session(engine) as db:
                now = service.begin(db)
                account = db.scalar(
                    select(User).where(
                        User.normalized_email == normalized,
                        User.is_active.is_(True),
                        User.role == "admin",
                    )
                )
                if account is None:
                    sessions.audit(db, "admin_recovery_offline", now, success=False)
                    db.commit()
                    raise ValueError("Administrador indisponível.")
                backup = create_backup(database)
                require_initialized(backup)
                revocation.replace_password(db, account, encoded, now)
                revocation.invalidate_issued(db, account.id, now)
                sessions.audit(db, "admin_recovery_offline", now, target=account.id)
                db.commit()
                return backup
        finally:
            engine.dispose()
