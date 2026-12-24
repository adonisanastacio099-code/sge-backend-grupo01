"""Pruebas unitarias para app/service/finance_service.py (T02.04).

Cubre RF-018, RF-019 (DA-02 y máquina de estados SDD 2.4.4), RF-020, RF-022,
RF-023, RF-024 (DA-01 atomicidad ACID, partida doble, bloqueo borrado físico
y reversión trazable) y reportes RF-025..RF-028 (JSON, CSV, PDF).
Combina unittest.TestCase, unittest.mock (MagicMock/patch) y pytest.mark.parametrize.
Responsable: Segura Olaya Santiago Roberto (Integrante 3).
"""

import csv
import io
import unittest
from datetime import date, time
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

import app.model.academic_models as academic_models
import app.model.config_models as config_models
import app.model.finance_models as finance_models
from app.config.database import Base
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
from app.model.config_models import (
    CuentaContable,
    Docente,
    Estudiante,
    ParametroGeneral,
    Perfil,
    Usuario,
)
from app.model.finance_models import (
    AsientoContable,
    Caja,
    Comprobante,
    MovimientoCaja,
)
from app.response.response_rest import SGEException
from app.service.finance_service import (
    FinanceService,
    _calcular_impuesto_condicion,
    _money_float,
    _normalize_text,
    _obtener_parametro,
    _obtener_serie_comprobante_default,
    _pdf_safe,
    _to_money,
)


def _crear_db_memoria() -> Session:
    """Crea una sesión SQLite en memoria con claves foráneas habilitadas."""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    return factory()


def _sembrar_escenario_completo(db: Session, incluir_cuentas: bool = True) -> dict:
    """Siembra entidades base necesarias para probar todos los flujos de FinanceService."""
    perfil = Perfil(nombre="Personal administrativo", descripcion="Operaciones financieras")
    db.add(perfil)
    db.flush()

    usuario = Usuario(
        nombres="Santiago",
        apellidos="Segura",
        correo="ssegurao2004@gmail.com",
        nombre_usuario="ssegura",
        hash_contrasena="hash_test",
        estado="ACTIVO",
        id_perfil=perfil.id_perfil,
    )
    db.add(usuario)

    est1 = Estudiante(
        identificacion="1710034065",
        nombres="Ana",
        apellidos="Pérez",
        fecha_nacimiento=date(2012, 4, 15),
        direccion="Av. Quito 123",
        contacto="0991111111",
        representante_legal="Luis Pérez",
    )
    est2 = Estudiante(
        identificacion="0926687856",
        nombres="Carlos",
        apellidos="Vera",
        fecha_nacimiento=date(2012, 7, 20),
        direccion="Av. Guayaquil 456",
        contacto="0992222222",
        representante_legal="Elena Vera",
    )
    db.add_all([est1, est2])

    docente = Docente(
        identificacion="1713175071",
        nombres="Diego",
        apellidos="Mora",
        contacto="0987654321",
        formacion_academica="Licenciado en Ciencias",
        especialidad="Matemática",
        estado="ACTIVO",
    )
    db.add(docente)

    nivel1 = NivelEducativo(nombre="Noveno EGB")
    nivel2 = NivelEducativo(nombre="Décimo EGB")
    p1 = PeriodoLectivo(
        nombre="2026-2027",
        fecha_inicio=date(2026, 9, 1),
        fecha_fin=date(2027, 6, 30),
    )
    p2 = PeriodoLectivo(
        nombre="2027-2028",
        fecha_inicio=date(2027, 9, 1),
        fecha_fin=date(2028, 6, 30),
    )
    db.add_all([nivel1, nivel2, p1, p2])
    db.flush()

    plan = PlanEstudio(nombre="Plan EGB 2026", descripcion="Vigente", vigente=True, id_nivel=nivel1.id_nivel)
    db.add(plan)
    db.flush()

    asig1 = Asignatura(codigo="MAT-9", nombre="Matemática IX", descripcion="Álgebra", id_plan=plan.id_plan)
    asig2 = Asignatura(codigo="LEN-9", nombre="Lengua y Literatura", descripcion="Redacción", id_plan=plan.id_plan)
    db.add_all([asig1, asig2])

    grupo1 = Grupo(
        nombre="9no-A",
        modalidad="PRESENCIAL",
        cupo=1,
        estado="ACTIVO",
        id_periodo=p1.id_periodo,
        id_nivel=nivel1.id_nivel,
    )
    grupo2 = Grupo(
        nombre="9no-B",
        modalidad="VIRTUAL",
        cupo=5,
        estado="ACTIVO",
        id_periodo=p1.id_periodo,
        id_nivel=nivel1.id_nivel,
    )
    grupo_inactivo = Grupo(
        nombre="9no-CERRADO",
        modalidad="PRESENCIAL",
        cupo=5,
        estado="INACTIVO",
        id_periodo=p1.id_periodo,
        id_nivel=nivel1.id_nivel,
    )
    db.add_all([grupo1, grupo2, grupo_inactivo])
    db.flush()

    ga1 = GrupoAsignatura(id_grupo=grupo1.id_grupo, id_asignatura=asig1.id_asignatura)
    ga2 = GrupoAsignatura(id_grupo=grupo1.id_grupo, id_asignatura=asig2.id_asignatura)
    ga_g2 = GrupoAsignatura(id_grupo=grupo2.id_grupo, id_asignatura=asig1.id_asignatura)
    db.add_all([ga1, ga2, ga_g2])
    db.flush()

    asig_doc1 = AsignacionDocente(id_grupo_asignatura=ga1.id_grupo_asignatura, id_docente=docente.id_docente)
    asig_doc2 = AsignacionDocente(id_grupo_asignatura=ga2.id_grupo_asignatura, id_docente=docente.id_docente)
    db.add_all([asig_doc1, asig_doc2])

    espacio = EspacioFisico(nombre="Aula 101", capacidad=30, tipo="AULA")
    db.add(espacio)
    db.flush()

    ge1 = GrupoEspacio(id_grupo=grupo1.id_grupo, id_espacio=espacio.id_espacio)
    db.add(ge1)
    db.flush()

    # Horarios intencionalmente desordenados para verificar orden Lunes..Domingo + hora
    h_miercoles = Horario(
        dia="Miércoles",
        hora_inicio=time(10, 0),
        hora_fin=time(11, 0),
        id_asignacion=asig_doc2.id_asignacion,
        id_grupo_espacio=ge1.id_grupo_espacio,
    )
    h_lunes_tarde = Horario(
        dia="Lunes",
        hora_inicio=time(9, 0),
        hora_fin=time(10, 0),
        id_asignacion=asig_doc2.id_asignacion,
        id_grupo_espacio=ge1.id_grupo_espacio,
    )
    h_lunes_manana = Horario(
        dia="Lunes",
        hora_inicio=time(7, 30),
        hora_fin=time(8, 30),
        id_asignacion=asig_doc1.id_asignacion,
        id_grupo_espacio=ge1.id_grupo_espacio,
    )
    db.add_all([h_miercoles, h_lunes_tarde, h_lunes_manana])

    db.add_all(
        [
            ParametroGeneral(clave="SERIE_COMPROBANTE_DEFAULT", valor="001-002"),
            ParametroGeneral(clave="TIPO_COMPROBANTE_DEFAULT", valor="FACTURA"),
        ]
    )

    cuentas = {}
    if incluir_cuentas:
        c_caja = CuentaContable(codigo="1.1.01", nombre="Caja General", clasificacion="ACTIVO")
        c_ing = CuentaContable(codigo="4.1.01", nombre="Ingresos Operacionales", clasificacion="INGRESO")
        c_egr = CuentaContable(codigo="5.1.01", nombre="Gastos Generales", clasificacion="EGRESO")
        db.add_all([c_caja, c_ing, c_egr])
        db.flush()
        cuentas = {"caja": c_caja, "ing": c_ing, "egr": c_egr}

    caja = Caja(saldo=Decimal("0.00"))
    db.add(caja)
    db.commit()

    return {
        "usuario": usuario,
        "est1": est1,
        "est2": est2,
        "docente": docente,
        "nivel1": nivel1,
        "nivel2": nivel2,
        "p1": p1,
        "p2": p2,
        "asig1": asig1,
        "asig2": asig2,
        "grupo1": grupo1,
        "grupo2": grupo2,
        "grupo_inactivo": grupo_inactivo,
        "ga1": ga1,
        "ga2": ga2,
        "ga_g2": ga_g2,
        "espacio": espacio,
        "cuentas": cuentas,
        "caja": caja,
    }


