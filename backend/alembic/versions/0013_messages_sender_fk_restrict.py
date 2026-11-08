from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

_TABLE = "messages"
_FK = "messages_sender_id_fkey"


def upgrade():
    op.drop_constraint(_FK, _TABLE, type_="foreignkey")
    op.create_foreign_key(_FK, _TABLE, "users", ["sender_id"], ["id"], ondelete="RESTRICT")


def downgrade():
    op.drop_constraint(_FK, _TABLE, type_="foreignkey")
    op.create_foreign_key(_FK, _TABLE, "users", ["sender_id"], ["id"])
