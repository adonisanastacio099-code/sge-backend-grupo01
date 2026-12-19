"""Punto de entrada principal de la API REST del Sistema de Gestión Educativa (SGE).

Tarea T02.03 — Grupo 1 (Universidad Politécnica Salesiana, 2027).
Integra los controladores de los tres dominios funcionales (RF-001 a RF-028),
los manejadores globales de excepciones bajo el contrato ResponseRest/ErrorRest
(Figura 1 T02.03) y la inicialización idempotente de base de datos y datos semilla.
"""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from decimal import Decimal
import logging
from typing import Any, Dict, List, Optional, Tuple

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import func
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

import app.model  # noqa: F401 - Registra todos los modelos ORM en Base.metadata
from app.config.database import Base, SessionLocal, engine
from app.config.security import hash_password
from app.controller import academic_controller, config_controller, finance_controller
from app.model.config_models import (
    CuentaContable,
    Docente,
    ParametroGeneral,
    Perfil,
    PerfilPermiso,
    Permiso,
    Usuario,
)
from app.model.finance_models import Caja
from app.response.response_rest import (
    ErrorRest,
    ResponseRest,
    SGEException,
    error_response,
    ok_response,
)

logger = logging.getLogger("sge.main")

# ============================================================================
# Definiciones de datos semilla idempotentes (SRS T02.01 / README.md)
# ============================================================================

SEED_PERFILES: List[Tuple[str, str]] = [
    (
        "Administrador",
        "Acceso integral a configuración, perfiles, parámetros, plan de cuentas y operación del SGE",
    ),
    (
        "Director",
        "Supervisión institucional y consulta de reportes financieros y académicos (RF-025 a RF-028)",
    ),
    (
        "Personal administrativo",
        "Gestión de estudiantes, rubros, matrículas, pagos, comprobantes, caja y contabilidad",
    ),
    (
        "Coordinador académico",
        "Gestión de docentes, planes de estudio, asignaturas, grupos, espacios y horarios",
    ),
    (
        "Docente",
        "Registro de calificaciones en asignaturas asignadas y consulta académica/horarios",
    ),
]

SEED_PERMISOS: List[Tuple[str, str]] = [
    ("config.usuarios", "Gestionar usuarios internos del SGE (RF-001, RF-002)"),
    ("config.perfiles", "Gestionar perfiles y permisos RBAC (RF-003)"),
    ("config.plan_cuentas", "Administrar plan de cuentas contables jerárquico (RF-004)"),
    ("config.parametros", "Administrar parámetros generales del sistema (RF-005)"),
    ("estudiantes.gestion", "Registrar y consultar estudiantes (RF-006, RF-007)"),
    ("docentes.gestion", "Registrar y consultar docentes (RF-008, RF-009)"),
    ("academico.gestion", "Gestionar planes, asignaturas, grupos, espacios y horarios (RF-010..RF-016)"),
    ("calificaciones.gestion", "Registrar y consultar calificaciones ponderadas (RF-017)"),
    ("matriculas.gestion", "Gestionar rubros y matrículas con máquina de estados (RF-018, RF-019)"),
    ("finanzas.gestion", "Gestionar pagos, comprobantes, caja y contabilidad ACID (RF-020, RF-022..RF-024)"),
    ("reportes.consulta", "Generar y exportar reportes institucionales JSON/CSV/PDF (RF-025..RF-028)"),
]

SEED_PERFIL_PERMISOS: Dict[str, List[str]] = {
    "Administrador": [p[0] for p in SEED_PERMISOS],
    "Director": [
        "estudiantes.gestion",
        "docentes.gestion",
        "reportes.consulta",
    ],
    "Personal administrativo": [
        "config.plan_cuentas",
        "estudiantes.gestion",
        "docentes.gestion",
        "matriculas.gestion",
        "finanzas.gestion",
        "reportes.consulta",
    ],
    "Coordinador académico": [
        "estudiantes.gestion",
        "docentes.gestion",
        "academico.gestion",
        "calificaciones.gestion",
        "reportes.consulta",
    ],
    "Docente": [
        "calificaciones.gestion",
        "reportes.consulta",
    ],
}

