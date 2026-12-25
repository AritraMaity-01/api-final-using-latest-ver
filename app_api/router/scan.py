from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from .. import model, schemas, token
from ..database import get_db

DbSession = Annotated[Session, Depends(get_db)]
CurrentInspector = Annotated[model.Inspector, Depends(token.get_curr_insp)]

router = APIRouter(prefix="/scans", tags=["scans"])


# CHANGED:
#   1. Replaced `db.query(model.scans).limit(limit).all()` with SQLAlchemy 2.x `select(model.Scan)` + `joinedload`.
#   2. Added `skip` pagination parameter and `Query(ge=...)` validation bounds, and removed debug `print("retrived")`.
# WHY: `Scan_return` serializes the nested `scaned_by` relationship (`Scaner_inspector`). Without `joinedload`,
#      reading `scan.scaned_by` for N scans triggers N extra lazy-load SQL queries (the N+1 query problem).
# BEHIND THE HOOD: `options(joinedload(model.Scan.scaned_by))` makes SQLAlchemy emit a single `SELECT ... LEFT OUTER JOIN
#                  inspector_details` query, populating `scan.scaned_by` in memory in one database round-trip.
@router.get("/", response_model=list[schemas.Scan_return])
def get_all_post(
    db: DbSession,
    auth_user: CurrentInspector,
    limit: Annotated[int, Query(ge=1, le=100)] = 2,
    skip: Annotated[int, Query(ge=0)] = 0,
) -> list[model.Scan]:
    stmt = (
        select(model.Scan)
        .options(joinedload(model.Scan.scaned_by))
        .offset(skip)
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


@router.get("/{id}", response_model=schemas.Scan_return)
def get_post(
    id: int,
    db: DbSession,
    auth_user: CurrentInspector,
) -> model.Scan:
    stmt = (
        select(model.Scan)
        .options(joinedload(model.Scan.scaned_by))
        .where(model.Scan.id == id)
    )
    get_result = db.scalar(stmt)
    if get_result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"The data for id {id} was not found!",
        )
    return get_result


@router.post("/", status_code=status.HTTP_201_CREATED, response_model=schemas.Scan_return)
def create_post(
    ans: schemas.Scan_input,
    db: DbSession,
    auth_user: CurrentInspector,
) -> model.Scan:
    new_post = model.Scan(**ans.model_dump(), inspector_id=auth_user.id)
    db.add(new_post)
    db.commit()
    # `db.refresh` reloads server-generated defaults (`id`, `scaned_at`), and accessing `auth_user` in the same
    # session ensures `new_post.scaned_by` is populated cleanly for `Scan_return` serialization.
    db.refresh(new_post)
    return new_post


# CHANGED:
#   1. Fetched `scan` once via `db.scalar(...)` instead of executing `.first()` twice.
#   2. Used SQLAlchemy 2.x `db.delete(scan)` instead of legacy `Query.delete(synchronize_session=False)`.
# WHY: Calling `.first()` twice fired two identical `SELECT` queries; fetching once is cleaner and faster.
# BEHIND THE HOOD: `db.delete(scan)` marks the ORM instance for deletion in the Session unit-of-work and executes
#                  `DELETE FROM product_scan WHERE id = $1` when `db.commit()` runs.
@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
def del_post(
    id: int,
    db: DbSession,
    auth_user: CurrentInspector,
) -> None:
    scan = db.scalar(select(model.Scan).where(model.Scan.id == id))
    if scan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The scan record was not found",
        )
    if scan.inspector_id != auth_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can't delete another inspector's scan",
        )
    db.delete(scan)
    db.commit()


# CHANGED:
#   1. Replaced legacy `Query.update(...)` + second `.first()` query with single fetch + ORM attribute updates.
#   2. Fixed copy-paste error message (`"you can't delete other user's post"` -> `"update"`).
# WHY: Updating attributes directly on the ORM object triggers SQLAlchemy's dirty-tracking (`UPDATE ... WHERE id = $1`),
#      avoids a second `SELECT` query, and keeps the session state consistent.
@router.put("/{id}", response_model=schemas.Scan_return)
def update_post(
    id: int,
    update: schemas.Scan_input,
    db: DbSession,
    auth_user: CurrentInspector,
) -> model.Scan:
    stmt = (
        select(model.Scan)
        .options(joinedload(model.Scan.scaned_by))
        .where(model.Scan.id == id)
    )
    scan = db.scalar(stmt)
    if scan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The scan record was not found",
        )
    if scan.inspector_id != auth_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can't update another inspector's scan",
        )

#     1. update.model_dump() (Pydantic v2): Converts your incoming Pydantic schema object (schemas.Scan_input) into a standard Python dictionary.
# 	• Example: {"title": "New Title", "status": "completed", "notes": "All good"}
# 2. .items(): Loops through that dictionary one key-value pair at a time (field gets the column name string like "title", and value gets "New Title").
# 3. setattr(scan, field, value): Built-in Python function that sets an attribute on an object using a string variable name.
# 	• Writing setattr(scan, "title", "New Title") does the exact same thing as writing scan.title = "New Title".

    for field, value in update.model_dump().items():
        setattr(scan, field, value)

    db.commit()
    db.refresh(scan)
    return scan
