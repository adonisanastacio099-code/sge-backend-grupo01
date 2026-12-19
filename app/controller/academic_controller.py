"""Controladores REST del módulo académico (Integrante 2 — SGE Backend T02.03).

Expone `router = APIRouter(prefix="/api/v1")` con los endpoints para:
- Planes de Estudio (RF-010, RF-011, RF-012): niveles, periodos, planes y asignaturas.
- Oferta de Grupos y Horarios (RF-013, RF-014, RF-015, RF-016): grupos, asignaciones
  docentes, espacios físicos, asignación grupo-espacio y horarios DA-02.
- Calificaciones (RF-017): registro, actualización y consulta de notas ponderadas.
- Certificados - API Externa (RF-021): consulta académica autenticada vía X-API-Key o Bearer.
"""

from datetime import date, time
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config.database import get_db
from app.config.security import (
    get_current_user,
    require_roles,
    verify_external_api_key,
)
from app.model.config_models import Usuario
from app.response.response_rest import ResponseRest, ok_response
from app.service import academic_service


router = APIRouter(prefix="/api/v1")

COORDINADOR_O_ADMIN = require_roles("Coordinador académico", "Administrador")
ROLES_CALIFICAR = require_roles("Docente", "Coordinador académico", "Administrador")
ROLES_CONSULTA_ACADEMICA = require_roles(
    "Docente",
    "Coordinador académico",
    "Administrador",
    "Director",
    "Personal administrativo",
)


# ---------------------------------------------------------------------------
# Esquemas Pydantic v2
# ---------------------------------------------------------------------------

class NivelEducativoCreate(BaseModel):
    nombre: str = Field(..., max_length=120, examples=["Educación Básica"])


class NivelEducativoUpdate(BaseModel):
    nombre: str = Field(..., max_length=120)


class PeriodoLectivoCreate(BaseModel):
    nombre: str = Field(..., max_length=100, examples=["2026-2027"])
    fecha_inicio: date
    fecha_fin: date


class PeriodoLectivoUpdate(BaseModel):
    nombre: Optional[str] = Field(default=None, max_length=100)
    fecha_inicio: Optional[date] = None
    fecha_fin: Optional[date] = None


class PlanEstudioCreate(BaseModel):
    nombre: str = Field(..., max_length=150, examples=["Plan Curricular 2026"])
    descripcion: Optional[str] = Field(default=None, max_length=500)
    vigente: bool = True
    id_nivel: int = Field(..., gt=0)


class PlanEstudioUpdate(BaseModel):
    nombre: Optional[str] = Field(default=None, max_length=150)
    descripcion: Optional[str] = Field(default=None, max_length=500)
    vigente: Optional[bool] = None
    id_nivel: Optional[int] = Field(default=None, gt=0)


class AsignaturaCreate(BaseModel):
    codigo: str = Field(..., max_length=50, examples=["MAT-101"])
    nombre: str = Field(..., max_length=150, examples=["Matemáticas"])
    descripcion: Optional[str] = Field(default=None, max_length=500)
    id_plan: int = Field(..., gt=0)


class AsignaturaUpdate(BaseModel):
    codigo: Optional[str] = Field(default=None, max_length=50)
    nombre: Optional[str] = Field(default=None, max_length=150)
    descripcion: Optional[str] = Field(default=None, max_length=500)
    id_plan: Optional[int] = Field(default=None, gt=0)


class GrupoCreate(BaseModel):
    nombre: str = Field(..., max_length=100, examples=["Paralelo A"])
    modalidad: str = Field(..., examples=["PRESENCIAL"])
    cupo: int = Field(..., examples=[30])
    estado: str = Field(default="ACTIVO", examples=["ACTIVO"])
    id_periodo: int = Field(..., gt=0)
    id_nivel: int = Field(..., gt=0)
    asignatura_ids: List[int] = Field(default_factory=list, examples=[[1, 2]])


class GrupoUpdate(BaseModel):
    nombre: Optional[str] = Field(default=None, max_length=100)
    modalidad: Optional[str] = None
    cupo: Optional[int] = None
    estado: Optional[str] = None


class GrupoAsignaturaAdd(BaseModel):
    id_asignatura: int = Field(..., gt=0)


class AsignacionDocenteCreate(BaseModel):
    id_grupo_asignatura: int = Field(..., gt=0)
    id_docente: int = Field(..., gt=0)


