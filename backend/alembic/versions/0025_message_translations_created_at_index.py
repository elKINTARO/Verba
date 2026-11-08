from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

INDEX_NAME = "ix_message_translations_created_at"


def upgrade():
    op.create_index(INDEX_NAME, "message_translations", ["created_at"])


def downgrade():
    op.drop_index(INDEX_NAME, table_name="message_translations")