SEED_USUARIOS: List[Dict[str, str]] = [
    {
        "nombres": "Adonis Ariel",
        "apellidos": "Anastasio Montalván",
        "correo": "admin@sge.ups.edu.ec",
        "nombre_usuario": "admin",
        "contrasena": "Admin123*",
        "perfil": "Administrador",
    },
    {
        "nombres": "Elena Patricia",
        "apellidos": "Morales Ríos",
        "correo": "director@sge.ups.edu.ec",
        "nombre_usuario": "director",
        "contrasena": "Director123*",
        "perfil": "Director",
    },
    {
        "nombres": "Santiago Roberto",
        "apellidos": "Segura Olaya",
        "correo": "administrativo@sge.ups.edu.ec",
        "nombre_usuario": "administrativo",
        "contrasena": "Administ123*",
        "perfil": "Personal administrativo",
    },
    {
        "nombres": "Danna Emilia",
        "apellidos": "Castro Burbano",
        "correo": "coordinador@sge.ups.edu.ec",
        "nombre_usuario": "coordinador",
        "contrasena": "Coord123*",
        "perfil": "Coordinador académico",
    },
    {
        "nombres": "Carlos Andrés",
        "apellidos": "Villavicencio Paz",
        "correo": "docente@sge.ups.edu.ec",
        "nombre_usuario": "docente",
        "contrasena": "Docente123*",
        "perfil": "Docente",
    },
]

SEED_PARAMETROS: List[Tuple[str, str]] = [
    ("NOMBRE_INSTITUCION", "Unidad Educativa Salesiana SGE"),
    ("DIRECCION", "Av. 12 de Octubre N24-22 y Wilson, Quito"),
    ("CORREO", "contacto@sge.ups.edu.ec"),
    ("TELEFONO", "02-3962800"),
    ("ESCALA_MIN", "0"),
    ("ESCALA_MAX", "10"),
    (
        "PONDERACIONES_CALIFICACION",
        '{"aporte1": 0.3, "aporte2": 0.3, "examen": 0.4}',
    ),
    ("TIPO_COMPROBANTE_DEFAULT", "FACTURA"),
    ("SERIE_COMPROBANTE_DEFAULT", "001-001"),
]

# Tuplas: (codigo, nombre, clasificacion, codigo_padre)
SEED_CUENTAS_CONTABLES: List[Tuple[str, str, str, Optional[str]]] = [
    ("1", "Activos", "ACTIVO", None),
    ("1.1", "Activo Corriente", "ACTIVO", "1"),
    ("1.1.01", "Caja General", "ACTIVO", "1.1"),
    ("4", "Ingresos", "INGRESOS", None),
    ("4.1", "Ingresos Operacionales", "INGRESOS", "4"),
    ("4.1.01", "Ingresos por Matrículas y Pensiones", "INGRESOS", "4.1"),
    ("5", "Egresos", "EGRESOS", None),
    ("5.1", "Egresos Operacionales", "EGRESOS", "5"),
    ("5.1.01", "Gastos Generales", "EGRESOS", "5.1"),
]

OPENAPI_TAGS = [
    {"name": "Sistema", "description": "Estado y metadatos del servicio SGE Backend."},
    {"name": "Autenticación", "description": "Inicio de sesión JWT (HS256) y perfil autenticado."},
    {
        "name": "Configuración",
        "description": "Usuarios, perfiles/permisos RBAC, plan de cuentas jerárquico y parámetros generales (RF-001 a RF-005).",
    },
    {
        "name": "Inscripciones - Estudiantes",
        "description": "Registro y búsqueda de estudiantes con cédula ecuatoriana DA-02 (RF-006, RF-007).",
    },
    {
        "name": "Docentes",
        "description": "Registro, vínculo a usuario y consulta de docentes (RF-008, RF-009).",
    },
    {
        "name": "Planes de Estudio",
        "description": "Niveles educativos, períodos lectivos, planes vigentes y asignaturas (RF-010 a RF-012).",
    },
    {
        "name": "Oferta de Grupos y Horarios",
        "description": "Grupos, asignación docente, espacios físicos y horarios libres de solapamiento DA-02 (RF-013 a RF-016).",
    },
    {
        "name": "Calificaciones",
        "description": "Registro de notas y cálculo ponderado parametrizado con control de docente (RF-017).",
    },
    {
        "name": "Certificados - API Externa",
        "description": "Servicio web protegido por X-API-Key o Bearer para emisión de certificados (RF-021).",
    },
    {
        "name": "Matrículas y Rubros",
        "description": "Rubros por período y matrículas con validadores DA-02 y máquina de estados SDD 2.4.4 (RF-018, RF-019).",
    },
    {
        "name": "Pagos y Comprobantes",
        "description": "Cobros, comprobantes correlativos en JSON/PDF y anulación trazable (RF-020, RF-022).",
    },
    {
        "name": "Caja y Contabilidad",
        "description": "Movimientos de caja y asientos en partida doble ACID DA-01 con reversión trazable (RF-023, RF-024).",
    },
    {
        "name": "Reportes",
        "description": "Libro Diario, Récord Académico, Horario de Clases y Comprobantes de Venta en JSON/CSV/PDF (RF-025 a RF-028).",
    },
]


