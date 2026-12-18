"""Shared fixture for the Tasks/Workforce CRUD tests.

Default: fresh in-memory SQLite per test.
Optional PostgreSQL run (PowerShell):
    $env:TEST_DATABASE_URL = "postgresql+psycopg2://postgres:PASSWORD@localhost:5432/ops_platform_test"
The database name MUST contain 'test': every test drops and recreates all tables in it.
Your real ops_platform database is never used.
"""
import os

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.seed import seed

PW = "Demo@1234"


def make_env():
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        name = url.rsplit("/", 1)[-1].split("?")[0]
        if "test" not in name.lower():
            raise RuntimeError("TEST_DATABASE_URL must name a database containing 'test' (tables are dropped).")
        eng = create_engine(url)
        Base.metadata.drop_all(eng)
        Base.metadata.create_all(eng)
    else:
        eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(eng)
    Session = sessionmaker(bind=eng, expire_on_commit=False)
    s = Session(); seed(s); s.close()

    def _db():
        d = Session()
        try:
            yield d
        finally:
            d.close()
    app.dependency_overrides[get_db] = _db
    c = TestClient(app)
    c.session_factory = Session
    c.tokens = {}
    return c, eng


def headers(c, user):
    if user not in c.tokens:
        r = c.post("/api/auth/login", data={"username": user, "password": PW})
        assert r.status_code == 200, r.text
        c.tokens[user] = {"Authorization": f"Bearer {r.json()['access_token']}"}
    return c.tokens[user]


def make_empty_session():
    """Empty schema (no seed) for known-answer calculation tests. Honours TEST_DATABASE_URL like make_env."""
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        name = url.rsplit("/", 1)[-1].split("?")[0]
        if "test" not in name.lower():
            raise RuntimeError("TEST_DATABASE_URL must name a database containing 'test' (tables are dropped).")
        eng = create_engine(url)
        Base.metadata.drop_all(eng)
    else:
        eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(eng)
    return sessionmaker(bind=eng, expire_on_commit=False)(), eng