@pytest.fixture
def db_fin():
    """Fixture SQLite en memoria para pruebas unitarias de FinanceService."""
    session = _crear_db_memoria()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def service() -> FinanceService:
    return FinanceService()


# ============================================================================
# 1. unittest.TestCase + unittest.mock: Utilidades y Rollback DA-01 con Mocks
# ============================================================================


class TestFinanceServiceMockYUtilidades(unittest.TestCase):
    """Pruebas unitarias puras con unittest.TestCase y unittest.mock (DA-01 y utilidades)."""

    def setUp(self) -> None:
        self.service = FinanceService()

    def test_utilidades_monetarias_e_impuestos_calculan_con_precision_decimal(self) -> None:
        self.assertEqual(_to_money("12.345"), Decimal("12.35"))
        self.assertEqual(_to_money(100), Decimal("100.00"))
        self.assertAlmostEqual(_money_float(Decimal("45.678")), 45.68, places=2)
        self.assertEqual(_money_float(None), 0.0)
        self.assertEqual(_normalize_text("  Miércoles "), "MIERCOLES")

        with self.assertRaises(SGEException) as ctx:
            _to_money("no-es-numero", "subtotal")
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertEqual(ctx.exception.campo, "subtotal")

        casos_impuesto = [
            (Decimal("100.00"), "IVA_15", Decimal("15.00")),
            (Decimal("50.00"), "IVA_12", Decimal("6.00")),
            (Decimal("100.00"), "EXENTO", Decimal("0.00")),
            (Decimal("100.00"), "IVA_0", Decimal("0.00")),
            (Decimal("100.00"), "DESCONOCIDO", Decimal("0.00")),
        ]
        for subtotal, cond, esperado in casos_impuesto:
            with self.subTest(condicion=cond):
                self.assertEqual(_calcular_impuesto_condicion(subtotal, cond), esperado)

        sanitizado = _pdf_safe("Reporte \u2014 Mañana \u2022 \u201cSGE\u201d")
        self.assertEqual(sanitizado, 'Reporte - Mañana * "SGE"')

    def test_registrar_movimiento_caja_cuenta_inexistente_ejecuta_rollback_y_no_commit(self) -> None:
        """DA-01 con unittest.mock: cuenta inexistente dispara db.rollback() y preserva saldo."""
        mock_db = MagicMock(spec=Session)
        caja_simulada = Caja(id_caja=1, saldo=Decimal("200.00"))
        usuario_mock = MagicMock(id_usuario=7)

        # db.get(CuentaContable, 999) devuelve None -> cuenta inexistente
        mock_db.get.return_value = None

        with patch.object(self.service.caja_repo, "find_by_id", return_value=caja_simulada):
            with self.assertRaises(SGEException) as exc_ctx:
                self.service.registrar_movimiento_caja(
                    mock_db,
                    {
                        "concepto": "Ingreso prueba rollback",
                        "respaldo": "DOC-001",
                        "importe": Decimal("50.00"),
                        "tipo": "INGRESO",
                        "id_caja": 1,
                        "id_cuenta_debe": 999,
                        "id_cuenta_haber": 998,
                    },
                    usuario_mock,
                )

        self.assertEqual(exc_ctx.exception.status_code, 400)
        self.assertEqual(exc_ctx.exception.campo, "id_cuenta_debe")
        mock_db.rollback.assert_called_once()
        mock_db.commit.assert_not_called()
        self.assertEqual(caja_simulada.saldo, Decimal("200.00"))

    def test_registrar_movimiento_caja_error_inesperado_ejecuta_rollback_sin_exponer_traza(self) -> None:
        """Verifica que un fallo de BD en commit hace rollback y oculta detalles internos."""
        mock_db = MagicMock(spec=Session)
        usuario_mock = MagicMock(id_usuario=1)

        with patch.object(
            self.service,
            "_registrar_movimiento_y_asiento_sin_commit",
            side_effect=RuntimeError("SQLITE_LOCKED secret table info"),
        ):
            with self.assertRaises(SGEException) as exc_ctx:
                self.service.registrar_movimiento_caja(
                    mock_db,
                    {"concepto": "Test", "respaldo": "R-1", "importe": 10, "tipo": "INGRESO"},
                    usuario_mock,
                )

        self.assertEqual(exc_ctx.exception.status_code, 500)
        self.assertNotIn("SQLITE_LOCKED", exc_ctx.exception.mensaje)
        mock_db.rollback.assert_called_once()

    def test_bloquear_eliminacion_contable_lanza_409_da01(self) -> None:
        for entidad in ("movimiento_caja", "asiento_contable"):
            with self.subTest(entidad=entidad):
                with self.assertRaises(SGEException) as ctx:
                    self.service.bloquear_eliminacion_contable(entidad)
                self.assertEqual(ctx.exception.status_code, 409)
                self.assertIn("DA-01", ctx.exception.mensaje)
                self.assertIn("reversión", ctx.exception.mensaje)


# ============================================================================
# 2. RF-018: Rubros (CRUD y unicidad por período)
# ============================================================================


