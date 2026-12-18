"""Run Alembic without placing secrets in config or logs."""
import os

from alembic import context
from sqlalchemy import create_engine, pool

from lead_triage.postgres import postgres_url

raw = os.environ.get("AGENT_DATABASE_URL")
if not raw:
    raise RuntimeError("Set AGENT_DATABASE_URL before running Alembic")
url = postgres_url(raw)

if context.is_offline_mode():
    context.configure(dialect_name="postgresql", literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()
