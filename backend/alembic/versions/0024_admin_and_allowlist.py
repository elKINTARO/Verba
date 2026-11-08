import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

SEED_SQL = (
    "INSERT INTO allowed_phones (phone) "
    "SELECT phone FROM users WHERE phone IS NOT NULL "
    "ON CONFLICT (phone) DO NOTHING"
)


def upgrade():
    op.add_column(
        "users",
        sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_table(
        "allowed_phones",
        sa.Column("phone", sa.String(20), primary_key=True),
        sa.Column("note", sa.String(120), nullable=True),
        sa.Column(
            "added_by",
            sa.dialects.postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.execute(SEED_SQL)


def downgrade():
    op.drop_table("allowed_phones")
    op.drop_column("users", "is_admin")
