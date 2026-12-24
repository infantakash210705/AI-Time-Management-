import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ.update(DATABASE_URL=os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_tmp}/test.db"), TESTING="1", SEED_DEMO="0", MODEL_DIR=f"{_tmp}/models", SECRET_KEY="test-secret-key-with-more-than-32-bytes-ok")

import pytest
from fastapi.testclient import TestClient


from app.database import Base, SessionLocal, engine
from app.main import app
from app.security import login_limiter

if os.environ.get("FAKE_NOW"):  # robustness check: run the whole suite as if it were another weekday / time of day
    from freezegun import freeze_time
    freeze_time(os.environ["FAKE_NOW"], tick=True).start()


@pytest.fixture()
def db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    login_limiter.reset()
    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture()
def client(db):
    with TestClient(app) as c:
        yield c


def register(client, email, name="Test User", password="Passw0rd!x", tz="UTC"):
    r = client.post("/api/auth/register", json={"email": email, "password": password, "full_name": name, "timezone": tz})
    assert r.status_code == 201, r.text
    d = r.json()
    return {"Authorization": f"Bearer {d['access_token']}"}, d["user"]


@pytest.fixture()
def seeded(db):
    from app.services.seed import seed_demo
    seed_demo(db, days=56, tz="UTC")
    return db


def login(client, email, password="Demo@1234"):
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
