"""Controladores REST FastAPI para Matrículas, Finanzas, Caja, Contabilidad y Reportes.

Expone el router `/api/v1` con etiquetas Swagger:
- Matrículas y Rubros (RF-018, RF-019)
- Pagos y Comprobantes (RF-020, RF-022)
- Caja y Contabilidad (RF-023, RF-024, DA-01)
- Reportes (RF-025, RF-026, RF-027, RF-028)

Responsable: Segura Olaya Santiago Roberto (Integrante 3).
"""

import io
from datetime import date, time
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config.database import get_db
from app.config.security import require_roles
from app.response.response_rest import ResponseRest, ok_response
from app.service.finance_service import finance_service

router = APIRouter(prefix="/api/v1")


# ============================================================================
# Esquemas Pydantic v2
# ============================================================================


class RubroCreate(BaseModel):
    codigo: str = Field(..., min_length=1, max_length=50, examples=["MAT-2027"])
    descripcion: str = Field(..., min_length=1, max_length=255, examples=["Matrícula ordinaria"])
    importe: Decimal = Field(..., gt=0, examples=[120.00])
    condicion_tributaria: str = Field(..., min_length=1, max_length=50, examples=["EXENTO"])
    id_periodo: int = Field(..., gt=0)


class RubroUpdate(BaseModel):
    codigo: Optional[str] = Field(default=None, min_length=1, max_length=50)
    descripcion: Optional[str] = Field(default=None, min_length=1, max_length=255)
    importe: Optional[Decimal] = Field(default=None, gt=0)
    condicion_tributaria: Optional[str] = Field(default=None, min_length=1, max_length=50)
    id_periodo: Optional[int] = Field(default=None, gt=0)


class MatriculaRubroItem(BaseModel):
    id_rubro: int = Field(..., gt=0)
    importe: Optional[Decimal] = Field(default=None, gt=0)


class MatriculaCreate(BaseModel):
    fecha: Optional[date] = None
    estado: Optional[str] = Field(
        default="REGISTRADA",
        description="Estado inicial permitido: PENDIENTE, VALIDANDO o REGISTRADA (por defecto REGISTRADA).",
    )
    id_estudiante: int = Field(..., gt=0)
    id_periodo: int = Field(..., gt=0)
    id_nivel: int = Field(..., gt=0)
    id_grupo: int = Field(..., gt=0)
    grupo_asignatura_ids: Optional[List[int]] = Field(
        default=None,
        description="Si se omite, se inscriben todas las asignaturas ofertadas del grupo.",
    )
    rubro_ids: Optional[List[int]] = Field(
        default=None,
        description="Lista simple de IDs de rubros del período a asociar a la matrícula.",
    )
    rubros: Optional[List[MatriculaRubroItem]] = Field(
        default=None,
        description="Lista de rubros con importe opcional personalizado.",
    )


class MatriculaEstadoUpdate(BaseModel):
    estado: str = Field(
        ...,
        min_length=1,
        max_length=30,
        examples=["ACTIVA"],
        description="Nuevo estado según máquina de estados SDD 2.4.4.",
    )


class DetallePagoInput(BaseModel):
    concepto: str = Field(..., min_length=1, max_length=255, examples=["Matrícula 2027-2028"])
    subtotal: Decimal = Field(..., gt=0, examples=[120.00])
    impuesto: Optional[Decimal] = Field(
        default=None,
        ge=0,
        description="Si se omite y se envía id_matricula_rubro, se calcula según condición tributaria.",
    )
    id_matricula_rubro: Optional[int] = Field(default=None, gt=0)


class PagoCreate(BaseModel):
    fecha: Optional[date] = None
    pagador: str = Field(..., min_length=1, max_length=200, examples=["Carlos Segura"])
    identificacion_pagador: str = Field(..., min_length=1, max_length=20, examples=["0912345678"])
    forma_pago: str = Field(..., min_length=1, max_length=50, examples=["EFECTIVO"])
    estado: str = Field(default="CONFIRMADO", examples=["CONFIRMADO"])
    id_matricula: Optional[int] = Field(
        default=None,
        gt=0,
        description="Asociar matrícula para RF-020 o dejar null para otros ingresos institucionales (RF-022).",
    )
    detalles: List[DetallePagoInput] = Field(..., min_length=1)
    serie: Optional[str] = Field(default=None, max_length=20, examples=["001-001"])
    tipo_comprobante: Optional[str] = Field(default=None, max_length=30, examples=["FACTURA"])
    id_caja: Optional[int] = Field(default=None, gt=0)
    id_cuenta_debe: Optional[int] = Field(default=None, gt=0)
    id_cuenta_haber: Optional[int] = Field(default=None, gt=0)


