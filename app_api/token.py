from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import database, model
from .config import settings

# CHANGED: Replaced `python-jose` (`from jose import JWTError, jwt`) with `PyJWT` (`import jwt`, `InvalidTokenError`).
# WHY: `python-jose` is effectively unmaintained and pulls in `ecdsa` (which has known timing-attack CVEs); PyJWT
#      is the official FastAPI-recommended JWT library.
# BEHIND THE HOOD: PyJWT signs and verifies HMAC-SHA256 (`HS256`) tokens directly via Python's C-backed `hmac` and
#                  `hashlib` modules with minimal dependencies.

SECRET_KEY = settings.secret_key
ALGORITHM = settings.algorithm
ACCESS_TOKEN_EXPIRE_TIME = settings.access_token_expire_min

# Note: `tokenUrl="/login"` tells OpenAPI / Swagger UI which endpoint accepts username & password form data.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/login")


def create_token(data: dict) -> str:
    # CHANGED: Copy `data` with `data.copy()` instead of mutating the caller's dict in-place.
    # WHY: Mutating `data.update({"exp": ...})` modifies the dictionary passed in by the caller as a hidden side effect.
    to_encode = data.copy()

    # CHANGED: Replaced `datetime.utcnow()` with `datetime.now(timezone.utc)`.
    # WHY: `datetime.utcnow()` returns a naive datetime without timezone info and is deprecated in Python 3.12+
    #      (scheduled for removal in future Python versions).
    # BEHIND THE HOOD: `datetime.now(timezone.utc)` creates a timezone-aware UTC datetime; PyJWT converts it to a
    #                  Unix epoch integer (`exp` claim) in the JSON payload before Base64URL-encoding and signing.
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_TIME)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def verify_access_token(credentials_exception: HTTPException, login_token: str) -> int:
    try:
        # CHANGED: Passed `algorithms=[ALGORITHM]` as a list keyword argument instead of bare positional `ALGORITHM` string!
        # WHY: Passing bare `"HS256"` was a bug (`algorithms` expects a sequence like `["HS256"]`). In PyJWT, passing a
        #      string or omitting `algorithms=` fails validation, and in `python-jose` it iterates characters of `"HS256"`.
        # BEHIND THE HOOD: `jwt.decode` splits `header.payload.signature`, verifies the HMAC signature using `SECRET_KEY`
        #                  and an explicitly allowed algorithm from `[ALGORITHM]` (preventing `alg=none` downgrade attacks),
        #                  and automatically rejects tokens whose `exp` timestamp is in the past.
        payload = jwt.decode(login_token, SECRET_KEY, algorithms=[ALGORITHM])
        ins_id = payload.get("inspector_id")
        if ins_id is None or not isinstance(ins_id, int):
            raise credentials_exception
        return ins_id
    except InvalidTokenError as exc:
        raise credentials_exception from exc


# CHANGED:
#   1. Switched to FastAPI's modern `Annotated[...]` dependency syntax (`Annotated[str, Depends(oauth2_scheme)]`).
#   2. Upgraded `db.query(model.inspectors).filter(...).first()` to SQLAlchemy 2.x `db.scalar(select(...).where(...))`.
#   3. Added `if inspector is None: raise credentials_exception`!
# WHY:
#   - `Annotated` keeps the function signature clean and reusable across routes.
#   - `db.query()` is SQLAlchemy 1.x legacy API; `select()` + `db.scalar()` is the unified 2.x Core/ORM query API.
#   - Previously, if an inspector was deleted from the DB after logging in, `get_curr_insp` returned `None`, causing
#     downstream routes accessing `auth_ins.id` to crash with `500 Internal Server Error` (`AttributeError`).
# BEHIND THE HOOD: `db.scalar(select(model.Inspector).where(...))` compiles a parameterized `SELECT ... WHERE id = $1`
#                  statement (preventing SQL injection), executes it via Psycopg 3, and returns the single `Inspector`
#                  ORM instance (or `None` if no row matched).
def get_curr_insp(
    login_token: Annotated[str, Depends(oauth2_scheme)],
    db: Annotated[Session, Depends(database.get_db)],
) -> model.Inspector:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    inspector_id = verify_access_token(credentials_exception, login_token)
    inspector = db.scalar(select(model.Inspector).where(model.Inspector.id == inspector_id))
    if inspector is None:
        raise credentials_exception
    return inspector