def test_crear_rubro_duplicado_mismo_periodo_409_y_otro_periodo_ok(
    db_fin: Session,
    service: FinanceService,
) -> None:
    ctx = _sembrar_escenario_completo(db_fin)

    creado = service.crear_rubro(
        db_fin,
        {
            "codigo": "MAT-2026",
            "descripcion": "Matrícula ordinaria",
            "importe": Decimal("120.50"),
            "condicion_tributaria": "EXENTO",
            "id_periodo": ctx["p1"].id_periodo,
        },
    )
    assert creado["codigo"] == "MAT-2026"
    assert creado["importe"] == 120.50
    assert creado["condicion_tributaria"] == "EXENTO"

    # Mismo código en mismo período -> 409
    with pytest.raises(SGEException) as exc_dup:
        service.crear_rubro(
            db_fin,
            {
                "codigo": "mat-2026",
                "descripcion": "Duplicado",
                "importe": Decimal("100.00"),
                "condicion_tributaria": "EXENTO",
                "id_periodo": ctx["p1"].id_periodo,
            },
        )
    assert exc_dup.value.status_code == 409
    assert exc_dup.value.campo == "codigo"

    # Mismo código en otro período -> permitido
    otro = service.crear_rubro(
        db_fin,
        {
            "codigo": "MAT-2026",
            "descripcion": "Matrícula siguiente periodo",
            "importe": Decimal("135.00"),
            "condicion_tributaria": "IVA_15",
            "id_periodo": ctx["p2"].id_periodo,
        },
    )
    assert otro["id_periodo"] == ctx["p2"].id_periodo
    assert otro["importe"] == 135.00


def test_rubro_crud_completo_validaciones_y_bloqueo_eliminacion_referenciado(
    db_fin: Session,
    service: FinanceService,
) -> None:
    ctx = _sembrar_escenario_completo(db_fin)

    # Validaciones de entrada
    with pytest.raises(SGEException) as exc_imp:
        service.crear_rubro(
            db_fin,
            {
                "codigo": "R-0",
                "descripcion": "Inválido",
                "importe": 0,
                "condicion_tributaria": "EXENTO",
                "id_periodo": ctx["p1"].id_periodo,
            },
        )
    assert exc_imp.value.status_code == 400

    with pytest.raises(SGEException) as exc_per:
        service.crear_rubro(
            db_fin,
            {
                "codigo": "R-404",
                "descripcion": "Sin periodo",
                "importe": 25,
                "condicion_tributaria": "EXENTO",
                "id_periodo": 9999,
            },
        )
    assert exc_per.value.status_code == 404

    r1 = service.crear_rubro(
        db_fin,
        {
            "codigo": "PEN-01",
            "descripcion": "Pensión mensual",
            "importe": 80,
            "condicion_tributaria": "EXENTO",
            "id_periodo": ctx["p1"].id_periodo,
        },
    )
    r2 = service.crear_rubro(
        db_fin,
        {
            "codigo": "SEG-01",
            "descripcion": "Seguro estudiantil",
            "importe": 20,
            "condicion_tributaria": "IVA_15",
            "id_periodo": ctx["p1"].id_periodo,
        },
    )

    assert len(service.listar_rubros(db_fin, id_periodo=ctx["p1"].id_periodo)) == 2
    obtenido = service.obtener_rubro(db_fin, r1["id_rubro"])
    assert obtenido["descripcion"] == "Pensión mensual"

    with pytest.raises(SGEException) as exc_no:
        service.obtener_rubro(db_fin, 99999)
    assert exc_no.value.status_code == 404

    # Actualizar rubro OK y rechazo por duplicado
    actualizado = service.actualizar_rubro(
        db_fin,
        r1["id_rubro"],
        {"descripcion": "Pensión actualizada", "importe": 90.00, "condicion_tributaria": "iva_15"},
    )
    assert actualizado["descripcion"] == "Pensión actualizada"
    assert actualizado["importe"] == 90.00
    assert actualizado["condicion_tributaria"] == "IVA_15"

    with pytest.raises(SGEException) as exc_upd_dup:
        service.actualizar_rubro(db_fin, r1["id_rubro"], {"codigo": "SEG-01"})
    assert exc_upd_dup.value.status_code == 409

    # Eliminar rubro no referenciado OK
    eliminado = service.eliminar_rubro(db_fin, r2["id_rubro"])
    assert eliminado["id_rubro"] == r2["id_rubro"]

    # Asociar r1 a matrícula -> bloquear eliminación con 409
    service.registrar_matricula(
        db_fin,
        {
            "id_estudiante": ctx["est1"].id_estudiante,
            "id_periodo": ctx["p1"].id_periodo,
            "id_nivel": ctx["nivel1"].id_nivel,
            "id_grupo": ctx["grupo1"].id_grupo,
            "rubro_ids": [r1["id_rubro"]],
        },
    )
    with pytest.raises(SGEException) as exc_ref:
        service.eliminar_rubro(db_fin, r1["id_rubro"])
    assert exc_ref.value.status_code == 409


# ============================================================================
# 3. RF-019: Matrículas (DA-02 + Máquina de Estados SDD 2.4.4)
# ============================================================================


def test_registrar_matricula_da02_rechaza_doble_matricula_y_cupo_lleno(
    db_fin: Session,
    service: FinanceService,
) -> None:
    ctx = _sembrar_escenario_completo(db_fin)
    rubro = service.crear_rubro(
        db_fin,
        {
            "codigo": "MAT-1",
            "descripcion": "Matrícula",
            "importe": 100,
            "condicion_tributaria": "EXENTO",
            "id_periodo": ctx["p1"].id_periodo,
        },
    )

    # grupo1 tiene cupo=1; se inscribe est1 automáticamente en sus 2 GrupoAsignatura
    mat1 = service.registrar_matricula(
        db_fin,
        {
            "id_estudiante": ctx["est1"].id_estudiante,
            "id_periodo": ctx["p1"].id_periodo,
            "id_nivel": ctx["nivel1"].id_nivel,
            "id_grupo": ctx["grupo1"].id_grupo,
            "rubros": [{"id_rubro": rubro["id_rubro"], "importe": Decimal("110.00")}],
        },
    )
    assert mat1["estado"] == "REGISTRADA"
    assert len(mat1["asignaturas"]) == 2
    assert mat1["total_rubros"] == 110.0

    # DA-02 (1): Mismo estudiante en mismo período (incluso en otro grupo con cupo) -> 409
    with pytest.raises(SGEException) as exc_doble:
        service.registrar_matricula(
            db_fin,
            {
                "id_estudiante": ctx["est1"].id_estudiante,
                "id_periodo": ctx["p1"].id_periodo,
                "id_nivel": ctx["nivel1"].id_nivel,
                "id_grupo": ctx["grupo2"].id_grupo,
            },
        )
    assert exc_doble.value.status_code == 409
    assert exc_doble.value.campo == "id_estudiante"

    # DA-02 (2): Otro estudiante en grupo1 con cupo=1 ya lleno -> 409
    with pytest.raises(SGEException) as exc_cupo:
        service.registrar_matricula(
            db_fin,
            {
                "id_estudiante": ctx["est2"].id_estudiante,
                "id_periodo": ctx["p1"].id_periodo,
                "id_nivel": ctx["nivel1"].id_nivel,
                "id_grupo": ctx["grupo1"].id_grupo,
            },
        )
    assert exc_cupo.value.status_code == 409
    assert exc_cupo.value.campo == "id_grupo"

    # Validación: grupo inactivo y nivel incompatible -> 400
    with pytest.raises(SGEException) as exc_inact:
        service.registrar_matricula(
            db_fin,
            {
                "id_estudiante": ctx["est2"].id_estudiante,
                "id_periodo": ctx["p1"].id_periodo,
                "id_nivel": ctx["nivel1"].id_nivel,
                "id_grupo": ctx["grupo_inactivo"].id_grupo,
            },
        )
    assert exc_inact.value.status_code == 400

    with pytest.raises(SGEException) as exc_niv:
        service.registrar_matricula(
            db_fin,
            {
                "id_estudiante": ctx["est2"].id_estudiante,
                "id_periodo": ctx["p1"].id_periodo,
                "id_nivel": ctx["nivel2"].id_nivel,
                "id_grupo": ctx["grupo2"].id_grupo,
            },
        )
    assert exc_niv.value.status_code == 400

    # Listado y obtención
    assert len(service.listar_matriculas(db_fin, id_periodo=ctx["p1"].id_periodo)) == 1
    assert service.obtener_matricula(db_fin, mat1["id_matricula"])["estudiante_identificacion"] == "1710034065"


