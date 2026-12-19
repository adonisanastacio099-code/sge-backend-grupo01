"""Modelos SQLAlchemy 2.0 para Configuración, Personas y Plan Contable (SDD 2.4.2)."""

from datetime import datetime, timezone

from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.config.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Perfil(Base):
    """Perfil o rol de acceso dentro del SGE (RF-003)."""

    __tablename__ = "perfil"

    id_perfil = Column(Integer, primary_key=True, index=True, autoincrement=True)
    nombre = Column(String(100), unique=True, nullable=False, index=True)
    descripcion = Column(String(255), nullable=True)

    usuarios = relationship("Usuario", back_populates="perfil")
    permisos = relationship(
        "Permiso",
        secondary="perfil_permiso",
        back_populates="perfiles",
    )


class Permiso(Base):
    """Permiso granular asignable a perfiles del SGE (RF-003)."""

    __tablename__ = "permiso"

    id_permiso = Column(Integer, primary_key=True, index=True, autoincrement=True)
    nombre = Column(String(100), unique=True, nullable=False, index=True)
    descripcion = Column(String(255), nullable=True)

    perfiles = relationship(
        "Perfil",
        secondary="perfil_permiso",
        back_populates="permisos",
    )


class PerfilPermiso(Base):
    """Tabla asociativa N:M entre Perfil y Permiso."""

    __tablename__ = "perfil_permiso"

    id_perfil = Column(
        Integer,
        ForeignKey("perfil.id_perfil", ondelete="CASCADE"),
        primary_key=True,
    )
    id_permiso = Column(
        Integer,
        ForeignKey("permiso.id_permiso", ondelete="CASCADE"),
        primary_key=True,
    )


class Usuario(Base):
    """Usuario interno del SGE con credenciales y perfil asignado (RF-001, RF-002)."""

    __tablename__ = "usuario"

    id_usuario = Column(Integer, primary_key=True, index=True, autoincrement=True)
    nombres = Column(String(120), nullable=False)
    apellidos = Column(String(120), nullable=False)
    correo = Column(String(150), nullable=False, index=True)
    nombre_usuario = Column(String(80), unique=True, nullable=False, index=True)
    hash_contrasena = Column(String(255), nullable=False)
    estado = Column(String(20), nullable=False, default="ACTIVO")
    fecha_modificacion = Column(
        DateTime,
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
    )
    id_perfil = Column(Integer, ForeignKey("perfil.id_perfil"), nullable=False)

    perfil = relationship("Perfil", back_populates="usuarios")
    docente = relationship("Docente", back_populates="usuario", uselist=False)


class Docente(Base):
    """Docente de la institución con vínculo opcional a un Usuario (RF-008, RF-009)."""

    __tablename__ = "docente"

    id_docente = Column(Integer, primary_key=True, index=True, autoincrement=True)
    identificacion = Column(String(20), unique=True, nullable=False, index=True)
    nombres = Column(String(120), nullable=False)
    apellidos = Column(String(120), nullable=False)
    contacto = Column(String(150), nullable=False)
    formacion_academica = Column(String(200), nullable=False)
    especialidad = Column(String(150), nullable=False)
    estado = Column(String(20), nullable=False, default="ACTIVO")
    id_usuario = Column(
        Integer,
        ForeignKey("usuario.id_usuario"),
        unique=True,
        nullable=True,
    )

    usuario = relationship("Usuario", back_populates="docente")


class Estudiante(Base):
    """Estudiante inscrito en el SGE (RF-006, RF-007)."""

    __tablename__ = "estudiante"

    id_estudiante = Column(Integer, primary_key=True, index=True, autoincrement=True)
    identificacion = Column(String(20), unique=True, nullable=False, index=True)
    nombres = Column(String(120), nullable=False)
    apellidos = Column(String(120), nullable=False)
    fecha_nacimiento = Column(Date, nullable=False)
    direccion = Column(String(255), nullable=False)
    contacto = Column(String(150), nullable=False)
    representante_legal = Column(String(150), nullable=False)


class ParametroGeneral(Base):
    """Parámetro general clave-valor de aplicación inmediata en el SGE (RF-005)."""

    __tablename__ = "parametro_general"

    id_parametro_general = Column(Integer, primary_key=True, index=True, autoincrement=True)
    clave = Column(String(100), unique=True, nullable=False, index=True)
    valor = Column(String(500), nullable=False)


class CuentaContable(Base):
    """Cuenta del plan contable jerárquico del SGE (RF-004)."""

    __tablename__ = "cuenta_contable"

    id_cuenta = Column(Integer, primary_key=True, index=True, autoincrement=True)
    codigo = Column(String(50), unique=True, nullable=False, index=True)
    nombre = Column(String(150), nullable=False)
    clasificacion = Column(String(50), nullable=False)
    id_cuenta_padre = Column(
        Integer,
        ForeignKey("cuenta_contable.id_cuenta"),
        nullable=True,
    )

    cuenta_padre = relationship(
        "CuentaContable",
        remote_side=[id_cuenta],
        back_populates="subcuentas",
    )
    subcuentas = relationship("CuentaContable", back_populates="cuenta_padre")
