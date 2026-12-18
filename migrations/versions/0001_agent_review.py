"""Create PostgreSQL tables for the agent review workflow."""
import sqlalchemy as sa
from alembic import op

revision = "0001_agent_review"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "agent_leads",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("sequence_id", sa.BigInteger(), sa.Identity(), unique=True, nullable=False),
        sa.Column("tenant", sa.Text(), nullable=False),
        sa.Column("contact_key", sa.Text(), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.UniqueConstraint("tenant", "contact_key"),
    )
    op.create_table(
        "agent_proposals",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("sequence_id", sa.BigInteger(), sa.Identity(), unique=True, nullable=False),
        *[sa.Column(column, sa.Text(), nullable=False) for column in (
            "tenant", "source", "delivery_id", "fingerprint", "payload", "action", "status", "reason",
        )],
        *[sa.Column(column, sa.Text()) for column in ("lead_id", "draft", "result_lead_id")],
        sa.Column("expected_version", sa.Integer()),
        sa.UniqueConstraint("tenant", "source", "delivery_id"),
    )
    op.create_index("idx_agent_leads_tenant_seq", "agent_leads", ["tenant", "sequence_id"])
    op.create_index("idx_agent_proposals_tenant_seq", "agent_proposals", ["tenant", "sequence_id"])
    op.create_index(
        "idx_agent_lead_history", "agent_proposals", ["tenant", "result_lead_id", "sequence_id"]
    )


def downgrade():
    op.drop_table("agent_proposals")
    op.drop_table("agent_leads")
