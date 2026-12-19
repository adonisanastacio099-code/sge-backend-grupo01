"""Lógica de negocio del módulo académico (Integrante 2 — SGE Backend T02.03).

Implementa las reglas de dominio y validadores DA-02 para:
- RF-010, RF-011, RF-012: Niveles, periodos, planes de estudio y asignaturas.
- RF-013, RF-014, RF-015, RF-016: Oferta de grupos, asignaciones docentes,
  espacios físicos y horarios sin solapamientos.
- RF-017: Registro y cálculo ponderado de calificaciones con control de docente.
- RF-021: Servicio web externo de consulta académica para certificados.
"""

from datetime import date, time
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.model.academic_models import (
    AsignacionDocente,
    Asignatura,
    Calificacion,
    EspacioFisico,
    Grupo,
    GrupoAsignatura,
    GrupoEspacio,
    Horario,
    NivelEducativo,
    PeriodoLectivo,
    PlanEstudio,
)
from app.model.config_models import Docente, Estudiante, ParametroGeneral, Usuario
from app.repository.academic_repository import (
    asignacion_docente_repository,
    asignatura_repository,
    calificacion_repository,
    espacio_repository,
    grupo_asignatura_repository,
    grupo_espacio_repository,
    grupo_repository,
    horario_repository,
    nivel_repository,
    periodo_repository,
    plan_repository,
)
from app.response.response_rest import SGEException


MODALIDADES_VALIDAS = {"PRESENCIAL", "VIRTUAL"}
ESTADOS_GRUPO_VALIDOS = {"ACTIVO", "INACTIVO", "CERRADO"}
DIAS_VALIDOS = {
    "LUNES",
    "MARTES",
    "MIERCOLES",
    "JUEVES",
    "VIERNES",
    "SABADO",
    "DOMINGO",
}


def _strip_accents(value: str) -> str:
    normalized = unicodedata.normalize("NFD", value)
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")


def _normalize_text(value: str) -> str:
    return _strip_accents(value.strip()).upper()


def _normalize_role(user: Usuario) -> str:
    perfil = getattr(user, "perfil", None)
    nombre = getattr(perfil, "nombre", "") if perfil is not None else ""
    return _strip_accents(nombre.strip()).lower()


def _require_non_empty(value: Optional[str], field: str, label: str) -> str:
    if value is None or not value.strip():
        raise SGEException(
            400,
            400,
            f"El campo '{label}' es obligatorio y no puede estar vacío",
            field,
        )
    return value.strip()


def _normalize_dia(dia: str) -> str:
    dia_norm = _normalize_text(_require_non_empty(dia, "dia", "día"))
    if dia_norm not in DIAS_VALIDOS:
        raise SGEException(
            400,
            400,
            f"Día inválido '{dia}'. Valores permitidos: {', '.join(sorted(DIAS_VALIDOS))}",
            "dia",
        )
    return dia_norm


def _get_parametro(db: Session, clave: str) -> Optional[str]:
    param = (
        db.query(ParametroGeneral)
        .filter(func.upper(ParametroGeneral.clave) == clave.upper())
        .first()
    )
    return param.valor if param is not None else None


# ---------------------------------------------------------------------------
# Serializadores de dominio
# ---------------------------------------------------------------------------

def _serialize_nivel(nivel: NivelEducativo) -> Dict[str, Any]:
    return {
        "id_nivel": nivel.id_nivel,
        "nombre": nivel.nombre,
    }


def _serialize_periodo(periodo: PeriodoLectivo) -> Dict[str, Any]:
    return {
        "id_periodo": periodo.id_periodo,
        "nombre": periodo.nombre,
        "fecha_inicio": periodo.fecha_inicio.isoformat(),
        "fecha_fin": periodo.fecha_fin.isoformat(),
    }


def _serialize_plan(plan: PlanEstudio) -> Dict[str, Any]:
    return {
        "id_plan": plan.id_plan,
        "nombre": plan.nombre,
        "descripcion": plan.descripcion,
        "vigente": plan.vigente,
        "id_nivel": plan.id_nivel,
        "nivel_nombre": plan.nivel.nombre if plan.nivel is not None else None,
    }


def _serialize_asignatura(asignatura: Asignatura) -> Dict[str, Any]:
    plan = asignatura.plan
    nivel = plan.nivel if plan is not None else None
    return {
        "id_asignatura": asignatura.id_asignatura,
        "codigo": asignatura.codigo,
        "nombre": asignatura.nombre,
        "descripcion": asignatura.descripcion,
        "id_plan": asignatura.id_plan,
        "plan_nombre": plan.nombre if plan is not None else None,
        "plan_vigente": plan.vigente if plan is not None else None,
        "id_nivel": plan.id_nivel if plan is not None else None,
        "nivel_nombre": nivel.nombre if nivel is not None else None,
    }


def _serialize_grupo(grupo: Grupo) -> Dict[str, Any]:
    return {
        "id_grupo": grupo.id_grupo,
        "nombre": grupo.nombre,
        "modalidad": grupo.modalidad,
        "cupo": grupo.cupo,
        "estado": grupo.estado,
        "id_periodo": grupo.id_periodo,
        "periodo_nombre": grupo.periodo.nombre if grupo.periodo is not None else None,
        "id_nivel": grupo.id_nivel,
        "nivel_nombre": grupo.nivel.nombre if grupo.nivel is not None else None,
        "asignaturas": [
            {
                "id_grupo_asignatura": ga.id_grupo_asignatura,
                "id_asignatura": ga.id_asignatura,
                "codigo": ga.asignatura.codigo if ga.asignatura is not None else None,
                "nombre": ga.asignatura.nombre if ga.asignatura is not None else None,
            }
            for ga in (grupo.asignaturas or [])
        ],
        "espacios": [
            {
                "id_grupo_espacio": ge.id_grupo_espacio,
                "id_espacio": ge.id_espacio,
                "nombre": ge.espacio.nombre if ge.espacio is not None else None,
                "capacidad": ge.espacio.capacidad if ge.espacio is not None else None,
                "tipo": ge.espacio.tipo if ge.espacio is not None else None,
            }
            for ge in (grupo.espacios or [])
        ],
    }


def _serialize_asignacion(
    asignacion: AsignacionDocente, docente: Optional[Docente] = None
) -> Dict[str, Any]:
    ga = asignacion.grupo_asignatura
    grupo = ga.grupo if ga is not None else None
    asig = ga.asignatura if ga is not None else None
    return {
        "id_asignacion": asignacion.id_asignacion,
        "id_grupo_asignatura": asignacion.id_grupo_asignatura,
        "id_docente": asignacion.id_docente,
        "docente_nombre": (
            f"{docente.nombres} {docente.apellidos}" if docente is not None else None
        ),
        "docente_estado": docente.estado if docente is not None else None,
        "id_grupo": grupo.id_grupo if grupo is not None else None,
        "grupo_nombre": grupo.nombre if grupo is not None else None,
        "id_asignatura": asig.id_asignatura if asig is not None else None,
        "asignatura_codigo": asig.codigo if asig is not None else None,
        "asignatura_nombre": asig.nombre if asig is not None else None,
    }


def _serialize_espacio(espacio: EspacioFisico) -> Dict[str, Any]:
    return {
        "id_espacio": espacio.id_espacio,
        "nombre": espacio.nombre,
        "capacidad": espacio.capacidad,
        "tipo": espacio.tipo,
    }


def _serialize_grupo_espacio(ge: GrupoEspacio) -> Dict[str, Any]:
    return {
        "id_grupo_espacio": ge.id_grupo_espacio,
        "id_grupo": ge.id_grupo,
        "grupo_nombre": ge.grupo.nombre if ge.grupo is not None else None,
        "grupo_cupo": ge.grupo.cupo if ge.grupo is not None else None,
        "id_espacio": ge.id_espacio,
        "espacio_nombre": ge.espacio.nombre if ge.espacio is not None else None,
        "espacio_capacidad": ge.espacio.capacidad if ge.espacio is not None else None,
    }


