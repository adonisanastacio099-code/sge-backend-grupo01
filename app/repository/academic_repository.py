"""Repositorios del módulo académico (Integrante 2 — SGE Backend T02.03).

Extiende CrudRepository para todas las entidades académicas e incluye
consultas especializadas para búsqueda (RF-012), protección de asignaturas
en grupos activos (RF-011), detección de solapamientos de horarios (RF-016 / DA-02)
y gestión de calificaciones (RF-017).
"""

from datetime import time
from typing import List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload, selectinload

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
from app.repository.base_repository import CrudRepository


class NivelEducativoRepository(CrudRepository[NivelEducativo]):
    """Repositorio CRUD y consultas para NivelEducativo."""

    def __init__(self) -> None:
        super().__init__(NivelEducativo)

    def find_by_nombre(self, db: Session, nombre: str) -> Optional[NivelEducativo]:
        return (
            db.query(NivelEducativo)
            .filter(func.lower(NivelEducativo.nombre) == nombre.strip().lower())
            .first()
        )


class PeriodoLectivoRepository(CrudRepository[PeriodoLectivo]):
    """Repositorio CRUD y consultas para PeriodoLectivo."""

    def __init__(self) -> None:
        super().__init__(PeriodoLectivo)

    def find_by_nombre(self, db: Session, nombre: str) -> Optional[PeriodoLectivo]:
        return (
            db.query(PeriodoLectivo)
            .filter(func.lower(PeriodoLectivo.nombre) == nombre.strip().lower())
            .first()
        )

    def find_by_id_or_nombre(
        self, db: Session, periodo_ref: str
    ) -> Optional[PeriodoLectivo]:
        """Busca un periodo por ID numérico o por nombre exacto (RF-021)."""
        ref = periodo_ref.strip()
        if ref.isdigit():
            by_id = self.find_by_id(db, int(ref))
            if by_id is not None:
                return by_id
        return self.find_by_nombre(db, ref)


class PlanEstudioRepository(CrudRepository[PlanEstudio]):
    """Repositorio CRUD y consultas para PlanEstudio."""

    def __init__(self) -> None:
        super().__init__(PlanEstudio)

    def find_filtered(
        self,
        db: Session,
        id_nivel: Optional[int] = None,
        vigente: Optional[bool] = None,
    ) -> List[PlanEstudio]:
        query = db.query(PlanEstudio).options(joinedload(PlanEstudio.nivel))
        if id_nivel is not None:
            query = query.filter(PlanEstudio.id_nivel == id_nivel)
        if vigente is not None:
            query = query.filter(PlanEstudio.vigente == vigente)
        return query.order_by(PlanEstudio.id_plan).all()

    def find_by_nombre_and_nivel(
        self, db: Session, nombre: str, id_nivel: int
    ) -> Optional[PlanEstudio]:
        return (
            db.query(PlanEstudio)
            .filter(
                func.lower(PlanEstudio.nombre) == nombre.strip().lower(),
                PlanEstudio.id_nivel == id_nivel,
            )
            .first()
        )


