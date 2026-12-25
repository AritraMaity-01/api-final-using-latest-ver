"""inspector model

Revision ID: c2664060b831
Revises: 
Create Date: 2026-12-24 18:28:11.750974

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c2664060b831'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table("inspector_details",
                    sa.Column('id',sa.Integer(),nullable=False,primary_key=True),
                    sa.Column('name',sa.String(),nullable=False))
    pass


def downgrade() -> None:
    op.drop_table("inspector_details")
    """Downgrade schema."""
    pass