def _serialize_horario(
    horario: Horario, docente: Optional[Docente] = None
) -> Dict[str, Any]:
    asig_doc = horario.asignacion
    ga = asig_doc.grupo_asignatura if asig_doc is not None else None
    grupo = ga.grupo if ga is not None else None
    asignatura = ga.asignatura if ga is not None else None
    ge = horario.grupo_espacio
    espacio = ge.espacio if ge is not None else None
    return {
        "id_horario": horario.id_horario,
        "dia": horario.dia,
        "hora_inicio": horario.hora_inicio.strftime("%H:%M:%S"),
        "hora_fin": horario.hora_fin.strftime("%H:%M:%S"),
        "id_asignacion": horario.id_asignacion,
        "id_grupo_espacio": horario.id_grupo_espacio,
        "id_periodo": grupo.id_periodo if grupo is not None else None,
        "id_grupo": grupo.id_grupo if grupo is not None else None,
        "grupo_nombre": grupo.nombre if grupo is not None else None,
        "id_asignatura": asignatura.id_asignatura if asignatura is not None else None,
        "asignatura_codigo": asignatura.codigo if asignatura is not None else None,
        "asignatura_nombre": asignatura.nombre if asignatura is not None else None,
        "id_docente": asig_doc.id_docente if asig_doc is not None else None,
        "docente_nombre": (
            f"{docente.nombres} {docente.apellidos}" if docente is not None else None
        ),
        "id_espacio": espacio.id_espacio if espacio is not None else None,
        "espacio_nombre": espacio.nombre if espacio is not None else None,
    }


def _serialize_calificacion(
    calificacion: Calificacion,
    escala_min: Optional[float] = None,
    escala_max: Optional[float] = None,
    observacion: Optional[str] = None,
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "id_calificacion": calificacion.id_calificacion,
        "id_matricula_asignatura": calificacion.id_matricula_asignatura,
        "componentes": calificacion.componentes,
        "ponderaciones": calificacion.ponderaciones,
        "nota_final": (
            float(calificacion.nota_final)
            if calificacion.nota_final is not None
            else None
        ),
        "nota_calculada": calificacion.nota_final is not None,
    }
    if escala_min is not None:
        payload["escala_min"] = escala_min
    if escala_max is not None:
        payload["escala_max"] = escala_max
    if observacion is not None:
        payload["observacion"] = observacion
    return payload


# ---------------------------------------------------------------------------
# RF-010..012: Niveles Educativos, Periodos Lectivos, Planes y Asignaturas
# ---------------------------------------------------------------------------

def crear_nivel(db: Session, nombre: str) -> Dict[str, Any]:
    nombre_clean = _require_non_empty(nombre, "nombre", "nombre")
    if nivel_repository.find_by_nombre(db, nombre_clean) is not None:
        raise SGEException(
            409,
            409,
            f"Ya existe un nivel educativo con el nombre '{nombre_clean}'",
            "nombre",
        )
    nivel = NivelEducativo(nombre=nombre_clean)
    nivel_repository.save(db, nivel)
    return _serialize_nivel(nivel)


def listar_niveles(db: Session) -> List[Dict[str, Any]]:
    return [_serialize_nivel(n) for n in nivel_repository.find_all(db)]


def obtener_nivel(db: Session, id_nivel: int) -> Dict[str, Any]:
    nivel = nivel_repository.find_by_id(db, id_nivel)
    if nivel is None:
        raise SGEException(404, 404, "Nivel educativo no encontrado", "id_nivel")
    return _serialize_nivel(nivel)


def actualizar_nivel(db: Session, id_nivel: int, nombre: str) -> Dict[str, Any]:
    nivel = nivel_repository.find_by_id(db, id_nivel)
    if nivel is None:
        raise SGEException(404, 404, "Nivel educativo no encontrado", "id_nivel")
    nombre_clean = _require_non_empty(nombre, "nombre", "nombre")
    existente = nivel_repository.find_by_nombre(db, nombre_clean)
    if existente is not None and existente.id_nivel != id_nivel:
        raise SGEException(
            409,
            409,
            f"Ya existe un nivel educativo con el nombre '{nombre_clean}'",
            "nombre",
        )
    nivel.nombre = nombre_clean
    nivel_repository.save(db, nivel)
    return _serialize_nivel(nivel)


def eliminar_nivel(db: Session, id_nivel: int) -> Dict[str, Any]:
    nivel = nivel_repository.find_by_id(db, id_nivel)
    if nivel is None:
        raise SGEException(404, 404, "Nivel educativo no encontrado", "id_nivel")
    if nivel.planes or nivel.grupos:
        raise SGEException(
            409,
            409,
            "No se puede eliminar el nivel educativo porque posee planes o grupos asociados",
            "id_nivel",
        )
    try:
        nivel_repository.delete(db, nivel)
    except IntegrityError:
        db.rollback()
        raise SGEException(
            409,
            409,
            "No se puede eliminar el nivel educativo porque está referenciado por otros registros",
            "id_nivel",
        )
    return {"id_nivel": id_nivel, "eliminado": True}


def crear_periodo(
    db: Session, nombre: str, fecha_inicio: date, fecha_fin: date
) -> Dict[str, Any]:
    nombre_clean = _require_non_empty(nombre, "nombre", "nombre")
    if fecha_fin <= fecha_inicio:
        raise SGEException(
            400,
            400,
            "La fecha de fin debe ser posterior a la fecha de inicio",
            "fecha_fin",
        )
    if periodo_repository.find_by_nombre(db, nombre_clean) is not None:
        raise SGEException(
            409,
            409,
            f"Ya existe un periodo lectivo con el nombre '{nombre_clean}'",
            "nombre",
        )
    periodo = PeriodoLectivo(
        nombre=nombre_clean,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
    )
    periodo_repository.save(db, periodo)
    return _serialize_periodo(periodo)


def listar_periodos(db: Session) -> List[Dict[str, Any]]:
    return [_serialize_periodo(p) for p in periodo_repository.find_all(db)]


def obtener_periodo(db: Session, id_periodo: int) -> Dict[str, Any]:
    periodo = periodo_repository.find_by_id(db, id_periodo)
    if periodo is None:
        raise SGEException(404, 404, "Periodo lectivo no encontrado", "id_periodo")
    return _serialize_periodo(periodo)


def actualizar_periodo(
    db: Session,
    id_periodo: int,
    nombre: Optional[str] = None,
    fecha_inicio: Optional[date] = None,
    fecha_fin: Optional[date] = None,
) -> Dict[str, Any]:
    periodo = periodo_repository.find_by_id(db, id_periodo)
    if periodo is None:
        raise SGEException(404, 404, "Periodo lectivo no encontrado", "id_periodo")

    nuevo_nombre = (
        _require_non_empty(nombre, "nombre", "nombre")
        if nombre is not None
        else periodo.nombre
    )
    nueva_inicio = fecha_inicio if fecha_inicio is not None else periodo.fecha_inicio
    nueva_fin = fecha_fin if fecha_fin is not None else periodo.fecha_fin

    if nueva_fin <= nueva_inicio:
        raise SGEException(
            400,
            400,
            "La fecha de fin debe ser posterior a la fecha de inicio",
            "fecha_fin",
        )

    existente = periodo_repository.find_by_nombre(db, nuevo_nombre)
    if existente is not None and existente.id_periodo != id_periodo:
        raise SGEException(
            409,
            409,
            f"Ya existe un periodo lectivo con el nombre '{nuevo_nombre}'",
            "nombre",
        )

    periodo.nombre = nuevo_nombre
    periodo.fecha_inicio = nueva_inicio
    periodo.fecha_fin = nueva_fin
    periodo_repository.save(db, periodo)
    return _serialize_periodo(periodo)


