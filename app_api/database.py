from collections.abc import Generator

from sqlalchemy import URL, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings

# CHANGED: Replaced manual `f"postgresql://..."` + `urllib.parse.quote_plus(...)` with `sqlalchemy.URL.create("postgresql+psycopg", ...)`.
# WHY:
#   1. `postgresql+psycopg` uses Psycopg 3 (`psycopg`), the modern actively developed PostgreSQL driver that supports
#      Python 3.14 natively, replacing legacy `psycopg2`.
#   2. `URL.create(...)` automatically handles special characters in usernames, passwords, or database names without
#      manual string interpolation or escaping mistakes.
# BEHIND THE HOOD: `URL.create` stores raw credential components in an immutable `URL` object and percent-encodes them
#                  only when SQLAlchemy passes the connection parameters/DSN to the `psycopg` DBAPI driver.
SQLALCHEMY_DATABASE_URL = URL.create(
    drivername="postgresql+psycopg",
    username=settings.database_username,
    password=settings.database_password,
    host=settings.database_hostname,
    port=settings.database_port,
    database=settings.database_name,
)

# CHANGED: Added `pool_pre_ping=True` to `create_engine`.
# WHY: Prevents "server closed the connection unexpectedly" errors after PostgreSQL restarts or idle connection timeouts.
# BEHIND THE HOOD: SQLAlchemy maintains a `QueuePool` of TCP connections. With `pool_pre_ping=True`, checking out a
#                  connection runs a lightweight liveness check (`SELECT 1`); if the socket is dead, SQLAlchemy
#                  transparently discards it and opens a fresh connection before your route query runs.
engine = create_engine(SQLALCHEMY_DATABASE_URL, pool_pre_ping=True)

# CHANGED:
#   1. Renamed `Sessionlocal` to PEP 8 `SessionLocal`.
#   2. Removed `autocommit=False` (removed in SQLAlchemy 2.0) and added explicit `class_=Session` typing.
# WHY: SQLAlchemy 2.0 removed legacy `autocommit=True` mode from `Session`; keeping `autocommit=False` is obsolete.
# BEHIND THE HOOD: `sessionmaker` acts as a factory producing `Session` objects bound to `engine`. autoflush=False: Prevents SQLAlchemy from automatically sending pending Python changes (db.add(...)) to the database right before a SELECT query runs. Instead, SQLAlchemy waits until you explicitly call db.commit() 
SessionLocal = sessionmaker(autoflush=False, bind=engine, class_=Session)


# CHANGED: Replaced `from sqlalchemy.ext.declarative import declarative_base; Base = declarative_base()` with
#          `class Base(DeclarativeBase): pass` from `sqlalchemy.orm`.
# WHY: `declarative_base()` was deprecated in SQLAlchemy 1.4/2.0 in favor of subclassing `DeclarativeBase`, which
#      gives full static type-checker support (`Mapped`, `mapped_column`) without plugin hacks.
# BEHIND THE HOOD: `DeclarativeBase` uses a Python metaclass and `__init_subclass__` hook to initialize a shared
#                  `MetaData` object (`Base.metadata`) and register every ORM model subclass's `Table` definition.
class Base(DeclarativeBase):
    pass


# CHANGED: Added `Generator[Session, None, None]` return type annotation.
# WHY: Improves IDE autocomplete and static type checking for FastAPI `Depends(get_db)`.
# BEHIND THE HOOD: FastAPI inspects generator dependencies, runs everything before `yield` prior to the endpoint,
#                  injects the yielded `Session` into the route, and guarantees the `finally` block executes after the
#                  response is built (even if an exception occurs), calling `db.close()` which rolls back any
#                  uncommitted transaction and returns the underlying DB connection to the pool.
def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