class EspacioFisicoCreate(BaseModel):
    nombre: str = Field(..., max_length=100, examples=["Aula 101"])
    capacidad: int = Field(..., examples=[35])
    tipo: str = Field(..., max_length=50, examples=["AULA"])


class EspacioFisicoUpdate(BaseModel):
    nombre: Optional[str] = Field(default=None, max_length=100)
    capacidad: Optional[int] = None
    tipo: Optional[str] = Field(default=None, max_length=50)


class GrupoEspacioCreate(BaseModel):
    id_grupo: int = Field(..., gt=0)
    id_espacio: int = Field(..., gt=0)


class HorarioCreate(BaseModel):
    dia: str = Field(..., examples=["LUNES"])
    hora_inicio: time = Field(..., examples=["08:00:00"])
    hora_fin: time = Field(..., examples=["10:00:00"])
    id_asignacion: int = Field(..., gt=0)
    id_grupo_espacio: int = Field(..., gt=0)


class HorarioUpdate(BaseModel):
    dia: Optional[str] = None
    hora_inicio: Optional[time] = None
    hora_fin: Optional[time] = None
    id_asignacion: Optional[int] = Field(default=None, gt=0)
    id_grupo_espacio: Optional[int] = Field(default=None, gt=0)


class CalificacionCreate(BaseModel):
    id_matricula_asignatura: int = Field(..., gt=0)
    componentes: Dict[str, float] = Field(
        ...,
        examples=[{"aporte1": 9.0, "aporte2": 8.5, "examen": 9.5}],
    )


class CalificacionUpdate(BaseModel):
    componentes: Dict[str, float] = Field(
        ...,
        examples=[{"aporte1": 9.0, "aporte2": 8.5, "examen": 9.5}],
    )


# ---------------------------------------------------------------------------
# Tag: Planes de Estudio (RF-010, RF-011, RF-012)
# ---------------------------------------------------------------------------

