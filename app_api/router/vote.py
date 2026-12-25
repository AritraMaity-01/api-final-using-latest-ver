from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select, update

from .. import model, schemas
from .scan import CurrentInspector, DbSession

# CHANGED:
#   1. Removed unused imports (`ast.mod`, `Depends`, `Query`) and switched to consistent relative imports (`..`, `.scan`).
#   2. Used `func.coalesce(model.Scan.total_like, 0) + vote.like` in the `UPDATE` statement.
# WHY:
#   - Relative imports keep package references consistent inside `app_api`.
#   - `coalesce(total_like, 0)` protects against `NULL + vote.like = NULL` if your existing PostgreSQL `product_scan`
#     table had rows created before `total_like` had a `NOT NULL DEFAULT 0` constraint.
# BEHIND THE HOOD: `db.scalar(update(...).returning(model.Scan.total_like))` runs a single atomic SQL statement
#                  (`UPDATE product_scan SET total_like = COALESCE(total_like, 0) + $1 WHERE id = $2 RETURNING total_like`),
#                  avoiding race conditions when two inspectors vote on the same scan at the exact same time, and
#                  `db.commit()` commits both the new `Votes` row and the updated `total_like` together.
router = APIRouter(prefix="/votes", tags=["VOTE"])


@router.post("/", status_code=status.HTTP_201_CREATED, response_model=schemas.Vote_output)
def give_vote(
    vote: schemas.Vote_input,
    db: DbSession,
    auth_user: CurrentInspector,
) -> dict[str, int]:
    product_found = db.scalar(select(model.Scan).where(model.Scan.id == vote.product_id))
    if product_found is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Couldn't find the scan product with id={vote.product_id}",
        )

    stmt = select(model.Votes).where(
        model.Votes.product_id == vote.product_id,
        model.Votes.inspector_id == auth_user.id,
    )
    vote_found = db.scalar(stmt)
    if vote_found is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The inspector has already voted on this scan",
        )

    new_vote = model.Votes(**vote.model_dump(), inspector_id=auth_user.id)
    db.add(new_vote)
    updated_total = db.scalar(
        update(model.Scan)
        .where(model.Scan.id == vote.product_id)
        .values(total_like=func.coalesce(model.Scan.total_like, 0) + vote.like)
        .returning(model.Scan.total_like)
    )
    db.commit()
    return {"total_like": updated_total or 0}
