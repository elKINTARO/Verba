"""users.avatar_preset: which of the app's drawings someone chose

Revision ID: 0039
"""
import sqlalchemy as sa
from alembic import op

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("avatar_preset", sa.SmallInteger(), nullable=True))
    op.create_check_constraint(
        "ck_users_avatar_preset", "users", "avatar_preset BETWEEN 1 AND 14"
    )


def downgrade():
    op.drop_constraint("ck_users_avatar_preset", "users", type_="check")
    op.drop_column("users", "avatar_preset")
