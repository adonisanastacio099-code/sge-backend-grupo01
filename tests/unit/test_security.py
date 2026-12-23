"""Pruebas unitarias de seguridad, hashing PBKDF2, JWT HS256 y RBAC (app/config/security.py)."""

import base64
import json
import time
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi.security import HTTPAuthorizationCredentials

from app.config import security
from app.response.response_rest import SGEException


# ======================================================================
# 1. Hashing y verificación PBKDF2-HMAC-SHA256
# ======================================================================
def test_hash_password_misma_clave_genera_salts_distintos_y_verifica_correctamente() -> None:
    hash_1 = security.hash_password("ClaveSegura2027*")
    hash_2 = security.hash_password("ClaveSegura2027*")

    assert hash_1 != hash_2
    assert hash_1.startswith("pbkdf2_sha256$100000$")
    assert len(hash_1.split("$")) == 4
    assert security.verify_password("ClaveSegura2027*", hash_1) is True
    assert security.verify_password("ClaveSegura2027*", hash_2) is True
    assert security.verify_password("ClaveIncorrecta", hash_1) is False


@pytest.mark.parametrize(
    "password,stored_hash",
    [
        ("clave", "formato_invalido_sin_separadores"),
        ("clave", "md5$100000$abcd$ef01"),
        ("clave", "pbkdf2_sha256$no_entero$abcd$ef01"),
        ("clave", "pbkdf2_sha256$100000$zzzz$ef01"),
        (None, "pbkdf2_sha256$100000$aa$bb"),
        ("clave", None),
    ],
)
def test_verify_password_hash_malformado_o_tipo_invalido_retorna_false(
    password, stored_hash
) -> None:
    assert security.verify_password(password, stored_hash) is False


# ======================================================================
# 2. Creación y decodificación de JWT HS256 puro stdlib
# ======================================================================
def test_create_y_decode_access_token_preserva_claims_y_vigencia(monkeypatch) -> None:
    monkeypatch.setenv("JWT_SECRET", "secreto-unit-test-2027")
    token = security.create_access_token(
        {"sub": "7", "id_usuario": 7, "nombre_usuario": "admin", "perfil": "Administrador"},
        expires_minutes=30,
    )
    assert len(token.split(".")) == 3

    payload = security.decode_access_token(token)
    assert payload["sub"] == "7"
    assert payload["id_usuario"] == 7
    assert payload["nombre_usuario"] == "admin"
    assert payload["perfil"] == "Administrador"
    assert payload["exp"] > payload["iat"]


def test_decode_access_token_expirado_lanza_value_error(monkeypatch) -> None:
    monkeypatch.setenv("JWT_SECRET", "secreto-unit-test-2027")
    token = security.create_access_token({"sub": "1"}, expires_minutes=-1)

    with pytest.raises(ValueError, match="expirado"):
        security.decode_access_token(token)


def test_decode_access_token_manipulado_en_payload_lanza_value_error(monkeypatch) -> None:
    monkeypatch.setenv("JWT_SECRET", "secreto-unit-test-2027")
    token = security.create_access_token({"sub": "1", "perfil": "Docente"}, expires_minutes=10)
    header, _, signature = token.split(".")

    payload_falso = base64.urlsafe_b64encode(
        json.dumps({"sub": "1", "perfil": "Administrador", "exp": int(time.time()) + 600}).encode()
    ).rstrip(b"=").decode("ascii")
    token_alterado = f"{header}.{payload_falso}.{signature}"

    with pytest.raises(ValueError, match="Firma"):
        security.decode_access_token(token_alterado)


@pytest.mark.parametrize(
    "token_invalido",
    [
        "",
        None,
        "solo.dos",
        "uno.dos.tres.cuatro",
        "abc.def.!!!",
    ],
)
def test_decode_access_token_estructura_invalida_lanza_value_error(token_invalido) -> None:
    with pytest.raises(ValueError):
        security.decode_access_token(token_invalido)


# ======================================================================
# 3. get_current_user, require_roles (RBAC + tildes) y verify_external_api_key
# ======================================================================
def _mock_db_returning_user(user_obj) -> MagicMock:
    db = MagicMock()
    db.query.return_value.options.return_value.filter.return_value.first.return_value = user_obj
    return db


