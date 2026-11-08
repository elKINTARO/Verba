import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "chat_events",
        sa.Column("target_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
    )
    op.alter_column("chat_events", "lang", existing_type=sa.String(8), nullable=True)


def downgrade():
    op.execute("DELETE FROM chat_events WHERE lang IS NULL")
    op.alter_column("chat_events", "lang", existing_type=sa.String(8), nullable=False)
    op.drop_column("chat_events", "target_id")
