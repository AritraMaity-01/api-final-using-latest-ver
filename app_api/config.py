from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# CHANGED: Compute an absolute path to `.env` anchored at the project root instead of relative `".env"`.
# WHY: Relative `".env"` only works if you launch `uvicorn` from inside the project root; running from another
#      directory causes Pydantic Settings to miss `.env` and raise a ValidationError.
# BEHIND THE HOOD: `Path(__file__).resolve()` turns this file's path into a canonical absolute path, `.parent.parent`
#                  walks up from `app_api/config.py` to the project root, and `pydantic-settings` reads key=value
#                  pairs from that exact file path (with process environment variables still taking higher priority).
ENV_FILE_PATH = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    database_hostname: str
    # CHANGED: Changed `database_port` from `str` to `int` with port range validation (1..65535), and enforced `gt=0` on token expiry.
    # WHY: Validates configuration mistakes at startup instead of failing later when opening a DB connection or issuing 0-minute tokens.
    # BEHIND THE HOOD: `pydantic-core` (written in Rust) coerces the string `"5432"` from `.env` into a Python `int`
    #                  and enforces `ge`/`le`/`gt` bounds before `Settings()` finishes instantiating.
    database_port: int = Field(ge=1, le=65535)
    database_password: str
    database_name: str
    database_username: str
    # Note: For HS256 (HMAC-SHA256), RFC 7518 Section 3.2 recommends at least 32 bytes (256 bits) for `secret_key`.
    secret_key: str = Field(min_length=1)
    algorithm: str = "HS256"
    access_token_expire_min: int = Field(gt=0)

    # CHANGED: Added `cors_origins` to Settings instead of hardcoding unused/mismatched CORS lists in `api_1st.py`.
    # WHY: Makes allowed frontend origins configurable per environment via `.env` without editing Python code.
    # BEHIND THE HOOD: `pydantic-settings` automatically parses JSON-formatted lists (e.g. `CORS_ORIGINS=["http://localhost:3000"]`)
    #                  from environment variables into `list[str]`.
    cors_origins: list[str] = ["https://www.google.com"]

    # CHANGED: Added `env_file_encoding="utf-8"` and `extra="ignore"` to `SettingsConfigDict`.
    # WHY: Prevents Windows default locale (`cp1252`) decoding errors on UTF-8 `.env` files, and prevents crashes
    #      if unrelated environment variables exist in `.env` or the OS environment.
    # BEHIND THE HOOD: `BaseSettings` loads `.env` via `python-dotenv`, merges OS env vars (OS env wins over `.env`),
    #                  and `extra="ignore"` discards unknown keys instead of raising `Extra inputs are not permitted`.
    model_config = SettingsConfigDict(
        env_file=ENV_FILE_PATH,
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
