"""Servicios de lógica de negocio para Matrículas, Finanzas, Caja, Contabilidad y Reportes.

Implementa RF-018, RF-019, RF-020, RF-022, RF-023, RF-024, RF-025, RF-026, RF-027 y RF-028,
incluyendo las Decisiones Arquitectónicas DA-01 (atomicidad ACID caja + contabilidad en
partida doble y prohibición de borrado físico con reversión trazable) y DA-02 (validadores
de dominio previos al commit: sin doble matrícula activa/registrada y control de cupo).
Responsable: Segura Olaya Santiago Roberto (Integrante 3).
"""

import csv
import io
import re
import unicodedata
from datetime import date, datetime, time
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Tuple

from fpdf import FPDF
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
from app.repository.finance_repository import (
    AsientoContableRepository,
    CajaRepository,
    ComprobanteRepository,
    DetalleAsientoRepository,
    DetallePagoRepository,
    MatriculaAsignaturaRepository,
    MatriculaRepository,
    MatriculaRubroRepository,
    MovimientoCajaRepository,
    PagoRepository,
    RubroRepository,
)
from app.response.response_rest import SGEException

# ============================================================================
# Constantes de dominio (SDD 2.4.4 Máquina de Estados y códigos contables)
# ============================================================================

ESTADOS_MATRICULA_VALIDOS = {
    "PENDIENTE",
    "VALIDANDO",
    "REGISTRADA",
    "ACTIVA",
    "RECHAZADA",
    "CANCELADA",
    "FINALIZADA",
}

ESTADOS_MATRICULA_INICIALES = {"PENDIENTE", "VALIDANDO", "REGISTRADA"}

TRANSICIONES_MATRICULA: Dict[str, set[str]] = {
    "PENDIENTE": {"VALIDANDO", "REGISTRADA", "RECHAZADA", "CANCELADA"},
    "VALIDANDO": {"REGISTRADA", "RECHAZADA", "CANCELADA"},
    "REGISTRADA": {"ACTIVA", "CANCELADA"},
    "ACTIVA": {"FINALIZADA", "CANCELADA"},
    "RECHAZADA": set(),
    "CANCELADA": set(),
    "FINALIZADA": set(),
}

ESTADOS_PAGO_VALIDOS = {"CONFIRMADO", "PENDIENTE", "ANULADO"}
TIPOS_MOVIMIENTO_VALIDOS = {"INGRESO", "EGRESO"}

CODIGO_CUENTA_CAJA_DEFAULT = "1.1.01"
CODIGO_CUENTA_INGRESOS_DEFAULT = "4.1.01"
CODIGO_CUENTA_EGRESOS_DEFAULT = "5.1.01"

ORDEN_DIAS_SEMANA = {
    "LUNES": 1,
    "MARTES": 2,
    "MIERCOLES": 3,
    "JUEVES": 4,
    "VIERNES": 5,
    "SABADO": 6,
    "DOMINGO": 7,
}

# ============================================================================
# Utilidades internas
# ============================================================================

TWO_DECIMALS = Decimal("0.01")


def _to_money(value: Any, field: str = "importe") -> Decimal:
    """Convierte un valor numérico a Decimal redondeado a 2 decimales."""
    try:
        dec = Decimal(str(value))
    except Exception as exc:
        raise SGEException(400, 400, f"Valor monetario inválido para '{field}'", field) from exc
    return dec.quantize(TWO_DECIMALS, rounding=ROUND_HALF_UP)


def _money_float(value: Any) -> float:
    """Formatea un Decimal/numérico como float de 2 decimales para JSON."""
    if value is None:
        return 0.0
    return float(Decimal(str(value)).quantize(TWO_DECIMALS, rounding=ROUND_HALF_UP))


def _normalize_text(text: str) -> str:
    """Normaliza acentos y mayúsculas para comparaciones consistentes."""
    normalized = unicodedata.normalize("NFKD", text.strip().upper())
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def _calcular_impuesto_condicion(subtotal: Decimal, condicion_tributaria: str) -> Decimal:
    """Calcula impuesto según la condición tributaria del rubro (ej. IVA_15, EXENTO)."""
    cond = _normalize_text(condicion_tributaria or "")
    if cond in ("EXENTO", "IVA_0", "IVA 0", "0", "0%", "NO_OBJETO"):
        return Decimal("0.00")
    match = re.search(r"IVA[_\s-]*(\d+(?:\.\d+)?)", cond)
    if match:
        tasa = Decimal(match.group(1)) / Decimal("100")
        return (subtotal * tasa).quantize(TWO_DECIMALS, rounding=ROUND_HALF_UP)
    return Decimal("0.00")


def _pdf_safe(text: Any) -> str:
    """Sanitiza texto para fuentes core Latin-1 de fpdf2 preservando tildes/ñ."""
    raw = "" if text is None else str(text)
    replacements = {
        "\u2014": "-",
        "\u2013": "-",
        "\u2022": "*",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u00a0": " ",
    }
    for src, dst in replacements.items():
        raw = raw.replace(src, dst)
    return raw.encode("latin-1", errors="replace").decode("latin-1")


def _pdf_to_bytes(pdf: FPDF) -> bytes:
    """Extrae bytes puros de un documento FPDF (compatible con fpdf2)."""
    output = pdf.output()
    if isinstance(output, (bytes, bytearray)):
        return bytes(output)
    return str(output).encode("latin-1", errors="replace")


def _obtener_parametro(db: Session, clave: str, default: str) -> str:
    """Lee un parámetro general desde ParametroGeneral (insensible a mayúsculas)."""
    from app.model.config_models import ParametroGeneral

    clave_norm = str(clave or "").strip().upper()
    param = (
        db.query(ParametroGeneral)
        .filter(func.upper(ParametroGeneral.clave) == clave_norm)
        .first()
    )
    if param is not None and param.valor is not None and str(param.valor).strip():
        return str(param.valor).strip()
    return default


def _obtener_serie_comprobante_default(db: Session) -> str:
    """Obtiene la serie por defecto de comprobantes desde ParametroGeneral."""
    serie = _obtener_parametro(db, "SERIE_COMPROBANTE_DEFAULT", "")
    if serie:
        return serie
    return _obtener_parametro(db, "SERIE_COMPROBANTE", "001-001")