class PagoConfirmRequest(BaseModel):
    serie: Optional[str] = Field(default=None, max_length=20)
    tipo_comprobante: Optional[str] = Field(default=None, max_length=30)
    id_caja: Optional[int] = Field(default=None, gt=0)
    id_cuenta_debe: Optional[int] = Field(default=None, gt=0)
    id_cuenta_haber: Optional[int] = Field(default=None, gt=0)


class MotivoOperacionRequest(BaseModel):
    motivo: str = Field(
        default="Ajuste administrativo",
        min_length=1,
        max_length=255,
        examples=["Error en valor registrado"],
    )


class CajaCreate(BaseModel):
    saldo: Decimal = Field(default=Decimal("0.00"), ge=0, examples=[0.00])


class DetalleAsientoInput(BaseModel):
    id_cuenta: int = Field(..., gt=0)
    debe: Decimal = Field(default=Decimal("0.00"), ge=0)
    haber: Decimal = Field(default=Decimal("0.00"), ge=0)


class MovimientoCajaCreate(BaseModel):
    fecha: Optional[date] = None
    hora: Optional[time] = None
    concepto: str = Field(..., min_length=1, max_length=255, examples=["Compra de suministros"])
    respaldo: str = Field(..., min_length=1, max_length=150, examples=["FAC-001-000123"])
    importe: Decimal = Field(..., gt=0, examples=[45.50])
    tipo: str = Field(..., examples=["INGRESO"], description="INGRESO o EGRESO")
    id_caja: Optional[int] = Field(default=None, gt=0)
    id_cuenta_debe: Optional[int] = Field(default=None, gt=0)
    id_cuenta_haber: Optional[int] = Field(default=None, gt=0)
    detalles_asiento: Optional[List[DetalleAsientoInput]] = Field(
        default=None,
        description="Opcional: líneas explícitas del asiento contable (mínimo 2 y cuadradas Debe == Haber).",
    )
    descripcion_asiento: Optional[str] = Field(default=None, max_length=255)


# ============================================================================
# RF-018 y RF-019: Matrículas y Rubros
# ============================================================================


@router.post(
    "/rubros",
    response_model=ResponseRest[Dict[str, Any]],
    status_code=status.HTTP_201_CREATED,
    tags=["Matrículas y Rubros"],
    summary="RF-018: Registrar rubro económico por período",
)
def crear_rubro(
    payload: RubroCreate,
    db: Session = Depends(get_db),
    _user: Any = Depends(require_roles("Administrador", "Personal administrativo")),
):
    creado = finance_service.crear_rubro(db, payload.model_dump())
    return ok_response([creado])


@router.get(
    "/rubros",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Matrículas y Rubros"],
    summary="RF-018: Listar rubros económicos",
)
def listar_rubros(
    id_periodo: Optional[int] = Query(default=None, gt=0),
    db: Session = Depends(get_db),
    _user: Any = Depends(require_roles("Administrador", "Personal administrativo", "Director")),
):
    items = finance_service.listar_rubros(db, id_periodo=id_periodo)
    return ok_response(items)


@router.get(
    "/rubros/{id_rubro}",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Matrículas y Rubros"],
    summary="RF-018: Consultar rubro por ID",
)
def obtener_rubro(
    id_rubro: int,
    db: Session = Depends(get_db),
    _user: Any = Depends(require_roles("Administrador", "Personal administrativo", "Director")),
):
    item = finance_service.obtener_rubro(db, id_rubro)
    return ok_response([item])


@router.put(
    "/rubros/{id_rubro}",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Matrículas y Rubros"],
    summary="RF-018: Actualizar rubro económico",
)
def actualizar_rubro(
    id_rubro: int,
    payload: RubroUpdate,
    db: Session = Depends(get_db),
    _user: Any = Depends(require_roles("Administrador", "Personal administrativo")),
):
    actualizado = finance_service.actualizar_rubro(
        db,
        id_rubro,
        payload.model_dump(exclude_unset=True),
    )
    return ok_response([actualizado])


