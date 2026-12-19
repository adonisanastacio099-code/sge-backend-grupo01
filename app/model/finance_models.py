"""Modelos ORM SQLAlchemy 2.0 para Matrículas, Finanzas, Caja y Contabilidad.

Corresponde a la Sección 2.4.2 (Diagramas ER C y D) de la SDD (T02.02)
y cubre los requerimientos RF-018 a RF-020 y RF-022 a RF-028.
Responsable: Segura Olaya Santiago Roberto (Integrante 3).
"""

from decimal import Decimal

from sqlalchemy import (
    Column,
    Date,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.config.database import Base


class Rubro(Base):
    """Concepto cobrable configurado por período lectivo (RF-018)."""

    __tablename__ = "rubro"
    __table_args__ = (
        UniqueConstraint("codigo", "id_periodo", name="uq_rubro_codigo_periodo"),
    )

    id_rubro = Column(Integer, primary_key=True, autoincrement=True)
    codigo = Column(String(50), nullable=False)
    descripcion = Column(String(255), nullable=False)
    importe = Column(Numeric(12, 2), nullable=False)
    condicion_tributaria = Column(String(50), nullable=False)
    id_periodo = Column(
        Integer,
        ForeignKey("periodo_lectivo.id_periodo"),
        nullable=False,
    )

    matricula_rubros = relationship("MatriculaRubro", back_populates="rubro")


class Matricula(Base):
    """Matrícula académica de un estudiante en período, nivel y grupo (RF-019)."""

    __tablename__ = "matricula"

    id_matricula = Column(Integer, primary_key=True, autoincrement=True)
    fecha = Column(Date, nullable=False)
    estado = Column(String(30), nullable=False, default="REGISTRADA")
    id_estudiante = Column(
        Integer,
        ForeignKey("estudiante.id_estudiante"),
        nullable=False,
    )
    id_periodo = Column(
        Integer,
        ForeignKey("periodo_lectivo.id_periodo"),
        nullable=False,
    )
    id_nivel = Column(
        Integer,
        ForeignKey("nivel_educativo.id_nivel"),
        nullable=False,
    )
    id_grupo = Column(
        Integer,
        ForeignKey("grupo.id_grupo"),
        nullable=False,
    )

    asignaturas = relationship(
        "MatriculaAsignatura",
        back_populates="matricula",
        cascade="all, delete-orphan",
    )
    rubros = relationship(
        "MatriculaRubro",
        back_populates="matricula",
        cascade="all, delete-orphan",
    )
    pagos = relationship("Pago", back_populates="matricula")


class MatriculaAsignatura(Base):
    """Relación de asignaturas ofertadas inscritas en una matrícula (RF-019)."""

    __tablename__ = "matricula_asignatura"
    __table_args__ = (
        UniqueConstraint(
            "id_matricula",
            "id_grupo_asignatura",
            name="uq_matricula_grupo_asignatura",
        ),
    )

    id_matricula_asignatura = Column(Integer, primary_key=True, autoincrement=True)
    id_matricula = Column(
        Integer,
        ForeignKey("matricula.id_matricula"),
        nullable=False,
    )
    id_grupo_asignatura = Column(
        Integer,
        ForeignKey("grupo_asignatura.id_grupo_asignatura"),
        nullable=False,
    )

    matricula = relationship("Matricula", back_populates="asignaturas")


class MatriculaRubro(Base):
    """Rubros económicos asociados a una matrícula (RF-019)."""

    __tablename__ = "matricula_rubro"

    id_matricula_rubro = Column(Integer, primary_key=True, autoincrement=True)
    importe = Column(Numeric(12, 2), nullable=False)
    id_matricula = Column(
        Integer,
        ForeignKey("matricula.id_matricula"),
        nullable=False,
    )
    id_rubro = Column(
        Integer,
        ForeignKey("rubro.id_rubro"),
        nullable=False,
    )

    matricula = relationship("Matricula", back_populates="rubros")
    rubro = relationship("Rubro", back_populates="matricula_rubros")


class Pago(Base):
    """Registro de pago de matrícula/pensiones (RF-020) u otros ingresos (RF-022)."""

    __tablename__ = "pago"

    id_pago = Column(Integer, primary_key=True, autoincrement=True)
    fecha = Column(Date, nullable=False)
    pagador = Column(String(200), nullable=False)
    identificacion_pagador = Column(String(20), nullable=False)
    forma_pago = Column(String(50), nullable=False)
    importe = Column(Numeric(12, 2), nullable=False)
    estado = Column(String(30), nullable=False, default="CONFIRMADO")
    id_matricula = Column(
        Integer,
        ForeignKey("matricula.id_matricula"),
        nullable=True,
    )

    matricula = relationship("Matricula", back_populates="pagos")
    detalles = relationship(
        "DetallePago",
        back_populates="pago",
        cascade="all, delete-orphan",
    )
    comprobante = relationship(
        "Comprobante",
        back_populates="pago",
        uselist=False,
    )
    movimiento_caja = relationship(
        "MovimientoCaja",
        back_populates="pago",
        uselist=False,
    )


class DetallePago(Base):
    """Línea de detalle de un pago con subtotal e impuestos (RF-020, RF-022)."""

    __tablename__ = "detalle_pago"

    id_detalle_pago = Column(Integer, primary_key=True, autoincrement=True)
    concepto = Column(String(255), nullable=False)
    subtotal = Column(Numeric(12, 2), nullable=False)
    impuesto = Column(Numeric(12, 2), nullable=False)
    id_pago = Column(
        Integer,
        ForeignKey("pago.id_pago"),
        nullable=False,
    )
    id_matricula_rubro = Column(
        Integer,
        ForeignKey("matricula_rubro.id_matricula_rubro"),
        nullable=True,
    )

    pago = relationship("Pago", back_populates="detalles")
    matricula_rubro = relationship("MatriculaRubro")


class Comprobante(Base):
    """Comprobante de venta/recibo con numeración correlativa única por serie."""

    __tablename__ = "comprobante"
    __table_args__ = (
        UniqueConstraint("serie", "numero", name="uq_comprobante_serie_numero"),
    )

    id_comprobante = Column(Integer, primary_key=True, autoincrement=True)
    serie = Column(String(20), nullable=False)
    numero = Column(String(20), nullable=False)
    fecha = Column(Date, nullable=False)
    tipo = Column(String(30), nullable=False)
    estado = Column(String(30), nullable=False, default="EMITIDO")
    subtotal = Column(Numeric(12, 2), nullable=False)
    impuestos = Column(Numeric(12, 2), nullable=False)
    total = Column(Numeric(12, 2), nullable=False)
    id_pago = Column(
        Integer,
        ForeignKey("pago.id_pago"),
        nullable=False,
        unique=True,
    )

    pago = relationship("Pago", back_populates="comprobante")


class Caja(Base):
    """Caja institucional con saldo acumulado actualizado atómicamente (RF-023)."""

    __tablename__ = "caja"

    id_caja = Column(Integer, primary_key=True, autoincrement=True)
    saldo = Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))

    movimientos = relationship("MovimientoCaja", back_populates="caja")


