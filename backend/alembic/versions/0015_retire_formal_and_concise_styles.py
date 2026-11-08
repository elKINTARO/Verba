from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

_RETIRED = ("formal", "concise")


def upgrade():
    op.execute(
        "UPDATE chat_members SET style_preference = 'auto' "
        f"WHERE style_preference IN {_RETIRED}"
    )


def downgrade():
    pass
