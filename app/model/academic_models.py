"""Modelos ORM del módulo académico (Integrante 2 — SGE Backend T02.03).

Incluye las entidades definidas en el SDD 2.4.2 (Diagramas ER B y C):
- NivelEducativo, PeriodoLectivo, PlanEstudio, Asignatura
- Grupo, GrupoAsignatura, AsignacionDocente
- EspacioFisico, GrupoEspacio, Horario
- Calificacion
"""

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.config.database import Base


class NivelEducativo(Base):
    """Nivel educativo ofertado por la institución (ej. Inicial, Básica, Bachillerato)."""

    __tablename__ = "nivel_educativo"

    id_nivel = Column(Integer, primary_key=True, autoincrement=True)
    nombre = Column(String(120), unique=True, nullable=False)

    planes = relationship("PlanEstudio", back_populates="nivel")
    grupos = relationship("Grupo", back_populates="nivel")


class PeriodoLectivo(Base):
    """Periodo lectivo institucional con rango de fechas de inicio y fin."""

    __tablename__ = "periodo_lectivo"

    id_periodo = Column(Integer, primary_key=True, autoincrement=True)
    nombre = Column(String(100), unique=True, nullable=False)
    fecha_inicio = Column(Date, nullable=False)
    fecha_fin = Column(Date, nullable=False)

    grupos = relationship("Grupo", back_populates="periodo")


class PlanEstudio(Base):
    """Plan de estudio asociado a un nivel educativo."""

    __tablename__ = "plan_estudio"

    id_plan = Column(Integer, primary_key=True, autoincrement=True)
    nombre = Column(String(150), nullable=False)
    descripcion = Column(String(500), nullable=True)
    vigente = Column(Boolean, nullable=False, default=True)
    id_nivel = Column(Integer, ForeignKey("nivel_educativo.id_nivel"), nullable=False)

    nivel = relationship("NivelEducativo", back_populates="planes")
    asignaturas = relationship("Asignatura", back_populates="plan")


class Asignatura(Base):
    """Asignatura perteneciente a un plan de estudio con código único."""

    __tablename__ = "asignatura"

    id_asignatura = Column(Integer, primary_key=True, autoincrement=True)
    codigo = Column(String(50), unique=True, nullable=False)
    nombre = Column(String(150), nullable=False)
    descripcion = Column(String(500), nullable=True)
    id_plan = Column(Integer, ForeignKey("plan_estudio.id_plan"), nullable=False)

    plan = relationship("PlanEstudio", back_populates="asignaturas")
    grupos_asignatura = relationship("GrupoAsignatura", back_populates="asignatura")


class Grupo(Base):
    """Grupo académico ofertado en un periodo lectivo y nivel educativo."""

    __tablename__ = "grupo"

    id_grupo = Column(Integer, primary_key=True, autoincrement=True)
    nombre = Column(String(100), nullable=False)
    modalidad = Column(String(20), nullable=False)  # "PRESENCIAL" o "VIRTUAL"
    cupo = Column(Integer, nullable=False)
    estado = Column(String(20), nullable=False, default="ACTIVO")
    id_periodo = Column(Integer, ForeignKey("periodo_lectivo.id_periodo"), nullable=False)
    id_nivel = Column(Integer, ForeignKey("nivel_educativo.id_nivel"), nullable=False)

    periodo = relationship("PeriodoLectivo", back_populates="grupos")
    nivel = relationship("NivelEducativo", back_populates="grupos")
    asignaturas = relationship(
        "GrupoAsignatura",
        back_populates="grupo",
        cascade="all, delete-orphan",
    )
    espacios = relationship(
        "GrupoEspacio",
        back_populates="grupo",
        cascade="all, delete-orphan",
    )