@router.delete(
    "/rubros/{id_rubro}",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Matrículas y Rubros"],
    summary="RF-018: Eliminar rubro no utilizado",
)
def eliminar_rubro(
    id_rubro: int,
    db: Session = Depends(get_db),
    _user: Any = Depends(require_roles("Administrador", "Personal administrativo")),
):
    eliminado = finance_service.eliminar_rubro(db, id_rubro)
    return ok_response([eliminado])


@router.post(
    "/matriculas",
    response_model=ResponseRest[Dict[str, Any]],
    status_code=status.HTTP_201_CREATED,
    tags=["Matrículas y Rubros"],
    summary="RF-019: Registrar matrícula académica con validadores DA-02",
)
def registrar_matricula(
    payload: MatriculaCreate,
    db: Session = Depends(get_db),
    _user: Any = Depends(require_roles("Personal administrativo", "Administrador")),
):
    creada = finance_service.registrar_matricula(db, payload.model_dump())
    return ok_response([creada])


@router.get(
    "/matriculas",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Matrículas y Rubros"],
    summary="RF-019: Listar matrículas registradas",
)
def listar_matriculas(
    id_estudiante: Optional[int] = Query(default=None, gt=0),
    id_periodo: Optional[int] = Query(default=None, gt=0),
    id_grupo: Optional[int] = Query(default=None, gt=0),
    estado: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _user: Any = Depends(
        require_roles(
            "Personal administrativo",
            "Administrador",
            "Coordinador académico",
            "Director",
        )
    ),
):
    items = finance_service.listar_matriculas(
        db,
        id_estudiante=id_estudiante,
        id_periodo=id_periodo,
        id_grupo=id_grupo,
        estado=estado,
    )
    return ok_response(items)


@router.get(
    "/matriculas/{id_matricula}",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Matrículas y Rubros"],
    summary="RF-019: Consultar matrícula por ID",
)
def obtener_matricula(
    id_matricula: int,
    db: Session = Depends(get_db),
    _user: Any = Depends(
        require_roles(
            "Personal administrativo",
            "Administrador",
            "Coordinador académico",
            "Director",
        )
    ),
):
    item = finance_service.obtener_matricula(db, id_matricula)
    return ok_response([item])


@router.patch(
    "/matriculas/{id_matricula}/estado",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Matrículas y Rubros"],
    summary="RF-019: Transicionar estado de matrícula según SDD 2.4.4",
)
def cambiar_estado_matricula(
    id_matricula: int,
    payload: MatriculaEstadoUpdate,
    db: Session = Depends(get_db),
    _user: Any = Depends(require_roles("Personal administrativo", "Administrador")),
):
    actualizada = finance_service.cambiar_estado_matricula(db, id_matricula, payload.estado)
    return ok_response([actualizada])


# ============================================================================
# RF-020 y RF-022: Pagos y Comprobantes
# ============================================================================


@router.post(
    "/pagos",
    response_model=ResponseRest[Dict[str, Any]],
    status_code=status.HTTP_201_CREATED,
    tags=["Pagos y Comprobantes"],
    summary="RF-020 / RF-022: Registrar pago, emitir comprobante y contabilizar atómicamente (DA-01)",
)
def registrar_pago(
    payload: PagoCreate,
    db: Session = Depends(get_db),
    current_user: Any = Depends(require_roles("Personal administrativo", "Administrador")),
):
    creado = finance_service.registrar_pago(db, payload.model_dump(), current_user)
    return ok_response([creado])


@router.get(
    "/pagos",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Pagos y Comprobantes"],
    summary="RF-020 / RF-022: Listar pagos registrados",
)
def listar_pagos(
    id_matricula: Optional[int] = Query(default=None, gt=0),
    estado: Optional[str] = Query(default=None),
    fecha_inicio: Optional[date] = Query(default=None),
    fecha_fin: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
    _user: Any = Depends(require_roles("Personal administrativo", "Administrador", "Director")),
):
    items = finance_service.listar_pagos(
        db,
        id_matricula=id_matricula,
        estado=estado,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
    )
    return ok_response(items)