def test_cambiar_estado_matricula_flujo_completo_valido_sdd_244(
    db_fin: Session,
    service: FinanceService,
) -> None:
    ctx = _sembrar_escenario_completo(db_fin)
    mat = service.registrar_matricula(
        db_fin,
        {
            "estado": "PENDIENTE",
            "id_estudiante": ctx["est1"].id_estudiante,
            "id_periodo": ctx["p1"].id_periodo,
            "id_nivel": ctx["nivel1"].id_nivel,
            "id_grupo": ctx["grupo2"].id_grupo,
            "grupo_asignatura_ids": [ctx["ga_g2"].id_grupo_asignatura],
        },
    )
    assert mat["estado"] == "PENDIENTE"
    assert len(mat["asignaturas"]) == 1

    for siguiente in ("VALIDANDO", "REGISTRADA", "ACTIVA", "FINALIZADA"):
        mat = service.cambiar_estado_matricula(db_fin, mat["id_matricula"], siguiente)
        assert mat["estado"] == siguiente


@pytest.mark.parametrize(
    "ruta_previa,estado_destino_invalido",
    [
        (["PENDIENTE"], "ACTIVA"),
        (["PENDIENTE"], "FINALIZADA"),
        (["PENDIENTE", "VALIDANDO"], "ACTIVA"),
        (["PENDIENTE", "VALIDANDO"], "FINALIZADA"),
        (["PENDIENTE", "VALIDANDO", "REGISTRADA"], "VALIDANDO"),
        (["PENDIENTE", "VALIDANDO", "REGISTRADA"], "FINALIZADA"),
        (["PENDIENTE", "VALIDANDO", "REGISTRADA", "ACTIVA"], "REGISTRADA"),
        (["PENDIENTE", "VALIDANDO", "REGISTRADA", "ACTIVA", "FINALIZADA"], "ACTIVA"),
        (["PENDIENTE", "VALIDANDO", "REGISTRADA", "ACTIVA", "FINALIZADA"], "CANCELADA"),
        (["PENDIENTE", "RECHAZADA"], "REGISTRADA"),
        (["PENDIENTE", "RECHAZADA"], "VALIDANDO"),
        (["PENDIENTE", "CANCELADA"], "ACTIVA"),
        (["PENDIENTE", "CANCELADA"], "REGISTRADA"),
    ],
)
def test_cambiar_estado_matricula_transiciones_invalidas_rechazadas_409(
    db_fin: Session,
    service: FinanceService,
    ruta_previa: list[str],
    estado_destino_invalido: str,
) -> None:
    ctx = _sembrar_escenario_completo(db_fin)
    mat = service.registrar_matricula(
        db_fin,
        {
            "estado": ruta_previa[0],
            "id_estudiante": ctx["est1"].id_estudiante,
            "id_periodo": ctx["p1"].id_periodo,
            "id_nivel": ctx["nivel1"].id_nivel,
            "id_grupo": ctx["grupo2"].id_grupo,
        },
    )
    for paso in ruta_previa[1:]:
        mat = service.cambiar_estado_matricula(db_fin, mat["id_matricula"], paso)

    with pytest.raises(SGEException) as exc:
        service.cambiar_estado_matricula(db_fin, mat["id_matricula"], estado_destino_invalido)
    assert exc.value.status_code == 409
    assert exc.value.campo == "estado"


def test_cambiar_estado_matricula_estado_desconocido_400_y_no_existe_404(
    db_fin: Session,
    service: FinanceService,
) -> None:
    ctx = _sembrar_escenario_completo(db_fin)
    mat = service.registrar_matricula(
        db_fin,
        {
            "id_estudiante": ctx["est1"].id_estudiante,
            "id_periodo": ctx["p1"].id_periodo,
            "id_nivel": ctx["nivel1"].id_nivel,
            "id_grupo": ctx["grupo2"].id_grupo,
        },
    )
    with pytest.raises(SGEException) as exc_400:
        service.cambiar_estado_matricula(db_fin, mat["id_matricula"], "INEXISTENTE")
    assert exc_400.value.status_code == 400

    with pytest.raises(SGEException) as exc_404:
        service.cambiar_estado_matricula(db_fin, 99999, "ACTIVA")
    assert exc_404.value.status_code == 404


# ============================================================================
# 4. RF-020 y RF-022: Pagos, Correlativos, Serie Default, PDF y Anulación
# ============================================================================


