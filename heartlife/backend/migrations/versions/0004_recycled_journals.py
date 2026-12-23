"""Restorable journal tombstones, separate from active entries."""
from alembic import op
import sqlalchemy as sa

revision = "0004_recycled_journals"
down_revision = "0003_ecg_measurement_permission"
branch_labels = None
depends_on = None


def upgrade():
    if not sa.inspect(op.get_bind()).has_table("recycled_journals"):
        op.create_table(
            "recycled_journals",
            sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("local_date", sa.Date(), primary_key=True),
            sa.Column("content", sa.Text(), nullable=False),
        )


def downgrade():
    op.drop_table("recycled_journals")