def test_get_current_user_sin_credenciales_lanza_401(mock_db) -> None:
    with pytest.raises(SGEException) as exc_info:
        security.get_current_user(credentials=None, db=mock_db)

    assert exc_info.value.status_code == 401
    assert exc_info.value.campo == "authorization"


def test_get_current_user_token_invalido_lanza_401(mock_db) -> None:
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="token.no.valido")
    with pytest.raises(SGEException) as exc_info:
        security.get_current_user(credentials=creds, db=mock_db)

    assert exc_info.value.status_code == 401
    assert exc_info.value.codigo == 401


def test_get_current_user_usuario_inactivo_lanza_401(monkeypatch) -> None:
    monkeypatch.setenv("JWT_SECRET", "secreto-unit-test-2027")
    token = security.create_access_token({"sub": "5", "id_usuario": 5})
    usuario_inactivo = SimpleNamespace(id_usuario=5, estado="INACTIVO", perfil=SimpleNamespace(nombre="Docente"))
    db = _mock_db_returning_user(usuario_inactivo)
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    with pytest.raises(SGEException) as exc_info:
        security.get_current_user(credentials=creds, db=db)

    assert exc_info.value.status_code == 401


def test_get_current_user_usuario_activo_retorna_usuario(monkeypatch) -> None:
    monkeypatch.setenv("JWT_SECRET", "secreto-unit-test-2027")
    token = security.create_access_token({"sub": "2", "id_usuario": 2})
    usuario_activo = SimpleNamespace(
        id_usuario=2,
        estado="ACTIVO",
        perfil=SimpleNamespace(nombre="Coordinador académico"),
    )
    db = _mock_db_returning_user(usuario_activo)
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    resultado = security.get_current_user(credentials=creds, db=db)
    assert resultado.id_usuario == 2
    assert resultado.perfil.nombre == "Coordinador académico"


def test_require_roles_normaliza_tildes_y_mayusculas_permitiendo_acceso() -> None:
    guard = security.require_roles("Coordinador académico", "Administrador")
    usuario = SimpleNamespace(
        id_usuario=3,
        perfil=SimpleNamespace(nombre="  COORDINADOR   ACADEMICO "),
    )

    autorizado = guard(current_user=usuario)
    assert autorizado.id_usuario == 3


def test_require_roles_perfil_no_autorizado_lanza_403_rf003() -> None:
    guard = security.require_roles("Administrador")
    usuario_docente = SimpleNamespace(
        id_usuario=4,
        perfil=SimpleNamespace(nombre="Docente"),
    )

    with pytest.raises(SGEException) as exc_info:
        guard(current_user=usuario_docente)

    assert exc_info.value.status_code == 403
    assert exc_info.value.codigo == 403
    assert exc_info.value.campo == "perfil"
    assert "Acceso denegado" in exc_info.value.mensaje


def test_verify_external_api_key_con_clave_valida_retorna_true(monkeypatch, mock_db) -> None:
    monkeypatch.setenv("EXTERNAL_API_KEY", "clave-externa-test")
    assert (
        security.verify_external_api_key(
            x_api_key="clave-externa-test",
            credentials=None,
            db=mock_db,
        )
        is True
    )


def test_verify_external_api_key_con_bearer_valido_como_respaldo_retorna_true(
    monkeypatch, mock_db
) -> None:
    monkeypatch.setenv("EXTERNAL_API_KEY", "clave-externa-test")
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="jwt-simulado")
    usuario = SimpleNamespace(id_usuario=1, estado="ACTIVO")

    with patch.object(security, "get_current_user", return_value=usuario) as mock_get_user:
        resultado = security.verify_external_api_key(
            x_api_key=None,
            credentials=creds,
            db=mock_db,
        )

    assert resultado is True
    mock_get_user.assert_called_once_with(credentials=creds, db=mock_db)


def test_verify_external_api_key_invalida_lanza_401_sin_exponer_detalles(
    monkeypatch, mock_db
) -> None:
    monkeypatch.setenv("EXTERNAL_API_KEY", "clave-externa-test")

    with pytest.raises(SGEException) as exc_info:
        security.verify_external_api_key(
            x_api_key="clave-incorrecta",
            credentials=None,
            db=mock_db,
        )

    assert exc_info.value.status_code == 401
    assert exc_info.value.mensaje == "Solicitud no autorizada"
    assert exc_info.value.campo == "auth"
