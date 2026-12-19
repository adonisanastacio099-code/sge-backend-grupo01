"""Contratos de respuesta REST estandarizados según Figura 1 (T02.03)."""

from typing import Any, Generic, List, Optional, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class ErrorRest(BaseModel):
    """Representación estándar de un error de negocio o validación."""

    codigo: int
    mensaje: str
    campo: Optional[str] = None


class ResponseRest(BaseModel, Generic[T]):
    """Envoltorio estándar de respuesta REST para todos los endpoints del SGE."""

    data: Optional[List[T]] = None
    errors: List[ErrorRest] = Field(default_factory=list)


class SGEException(Exception):
    """Excepción de dominio controlada que se traduce a ResponseRest con error."""

    def __init__(
        self,
        status_code: int,
        codigo: int,
        mensaje: str,
        campo: Optional[str] = None,
    ) -> None:
        self.status_code = status_code
        self.codigo = codigo
        self.mensaje = mensaje
        self.campo = campo
        super().__init__(mensaje)


def ok_response(items: list) -> dict[str, Any]:
    """Construye una respuesta exitosa conforme a ResponseRest."""
    return {"data": items, "errors": []}


def error_response(
    codigo: int,
    mensaje: str,
    campo: Optional[str] = None,
) -> dict[str, Any]:
    """Construye una respuesta de error conforme a ResponseRest."""
    return {
        "data": None,
        "errors": [
            {
                "codigo": codigo,
                "mensaje": mensaje,
                "campo": campo,
            }
        ],
    }