class AsignaturaRepository(CrudRepository[Asignatura]):
    """Repositorio CRUD y consultas para Asignatura (RF-010, RF-011, RF-012)."""

    def __init__(self) -> None:
        super().__init__(Asignatura)

    def find_by_codigo(self, db: Session, codigo: str) -> Optional[Asignatura]:
        return (
            db.query(Asignatura)
            .filter(func.lower(Asignatura.codigo) == codigo.strip().lower())
            .first()
        )

    def find_by_ids(self, db: Session, ids: List[int]) -> List[Asignatura]:
        if not ids:
            return []
        return (
            db.query(Asignatura)
            .options(joinedload(Asignatura.plan).joinedload(PlanEstudio.nivel))
            .filter(Asignatura.id_asignatura.in_(ids))
            .all()
        )

    def search(
        self,
        db: Session,
        nombre: Optional[str] = None,
        codigo: Optional[str] = None,
        id_nivel: Optional[int] = None,
        id_plan: Optional[int] = None,
    ) -> List[Asignatura]:
        """Busca asignaturas por nombre, código, nivel educativo o plan (RF-012)."""
        query = (
            db.query(Asignatura)
            .join(PlanEstudio, Asignatura.id_plan == PlanEstudio.id_plan)
            .options(joinedload(Asignatura.plan).joinedload(PlanEstudio.nivel))
        )
        if nombre is not None and nombre.strip():
            query = query.filter(
                func.lower(Asignatura.nombre).contains(nombre.strip().lower())
            )
        if codigo is not None and codigo.strip():
            query = query.filter(
                func.lower(Asignatura.codigo).contains(codigo.strip().lower())
            )
        if id_nivel is not None:
            query = query.filter(PlanEstudio.id_nivel == id_nivel)
        if id_plan is not None:
            query = query.filter(Asignatura.id_plan == id_plan)
        return query.order_by(Asignatura.id_asignatura).all()

    def has_active_grupo(self, db: Session, id_asignatura: int) -> bool:
        """Verifica si la asignatura está vinculada a algún grupo ACTIVO (RF-011)."""
        count = (
            db.query(GrupoAsignatura)
            .join(Grupo, GrupoAsignatura.id_grupo == Grupo.id_grupo)
            .filter(
                GrupoAsignatura.id_asignatura == id_asignatura,
                func.upper(Grupo.estado) == "ACTIVO",
            )
            .count()
        )
        return count > 0

    def has_any_grupo(self, db: Session, id_asignatura: int) -> bool:
        return (
            db.query(GrupoAsignatura)
            .filter(GrupoAsignatura.id_asignatura == id_asignatura)
            .count()
            > 0
        )


class GrupoRepository(CrudRepository[Grupo]):
    """Repositorio CRUD y consultas para Grupo (RF-013)."""

    def __init__(self) -> None:
        super().__init__(Grupo)

    def find_with_relations(self, db: Session, id_grupo: int) -> Optional[Grupo]:
        return (
            db.query(Grupo)
            .options(
                joinedload(Grupo.periodo),
                joinedload(Grupo.nivel),
                selectinload(Grupo.asignaturas).joinedload(GrupoAsignatura.asignatura),
                selectinload(Grupo.espacios).joinedload(GrupoEspacio.espacio),
            )
            .filter(Grupo.id_grupo == id_grupo)
            .first()
        )

    def find_filtered(
        self,
        db: Session,
        id_periodo: Optional[int] = None,
        id_nivel: Optional[int] = None,
        estado: Optional[str] = None,
    ) -> List[Grupo]:
        query = db.query(Grupo).options(
            joinedload(Grupo.periodo),
            joinedload(Grupo.nivel),
            selectinload(Grupo.asignaturas).joinedload(GrupoAsignatura.asignatura),
            selectinload(Grupo.espacios).joinedload(GrupoEspacio.espacio),
        )
        if id_periodo is not None:
            query = query.filter(Grupo.id_periodo == id_periodo)
        if id_nivel is not None:
            query = query.filter(Grupo.id_nivel == id_nivel)
        if estado is not None and estado.strip():
            query = query.filter(func.upper(Grupo.estado) == estado.strip().upper())
        return query.order_by(Grupo.id_grupo).all()


class GrupoAsignaturaRepository(CrudRepository[GrupoAsignatura]):
    """Repositorio para la asociación GrupoAsignatura."""

    def __init__(self) -> None:
        super().__init__(GrupoAsignatura)

    def find_by_grupo(self, db: Session, id_grupo: int) -> List[GrupoAsignatura]:
        return (
            db.query(GrupoAsignatura)
            .options(
                joinedload(GrupoAsignatura.asignatura),
                joinedload(GrupoAsignatura.grupo),
            )
            .filter(GrupoAsignatura.id_grupo == id_grupo)
            .all()
        )

    def find_by_grupo_and_asignatura(
        self, db: Session, id_grupo: int, id_asignatura: int
    ) -> Optional[GrupoAsignatura]:
        return (
            db.query(GrupoAsignatura)
            .filter(
                GrupoAsignatura.id_grupo == id_grupo,
                GrupoAsignatura.id_asignatura == id_asignatura,
            )
            .first()
        )


