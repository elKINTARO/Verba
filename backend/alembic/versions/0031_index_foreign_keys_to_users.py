from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None

INDEXES = [
    ("ix_allowed_phones_added_by", "allowed_phones", "added_by"),
    ("ix_attachments_owner_id", "attachments", "owner_id"),
    ("ix_chat_events_actor_id", "chat_events", "actor_id"),
    ("ix_chat_events_target_id", "chat_events", "target_id"),
    ("ix_message_reactions_user_id", "message_reactions", "user_id"),
]


def upgrade():
    with op.get_context().autocommit_block():
        for name, table, column in INDEXES:
            op.drop_index(name, table, postgresql_concurrently=True, if_exists=True)
            op.create_index(name, table, [column], postgresql_concurrently=True)


def downgrade():
    with op.get_context().autocommit_block():
        for name, table, _ in INDEXES:
            op.drop_index(name, table, postgresql_concurrently=True, if_exists=True)
