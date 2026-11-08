import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None

REASONS = "('spam', 'harassment', 'threat', 'hate', 'sexual', 'other')"
STATUSES = "('open', 'dismissed', 'removed', 'banned')"
REPORT_INDEXES = {
    "ix_content_reports_chat_id": ["chat_id"],
    "ix_content_reports_reporter_id": ["reporter_id"],
    "ix_content_reports_reported_user_id": ["reported_user_id"],
    "ix_content_reports_reviewed_by": ["reviewed_by"],
    "ix_content_reports_queue": ["status", "created_at"],
}


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def _user_fk(name: str, ondelete: str, nullable: bool) -> sa.Column:
    return sa.Column(
        name, UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete=ondelete), nullable=nullable
    )


def upgrade():
    op.add_column("users", sa.Column("banned_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "user_blocks",
        sa.Column(
            "id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
        ),
        _user_fk("blocker_id", "CASCADE", nullable=False),
        _user_fk("blocked_id", "SET NULL", nullable=True),
        sa.Column("blocked_phone_hash", sa.String(64), nullable=True),
        *_timestamps(),
        sa.UniqueConstraint("blocker_id", "blocked_id", name="uq_user_blocks_pair"),
        sa.CheckConstraint("blocker_id <> blocked_id", name="ck_user_blocks_not_self"),
    )
    op.create_index("ix_user_blocks_blocked_id", "user_blocks", ["blocked_id"])
    op.create_index("ix_user_blocks_blocked_phone_hash", "user_blocks", ["blocked_phone_hash"])

    op.create_table(
        "content_reports",
        sa.Column(
            "id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
        ),
        sa.Column(
            "message_id",
            UUID(as_uuid=True),
            sa.ForeignKey("messages.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "chat_id",
            UUID(as_uuid=True),
            sa.ForeignKey("chats.id", ondelete="SET NULL"),
            nullable=True,
        ),
        _user_fk("reporter_id", "CASCADE", nullable=False),
        _user_fk("reported_user_id", "SET NULL", nullable=True),
        sa.Column("reason", sa.String(16), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("snapshot", JSONB(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default=sa.text("'open'")),
        _user_fk("reviewed_by", "SET NULL", nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.UniqueConstraint("message_id", "reporter_id", name="uq_content_reports_one_per_person"),
        sa.CheckConstraint(f"reason IN {REASONS}", name="ck_content_reports_reason"),
        sa.CheckConstraint(f"status IN {STATUSES}", name="ck_content_reports_status"),
    )
    for name, columns in REPORT_INDEXES.items():
        op.create_index(name, "content_reports", columns)


def downgrade():
    for name in reversed(REPORT_INDEXES):
        op.drop_index(name, table_name="content_reports")
    op.drop_table("content_reports")
    op.drop_index("ix_user_blocks_blocked_phone_hash", table_name="user_blocks")
    op.drop_index("ix_user_blocks_blocked_id", table_name="user_blocks")
    op.drop_table("user_blocks")
    op.drop_column("users", "banned_at")
