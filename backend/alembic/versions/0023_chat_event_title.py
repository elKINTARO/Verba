import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("chat_events", sa.Column("title", sa.String(200), nullable=True))


def downgrade():
    op.execute("DELETE FROM chat_events WHERE kind = 'group_renamed'")
    op.drop_column("chat_events", "title")