def eliminar_periodo(db: Session, id_periodo: int) -> Dict[str, Any]:
    periodo = periodo_repository.find_by_id(db, id_periodo)
    if periodo is None:
        raise SGEException(404, 404, "Periodo lectivo no encontrado", "id_periodo")
    if periodo.grupos:
        raise SGEException(
            409,
            409,
            "No se puede eliminar el periodo lectivo porque tiene grupos asociados",
            "id_periodo",
        )
    try:
        periodo_repository.delete(db, periodo)
    except IntegrityError:
        db.rollback()
        raise SGEException(
            409,
            409,
            "No se puede eliminar el periodo lectivo porque está referenciado por otros registros",
            "id_periodo",
        )
    return {"id_periodo": id_periodo, "eliminado": True}


def crear_plan_estudio(
    db: Session,
    nombre: str,
    id_nivel: int,
    descripcion: Optional[str] = None,
    vigente: bool = True,
) -> Dict[str, Any]:
    nombre_clean = _require_non_empty(nombre, "nombre", "nombre")
    nivel = nivel_repository.find_by_id(db, id_nivel)
    if nivel is None:
        raise SGEException(404, 404, "Nivel educativo no encontrado", "id_nivel")
    plan = PlanEstudio(
        nombre=nombre_clean,
        descripcion=descripcion.strip() if descripcion else None,
        vigente=vigente,
        id_nivel=id_nivel,
    )
    plan_repository.save(db, plan)
    db.refresh(plan)
    return _serialize_plan(plan)


def listar_planes_estudio(
    db: Session,
    id_nivel: Optional[int] = None,
    vigente: Optional[bool] = None,
) -> List[Dict[str, Any]]:
    planes = plan_repository.find_filtered(db, id_nivel=id_nivel, vigente=vigente)
    return [_serialize_plan(p) for p in planes]


def obtener_plan_estudio(db: Session, id_plan: int) -> Dict[str, Any]:
    plan = plan_repository.find_by_id(db, id_plan)
    if plan is None:
        raise SGEException(404, 404, "Plan de estudio no encontrado", "id_plan")
    return _serialize_plan(plan)


def actualizar_plan_estudio(
    db: Session,
    id_plan: int,
    nombre: Optional[str] = None,
    descripcion: Optional[str] = None,
    vigente: Optional[bool] = None,
    id_nivel: Optional[int] = None,
) -> Dict[str, Any]:
    plan = plan_repository.find_by_id(db, id_plan)
    if plan is None:
        raise SGEException(404, 404, "Plan de estudio no encontrado", "id_plan")
    if nombre is not None:
        plan.nombre = _require_non_empty(nombre, "nombre", "nombre")
    if descripcion is not None:
        plan.descripcion = descripcion.strip() or None
    if vigente is not None:
        plan.vigente = vigente
    if id_nivel is not None:
        if nivel_repository.find_by_id(db, id_nivel) is None:
            raise SGEException(404, 404, "Nivel educativo no encontrado", "id_nivel")
        plan.id_nivel = id_nivel
    plan_repository.save(db, plan)
    db.refresh(plan)
    return _serialize_plan(plan)


def eliminar_plan_estudio(db: Session, id_plan: int) -> Dict[str, Any]:
    plan = plan_repository.find_by_id(db, id_plan)
    if plan is None:
        raise SGEException(404, 404, "Plan de estudio no encontrado", "id_plan")
    if plan.asignaturas:
        raise SGEException(
            409,
            409,
            "No se puede eliminar el plan de estudio porque tiene asignaturas asociadas",
            "id_plan",
        )
    try:
        plan_repository.delete(db, plan)
    except IntegrityError:
        db.rollback()
        raise SGEException(
            409,
            409,
            "No se puede eliminar el plan de estudio porque está referenciado por otros registros",
            "id_plan",
        )
    return {"id_plan": id_plan, "eliminado": True}


def crear_asignatura(
    db: Session,
    codigo: str,
    nombre: str,
    id_plan: int,
    descripcion: Optional[str] = None,
) -> Dict[str, Any]:
    """RF-010: Registra asignatura validando campos obligatorios, plan/nivel y código único."""
    codigo_clean = _require_non_empty(codigo, "codigo", "código")
    nombre_clean = _require_non_empty(nombre, "nombre", "nombre")

    plan = plan_repository.find_by_id(db, id_plan)
    if plan is None:
        raise SGEException(404, 404, "Plan de estudio no encontrado", "id_plan")
    if nivel_repository.find_by_id(db, plan.id_nivel) is None:
        raise SGEException(
            404, 404, "El nivel educativo del plan de estudio no existe", "id_plan"
        )

    if asignatura_repository.find_by_codigo(db, codigo_clean) is not None:
        raise SGEException(
            409,
            409,
            f"Ya existe una asignatura registrada con el código '{codigo_clean}'",
            "codigo",
        )

    asignatura = Asignatura(
        codigo=codigo_clean,
        nombre=nombre_clean,
        descripcion=descripcion.strip() if descripcion else None,
        id_plan=id_plan,
    )
    asignatura_repository.save(db, asignatura)
    db.refresh(asignatura)
    return _serialize_asignatura(asignatura)


