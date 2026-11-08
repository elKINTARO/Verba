import sqlalchemy as sa
from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None

CHECK = "ck_users_gender"


def upgrade():
    op.add_column("users", sa.Column("gender", sa.String(16), nullable=True))
    op.create_check_constraint(
        CHECK, "users", "gender IN ('male', 'female', 'unspecified')"
    )


def downgrade():
    op.drop_constraint(CHECK, "users", type_="check")
    op.drop_column("users", "gender")