@router.get(
    "/pagos/{id_pago}",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Pagos y Comprobantes"],
    summary="RF-020 / RF-022: Consultar detalle de pago",
)
def obtener_pago(
    id_pago: int,
    db: Session = Depends(get_db),
    _user: Any = Depends(require_roles("Personal administrativo", "Administrador", "Director")),
):
    item = finance_service.obtener_pago(db, id_pago)
    return ok_response([item])


@router.post(
    "/pagos/{id_pago}/confirmar",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Pagos y Comprobantes"],
    summary="RF-020 / RF-022: Confirmar pago pendiente y disparar comprobante + DA-01",
)
def confirmar_pago(
    id_pago: int,
    payload: Optional[PagoConfirmRequest] = None,
    db: Session = Depends(get_db),
    current_user: Any = Depends(require_roles("Personal administrativo", "Administrador")),
):
    data = payload.model_dump() if payload is not None else {}
    confirmado = finance_service.confirmar_pago(db, id_pago, data, current_user)
    return ok_response([confirmado])


@router.get(
    "/comprobantes",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Pagos y Comprobantes"],
    summary="RF-020 / RF-022: Listar comprobantes emitidos y anulados",
)
def listar_comprobantes(
    fecha_inicio: Optional[date] = Query(default=None),
    fecha_fin: Optional[date] = Query(default=None),
    estado: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _user: Any = Depends(require_roles("Personal administrativo", "Administrador", "Director")),
):
    items = finance_service.listar_comprobantes(
        db,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
        estado=estado,
    )
    return ok_response(items)


@router.get(
    "/comprobantes/{id_comprobante}",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Pagos y Comprobantes"],
    summary="RF-020 / RF-022: Consultar comprobante (JSON)",
)
def obtener_comprobante(
    id_comprobante: int,
    db: Session = Depends(get_db),
    _user: Any = Depends(require_roles("Personal administrativo", "Administrador", "Director")),
):
    item = finance_service.obtener_comprobante(db, id_comprobante)
    return ok_response([item])


@router.get(
    "/comprobantes/{id_comprobante}/pdf",
    tags=["Pagos y Comprobantes"],
    summary="RF-020 / RF-022: Descargar comprobante en PDF",
)
def descargar_comprobante_pdf(
    id_comprobante: int,
    db: Session = Depends(get_db),
    _user: Any = Depends(require_roles("Personal administrativo", "Administrador", "Director")),
):
    pdf_bytes, filename = finance_service.generar_comprobante_pdf(db, id_comprobante)
    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/comprobantes/{id_comprobante}/anular",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Pagos y Comprobantes"],
    summary="RF-020 / RF-022: Anular comprobante con reversión trazable en caja y contabilidad",
)
def anular_comprobante(
    id_comprobante: int,
    payload: Optional[MotivoOperacionRequest] = None,
    db: Session = Depends(get_db),
    current_user: Any = Depends(require_roles("Personal administrativo", "Administrador")),
):
    motivo = payload.motivo if payload is not None else "Anulación de comprobante"
    anulado = finance_service.anular_comprobante(db, id_comprobante, motivo, current_user)
    return ok_response([anulado])


# ============================================================================
# RF-023 y RF-024: Caja y Contabilidad Automática (DA-01)
# ============================================================================


@router.post(
    "/caja",
    response_model=ResponseRest[Dict[str, Any]],
    status_code=status.HTTP_201_CREATED,
    tags=["Caja y Contabilidad"],
    summary="RF-023: Crear registro de caja institucional",
)
def crear_caja(
    payload: Optional[CajaCreate] = None,
    db: Session = Depends(get_db),
    _user: Any = Depends(require_roles("Personal administrativo", "Administrador")),
):
    saldo = payload.saldo if payload is not None else Decimal("0.00")
    creada = finance_service.crear_caja(db, saldo_inicial=saldo)
    return ok_response([creada])


@router.get(
    "/caja",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Caja y Contabilidad"],
    summary="RF-023: Consultar cajas y saldos actuales",
)
def listar_cajas(
    db: Session = Depends(get_db),
    _user: Any = Depends(require_roles("Personal administrativo", "Administrador", "Director")),
):
    items = finance_service.listar_cajas(db)
    return ok_response(items)


