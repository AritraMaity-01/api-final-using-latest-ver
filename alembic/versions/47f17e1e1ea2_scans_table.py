"""scans table

Revision ID: 47f17e1e1ea2
Revises: e3c05799e7bc
Create Date: 2026-12-25 08:22:00.099607

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '47f17e1e1ea2'
down_revision: Union[str, Sequence[str], None] = 'e3c05799e7bc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table("product_scan",
                    sa.Column("id",sa.Integer(),nullable=False,primary_key=True),
                    sa.Column("inspector_id",sa.Integer(),nullable=False),
                    sa.Column("total_like",sa.Integer(),nullable=False,server_default="0"),
                    sa.Column("product_name",sa.String(),nullable=False),
                    sa.Column("result",sa.String(),nullable=False),
                    sa.Column("comment",sa.String(),nullable=False),
                    sa.Column("scaned_at",sa.DateTime(timezone=True),server_default=sa.text("now()"),nullable=False)
                    )

    op.create_foreign_key("scan_ins_fk",source_table="product_scan",referent_table="inspector_details",local_cols=["inspector_id"],remote_cols=["id"],ondelete="CASCADE")
    pass


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("product_scan")
    pass

# __tablename__ = "product_scan"

#     id: Mapped[int] = mapped_column(primary_key=True)
#     inspector_id: Mapped[int] = mapped_column(
#         ForeignKey("inspector_details.id", ondelete="CASCADE"),
#         nullable=False,
#     )
#     total_like: Mapped[int]=mapped_column(nullable=True,default=0)
#     product_name: Mapped[str] = mapped_column(String, nullable=False)
#     result: Mapped[str] = mapped_column(String, nullable=False)
#     comment: Mapped[str] = mapped_column(String, nullable=False)
#     scaned_at: Mapped[datetime] = mapped_column(
#         DateTime(timezone=True),
#         nullable=False,
#         server_default=func.now(),
#     )

#     scaned_by: Mapped["Inspector"] = relationship(back_populates="scans")