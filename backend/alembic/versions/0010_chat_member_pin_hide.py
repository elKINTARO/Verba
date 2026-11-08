import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("chat_members", sa.Column("pinned_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("chat_members", sa.Column("hidden_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column("chat_members", "hidden_at")
    op.drop_column("chat_members", "pinned_at")
