"""final inspector model

Revision ID: e3c05799e7bc
Revises: c2664060b831
Create Date: 2026-12-24 19:02:02.921860

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e3c05799e7bc'
down_revision: Union[str, Sequence[str], None] = 'c2664060b831'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Add missing columns
    op.add_column(
        "inspector_details",
        sa.Column("email", sa.String(), nullable=False),
    )
    op.add_column(
        "inspector_details",
        sa.Column("password", sa.String(), nullable=False),
    )
    op.add_column(
        "inspector_details",
        sa.Column(
            "logged_in_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )

    # Add unique constraint on `name`
    op.create_unique_constraint(
        "uq_inspector_details_name",
        "inspector_details",
        ["name"],
    )

    # Add unique index on `email` (matches unique=True, index=True)
    op.create_index(
        "ix_inspector_details_email",
        "inspector_details",
        ["email"],
        unique=True,
    )
    pass


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_inspector_details_email", table_name="inspector_details")
    op.drop_constraint(
        "uq_inspector_details_name",
        "inspector_details",
        type_="unique",
    )
    op.drop_column("inspector_details", "logged_in_at")
    op.drop_column("inspector_details", "password")
    op.drop_column("inspector_details", "email")
    pass