class AsignacionDocenteRepository(CrudRepository[AsignacionDocente]):
    """Repositorio para AsignacionDocente (RF-014)."""

    def __init__(self) -> None:
        super().__init__(AsignacionDocente)

    def find_with_relations(
        self, db: Session, id_asignacion: int
    ) -> Optional[AsignacionDocente]:
        return (
            db.query(AsignacionDocente)
            .options(
                joinedload(AsignacionDocente.grupo_asignatura).joinedload(
                    GrupoAsignatura.grupo
                ),
                joinedload(AsignacionDocente.grupo_asignatura).joinedload(
                    GrupoAsignatura.asignatura
                ),
            )
            .filter(AsignacionDocente.id_asignacion == id_asignacion)
            .first()
        )

    def find_by_grupo_asignatura_and_docente(
        self, db: Session, id_grupo_asignatura: int, id_docente: int
    ) -> Optional[AsignacionDocente]:
        return (
            db.query(AsignacionDocente)
            .filter(
                AsignacionDocente.id_grupo_asignatura == id_grupo_asignatura,
                AsignacionDocente.id_docente == id_docente,
            )
            .first()
        )

    def is_docente_assigned(
        self, db: Session, id_docente: int, id_grupo_asignatura: int
    ) -> bool:
        return (
            self.find_by_grupo_asignatura_and_docente(
                db, id_grupo_asignatura, id_docente
            )
            is not None
        )

    def find_filtered(
        self,
        db: Session,
        id_grupo: Optional[int] = None,
        id_docente: Optional[int] = None,
        id_periodo: Optional[int] = None,
    ) -> List[AsignacionDocente]:
        query = (
            db.query(AsignacionDocente)
            .join(
                GrupoAsignatura,
                AsignacionDocente.id_grupo_asignatura
                == GrupoAsignatura.id_grupo_asignatura,
            )
            .join(Grupo, GrupoAsignatura.id_grupo == Grupo.id_grupo)
            .options(
                joinedload(AsignacionDocente.grupo_asignatura).joinedload(
                    GrupoAsignatura.grupo
                ),
                joinedload(AsignacionDocente.grupo_asignatura).joinedload(
                    GrupoAsignatura.asignatura
                ),
            )
        )
        if id_grupo is not None:
            query = query.filter(Grupo.id_grupo == id_grupo)
        if id_docente is not None:
            query = query.filter(AsignacionDocente.id_docente == id_docente)
        if id_periodo is not None:
            query = query.filter(Grupo.id_periodo == id_periodo)
        return query.order_by(AsignacionDocente.id_asignacion).all()


class EspacioFisicoRepository(CrudRepository[EspacioFisico]):
    """Repositorio CRUD para EspacioFisico (RF-015)."""

    def __init__(self) -> None:
        super().__init__(EspacioFisico)

    def find_by_nombre(self, db: Session, nombre: str) -> Optional[EspacioFisico]:
        return (
            db.query(EspacioFisico)
            .filter(func.lower(EspacioFisico.nombre) == nombre.strip().lower())
            .first()
        )


