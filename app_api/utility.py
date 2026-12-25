from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from pwdlib.hashers.bcrypt import BcryptHasher

# CHANGED: Replaced `passlib.context.CryptContext(schemes=["bcrypt"])` with `pwdlib.PasswordHash` using
#          `Argon2Hasher()` as primary and `BcryptHasher()` as legacy fallback.
# WHY:
#   1. `passlib` has been unmaintained since 2020 and breaks on Python 3.13+ (std lib `crypt` removal) and newer
#      `bcrypt` versions (`__about__` attribute removal).
#   2. `pwdlib` is the modern FastAPI-recommended hashing library. Putting `Argon2Hasher()` first hashes all new
#      passwords with Argon2id (memory-hard, resistant to GPU/ASIC cracking), while keeping `BcryptHasher()` second
#      allows existing bcrypt hashes already stored in your database to still verify!
# BEHIND THE HOOD: `PasswordHash` inspects the algorithm prefix of the stored hash string (`$argon2id$...` or
#                  `$2b$...`), routes verification to the matching hasher, and performs constant-time comparison so
#                  attackers cannot infer characters via response timing.
password_hash = PasswordHash((Argon2Hasher(), BcryptHasher()))


# CHANGED: Uncommented and implemented `hash_password()` cleanly as a helper function.
# WHY: Previously `inspector.py` called `pwd_context.hash(...)` directly; centralizing hashing in `utility.py`
#      keeps password algorithm details in one place.
# BEHIND THE HOOD: Generates a cryptographically random 16-byte salt via OS CSPRNG and computes an Argon2id digest
#                  encoded in PHC string format (`$argon2id$v=19$m=...,t=...,p=...$salt$hash`).
def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return password_hash.verify(plain_password, hashed_password)


# CHANGED: Added `verify_and_update_password()` helper for transparent hash upgrades on login.
# WHY: If your database already has inspectors hashed with old `bcrypt`, the next time they log in, `pwdlib`
#      verifies their bcrypt hash AND returns an upgraded Argon2id hash so `auth.py` can save it seamlessly.
# BEHIND THE HOOD: `verify_and_update` checks if the matched hasher is the first (preferred) hasher in the tuple;
#                  if not (i.e. it matched `BcryptHasher`), it immediately hashes the verified plaintext with
#                  `Argon2Hasher()` and returns `(True, new_argon2_hash)`; otherwise `(True, None)`.
def verify_and_update_password(plain_password: str, hashed_password: str) -> tuple[bool, str | None]:
    return password_hash.verify_and_update(plain_password, hashed_password)
