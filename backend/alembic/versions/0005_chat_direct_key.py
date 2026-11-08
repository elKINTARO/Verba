import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

_BACKFILL = sa.text(
    """
    UPDATE chats SET direct_key = pair.key
    FROM (
        SELECT chat_id,
               string_agg(user_id::text, ':' ORDER BY user_id::text COLLATE "C") AS key
        FROM chat_members
        GROUP BY chat_id
    ) AS pair
    WHERE chats.id = pair.chat_id AND chats.type = 'direct'
    """
)


def upgrade():
    op.add_column("chats", sa.Column("direct_key", sa.String(length=73), nullable=True))
    op.execute(_BACKFILL)
    op.create_unique_constraint("uq_chats_direct_key", "chats", ["direct_key"])


def downgrade():
    op.drop_constraint("uq_chats_direct_key", "chats", type_="unique")
    op.drop_column("chats", "direct_key")
