import os
import tempfile

_DB = os.path.join(tempfile.mkdtemp(prefix="rakshanet-test-"), "test.db")
os.environ["DATABASE_URL"] = f"sqlite:///{_DB}"
os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-only-0123456789"
os.environ["ENVIRONMENT"] = "test"

import pytest
from fastapi.testclient import TestClient

from app.main import app  # noqa: E402  (env must be set before import)


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def authority_token(client):
    r = client.post("/api/v1/auth/login",
                    json={"email": "authority@raksha-net.demo", "password": "Authority@Raksha123"})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture(scope="session")
def dispatcher_token(client):
    r = client.post("/api/v1/auth/login",
                    json={"email": "dispatcher@raksha-net.demo", "password": "Dispatch@Raksha123"})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture(scope="session")
def driver_token(client):
    r = client.post("/api/v1/auth/login",
                    json={"email": "driver@raksha-net.demo", "password": "Driver@Raksha123"})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def db_session(client):  # client boots the app (create_all + seed) before any query
    from app.core.database import SessionLocal
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
