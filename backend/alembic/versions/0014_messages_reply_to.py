import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

_TABLE = "messages"
_COLUMN = "reply_to_id"
_FK = "messages_reply_to_id_fkey"
_INDEX = "ix_messages_reply_to_id"


def upgrade():
    op.add_column(_TABLE, sa.Column(_COLUMN, UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        _FK, _TABLE, _TABLE, [_COLUMN], ["id"], ondelete="SET NULL"
    )
    op.create_index(_INDEX, _TABLE, [_COLUMN])


def downgrade():
    op.drop_index(_INDEX, table_name=_TABLE)
    op.drop_constraint(_FK, _TABLE, type_="foreignkey")
    op.drop_column(_TABLE, _COLUMN)