class MovimientoCaja(Base):
    """Movimiento de ingreso o egreso de caja con soporte a reversión trazable (DA-01)."""

    __tablename__ = "movimiento_caja"

    id_movimiento = Column(Integer, primary_key=True, autoincrement=True)
    fecha = Column(Date, nullable=False)
    hora = Column(Time, nullable=False)
    concepto = Column(String(255), nullable=False)
    respaldo = Column(String(150), nullable=False)
    importe = Column(Numeric(12, 2), nullable=False)
    tipo = Column(String(20), nullable=False)
    estado = Column(String(20), nullable=False, default="CONFIRMADO")
    id_caja = Column(
        Integer,
        ForeignKey("caja.id_caja"),
        nullable=False,
    )
    id_pago = Column(
        Integer,
        ForeignKey("pago.id_pago"),
        nullable=True,
        unique=True,
    )
    id_responsable = Column(
        Integer,
        ForeignKey("usuario.id_usuario"),
        nullable=False,
    )
    id_movimiento_origen = Column(
        Integer,
        ForeignKey("movimiento_caja.id_movimiento"),
        nullable=True,
    )

    caja = relationship("Caja", back_populates="movimientos")
    pago = relationship("Pago", back_populates="movimiento_caja")
    asiento = relationship(
        "AsientoContable",
        back_populates="movimiento",
        uselist=False,
    )
    movimiento_origen = relationship(
        "MovimientoCaja",
        remote_side=[id_movimiento],
        foreign_keys=[id_movimiento_origen],
    )


class AsientoContable(Base):
    """Asiento contable en partida doble generado automáticamente (RF-024, DA-01)."""

    __tablename__ = "asiento_contable"

    id_asiento = Column(Integer, primary_key=True, autoincrement=True)
    fecha = Column(Date, nullable=False)
    descripcion = Column(String(255), nullable=False)
    total_debe = Column(Numeric(12, 2), nullable=False)
    total_haber = Column(Numeric(12, 2), nullable=False)
    id_movimiento = Column(
        Integer,
        ForeignKey("movimiento_caja.id_movimiento"),
        nullable=False,
        unique=True,
    )

    movimiento = relationship("MovimientoCaja", back_populates="asiento")
    detalles = relationship(
        "DetalleAsiento",
        back_populates="asiento",
        cascade="all, delete-orphan",
    )


class DetalleAsiento(Base):
    """Línea debe/haber de un asiento contable vinculada a CuentaContable (RF-024)."""

    __tablename__ = "detalle_asiento"

    id_detalle_asiento = Column(Integer, primary_key=True, autoincrement=True)
    debe = Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    haber = Column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    id_asiento = Column(
        Integer,
        ForeignKey("asiento_contable.id_asiento"),
        nullable=False,
    )
    id_cuenta = Column(
        Integer,
        ForeignKey("cuenta_contable.id_cuenta"),
        nullable=False,
    )

    asiento = relationship("AsientoContable", back_populates="detalles")
