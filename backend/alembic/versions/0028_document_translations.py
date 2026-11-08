import sqlalchemy as sa
from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None

CREATED_AT_INDEX = "ix_document_translations_created_at"


def upgrade():
    op.create_table(
        "document_translations",
        sa.Column(
            "id",
            sa.dialects.postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "attachment_id",
            sa.dialects.postgresql.UUID(as_uuid=True),
            sa.ForeignKey("attachments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("target_lang", sa.String(8), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("storage_key", sa.String(200), nullable=True),
        sa.Column("file_name", sa.String(255), nullable=True),
        sa.Column("content_type", sa.String(100), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        sa.Column("model", sa.String(64), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("output_tokens", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'done', 'failed')", name="ck_document_translations_status"
        ),
        sa.UniqueConstraint(
            "attachment_id", "target_lang", name="uq_document_translations_attachment_lang"
        ),
        sa.UniqueConstraint("storage_key", name="uq_document_translations_storage_key"),
    )
    op.create_index(CREATED_AT_INDEX, "document_translations", ["created_at"])


def downgrade():
    op.drop_index(CREATED_AT_INDEX, table_name="document_translations")
    op.drop_table("document_translations")
