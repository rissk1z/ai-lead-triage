"""Opt-in PostgreSQL backend for the agent review workflow."""
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from lead_triage.agent import AgentStore


def postgres_url(raw):
    url = make_url(raw)
    if url.drivername != "postgresql+psycopg":
        raise ValueError("AGENT_DATABASE_URL must use postgresql+psycopg://")
    return url


class AgentConnection:
    """Bind the existing repository's qmark statements without interpolation."""

    def __init__(self, connection):
        self.connection = connection

    def execute(self, statement, params=()):
        chunks = statement.split("?")
        if len(chunks) != len(params) + 1:
            raise ValueError("Incorrect number of query bindings")
        translated = chunks[0] + "".join(
            f":p{i}{chunk}" for i, chunk in enumerate(chunks[1:])
        )
        result = self.connection.execute(
            text(translated), {f"p{i}": value for i, value in enumerate(params)}
        )
        return result.mappings() if result.returns_rows else result


class PostgresAgentStore(AgentStore):
    order_column = "sequence_id"

    def __init__(self, url):
        self.engine = create_engine(
            postgres_url(url), pool_pre_ping=True, isolation_level="READ COMMITTED"
        )

    @contextmanager
    def db(self, write=False, *, tenant=None):
        with self.engine.begin() as conn:
            if write:
                if not tenant:
                    raise ValueError("Agent writes require a tenant")
                # Serialize decisions and intake writes for the same tenant.
                # Lock releases on commit/rollback; other tenants proceed independently.
                conn.execute(
                    text("SELECT pg_advisory_xact_lock(hashtextextended(:tenant, 0))"),
                    {"tenant": tenant},
                )
            yield AgentConnection(conn)
