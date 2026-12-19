"""Repositorios SQLAlchemy para Matrículas, Finanzas, Caja y Contabilidad.

Extienden CrudRepository (Figura 1 de T02.03) proporcionando consultas de
dominio para RF-018 a RF-020 y RF-022 a RF-028.
Responsable: Segura Olaya Santiago Roberto (Integrante 3).
"""

from datetime import date
from typing import List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.model.finance_models import (
    AsientoContable,
    Caja,
    Comprobante,
    DetalleAsiento,
    DetallePago,
    Matricula,
    MatriculaAsignatura,
    MatriculaRubro,
    MovimientoCaja,
    Pago,
    Rubro,
)
from app.repository.base_repository import CrudRepository

ESTADOS_OCUPAN_CUPO = ("PENDIENTE", "VALIDANDO", "REGISTRADA", "ACTIVA")
ESTADOS_MATRICULA_ACTIVA = ("ACTIVA", "REGISTRADA")


class RubroRepository(CrudRepository[Rubro]):
    """Repositorio de rubros cobrables por período lectivo (RF-018)."""

    def __init__(self) -> None:
        super().__init__(Rubro)

    def find_by_codigo_and_periodo(
        self,
        db: Session,
        codigo: str,
        id_periodo: int,
    ) -> Optional[Rubro]:
        return (
            db.query(Rubro)
            .filter(
                func.lower(Rubro.codigo) == codigo.strip().lower(),
                Rubro.id_periodo == id_periodo,
            )
            .first()
        )

    def find_by_periodo(
        self,
        db: Session,
        id_periodo: Optional[int] = None,
    ) -> List[Rubro]:
        query = db.query(Rubro)
        if id_periodo is not None:
            query = query.filter(Rubro.id_periodo == id_periodo)
        return query.order_by(Rubro.id_periodo.asc(), Rubro.codigo.asc()).all()

    def is_referenced_in_matricula(self, db: Session, id_rubro: int) -> bool:
        return (
            db.query(MatriculaRubro.id_matricula_rubro)
            .filter(MatriculaRubro.id_rubro == id_rubro)
            .first()
            is not None
        )


class MatriculaRepository(CrudRepository[Matricula]):
    """Repositorio de matrículas académicas y validaciones DA-02 (RF-019)."""

    def __init__(self) -> None:
        super().__init__(Matricula)

    def find_active_by_estudiante_and_periodo(
        self,
        db: Session,
        id_estudiante: int,
        id_periodo: int,
        exclude_matricula_id: Optional[int] = None,
    ) -> Optional[Matricula]:
        query = db.query(Matricula).filter(
            Matricula.id_estudiante == id_estudiante,
            Matricula.id_periodo == id_periodo,
            Matricula.estado.in_(ESTADOS_MATRICULA_ACTIVA),
        )
        if exclude_matricula_id is not None:
            query = query.filter(Matricula.id_matricula != exclude_matricula_id)
        return query.first()

    def count_occupying_cupo_by_grupo(
        self,
        db: Session,
        id_grupo: int,
        exclude_matricula_id: Optional[int] = None,
    ) -> int:
        query = db.query(Matricula).filter(
            Matricula.id_grupo == id_grupo,
            Matricula.estado.in_(ESTADOS_OCUPAN_CUPO),
        )
        if exclude_matricula_id is not None:
            query = query.filter(Matricula.id_matricula != exclude_matricula_id)
        return query.count()

    def find_by_filters(
        self,
        db: Session,
        id_estudiante: Optional[int] = None,
        id_periodo: Optional[int] = None,
        id_grupo: Optional[int] = None,
        estado: Optional[str] = None,
    ) -> List[Matricula]:
        query = db.query(Matricula)
        if id_estudiante is not None:
            query = query.filter(Matricula.id_estudiante == id_estudiante)
        if id_periodo is not None:
            query = query.filter(Matricula.id_periodo == id_periodo)
        if id_grupo is not None:
            query = query.filter(Matricula.id_grupo == id_grupo)
        if estado:
            query = query.filter(Matricula.estado == estado.strip().upper())
        return query.order_by(Matricula.id_matricula.desc()).all()

    def find_by_estudiante(self, db: Session, id_estudiante: int) -> List[Matricula]:
        return (
            db.query(Matricula)
            .filter(Matricula.id_estudiante == id_estudiante)
            .order_by(Matricula.id_periodo.asc(), Matricula.id_matricula.asc())
            .all()
        )


