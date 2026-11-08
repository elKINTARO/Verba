import sqlalchemy as sa
from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None

KIND_CHECK = "ck_attachments_kind"
LENGTH_CHECK = "ck_attachments_audio_has_length"


def upgrade():
    op.add_column("attachments", sa.Column("duration_ms", sa.Integer(), nullable=True))
    op.drop_constraint(KIND_CHECK, "attachments", type_="check")
    op.create_check_constraint(KIND_CHECK, "attachments", "kind IN ('image', 'file', 'audio')")
    op.create_check_constraint(
        LENGTH_CHECK, "attachments", "kind <> 'audio' OR duration_ms IS NOT NULL"
    )


def downgrade():
    voice = op.get_bind().execute(
        sa.text("SELECT count(*) FROM attachments WHERE kind = 'audio'")
    ).scalar_one()
    if voice:
        raise RuntimeError(
            f"{voice} voice recordings exist; deleting them here would orphan their objects in "
            "storage. Remove them through the app (or erase the objects first), then downgrade."
        )
    op.drop_constraint(LENGTH_CHECK, "attachments", type_="check")
    op.drop_constraint(KIND_CHECK, "attachments", type_="check")
    op.create_check_constraint(KIND_CHECK, "attachments", "kind IN ('image', 'file')")
    op.drop_column("attachments", "duration_ms")