def test_registrar_pago_matricula_y_otros_ingresos_calcula_decimal_y_correlativos(
    db_fin: Session,
    service: FinanceService,
) -> None:
    ctx = _sembrar_escenario_completo(db_fin)

    # Verificar lectura insensible a mayúsculas de SERIE_COMPROBANTE_DEFAULT
    assert _obtener_parametro(db_fin, "serie_comprobante_default", "FALLBACK") == "001-002"
    assert _obtener_serie_comprobante_default(db_fin) == "001-002"

    r_iva = service.crear_rubro(
        db_fin,
        {
            "codigo": "UNI-01",
            "descripcion": "Uniforme institucional",
            "importe": Decimal("100.00"),
            "condicion_tributaria": "IVA_15",
            "id_periodo": ctx["p1"].id_periodo,
        },
    )
    mat = service.registrar_matricula(
        db_fin,
        {
            "id_estudiante": ctx["est1"].id_estudiante,
            "id_periodo": ctx["p1"].id_periodo,
            "id_nivel": ctx["nivel1"].id_nivel,
            "id_grupo": ctx["grupo2"].id_grupo,
            "rubro_ids": [r_iva["id_rubro"]],
        },
    )
    id_mat_rubro = mat["rubros"][0]["id_matricula_rubro"]

    # RF-020: Pago confirmado con impuesto auto-calculado desde condicion_tributaria IVA_15
    pago1 = service.registrar_pago(
        db_fin,
        {
            "fecha": date(2026, 9, 10),
            "pagador": "Luis Pérez",
            "identificacion_pagador": "1710034065",
            "forma_pago": "TRANSFERENCIA",
            "estado": "CONFIRMADO",
            "id_matricula": mat["id_matricula"],
            "detalles": [
                {
                    "concepto": "Uniforme institucional",
                    "subtotal": Decimal("100.00"),
                    "id_matricula_rubro": id_mat_rubro,
                },
                {
                    "concepto": "Matrícula exenta",
                    "subtotal": Decimal("50.55"),
                    "impuesto": Decimal("0.00"),
                },
            ],
        },
        ctx["usuario"],
    )

    assert pago1["comprobante"]["serie"] == "001-002"
    assert pago1["comprobante"]["numero"] == "000000001"
    assert pago1["comprobante"]["tipo"] == "FACTURA"
    assert pago1["comprobante"]["subtotal"] == 150.55
    assert pago1["comprobante"]["impuestos"] == 15.00
    assert pago1["comprobante"]["total"] == 165.55
    assert pago1["importe"] == 165.55
    assert pago1["id_movimiento_caja"] is not None
    assert pago1["id_asiento_contable"] is not None

    # La matrícula REGISTRADA debe haberse activado automáticamente a ACTIVA
    mat_actualizada = service.obtener_matricula(db_fin, mat["id_matricula"])
    assert mat_actualizada["estado"] == "ACTIVA"

    # Saldo de caja refleja el ingreso exacto
    caja = service.obtener_caja(db_fin, ctx["caja"].id_caja)
    assert caja["saldo"] == 165.55

    # RF-022: Otro ingreso institucional (id_matricula=None) -> correlativo 000000002
    pago2 = service.registrar_pago(
        db_fin,
        {
            "fecha": date(2026, 9, 11),
            "pagador": "Proveedor Cafetería",
            "identificacion_pagador": "1790011223001",
            "forma_pago": "EFECTIVO",
            "estado": "CONFIRMADO",
            "id_matricula": None,
            "detalles": [
                {"concepto": "Arriendo bar escolar", "subtotal": Decimal("200.00"), "impuesto": Decimal("30.00")}
            ],
        },
        ctx["usuario"],
    )
    assert pago2["comprobante"]["serie"] == "001-002"
    assert pago2["comprobante"]["numero"] == "000000002"
    assert pago2["comprobante"]["total"] == 230.00
    assert service.obtener_caja(db_fin, ctx["caja"].id_caja)["saldo"] == 395.55

    # Exportación PDF del comprobante empieza con %PDF
    pdf_bytes, filename = service.generar_comprobante_pdf(db_fin, pago1["comprobante"]["id_comprobante"])
    assert pdf_bytes.startswith(b"%PDF")
    assert filename == "comprobante_001-002-000000001.pdf"


def test_pago_pendiente_confirmar_y_anular_comprobante_revierte_caja(
    db_fin: Session,
    service: FinanceService,
) -> None:
    ctx = _sembrar_escenario_completo(db_fin)

    pago_pend = service.registrar_pago(
        db_fin,
        {
            "fecha": date(2026, 9, 12),
            "pagador": "Elena Vera",
            "identificacion_pagador": "0926687856",
            "forma_pago": "DEPOSITO",
            "estado": "PENDIENTE",
            "detalles": [{"concepto": "Certificado", "subtotal": Decimal("25.00"), "impuesto": Decimal("0.00")}],
        },
        ctx["usuario"],
    )
    assert pago_pend["estado"] == "PENDIENTE"
    assert pago_pend["comprobante"] is None
    assert service.obtener_caja(db_fin, ctx["caja"].id_caja)["saldo"] == 0.0

    # Confirmar pago pendiente -> genera comprobante, suma caja y asiento
    confirmado = service.confirmar_pago(db_fin, pago_pend["id_pago"], {}, ctx["usuario"])
    assert confirmado["estado"] == "CONFIRMADO"
    assert confirmado["comprobante"]["numero"] == "000000001"
    assert service.obtener_caja(db_fin, ctx["caja"].id_caja)["saldo"] == 25.0

    # Re-confirmar falla 409
    with pytest.raises(SGEException) as exc_reconf:
        service.confirmar_pago(db_fin, pago_pend["id_pago"], {}, ctx["usuario"])
    assert exc_reconf.value.status_code == 409

    # Anular comprobante -> estado ANULADO, pago ANULADO y caja revertida a 0.00
    anulado = service.anular_comprobante(
        db_fin,
        confirmado["comprobante"]["id_comprobante"],
        "Error en datos del cliente",
        ctx["usuario"],
    )
    assert anulado["estado"] == "ANULADO"
    assert anulado["id_movimiento_reversion"] is not None
    assert service.obtener_pago(db_fin, pago_pend["id_pago"])["estado"] == "ANULADO"
    assert service.obtener_caja(db_fin, ctx["caja"].id_caja)["saldo"] == 0.0

    # Re-anular falla 409
    with pytest.raises(SGEException) as exc_reanul:
        service.anular_comprobante(
            db_fin,
            confirmado["comprobante"]["id_comprobante"],
            "Segundo intento",
            ctx["usuario"],
        )
    assert exc_reanul.value.status_code == 409


# ============================================================================
# 5. RF-023 y RF-024 (DA-01): Caja, Partida Doble, Rollback y Reversión
# ============================================================================


