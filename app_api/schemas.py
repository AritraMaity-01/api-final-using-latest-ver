from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

# CHANGED:
#   1. Moved `Scaner_inspector` BEFORE `Scan_return`.
#   2. Added `model_config = ConfigDict(from_attributes=True)` on all ORM output schemas (`Scaner_inspector`,
#      `Scan_return`, `Inspector_output`).
#   3. Added `Field(min_length=1)` validation on input strings so empty strings (`""`) are rejected with HTTP 422.
#   4. Removed unused duplicate/dead schemas (`Scaned_by`, `login_input`) because `Scan_input` already models scan
#      payloads and `/login` uses `OAuth2PasswordRequestForm`.
# WHY:
#   - In the original code, `Scan_return` referenced `Scaner_inspector` before it was defined, which raises a
#     `NameError: name 'Scaner_inspector' is not defined` at import time!
#   - In Pydantic v2, ORM models are NOT dictionaries. Without `from_attributes=True` (the v2 replacement for
#     Pydantic v1's `class Config: orm_mode = True`), FastAPI fails with a ValidationError when returning SQLAlchemy models.
# BEHIND THE HOOD:
#   - Pydantic v2 compiles each schema into a Rust validation/serialization schema (`pydantic_core.SchemaValidator`).
#   - `ConfigDict(from_attributes=True)` instructs `pydantic-core` to extract fields using attribute access
#     (`getattr(orm_obj, "product_name")`) instead of dict key lookup (`obj["product_name"]`), recursively applying
#     the same rule to nested models like `scaned_by: Scaner_inspector`.


class Scan_input(BaseModel):
    product_name: str = Field(min_length=1)
    result: str = Field(min_length=1)
    comment: str = Field(min_length=1)


class Scaner_inspector(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    email: EmailStr


class Scan_return(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_name: str
    result: str
    comment: str
    # CHANGED: Added `total_like` to `Scan_return` so `GET /scans/` also shows the current vote count.
    total_like: int
    scaned_at: datetime
    scaned_by: Scaner_inspector


class Inspector_input(BaseModel):
    name: str = Field(min_length=1)
    email: EmailStr
    password: str = Field(min_length=1)


class Inspector_output(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr
    logged_in_at: datetime

class Vote_input(BaseModel):
    product_id:int
    like: int=Field(ge=-1,le=1)

class Vote_output(BaseModel):
    total_like:int