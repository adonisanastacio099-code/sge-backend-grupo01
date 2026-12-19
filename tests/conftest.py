"""Fixtures de Pytest con base de datos SQLite aislada y semilla idempotente."""

from pathlib import Path
from typing import Dict, Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

import app.main as main_module
from app.config.database import get_db


def _enable_sqlite_fk(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


@pytest.fixture(scope="function")
def test_db_engine(tmp_path: Path):
    """Crea un motor SQLite aislado por prueba con PRAGMA foreign_keys=ON."""
    db_file = tmp_path / "test_sge.db"
    test_engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    event.listen(test_engine, "connect", _enable_sqlite_fk)
    yield test_engine
    test_engine.dispose()


@pytest.fixture(scope="function")
def client(
    test_db_engine,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    """Retorna un TestClient FastAPI respaldado por SQLite temporal y seed inicial."""
    testing_session_local = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_db_engine,
    )

    # Redirigir engine/SessionLocal de main.py para que lifespan no toque sge.db real
    monkeypatch.setattr(main_module, "engine", test_db_engine)
    monkeypatch.setattr(main_module, "SessionLocal", testing_session_local)

    def _override_get_db() -> Generator[Session, None, None]:
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    main_module.app.dependency_overrides[get_db] = _override_get_db

    try:
        with TestClient(main_module.app) as test_client:
            # Verificar idempotencia ejecutando init_db_and_seed una segunda vez
            main_module.init_db_and_seed(db_engine=test_db_engine)
            yield test_client
    finally:
        main_module.app.dependency_overrides.clear()


@pytest.fixture(scope="function")
def auth_headers(client: TestClient):
    """Helper callable para obtener headers Bearer de cualquier usuario."""

    def _get_headers(username: str, password: str) -> Dict[str, str]:
        resp = client.post(
            "/api/v1/auth/login",
            json={"nombre_usuario": username, "contrasena": password},
        )
        assert resp.status_code == 200, f"Falló login de {username}: {resp.text}"
        body = resp.json()
        token = body["data"][0]["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return _get_headers