class GrupoEspacioRepository(CrudRepository[GrupoEspacio]):
    """Repositorio para GrupoEspacio (RF-015)."""

    def __init__(self) -> None:
        super().__init__(GrupoEspacio)

    def find_with_relations(
        self, db: Session, id_grupo_espacio: int
    ) -> Optional[GrupoEspacio]:
        return (
            db.query(GrupoEspacio)
            .options(
                joinedload(GrupoEspacio.grupo),
                joinedload(GrupoEspacio.espacio),
            )
            .filter(GrupoEspacio.id_grupo_espacio == id_grupo_espacio)
            .first()
        )

    def find_by_grupo_and_espacio(
        self, db: Session, id_grupo: int, id_espacio: int
    ) -> Optional[GrupoEspacio]:
        return (
            db.query(GrupoEspacio)
            .filter(
                GrupoEspacio.id_grupo == id_grupo,
                GrupoEspacio.id_espacio == id_espacio,
            )
            .first()
        )

    def find_filtered(
        self,
        db: Session,
        id_grupo: Optional[int] = None,
        id_espacio: Optional[int] = None,
    ) -> List[GrupoEspacio]:
        query = db.query(GrupoEspacio).options(
            joinedload(GrupoEspacio.grupo),
            joinedload(GrupoEspacio.espacio),
        )
        if id_grupo is not None:
            query = query.filter(GrupoEspacio.id_grupo == id_grupo)
        if id_espacio is not None:
            query = query.filter(GrupoEspacio.id_espacio == id_espacio)
        return query.order_by(GrupoEspacio.id_grupo_espacio).all()


class HorarioRepository(CrudRepository[Horario]):
    """Repositorio para Horario con validación de solapamientos DA-02 (RF-016)."""

    def __init__(self) -> None:
        super().__init__(Horario)

    def find_with_relations(self, db: Session, id_horario: int) -> Optional[Horario]:
        return (
            db.query(Horario)
            .options(
                joinedload(Horario.asignacion)
                .joinedload(AsignacionDocente.grupo_asignatura)
                .joinedload(GrupoAsignatura.grupo),
                joinedload(Horario.asignacion)
                .joinedload(AsignacionDocente.grupo_asignatura)
                .joinedload(GrupoAsignatura.asignatura),
                joinedload(Horario.grupo_espacio).joinedload(GrupoEspacio.espacio),
            )
            .filter(Horario.id_horario == id_horario)
            .first()
        )

    def find_docente_conflict(
        self,
        db: Session,
        id_docente: int,
        id_periodo: int,
        dia: str,
        hora_inicio: time,
        hora_fin: time,
        exclude_horario_id: Optional[int] = None,
    ) -> Optional[Horario]:
        query = (
            db.query(Horario)
            .join(AsignacionDocente, Horario.id_asignacion == AsignacionDocente.id_asignacion)
            .join(
                GrupoAsignatura,
                AsignacionDocente.id_grupo_asignatura
                == GrupoAsignatura.id_grupo_asignatura,
            )
            .join(Grupo, GrupoAsignatura.id_grupo == Grupo.id_grupo)
            .filter(
                AsignacionDocente.id_docente == id_docente,
                Grupo.id_periodo == id_periodo,
                func.upper(Horario.dia) == dia.upper(),
                Horario.hora_inicio < hora_fin,
                Horario.hora_fin > hora_inicio,
            )
        )
        if exclude_horario_id is not None:
            query = query.filter(Horario.id_horario != exclude_horario_id)
        return query.first()

    def find_grupo_conflict(
        self,
        db: Session,
        id_grupo: int,
        id_periodo: int,
        dia: str,
        hora_inicio: time,
        hora_fin: time,
        exclude_horario_id: Optional[int] = None,
    ) -> Optional[Horario]:
        query = (
            db.query(Horario)
            .join(AsignacionDocente, Horario.id_asignacion == AsignacionDocente.id_asignacion)
            .join(
                GrupoAsignatura,
                AsignacionDocente.id_grupo_asignatura
                == GrupoAsignatura.id_grupo_asignatura,
            )
            .join(Grupo, GrupoAsignatura.id_grupo == Grupo.id_grupo)
            .filter(
                Grupo.id_grupo == id_grupo,
                Grupo.id_periodo == id_periodo,
                func.upper(Horario.dia) == dia.upper(),
                Horario.hora_inicio < hora_fin,
                Horario.hora_fin > hora_inicio,
            )
        )
        if exclude_horario_id is not None:
            query = query.filter(Horario.id_horario != exclude_horario_id)
        return query.first()

    def find_espacio_conflict(
        self,
        db: Session,
        id_espacio: int,
        id_periodo: int,
        dia: str,
        hora_inicio: time,
        hora_fin: time,
        exclude_horario_id: Optional[int] = None,
    ) -> Optional[Horario]:
        query = (
            db.query(Horario)
            .join(GrupoEspacio, Horario.id_grupo_espacio == GrupoEspacio.id_grupo_espacio)
            .join(Grupo, GrupoEspacio.id_grupo == Grupo.id_grupo)
            .filter(
                GrupoEspacio.id_espacio == id_espacio,
                Grupo.id_periodo == id_periodo,
                func.upper(Horario.dia) == dia.upper(),
                Horario.hora_inicio < hora_fin,
                Horario.hora_fin > hora_inicio,
            )
        )
        if exclude_horario_id is not None:
            query = query.filter(Horario.id_horario != exclude_horario_id)
        return query.first()

    def find_filtered(
        self,
        db: Session,
        id_periodo: Optional[int] = None,
        id_grupo: Optional[int] = None,
        id_docente: Optional[int] = None,
        id_espacio: Optional[int] = None,
        dia: Optional[str] = None,
    ) -> List[Horario]:
        query = (
            db.query(Horario)
            .join(AsignacionDocente, Horario.id_asignacion == AsignacionDocente.id_asignacion)
            .join(
                GrupoAsignatura,
                AsignacionDocente.id_grupo_asignatura
                == GrupoAsignatura.id_grupo_asignatura,
            )
            .join(Grupo, GrupoAsignatura.id_grupo == Grupo.id_grupo)
            .join(GrupoEspacio, Horario.id_grupo_espacio == GrupoEspacio.id_grupo_espacio)
            .options(
                joinedload(Horario.asignacion)
                .joinedload(AsignacionDocente.grupo_asignatura)
                .joinedload(GrupoAsignatura.grupo),
                joinedload(Horario.asignacion)
                .joinedload(AsignacionDocente.grupo_asignatura)
                .joinedload(GrupoAsignatura.asignatura),
                joinedload(Horario.grupo_espacio).joinedload(GrupoEspacio.espacio),
            )
        )
        if id_periodo is not None:
            query = query.filter(Grupo.id_periodo == id_periodo)
        if id_grupo is not None:
            query = query.filter(Grupo.id_grupo == id_grupo)
        if id_docente is not None:
            query = query.filter(AsignacionDocente.id_docente == id_docente)
        if id_espacio is not None:
            query = query.filter(GrupoEspacio.id_espacio == id_espacio)
        if dia is not None and dia.strip():
            query = query.filter(func.upper(Horario.dia) == dia.strip().upper())
        return query.order_by(Horario.dia, Horario.hora_inicio, Horario.id_horario).all()


