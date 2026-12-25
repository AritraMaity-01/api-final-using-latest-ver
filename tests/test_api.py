from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from pwdlib.hashers.bcrypt import BcryptHasher
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app_api.api_1st import app
from app_api.database import Base, get_db


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    # Isolated in-memory SQLite DB with StaticPool so all connections share the same in-memory DB.
    # This tests our SQLAlchemy 2.1 models, queries, Pydantic v2 schemas, PyJWT tokens, and pwdlib hashing
    # without modifying your real PostgreSQL database.
    test_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autoflush=False, bind=test_engine, class_=Session)
    Base.metadata.create_all(bind=test_engine)

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=True) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()


def test_full_inspector_auth_and_scan_flow(client: TestClient) -> None:
    # 1. Root health check
    res = client.get("/")
    assert res.status_code == 200
    assert res.json() == {"message": "Server is up and running"}

    # 2. Register first inspector (works without token now!)
    res = client.post(
        "/inspector/",
        json={"name": "alice", "email": "alice@example.com", "password": "secret123"},
    )
    assert res.status_code == 201
    alice = res.json()
    assert alice["name"] == "alice"
    assert alice["email"] == "alice@example.com"
    assert "password" not in alice

    # Duplicate email or name returns 409 Conflict
    dup = client.post(
        "/inspector/",
        json={"name": "alice2", "email": "alice@example.com", "password": "secret123"},
    )
    assert dup.status_code == 409

    # 3. Register second inspector
    res = client.post(
        "/inspector/",
        json={"name": "bob", "email": "bob@example.com", "password": "secret456"},
    )
    assert res.status_code == 201
    bob = res.json()

    # 4. Wrong password returns 401
    bad_login = client.post(
        "/login",
        data={"username": "alice@example.com", "password": "wrong"},
    )
    assert bad_login.status_code == 401

    # 5. Valid login returns JWT bearer token
    login_res = client.post(
        "/login",
        data={"username": "alice@example.com", "password": "secret123"},
    )
    assert login_res.status_code == 202
    token_data = login_res.json()
    assert token_data["token_type"] == "bearer"
    alice_headers = {"Authorization": f"Bearer {token_data['access_token']}"}

    bob_token = client.post(
        "/login",
        data={"username": "bob@example.com", "password": "secret456"},
    ).json()["access_token"]
    bob_headers = {"Authorization": f"Bearer {bob_token}"}

    # 6. Pagination & search on GET /inspector/
    list_res = client.get("/inspector/?new_limit=1&skip=0", headers=alice_headers)
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1

    search_res = client.get("/inspector/?search=bob", headers=alice_headers)
    assert search_res.status_code == 200
    assert len(search_res.json()) == 1
    assert search_res.json()[0]["name"] == "bob"

    # 7. Inspector ownership & password hashing on PUT /inspector/{id}
    forbidden_upd = client.put(
        f"/inspector/{bob['id']}",
        json={"name": "hacked", "email": "hack@example.com", "password": "new"},
        headers=alice_headers,
    )
    assert forbidden_upd.status_code == 403

    own_upd = client.put(
        f"/inspector/{alice['id']}",
        json={"name": "alice_updated", "email": "alice@example.com", "password": "newpassword"},
        headers=alice_headers,
    )
    assert own_upd.status_code == 200
    assert own_upd.json()["name"] == "alice_updated"

    # Confirm updated password was hashed and works on login
    relogin = client.post(
        "/login",
        data={"username": "alice@example.com", "password": "newpassword"},
    )
    assert relogin.status_code == 202

    # 8. Scan CRUD + nested Scaner_inspector + ownership
    scan_res = client.post(
        "/scans/",
        json={"product_name": "Widget A", "result": "PASS", "comment": "Looks good"},
        headers=alice_headers,
    )
    assert scan_res.status_code == 201
    scan = scan_res.json()
    assert scan["scaned_by"]["name"] == "alice_updated"

    get_scan = client.get(f"/scans/{scan['id']}", headers=bob_headers)
    assert get_scan.status_code == 200
    assert get_scan.json()["total_like"] == 0

    # 8b. Voting flow: Bob upvotes (+1), duplicate vote -> 409, Alice downvotes (-1), missing scan -> 404
    vote_up = client.post(
        "/votes/",
        json={"product_id": scan["id"], "like": 1},
        headers=bob_headers,
    )
    assert vote_up.status_code == 201
    assert vote_up.json() == {"total_like": 1}

    dup_vote = client.post(
        "/votes/",
        json={"product_id": scan["id"], "like": 1},
        headers=bob_headers,
    )
    assert dup_vote.status_code == 409

    vote_down = client.post(
        "/votes/",
        json={"product_id": scan["id"], "like": -1},
        headers=alice_headers,
    )
    assert vote_down.status_code == 201
    assert vote_down.json() == {"total_like": 0}

    missing_vote = client.post(
        "/votes/",
        json={"product_id": 999999, "like": 1},
        headers=alice_headers,
    )
    assert missing_vote.status_code == 404

    # Bob cannot update or delete Alice's scan
    assert (
        client.put(
            f"/scans/{scan['id']}",
            json={"product_name": "Widget A", "result": "FAIL", "comment": "Tamper"},
            headers=bob_headers,
        ).status_code
        == 403
    )
    assert client.delete(f"/scans/{scan['id']}", headers=bob_headers).status_code == 403

    # Alice can update and delete her own scan
    upd_scan = client.put(
        f"/scans/{scan['id']}",
        json={"product_name": "Widget A", "result": "FAIL", "comment": "Rechecked"},
        headers=alice_headers,
    )
    assert upd_scan.status_code == 200
    assert upd_scan.json()["result"] == "FAIL"

    assert client.delete(f"/scans/{scan['id']}", headers=alice_headers).status_code == 204
    assert client.get(f"/scans/{scan['id']}", headers=alice_headers).status_code == 404

    # 9. Deleting an inspector invalidates their JWT token cleanly (401, not 500!)
    assert client.delete(f"/inspector/{bob['id']}", headers=alice_headers).status_code == 403
    assert client.delete(f"/inspector/{bob['id']}", headers=bob_headers).status_code == 204
    assert client.get("/scans/", headers=bob_headers).status_code == 401


def test_legacy_bcrypt_hash_still_logs_in_and_upgrades() -> None:
    # Verify that pwdlib's BcryptHasher fallback works for existing DB passwords
    from app_api.utility import verify_and_update_password

    legacy_hash = BcryptHasher().hash("old_pass")
    assert legacy_hash.startswith("$2")
    valid, upgraded = verify_and_update_password("old_pass", legacy_hash)
    assert valid is True
    assert upgraded is not None
    assert upgraded.startswith("$argon2id$")