@router.post(
    "/caja/movimientos",
    response_model=ResponseRest[Dict[str, Any]],
    status_code=status.HTTP_201_CREATED,
    tags=["Caja y Contabilidad"],
    summary="RF-023 / RF-024: Registrar movimiento de caja y asiento contable atómico (DA-01)",
)
def registrar_movimiento_caja(
    payload: MovimientoCajaCreate,
    db: Session = Depends(get_db),
    current_user: Any = Depends(require_roles("Personal administrativo", "Administrador")),
):
    creado = finance_service.registrar_movimiento_caja(db, payload.model_dump(), current_user)
    return ok_response([creado])


@router.get(
    "/caja/movimientos",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Caja y Contabilidad"],
    summary="RF-023: Listar movimientos de caja",
)
def listar_movimientos_caja(
    id_caja: Optional[int] = Query(default=None, gt=0),
    fecha_inicio: Optional[date] = Query(default=None),
    fecha_fin: Optional[date] = Query(default=None),
    tipo: Optional[str] = Query(default=None),
    estado: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _user: Any = Depends(require_roles("Personal administrativo", "Administrador", "Director")),
):
    items = finance_service.listar_movimientos_caja(
        db,
        id_caja=id_caja,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
        tipo=tipo,
        estado=estado,
    )
    return ok_response(items)


@router.post(
    "/caja/movimientos/{id_movimiento}/revertir",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Caja y Contabilidad"],
    summary="RF-023 / RF-024: Revertir movimiento confirmado con contra-asiento trazable (DA-01)",
)
def revertir_movimiento_caja(
    id_movimiento: int,
    payload: Optional[MotivoOperacionRequest] = None,
    db: Session = Depends(get_db),
    current_user: Any = Depends(require_roles("Personal administrativo", "Administrador")),
):
    motivo = payload.motivo if payload is not None else "Reversión operativa"
    revertido = finance_service.revertir_movimiento_caja(db, id_movimiento, motivo, current_user)
    return ok_response([revertido])


@router.delete(
    "/caja/movimientos/{id_movimiento}",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Caja y Contabilidad"],
    summary="DA-01: Bloquear borrado físico de movimientos de caja confirmados",
)
def eliminar_movimiento_caja_prohibido(
    id_movimiento: int,
    _user: Any = Depends(require_roles("Personal administrativo", "Administrador")),
):
    finance_service.bloquear_eliminacion_contable("movimiento_caja")


@router.get(
    "/caja/{id_caja}",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Caja y Contabilidad"],
    summary="RF-023: Consultar saldo de caja por ID",
)
def obtener_caja(
    id_caja: int,
    db: Session = Depends(get_db),
    _user: Any = Depends(require_roles("Personal administrativo", "Administrador", "Director")),
):
    item = finance_service.obtener_caja(db, id_caja)
    return ok_response([item])


@router.get(
    "/contabilidad/asientos",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Caja y Contabilidad"],
    summary="RF-024: Listar asientos contables en partida doble",
)
def listar_asientos_contables(
    fecha_inicio: Optional[date] = Query(default=None),
    fecha_fin: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
    _user: Any = Depends(require_roles("Personal administrativo", "Administrador", "Director")),
):
    items = finance_service.listar_asientos_contables(
        db,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
    )
    return ok_response(items)


@router.get(
    "/contabilidad/asientos/{id_asiento}",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Caja y Contabilidad"],
    summary="RF-024: Consultar detalle de asiento contable",
)
def obtener_asiento_contable(
    id_asiento: int,
    db: Session = Depends(get_db),
    _user: Any = Depends(require_roles("Personal administrativo", "Administrador", "Director")),
):
    item = finance_service.obtener_asiento_contable(db, id_asiento)
    return ok_response([item])


@router.delete(
    "/contabilidad/asientos/{id_asiento}",
    response_model=ResponseRest[Dict[str, Any]],
    tags=["Caja y Contabilidad"],
    summary="DA-01: Bloquear borrado físico de asientos contables",
)
def eliminar_asiento_prohibido(
    id_asiento: int,
    _user: Any = Depends(require_roles("Personal administrativo", "Administrador")),
):
    finance_service.bloquear_eliminacion_contable("asiento_contable")


# ============================================================================
# RF-025, RF-026, RF-027 y RF-028: Reportes (JSON, CSV, PDF)
# ============================================================================