class MatriculaAsignaturaRepository(CrudRepository[MatriculaAsignatura]):
    """Repositorio de asignaturas asociadas a una matrícula."""

    def __init__(self) -> None:
        super().__init__(MatriculaAsignatura)

    def find_by_matricula(
        self,
        db: Session,
        id_matricula: int,
    ) -> List[MatriculaAsignatura]:
        return (
            db.query(MatriculaAsignatura)
            .filter(MatriculaAsignatura.id_matricula == id_matricula)
            .order_by(MatriculaAsignatura.id_matricula_asignatura.asc())
            .all()
        )


class MatriculaRubroRepository(CrudRepository[MatriculaRubro]):
    """Repositorio de rubros asignados a una matrícula."""

    def __init__(self) -> None:
        super().__init__(MatriculaRubro)

    def find_by_matricula(
        self,
        db: Session,
        id_matricula: int,
    ) -> List[MatriculaRubro]:
        return (
            db.query(MatriculaRubro)
            .filter(MatriculaRubro.id_matricula == id_matricula)
            .order_by(MatriculaRubro.id_matricula_rubro.asc())
            .all()
        )


class PagoRepository(CrudRepository[Pago]):
    """Repositorio de pagos de matrícula/pensiones y otros ingresos (RF-020, RF-022)."""

    def __init__(self) -> None:
        super().__init__(Pago)

    def find_by_filters(
        self,
        db: Session,
        id_matricula: Optional[int] = None,
        estado: Optional[str] = None,
        fecha_inicio: Optional[date] = None,
        fecha_fin: Optional[date] = None,
    ) -> List[Pago]:
        query = db.query(Pago)
        if id_matricula is not None:
            query = query.filter(Pago.id_matricula == id_matricula)
        if estado:
            query = query.filter(Pago.estado == estado.strip().upper())
        if fecha_inicio is not None:
            query = query.filter(Pago.fecha >= fecha_inicio)
        if fecha_fin is not None:
            query = query.filter(Pago.fecha <= fecha_fin)
        return query.order_by(Pago.fecha.desc(), Pago.id_pago.desc()).all()


class DetallePagoRepository(CrudRepository[DetallePago]):
    """Repositorio de detalles de pago."""

    def __init__(self) -> None:
        super().__init__(DetallePago)

    def find_by_pago(self, db: Session, id_pago: int) -> List[DetallePago]:
        return (
            db.query(DetallePago)
            .filter(DetallePago.id_pago == id_pago)
            .order_by(DetallePago.id_detalle_pago.asc())
            .all()
        )


class ComprobanteRepository(CrudRepository[Comprobante]):
    """Repositorio de comprobantes con secuencial correlativo por serie."""

    def __init__(self) -> None:
        super().__init__(Comprobante)

    def find_by_pago(self, db: Session, id_pago: int) -> Optional[Comprobante]:
        return db.query(Comprobante).filter(Comprobante.id_pago == id_pago).first()

    def find_by_serie_and_numero(
        self,
        db: Session,
        serie: str,
        numero: str,
    ) -> Optional[Comprobante]:
        return (
            db.query(Comprobante)
            .filter(Comprobante.serie == serie, Comprobante.numero == numero)
            .first()
        )

    def get_next_numero(self, db: Session, serie: str) -> str:
        """Obtiene el siguiente número correlativo de 9 dígitos para la serie."""
        numeros = (
            db.query(Comprobante.numero)
            .filter(Comprobante.serie == serie)
            .all()
        )
        max_num = 0
        for (num_str,) in numeros:
            try:
                val = int(str(num_str).strip())
                if val > max_num:
                    max_num = val
            except ValueError:
                continue
        return f"{max_num + 1:09d}"

    def find_by_date_range(
        self,
        db: Session,
        fecha_inicio: Optional[date] = None,
        fecha_fin: Optional[date] = None,
        estado: Optional[str] = None,
    ) -> List[Comprobante]:
        query = db.query(Comprobante)
        if fecha_inicio is not None:
            query = query.filter(Comprobante.fecha >= fecha_inicio)
        if fecha_fin is not None:
            query = query.filter(Comprobante.fecha <= fecha_fin)
        if estado:
            query = query.filter(Comprobante.estado == estado.strip().upper())
        return query.order_by(
            Comprobante.fecha.asc(),
            Comprobante.id_comprobante.asc(),
        ).all()


