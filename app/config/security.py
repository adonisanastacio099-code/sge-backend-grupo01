"""Seguridad, hashing PBKDF2, JWT HS256 puro stdlib y RBAC para el SGE."""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import unicodedata
from typing import Any, Callable, Optional

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, joinedload

from app.config.database import get_db
from app.response.response_rest import SGEException

DEFAULT_JWT_SECRET = "sge-ups-secret-2027"
DEFAULT_EXTERNAL_API_KEY = "sge-external-api-key-2027"
_PBKDF2_ITERATIONS = 100_000
_PBKDF2_ALGORITHM = "pbkdf2_sha256"

http_bearer = HTTPBearer(auto_error=False)


def _get_jwt_secret() -> str:
    return os.getenv("JWT_SECRET", DEFAULT_JWT_SECRET)


def _get_external_api_key() -> str:
    return os.getenv("EXTERNAL_API_KEY", DEFAULT_EXTERNAL_API_KEY)


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode((segment + padding).encode("ascii"))


def _normalize_role_name(role_name: str) -> str:
    """Normaliza un nombre de rol a minúsculas sin tildes y con espacios colapsados."""
    nfkd = unicodedata.normalize("NFKD", role_name or "")
    sin_tildes = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return " ".join(sin_tildes.lower().strip().split())


def hash_password(password: str) -> str:
    """Genera un hash PBKDF2-HMAC-SHA256 con salt aleatorio (sin dependencias C)."""
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        _PBKDF2_ITERATIONS,
    )
    return f"{_PBKDF2_ALGORITHM}${_PBKDF2_ITERATIONS}${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verifica una contraseña en texto plano contra un hash PBKDF2 almacenado."""
    if not isinstance(password, str) or not isinstance(stored_hash, str):
        return False
    parts = stored_hash.split("$")
    if len(parts) != 4:
        return False
    algorithm, iterations_str, salt_hex, expected_hex = parts
    if algorithm != _PBKDF2_ALGORITHM:
        return False
    try:
        iterations = int(iterations_str)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(expected_hex)
    except ValueError:
        return False
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
    )
    return hmac.compare_digest(derived, expected)


def create_access_token(data: dict[str, Any], expires_minutes: int = 480) -> str:
    """Crea un JWT firmado con HS256 usando únicamente la librería estándar."""
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = dict(data)
    payload["iat"] = now
    payload["exp"] = now + (expires_minutes * 60)

    header_segment = _b64url_encode(
        json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    payload_segment = _b64url_encode(
        json.dumps(payload, separators=(",", ":"), default=str).encode("utf-8")
    )
    signing_input = f"{header_segment}.{payload_segment}".encode("ascii")
    signature = hmac.new(
        _get_jwt_secret().encode("utf-8"),
        signing_input,
        hashlib.sha256,
    ).digest()
    signature_segment = _b64url_encode(signature)
    return f"{header_segment}.{payload_segment}.{signature_segment}"


def decode_access_token(token: str) -> dict[str, Any]:
    """Valida la firma HS256 y vigencia de un JWT y retorna su payload."""
    if not isinstance(token, str) or not token:
        raise ValueError("Token vacío o inválido")

    segments = token.split(".")
    if len(segments) != 3:
        raise ValueError("Estructura de token JWT inválida")

    header_segment, payload_segment, signature_segment = segments
    try:
        signing_input = f"{header_segment}.{payload_segment}".encode("ascii")
        expected_sig = hmac.new(
            _get_jwt_secret().encode("utf-8"),
            signing_input,
            hashlib.sha256,
        ).digest()
        provided_sig = _b64url_decode(signature_segment)
    except Exception as exc:
        raise ValueError("Firma de token inválida") from exc

    if not hmac.compare_digest(expected_sig, provided_sig):
        raise ValueError("Firma de token no coincide")

    try:
        header = json.loads(_b64url_decode(header_segment).decode("utf-8"))
        payload = json.loads(_b64url_decode(payload_segment).decode("utf-8"))
    except Exception as exc:
        raise ValueError("Contenido de token malformado") from exc

    if not isinstance(header, dict) or header.get("alg") != "HS256":
        raise ValueError("Algoritmo de token no soportado")
    if not isinstance(payload, dict):
        raise ValueError("Payload de token inválido")

    exp = payload.get("exp")
    if exp is not None:
        try:
            if time.time() > float(exp):
                raise ValueError("Token expirado")
        except (TypeError, ValueError) as exc:
            raise ValueError("Token expirado o campo exp inválido") from exc

    return payload


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(http_bearer),
    db: Session = Depends(get_db),
):
    """Obtiene el usuario autenticado activo con su perfil cargado o lanza 401."""
    if (
        credentials is None
        or not credentials.scheme
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials
    ):
        raise SGEException(
            status_code=401,
            codigo=401,
            mensaje="Token inválido o no proporcionado",
            campo="authorization",
        )

    try:
        payload = decode_access_token(credentials.credentials)
    except ValueError:
        raise SGEException(
            status_code=401,
            codigo=401,
            mensaje="Token inválido o no proporcionado",
            campo="authorization",
        )

    raw_user_id = payload.get("id_usuario", payload.get("sub"))
    try:
        user_id = int(raw_user_id)
    except (TypeError, ValueError):
        raise SGEException(
            status_code=401,
            codigo=401,
            mensaje="Token inválido o no proporcionado",
            campo="authorization",
        )

    from app.model.config_models import Perfil, Usuario

    user = (
        db.query(Usuario)
        .options(joinedload(Usuario.perfil).joinedload(Perfil.permisos))
        .filter(Usuario.id_usuario == user_id)
        .first()
    )
    if user is None or (user.estado or "").upper() != "ACTIVO":
        raise SGEException(
            status_code=401,
            codigo=401,
            mensaje="Token inválido o no proporcionado",
            campo="authorization",
        )
    return user


def require_roles(*allowed_roles: str) -> Callable:
    """Dependencia FastAPI de control de acceso basado en roles (RBAC - RF-003)."""
    normalized_allowed = {_normalize_role_name(role) for role in allowed_roles}

    def _role_guard(current_user=Depends(get_current_user)):
        perfil_nombre = (
            current_user.perfil.nombre
            if current_user is not None and current_user.perfil is not None
            else ""
        )
        if _normalize_role_name(perfil_nombre) not in normalized_allowed:
            raise SGEException(
                status_code=403,
                codigo=403,
                mensaje="Acceso denegado: no cuenta con permisos para esta operación",
                campo="perfil",
            )
        return current_user

    return _role_guard


def verify_external_api_key(
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(http_bearer),
    db: Session = Depends(get_db),
) -> bool:
    """Autentica consultas externas mediante X-API-Key o Bearer token válido (RF-021)."""
    expected_key = _get_external_api_key()
    if x_api_key and expected_key and hmac.compare_digest(x_api_key, expected_key):
        return True

    if credentials is not None and credentials.credentials:
        try:
            get_current_user(credentials=credentials, db=db)
            return True
        except SGEException:
            pass

    raise SGEException(
        status_code=401,
        codigo=401,
        mensaje="Solicitud no autorizada",
        campo="auth",
    )