def test_caja_ingreso_egreso_saldo_insuficiente_y_reversion_trazable(
    db_fin: Session,
    service: FinanceService,
) -> None:
    ctx = _sembrar_escenario_completo(db_fin)

    # Crear caja con saldo negativo falla 400; válida OK
    with pytest.raises(SGEException) as exc_neg:
        service.crear_caja(db_fin, Decimal("-10.00"))
    assert exc_neg.value.status_code == 400

    nueva_caja = service.crear_caja(db_fin, Decimal("100.00"))
    assert nueva_caja["saldo"] == 100.0
    assert len(service.listar_cajas(db_fin)) == 2

    # Ingreso suma saldo y genera asiento equilibrado Debe == Haber
    mov_ing = service.registrar_movimiento_caja(
        db_fin,
        {
            "fecha": date(2026, 9, 15),
            "hora": time(9, 0, 0),
            "concepto": "Aporte eventos",
            "respaldo": "REC-100",
            "importe": Decimal("250.00"),
            "tipo": "INGRESO",
            "id_caja": nueva_caja["id_caja"],
        },
        ctx["usuario"],
    )
    assert mov_ing["saldo_caja_actual"] == 350.0
    assert mov_ing["asiento"]["total_debe"] == 250.0
    assert mov_ing["asiento"]["total_haber"] == 250.0
    assert len(mov_ing["asiento"]["detalles"]) == 2

    # Egreso resta saldo
    mov_egr = service.registrar_movimiento_caja(
        db_fin,
        {
            "fecha": date(2026, 9, 15),
            "hora": time(10, 0, 0),
            "concepto": "Compra papelería",
            "respaldo": "FAC-200",
            "importe": Decimal("150.00"),
            "tipo": "EGRESO",
            "id_caja": nueva_caja["id_caja"],
        },
        ctx["usuario"],
    )
    assert mov_egr["saldo_caja_actual"] == 200.0
    assert mov_egr["asiento"]["total_debe"] == 150.0
    assert mov_egr["asiento"]["total_haber"] == 150.0

    # Egreso sin fondos -> 409 y saldo intacto (200.00)
    with pytest.raises(SGEException) as exc_fondos:
        service.registrar_movimiento_caja(
            db_fin,
            {
                "concepto": "Egreso excesivo",
                "respaldo": "FAC-999",
                "importe": Decimal("500.00"),
                "tipo": "EGRESO",
                "id_caja": nueva_caja["id_caja"],
            },
            ctx["usuario"],
        )
    assert exc_fondos.value.status_code == 409
    assert service.obtener_caja(db_fin, nueva_caja["id_caja"])["saldo"] == 200.0

    # Reversión del egreso de 150 -> crea contra-movimiento INGRESO con id_movimiento_origen y restaura saldo a 350
    mov_rev = service.revertir_movimiento_caja(
        db_fin,
        mov_egr["id_movimiento"],
        "Factura anulada por proveedor",
        ctx["usuario"],
    )
    assert mov_rev["tipo"] == "INGRESO"
    assert mov_rev["id_movimiento_origen"] == mov_egr["id_movimiento"]
    assert mov_rev["saldo_caja_actual"] == 350.0
    assert mov_rev["asiento"]["total_debe"] == 150.0
    assert mov_rev["asiento"]["total_haber"] == 150.0

    # Verificar que el contra-asiento invirtió Debe y Haber respecto al original
    det_orig = mov_egr["asiento"]["detalles"]
    det_rev = mov_rev["asiento"]["detalles"]
    assert det_rev[0]["id_cuenta"] == det_orig[0]["id_cuenta"]
    assert det_rev[0]["haber"] == det_orig[0]["debe"]
    assert det_rev[1]["debe"] == det_orig[1]["haber"]

    # Revertir por segunda vez -> 409
    with pytest.raises(SGEException) as exc_doble_rev:
        service.revertir_movimiento_caja(db_fin, mov_egr["id_movimiento"], "Duplicado", ctx["usuario"])
    assert exc_doble_rev.value.status_code == 409

    # Listar movimientos y asientos
    assert len(service.listar_movimientos_caja(db_fin, id_caja=nueva_caja["id_caja"])) == 3
    asientos = service.listar_asientos_contables(db_fin)
    assert len(asientos) == 3
    assert service.obtener_asiento_contable(db_fin, asientos[0]["id_asiento"])["total_debe"] == 250.0


def test_da01_rollback_real_en_bd_cuando_falta_cuenta_o_asiento_descuadrado(
    db_fin: Session,
    service: FinanceService,
) -> None:
    """Verifica rollback real en SQLite: cero registros parciales ni cambio de saldo."""
    ctx = _sembrar_escenario_completo(db_fin, incluir_cuentas=False)

    # Sin cuentas contables por defecto (1.1.01/4.1.01) -> falla 400 y rollback total
    with pytest.raises(SGEException) as exc_sin_cuenta:
        service.registrar_movimiento_caja(
            db_fin,
            {
                "concepto": "Ingreso sin plan contable",
                "respaldo": "DOC-1",
                "importe": Decimal("80.00"),
                "tipo": "INGRESO",
                "id_caja": ctx["caja"].id_caja,
            },
            ctx["usuario"],
        )
    assert exc_sin_cuenta.value.status_code == 400
    assert service.obtener_caja(db_fin, ctx["caja"].id_caja)["saldo"] == 0.0
    assert db_fin.query(MovimientoCaja).count() == 0
    assert db_fin.query(AsientoContable).count() == 0

    # Crear 2 cuentas y probar asiento explícito descuadrado (Debe 100 != Haber 80) -> rollback total
    c1 = CuentaContable(codigo="1.1.01", nombre="Caja", clasificacion="ACTIVO")
    c2 = CuentaContable(codigo="4.1.01", nombre="Ingresos", clasificacion="INGRESO")
    db_fin.add_all([c1, c2])
    db_fin.commit()

    with pytest.raises(SGEException) as exc_desc:
        service.registrar_movimiento_caja(
            db_fin,
            {
                "concepto": "Asiento descuadrado",
                "respaldo": "DOC-2",
                "importe": Decimal("100.00"),
                "tipo": "INGRESO",
                "id_caja": ctx["caja"].id_caja,
                "detalles_asiento": [
                    {"id_cuenta": c1.id_cuenta, "debe": Decimal("100.00"), "haber": Decimal("0.00")},
                    {"id_cuenta": c2.id_cuenta, "debe": Decimal("0.00"), "haber": Decimal("80.00")},
                ],
            },
            ctx["usuario"],
        )
    assert exc_desc.value.status_code == 400
    assert service.obtener_caja(db_fin, ctx["caja"].id_caja)["saldo"] == 0.0
    assert db_fin.query(MovimientoCaja).count() == 0
    assert db_fin.query(AsientoContable).count() == 0


# ============================================================================
# 6. RF-025 .. RF-028: Reportes (JSON, CSV y PDF)
# ============================================================================


def test_reporte_libro_diario_json_csv_y_pdf_cuadra_totales_rf025(
    db_fin: Session,
    service: FinanceService,
) -> None:
    ctx = _sembrar_escenario_completo(db_fin)
    service.registrar_movimiento_caja(
        db_fin,
        {
            "fecha": date(2026, 9, 20),
            "hora": time(8, 30),
            "concepto": "Cobro pensiones",
            "respaldo": "COMP-01",
            "importe": Decimal("300.00"),
            "tipo": "INGRESO",
        },
        ctx["usuario"],
    )
    service.registrar_movimiento_caja(
        db_fin,
        {
            "fecha": date(2026, 9, 21),
            "hora": time(11, 0),
            "concepto": "Pago servicios básicos",
            "respaldo": "COMP-02",
            "importe": Decimal("120.00"),
            "tipo": "EGRESO",
        },
        ctx["usuario"],
    )

    with pytest.raises(SGEException) as exc_rango:
        service.generar_libro_diario_datos(db_fin, date(2026, 9, 30), date(2026, 9, 1))
    assert exc_rango.value.status_code == 400

    datos = service.generar_libro_diario_datos(db_fin, date(2026, 9, 1), date(2026, 9, 30))
    assert datos["cantidad_asientos"] == 2
    assert datos["total_debe"] == 420.0
    assert datos["total_haber"] == 420.0
    assert datos["diferencia"] == 0.0

    # CSV: cabecera exacta y fila de totales
    csv_bytes = service.exportar_libro_diario_csv(datos)
    filas = list(csv.reader(io.StringIO(csv_bytes.decode("utf-8"))))
    assert filas[0] == [
        "id_asiento",
        "fecha",
        "descripcion",
        "codigo_cuenta",
        "nombre_cuenta",
        "debe",
        "haber",
    ]
    assert filas[-1][0] == "TOTAL"
    assert filas[-1][5] == "420.00"
    assert filas[-1][6] == "420.00"

    # PDF comienza con %PDF
    pdf_bytes = service.exportar_libro_diario_pdf(datos)
    assert pdf_bytes.startswith(b"%PDF")