def buscar_asignaturas(
    db: Session,
    nombre: Optional[str] = None,
    codigo: Optional[str] = None,
    id_nivel: Optional[int] = None,
    id_plan: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """RF-012: Busca asignaturas por nombre, código, nivel educativo o plan."""
    items = asignatura_repository.search(
        db,
        nombre=nombre,
        codigo=codigo,
        id_nivel=id_nivel,
        id_plan=id_plan,
    )
    return [_serialize_asignatura(a) for a in items]


def obtener_asignatura(db: Session, id_asignatura: int) -> Dict[str, Any]:
    asignatura = asignatura_repository.find_by_id(db, id_asignatura)
    if asignatura is None:
        raise SGEException(404, 404, "Asignatura no encontrada", "id_asignatura")
    return _serialize_asignatura(asignatura)


def actualizar_asignatura(
    db: Session,
    id_asignatura: int,
    codigo: Optional[str] = None,
    nombre: Optional[str] = None,
    descripcion: Optional[str] = None,
    id_plan: Optional[int] = None,
) -> Dict[str, Any]:
    """RF-011: Modifica asignatura bloqueando cambio de código si pertenece a un grupo ACTIVO."""
    asignatura = asignatura_repository.find_by_id(db, id_asignatura)
    if asignatura is None:
        raise SGEException(404, 404, "Asignatura no encontrada", "id_asignatura")

    if codigo is not None:
        codigo_clean = _require_non_empty(codigo, "codigo", "código")
        if codigo_clean != asignatura.codigo.strip():
            if asignatura_repository.has_active_grupo(db, id_asignatura):
                raise SGEException(
                    409,
                    409,
                    "No se permite modificar el código de una asignatura vinculada a un grupo activo",
                    "codigo",
                )
            existente = asignatura_repository.find_by_codigo(db, codigo_clean)
            if existente is not None and existente.id_asignatura != id_asignatura:
                raise SGEException(
                    409,
                    409,
                    f"Ya existe una asignatura registrada con el código '{codigo_clean}'",
                    "codigo",
                )
            asignatura.codigo = codigo_clean

    if nombre is not None:
        asignatura.nombre = _require_non_empty(nombre, "nombre", "nombre")

    if descripcion is not None:
        asignatura.descripcion = descripcion.strip() or None

    if id_plan is not None:
        plan = plan_repository.find_by_id(db, id_plan)
        if plan is None:
            raise SGEException(404, 404, "Plan de estudio no encontrado", "id_plan")
        asignatura.id_plan = id_plan

    asignatura_repository.save(db, asignatura)
    db.refresh(asignatura)
    return _serialize_asignatura(asignatura)


def eliminar_asignatura(db: Session, id_asignatura: int) -> Dict[str, Any]:
    asignatura = asignatura_repository.find_by_id(db, id_asignatura)
    if asignatura is None:
        raise SGEException(404, 404, "Asignatura no encontrada", "id_asignatura")
    if asignatura_repository.has_any_grupo(db, id_asignatura):
        raise SGEException(
            409,
            409,
            "No se puede eliminar la asignatura porque está vinculada a uno o más grupos",
            "id_asignatura",
        )
    try:
        asignatura_repository.delete(db, asignatura)
    except IntegrityError:
        db.rollback()
        raise SGEException(
            409,
            409,
            "No se puede eliminar la asignatura porque está referenciada por otros registros",
            "id_asignatura",
        )
    return {"id_asignatura": id_asignatura, "eliminado": True}


# ---------------------------------------------------------------------------
# RF-013, RF-014, RF-015, RF-016: Oferta de Grupos y Horarios (DA-02)
# ---------------------------------------------------------------------------

def crear_grupo(
    db: Session,
    nombre: str,
    modalidad: str,
    cupo: int,
    id_periodo: int,
    id_nivel: int,
    asignatura_ids: List[int],
    estado: str = "ACTIVO",
) -> Dict[str, Any]:
    """RF-013: Crea grupo y sus GrupoAsignatura atómicamente exigiendo planes vigentes."""
    nombre_clean = _require_non_empty(nombre, "nombre", "nombre")
    modalidad_norm = _normalize_text(
        _require_non_empty(modalidad, "modalidad", "modalidad")
    )
    if modalidad_norm not in MODALIDADES_VALIDAS:
        raise SGEException(
            400,
            400,
            "La modalidad del grupo debe ser 'PRESENCIAL' o 'VIRTUAL'",
            "modalidad",
        )

    if cupo is None or cupo <= 0:
        raise SGEException(
            400,
            400,
            "El cupo del grupo debe ser un número entero mayor a 0",
            "cupo",
        )

    estado_norm = _normalize_text(estado or "ACTIVO")
    if estado_norm not in ESTADOS_GRUPO_VALIDOS:
        raise SGEException(
            400,
            400,
            f"Estado inválido '{estado}'. Valores permitidos: {', '.join(sorted(ESTADOS_GRUPO_VALIDOS))}",
            "estado",
        )

    if periodo_repository.find_by_id(db, id_periodo) is None:
        raise SGEException(404, 404, "Periodo lectivo no encontrado", "id_periodo")

    if nivel_repository.find_by_id(db, id_nivel) is None:
        raise SGEException(404, 404, "Nivel educativo no encontrado", "id_nivel")

    if not asignatura_ids:
        raise SGEException(
            400,
            400,
            "Debe incluir al menos una asignatura perteneciente a un plan de estudio vigente",
            "asignatura_ids",
        )

    unique_ids = list(dict.fromkeys(asignatura_ids))
    asignaturas = asignatura_repository.find_by_ids(db, unique_ids)
    found_map = {a.id_asignatura: a for a in asignaturas}

    missing = [aid for aid in unique_ids if aid not in found_map]
    if missing:
        raise SGEException(
            404,
            404,
            f"No se encontraron las asignaturas solicitadas: {missing}",
            "asignatura_ids",
        )

    for aid in unique_ids:
        asig = found_map[aid]
        if asig.plan is None or not asig.plan.vigente:
            raise SGEException(
                400,
                400,
                f"La asignatura '{asig.codigo}' ({asig.nombre}) no pertenece a un plan de estudio vigente",
                "asignatura_ids",
            )

    try:
        grupo = Grupo(
            nombre=nombre_clean,
            modalidad=modalidad_norm,
            cupo=cupo,
            estado=estado_norm,
            id_periodo=id_periodo,
            id_nivel=id_nivel,
        )
        db.add(grupo)
        db.flush()

        for aid in unique_ids:
            db.add(GrupoAsignatura(id_grupo=grupo.id_grupo, id_asignatura=aid))

        db.commit()
    except Exception:
        db.rollback()
        raise

    grupo_full = grupo_repository.find_with_relations(db, grupo.id_grupo)
    return _serialize_grupo(grupo_full)


def listar_grupos(
    db: Session,
    id_periodo: Optional[int] = None,
    id_nivel: Optional[int] = None,
    estado: Optional[str] = None,
) -> List[Dict[str, Any]]:
    grupos = grupo_repository.find_filtered(
        db, id_periodo=id_periodo, id_nivel=id_nivel, estado=estado
    )
    return [_serialize_grupo(g) for g in grupos]


def obtener_grupo(db: Session, id_grupo: int) -> Dict[str, Any]:
    grupo = grupo_repository.find_with_relations(db, id_grupo)
    if grupo is None:
        raise SGEException(404, 404, "Grupo no encontrado", "id_grupo")
    return _serialize_grupo(grupo)


def actualizar_grupo(
    db: Session,
    id_grupo: int,
    nombre: Optional[str] = None,
    modalidad: Optional[str] = None,
    cupo: Optional[int] = None,
    estado: Optional[str] = None,
) -> Dict[str, Any]:
    grupo = grupo_repository.find_with_relations(db, id_grupo)
    if grupo is None:
        raise SGEException(404, 404, "Grupo no encontrado", "id_grupo")

    if nombre is not None:
        grupo.nombre = _require_non_empty(nombre, "nombre", "nombre")

    if modalidad is not None:
        modalidad_norm = _normalize_text(
            _require_non_empty(modalidad, "modalidad", "modalidad")
        )
        if modalidad_norm not in MODALIDADES_VALIDAS:
            raise SGEException(
                400,
                400,
                "La modalidad del grupo debe ser 'PRESENCIAL' o 'VIRTUAL'",
                "modalidad",
            )
        grupo.modalidad = modalidad_norm

    if cupo is not None:
        if cupo <= 0:
            raise SGEException(
                400,
                400,
                "El cupo del grupo debe ser un número entero mayor a 0",
                "cupo",
            )
        for ge in grupo.espacios or []:
            if ge.espacio is not None and ge.espacio.capacidad < cupo:
                raise SGEException(
                    400,
                    400,
                    f"El nuevo cupo ({cupo}) supera la capacidad del espacio asignado '{ge.espacio.nombre}' ({ge.espacio.capacidad})",
                    "cupo",
                )
        grupo.cupo = cupo

    if estado is not None:
        estado_norm = _normalize_text(_require_non_empty(estado, "estado", "estado"))
        if estado_norm not in ESTADOS_GRUPO_VALIDOS:
            raise SGEException(
                400,
                400,
                f"Estado inválido '{estado}'. Valores permitidos: {', '.join(sorted(ESTADOS_GRUPO_VALIDOS))}",
                "estado",
            )
        grupo.estado = estado_norm

    grupo_repository.save(db, grupo)
    grupo_full = grupo_repository.find_with_relations(db, id_grupo)
    return _serialize_grupo(grupo_full)


def agregar_asignatura_a_grupo(
    db: Session, id_grupo: int, id_asignatura: int
) -> Dict[str, Any]:
    grupo = grupo_repository.find_by_id(db, id_grupo)
    if grupo is None:
        raise SGEException(404, 404, "Grupo no encontrado", "id_grupo")

    asignatura = asignatura_repository.find_by_id(db, id_asignatura)
    if asignatura is None:
        raise SGEException(404, 404, "Asignatura no encontrada", "id_asignatura")

    if asignatura.plan is None or not asignatura.plan.vigente:
        raise SGEException(
            400,
            400,
            f"La asignatura '{asignatura.codigo}' no pertenece a un plan de estudio vigente",
            "id_asignatura",
        )

    existente = grupo_asignatura_repository.find_by_grupo_and_asignatura(
        db, id_grupo, id_asignatura
    )
    if existente is not None:
        raise SGEException(
            409,
            409,
            "La asignatura ya se encuentra asociada a este grupo",
            "id_asignatura",
        )

    ga = GrupoAsignatura(id_grupo=id_grupo, id_asignatura=id_asignatura)
    grupo_asignatura_repository.save(db, ga)
    grupo_full = grupo_repository.find_with_relations(db, id_grupo)
    return _serialize_grupo(grupo_full)


def asignar_docente(
    db: Session, id_grupo_asignatura: int, id_docente: int
) -> Dict[str, Any]:
    """RF-014: Asigna un docente ACTIVO a una asignatura de un grupo."""
    ga = grupo_asignatura_repository.find_by_id(db, id_grupo_asignatura)
    if ga is None:
        raise SGEException(
            404, 404, "Grupo-Asignatura no encontrado", "id_grupo_asignatura"
        )

    docente = db.query(Docente).filter(Docente.id_docente == id_docente).first()
    if docente is None:
        raise SGEException(404, 404, "Docente no encontrado", "id_docente")

    if (docente.estado or "").strip().upper() != "ACTIVO":
        raise SGEException(
            400,
            400,
            f"No se puede asignar al docente '{docente.nombres} {docente.apellidos}' porque su estado es '{docente.estado}' (debe ser ACTIVO)",
            "id_docente",
        )

    existente = asignacion_docente_repository.find_by_grupo_asignatura_and_docente(
        db, id_grupo_asignatura, id_docente
    )
    if existente is not None:
        raise SGEException(
            409,
            409,
            "El docente ya se encuentra asignado a esta asignatura del grupo",
            "id_docente",
        )

    asignacion = AsignacionDocente(
        id_grupo_asignatura=id_grupo_asignatura,
        id_docente=id_docente,
    )
    asignacion_docente_repository.save(db, asignacion)
    asignacion_full = asignacion_docente_repository.find_with_relations(
        db, asignacion.id_asignacion
    )
    return _serialize_asignacion(asignacion_full, docente)


def listar_asignaciones_docente(
    db: Session,
    id_grupo: Optional[int] = None,
    id_docente: Optional[int] = None,
    id_periodo: Optional[int] = None,
) -> List[Dict[str, Any]]:
    asignaciones = asignacion_docente_repository.find_filtered(
        db, id_grupo=id_grupo, id_docente=id_docente, id_periodo=id_periodo
    )
    docente_ids = list({a.id_docente for a in asignaciones})
    docentes_map = {}
    if docente_ids:
        docentes = db.query(Docente).filter(Docente.id_docente.in_(docente_ids)).all()
        docentes_map = {d.id_docente: d for d in docentes}
    return [
        _serialize_asignacion(a, docentes_map.get(a.id_docente))
        for a in asignaciones
    ]


def eliminar_asignacion_docente(db: Session, id_asignacion: int) -> Dict[str, Any]:
    asignacion = asignacion_docente_repository.find_by_id(db, id_asignacion)
    if asignacion is None:
        raise SGEException(
            404, 404, "Asignación docente no encontrada", "id_asignacion"
        )
    if asignacion.horarios:
        raise SGEException(
            409,
            409,
            "No se puede eliminar la asignación docente porque tiene horarios registrados",
            "id_asignacion",
        )
    asignacion_docente_repository.delete(db, asignacion)
    return {"id_asignacion": id_asignacion, "eliminado": True}


def crear_espacio_fisico(
    db: Session, nombre: str, capacidad: int, tipo: str
) -> Dict[str, Any]:
    """RF-015: Registra espacio físico validando nombre único y capacidad > 0."""
    nombre_clean = _require_non_empty(nombre, "nombre", "nombre")
    tipo_clean = _require_non_empty(tipo, "tipo", "tipo")
    if capacidad is None or capacidad <= 0:
        raise SGEException(
            400,
            400,
            "La capacidad del espacio físico debe ser mayor a 0",
            "capacidad",
        )
    if espacio_repository.find_by_nombre(db, nombre_clean) is not None:
        raise SGEException(
            409,
            409,
            f"Ya existe un espacio físico con el nombre '{nombre_clean}'",
            "nombre",
        )
    espacio = EspacioFisico(nombre=nombre_clean, capacidad=capacidad, tipo=tipo_clean)
    espacio_repository.save(db, espacio)
    return _serialize_espacio(espacio)


def listar_espacios_fisicos(db: Session) -> List[Dict[str, Any]]:
    return [_serialize_espacio(e) for e in espacio_repository.find_all(db)]


def obtener_espacio_fisico(db: Session, id_espacio: int) -> Dict[str, Any]:
    espacio = espacio_repository.find_by_id(db, id_espacio)
    if espacio is None:
        raise SGEException(404, 404, "Espacio físico no encontrado", "id_espacio")
    return _serialize_espacio(espacio)


def actualizar_espacio_fisico(
    db: Session,
    id_espacio: int,
    nombre: Optional[str] = None,
    capacidad: Optional[int] = None,
    tipo: Optional[str] = None,
) -> Dict[str, Any]:
    espacio = espacio_repository.find_by_id(db, id_espacio)
    if espacio is None:
        raise SGEException(404, 404, "Espacio físico no encontrado", "id_espacio")

    if nombre is not None:
        nombre_clean = _require_non_empty(nombre, "nombre", "nombre")
        existente = espacio_repository.find_by_nombre(db, nombre_clean)
        if existente is not None and existente.id_espacio != id_espacio:
            raise SGEException(
                409,
                409,
                f"Ya existe un espacio físico con el nombre '{nombre_clean}'",
                "nombre",
            )
        espacio.nombre = nombre_clean

    if capacidad is not None:
        if capacidad <= 0:
            raise SGEException(
                400,
                400,
                "La capacidad del espacio físico debe ser mayor a 0",
                "capacidad",
            )
        for ge in espacio.grupos_espacio or []:
            if ge.grupo is not None and capacidad < ge.grupo.cupo:
                raise SGEException(
                    400,
                    400,
                    f"La nueva capacidad ({capacidad}) es menor al cupo del grupo asignado '{ge.grupo.nombre}' ({ge.grupo.cupo})",
                    "capacidad",
                )
        espacio.capacidad = capacidad

    if tipo is not None:
        espacio.tipo = _require_non_empty(tipo, "tipo", "tipo")

    espacio_repository.save(db, espacio)
    return _serialize_espacio(espacio)


def eliminar_espacio_fisico(db: Session, id_espacio: int) -> Dict[str, Any]:
    espacio = espacio_repository.find_by_id(db, id_espacio)
    if espacio is None:
        raise SGEException(404, 404, "Espacio físico no encontrado", "id_espacio")
    if espacio.grupos_espacio:
        raise SGEException(
            409,
            409,
            "No se puede eliminar el espacio físico porque está asignado a uno o más grupos",
            "id_espacio",
        )
    espacio_repository.delete(db, espacio)
    return {"id_espacio": id_espacio, "eliminado": True}


def asignar_espacio_a_grupo(
    db: Session, id_grupo: int, id_espacio: int
) -> Dict[str, Any]:
    """RF-015 / DA-02: Asigna espacio físico a grupo rechazando si capacidad < cupo."""
    grupo = grupo_repository.find_by_id(db, id_grupo)
    if grupo is None:
        raise SGEException(404, 404, "Grupo no encontrado", "id_grupo")

    espacio = espacio_repository.find_by_id(db, id_espacio)
    if espacio is None:
        raise SGEException(404, 404, "Espacio físico no encontrado", "id_espacio")

    if espacio.capacidad < grupo.cupo:
        raise SGEException(
            400,
            400,
            f"Capacidad insuficiente: el espacio '{espacio.nombre}' tiene capacidad {espacio.capacidad}, menor al cupo del grupo '{grupo.nombre}' ({grupo.cupo})",
            "id_espacio",
        )

    existente = grupo_espacio_repository.find_by_grupo_and_espacio(
        db, id_grupo, id_espacio
    )
    if existente is not None:
        raise SGEException(
            409,
            409,
            "El espacio físico ya se encuentra asignado a este grupo",
            "id_espacio",
        )

    ge = GrupoEspacio(id_grupo=id_grupo, id_espacio=id_espacio)
    grupo_espacio_repository.save(db, ge)
    ge_full = grupo_espacio_repository.find_with_relations(db, ge.id_grupo_espacio)
    return _serialize_grupo_espacio(ge_full)


def listar_grupo_espacios(
    db: Session,
    id_grupo: Optional[int] = None,
    id_espacio: Optional[int] = None,
) -> List[Dict[str, Any]]:
    items = grupo_espacio_repository.find_filtered(
        db, id_grupo=id_grupo, id_espacio=id_espacio
    )
    return [_serialize_grupo_espacio(ge) for ge in items]


def eliminar_grupo_espacio(db: Session, id_grupo_espacio: int) -> Dict[str, Any]:
    ge = grupo_espacio_repository.find_by_id(db, id_grupo_espacio)
    if ge is None:
        raise SGEException(
            404, 404, "Asignación de espacio a grupo no encontrada", "id_grupo_espacio"
        )
    if ge.horarios:
        raise SGEException(
            409,
            409,
            "No se puede desvincular el espacio del grupo porque tiene horarios registrados",
            "id_grupo_espacio",
        )
    grupo_espacio_repository.delete(db, ge)
    return {"id_grupo_espacio": id_grupo_espacio, "eliminado": True}


def _validar_horario_da02(
    db: Session,
    dia_norm: str,
    hora_inicio: time,
    hora_fin: time,
    id_asignacion: int,
    id_grupo_espacio: int,
    exclude_horario_id: Optional[int] = None,
) -> Tuple[AsignacionDocente, GrupoEspacio]:
    """Ejecuta validadores de dominio DA-02 para horarios (RF-016)."""
    if hora_fin <= hora_inicio:
        raise SGEException(
            400,
            400,
            "La hora de fin debe ser posterior a la hora de inicio",
            "hora_fin",
        )

    asignacion = asignacion_docente_repository.find_with_relations(db, id_asignacion)
    if asignacion is None:
        raise SGEException(
            404, 404, "Asignación docente no encontrada", "id_asignacion"
        )

    grupo_espacio = grupo_espacio_repository.find_with_relations(db, id_grupo_espacio)
    if grupo_espacio is None:
        raise SGEException(
            404, 404, "Asignación de espacio a grupo no encontrada", "id_grupo_espacio"
        )

    ga = asignacion.grupo_asignatura
    if ga is None or ga.id_grupo != grupo_espacio.id_grupo:
        raise SGEException(
            400,
            400,
            "La asignación docente y el espacio físico deben corresponder al mismo grupo",
            "id_grupo_espacio",
        )

    grupo = ga.grupo
    id_periodo = grupo.id_periodo
    id_grupo = grupo.id_grupo
    id_docente = asignacion.id_docente
    id_espacio = grupo_espacio.id_espacio

    # 1) Conflicto de horario para el mismo docente en el mismo periodo y día
    conflicto_docente = horario_repository.find_docente_conflict(
        db,
        id_docente=id_docente,
        id_periodo=id_periodo,
        dia=dia_norm,
        hora_inicio=hora_inicio,
        hora_fin=hora_fin,
        exclude_horario_id=exclude_horario_id,
    )
    if conflicto_docente is not None:
        raise SGEException(
            409,
            409,
            (
                f"Conflicto de horario para el docente (id={id_docente}) el día {dia_norm} "
                f"en la franja {conflicto_docente.hora_inicio.strftime('%H:%M')}-"
                f"{conflicto_docente.hora_fin.strftime('%H:%M')}"
            ),
            "id_asignacion",
        )

    # 2) Conflicto de horario para el mismo grupo en el mismo periodo y día
    conflicto_grupo = horario_repository.find_grupo_conflict(
        db,
        id_grupo=id_grupo,
        id_periodo=id_periodo,
        dia=dia_norm,
        hora_inicio=hora_inicio,
        hora_fin=hora_fin,
        exclude_horario_id=exclude_horario_id,
    )
    if conflicto_grupo is not None:
        raise SGEException(
            409,
            409,
            (
                f"Conflicto de horario para el grupo '{grupo.nombre}' (id={id_grupo}) el día {dia_norm} "
                f"en la franja {conflicto_grupo.hora_inicio.strftime('%H:%M')}-"
                f"{conflicto_grupo.hora_fin.strftime('%H:%M')}"
            ),
            "id_asignacion",
        )

    # 3) Conflicto de horario para el mismo espacio físico en el mismo periodo y día
    conflicto_espacio = horario_repository.find_espacio_conflict(
        db,
        id_espacio=id_espacio,
        id_periodo=id_periodo,
        dia=dia_norm,
        hora_inicio=hora_inicio,
        hora_fin=hora_fin,
        exclude_horario_id=exclude_horario_id,
    )
    if conflicto_espacio is not None:
        espacio_nombre = (
            grupo_espacio.espacio.nombre
            if grupo_espacio.espacio is not None
            else f"id={id_espacio}"
        )
        raise SGEException(
            409,
            409,
            (
                f"Conflicto de horario para el espacio físico '{espacio_nombre}' (id={id_espacio}) "
                f"el día {dia_norm} en la franja {conflicto_espacio.hora_inicio.strftime('%H:%M')}-"
                f"{conflicto_espacio.hora_fin.strftime('%H:%M')}"
            ),
            "id_grupo_espacio",
        )

    return asignacion, grupo_espacio


def registrar_horario(
    db: Session,
    dia: str,
    hora_inicio: time,
    hora_fin: time,
    id_asignacion: int,
    id_grupo_espacio: int,
) -> Dict[str, Any]:
    """RF-016 / DA-02: Registra horario verificando cero solapamientos."""
    dia_norm = _normalize_dia(dia)
    asignacion, _ = _validar_horario_da02(
        db,
        dia_norm=dia_norm,
        hora_inicio=hora_inicio,
        hora_fin=hora_fin,
        id_asignacion=id_asignacion,
        id_grupo_espacio=id_grupo_espacio,
    )

    horario = Horario(
        dia=dia_norm,
        hora_inicio=hora_inicio,
        hora_fin=hora_fin,
        id_asignacion=id_asignacion,
        id_grupo_espacio=id_grupo_espacio,
    )
    horario_repository.save(db, horario)

    horario_full = horario_repository.find_with_relations(db, horario.id_horario)
    docente = (
        db.query(Docente)
        .filter(Docente.id_docente == asignacion.id_docente)
        .first()
    )
    return _serialize_horario(horario_full, docente)


def actualizar_horario(
    db: Session,
    id_horario: int,
    dia: Optional[str] = None,
    hora_inicio: Optional[time] = None,
    hora_fin: Optional[time] = None,
    id_asignacion: Optional[int] = None,
    id_grupo_espacio: Optional[int] = None,
) -> Dict[str, Any]:
    horario = horario_repository.find_by_id(db, id_horario)
    if horario is None:
        raise SGEException(404, 404, "Horario no encontrado", "id_horario")

    dia_norm = _normalize_dia(dia) if dia is not None else horario.dia
    nueva_inicio = hora_inicio if hora_inicio is not None else horario.hora_inicio
    nueva_fin = hora_fin if hora_fin is not None else horario.hora_fin
    nueva_asignacion = (
        id_asignacion if id_asignacion is not None else horario.id_asignacion
    )
    nuevo_ge = (
        id_grupo_espacio
        if id_grupo_espacio is not None
        else horario.id_grupo_espacio
    )

    asignacion, _ = _validar_horario_da02(
        db,
        dia_norm=dia_norm,
        hora_inicio=nueva_inicio,
        hora_fin=nueva_fin,
        id_asignacion=nueva_asignacion,
        id_grupo_espacio=nuevo_ge,
        exclude_horario_id=id_horario,
    )

    horario.dia = dia_norm
    horario.hora_inicio = nueva_inicio
    horario.hora_fin = nueva_fin
    horario.id_asignacion = nueva_asignacion
    horario.id_grupo_espacio = nuevo_ge
    horario_repository.save(db, horario)

    horario_full = horario_repository.find_with_relations(db, horario.id_horario)
    docente = (
        db.query(Docente)
        .filter(Docente.id_docente == asignacion.id_docente)
        .first()
    )
    return _serialize_horario(horario_full, docente)


def listar_horarios(
    db: Session,
    id_periodo: Optional[int] = None,
    id_grupo: Optional[int] = None,
    id_docente: Optional[int] = None,
    id_espacio: Optional[int] = None,
    dia: Optional[str] = None,
) -> List[Dict[str, Any]]:
    dia_norm = _normalize_dia(dia) if (dia is not None and dia.strip()) else None
    horarios = horario_repository.find_filtered(
        db,
        id_periodo=id_periodo,
        id_grupo=id_grupo,
        id_docente=id_docente,
        id_espacio=id_espacio,
        dia=dia_norm,
    )
    docente_ids = list(
        {h.asignacion.id_docente for h in horarios if h.asignacion is not None}
    )
    docentes_map = {}
    if docente_ids:
        docentes = db.query(Docente).filter(Docente.id_docente.in_(docente_ids)).all()
        docentes_map = {d.id_docente: d for d in docentes}
    return [
        _serialize_horario(
            h,
            docentes_map.get(h.asignacion.id_docente) if h.asignacion else None,
        )
        for h in horarios
    ]


def eliminar_horario(db: Session, id_horario: int) -> Dict[str, Any]:
    horario = horario_repository.find_by_id(db, id_horario)
    if horario is None:
        raise SGEException(404, 404, "Horario no encontrado", "id_horario")
    horario_repository.delete(db, horario)
    return {"id_horario": id_horario, "eliminado": True}


# ---------------------------------------------------------------------------
# RF-017: Calificaciones
# ---------------------------------------------------------------------------

def _leer_escala_y_ponderaciones(
    db: Session,
) -> Tuple[Decimal, Decimal, Dict[str, Decimal], Optional[str]]:
    raw_min = _get_parametro(db, "ESCALA_MIN")
    raw_max = _get_parametro(db, "ESCALA_MAX")
    try:
        escala_min = Decimal(raw_min.strip()) if raw_min and raw_min.strip() else Decimal("0")
    except InvalidOperation:
        escala_min = Decimal("0")
    try:
        escala_max = Decimal(raw_max.strip()) if raw_max and raw_max.strip() else Decimal("10")
    except InvalidOperation:
        escala_max = Decimal("10")

    raw_pond = _get_parametro(db, "PONDERACIONES_CALIFICACION")
    if not raw_pond or not raw_pond.strip():
        return (
            escala_min,
            escala_max,
            {},
            "No se calculó nota_final: falta configurar el parámetro general PONDERACIONES_CALIFICACION",
        )

    try:
        parsed = json.loads(raw_pond)
    except json.JSONDecodeError:
        return (
            escala_min,
            escala_max,
            {},
            "No se calculó nota_final: el parámetro PONDERACIONES_CALIFICACION no contiene un JSON válido",
        )

    if not isinstance(parsed, dict) or not parsed:
        return (
            escala_min,
            escala_max,
            {},
            "No se calculó nota_final: PONDERACIONES_CALIFICACION está vacío",
        )

    weights: Dict[str, Decimal] = {}
    for key, val in parsed.items():
        try:
            dec_val = Decimal(str(val))
        except InvalidOperation:
            return (
                escala_min,
                escala_max,
                {},
                f"No se calculó nota_final: ponderación inválida para '{key}'",
            )
        if dec_val <= Decimal("0"):
            return (
                escala_min,
                escala_max,
                {},
                f"No se calculó nota_final: la ponderación de '{key}' debe ser positiva",
            )
        weights[str(key)] = dec_val

    return escala_min, escala_max, weights, None


def registrar_calificacion(
    db: Session,
    id_matricula_asignatura: int,
    componentes: Dict[str, float],
    current_user: Usuario,
) -> Dict[str, Any]:
    """RF-017: Registra/actualiza calificación validando docente asignado, escala y ponderaciones."""
    from app.model.finance_models import MatriculaAsignatura

    mat_asig = (
        db.query(MatriculaAsignatura)
        .filter(MatriculaAsignatura.id_matricula_asignatura == id_matricula_asignatura)
        .first()
    )
    if mat_asig is None:
        raise SGEException(
            404,
            404,
            "Registro de matrícula-asignatura no encontrado",
            "id_matricula_asignatura",
        )

    role_norm = _normalize_role(current_user)
    if role_norm == "docente":
        docente = (
            db.query(Docente)
            .filter(Docente.id_usuario == current_user.id_usuario)
            .first()
        )
        if docente is None or not asignacion_docente_repository.is_docente_assigned(
            db, docente.id_docente, mat_asig.id_grupo_asignatura
        ):
            raise SGEException(
                403,
                403,
                "Acceso denegado: el docente no está asignado a esta asignatura del grupo",
                "id_matricula_asignatura",
            )

    if not componentes:
        raise SGEException(
            400,
            400,
            "Debe registrar al menos un componente de calificación",
            "componentes",
        )

    escala_min, escala_max, weights, pond_warning = _leer_escala_y_ponderaciones(db)

    componentes_dec: Dict[str, Decimal] = {}
    componentes_json: Dict[str, float] = {}
    for comp_name, score in componentes.items():
        comp_key = str(comp_name).strip()
        if not comp_key:
            raise SGEException(
                400, 400, "El nombre de cada componente no puede estar vacío", "componentes"
            )
        try:
            score_dec = Decimal(str(score))
        except InvalidOperation:
            raise SGEException(
                400,
                400,
                f"El valor del componente '{comp_key}' no es numérico",
                "componentes",
            )
        if score_dec < escala_min or score_dec > escala_max:
            raise SGEException(
                400,
                400,
                (
                    f"La calificación del componente '{comp_key}' ({score_dec}) está fuera "
                    f"de la escala permitida [{escala_min}, {escala_max}]"
                ),
                "componentes",
            )
        componentes_dec[comp_key] = score_dec
        componentes_json[comp_key] = float(score_dec)

    ponderaciones_json: Dict[str, float] = {}
    nota_final: Optional[Decimal] = None
    observacion: Optional[str] = pond_warning

    if weights:
        total_weight = sum(weights.values(), Decimal("0"))
        factor: Optional[Decimal] = None
        if abs(total_weight - Decimal("1")) <= Decimal("0.001"):
            factor = Decimal("1")
        elif abs(total_weight - Decimal("100")) <= Decimal("0.01"):
            factor = Decimal("100")
        else:
            observacion = (
                f"No se calculó nota_final: las ponderaciones configuradas suman {total_weight} "
                "(deben sumar 1.0 o 100)"
            )

        if factor is not None:
            ponderaciones_json = {k: float(v) for k, v in weights.items()}
            missing_keys = [k for k in weights if k not in componentes_dec]
            if missing_keys:
                observacion = (
                    "No se calculó nota_final: faltan componentes configurados en la ponderación: "
                    f"{', '.join(missing_keys)}"
                )
            else:
                weighted_sum = sum(
                    (componentes_dec[k] * (weights[k] / factor) for k in weights),
                    Decimal("0"),
                )
                nota_final = weighted_sum.quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                observacion = "Nota final calculada correctamente"

    calificacion = calificacion_repository.find_by_matricula_asignatura(
        db, id_matricula_asignatura
    )
    if calificacion is None:
        calificacion = Calificacion(
            id_matricula_asignatura=id_matricula_asignatura,
            componentes=componentes_json,
            ponderaciones=ponderaciones_json,
            nota_final=nota_final,
        )
    else:
        calificacion.componentes = componentes_json
        calificacion.ponderaciones = ponderaciones_json
        calificacion.nota_final = nota_final

    calificacion_repository.save(db, calificacion)
    return _serialize_calificacion(
        calificacion,
        escala_min=float(escala_min),
        escala_max=float(escala_max),
        observacion=observacion,
    )


def listar_calificaciones(
    db: Session,
    current_user: Usuario,
    id_matricula_asignatura: Optional[int] = None,
    id_grupo_asignatura: Optional[int] = None,
    id_matricula: Optional[int] = None,
    id_estudiante: Optional[int] = None,
) -> List[Dict[str, Any]]:
    from app.model.finance_models import Matricula, MatriculaAsignatura

    query = (
        db.query(Calificacion)
        .join(
            MatriculaAsignatura,
            Calificacion.id_matricula_asignatura
            == MatriculaAsignatura.id_matricula_asignatura,
        )
        .join(Matricula, MatriculaAsignatura.id_matricula == Matricula.id_matricula)
    )

    role_norm = _normalize_role(current_user)
    if role_norm == "docente":
        docente = (
            db.query(Docente)
            .filter(Docente.id_usuario == current_user.id_usuario)
            .first()
        )
        if docente is None:
            return []
        query = query.join(
            AsignacionDocente,
            AsignacionDocente.id_grupo_asignatura
            == MatriculaAsignatura.id_grupo_asignatura,
        ).filter(AsignacionDocente.id_docente == docente.id_docente)

    if id_matricula_asignatura is not None:
        query = query.filter(
            Calificacion.id_matricula_asignatura == id_matricula_asignatura
        )
    if id_grupo_asignatura is not None:
        query = query.filter(
            MatriculaAsignatura.id_grupo_asignatura == id_grupo_asignatura
        )
    if id_matricula is not None:
        query = query.filter(MatriculaAsignatura.id_matricula == id_matricula)
    if id_estudiante is not None:
        query = query.filter(Matricula.id_estudiante == id_estudiante)

    items = query.order_by(Calificacion.id_calificacion).all()
    return [_serialize_calificacion(c) for c in items]


def obtener_calificacion(
    db: Session, id_calificacion: int, current_user: Usuario
) -> Dict[str, Any]:
    from app.model.finance_models import MatriculaAsignatura

    calificacion = calificacion_repository.find_by_id(db, id_calificacion)
    if calificacion is None:
        raise SGEException(404, 404, "Calificación no encontrada", "id_calificacion")

    role_norm = _normalize_role(current_user)
    if role_norm == "docente":
        docente = (
            db.query(Docente)
            .filter(Docente.id_usuario == current_user.id_usuario)
            .first()
        )
        mat_asig = (
            db.query(MatriculaAsignatura)
            .filter(
                MatriculaAsignatura.id_matricula_asignatura
                == calificacion.id_matricula_asignatura
            )
            .first()
        )
        if (
            docente is None
            or mat_asig is None
            or not asignacion_docente_repository.is_docente_assigned(
                db, docente.id_docente, mat_asig.id_grupo_asignatura
            )
        ):
            raise SGEException(
                403,
                403,
                "Acceso denegado: no tiene permisos para consultar esta calificación",
                "id_calificacion",
            )

    return _serialize_calificacion(calificacion)


# ---------------------------------------------------------------------------
# RF-021: Servicio Web Externo de Certificados / Consulta Académica
# ---------------------------------------------------------------------------

def consultar_academico_certificado(
    db: Session, identificacion: str, periodo: str
) -> Dict[str, Any]:
    """RF-021: Expone historial académico del estudiante para un periodo dado."""
    from app.model.finance_models import Matricula, MatriculaAsignatura

    ident_clean = _require_non_empty(identificacion, "identificacion", "identificación")
    periodo_clean = _require_non_empty(periodo, "periodo", "periodo")

    estudiante = (
        db.query(Estudiante)
        .filter(Estudiante.identificacion == ident_clean)
        .first()
    )
    if estudiante is None:
        raise SGEException(
            404,
            404,
            "No se encontró un estudiante registrado con la identificación proporcionada",
            "identificacion",
        )

    periodo_obj = periodo_repository.find_by_id_or_nombre(db, periodo_clean)
    if periodo_obj is None:
        raise SGEException(
            404,
            404,
            "No se encontró un periodo lectivo válido para el criterio especificado",
            "periodo",
        )

    matriculas = (
        db.query(Matricula)
        .filter(
            Matricula.id_estudiante == estudiante.id_estudiante,
            Matricula.id_periodo == periodo_obj.id_periodo,
        )
        .order_by(Matricula.id_matricula)
        .all()
    )

    matricula_ids = [m.id_matricula for m in matriculas]
    nivel_ids = list({m.id_nivel for m in matriculas})
    grupo_ids = list({m.id_grupo for m in matriculas})

    niveles_map = {}
    if nivel_ids:
        niveles_map = {
            n.id_nivel: n.nombre
            for n in db.query(NivelEducativo)
            .filter(NivelEducativo.id_nivel.in_(nivel_ids))
            .all()
        }
    grupos_map = {}
    if grupo_ids:
        grupos_map = {
            g.id_grupo: g.nombre
            for g in db.query(Grupo).filter(Grupo.id_grupo.in_(grupo_ids)).all()
        }

    matriculas_resumen = [
        {
            "id_matricula": m.id_matricula,
            "fecha": m.fecha.isoformat() if m.fecha is not None else None,
            "estado": m.estado,
            "id_nivel": m.id_nivel,
            "nivel_nombre": niveles_map.get(m.id_nivel),
            "id_grupo": m.id_grupo,
            "grupo_nombre": grupos_map.get(m.id_grupo),
        }
        for m in matriculas
    ]

    asignaturas_detalle: List[Dict[str, Any]] = []
    notas_finales: List[Decimal] = []

    if matricula_ids:
        mat_map = {m.id_matricula: m for m in matriculas}
        rows = (
            db.query(MatriculaAsignatura, GrupoAsignatura, Asignatura, Grupo)
            .join(
                GrupoAsignatura,
                MatriculaAsignatura.id_grupo_asignatura
                == GrupoAsignatura.id_grupo_asignatura,
            )
            .join(
                Asignatura,
                GrupoAsignatura.id_asignatura == Asignatura.id_asignatura,
            )
            .join(Grupo, GrupoAsignatura.id_grupo == Grupo.id_grupo)
            .filter(MatriculaAsignatura.id_matricula.in_(matricula_ids))
            .order_by(MatriculaAsignatura.id_matricula_asignatura)
            .all()
        )

        ma_ids = [ma.id_matricula_asignatura for ma, _, _, _ in rows]
        cals_map = {
            c.id_matricula_asignatura: c
            for c in calificacion_repository.find_by_matricula_asignatura_ids(db, ma_ids)
        }

        for ma, _, asig, grp in rows:
            cal = cals_map.get(ma.id_matricula_asignatura)
            mat = mat_map.get(ma.id_matricula)
            nota_val = (
                float(cal.nota_final)
                if (cal is not None and cal.nota_final is not None)
                else None
            )
            if cal is not None and cal.nota_final is not None:
                notas_finales.append(Decimal(str(cal.nota_final)))

            asignaturas_detalle.append(
                {
                    "id_matricula_asignatura": ma.id_matricula_asignatura,
                    "id_matricula": ma.id_matricula,
                    "estado_matricula": mat.estado if mat is not None else None,
                    "id_grupo": grp.id_grupo,
                    "grupo_nombre": grp.nombre,
                    "id_asignatura": asig.id_asignatura,
                    "codigo": asig.codigo,
                    "nombre": asig.nombre,
                    "calificacion": (
                        {
                            "id_calificacion": cal.id_calificacion,
                            "componentes": cal.componentes,
                            "ponderaciones": cal.ponderaciones,
                            "nota_final": nota_val,
                        }
                        if cal is not None
                        else None
                    ),
                }
            )

    promedio_periodo: Optional[float] = None
    if notas_finales:
        promedio_dec = (
            sum(notas_finales, Decimal("0")) / Decimal(len(notas_finales))
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        promedio_periodo = float(promedio_dec)

    return {
        "estudiante": {
            "id_estudiante": estudiante.id_estudiante,
            "identificacion": estudiante.identificacion,
            "nombres": estudiante.nombres,
            "apellidos": estudiante.apellidos,
        },
        "periodo": _serialize_periodo(periodo_obj),
        "matriculas": matriculas_resumen,
        "asignaturas": asignaturas_detalle,
        "promedio_periodo": promedio_periodo,
    }
