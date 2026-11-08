import sqlalchemy as sa
from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None

FOREIGN_KEY = "document_translations_attachment_id_fkey"


def upgrade():
    op.drop_constraint(FOREIGN_KEY, "document_translations", type_="foreignkey")
    op.alter_column("document_translations", "attachment_id", nullable=True)
    op.create_foreign_key(
        FOREIGN_KEY,
        "document_translations",
        "attachments",
        ["attachment_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade():
    op.execute("DELETE FROM document_translations WHERE attachment_id IS NULL")
    op.drop_constraint(FOREIGN_KEY, "document_translations", type_="foreignkey")
    op.alter_column("document_translations", "attachment_id", nullable=False)
    op.create_foreign_key(
        FOREIGN_KEY,
        "document_translations",
        "attachments",
        ["attachment_id"],
        ["id"],
        ondelete="CASCADE",
    )