def test_reporte_record_academico_calcula_promedios_y_exporta_pdf_rf026(
    db_fin: Session,
    service: FinanceService,
) -> None:
    ctx = _sembrar_escenario_completo(db_fin)
    mat = service.registrar_matricula(
        db_fin,
        {
            "id_estudiante": ctx["est1"].id_estudiante,
            "id_periodo": ctx["p1"].id_periodo,
            "id_nivel": ctx["nivel1"].id_nivel,
            "id_grupo": ctx["grupo1"].id_grupo,
        },
    )
    ma_ids = [a["id_matricula_asignatura"] for a in mat["asignaturas"]]
    db_fin.add_all(
        [
            Calificacion(
                componentes={"aporte1": 9.0, "examen": 10.0},
                ponderaciones={"aporte1": 0.5, "examen": 0.5},
                nota_final=Decimal("9.50"),
                id_matricula_asignatura=ma_ids[0],
            ),
            Calificacion(
                componentes={"aporte1": 8.0, "examen": 9.0},
                ponderaciones={"aporte1": 0.5, "examen": 0.5},
                nota_final=Decimal("8.50"),
                id_matricula_asignatura=ma_ids[1],
            ),
        ]
    )
    db_fin.commit()

    with pytest.raises(SGEException) as exc_400:
        service.generar_record_academico_datos(db_fin)
    assert exc_400.value.status_code == 400

    with pytest.raises(SGEException) as exc_404:
        service.generar_record_academico_datos(db_fin, identificacion="0000000000")
    assert exc_404.value.status_code == 404

    datos = service.generar_record_academico_datos(db_fin, identificacion=ctx["est1"].identificacion)
    assert datos["estudiante"]["id_estudiante"] == ctx["est1"].id_estudiante
    assert len(datos["periodos"]) == 1
    assert datos["periodos"][0]["promedio_periodo"] == 9.0
    assert datos["promedio_general"] == 9.0

    pdf_bytes = service.exportar_record_academico_pdf(datos)
    assert pdf_bytes.startswith(b"%PDF")


def test_reporte_horario_clases_ordena_dias_filtra_y_exporta_pdf_rf027(
    db_fin: Session,
    service: FinanceService,
) -> None:
    ctx = _sembrar_escenario_completo(db_fin)

    with pytest.raises(SGEException) as exc_404:
        service.generar_horario_clases_datos(db_fin, id_periodo=99999)
    assert exc_404.value.status_code == 404

    datos = service.generar_horario_clases_datos(
        db_fin,
        id_periodo=ctx["p1"].id_periodo,
        id_grupo=ctx["grupo1"].id_grupo,
        id_docente=ctx["docente"].id_docente,
        id_espacio=ctx["espacio"].id_espacio,
    )
    assert datos["total_bloques"] == 3
    # Verificar orden estricto: Lunes 07:30 -> Lunes 09:00 -> Miércoles 10:00
    orden = [(h["dia"], h["hora_inicio"]) for h in datos["horarios"]]
    assert orden == [
        ("Lunes", "07:30"),
        ("Lunes", "09:00"),
        ("Miércoles", "10:00"),
    ]

    pdf_bytes = service.exportar_horario_clases_pdf(datos)
    assert pdf_bytes.startswith(b"%PDF")


def test_reporte_resumen_comprobantes_excluye_anulados_del_total_recaudado_rf028(
    db_fin: Session,
    service: FinanceService,
) -> None:
    ctx = _sembrar_escenario_completo(db_fin)

    p_emitido = service.registrar_pago(
        db_fin,
        {
            "fecha": date(2026, 9, 25),
            "pagador": "Cliente Emitido",
            "identificacion_pagador": "1710034065",
            "forma_pago": "EFECTIVO",
            "detalles": [{"concepto": "Pensión septiembre", "subtotal": Decimal("100.00"), "impuesto": Decimal("15.00")}],
        },
        ctx["usuario"],
    )
    p_anular = service.registrar_pago(
        db_fin,
        {
            "fecha": date(2026, 9, 26),
            "pagador": "Cliente Anulado",
            "identificacion_pagador": "0926687856",
            "forma_pago": "EFECTIVO",
            "detalles": [{"concepto": "Cobro duplicado", "subtotal": Decimal("200.00"), "impuesto": Decimal("30.00")}],
        },
        ctx["usuario"],
    )
    service.anular_comprobante(
        db_fin,
        p_anular["comprobante"]["id_comprobante"],
        "Cobro duplicado",
        ctx["usuario"],
    )

    with pytest.raises(SGEException) as exc_rango:
        service.generar_resumen_comprobantes_datos(db_fin, date(2026, 10, 1), date(2026, 9, 1))
    assert exc_rango.value.status_code == 400

    resumen = service.generar_resumen_comprobantes_datos(db_fin, date(2026, 9, 1), date(2026, 9, 30))
    assert resumen["cantidad_total"] == 2
    assert resumen["cantidad_emitidos"] == 1
    assert resumen["cantidad_anulados"] == 1
    assert resumen["total_subtotal"] == 100.00
    assert resumen["total_impuestos"] == 15.00
    assert resumen["total_recaudado"] == 115.00
    assert resumen["total_anulado"] == 230.00
    assert p_emitido["comprobante"]["id_comprobante"] in [c["id_comprobante"] for c in resumen["comprobantes"]]

    pdf_bytes = service.exportar_resumen_comprobantes_pdf(resumen)
    assert pdf_bytes.startswith(b"%PDF")


