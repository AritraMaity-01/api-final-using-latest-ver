from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security.oauth2 import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import model, token
from .database import get_db
from .utility import verify_and_update_password

# CHANGED:
#   1. Fixed duplicate `schemas` import and mixed `app_api` vs relative `.` imports.
#   2. Fixed OpenAPI tag typo `"Authentificatio"` -> `"Authentication"`.
# WHY: Consistent relative imports avoid duplicate module loading issues, and clean tags improve Swagger UI docs.
router = APIRouter(tags=["Authentication"])


# CHANGED:
#   1. Used `Annotated[OAuth2PasswordRequestForm, Depends()]` and `Annotated[Session, Depends(get_db)]`.
#   2. Upgraded `db.query(...)` to SQLAlchemy 2.x `db.scalar(select(model.Inspector).where(...))`.
#   3. Changed invalid-credential status code from `404 Not Found` to `401 Unauthorized` with `WWW-Authenticate: Bearer`.
#   4. Changed `"token_type": "Bearer"` to RFC 6750 standard `"bearer"`.
#   5. Added transparent password re-hashing via `verify_and_update_password` for legacy bcrypt hashes.
# WHY:
#   - Returning `404` on wrong password or unknown email violates OAuth2 Bearer specs and can leak user existence;
#     `401 Unauthorized` with a uniform error message is the standard security practice.
#   - `is None` replaces `== None` per PEP 8 (`None` is a singleton, identity check is faster and idiomatic).
# BEHIND THE HOOD:
#   - `OAuth2PasswordRequestForm` parses `application/x-www-form-urlencoded` form fields (`username` and `password`),
#     where Swagger UI's Authorize button sends the inspector's email in `username`.
#   - If an older bcrypt password verifies, `updated_hash` holds a fresh Argon2id digest which is committed to DB
#     transparently during login.
@router.post("/login", status_code=status.HTTP_202_ACCEPTED)
def log_in(
    details: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    ins_details = db.scalar(
        select(model.Inspector).where(model.Inspector.email == details.username)
    )
    if ins_details is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    is_valid, updated_hash = verify_and_update_password(
        details.password, ins_details.password
    )
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if updated_hash is not None:
        ins_details.password = updated_hash
        db.commit()

    access_token = token.create_token(data={"inspector_id": ins_details.id})
    return {"access_token": access_token, "token_type": "bearer"}