@router.post(
    "/niveles",
    tags=["Planes de Estudio"],
    status_code=status.HTTP_201_CREATED,
    response_model=ResponseRest[Dict[str, Any]],
    summary="Crear nivel educativo",
)
def crear_nivel(
    payload: NivelEducativoCreate,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    data = academic_service.crear_nivel(db, payload.nombre)
    return ok_response([data])


@router.get(
    "/niveles",
    tags=["Planes de Estudio"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Listar niveles educativos",
)
def listar_niveles(
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
):
    return ok_response(academic_service.listar_niveles(db))


@router.get(
    "/niveles/{id_nivel}",
    tags=["Planes de Estudio"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Obtener nivel educativo por ID",
)
def obtener_nivel(
    id_nivel: int,
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
):
    return ok_response([academic_service.obtener_nivel(db, id_nivel)])


@router.put(
    "/niveles/{id_nivel}",
    tags=["Planes de Estudio"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Actualizar nivel educativo",
)
def actualizar_nivel(
    id_nivel: int,
    payload: NivelEducativoUpdate,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    data = academic_service.actualizar_nivel(db, id_nivel, payload.nombre)
    return ok_response([data])


@router.delete(
    "/niveles/{id_nivel}",
    tags=["Planes de Estudio"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Eliminar nivel educativo",
)
def eliminar_nivel(
    id_nivel: int,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    return ok_response([academic_service.eliminar_nivel(db, id_nivel)])


@router.post(
    "/periodos",
    tags=["Planes de Estudio"],
    status_code=status.HTTP_201_CREATED,
    response_model=ResponseRest[Dict[str, Any]],
    summary="Crear periodo lectivo",
)
def crear_periodo(
    payload: PeriodoLectivoCreate,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    data = academic_service.crear_periodo(
        db, payload.nombre, payload.fecha_inicio, payload.fecha_fin
    )
    return ok_response([data])


@router.get(
    "/periodos",
    tags=["Planes de Estudio"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Listar periodos lectivos",
)
def listar_periodos(
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
):
    return ok_response(academic_service.listar_periodos(db))


@router.get(
    "/periodos/{id_periodo}",
    tags=["Planes de Estudio"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Obtener periodo lectivo por ID",
)
def obtener_periodo(
    id_periodo: int,
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
):
    return ok_response([academic_service.obtener_periodo(db, id_periodo)])


@router.put(
    "/periodos/{id_periodo}",
    tags=["Planes de Estudio"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Actualizar periodo lectivo",
)
def actualizar_periodo(
    id_periodo: int,
    payload: PeriodoLectivoUpdate,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    data = academic_service.actualizar_periodo(
        db,
        id_periodo,
        nombre=payload.nombre,
        fecha_inicio=payload.fecha_inicio,
        fecha_fin=payload.fecha_fin,
    )
    return ok_response([data])


@router.delete(
    "/periodos/{id_periodo}",
    tags=["Planes de Estudio"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Eliminar periodo lectivo",
)
def eliminar_periodo(
    id_periodo: int,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    return ok_response([academic_service.eliminar_periodo(db, id_periodo)])


@router.post(
    "/planes-estudio",
    tags=["Planes de Estudio"],
    status_code=status.HTTP_201_CREATED,
    response_model=ResponseRest[Dict[str, Any]],
    summary="Crear plan de estudio",
)
def crear_plan_estudio(
    payload: PlanEstudioCreate,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    data = academic_service.crear_plan_estudio(
        db,
        nombre=payload.nombre,
        id_nivel=payload.id_nivel,
        descripcion=payload.descripcion,
        vigente=payload.vigente,
    )
    return ok_response([data])


@router.get(
    "/planes-estudio",
    tags=["Planes de Estudio"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Listar planes de estudio",
)
def listar_planes_estudio(
    id_nivel: Optional[int] = Query(default=None),
    vigente: Optional[bool] = Query(default=None),
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
):
    return ok_response(
        academic_service.listar_planes_estudio(db, id_nivel=id_nivel, vigente=vigente)
    )


@router.get(
    "/planes-estudio/{id_plan}",
    tags=["Planes de Estudio"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Obtener plan de estudio por ID",
)
def obtener_plan_estudio(
    id_plan: int,
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
):
    return ok_response([academic_service.obtener_plan_estudio(db, id_plan)])


@router.put(
    "/planes-estudio/{id_plan}",
    tags=["Planes de Estudio"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Actualizar plan de estudio",
)
def actualizar_plan_estudio(
    id_plan: int,
    payload: PlanEstudioUpdate,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    data = academic_service.actualizar_plan_estudio(
        db,
        id_plan,
        nombre=payload.nombre,
        descripcion=payload.descripcion,
        vigente=payload.vigente,
        id_nivel=payload.id_nivel,
    )
    return ok_response([data])


@router.delete(
    "/planes-estudio/{id_plan}",
    tags=["Planes de Estudio"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Eliminar plan de estudio",
)
def eliminar_plan_estudio(
    id_plan: int,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    return ok_response([academic_service.eliminar_plan_estudio(db, id_plan)])


@router.post(
    "/asignaturas",
    tags=["Planes de Estudio"],
    status_code=status.HTTP_201_CREATED,
    response_model=ResponseRest[Dict[str, Any]],
    summary="RF-010: Registrar asignatura",
    description="Registra una asignatura validando campos obligatorios, existencia del plan/nivel y unicidad del código.",
)
def crear_asignatura(
    payload: AsignaturaCreate,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    data = academic_service.crear_asignatura(
        db,
        codigo=payload.codigo,
        nombre=payload.nombre,
        id_plan=payload.id_plan,
        descripcion=payload.descripcion,
    )
    return ok_response([data])


@router.get(
    "/asignaturas",
    tags=["Planes de Estudio"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="RF-012: Consultar y buscar asignaturas",
    description="Permite filtrar asignaturas por nombre, código, nivel educativo (id_nivel) o plan de estudio (id_plan).",
)
def buscar_asignaturas(
    nombre: Optional[str] = Query(default=None),
    codigo: Optional[str] = Query(default=None),
    id_nivel: Optional[int] = Query(default=None),
    id_plan: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
):
    return ok_response(
        academic_service.buscar_asignaturas(
            db, nombre=nombre, codigo=codigo, id_nivel=id_nivel, id_plan=id_plan
        )
    )


@router.get(
    "/asignaturas/{id_asignatura}",
    tags=["Planes de Estudio"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Obtener asignatura por ID",
)
def obtener_asignatura(
    id_asignatura: int,
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
):
    return ok_response([academic_service.obtener_asignatura(db, id_asignatura)])


@router.put(
    "/asignaturas/{id_asignatura}",
    tags=["Planes de Estudio"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="RF-011: Modificar asignatura",
    description="Actualiza una asignatura bloqueando la modificación del código si está vinculada a un grupo activo.",
)
def actualizar_asignatura(
    id_asignatura: int,
    payload: AsignaturaUpdate,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    data = academic_service.actualizar_asignatura(
        db,
        id_asignatura,
        codigo=payload.codigo,
        nombre=payload.nombre,
        descripcion=payload.descripcion,
        id_plan=payload.id_plan,
    )
    return ok_response([data])


@router.delete(
    "/asignaturas/{id_asignatura}",
    tags=["Planes de Estudio"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Eliminar asignatura",
)
def eliminar_asignatura(
    id_asignatura: int,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    return ok_response([academic_service.eliminar_asignatura(db, id_asignatura)])


# ---------------------------------------------------------------------------
# Tag: Oferta de Grupos y Horarios (RF-013, RF-014, RF-015, RF-016)
# ---------------------------------------------------------------------------

@router.post(
    "/grupos",
    tags=["Oferta de Grupos y Horarios"],
    status_code=status.HTTP_201_CREATED,
    response_model=ResponseRest[Dict[str, Any]],
    summary="RF-013: Crear oferta de grupo académico",
    description="Crea un grupo y sus asignaturas asociadas atómicamente exigiendo cupo > 0, modalidad válida y asignaturas de planes vigentes.",
)
def crear_grupo(
    payload: GrupoCreate,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    data = academic_service.crear_grupo(
        db,
        nombre=payload.nombre,
        modalidad=payload.modalidad,
        cupo=payload.cupo,
        id_periodo=payload.id_periodo,
        id_nivel=payload.id_nivel,
        asignatura_ids=payload.asignatura_ids,
        estado=payload.estado,
    )
    return ok_response([data])


@router.get(
    "/grupos",
    tags=["Oferta de Grupos y Horarios"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Listar grupos académicos",
)
def listar_grupos(
    id_periodo: Optional[int] = Query(default=None),
    id_nivel: Optional[int] = Query(default=None),
    estado: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
):
    return ok_response(
        academic_service.listar_grupos(
            db, id_periodo=id_periodo, id_nivel=id_nivel, estado=estado
        )
    )


@router.get(
    "/grupos/{id_grupo}",
    tags=["Oferta de Grupos y Horarios"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Obtener grupo por ID",
)
def obtener_grupo(
    id_grupo: int,
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
):
    return ok_response([academic_service.obtener_grupo(db, id_grupo)])


@router.put(
    "/grupos/{id_grupo}",
    tags=["Oferta de Grupos y Horarios"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Actualizar grupo académico",
)
def actualizar_grupo(
    id_grupo: int,
    payload: GrupoUpdate,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    data = academic_service.actualizar_grupo(
        db,
        id_grupo,
        nombre=payload.nombre,
        modalidad=payload.modalidad,
        cupo=payload.cupo,
        estado=payload.estado,
    )
    return ok_response([data])


@router.post(
    "/grupos/{id_grupo}/asignaturas",
    tags=["Oferta de Grupos y Horarios"],
    status_code=status.HTTP_201_CREATED,
    response_model=ResponseRest[Dict[str, Any]],
    summary="Asociar asignatura vigente a grupo existente",
)
def agregar_asignatura_a_grupo(
    id_grupo: int,
    payload: GrupoAsignaturaAdd,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    data = academic_service.agregar_asignatura_a_grupo(
        db, id_grupo, payload.id_asignatura
    )
    return ok_response([data])


@router.post(
    "/asignaciones-docente",
    tags=["Oferta de Grupos y Horarios"],
    status_code=status.HTTP_201_CREATED,
    response_model=ResponseRest[Dict[str, Any]],
    summary="RF-014: Asignar docente a grupo-asignatura",
    description="Asigna un docente validando que se encuentre en estado ACTIVO.",
)
def asignar_docente(
    payload: AsignacionDocenteCreate,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    data = academic_service.asignar_docente(
        db, payload.id_grupo_asignatura, payload.id_docente
    )
    return ok_response([data])


@router.get(
    "/asignaciones-docente",
    tags=["Oferta de Grupos y Horarios"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Listar asignaciones docentes",
)
def listar_asignaciones_docente(
    id_grupo: Optional[int] = Query(default=None),
    id_docente: Optional[int] = Query(default=None),
    id_periodo: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
):
    return ok_response(
        academic_service.listar_asignaciones_docente(
            db, id_grupo=id_grupo, id_docente=id_docente, id_periodo=id_periodo
        )
    )


@router.delete(
    "/asignaciones-docente/{id_asignacion}",
    tags=["Oferta de Grupos y Horarios"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Eliminar asignación docente",
)
def eliminar_asignacion_docente(
    id_asignacion: int,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    return ok_response(
        [academic_service.eliminar_asignacion_docente(db, id_asignacion)]
    )


@router.post(
    "/espacios-fisicos",
    tags=["Oferta de Grupos y Horarios"],
    status_code=status.HTTP_201_CREATED,
    response_model=ResponseRest[Dict[str, Any]],
    summary="RF-015: Crear espacio físico",
)
def crear_espacio_fisico(
    payload: EspacioFisicoCreate,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    data = academic_service.crear_espacio_fisico(
        db, payload.nombre, payload.capacidad, payload.tipo
    )
    return ok_response([data])


@router.get(
    "/espacios-fisicos",
    tags=["Oferta de Grupos y Horarios"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Listar espacios físicos",
)
def listar_espacios_fisicos(
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
):
    return ok_response(academic_service.listar_espacios_fisicos(db))


@router.get(
    "/espacios-fisicos/{id_espacio}",
    tags=["Oferta de Grupos y Horarios"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Obtener espacio físico por ID",
)
def obtener_espacio_fisico(
    id_espacio: int,
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
):
    return ok_response([academic_service.obtener_espacio_fisico(db, id_espacio)])


@router.put(
    "/espacios-fisicos/{id_espacio}",
    tags=["Oferta de Grupos y Horarios"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Actualizar espacio físico",
)
def actualizar_espacio_fisico(
    id_espacio: int,
    payload: EspacioFisicoUpdate,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    data = academic_service.actualizar_espacio_fisico(
        db,
        id_espacio,
        nombre=payload.nombre,
        capacidad=payload.capacidad,
        tipo=payload.tipo,
    )
    return ok_response([data])


@router.delete(
    "/espacios-fisicos/{id_espacio}",
    tags=["Oferta de Grupos y Horarios"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Eliminar espacio físico",
)
def eliminar_espacio_fisico(
    id_espacio: int,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    return ok_response([academic_service.eliminar_espacio_fisico(db, id_espacio)])


@router.post(
    "/grupo-espacios",
    tags=["Oferta de Grupos y Horarios"],
    status_code=status.HTTP_201_CREATED,
    response_model=ResponseRest[Dict[str, Any]],
    summary="RF-015 (DA-02): Asignar espacio físico a un grupo",
    description="Asigna un espacio físico a un grupo rechazando cuando espacio.capacidad < grupo.cupo.",
)
def asignar_espacio_a_grupo(
    payload: GrupoEspacioCreate,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    data = academic_service.asignar_espacio_a_grupo(
        db, payload.id_grupo, payload.id_espacio
    )
    return ok_response([data])


@router.get(
    "/grupo-espacios",
    tags=["Oferta de Grupos y Horarios"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Listar asignaciones grupo-espacio",
)
def listar_grupo_espacios(
    id_grupo: Optional[int] = Query(default=None),
    id_espacio: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
):
    return ok_response(
        academic_service.listar_grupo_espacios(
            db, id_grupo=id_grupo, id_espacio=id_espacio
        )
    )


@router.delete(
    "/grupo-espacios/{id_grupo_espacio}",
    tags=["Oferta de Grupos y Horarios"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Desvincular espacio físico de grupo",
)
def eliminar_grupo_espacio(
    id_grupo_espacio: int,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    return ok_response([academic_service.eliminar_grupo_espacio(db, id_grupo_espacio)])


@router.post(
    "/horarios",
    tags=["Oferta de Grupos y Horarios"],
    status_code=status.HTTP_201_CREATED,
    response_model=ResponseRest[Dict[str, Any]],
    summary="RF-016 (DA-02): Registrar horario sin solapamientos",
    description="Valida hora_fin > hora_inicio, consistencia de grupo y cero solapamientos por docente, grupo y espacio físico en el mismo día y periodo.",
)
def registrar_horario(
    payload: HorarioCreate,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    data = academic_service.registrar_horario(
        db,
        dia=payload.dia,
        hora_inicio=payload.hora_inicio,
        hora_fin=payload.hora_fin,
        id_asignacion=payload.id_asignacion,
        id_grupo_espacio=payload.id_grupo_espacio,
    )
    return ok_response([data])


@router.get(
    "/horarios",
    tags=["Oferta de Grupos y Horarios"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Listar horarios",
)
def listar_horarios(
    id_periodo: Optional[int] = Query(default=None),
    id_grupo: Optional[int] = Query(default=None),
    id_docente: Optional[int] = Query(default=None),
    id_espacio: Optional[int] = Query(default=None),
    dia: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _: Usuario = Depends(get_current_user),
):
    return ok_response(
        academic_service.listar_horarios(
            db,
            id_periodo=id_periodo,
            id_grupo=id_grupo,
            id_docente=id_docente,
            id_espacio=id_espacio,
            dia=dia,
        )
    )


@router.put(
    "/horarios/{id_horario}",
    tags=["Oferta de Grupos y Horarios"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="RF-016 (DA-02): Actualizar horario",
)
def actualizar_horario(
    id_horario: int,
    payload: HorarioUpdate,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    data = academic_service.actualizar_horario(
        db,
        id_horario=id_horario,
        dia=payload.dia,
        hora_inicio=payload.hora_inicio,
        hora_fin=payload.hora_fin,
        id_asignacion=payload.id_asignacion,
        id_grupo_espacio=payload.id_grupo_espacio,
    )
    return ok_response([data])


@router.delete(
    "/horarios/{id_horario}",
    tags=["Oferta de Grupos y Horarios"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Eliminar horario",
)
def eliminar_horario(
    id_horario: int,
    db: Session = Depends(get_db),
    _: Usuario = Depends(COORDINADOR_O_ADMIN),
):
    return ok_response([academic_service.eliminar_horario(db, id_horario)])


# ---------------------------------------------------------------------------
# Tag: Calificaciones (RF-017)
# ---------------------------------------------------------------------------

@router.post(
    "/calificaciones",
    tags=["Calificaciones"],
    status_code=status.HTTP_201_CREATED,
    response_model=ResponseRest[Dict[str, Any]],
    summary="RF-017: Registrar o actualizar calificación",
    description="Registra calificaciones validando asignación del docente, escala permitida y ponderaciones en ParametroGeneral.",
)
def registrar_calificacion(
    payload: CalificacionCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(ROLES_CALIFICAR),
):
    data = academic_service.registrar_calificacion(
        db,
        id_matricula_asignatura=payload.id_matricula_asignatura,
        componentes=payload.componentes,
        current_user=current_user,
    )
    return ok_response([data])


@router.put(
    "/calificaciones/{id_matricula_asignatura}",
    tags=["Calificaciones"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="RF-017: Actualizar calificación por matrícula-asignatura",
)
def actualizar_calificacion(
    id_matricula_asignatura: int,
    payload: CalificacionUpdate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(ROLES_CALIFICAR),
):
    data = academic_service.registrar_calificacion(
        db,
        id_matricula_asignatura=id_matricula_asignatura,
        componentes=payload.componentes,
        current_user=current_user,
    )
    return ok_response([data])


@router.get(
    "/calificaciones",
    tags=["Calificaciones"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Listar calificaciones",
)
def listar_calificaciones(
    id_matricula_asignatura: Optional[int] = Query(default=None),
    id_grupo_asignatura: Optional[int] = Query(default=None),
    id_matricula: Optional[int] = Query(default=None),
    id_estudiante: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(ROLES_CONSULTA_ACADEMICA),
):
    return ok_response(
        academic_service.listar_calificaciones(
            db,
            current_user=current_user,
            id_matricula_asignatura=id_matricula_asignatura,
            id_grupo_asignatura=id_grupo_asignatura,
            id_matricula=id_matricula,
            id_estudiante=id_estudiante,
        )
    )


@router.get(
    "/calificaciones/{id_calificacion}",
    tags=["Calificaciones"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="Obtener calificación por ID",
)
def obtener_calificacion(
    id_calificacion: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(ROLES_CONSULTA_ACADEMICA),
):
    return ok_response(
        [academic_service.obtener_calificacion(db, id_calificacion, current_user)]
    )


# ---------------------------------------------------------------------------
# Tag: Certificados - API Externa (RF-021)
# ---------------------------------------------------------------------------

@router.get(
    "/certificados/consulta-academica",
    tags=["Certificados - API Externa"],
    response_model=ResponseRest[Dict[str, Any]],
    summary="RF-021: Consulta académica externa para emisión de certificados",
    description="Servicio web para sistemas externos autorizados (X-API-Key o Bearer). Consulta información del estudiante, periodo lectivo, asignaturas matriculadas y calificaciones.",
)
def consulta_academica_certificados(
    identificacion: str = Query(..., description="Identificación del estudiante"),
    periodo: str = Query(..., description="Nombre o ID del periodo lectivo"),
    db: Session = Depends(get_db),
    _: bool = Depends(verify_external_api_key),
):
    data = academic_service.consultar_academico_certificado(
        db, identificacion=identificacion, periodo=periodo
    )
    return ok_response([data])