def init_db_and_seed(
    db_session: Optional[Session] = None,
    db_engine: Any = None,
) -> None:
    """Crea todas las tablas ORM y siembra datos iniciales de forma 100% idempotente.

    Puede ser invocada tanto en el ciclo de vida de FastAPI como desde pruebas
    automatizadas pasando una sesión y motor de base de datos aislados.
    """
    target_engine = db_engine or engine
    Base.metadata.create_all(bind=target_engine)

    owns_session = db_session is None
    db = db_session if db_session is not None else SessionLocal()

    try:
        # 1. Perfiles SRS (5 perfiles internos)
        perfiles_map: Dict[str, Perfil] = {}
        for nombre_perfil, descripcion in SEED_PERFILES:
            perfil = (
                db.query(Perfil)
                .filter(func.lower(Perfil.nombre) == nombre_perfil.lower())
                .first()
            )
            if perfil is None:
                perfil = Perfil(nombre=nombre_perfil, descripcion=descripcion)
                db.add(perfil)
                db.flush()
            perfiles_map[nombre_perfil] = perfil

        # 2. Permisos base
        permisos_map: Dict[str, Permiso] = {}
        for nombre_permiso, descripcion in SEED_PERMISOS:
            permiso = (
                db.query(Permiso)
                .filter(func.lower(Permiso.nombre) == nombre_permiso.lower())
                .first()
            )
            if permiso is None:
                permiso = Permiso(nombre=nombre_permiso, descripcion=descripcion)
                db.add(permiso)
                db.flush()
            permisos_map[nombre_permiso] = permiso

        # 3. Asociación PerfilPermiso
        for nombre_perfil, lista_permisos in SEED_PERFIL_PERMISOS.items():
            perfil = perfiles_map[nombre_perfil]
            for nombre_permiso in lista_permisos:
                permiso = permisos_map[nombre_permiso]
                existe_link = (
                    db.query(PerfilPermiso)
                    .filter(
                        PerfilPermiso.id_perfil == perfil.id_perfil,
                        PerfilPermiso.id_permiso == permiso.id_permiso,
                    )
                    .first()
                )
                if existe_link is None:
                    db.add(
                        PerfilPermiso(
                            id_perfil=perfil.id_perfil,
                            id_permiso=permiso.id_permiso,
                        )
                    )
        db.flush()

        # 4. Usuarios demo (5 perfiles)
        usuarios_map: Dict[str, Usuario] = {}
        for u_data in SEED_USUARIOS:
            usuario = (
                db.query(Usuario)
                .filter(
                    func.lower(Usuario.nombre_usuario)
                    == u_data["nombre_usuario"].lower()
                )
                .first()
            )
            if usuario is None:
                perfil = perfiles_map[u_data["perfil"]]
                usuario = Usuario(
                    nombres=u_data["nombres"],
                    apellidos=u_data["apellidos"],
                    correo=u_data["correo"],
                    nombre_usuario=u_data["nombre_usuario"],
                    hash_contrasena=hash_password(u_data["contrasena"]),
                    estado="ACTIVO",
                    fecha_modificacion=datetime.now(timezone.utc),
                    id_perfil=perfil.id_perfil,
                )
                db.add(usuario)
                db.flush()
            usuarios_map[u_data["nombre_usuario"]] = usuario

        # 5. Registro de Docente vinculado al usuario demo 'docente' (cédula válida 1710034065)
        docente_user = usuarios_map.get("docente")
        if docente_user is not None:
            docente_existente = (
                db.query(Docente)
                .filter(
                    (Docente.identificacion == "1710034065")
                    | (Docente.id_usuario == docente_user.id_usuario)
                )
                .first()
            )
            if docente_existente is None:
                db.add(
                    Docente(
                        identificacion="1710034065",
                        nombres=docente_user.nombres,
                        apellidos=docente_user.apellidos,
                        contacto="0991122334",
                        formacion_academica="Licenciado en Ciencias de la Educación",
                        especialidad="Matemáticas",
                        estado="ACTIVO",
                        id_usuario=docente_user.id_usuario,
                    )
                )
                db.flush()

        # 6. Parámetros generales por defecto
        for clave, valor in SEED_PARAMETROS:
            param = (
                db.query(ParametroGeneral)
                .filter(func.upper(ParametroGeneral.clave) == clave.upper())
                .first()
            )
            if param is None:
                db.add(ParametroGeneral(clave=clave, valor=valor))
        db.flush()

        # 7. Plan de cuentas contables jerárquico base
        cuentas_map: Dict[str, CuentaContable] = {}
        for codigo, nombre, clasificacion, codigo_padre in SEED_CUENTAS_CONTABLES:
            cuenta = (
                db.query(CuentaContable)
                .filter(CuentaContable.codigo == codigo)
                .first()
            )
            if cuenta is None:
                id_padre = (
                    cuentas_map[codigo_padre].id_cuenta
                    if codigo_padre is not None and codigo_padre in cuentas_map
                    else None
                )
                cuenta = CuentaContable(
                    codigo=codigo,
                    nombre=nombre,
                    clasificacion=clasificacion,
                    id_cuenta_padre=id_padre,
                )
                db.add(cuenta)
                db.flush()
            cuentas_map[codigo] = cuenta

        # 8. Caja institucional por defecto (saldo inicial 0.00)
        if db.query(Caja).first() is None:
            db.add(Caja(saldo=Decimal("0.00")))
            db.flush()

        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        if owns_session:
            db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Inicializa el esquema SQL y datos semilla al arrancar el servidor."""
    init_db_and_seed()
    yield


app = FastAPI(
    title="Sistema de Gestión Educativa (SGE) — API REST",
    version="1.0.0",
    description=(
        "Backend API REST del **Sistema de Gestión Educativa (SGE)** desarrollado por el "
        "**Grupo 1 — Universidad Politécnica Salesiana (UPS)** para la Tarea T02.03.\n\n"
        "Cubre los 10 módulos funcionales (`RF-001` a `RF-028`), arquitectura en capas acorde "
        "a la Figura 1 (`RestController`, `Service`, `CrudRepository`, `ResponseRest`, `ErrorRest`), "
        "atomicidad ACID en caja y contabilidad de partida doble (**DA-01**) y validadores "
        "pre-commit (**DA-02**)."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_tags=OPENAPI_TAGS,
    lifespan=lifespan,
)


# ============================================================================
# Manejadores globales de excepciones (Contrato ResponseRest / RF-021)
# ============================================================================


@app.exception_handler(SGEException)
async def sge_exception_handler(_request: Request, exc: SGEException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=error_response(exc.codigo, exc.mensaje, exc.campo),
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    errors: List[ErrorRest] = []
    for err in exc.errors():
        loc = err.get("loc", ())
        campo_parts = [str(part) for part in loc if part != "body"]
        campo = ".".join(campo_parts) if campo_parts else None
        errors.append(
            ErrorRest(
                codigo=422,
                mensaje=str(err.get("msg", "Error de validación de datos")),
                campo=campo,
            )
        )
    body = ResponseRest[Any](data=None, errors=errors).model_dump()
    return JSONResponse(status_code=422, content=body)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(
    _request: Request,
    exc: StarletteHTTPException,
) -> JSONResponse:
    detail = exc.detail if isinstance(exc.detail, str) else "Error en la solicitud HTTP"
    return JSONResponse(
        status_code=exc.status_code,
        content=error_response(exc.status_code, detail, None),
    )


@app.exception_handler(Exception)
async def generic_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Error interno no controlado en SGE API: %s", exc)
    return JSONResponse(
        status_code=500,
        content=error_response(
            500,
            "Error interno controlado del servidor. Contacte al administrador del sistema.",
            None,
        ),
    )


# ============================================================================
# Endpoints base de sistema y registro de routers de dominio
# ============================================================================


@app.get(
    "/",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Sistema"],
    summary="Información general del servicio SGE API REST",
)
def root() -> Dict[str, Any]:
    return ok_response(
        [
            {
                "service": "Sistema de Gestión Educativa (SGE) — API REST",
                "version": "1.0.0",
                "grupo": "Grupo 1 — UPS (Tarea T02.03)",
                "docs_url": "/docs",
                "redoc_url": "/redoc",
                "health_url": "/health",
            }
        ]
    )


@app.get(
    "/health",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Sistema"],
    summary="Verificación de salud del backend SGE",
)
def health() -> Dict[str, Any]:
    return ok_response(
        [
            {
                "status": "ok",
                "service": "sge-backend",
                "version": "1.0.0",
            }
        ]
    )


app.include_router(config_controller.router)
app.include_router(academic_controller.router)
app.include_router(finance_controller.router)
