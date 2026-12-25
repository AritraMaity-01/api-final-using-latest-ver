from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import model, schemas, token
from ..database import get_db
from ..utility import hash_password

# CHANGED:
#   1. Removed unused `from operator import contains`.
#   2. Replaced `typing.List` / `typing.Optional` with Python 3.10+ built-in `list[...]` and `str | None`.
#   3. Defined `DbSession` and `CurrentInspector` using `Annotated[...]` dependency aliases.
# WHY: Built-in generics and `Annotated` are standard in modern Python (3.12+/3.14) and FastAPI, avoiding
#      repeated `= Depends(...)` boilerplate across every route handler.
DbSession = Annotated[Session, Depends(get_db)]
CurrentInspector = Annotated[model.Inspector, Depends(token.get_curr_insp)]

router = APIRouter(prefix="/inspector", tags=["Inspector"])


# CHANGED:
#   1. Changed status code from `202 Accepted` to default `200 OK` (standard for synchronous `GET`).
#   2. Fixed pagination bug: `new_limit` and `skip` were declared in the signature, but NEVER applied to the query!
#   3. Added `Query(ge=...)` bounds so negative `skip` or zero/huge `new_limit` are rejected cleanly with 422.
#   4. Replaced `db.query(model.inspectors).filter(...).all()` with SQLAlchemy 2.x `db.scalars(select(...)).all()`.
# WHY: `db.query()` is legacy 1.x style; `db.scalars(select(...))` is the SQLAlchemy 2.x unified API and directly
#      returns a `Sequence[Inspector]` rather than `Row` tuples.
# BEHIND THE HOOD: `.offset(skip).limit(new_limit)` compiles to SQL `OFFSET $1 LIMIT $2`, so PostgreSQL only sends
#                  the requested page of rows over the wire instead of loading the whole table into Python memory.
@router.get("/", response_model=list[schemas.Inspector_output])
def get_all_ins(
    db: DbSession,
    auth_ins: CurrentInspector,
    new_limit: Annotated[int, Query(ge=1, le=100)] = 2,
    skip: Annotated[int, Query(ge=0)] = 0,
    search: str = "",
) -> list[model.Inspector]:
    stmt = (
        select(model.Inspector)
        .where(model.Inspector.name.contains(search))
        .offset(skip)
        .limit(new_limit)
    )
    return list(db.scalars(stmt).all())


@router.get("/{id}", response_model=schemas.Inspector_output)
def get_id_ins(
    id: int,
    db: DbSession,
    auth_ins: CurrentInspector,
) -> model.Inspector:
    inspector = db.scalar(select(model.Inspector).where(model.Inspector.id == id))
    if inspector is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Can't find the inspector with id={id}",
        )
    return inspector


# CHANGED:
#   1. Removed `auth_ins = Depends(token.get_curr_insp)` from registration (`POST /inspector/`).
#   2. Used `hash_password(detail.password)` instead of calling `pwd_context.hash(...)` directly.
#   3. Added `try/except IntegrityError` to return `409 Conflict` on duplicate `name` or `email`.
# WHY:
#   - Bootstrap Catch-22 bug: requiring an existing login token to create an inspector makes it impossible to ever
#     create the first inspector in a fresh database!
#   - Without catching `IntegrityError`, inserting a duplicate `name` or `email` crashes with `500 Internal Server Error`.
# BEHIND THE HOOD: `db.add(ins_data)` stages the object in the Session's identity map; `db.commit()` issues the SQL
#                  `INSERT ... RETURNING id, logged_in_at`; if PostgreSQL rejects a unique constraint, `db.rollback()`
#                  clears the failed transaction state so the session stays clean before raising `409`.
@router.post("/", status_code=status.HTTP_201_CREATED, response_model=schemas.Inspector_output)
def created_ins(
    detail: schemas.Inspector_input,
    db: DbSession,
) -> model.Inspector:
    ins_payload = detail.model_dump()
    ins_payload["password"] = hash_password(detail.password)
    ins_data = model.Inspector(**ins_payload)
    db.add(ins_data)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An inspector with that name or email already exists",
        ) from exc
    db.refresh(ins_data)
    return ins_data


# CHANGED:
#   1. Single `SELECT` via `db.scalar(...)` instead of calling `.first()` and then `.delete()`.
#   2. Fixed authorization error status code from `404 Not Found` to `403 Forbidden` when `id != auth_ins.id`.
#   3. Used SQLAlchemy 2.x `db.delete(inspector)` instead of legacy `Query.delete()`.
# WHY: Returning `404` when an inspector exists but belongs to someone else hides the real reason (`403 Forbidden`).
#      Also `db.delete(inspector)` honors ORM-level cascades (`cascade="all, delete-orphan"` on `Inspector.scans`).
@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_ins(
    id: int,
    db: DbSession,
    auth_ins: CurrentInspector,
) -> None:
    inspector = db.scalar(select(model.Inspector).where(model.Inspector.id == id))
    if inspector is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Can't find the inspector with id={id}",
        )
    if inspector.id != auth_ins.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to delete another inspector's account",
        )
    db.delete(inspector)
    db.commit()


# CHANGED:
#   1. Added ownership check (`if data.id != auth_ins.id: raise 403`) — previously ANY logged-in inspector could
#      overwrite ANY other inspector's account!
#   2. Hashed `user_up.password` via `hash_password(...)` before saving — previously `user_exist.update(...)` stored
#      the updated password in PLAINTEXT, breaking future logins!
#   3. Replaced `Query.update(..., synchronize_session=False)` with direct ORM attribute assignment + `IntegrityError` handling.
# WHY: Direct ORM updates keep SQLAlchemy's in-memory session state synchronized automatically and let `db.refresh(data)`
#      fetch server-updated columns cleanly.
@router.put("/{id}", response_model=schemas.Inspector_output)
def update_user(
    user_up: schemas.Inspector_input,
    id: int,
    db: DbSession,
    auth_ins: CurrentInspector,
) -> model.Inspector:
    data = db.scalar(select(model.Inspector).where(model.Inspector.id == id))
    if data is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Can't find the inspector with id={id}",
        )
    if data.id != auth_ins.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to update another inspector's account",
        )

    data.name = user_up.name
    data.email = user_up.email
    data.password = hash_password(user_up.password)
    try:
        db.commit()
    except IntegrityError as exc:
        # db.rollback() undoes any unsaved database changes in the current transaction and resets a "broken" SQLAlchemy session so it can be used again.
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An inspector with that name or email already exists",
        ) from exc
    # db.refresh(obj) reloads an object's attributes directly from the database so your Python variable has the newest database-generated values.
    db.refresh(data)
    return data