class CajaRepository(CrudRepository[Caja]):
    """Repositorio de cajas institucionales (RF-023)."""

    def __init__(self) -> None:
        super().__init__(Caja)

    def find_default(self, db: Session) -> Optional[Caja]:
        return db.query(Caja).order_by(Caja.id_caja.asc()).first()


class MovimientoCajaRepository(CrudRepository[MovimientoCaja]):
    """Repositorio de movimientos de caja (RF-023, DA-01)."""

    def __init__(self) -> None:
        super().__init__(MovimientoCaja)

    def find_by_filters(
        self,
        db: Session,
        id_caja: Optional[int] = None,
        fecha_inicio: Optional[date] = None,
        fecha_fin: Optional[date] = None,
        tipo: Optional[str] = None,
        estado: Optional[str] = None,
    ) -> List[MovimientoCaja]:
        query = db.query(MovimientoCaja)
        if id_caja is not None:
            query = query.filter(MovimientoCaja.id_caja == id_caja)
        if fecha_inicio is not None:
            query = query.filter(MovimientoCaja.fecha >= fecha_inicio)
        if fecha_fin is not None:
            query = query.filter(MovimientoCaja.fecha <= fecha_fin)
        if tipo:
            query = query.filter(MovimientoCaja.tipo == tipo.strip().upper())
        if estado:
            query = query.filter(MovimientoCaja.estado == estado.strip().upper())
        return query.order_by(
            MovimientoCaja.fecha.desc(),
            MovimientoCaja.hora.desc(),
            MovimientoCaja.id_movimiento.desc(),
        ).all()

    def find_by_pago(self, db: Session, id_pago: int) -> Optional[MovimientoCaja]:
        return (
            db.query(MovimientoCaja)
            .filter(MovimientoCaja.id_pago == id_pago)
            .first()
        )

    def find_reversion_by_origen(
        self,
        db: Session,
        id_movimiento_origen: int,
    ) -> Optional[MovimientoCaja]:
        return (
            db.query(MovimientoCaja)
            .filter(MovimientoCaja.id_movimiento_origen == id_movimiento_origen)
            .first()
        )


class AsientoContableRepository(CrudRepository[AsientoContable]):
    """Repositorio de asientos contables (RF-024, RF-025)."""

    def __init__(self) -> None:
        super().__init__(AsientoContable)

    def find_by_movimiento(
        self,
        db: Session,
        id_movimiento: int,
    ) -> Optional[AsientoContable]:
        return (
            db.query(AsientoContable)
            .filter(AsientoContable.id_movimiento == id_movimiento)
            .first()
        )

    def find_by_date_range(
        self,
        db: Session,
        fecha_inicio: Optional[date] = None,
        fecha_fin: Optional[date] = None,
    ) -> List[AsientoContable]:
        query = db.query(AsientoContable)
        if fecha_inicio is not None:
            query = query.filter(AsientoContable.fecha >= fecha_inicio)
        if fecha_fin is not None:
            query = query.filter(AsientoContable.fecha <= fecha_fin)
        return query.order_by(
            AsientoContable.fecha.asc(),
            AsientoContable.id_asiento.asc(),
        ).all()


class DetalleAsientoRepository(CrudRepository[DetalleAsiento]):
    """Repositorio de detalles debe/haber de asientos contables."""

    def __init__(self) -> None:
        super().__init__(DetalleAsiento)

    def find_by_asiento(
        self,
        db: Session,
        id_asiento: int,
    ) -> List[DetalleAsiento]:
        return (
            db.query(DetalleAsiento)
            .filter(DetalleAsiento.id_asiento == id_asiento)
            .order_by(DetalleAsiento.id_detalle_asiento.asc())
            .all()
        )
