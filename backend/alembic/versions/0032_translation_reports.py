import sqlalchemy as sa
from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None

REPORTER_INDEX = "ix_translation_reports_reporter_id"
QUEUE_INDEX = "ix_translation_reports_queue"


def upgrade():
    op.create_table(
        "translation_reports",
        sa.Column(
            "id",
            sa.dialects.postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "message_id",
            sa.dialects.postgresql.UUID(as_uuid=True),
            sa.ForeignKey("messages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "reporter_id",
            sa.dialects.postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_lang", sa.String(8), nullable=False),
        sa.Column("target_lang", sa.String(8), nullable=False),
        sa.Column("style", sa.String(16), nullable=False),
        sa.Column("original_text", sa.Text(), nullable=False),
        sa.Column("translated_text", sa.Text(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint(
            "message_id", "reporter_id", name="uq_translation_reports_one_per_person"
        ),
    )
    op.create_index(REPORTER_INDEX, "translation_reports", ["reporter_id"])
    op.create_index(QUEUE_INDEX, "translation_reports", ["reviewed_at", "created_at"])


def downgrade():
    op.drop_index(QUEUE_INDEX, table_name="translation_reports")
    op.drop_index(REPORTER_INDEX, table_name="translation_reports")
    op.drop_table("translation_reports")