class GrupoAsignatura(Base):
    """Asociación entre un grupo y una asignatura del plan vigente."""

    __tablename__ = "grupo_asignatura"
    __table_args__ = (
        UniqueConstraint("id_grupo", "id_asignatura", name="uq_grupo_asignatura"),
    )

    id_grupo_asignatura = Column(Integer, primary_key=True, autoincrement=True)
    id_grupo = Column(Integer, ForeignKey("grupo.id_grupo"), nullable=False)
    id_asignatura = Column(Integer, ForeignKey("asignatura.id_asignatura"), nullable=False)

    grupo = relationship("Grupo", back_populates="asignaturas")
    asignatura = relationship("Asignatura", back_populates="grupos_asignatura")
    asignaciones = relationship(
        "AsignacionDocente",
        back_populates="grupo_asignatura",
        cascade="all, delete-orphan",
    )


class AsignacionDocente(Base):
    """Asignación de un docente activo a una asignatura de un grupo."""

    __tablename__ = "asignacion_docente"

    id_asignacion = Column(Integer, primary_key=True, autoincrement=True)
    id_grupo_asignatura = Column(
        Integer,
        ForeignKey("grupo_asignatura.id_grupo_asignatura"),
        nullable=False,
    )
    id_docente = Column(Integer, ForeignKey("docente.id_docente"), nullable=False)

    grupo_asignatura = relationship("GrupoAsignatura", back_populates="asignaciones")
    horarios = relationship(
        "Horario",
        back_populates="asignacion",
        cascade="all, delete-orphan",
    )


class EspacioFisico(Base):
    """Espacio físico (aula, laboratorio, auditorio) con capacidad máxima."""

    __tablename__ = "espacio_fisico"

    id_espacio = Column(Integer, primary_key=True, autoincrement=True)
    nombre = Column(String(100), unique=True, nullable=False)
    capacidad = Column(Integer, nullable=False)
    tipo = Column(String(50), nullable=False)

    grupos_espacio = relationship("GrupoEspacio", back_populates="espacio")


class GrupoEspacio(Base):
    """Asociación entre un grupo y un espacio físico validando capacidad >= cupo."""

    __tablename__ = "grupo_espacio"

    id_grupo_espacio = Column(Integer, primary_key=True, autoincrement=True)
    id_grupo = Column(Integer, ForeignKey("grupo.id_grupo"), nullable=False)
    id_espacio = Column(Integer, ForeignKey("espacio_fisico.id_espacio"), nullable=False)

    grupo = relationship("Grupo", back_populates="espacios")
    espacio = relationship("EspacioFisico", back_populates="grupos_espacio")
    horarios = relationship(
        "Horario",
        back_populates="grupo_espacio",
        cascade="all, delete-orphan",
    )


class Horario(Base):
    """Bloque de horario semanal sin solapamientos para docente, grupo y espacio."""

    __tablename__ = "horario"

    id_horario = Column(Integer, primary_key=True, autoincrement=True)
    dia = Column(String(20), nullable=False)
    hora_inicio = Column(Time, nullable=False)
    hora_fin = Column(Time, nullable=False)
    id_asignacion = Column(
        Integer,
        ForeignKey("asignacion_docente.id_asignacion"),
        nullable=False,
    )
    id_grupo_espacio = Column(
        Integer,
        ForeignKey("grupo_espacio.id_grupo_espacio"),
        nullable=False,
    )

    asignacion = relationship("AsignacionDocente", back_populates="horarios")
    grupo_espacio = relationship("GrupoEspacio", back_populates="horarios")


class Calificacion(Base):
    """Registro de calificaciones por componente, ponderaciones y nota final."""

    __tablename__ = "calificacion"

    id_calificacion = Column(Integer, primary_key=True, autoincrement=True)
    componentes = Column(JSON, nullable=False)
    ponderaciones = Column(JSON, nullable=False)
    nota_final = Column(Numeric(5, 2), nullable=True)
    id_matricula_asignatura = Column(
        Integer,
        ForeignKey("matricula_asignatura.id_matricula_asignatura"),
        nullable=False,
        unique=True,
    )