class CalificacionRepository(CrudRepository[Calificacion]):
    """Repositorio CRUD y consultas para Calificacion (RF-017)."""

    def __init__(self) -> None:
        super().__init__(Calificacion)

    def find_by_matricula_asignatura(
        self, db: Session, id_matricula_asignatura: int
    ) -> Optional[Calificacion]:
        return (
            db.query(Calificacion)
            .filter(Calificacion.id_matricula_asignatura == id_matricula_asignatura)
            .first()
        )

    def find_by_matricula_asignatura_ids(
        self, db: Session, ids: List[int]
    ) -> List[Calificacion]:
        if not ids:
            return []
        return (
            db.query(Calificacion)
            .filter(Calificacion.id_matricula_asignatura.in_(ids))
            .all()
        )


nivel_repository = NivelEducativoRepository()
periodo_repository = PeriodoLectivoRepository()
plan_repository = PlanEstudioRepository()
asignatura_repository = AsignaturaRepository()
grupo_repository = GrupoRepository()
grupo_asignatura_repository = GrupoAsignaturaRepository()
asignacion_docente_repository = AsignacionDocenteRepository()
espacio_repository = EspacioFisicoRepository()
grupo_espacio_repository = GrupoEspacioRepository()
horario_repository = HorarioRepository()
calificacion_repository = CalificacionRepository()