def _build_pdf_base(title: str, subtitle: str = "", landscape: bool = False) -> FPDF:
    """Crea una instancia FPDF con encabezado institucional SGE."""
    orientation = "L" if landscape else "P"
    pdf = FPDF(orientation=orientation, unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 8, _pdf_safe("Sistema de Gestión Escolar (SGE)"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 7, _pdf_safe(title), new_x="LMARGIN", new_y="NEXT")
    if subtitle:
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(0, 6, _pdf_safe(subtitle), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    return pdf


# ============================================================================
# Servicio principal de Finanzas, Matrículas, Caja, Contabilidad y Reportes
# ============================================================================


class FinanceService:
    """Capa de servicio para Integrante 3 (RF-018..RF-020, RF-022..RF-028)."""

    def __init__(self) -> None:
        self.rubro_repo = RubroRepository()
        self.matricula_repo = MatriculaRepository()
        self.matricula_asig_repo = MatriculaAsignaturaRepository()
        self.matricula_rubro_repo = MatriculaRubroRepository()
        self.pago_repo = PagoRepository()
        self.detalle_pago_repo = DetallePagoRepository()
        self.comprobante_repo = ComprobanteRepository()
        self.caja_repo = CajaRepository()
        self.movimiento_repo = MovimientoCajaRepository()
        self.asiento_repo = AsientoContableRepository()
        self.detalle_asiento_repo = DetalleAsientoRepository()

    # ------------------------------------------------------------------
    # Serializadores internos
    # ------------------------------------------------------------------

    def _serialize_rubro(self, rubro: Rubro) -> Dict[str, Any]:
        return {
            "id_rubro": rubro.id_rubro,
            "codigo": rubro.codigo,
            "descripcion": rubro.descripcion,
            "importe": _money_float(rubro.importe),
            "condicion_tributaria": rubro.condicion_tributaria,
            "id_periodo": rubro.id_periodo,
        }

    def _serialize_matricula(self, db: Session, matricula: Matricula) -> Dict[str, Any]:
        from app.model.academic_models import Asignatura, Grupo, GrupoAsignatura, NivelEducativo, PeriodoLectivo
        from app.model.config_models import Estudiante

        estudiante = db.get(Estudiante, matricula.id_estudiante)
        periodo = db.get(PeriodoLectivo, matricula.id_periodo)
        nivel = db.get(NivelEducativo, matricula.id_nivel)
        grupo = db.get(Grupo, matricula.id_grupo)

        mat_asigs = self.matricula_asig_repo.find_by_matricula(db, matricula.id_matricula)
        asignaturas_out: List[Dict[str, Any]] = []
        for ma in mat_asigs:
            ga = db.get(GrupoAsignatura, ma.id_grupo_asignatura)
            asig = db.get(Asignatura, ga.id_asignatura) if ga else None
            asignaturas_out.append(
                {
                    "id_matricula_asignatura": ma.id_matricula_asignatura,
                    "id_grupo_asignatura": ma.id_grupo_asignatura,
                    "id_asignatura": asig.id_asignatura if asig else None,
                    "codigo": asig.codigo if asig else None,
                    "nombre": asig.nombre if asig else None,
                }
            )

        mat_rubros = self.matricula_rubro_repo.find_by_matricula(db, matricula.id_matricula)
        rubros_out: List[Dict[str, Any]] = []
        total_rubros = Decimal("0.00")
        for mr in mat_rubros:
            rubro = self.rubro_repo.find_by_id(db, mr.id_rubro)
            imp = _to_money(mr.importe)
            total_rubros += imp
            rubros_out.append(
                {
                    "id_matricula_rubro": mr.id_matricula_rubro,
                    "id_rubro": mr.id_rubro,
                    "codigo": rubro.codigo if rubro else None,
                    "descripcion": rubro.descripcion if rubro else None,
                    "condicion_tributaria": rubro.condicion_tributaria if rubro else None,
                    "importe": _money_float(imp),
                }
            )

        return {
            "id_matricula": matricula.id_matricula,
            "fecha": matricula.fecha.isoformat(),
            "estado": matricula.estado,
            "id_estudiante": matricula.id_estudiante,
            "estudiante": (
                f"{estudiante.nombres} {estudiante.apellidos}" if estudiante else None
            ),
            "estudiante_identificacion": estudiante.identificacion if estudiante else None,
            "id_periodo": matricula.id_periodo,
            "periodo": periodo.nombre if periodo else None,
            "id_nivel": matricula.id_nivel,
            "nivel": nivel.nombre if nivel else None,
            "id_grupo": matricula.id_grupo,
            "grupo": grupo.nombre if grupo else None,
            "asignaturas": asignaturas_out,
            "rubros": rubros_out,
            "total_rubros": _money_float(total_rubros),
        }

    def _serialize_comprobante(
        self,
        db: Session,
        comprobante: Comprobante,
        include_detalles: bool = False,
    ) -> Dict[str, Any]:
        pago = self.pago_repo.find_by_id(db, comprobante.id_pago)
        result: Dict[str, Any] = {
            "id_comprobante": comprobante.id_comprobante,
            "serie": comprobante.serie,
            "numero": comprobante.numero,
            "numero_completo": f"{comprobante.serie}-{comprobante.numero}",
            "fecha": comprobante.fecha.isoformat(),
            "tipo": comprobante.tipo,
            "estado": comprobante.estado,
            "subtotal": _money_float(comprobante.subtotal),
            "impuestos": _money_float(comprobante.impuestos),
            "total": _money_float(comprobante.total),
            "id_pago": comprobante.id_pago,
            "pagador": pago.pagador if pago else None,
            "identificacion_pagador": pago.identificacion_pagador if pago else None,
            "forma_pago": pago.forma_pago if pago else None,
            "id_matricula": pago.id_matricula if pago else None,
        }
        if include_detalles and pago is not None:
            detalles = self.detalle_pago_repo.find_by_pago(db, pago.id_pago)
            result["detalles"] = [
                {
                    "id_detalle_pago": d.id_detalle_pago,
                    "concepto": d.concepto,
                    "subtotal": _money_float(d.subtotal),
                    "impuesto": _money_float(d.impuesto),
                    "total": _money_float(_to_money(d.subtotal) + _to_money(d.impuesto)),
                    "id_matricula_rubro": d.id_matricula_rubro,
                }
                for d in detalles
            ]
        return result

    def _serialize_pago(self, db: Session, pago: Pago) -> Dict[str, Any]:
        detalles = self.detalle_pago_repo.find_by_pago(db, pago.id_pago)
        comprobante = self.comprobante_repo.find_by_pago(db, pago.id_pago)
        movimiento = self.movimiento_repo.find_by_pago(db, pago.id_pago)
        asiento = (
            self.asiento_repo.find_by_movimiento(db, movimiento.id_movimiento)
            if movimiento is not None
            else None
        )
        return {
            "id_pago": pago.id_pago,
            "fecha": pago.fecha.isoformat(),
            "pagador": pago.pagador,
            "identificacion_pagador": pago.identificacion_pagador,
            "forma_pago": pago.forma_pago,
            "importe": _money_float(pago.importe),
            "estado": pago.estado,
            "id_matricula": pago.id_matricula,
            "detalles": [
                {
                    "id_detalle_pago": d.id_detalle_pago,
                    "concepto": d.concepto,
                    "subtotal": _money_float(d.subtotal),
                    "impuesto": _money_float(d.impuesto),
                    "total": _money_float(_to_money(d.subtotal) + _to_money(d.impuesto)),
                    "id_matricula_rubro": d.id_matricula_rubro,
                }
                for d in detalles
            ],
            "comprobante": (
                self._serialize_comprobante(db, comprobante) if comprobante else None
            ),
            "id_movimiento_caja": movimiento.id_movimiento if movimiento else None,
            "id_asiento_contable": asiento.id_asiento if asiento else None,
        }

    def _serialize_caja(self, caja: Caja) -> Dict[str, Any]:
        return {
            "id_caja": caja.id_caja,
            "saldo": _money_float(caja.saldo),
        }

    def _serialize_asiento(self, db: Session, asiento: AsientoContable) -> Dict[str, Any]:
        from app.model.config_models import CuentaContable

        detalles = self.detalle_asiento_repo.find_by_asiento(db, asiento.id_asiento)
        detalles_out: List[Dict[str, Any]] = []
        for det in detalles:
            cuenta = db.get(CuentaContable, det.id_cuenta)
            detalles_out.append(
                {
                    "id_detalle_asiento": det.id_detalle_asiento,
                    "id_cuenta": det.id_cuenta,
                    "codigo_cuenta": cuenta.codigo if cuenta else None,
                    "nombre_cuenta": cuenta.nombre if cuenta else None,
                    "debe": _money_float(det.debe),
                    "haber": _money_float(det.haber),
                }
            )
        return {
            "id_asiento": asiento.id_asiento,
            "fecha": asiento.fecha.isoformat(),
            "descripcion": asiento.descripcion,
            "total_debe": _money_float(asiento.total_debe),
            "total_haber": _money_float(asiento.total_haber),
            "id_movimiento": asiento.id_movimiento,
            "detalles": detalles_out,
        }

    def _serialize_movimiento(
        self,
        db: Session,
        movimiento: MovimientoCaja,
        include_asiento: bool = True,
    ) -> Dict[str, Any]:
        caja = self.caja_repo.find_by_id(db, movimiento.id_caja)
        asiento = (
            self.asiento_repo.find_by_movimiento(db, movimiento.id_movimiento)
            if include_asiento
            else None
        )
        return {
            "id_movimiento": movimiento.id_movimiento,
            "fecha": movimiento.fecha.isoformat(),
            "hora": movimiento.hora.strftime("%H:%M:%S"),
            "concepto": movimiento.concepto,
            "respaldo": movimiento.respaldo,
            "importe": _money_float(movimiento.importe),
            "tipo": movimiento.tipo,
            "estado": movimiento.estado,
            "id_caja": movimiento.id_caja,
            "saldo_caja_actual": _money_float(caja.saldo) if caja else None,
            "id_pago": movimiento.id_pago,
            "id_responsable": movimiento.id_responsable,
            "id_movimiento_origen": movimiento.id_movimiento_origen,
            "asiento": self._serialize_asiento(db, asiento) if asiento else None,
        }

    # ==================================================================
    # RF-018: Gestión de Rubros
    # ==================================================================

    def crear_rubro(self, db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
        from app.model.academic_models import PeriodoLectivo

        codigo = str(payload.get("codigo", "")).strip()
        descripcion = str(payload.get("descripcion", "")).strip()
        condicion = str(payload.get("condicion_tributaria", "")).strip().upper()
        id_periodo = payload.get("id_periodo")
        importe = _to_money(payload.get("importe"), "importe")

        if not codigo:
            raise SGEException(400, 400, "El código del rubro es obligatorio", "codigo")
        if not descripcion:
            raise SGEException(400, 400, "La descripción del rubro es obligatoria", "descripcion")
        if not condicion:
            raise SGEException(
                400,
                400,
                "La condición tributaria del rubro es obligatoria",
                "condicion_tributaria",
            )
        if importe <= Decimal("0.00"):
            raise SGEException(400, 400, "El importe del rubro debe ser mayor a cero", "importe")

        periodo = db.get(PeriodoLectivo, id_periodo)
        if periodo is None:
            raise SGEException(404, 404, "El período lectivo indicado no existe", "id_periodo")

        existente = self.rubro_repo.find_by_codigo_and_periodo(db, codigo, id_periodo)
        if existente is not None:
            raise SGEException(
                409,
                409,
                f"Ya existe un rubro con el código '{codigo}' en el período lectivo seleccionado",
                "codigo",
            )

        rubro = Rubro(
            codigo=codigo,
            descripcion=descripcion,
            importe=importe,
            condicion_tributaria=condicion,
            id_periodo=id_periodo,
        )
        self.rubro_repo.save(db, rubro, commit=True)
        return self._serialize_rubro(rubro)

    def listar_rubros(
        self,
        db: Session,
        id_periodo: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        rubros = self.rubro_repo.find_by_periodo(db, id_periodo=id_periodo)
        return [self._serialize_rubro(r) for r in rubros]

    def obtener_rubro(self, db: Session, id_rubro: int) -> Dict[str, Any]:
        rubro = self.rubro_repo.find_by_id(db, id_rubro)
        if rubro is None:
            raise SGEException(404, 404, "Rubro no encontrado", "id_rubro")
        return self._serialize_rubro(rubro)

    def actualizar_rubro(
        self,
        db: Session,
        id_rubro: int,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        from app.model.academic_models import PeriodoLectivo

        rubro = self.rubro_repo.find_by_id(db, id_rubro)
        if rubro is None:
            raise SGEException(404, 404, "Rubro no encontrado", "id_rubro")

        nuevo_codigo = (
            str(payload["codigo"]).strip()
            if payload.get("codigo") is not None
            else rubro.codigo
        )
        nuevo_periodo = (
            payload["id_periodo"]
            if payload.get("id_periodo") is not None
            else rubro.id_periodo
        )

        if not nuevo_codigo:
            raise SGEException(400, 400, "El código del rubro no puede estar vacío", "codigo")

        if db.get(PeriodoLectivo, nuevo_periodo) is None:
            raise SGEException(404, 404, "El período lectivo indicado no existe", "id_periodo")

        duplicado = self.rubro_repo.find_by_codigo_and_periodo(db, nuevo_codigo, nuevo_periodo)
        if duplicado is not None and duplicado.id_rubro != rubro.id_rubro:
            raise SGEException(
                409,
                409,
                f"Ya existe otro rubro con el código '{nuevo_codigo}' en el período lectivo",
                "codigo",
            )

        rubro.codigo = nuevo_codigo
        rubro.id_periodo = nuevo_periodo

        if payload.get("descripcion") is not None:
            desc = str(payload["descripcion"]).strip()
            if not desc:
                raise SGEException(400, 400, "La descripción no puede estar vacía", "descripcion")
            rubro.descripcion = desc

        if payload.get("importe") is not None:
            imp = _to_money(payload["importe"], "importe")
            if imp <= Decimal("0.00"):
                raise SGEException(400, 400, "El importe del rubro debe ser mayor a cero", "importe")
            rubro.importe = imp

        if payload.get("condicion_tributaria") is not None:
            cond = str(payload["condicion_tributaria"]).strip().upper()
            if not cond:
                raise SGEException(
                    400,
                    400,
                    "La condición tributaria no puede estar vacía",
                    "condicion_tributaria",
                )
            rubro.condicion_tributaria = cond

        self.rubro_repo.save(db, rubro, commit=True)
        return self._serialize_rubro(rubro)

    def eliminar_rubro(self, db: Session, id_rubro: int) -> Dict[str, Any]:
        rubro = self.rubro_repo.find_by_id(db, id_rubro)
        if rubro is None:
            raise SGEException(404, 404, "Rubro no encontrado", "id_rubro")
        if self.rubro_repo.is_referenced_in_matricula(db, id_rubro):
            raise SGEException(
                409,
                409,
                "No se puede eliminar el rubro porque está asociado a una o más matrículas",
                "id_rubro",
            )
        serialized = self._serialize_rubro(rubro)
        self.rubro_repo.delete(db, rubro, commit=True)
        return serialized

    # ==================================================================
    # RF-019: Matrículas + Máquina de Estados (SDD 2.4.3, 2.4.4) + DA-02
    # ==================================================================

    def registrar_matricula(self, db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
        from app.model.academic_models import Grupo, GrupoAsignatura, NivelEducativo, PeriodoLectivo
        from app.model.config_models import Estudiante

        id_estudiante = payload.get("id_estudiante")
        id_periodo = payload.get("id_periodo")
        id_nivel = payload.get("id_nivel")
        id_grupo = payload.get("id_grupo")
        fecha_mat = payload.get("fecha") or date.today()
        estado_inicial = str(payload.get("estado") or "REGISTRADA").strip().upper()

        if estado_inicial not in ESTADOS_MATRICULA_INICIALES:
            raise SGEException(
                400,
                400,
                f"Estado inicial inválido '{estado_inicial}'. Permitidos al registrar: {sorted(ESTADOS_MATRICULA_INICIALES)}",
                "estado",
            )

        estudiante = db.get(Estudiante, id_estudiante)
        if estudiante is None:
            raise SGEException(
                404,
                404,
                "El estudiante indicado no se encuentra inscrito",
                "id_estudiante",
            )

        periodo = db.get(PeriodoLectivo, id_periodo)
        if periodo is None:
            raise SGEException(404, 404, "El período lectivo indicado no existe", "id_periodo")

        nivel = db.get(NivelEducativo, id_nivel)
        if nivel is None:
            raise SGEException(404, 404, "El nivel educativo indicado no existe", "id_nivel")

        grupo = db.get(Grupo, id_grupo)
        if grupo is None:
            raise SGEException(404, 404, "El grupo indicado no existe", "id_grupo")

        if grupo.estado != "ACTIVO":
            raise SGEException(
                400,
                400,
                f"El grupo '{grupo.nombre}' no se encuentra en estado ACTIVO",
                "id_grupo",
            )

        if grupo.id_periodo != id_periodo:
            raise SGEException(
                400,
                400,
                "El grupo seleccionado no pertenece al período lectivo especificado",
                "id_grupo",
            )

        if grupo.id_nivel != id_nivel:
            raise SGEException(
                400,
                400,
                "El grupo seleccionado no corresponde al nivel educativo especificado",
                "id_grupo",
            )

        # DA-02 Validador 1: Prohibir doble matrícula ACTIVA o REGISTRADA en el mismo período
        matricula_existente = self.matricula_repo.find_active_by_estudiante_and_periodo(
            db,
            id_estudiante=id_estudiante,
            id_periodo=id_periodo,
        )
        if matricula_existente is not None:
            raise SGEException(
                409,
                409,
                (
                    f"El estudiante ya posee una matrícula en estado {matricula_existente.estado} "
                    f"(ID {matricula_existente.id_matricula}) para el período lectivo seleccionado"
                ),
                "id_estudiante",
            )

        # DA-02 Validador 2: Control de cupo disponible en el grupo
        ocupados = self.matricula_repo.count_occupying_cupo_by_grupo(db, id_grupo)
        if ocupados >= grupo.cupo:
            raise SGEException(
                409,
                409,
                f"El grupo '{grupo.nombre}' alcanzó su cupo máximo ({ocupados}/{grupo.cupo})",
                "id_grupo",
            )

        # Resolver asignaturas ofertadas del grupo (GrupoAsignatura)
        grupo_asig_ids_req = payload.get("grupo_asignatura_ids")
        if grupo_asig_ids_req is not None and len(grupo_asig_ids_req) > 0:
            unique_ga_ids = list(dict.fromkeys(grupo_asig_ids_req))
            grupo_asignaturas = []
            for ga_id in unique_ga_ids:
                ga = db.get(GrupoAsignatura, ga_id)
                if ga is None or ga.id_grupo != id_grupo:
                    raise SGEException(
                        400,
                        400,
                        f"La asignatura ofertada {ga_id} no pertenece al grupo seleccionado",
                        "grupo_asignatura_ids",
                    )
                grupo_asignaturas.append(ga)
        else:
            grupo_asignaturas = (
                db.query(GrupoAsignatura)
                .filter(GrupoAsignatura.id_grupo == id_grupo)
                .all()
            )

        # Resolver rubros a asociar a la matrícula
        rubros_req = payload.get("rubros") or []
        rubro_ids_req = payload.get("rubro_ids") or []
        rubros_a_crear: List[Tuple[Rubro, Decimal]] = []

        for rid in rubro_ids_req:
            rubro = self.rubro_repo.find_by_id(db, rid)
            if rubro is None:
                raise SGEException(404, 404, f"El rubro {rid} no existe", "rubro_ids")
            if rubro.id_periodo != id_periodo:
                raise SGEException(
                    400,
                    400,
                    f"El rubro '{rubro.codigo}' no pertenece al período lectivo seleccionado",
                    "rubro_ids",
                )
            rubros_a_crear.append((rubro, _to_money(rubro.importe)))

        for r_item in rubros_req:
            rid = r_item["id_rubro"]
            rubro = self.rubro_repo.find_by_id(db, rid)
            if rubro is None:
                raise SGEException(404, 404, f"El rubro {rid} no existe", "rubros")
            if rubro.id_periodo != id_periodo:
                raise SGEException(
                    400,
                    400,
                    f"El rubro '{rubro.codigo}' no pertenece al período lectivo seleccionado",
                    "rubros",
                )
            importe_item = (
                _to_money(r_item["importe"], "importe")
                if r_item.get("importe") is not None
                else _to_money(rubro.importe)
            )
            if importe_item <= Decimal("0.00"):
                raise SGEException(
                    400,
                    400,
                    "El importe de cada rubro asociado debe ser mayor a cero",
                    "rubros",
                )
            rubros_a_crear.append((rubro, importe_item))

        try:
            matricula = Matricula(
                fecha=fecha_mat,
                estado=estado_inicial,
                id_estudiante=id_estudiante,
                id_periodo=id_periodo,
                id_nivel=id_nivel,
                id_grupo=id_grupo,
            )
            self.matricula_repo.save(db, matricula, commit=False)

            for ga in grupo_asignaturas:
                ma = MatriculaAsignatura(
                    id_matricula=matricula.id_matricula,
                    id_grupo_asignatura=ga.id_grupo_asignatura,
                )
                self.matricula_asig_repo.save(db, ma, commit=False)

            for rubro, imp in rubros_a_crear:
                mr = MatriculaRubro(
                    id_matricula=matricula.id_matricula,
                    id_rubro=rubro.id_rubro,
                    importe=imp,
                )
                self.matricula_rubro_repo.save(db, mr, commit=False)

            db.commit()
            db.refresh(matricula)
        except SGEException:
            db.rollback()
            raise
        except Exception as exc:
            db.rollback()
            raise SGEException(
                500,
                500,
                "Ocurrió un error interno al registrar la matrícula",
                "matricula",
            ) from exc

        return self._serialize_matricula(db, matricula)

    def listar_matriculas(
        self,
        db: Session,
        id_estudiante: Optional[int] = None,
        id_periodo: Optional[int] = None,
        id_grupo: Optional[int] = None,
        estado: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        matriculas = self.matricula_repo.find_by_filters(
            db,
            id_estudiante=id_estudiante,
            id_periodo=id_periodo,
            id_grupo=id_grupo,
            estado=estado,
        )
        return [self._serialize_matricula(db, m) for m in matriculas]

    def obtener_matricula(self, db: Session, id_matricula: int) -> Dict[str, Any]:
        matricula = self.matricula_repo.find_by_id(db, id_matricula)
        if matricula is None:
            raise SGEException(404, 404, "Matrícula no encontrada", "id_matricula")
        return self._serialize_matricula(db, matricula)

    def cambiar_estado_matricula(
        self,
        db: Session,
        id_matricula: int,
        nuevo_estado: str,
    ) -> Dict[str, Any]:
        from app.model.academic_models import Grupo

        matricula = self.matricula_repo.find_by_id(db, id_matricula)
        if matricula is None:
            raise SGEException(404, 404, "Matrícula no encontrada", "id_matricula")

        destino = str(nuevo_estado or "").strip().upper()
        if destino not in ESTADOS_MATRICULA_VALIDOS:
            raise SGEException(
                400,
                400,
                f"Estado de matrícula inválido: '{destino}'. Estados válidos: {sorted(ESTADOS_MATRICULA_VALIDOS)}",
                "estado",
            )

        permitidos = TRANSICIONES_MATRICULA.get(matricula.estado, set())
        if destino not in permitidos:
            raise SGEException(
                409,
                409,
                (
                    f"Transición de estado no permitida según SDD 2.4.4: "
                    f"'{matricula.estado}' -> '{destino}'"
                ),
                "estado",
            )

        if destino in ("REGISTRADA", "ACTIVA"):
            dup = self.matricula_repo.find_active_by_estudiante_and_periodo(
                db,
                id_estudiante=matricula.id_estudiante,
                id_periodo=matricula.id_periodo,
                exclude_matricula_id=matricula.id_matricula,
            )
            if dup is not None:
                raise SGEException(
                    409,
                    409,
                    "El estudiante ya posee otra matrícula activa o registrada en este período",
                    "id_estudiante",
                )

            grupo = db.get(Grupo, matricula.id_grupo)
            if grupo is not None:
                ocupados = self.matricula_repo.count_occupying_cupo_by_grupo(
                    db,
                    matricula.id_grupo,
                    exclude_matricula_id=matricula.id_matricula,
                )
                if ocupados >= grupo.cupo:
                    raise SGEException(
                        409,
                        409,
                        f"El grupo '{grupo.nombre}' no tiene cupo disponible",
                        "id_grupo",
                    )

        matricula.estado = destino
        self.matricula_repo.save(db, matricula, commit=True)
        return self._serialize_matricula(db, matricula)

    # ==================================================================
    # Motor atómico DA-01: Caja + Contabilidad Partida Doble
    # ==================================================================

    def _resolver_cuenta_contable(
        self,
        db: Session,
        id_cuenta: Optional[int] = None,
        codigo_default: Optional[str] = None,
        campo: str = "id_cuenta",
    ):
        from app.model.config_models import CuentaContable

        if id_cuenta is not None:
            cuenta = db.get(CuentaContable, id_cuenta)
            if cuenta is None:
                raise SGEException(
                    400,
                    400,
                    f"La cuenta contable con ID {id_cuenta} no existe en el plan de cuentas",
                    campo,
                )
            return cuenta

        if codigo_default is not None:
            cuenta = (
                db.query(CuentaContable)
                .filter(CuentaContable.codigo == codigo_default)
                .first()
            )
            if cuenta is None:
                raise SGEException(
                    400,
                    400,
                    (
                        f"No existe la cuenta contable por defecto '{codigo_default}' "
                        "en el plan de cuentas. Registre la cuenta o especifique id_cuenta_debe/id_cuenta_haber."
                    ),
                    campo,
                )
            return cuenta

        raise SGEException(400, 400, "Debe especificar una cuenta contable válida", campo)

    def _registrar_movimiento_y_asiento_sin_commit(
        self,
        db: Session,
        *,
        fecha_mov: date,
        hora_mov: time,
        concepto: str,
        respaldo: str,
        importe: Decimal,
        tipo: str,
        id_responsable: int,
        id_caja: Optional[int] = None,
        id_pago: Optional[int] = None,
        id_movimiento_origen: Optional[int] = None,
        id_cuenta_debe: Optional[int] = None,
        id_cuenta_haber: Optional[int] = None,
        detalles_asiento: Optional[List[Dict[str, Any]]] = None,
        descripcion_asiento: Optional[str] = None,
    ) -> Tuple[MovimientoCaja, AsientoContable, Caja]:
        """Inserta MovimientoCaja, actualiza Caja.saldo y genera AsientoContable balanceado.

        NO realiza commit: el método llamador envuelve toda la operación en una
        única transacción ACID (DA-01) y ejecuta rollback ante cualquier error.
        """
        from app.model.config_models import CuentaContable

        tipo_norm = str(tipo or "").strip().upper()
        if tipo_norm not in TIPOS_MOVIMIENTO_VALIDOS:
            raise SGEException(
                400,
                400,
                f"Tipo de movimiento inválido '{tipo_norm}'. Debe ser INGRESO o EGRESO",
                "tipo",
            )

        importe_dec = _to_money(importe, "importe")
        if importe_dec <= Decimal("0.00"):
            raise SGEException(
                400,
                400,
                "El importe del movimiento debe ser mayor a cero",
                "importe",
            )

        if not str(concepto or "").strip():
            raise SGEException(400, 400, "El concepto del movimiento es obligatorio", "concepto")
        if not str(respaldo or "").strip():
            raise SGEException(400, 400, "El respaldo del movimiento es obligatorio", "respaldo")

        # Resolver o inicializar Caja
        if id_caja is not None:
            caja = self.caja_repo.find_by_id(db, id_caja)
            if caja is None:
                raise SGEException(404, 404, f"La caja con ID {id_caja} no existe", "id_caja")
        else:
            caja = self.caja_repo.find_default(db)
            if caja is None:
                caja = Caja(saldo=Decimal("0.00"))
                self.caja_repo.save(db, caja, commit=False)

        saldo_actual = _to_money(caja.saldo)
        if tipo_norm == "EGRESO" and saldo_actual < importe_dec:
            raise SGEException(
                409,
                409,
                (
                    f"Saldo insuficiente en caja (disponible: {saldo_actual}, "
                    f"requerido: {importe_dec})"
                ),
                "importe",
            )

        # Construir y validar líneas del asiento contable (Partida Doble DA-01)
        lineas_validadas: List[Tuple[int, Decimal, Decimal]] = []

        if detalles_asiento is not None and len(detalles_asiento) > 0:
            if len(detalles_asiento) < 2:
                raise SGEException(
                    400,
                    400,
                    "El asiento contable debe contener al menos 2 líneas (Debe y Haber)",
                    "detalles_asiento",
                )
            for idx, linea in enumerate(detalles_asiento):
                cid = linea.get("id_cuenta")
                if cid is None or db.get(CuentaContable, cid) is None:
                    raise SGEException(
                        400,
                        400,
                        f"La cuenta contable de la línea {idx + 1} (ID {cid}) no existe",
                        "detalles_asiento",
                    )
                debe = _to_money(linea.get("debe", 0), "debe")
                haber = _to_money(linea.get("haber", 0), "haber")
                if debe < Decimal("0.00") or haber < Decimal("0.00"):
                    raise SGEException(
                        400,
                        400,
                        "Los valores de Debe y Haber no pueden ser negativos",
                        "detalles_asiento",
                    )
                if debe == Decimal("0.00") and haber == Decimal("0.00"):
                    raise SGEException(
                        400,
                        400,
                        "Cada línea del asiento debe tener un importe mayor a cero en Debe o Haber",
                        "detalles_asiento",
                    )
                lineas_validadas.append((int(cid), debe, haber))
        else:
            if tipo_norm == "INGRESO":
                cuenta_debe = self._resolver_cuenta_contable(
                    db,
                    id_cuenta=id_cuenta_debe,
                    codigo_default=CODIGO_CUENTA_CAJA_DEFAULT,
                    campo="id_cuenta_debe",
                )
                cuenta_haber = self._resolver_cuenta_contable(
                    db,
                    id_cuenta=id_cuenta_haber,
                    codigo_default=CODIGO_CUENTA_INGRESOS_DEFAULT,
                    campo="id_cuenta_haber",
                )
            else:
                cuenta_debe = self._resolver_cuenta_contable(
                    db,
                    id_cuenta=id_cuenta_debe,
                    codigo_default=CODIGO_CUENTA_EGRESOS_DEFAULT,
                    campo="id_cuenta_debe",
                )
                cuenta_haber = self._resolver_cuenta_contable(
                    db,
                    id_cuenta=id_cuenta_haber,
                    codigo_default=CODIGO_CUENTA_CAJA_DEFAULT,
                    campo="id_cuenta_haber",
                )

            lineas_validadas = [
                (cuenta_debe.id_cuenta, importe_dec, Decimal("0.00")),
                (cuenta_haber.id_cuenta, Decimal("0.00"), importe_dec),
            ]

        total_debe = sum((l[1] for l in lineas_validadas), Decimal("0.00"))
        total_haber = sum((l[2] for l in lineas_validadas), Decimal("0.00"))

        if total_debe <= Decimal("0.00") or total_debe != total_haber:
            raise SGEException(
                400,
                400,
                (
                    f"Asiento contable descuadrado: Total Debe ({total_debe}) "
                    f"!= Total Haber ({total_haber}). Se revierte toda la operación (DA-01)."
                ),
                "detalles_asiento",
            )

        # Persistir MovimientoCaja y actualizar saldo de Caja
        movimiento = MovimientoCaja(
            fecha=fecha_mov,
            hora=hora_mov,
            concepto=concepto.strip(),
            respaldo=respaldo.strip(),
            importe=importe_dec,
            tipo=tipo_norm,
            estado="CONFIRMADO",
            id_caja=caja.id_caja,
            id_pago=id_pago,
            id_responsable=id_responsable,
            id_movimiento_origen=id_movimiento_origen,
        )
        self.movimiento_repo.save(db, movimiento, commit=False)

        if tipo_norm == "INGRESO":
            caja.saldo = saldo_actual + importe_dec
        else:
            caja.saldo = saldo_actual - importe_dec
        self.caja_repo.save(db, caja, commit=False)

        # Persistir AsientoContable y sus DetalleAsiento
        asiento = AsientoContable(
            fecha=fecha_mov,
            descripcion=(descripcion_asiento or f"{tipo_norm} Caja - {concepto.strip()}")[:255],
            total_debe=total_debe,
            total_haber=total_haber,
            id_movimiento=movimiento.id_movimiento,
        )
        self.asiento_repo.save(db, asiento, commit=False)

        for id_cuenta, debe, haber in lineas_validadas:
            det = DetalleAsiento(
                debe=debe,
                haber=haber,
                id_asiento=asiento.id_asiento,
                id_cuenta=id_cuenta,
            )
            self.detalle_asiento_repo.save(db, det, commit=False)

        return movimiento, asiento, caja

    def _revertir_movimiento_sin_commit(
        self,
        db: Session,
        movimiento: MovimientoCaja,
        motivo: str,
        id_responsable: int,
        respaldo_custom: Optional[str] = None,
    ) -> Tuple[MovimientoCaja, AsientoContable, Caja]:
        """Crea contra-movimiento trazable y contra-asiento invertido sin hacer commit."""
        if movimiento.estado == "REVERTIDO":
            raise SGEException(
                409,
                409,
                f"El movimiento de caja #{movimiento.id_movimiento} ya fue revertido anteriormente",
                "id_movimiento",
            )

        if self.movimiento_repo.find_reversion_by_origen(db, movimiento.id_movimiento) is not None:
            raise SGEException(
                409,
                409,
                f"El movimiento de caja #{movimiento.id_movimiento} ya posee un movimiento de reversión",
                "id_movimiento",
            )

        asiento_orig = self.asiento_repo.find_by_movimiento(db, movimiento.id_movimiento)
        detalles_orig = (
            self.detalle_asiento_repo.find_by_asiento(db, asiento_orig.id_asiento)
            if asiento_orig is not None
            else []
        )

        detalles_invertidos: Optional[List[Dict[str, Any]]] = None
        if len(detalles_orig) >= 2:
            detalles_invertidos = [
                {
                    "id_cuenta": d.id_cuenta,
                    "debe": _to_money(d.haber),
                    "haber": _to_money(d.debe),
                }
                for d in detalles_orig
            ]

        tipo_contra = "EGRESO" if movimiento.tipo == "INGRESO" else "INGRESO"
        motivo_limpio = str(motivo or "Reversión operativa").strip()
        concepto_rev = f"Reversión mov. #{movimiento.id_movimiento}: {motivo_limpio}"
        respaldo_rev = respaldo_custom or f"REV-{movimiento.id_movimiento}"

        # Marcar movimiento original como REVERTIDO
        movimiento.estado = "REVERTIDO"
        self.movimiento_repo.save(db, movimiento, commit=False)

        ahora = datetime.now()
        mov_rev, asiento_rev, caja = self._registrar_movimiento_y_asiento_sin_commit(
            db,
            fecha_mov=ahora.date(),
            hora_mov=ahora.time().replace(microsecond=0),
            concepto=concepto_rev,
            respaldo=respaldo_rev,
            importe=_to_money(movimiento.importe),
            tipo=tipo_contra,
            id_responsable=id_responsable,
            id_caja=movimiento.id_caja,
            id_pago=None,
            id_movimiento_origen=movimiento.id_movimiento,
            detalles_asiento=detalles_invertidos,
            descripcion_asiento=f"Asiento de reversión mov. #{movimiento.id_movimiento}: {motivo_limpio}",
        )
        return mov_rev, asiento_rev, caja

    # ==================================================================
    # RF-020 y RF-022: Pagos y Emisión / Anulación de Comprobantes
    # ==================================================================

    def registrar_pago(
        self,
        db: Session,
        payload: Dict[str, Any],
        current_user: Any,
    ) -> Dict[str, Any]:
        fecha_pago = payload.get("fecha") or date.today()
        pagador = str(payload.get("pagador", "")).strip()
        identificacion_pagador = str(payload.get("identificacion_pagador", "")).strip()
        forma_pago = str(payload.get("forma_pago", "")).strip().upper()
        estado_pago = str(payload.get("estado") or "CONFIRMADO").strip().upper()
        id_matricula = payload.get("id_matricula")
        detalles_req = payload.get("detalles") or []

        if not pagador:
            raise SGEException(400, 400, "El nombre del pagador es obligatorio", "pagador")
        if not identificacion_pagador:
            raise SGEException(
                400,
                400,
                "La identificación del pagador es obligatoria",
                "identificacion_pagador",
            )
        if not forma_pago:
            raise SGEException(400, 400, "La forma de pago es obligatoria", "forma_pago")
        if estado_pago not in ("CONFIRMADO", "PENDIENTE"):
            raise SGEException(
                400,
                400,
                "El estado inicial del pago debe ser CONFIRMADO o PENDIENTE",
                "estado",
            )
        if len(detalles_req) == 0:
            raise SGEException(
                400,
                400,
                "Debe incluir al menos una línea de detalle en el pago",
                "detalles",
            )

        matricula = None
        if id_matricula is not None:
            matricula = self.matricula_repo.find_by_id(db, id_matricula)
            if matricula is None:
                raise SGEException(
                    404,
                    404,
                    "La matrícula indicada no existe",
                    "id_matricula",
                )
            if matricula.estado in ("RECHAZADA", "CANCELADA"):
                raise SGEException(
                    409,
                    409,
                    f"No se puede registrar un pago sobre una matrícula en estado {matricula.estado}",
                    "id_matricula",
                )

        # Validar y calcular totales de detalles
        detalles_calculados: List[Dict[str, Any]] = []
        total_subtotal = Decimal("0.00")
        total_impuestos = Decimal("0.00")

        for item in detalles_req:
            concepto = str(item.get("concepto", "")).strip()
            if not concepto:
                raise SGEException(
                    400,
                    400,
                    "Cada detalle de pago debe incluir un concepto",
                    "detalles",
                )
            subtotal = _to_money(item.get("subtotal"), "subtotal")
            if subtotal <= Decimal("0.00"):
                raise SGEException(
                    400,
                    400,
                    "El subtotal de cada detalle debe ser mayor a cero",
                    "subtotal",
                )

            id_mat_rubro = item.get("id_matricula_rubro")
            rubro_asociado = None
            if id_mat_rubro is not None:
                mat_rubro = self.matricula_rubro_repo.find_by_id(db, id_mat_rubro)
                if mat_rubro is None:
                    raise SGEException(
                        404,
                        404,
                        f"El rubro de matrícula {id_mat_rubro} no existe",
                        "id_matricula_rubro",
                    )
                if id_matricula is not None and mat_rubro.id_matricula != id_matricula:
                    raise SGEException(
                        400,
                        400,
                        f"El rubro de matrícula {id_mat_rubro} no pertenece a la matrícula {id_matricula}",
                        "id_matricula_rubro",
                    )
                rubro_asociado = self.rubro_repo.find_by_id(db, mat_rubro.id_rubro)

            if item.get("impuesto") is not None:
                impuesto = _to_money(item["impuesto"], "impuesto")
                if impuesto < Decimal("0.00"):
                    raise SGEException(
                        400,
                        400,
                        "El impuesto no puede ser negativo",
                        "impuesto",
                    )
            elif rubro_asociado is not None:
                impuesto = _calcular_impuesto_condicion(
                    subtotal,
                    rubro_asociado.condicion_tributaria,
                )
            else:
                impuesto = Decimal("0.00")

            total_subtotal += subtotal
            total_impuestos += impuesto
            detalles_calculados.append(
                {
                    "concepto": concepto,
                    "subtotal": subtotal,
                    "impuesto": impuesto,
                    "id_matricula_rubro": id_mat_rubro,
                }
            )

        total_pago = total_subtotal + total_impuestos

        serie = (
            str(payload.get("serie")).strip()
            if payload.get("serie")
            else _obtener_serie_comprobante_default(db)
        )
        tipo_comp = (
            str(payload.get("tipo_comprobante")).strip().upper()
            if payload.get("tipo_comprobante")
            else _obtener_parametro(db, "TIPO_COMPROBANTE_DEFAULT", "FACTURA").upper()
        )

        # Transacción única ACID (DA-01)
        try:
            pago = Pago(
                fecha=fecha_pago,
                pagador=pagador,
                identificacion_pagador=identificacion_pagador,
                forma_pago=forma_pago,
                importe=total_pago,
                estado=estado_pago,
                id_matricula=id_matricula,
            )
            self.pago_repo.save(db, pago, commit=False)

            for det in detalles_calculados:
                detalle_model = DetallePago(
                    concepto=det["concepto"],
                    subtotal=det["subtotal"],
                    impuesto=det["impuesto"],
                    id_pago=pago.id_pago,
                    id_matricula_rubro=det["id_matricula_rubro"],
                )
                self.detalle_pago_repo.save(db, detalle_model, commit=False)

            if estado_pago == "CONFIRMADO":
                numero = self.comprobante_repo.get_next_numero(db, serie)
                comprobante = Comprobante(
                    serie=serie,
                    numero=numero,
                    fecha=fecha_pago,
                    tipo=tipo_comp,
                    estado="EMITIDO",
                    subtotal=total_subtotal,
                    impuestos=total_impuestos,
                    total=total_pago,
                    id_pago=pago.id_pago,
                )
                self.comprobante_repo.save(db, comprobante, commit=False)

                concepto_caja = (
                    f"Pago matrícula #{id_matricula} - {pagador}"
                    if id_matricula is not None
                    else f"Ingreso institucional - {detalles_calculados[0]['concepto']}"
                )
                self._registrar_movimiento_y_asiento_sin_commit(
                    db,
                    fecha_mov=fecha_pago,
                    hora_mov=datetime.now().time().replace(microsecond=0),
                    concepto=concepto_caja,
                    respaldo=f"{serie}-{numero}",
                    importe=total_pago,
                    tipo="INGRESO",
                    id_responsable=current_user.id_usuario,
                    id_caja=payload.get("id_caja"),
                    id_pago=pago.id_pago,
                    id_cuenta_debe=payload.get("id_cuenta_debe"),
                    id_cuenta_haber=payload.get("id_cuenta_haber"),
                    descripcion_asiento=f"Comprobante {tipo_comp} {serie}-{numero} ({pagador})",
                )

                # Si el pago corresponde a una matrícula REGISTRADA, activarla automáticamente
                if matricula is not None and matricula.estado == "REGISTRADA":
                    matricula.estado = "ACTIVA"
                    self.matricula_repo.save(db, matricula, commit=False)

            db.commit()
            db.refresh(pago)
        except SGEException:
            db.rollback()
            raise
        except Exception as exc:
            db.rollback()
            raise SGEException(
                500,
                500,
                "Ocurrió un error interno al procesar el pago y su registro contable",
                "pago",
            ) from exc

        return self._serialize_pago(db, pago)

    def confirmar_pago(
        self,
        db: Session,
        id_pago: int,
        payload: Dict[str, Any],
        current_user: Any,
    ) -> Dict[str, Any]:
        pago = self.pago_repo.find_by_id(db, id_pago)
        if pago is None:
            raise SGEException(404, 404, "Pago no encontrado", "id_pago")
        if pago.estado == "CONFIRMADO":
            raise SGEException(409, 409, "El pago ya se encuentra confirmado", "estado")
        if pago.estado == "ANULADO":
            raise SGEException(409, 409, "No se puede confirmar un pago anulado", "estado")

        detalles = self.detalle_pago_repo.find_by_pago(db, pago.id_pago)
        total_subtotal = sum((_to_money(d.subtotal) for d in detalles), Decimal("0.00"))
        total_impuestos = sum((_to_money(d.impuesto) for d in detalles), Decimal("0.00"))
        total_pago = total_subtotal + total_impuestos

        serie = (
            str(payload.get("serie")).strip()
            if payload.get("serie")
            else _obtener_serie_comprobante_default(db)
        )
        tipo_comp = (
            str(payload.get("tipo_comprobante")).strip().upper()
            if payload.get("tipo_comprobante")
            else _obtener_parametro(db, "TIPO_COMPROBANTE_DEFAULT", "FACTURA").upper()
        )

        try:
            pago.estado = "CONFIRMADO"
            self.pago_repo.save(db, pago, commit=False)

            numero = self.comprobante_repo.get_next_numero(db, serie)
            comprobante = Comprobante(
                serie=serie,
                numero=numero,
                fecha=date.today(),
                tipo=tipo_comp,
                estado="EMITIDO",
                subtotal=total_subtotal,
                impuestos=total_impuestos,
                total=total_pago,
                id_pago=pago.id_pago,
            )
            self.comprobante_repo.save(db, comprobante, commit=False)

            concepto_caja = (
                f"Confirmación pago matrícula #{pago.id_matricula} - {pago.pagador}"
                if pago.id_matricula is not None
                else f"Confirmación ingreso - {pago.pagador}"
            )
            self._registrar_movimiento_y_asiento_sin_commit(
                db,
                fecha_mov=date.today(),
                hora_mov=datetime.now().time().replace(microsecond=0),
                concepto=concepto_caja,
                respaldo=f"{serie}-{numero}",
                importe=total_pago,
                tipo="INGRESO",
                id_responsable=current_user.id_usuario,
                id_caja=payload.get("id_caja"),
                id_pago=pago.id_pago,
                id_cuenta_debe=payload.get("id_cuenta_debe"),
                id_cuenta_haber=payload.get("id_cuenta_haber"),
                descripcion_asiento=f"Comprobante {tipo_comp} {serie}-{numero} ({pago.pagador})",
            )

            if pago.id_matricula is not None:
                matricula = self.matricula_repo.find_by_id(db, pago.id_matricula)
                if matricula is not None and matricula.estado == "REGISTRADA":
                    matricula.estado = "ACTIVA"
                    self.matricula_repo.save(db, matricula, commit=False)

            db.commit()
            db.refresh(pago)
        except SGEException:
            db.rollback()
            raise
        except Exception as exc:
            db.rollback()
            raise SGEException(
                500,
                500,
                "Ocurrió un error interno al confirmar el pago y su registro contable",
                "pago",
            ) from exc

        return self._serialize_pago(db, pago)

    def listar_pagos(
        self,
        db: Session,
        id_matricula: Optional[int] = None,
        estado: Optional[str] = None,
        fecha_inicio: Optional[date] = None,
        fecha_fin: Optional[date] = None,
    ) -> List[Dict[str, Any]]:
        pagos = self.pago_repo.find_by_filters(
            db,
            id_matricula=id_matricula,
            estado=estado,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
        )
        return [self._serialize_pago(db, p) for p in pagos]

    def obtener_pago(self, db: Session, id_pago: int) -> Dict[str, Any]:
        pago = self.pago_repo.find_by_id(db, id_pago)
        if pago is None:
            raise SGEException(404, 404, "Pago no encontrado", "id_pago")
        return self._serialize_pago(db, pago)

    def listar_comprobantes(
        self,
        db: Session,
        fecha_inicio: Optional[date] = None,
        fecha_fin: Optional[date] = None,
        estado: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        comprobantes = self.comprobante_repo.find_by_date_range(
            db,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            estado=estado,
        )
        return [self._serialize_comprobante(db, c, include_detalles=False) for c in comprobantes]

    def obtener_comprobante(self, db: Session, id_comprobante: int) -> Dict[str, Any]:
        comp = self.comprobante_repo.find_by_id(db, id_comprobante)
        if comp is None:
            raise SGEException(404, 404, "Comprobante no encontrado", "id_comprobante")
        return self._serialize_comprobante(db, comp, include_detalles=True)

    def generar_comprobante_pdf(self, db: Session, id_comprobante: int) -> Tuple[bytes, str]:
        data = self.obtener_comprobante(db, id_comprobante)
        pdf = _build_pdf_base(
            title=f"{data['tipo']} No. {data['numero_completo']}",
            subtitle=f"Fecha de emisión: {data['fecha']} | Estado: {data['estado']}",
        )
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, _pdf_safe(f"Pagador: {data['pagador']}"), new_x="LMARGIN", new_y="NEXT")
        pdf.cell(
            0,
            6,
            _pdf_safe(f"Identificación: {data['identificacion_pagador']} | Forma de pago: {data['forma_pago']}"),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        if data.get("id_matricula") is not None:
            pdf.cell(
                0,
                6,
                _pdf_safe(f"Matrícula asociada: #{data['id_matricula']}"),
                new_x="LMARGIN",
                new_y="NEXT",
            )
        pdf.ln(4)

        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(95, 7, _pdf_safe("Concepto"), border=1)
        pdf.cell(30, 7, _pdf_safe("Subtotal"), border=1, align="R")
        pdf.cell(30, 7, _pdf_safe("Impuesto"), border=1, align="R")
        pdf.cell(35, 7, _pdf_safe("Total"), border=1, align="R", new_x="LMARGIN", new_y="NEXT")

        pdf.set_font("Helvetica", "", 9)
        for det in data.get("detalles", []):
            pdf.cell(95, 7, _pdf_safe(det["concepto"][:52]), border=1)
            pdf.cell(30, 7, f"{det['subtotal']:.2f}", border=1, align="R")
            pdf.cell(30, 7, f"{det['impuesto']:.2f}", border=1, align="R")
            pdf.cell(35, 7, f"{det['total']:.2f}", border=1, align="R", new_x="LMARGIN", new_y="NEXT")

        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(155, 7, _pdf_safe("Subtotal:"), align="R")
        pdf.cell(35, 7, f"{data['subtotal']:.2f}", align="R", new_x="LMARGIN", new_y="NEXT")
        pdf.cell(155, 7, _pdf_safe("Impuestos:"), align="R")
        pdf.cell(35, 7, f"{data['impuestos']:.2f}", align="R", new_x="LMARGIN", new_y="NEXT")
        pdf.cell(155, 7, _pdf_safe("TOTAL A PAGAR:"), align="R")
        pdf.cell(35, 7, f"{data['total']:.2f}", align="R", new_x="LMARGIN", new_y="NEXT")

        filename = f"comprobante_{data['numero_completo']}.pdf"
        return _pdf_to_bytes(pdf), filename

    def anular_comprobante(
        self,
        db: Session,
        id_comprobante: int,
        motivo: str,
        current_user: Any,
    ) -> Dict[str, Any]:
        comp = self.comprobante_repo.find_by_id(db, id_comprobante)
        if comp is None:
            raise SGEException(404, 404, "Comprobante no encontrado", "id_comprobante")
        if comp.estado == "ANULADO":
            raise SGEException(409, 409, "El comprobante ya se encuentra anulado", "estado")

        pago = self.pago_repo.find_by_id(db, comp.id_pago)
        movimiento = (
            self.movimiento_repo.find_by_pago(db, pago.id_pago)
            if pago is not None
            else None
        )

        motivo_limpio = str(motivo or "Anulación de comprobante").strip()
        mov_reversion = None

        try:
            comp.estado = "ANULADO"
            self.comprobante_repo.save(db, comp, commit=False)

            if pago is not None:
                pago.estado = "ANULADO"
                self.pago_repo.save(db, pago, commit=False)

            if movimiento is not None and movimiento.estado == "CONFIRMADO":
                mov_reversion, _, _ = self._revertir_movimiento_sin_commit(
                    db,
                    movimiento=movimiento,
                    motivo=f"Anulación comprobante {comp.serie}-{comp.numero}: {motivo_limpio}",
                    id_responsable=current_user.id_usuario,
                    respaldo_custom=f"ANUL-{comp.serie}-{comp.numero}",
                )

            db.commit()
            db.refresh(comp)
        except SGEException:
            db.rollback()
            raise
        except Exception as exc:
            db.rollback()
            raise SGEException(
                500,
                500,
                "Ocurrió un error interno al anular el comprobante y revertir sus movimientos",
                "comprobante",
            ) from exc

        result = self._serialize_comprobante(db, comp, include_detalles=True)
        result["id_movimiento_reversion"] = (
            mov_reversion.id_movimiento if mov_reversion is not None else None
        )
        return result

    # ==================================================================
    # RF-023 y RF-024: Caja y Contabilidad Automática (DA-01)
    # ==================================================================

    def crear_caja(self, db: Session, saldo_inicial: Any = Decimal("0.00")) -> Dict[str, Any]:
        saldo_dec = _to_money(saldo_inicial, "saldo")
        if saldo_dec < Decimal("0.00"):
            raise SGEException(
                400,
                400,
                "El saldo inicial de caja no puede ser negativo",
                "saldo",
            )
        caja = Caja(saldo=saldo_dec)
        self.caja_repo.save(db, caja, commit=True)
        return self._serialize_caja(caja)

    def listar_cajas(self, db: Session) -> List[Dict[str, Any]]:
        cajas = self.caja_repo.find_all(db)
        return [self._serialize_caja(c) for c in cajas]

    def obtener_caja(self, db: Session, id_caja: int) -> Dict[str, Any]:
        caja = self.caja_repo.find_by_id(db, id_caja)
        if caja is None:
            raise SGEException(404, 404, "Caja no encontrada", "id_caja")
        return self._serialize_caja(caja)

    def registrar_movimiento_caja(
        self,
        db: Session,
        payload: Dict[str, Any],
        current_user: Any,
    ) -> Dict[str, Any]:
        ahora = datetime.now()
        fecha_mov = payload.get("fecha") or ahora.date()
        hora_mov = payload.get("hora") or ahora.time().replace(microsecond=0)

        try:
            movimiento, _, _ = self._registrar_movimiento_y_asiento_sin_commit(
                db,
                fecha_mov=fecha_mov,
                hora_mov=hora_mov,
                concepto=payload.get("concepto", ""),
                respaldo=payload.get("respaldo", ""),
                importe=payload.get("importe"),
                tipo=payload.get("tipo", ""),
                id_responsable=current_user.id_usuario,
                id_caja=payload.get("id_caja"),
                id_pago=None,
                id_movimiento_origen=None,
                id_cuenta_debe=payload.get("id_cuenta_debe"),
                id_cuenta_haber=payload.get("id_cuenta_haber"),
                detalles_asiento=payload.get("detalles_asiento"),
                descripcion_asiento=payload.get("descripcion_asiento"),
            )
            db.commit()
            db.refresh(movimiento)
        except SGEException:
            db.rollback()
            raise
        except Exception as exc:
            db.rollback()
            raise SGEException(
                500,
                500,
                "Ocurrió un error interno al registrar el movimiento de caja y su asiento contable",
                "movimiento_caja",
            ) from exc

        return self._serialize_movimiento(db, movimiento, include_asiento=True)

    def listar_movimientos_caja(
        self,
        db: Session,
        id_caja: Optional[int] = None,
        fecha_inicio: Optional[date] = None,
        fecha_fin: Optional[date] = None,
        tipo: Optional[str] = None,
        estado: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        movimientos = self.movimiento_repo.find_by_filters(
            db,
            id_caja=id_caja,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            tipo=tipo,
            estado=estado,
        )
        return [self._serialize_movimiento(db, m, include_asiento=True) for m in movimientos]

    def revertir_movimiento_caja(
        self,
        db: Session,
        id_movimiento: int,
        motivo: str,
        current_user: Any,
    ) -> Dict[str, Any]:
        movimiento = self.movimiento_repo.find_by_id(db, id_movimiento)
        if movimiento is None:
            raise SGEException(404, 404, "Movimiento de caja no encontrado", "id_movimiento")

        try:
            mov_rev, _, _ = self._revertir_movimiento_sin_commit(
                db,
                movimiento=movimiento,
                motivo=motivo,
                id_responsable=current_user.id_usuario,
            )
            db.commit()
            db.refresh(mov_rev)
        except SGEException:
            db.rollback()
            raise
        except Exception as exc:
            db.rollback()
            raise SGEException(
                500,
                500,
                "Ocurrió un error interno al revertir el movimiento de caja y su asiento contable",
                "movimiento_caja",
            ) from exc

        return self._serialize_movimiento(db, mov_rev, include_asiento=True)

    def bloquear_eliminacion_contable(self, entidad: str) -> None:
        """Prohíbe el borrado físico de movimientos y asientos confirmados (DA-01)."""
        raise SGEException(
            409,
            409,
            (
                f"No está permitido eliminar físicamente registros de {entidad} confirmados "
                "(Decisión Arquitectónica DA-01). Utilice la operación de reversión trazable."
            ),
            "estado",
        )

    def listar_asientos_contables(
        self,
        db: Session,
        fecha_inicio: Optional[date] = None,
        fecha_fin: Optional[date] = None,
    ) -> List[Dict[str, Any]]:
        asientos = self.asiento_repo.find_by_date_range(
            db,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
        )
        return [self._serialize_asiento(db, a) for a in asientos]

    def obtener_asiento_contable(self, db: Session, id_asiento: int) -> Dict[str, Any]:
        asiento = self.asiento_repo.find_by_id(db, id_asiento)
        if asiento is None:
            raise SGEException(404, 404, "Asiento contable no encontrado", "id_asiento")
        return self._serialize_asiento(db, asiento)

    # ==================================================================
    # RF-025: Reporte Libro Diario (JSON, CSV, PDF)
    # ==================================================================

    def generar_libro_diario_datos(
        self,
        db: Session,
        fecha_inicio: Optional[date] = None,
        fecha_fin: Optional[date] = None,
    ) -> Dict[str, Any]:
        if fecha_inicio and fecha_fin and fecha_fin < fecha_inicio:
            raise SGEException(
                400,
                400,
                "La fecha de fin no puede ser anterior a la fecha de inicio",
                "fecha_fin",
            )

        asientos = self.asiento_repo.find_by_date_range(
            db,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
        )
        asientos_out = [self._serialize_asiento(db, a) for a in asientos]

        total_debe = sum((_to_money(a.total_debe) for a in asientos), Decimal("0.00"))
        total_haber = sum((_to_money(a.total_haber) for a in asientos), Decimal("0.00"))
        diferencia = total_debe - total_haber

        return {
            "reporte": "Libro Diario",
            "fecha_inicio": fecha_inicio.isoformat() if fecha_inicio else None,
            "fecha_fin": fecha_fin.isoformat() if fecha_fin else None,
            "cantidad_asientos": len(asientos_out),
            "asientos": asientos_out,
            "total_debe": _money_float(total_debe),
            "total_haber": _money_float(total_haber),
            "diferencia": _money_float(diferencia),
        }

    def exportar_libro_diario_csv(self, data: Dict[str, Any]) -> bytes:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "id_asiento",
                "fecha",
                "descripcion",
                "codigo_cuenta",
                "nombre_cuenta",
                "debe",
                "haber",
            ]
        )
        for asiento in data["asientos"]:
            for det in asiento["detalles"]:
                writer.writerow(
                    [
                        asiento["id_asiento"],
                        asiento["fecha"],
                        asiento["descripcion"],
                        det["codigo_cuenta"] or "",
                        det["nombre_cuenta"] or "",
                        f"{det['debe']:.2f}",
                        f"{det['haber']:.2f}",
                    ]
                )
        writer.writerow(
            [
                "TOTAL",
                "",
                f"Diferencia: {data['diferencia']:.2f}",
                "",
                "",
                f"{data['total_debe']:.2f}",
                f"{data['total_haber']:.2f}",
            ]
        )
        return buf.getvalue().encode("utf-8")

    def exportar_libro_diario_pdf(self, data: Dict[str, Any]) -> bytes:
        rango = f"Período: {data['fecha_inicio'] or 'Inicio'} a {data['fecha_fin'] or 'Actual'}"
        pdf = _build_pdf_base("Reporte Contable - Libro Diario (RF-025)", rango, landscape=True)

        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(18, 7, _pdf_safe("Asiento"), border=1)
        pdf.cell(24, 7, _pdf_safe("Fecha"), border=1)
        pdf.cell(75, 7, _pdf_safe("Descripción"), border=1)
        pdf.cell(25, 7, _pdf_safe("Cuenta"), border=1)
        pdf.cell(65, 7, _pdf_safe("Nombre Cuenta"), border=1)
        pdf.cell(35, 7, _pdf_safe("Debe"), border=1, align="R")
        pdf.cell(35, 7, _pdf_safe("Haber"), border=1, align="R", new_x="LMARGIN", new_y="NEXT")

        pdf.set_font("Helvetica", "", 8)
        for asiento in data["asientos"]:
            for det in asiento["detalles"]:
                pdf.cell(18, 6, str(asiento["id_asiento"]), border=1)
                pdf.cell(24, 6, _pdf_safe(asiento["fecha"]), border=1)
                pdf.cell(75, 6, _pdf_safe(asiento["descripcion"][:42]), border=1)
                pdf.cell(25, 6, _pdf_safe(det["codigo_cuenta"] or ""), border=1)
                pdf.cell(65, 6, _pdf_safe((det["nombre_cuenta"] or "")[:36]), border=1)
                pdf.cell(35, 6, f"{det['debe']:.2f}", border=1, align="R")
                pdf.cell(35, 6, f"{det['haber']:.2f}", border=1, align="R", new_x="LMARGIN", new_y="NEXT")

        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(207, 7, _pdf_safe("TOTALES LIBRO DIARIO:"), border=1, align="R")
        pdf.cell(35, 7, f"{data['total_debe']:.2f}", border=1, align="R")
        pdf.cell(35, 7, f"{data['total_haber']:.2f}", border=1, align="R", new_x="LMARGIN", new_y="NEXT")
        pdf.cell(207, 7, _pdf_safe("DIFERENCIA (DEBE - HABER):"), border=1, align="R")
        pdf.cell(70, 7, f"{data['diferencia']:.2f}", border=1, align="R", new_x="LMARGIN", new_y="NEXT")
        return _pdf_to_bytes(pdf)

    # ==================================================================
    # RF-026: Reporte Récord Académico (JSON, PDF)
    # ==================================================================

    def generar_record_academico_datos(
        self,
        db: Session,
        id_estudiante: Optional[int] = None,
        identificacion: Optional[str] = None,
    ) -> Dict[str, Any]:
        from app.model.academic_models import (
            Asignatura,
            Calificacion,
            Grupo,
            GrupoAsignatura,
            NivelEducativo,
            PeriodoLectivo,
        )
        from app.model.config_models import Estudiante

        if id_estudiante is None and not (identificacion and identificacion.strip()):
            raise SGEException(
                400,
                400,
                "Debe proporcionar id_estudiante o identificacion para consultar el récord académico",
                "id_estudiante",
            )

        if id_estudiante is not None:
            estudiante = db.get(Estudiante, id_estudiante)
        else:
            estudiante = (
                db.query(Estudiante)
                .filter(Estudiante.identificacion == identificacion.strip())
                .first()
            )

        if estudiante is None:
            raise SGEException(404, 404, "Estudiante no encontrado", "id_estudiante")

        matriculas = self.matricula_repo.find_by_estudiante(db, estudiante.id_estudiante)
        periodos_out: List[Dict[str, Any]] = []
        todas_las_notas: List[Decimal] = []

        for mat in matriculas:
            periodo = db.get(PeriodoLectivo, mat.id_periodo)
            nivel = db.get(NivelEducativo, mat.id_nivel)
            grupo = db.get(Grupo, mat.id_grupo)
            mat_asigs = self.matricula_asig_repo.find_by_matricula(db, mat.id_matricula)

            asignaturas_out: List[Dict[str, Any]] = []
            notas_periodo: List[Decimal] = []

            for ma in mat_asigs:
                ga = db.get(GrupoAsignatura, ma.id_grupo_asignatura)
                asig = db.get(Asignatura, ga.id_asignatura) if ga else None
                calif = (
                    db.query(Calificacion)
                    .filter(Calificacion.id_matricula_asignatura == ma.id_matricula_asignatura)
                    .first()
                )
                nota_final_val = None
                if calif is not None and calif.nota_final is not None:
                    nota_dec = _to_money(calif.nota_final)
                    nota_final_val = _money_float(nota_dec)
                    notas_periodo.append(nota_dec)
                    todas_las_notas.append(nota_dec)

                asignaturas_out.append(
                    {
                        "id_matricula_asignatura": ma.id_matricula_asignatura,
                        "codigo": asig.codigo if asig else None,
                        "asignatura": asig.nombre if asig else None,
                        "componentes": calif.componentes if calif else {},
                        "nota_final": nota_final_val,
                    }
                )

            promedio_periodo = (
                _money_float(sum(notas_periodo, Decimal("0.00")) / Decimal(len(notas_periodo)))
                if notas_periodo
                else None
            )

            periodos_out.append(
                {
                    "id_matricula": mat.id_matricula,
                    "estado_matricula": mat.estado,
                    "fecha_matricula": mat.fecha.isoformat(),
                    "id_periodo": mat.id_periodo,
                    "periodo": periodo.nombre if periodo else None,
                    "id_nivel": mat.id_nivel,
                    "nivel": nivel.nombre if nivel else None,
                    "id_grupo": mat.id_grupo,
                    "grupo": grupo.nombre if grupo else None,
                    "asignaturas": asignaturas_out,
                    "promedio_periodo": promedio_periodo,
                }
            )

        promedio_general = (
            _money_float(sum(todas_las_notas, Decimal("0.00")) / Decimal(len(todas_las_notas)))
            if todas_las_notas
            else None
        )

        return {
            "reporte": "Récord Académico",
            "estudiante": {
                "id_estudiante": estudiante.id_estudiante,
                "identificacion": estudiante.identificacion,
                "nombres": estudiante.nombres,
                "apellidos": estudiante.apellidos,
            },
            "periodos": periodos_out,
            "promedio_general": promedio_general,
        }

    def exportar_record_academico_pdf(self, data: Dict[str, Any]) -> bytes:
        est = data["estudiante"]
        subtitle = (
            f"Estudiante: {est['nombres']} {est['apellidos']} | "
            f"Identificación: {est['identificacion']}"
        )
        pdf = _build_pdf_base("Récord Académico Estudiantil (RF-026)", subtitle)

        for per in data["periodos"]:
            pdf.set_font("Helvetica", "B", 10)
            pdf.cell(
                0,
                7,
                _pdf_safe(
                    f"Período: {per['periodo']} | Nivel: {per['nivel']} | "
                    f"Grupo: {per['grupo']} | Estado: {per['estado_matricula']}"
                ),
                new_x="LMARGIN",
                new_y="NEXT",
            )
            pdf.set_font("Helvetica", "B", 9)
            pdf.cell(35, 6, _pdf_safe("Código"), border=1)
            pdf.cell(115, 6, _pdf_safe("Asignatura"), border=1)
            pdf.cell(40, 6, _pdf_safe("Nota Final"), border=1, align="R", new_x="LMARGIN", new_y="NEXT")

            pdf.set_font("Helvetica", "", 9)
            for asig in per["asignaturas"]:
                nota_txt = f"{asig['nota_final']:.2f}" if asig["nota_final"] is not None else "Pendiente"
                pdf.cell(35, 6, _pdf_safe(asig["codigo"] or ""), border=1)
                pdf.cell(115, 6, _pdf_safe((asig["asignatura"] or "")[:60]), border=1)
                pdf.cell(40, 6, _pdf_safe(nota_txt), border=1, align="R", new_x="LMARGIN", new_y="NEXT")

            prom_txt = (
                f"{per['promedio_periodo']:.2f}"
                if per["promedio_periodo"] is not None
                else "Sin calificaciones"
            )
            pdf.set_font("Helvetica", "B", 9)
            pdf.cell(150, 6, _pdf_safe("Promedio del período:"), border=1, align="R")
            pdf.cell(40, 6, _pdf_safe(prom_txt), border=1, align="R", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(3)

        prom_gen = (
            f"{data['promedio_general']:.2f}"
            if data["promedio_general"] is not None
            else "Sin calificaciones"
        )
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(150, 7, _pdf_safe("PROMEDIO GENERAL ACUMULADO:"), border=1, align="R")
        pdf.cell(40, 7, _pdf_safe(prom_gen), border=1, align="R", new_x="LMARGIN", new_y="NEXT")
        return _pdf_to_bytes(pdf)

    # ==================================================================
    # RF-027: Reporte Horario de Clases (JSON, PDF)
    # ==================================================================

    def generar_horario_clases_datos(
        self,
        db: Session,
        id_periodo: int,
        id_grupo: Optional[int] = None,
        id_docente: Optional[int] = None,
        id_espacio: Optional[int] = None,
    ) -> Dict[str, Any]:
        from app.model.academic_models import (
            AsignacionDocente,
            Asignatura,
            EspacioFisico,
            Grupo,
            GrupoAsignatura,
            GrupoEspacio,
            Horario,
            PeriodoLectivo,
        )
        from app.model.config_models import Docente

        periodo = db.get(PeriodoLectivo, id_periodo)
        if periodo is None:
            raise SGEException(404, 404, "Período lectivo no encontrado", "id_periodo")

        query = (
            db.query(
                Horario,
                AsignacionDocente,
                GrupoAsignatura,
                Grupo,
                Asignatura,
                Docente,
                GrupoEspacio,
                EspacioFisico,
            )
            .join(AsignacionDocente, Horario.id_asignacion == AsignacionDocente.id_asignacion)
            .join(
                GrupoAsignatura,
                AsignacionDocente.id_grupo_asignatura == GrupoAsignatura.id_grupo_asignatura,
            )
            .join(Grupo, GrupoAsignatura.id_grupo == Grupo.id_grupo)
            .join(Asignatura, GrupoAsignatura.id_asignatura == Asignatura.id_asignatura)
            .join(Docente, AsignacionDocente.id_docente == Docente.id_docente)
            .join(GrupoEspacio, Horario.id_grupo_espacio == GrupoEspacio.id_grupo_espacio)
            .join(EspacioFisico, GrupoEspacio.id_espacio == EspacioFisico.id_espacio)
            .filter(Grupo.id_periodo == id_periodo)
        )

        if id_grupo is not None:
            query = query.filter(Grupo.id_grupo == id_grupo)
        if id_docente is not None:
            query = query.filter(Docente.id_docente == id_docente)
        if id_espacio is not None:
            query = query.filter(EspacioFisico.id_espacio == id_espacio)

        rows = query.all()

        horarios_out: List[Dict[str, Any]] = []
        for horario, _asig_doc, _ga, grupo, asignatura, docente, _ge, espacio in rows:
            horarios_out.append(
                {
                    "id_horario": horario.id_horario,
                    "dia": horario.dia,
                    "hora_inicio": horario.hora_inicio.strftime("%H:%M"),
                    "hora_fin": horario.hora_fin.strftime("%H:%M"),
                    "id_grupo": grupo.id_grupo,
                    "grupo": grupo.nombre,
                    "id_asignatura": asignatura.id_asignatura,
                    "asignatura_codigo": asignatura.codigo,
                    "asignatura": asignatura.nombre,
                    "id_docente": docente.id_docente,
                    "docente": f"{docente.nombres} {docente.apellidos}",
                    "id_espacio": espacio.id_espacio,
                    "espacio": espacio.nombre,
                }
            )

        horarios_out.sort(
            key=lambda h: (
                ORDEN_DIAS_SEMANA.get(_normalize_text(h["dia"]), 99),
                h["hora_inicio"],
                h["grupo"],
            )
        )

        return {
            "reporte": "Horario de Clases",
            "id_periodo": periodo.id_periodo,
            "periodo": periodo.nombre,
            "filtros": {
                "id_grupo": id_grupo,
                "id_docente": id_docente,
                "id_espacio": id_espacio,
            },
            "total_bloques": len(horarios_out),
            "horarios": horarios_out,
        }

    def exportar_horario_clases_pdf(self, data: Dict[str, Any]) -> bytes:
        pdf = _build_pdf_base(
            "Reporte Académico - Horario de Clases (RF-027)",
            f"Período lectivo: {data['periodo']} | Bloques programados: {data['total_bloques']}",
            landscape=True,
        )

        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(28, 7, _pdf_safe("Día"), border=1)
        pdf.cell(28, 7, _pdf_safe("Horario"), border=1)
        pdf.cell(35, 7, _pdf_safe("Grupo"), border=1)
        pdf.cell(72, 7, _pdf_safe("Asignatura"), border=1)
        pdf.cell(64, 7, _pdf_safe("Docente"), border=1)
        pdf.cell(50, 7, _pdf_safe("Espacio"), border=1, new_x="LMARGIN", new_y="NEXT")

        pdf.set_font("Helvetica", "", 8)
        for h in data["horarios"]:
            pdf.cell(28, 6, _pdf_safe(h["dia"]), border=1)
            pdf.cell(28, 6, _pdf_safe(f"{h['hora_inicio']} - {h['hora_fin']}"), border=1)
            pdf.cell(35, 6, _pdf_safe(h["grupo"][:20]), border=1)
            pdf.cell(72, 6, _pdf_safe(f"{h['asignatura_codigo']} - {h['asignatura']}"[:40]), border=1)
            pdf.cell(64, 6, _pdf_safe(h["docente"][:35]), border=1)
            pdf.cell(50, 6, _pdf_safe(h["espacio"][:28]), border=1, new_x="LMARGIN", new_y="NEXT")

        return _pdf_to_bytes(pdf)

    # ==================================================================
    # RF-028: Resumen de Comprobantes de Venta (JSON, PDF)
    # ==================================================================

    def generar_resumen_comprobantes_datos(
        self,
        db: Session,
        fecha_inicio: Optional[date] = None,
        fecha_fin: Optional[date] = None,
    ) -> Dict[str, Any]:
        if fecha_inicio and fecha_fin and fecha_fin < fecha_inicio:
            raise SGEException(
                400,
                400,
                "La fecha de fin no puede ser anterior a la fecha de inicio",
                "fecha_fin",
            )

        comprobantes = self.comprobante_repo.find_by_date_range(
            db,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
        )

        items_out: List[Dict[str, Any]] = []
        total_subtotal = Decimal("0.00")
        total_impuestos = Decimal("0.00")
        total_recaudado = Decimal("0.00")
        total_anulado = Decimal("0.00")
        cantidad_emitidos = 0
        cantidad_anulados = 0

        for comp in comprobantes:
            items_out.append(self._serialize_comprobante(db, comp, include_detalles=False))
            if comp.estado == "ANULADO":
                cantidad_anulados += 1
                total_anulado += _to_money(comp.total)
            else:
                cantidad_emitidos += 1
                total_subtotal += _to_money(comp.subtotal)
                total_impuestos += _to_money(comp.impuestos)
                total_recaudado += _to_money(comp.total)

        return {
            "reporte": "Resumen de Comprobantes de Venta",
            "fecha_inicio": fecha_inicio.isoformat() if fecha_inicio else None,
            "fecha_fin": fecha_fin.isoformat() if fecha_fin else None,
            "cantidad_total": len(items_out),
            "cantidad_emitidos": cantidad_emitidos,
            "cantidad_anulados": cantidad_anulados,
            "total_subtotal": _money_float(total_subtotal),
            "total_impuestos": _money_float(total_impuestos),
            "total_recaudado": _money_float(total_recaudado),
            "total_anulado": _money_float(total_anulado),
            "comprobantes": items_out,
        }

    def exportar_resumen_comprobantes_pdf(self, data: Dict[str, Any]) -> bytes:
        rango = f"Período: {data['fecha_inicio'] or 'Inicio'} a {data['fecha_fin'] or 'Actual'}"
        pdf = _build_pdf_base(
            "Reporte Financiero - Resumen de Comprobantes de Venta (RF-028)",
            rango,
            landscape=True,
        )

        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(35, 7, _pdf_safe("Número"), border=1)
        pdf.cell(24, 7, _pdf_safe("Fecha"), border=1)
        pdf.cell(24, 7, _pdf_safe("Tipo"), border=1)
        pdf.cell(24, 7, _pdf_safe("Estado"), border=1)
        pdf.cell(80, 7, _pdf_safe("Pagador"), border=1)
        pdf.cell(30, 7, _pdf_safe("Subtotal"), border=1, align="R")
        pdf.cell(30, 7, _pdf_safe("Impuestos"), border=1, align="R")
        pdf.cell(30, 7, _pdf_safe("Total"), border=1, align="R", new_x="LMARGIN", new_y="NEXT")

        pdf.set_font("Helvetica", "", 8)
        for c in data["comprobantes"]:
            pdf.cell(35, 6, _pdf_safe(c["numero_completo"]), border=1)
            pdf.cell(24, 6, _pdf_safe(c["fecha"]), border=1)
            pdf.cell(24, 6, _pdf_safe(c["tipo"]), border=1)
            pdf.cell(24, 6, _pdf_safe(c["estado"]), border=1)
            pdf.cell(80, 6, _pdf_safe((c["pagador"] or "")[:44]), border=1)
            pdf.cell(30, 6, f"{c['subtotal']:.2f}", border=1, align="R")
            pdf.cell(30, 6, f"{c['impuestos']:.2f}", border=1, align="R")
            pdf.cell(30, 6, f"{c['total']:.2f}", border=1, align="R", new_x="LMARGIN", new_y="NEXT")

        pdf.ln(4)
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(
            0,
            6,
            _pdf_safe(
                f"Emitidos: {data['cantidad_emitidos']} | Anulados: {data['cantidad_anulados']} "
                f"(Total anulado excluido: {data['total_anulado']:.2f})"
            ),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        pdf.cell(
            0,
            7,
            _pdf_safe(
                f"TOTAL RECAUDADO (solo EMITIDOS): Subtotal {data['total_subtotal']:.2f} | "
                f"Impuestos {data['total_impuestos']:.2f} | Total {data['total_recaudado']:.2f}"
            ),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        return _pdf_to_bytes(pdf)


finance_service = FinanceService()
