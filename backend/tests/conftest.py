"""Shared pytest fixtures."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.models import Base
from app.db.session import get_db
from app.main import app


@pytest.fixture(scope="session")
def engine():
    _engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=_engine)
    return _engine


@pytest.fixture
def db(engine):
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(db):
    def override_db():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = override_db
    # Seed admin user
    from app.core.security import hash_password
    from app.db.models import User

    if not db.query(User).filter(User.email == "admin@test.com").first():
        db.add(User(id="test-admin", email="admin@test.com", hashed_password=hash_password("test123"), role="admin", department="it"))
        db.add(User(id="test-emp", email="emp@test.com", hashed_password=hash_password("test123"), role="employee", department="engineering"))
        db.commit()

    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def admin_token(client):
    resp = client.post("/auth/login", json={"email": "admin@test.com", "password": "test123"})
    return resp.json()["access_token"]


@pytest.fixture
def emp_token(client):
    resp = client.post("/auth/login", json={"email": "emp@test.com", "password": "test123"})
    return resp.json()["access_token"]
