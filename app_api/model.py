from datetime import datetime
from email.mime import base

from sqlalchemy import DateTime, ForeignKey, String, func, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

# CHANGED:
#   1. Removed 6 unused/accidental imports (`email.policy.default`, `enum.unique`, `multiprocessing.managers.BaseManager`,
#      `time.timezone`, `annotated_types.Timezone`, `pydantic.BaseModel/EmailStr`).
#   2. Upgraded from SQLAlchemy 1.x `Column(...)` to SQLAlchemy 2.0+ typed `Mapped[...]` + `mapped_column(...)`.
#   3. Renamed classes from lowercase `inspectors` / `scans` to PEP 8 `Inspector` / `Scan` while keeping the exact
#      database `__tablename__` (`"inspector_details"`, `"product_scan"`) and column names so existing tables work seamlessly.
# WHY: `Mapped` + `mapped_column` gives real Python type hints for ORM attributes (your IDE knows `inspector.id` is `int`,
#      not `Column[int]`), and cleans up dead imports that slowed startup and confused readers.
# BEHIND THE HOOD: At class definition time, SQLAlchemy 2.x inspects `Mapped[T]` annotations via `typing.get_type_hints()`
#                  to automatically infer SQL types (`int` -> `INTEGER`, `str` -> `VARCHAR`, `datetime` -> `TIMESTAMP`)
#                  and nullability (`T` -> `NOT NULL`, `T | None` -> `NULL`), while `relationship()` sets up descriptor
#                  attributes that load related rows via foreign keys when accessed (or eagerly via `joinedload`).


class Inspector(Base):
    __tablename__ = "inspector_details"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    # CHANGED: Added `unique=True` and `index=True` on `email`.
    # WHY: `POST /login` queries by `email` with `.first()`. Without a UNIQUE constraint, multiple inspectors could
    #      register with the same email, making login ambiguous and insecure.
    # BEHIND THE HOOD: PostgreSQL creates a unique B-tree index on `inspector_details.email`, enforcing uniqueness
    #                  atomically (preventing concurrent duplicate signups) and making email lookups O(log N).
    email: Mapped[str] = mapped_column(String, nullable=False, unique=True, index=True)
    password: Mapped[str] = mapped_column(String, nullable=False)
    # CHANGED: Replaced `TIMESTAMP(timezone=True)` + `text('now()')` with portable `DateTime(timezone=True)` + `func.now()`.
    # WHY: `DateTime(timezone=True)` and `func.now()` work across PostgreSQL (`TIMESTAMPTZ` + `now()`) and other SQL
    #      dialects (like SQLite for local unit tests) without dialect-specific SQL text errors.
    # BEHIND THE HOOD: `server_default=func.now()` embeds `DEFAULT now()` in the `CREATE TABLE` DDL so PostgreSQL
    #                  generates the UTC timestamp on the database server at `INSERT` time.
    logged_in_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    # CHANGED: Added `cascade="all, delete-orphan"` alongside database `ondelete="CASCADE"`.
    # WHY: Keeps SQLAlchemy's in-memory session state consistent with the database's `ON DELETE CASCADE` behavior
    #      when `db.delete(inspector)` is called in ORM code.
    # BEHIND THE HOOD: When deleting an `Inspector` through `db.delete(inspector)`, SQLAlchemy knows about child `Scan`
    #                  objects loaded in the session and deletes/expunges them cleanly; if deleted directly in SQL,
    #                  PostgreSQL's foreign key `ON DELETE CASCADE` deletes child rows in `product_scan`.
    scans: Mapped[list["Scan"]] = relationship(
        back_populates="scaned_by",
        cascade="all, delete-orphan",
    )


class Scan(Base):
    __tablename__ = "product_scan"

    id: Mapped[int] = mapped_column(primary_key=True)
    inspector_id: Mapped[int] = mapped_column(
        ForeignKey("inspector_details.id", ondelete="CASCADE"),
        nullable=False,
    )
    total_like: Mapped[int]=mapped_column(nullable=False,default=0)
    product_name: Mapped[str] = mapped_column(String, nullable=False)
    result: Mapped[str] = mapped_column(String, nullable=False)
    comment: Mapped[str] = mapped_column(String, nullable=False)
    scaned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    scaned_by: Mapped["Inspector"] = relationship(back_populates="scans")


class Votes(Base):
    __tablename__="votes"
    product_id : Mapped[int]=mapped_column(ForeignKey("product_scan.id",ondelete="CASCADE"),primary_key=True)
    inspector_id : Mapped[int]=mapped_column(ForeignKey("inspector_details.id", ondelete="CASCADE"),primary_key=True)
    like:Mapped[int]=mapped_column()