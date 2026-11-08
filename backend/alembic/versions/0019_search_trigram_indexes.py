from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute(
        "CREATE INDEX ix_messages_original_text_trgm "
        "ON messages USING gin (original_text gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX ix_message_translations_text_trgm "
        "ON message_translations USING gin (translated_text gin_trgm_ops)"
    )


def downgrade():
    op.execute("DROP INDEX IF EXISTS ix_message_translations_text_trgm")
    op.execute("DROP INDEX IF EXISTS ix_messages_original_text_trgm")