def test_consultas_listado_not_found_y_fallbacks_parametros_serie(
    db_fin: Session,
    service: FinanceService,
) -> None:
    """Cubre consultas 404, listados de pagos/comprobantes, récord por id_estudiante y fallbacks de serie."""
    ctx = _sembrar_escenario_completo(db_fin)

    # Eliminar SERIE_COMPROBANTE_DEFAULT -> fallback a SERIE_COMPROBANTE y luego "001-001"
    db_fin.query(ParametroGeneral).filter(ParametroGeneral.clave == "SERIE_COMPROBANTE_DEFAULT").delete()
    db_fin.commit()
    assert _obtener_serie_comprobante_default(db_fin) == "001-001"

    db_fin.add(ParametroGeneral(clave="SERIE_COMPROBANTE", valor="002-005"))
    db_fin.commit()
    assert _obtener_serie_comprobante_default(db_fin) == "002-005"

    # Consultas 404 controladas
    for fn, arg in [
        (service.obtener_matricula, 9999),
        (service.obtener_pago, 9999),
        (service.obtener_comprobante, 9999),
        (service.obtener_caja, 9999),
        (service.obtener_asiento_contable, 9999),
    ]:
        with pytest.raises(SGEException) as exc:
            fn(db_fin, arg)
        assert exc.value.status_code == 404

    pago = service.registrar_pago(
        db_fin,
        {
            "fecha": date(2026, 9, 28),
            "pagador": "Ana Pérez",
            "identificacion_pagador": "1710034065",
            "forma_pago": "EFECTIVO",
            "detalles": [{"concepto": "Certificado notas", "subtotal": Decimal("15.00"), "impuesto": Decimal("0.00")}],
        },
        ctx["usuario"],
    )
    assert len(service.listar_pagos(db_fin, estado="CONFIRMADO")) == 1
    assert len(service.listar_comprobantes(db_fin, estado="EMITIDO")) == 1
    assert pago["comprobante"]["serie"] == "002-005"

    # Récord académico consultado por id_estudiante (sin matrículas -> promedio None)
    record = service.generar_record_academico_datos(db_fin, id_estudiante=ctx["est2"].id_estudiante)
    assert record["estudiante"]["identificacion"] == ctx["est2"].identificacion
    assert record["periodos"] == []
    assert record["promedio_general"] is None


@pytest.mark.parametrize(
    "payload_invalido,codigo_esperado",
    [
        ({"pagador": "", "identificacion_pagador": "1710034065", "forma_pago": "EFECTIVO", "detalles": [{"concepto": "X", "subtotal": 10}]}, 400),
        ({"pagador": "A", "identificacion_pagador": "", "forma_pago": "EFECTIVO", "detalles": [{"concepto": "X", "subtotal": 10}]}, 400),
        ({"pagador": "A", "identificacion_pagador": "1710034065", "forma_pago": "", "detalles": [{"concepto": "X", "subtotal": 10}]}, 400),
        ({"pagador": "A", "identificacion_pagador": "1710034065", "forma_pago": "EFECTIVO", "estado": "ANULADO", "detalles": [{"concepto": "X", "subtotal": 10}]}, 400),
        ({"pagador": "A", "identificacion_pagador": "1710034065", "forma_pago": "EFECTIVO", "detalles": []}, 400),
        ({"pagador": "A", "identificacion_pagador": "1710034065", "forma_pago": "EFECTIVO", "detalles": [{"concepto": "X", "subtotal": 0}]}, 400),
        ({"pagador": "A", "identificacion_pagador": "1710034065", "forma_pago": "EFECTIVO", "detalles": [{"concepto": "X", "subtotal": 10, "impuesto": -1}]}, 400),
        ({"pagador": "A", "identificacion_pagador": "1710034065", "forma_pago": "EFECTIVO", "id_matricula": 99999, "detalles": [{"concepto": "X", "subtotal": 10}]}, 404),
    ],
)
def test_registrar_pago_validaciones_negocio_rechaza_entradas_invalidas(
    db_fin: Session,
    service: FinanceService,
    payload_invalido: dict,
    codigo_esperado: int,
) -> None:
    ctx = _sembrar_escenario_completo(db_fin)
    with pytest.raises(SGEException) as exc:
        service.registrar_pago(db_fin, payload_invalido, ctx["usuario"])
    assert exc.value.status_code == codigo_esperado


def test_caja_validaciones_detalles_asiento_y_reversion_sin_fondos_hace_rollback(
    db_fin: Session,
    service: FinanceService,
) -> None:
    """Valida reglas estrictas de detalles_asiento y rollback si reversión excede saldo en caja."""
    ctx = _sembrar_escenario_completo(db_fin)
    c_caja = ctx["cuentas"]["caja"].id_cuenta
    c_ing = ctx["cuentas"]["ing"].id_cuenta

    # Auto-creación de caja cuando no existe ninguna
    db_fin.query(Caja).delete()
    db_fin.commit()

    mov_auto = service.registrar_movimiento_caja(
        db_fin,
        {
            "concepto": "Ingreso crea caja por defecto",
            "respaldo": "AUTO-1",
            "importe": Decimal("100.00"),
            "tipo": "INGRESO",
        },
        ctx["usuario"],
    )
    assert mov_auto["saldo_caja_actual"] == 100.0

    # Gastar 80 -> quedan 20 en caja
    service.registrar_movimiento_caja(
        db_fin,
        {
            "concepto": "Compra urgente",
            "respaldo": "EGR-1",
            "importe": Decimal("80.00"),
            "tipo": "EGRESO",
            "id_caja": mov_auto["id_caja"],
        },
        ctx["usuario"],
    )
    assert service.obtener_caja(db_fin, mov_auto["id_caja"])["saldo"] == 20.0

    # Intentar revertir ingreso de 100 cuando solo quedan 20 -> 409 y rollback (estado sigue CONFIRMADO)
    with pytest.raises(SGEException) as exc_rev:
        service.revertir_movimiento_caja(db_fin, mov_auto["id_movimiento"], "Intento sin fondos", ctx["usuario"])
    assert exc_rev.value.status_code == 409
    assert db_fin.get(MovimientoCaja, mov_auto["id_movimiento"]).estado == "CONFIRMADO"
    assert service.obtener_caja(db_fin, mov_auto["id_caja"])["saldo"] == 20.0

    # Validaciones de detalles_asiento y campos de movimiento
    casos_invalidos = [
        {"concepto": "X", "respaldo": "R", "importe": 10, "tipo": "OTRO"},
        {"concepto": "X", "respaldo": "R", "importe": 0, "tipo": "INGRESO"},
        {"concepto": "", "respaldo": "R", "importe": 10, "tipo": "INGRESO"},
        {"concepto": "X", "respaldo": "", "importe": 10, "tipo": "INGRESO"},
        {
            "concepto": "1 linea",
            "respaldo": "R",
            "importe": 10,
            "tipo": "INGRESO",
            "detalles_asiento": [{"id_cuenta": c_caja, "debe": 10, "haber": 0}],
        },
        {
            "concepto": "Negativo",
            "respaldo": "R",
            "importe": 10,
            "tipo": "INGRESO",
            "detalles_asiento": [
                {"id_cuenta": c_caja, "debe": -10, "haber": 0},
                {"id_cuenta": c_ing, "debe": 0, "haber": 10},
            ],
        },
        {
            "concepto": "Ambos cero",
            "respaldo": "R",
            "importe": 10,
            "tipo": "INGRESO",
            "detalles_asiento": [
                {"id_cuenta": c_caja, "debe": 0, "haber": 0},
                {"id_cuenta": c_ing, "debe": 0, "haber": 10},
            ],
        },
    ]
    for caso in casos_invalidos:
        with pytest.raises(SGEException) as exc_val:
            service.registrar_movimiento_caja(db_fin, caso, ctx["usuario"])
        assert exc_val.value.status_code == 400

