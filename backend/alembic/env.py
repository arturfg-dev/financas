from contextlib import closing

from alembic import context
from finance_app.database import create_database_engine, database_path
from finance_app.portability.backup import read_database

path = context.config.attributes.get("staging_path", database_path())
if (
    context.get_revision_argument() in {"head", "heads", "0007"}
    and "initial_owner" not in context.config.attributes
):
    if not path.is_file():
        raise RuntimeError(
            "Use bootstrap-owner --offline para inicializar a instalação."
        )
    with closing(read_database(path)) as source:
        if source.execute("SELECT version_num FROM alembic_version").fetchall() != [
            ("0007",)
        ]:
            raise RuntimeError("Use bootstrap-owner --offline para migrar uma cópia.")
context.config.attributes["existing_database"] = (
    path.is_file() and path.stat().st_size > 0
)
path.parent.mkdir(parents=True, exist_ok=True)
engine = create_database_engine(path)

try:
    with engine.connect() as connection:
        context.configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()
finally:
    engine.dispose()
