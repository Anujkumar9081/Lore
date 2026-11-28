"""Track demo identities and graph synchronization generations."""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("graph_outbox", sa.Column("generation", sa.Integer(), nullable=False, server_default="1"))
    op.execute(
        "UPDATE users SET is_demo = true WHERE username IN ('demo.staff', 'demo.manager', 'demo.admin', 'demo.external', 'demo.agent', 'demo.external-agent')"
    )


def downgrade():
    op.drop_column("graph_outbox", "generation")
    op.drop_column("users", "is_demo")