@router.get(
    "/reportes/libro-diario",
    tags=["Reportes"],
    summary="RF-025: Reporte Libro Diario (JSON, CSV o PDF)",
)
def reporte_libro_diario(
    fecha_inicio: Optional[date] = Query(default=None),
    fecha_fin: Optional[date] = Query(default=None),
    formato: Literal["json", "csv", "pdf"] = Query(default="json"),
    db: Session = Depends(get_db),
    _user: Any = Depends(require_roles("Director", "Administrador", "Personal administrativo")),
):
    datos = finance_service.generar_libro_diario_datos(
        db,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
    )
    if formato == "csv":
        csv_bytes = finance_service.exportar_libro_diario_csv(datos)
        return StreamingResponse(
            io.BytesIO(csv_bytes),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="libro_diario.csv"'},
        )
    if formato == "pdf":
        pdf_bytes = finance_service.exportar_libro_diario_pdf(datos)
        return StreamingResponse(
            io.BytesIO(pdf_bytes),
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="libro_diario.pdf"'},
        )
    return ok_response([datos])


@router.get(
    "/reportes/record-academico",
    tags=["Reportes"],
    summary="RF-026: Reporte Récord Académico de estudiante (JSON o PDF)",
)
def reporte_record_academico(
    id_estudiante: Optional[int] = Query(default=None, gt=0),
    identificacion: Optional[str] = Query(default=None),
    formato: Literal["json", "pdf"] = Query(default="json"),
    db: Session = Depends(get_db),
    _user: Any = Depends(
        require_roles(
            "Coordinador académico",
            "Personal administrativo",
            "Docente",
            "Director",
            "Administrador",
        )
    ),
):
    datos = finance_service.generar_record_academico_datos(
        db,
        id_estudiante=id_estudiante,
        identificacion=identificacion,
    )
    if formato == "pdf":
        pdf_bytes = finance_service.exportar_record_academico_pdf(datos)
        return StreamingResponse(
            io.BytesIO(pdf_bytes),
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="record_academico.pdf"'},
        )
    return ok_response([datos])


@router.get(
    "/reportes/horario-clases",
    tags=["Reportes"],
    summary="RF-027: Reporte Horario de Clases por período/grupo/docente/espacio (JSON o PDF)",
)
def reporte_horario_clases(
    id_periodo: int = Query(..., gt=0),
    id_grupo: Optional[int] = Query(default=None, gt=0),
    id_docente: Optional[int] = Query(default=None, gt=0),
    id_espacio: Optional[int] = Query(default=None, gt=0),
    formato: Literal["json", "pdf"] = Query(default="json"),
    db: Session = Depends(get_db),
    _user: Any = Depends(
        require_roles(
            "Coordinador académico",
            "Docente",
            "Personal administrativo",
            "Director",
            "Administrador",
        )
    ),
):
    datos = finance_service.generar_horario_clases_datos(
        db,
        id_periodo=id_periodo,
        id_grupo=id_grupo,
        id_docente=id_docente,
        id_espacio=id_espacio,
    )
    if formato == "pdf":
        pdf_bytes = finance_service.exportar_horario_clases_pdf(datos)
        return StreamingResponse(
            io.BytesIO(pdf_bytes),
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="horario_clases.pdf"'},
        )
    return ok_response([datos])


@router.get(
    "/reportes/comprobantes-venta",
    tags=["Reportes"],
    summary="RF-028: Resumen de Comprobantes de Venta excluyendo anulados del total (JSON o PDF)",
)
def reporte_comprobantes_venta(
    fecha_inicio: Optional[date] = Query(default=None),
    fecha_fin: Optional[date] = Query(default=None),
    formato: Literal["json", "pdf"] = Query(default="json"),
    db: Session = Depends(get_db),
    _user: Any = Depends(require_roles("Director", "Administrador", "Personal administrativo")),
):
    datos = finance_service.generar_resumen_comprobantes_datos(
        db,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
    )
    if formato == "pdf":
        pdf_bytes = finance_service.exportar_resumen_comprobantes_pdf(datos)
        return StreamingResponse(
            io.BytesIO(pdf_bytes),
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="resumen_comprobantes.pdf"'},
        )
    return ok_response([datos])
