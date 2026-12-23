"""Fixtures compartidas para pruebas unitarias del SGE (T02.04).

Provee:
- ``mock_db``: sesión simulada con ``unittest.mock.MagicMock`` para pruebas aisladas sin BD.
- ``db_memoria``: sesión SQLAlchemy respaldada por SQLite en memoria con ``PRAGMA foreign_keys=ON``
  y todas las tablas del SGE creadas sobre ``Base.metadata``.
"""

from typing import Generator
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.model  # noqa: F401 — registra los 30 modelos ORM en Base.metadata
from app.config.database import Base


@pytest.fixture
def mock_db() -> MagicMock:
    """Retorna una sesión de base de datos simulada para aislar repositorios y servicios."""
    return MagicMock(name="mock_db_session")


@pytest.fixture
def db_memoria() -> Generator[Session, None, None]:
    """Crea una base de datos SQLite en memoria aislada por cada prueba unitaria."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    def _activar_fk(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    event.listen(engine, "connect", _activar_fk)
    Base.metadata.create_all(bind=engine)

    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = session_factory()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
