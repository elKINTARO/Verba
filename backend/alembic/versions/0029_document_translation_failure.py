import sqlalchemy as sa
from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("document_translations", sa.Column("failure", sa.String(32), nullable=True))


def downgrade():
    op.drop_column("document_translations", "failure")
