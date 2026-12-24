"""Pruebas unitarias para app/repository/finance_repository.py (T02.04).

Valida consultas de dominio de los 11 repositorios financieros y de matrícula
usando SQLite en memoria con claves foráneas activas, unittest.TestCase y pytest.
Responsable: Segura Olaya Santiago Roberto (Integrante 3).
"""

import unittest
from datetime import date, time
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

# Importar todos los modelos ORM para registrar las 30 tablas en Base.metadata
import app.model.academic_models as academic_models
import app.model.config_models as config_models
import app.model.finance_models as finance_models
from app.config.database import Base
from app.model.academic_models import (
    Asignatura,
    Grupo,
    GrupoAsignatura,
    NivelEducativo,
    PeriodoLectivo,
    PlanEstudio,
)
from app.model.config_models import CuentaContable, Estudiante, Perfil, Usuario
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


def _crear_sesion_memoria() -> Session:
    """Crea una sesión SQLite en memoria aislada con PRAGMA foreign_keys=ON."""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    return session_factory()


def _sembrar_contexto_base(db: Session) -> dict:
    """Inserta entidades mínimas (perfil, usuario, estudiantes, periodos, grupo, cuentas)."""
    perfil = Perfil(nombre="Personal administrativo", descripcion="Gestión financiera")
    db.add(perfil)
    db.flush()

    usuario = Usuario(
        nombres="Santiago",
        apellidos="Segura",
        correo="ssegurao2004@gmail.com",
        nombre_usuario="ssegura",
        hash_contrasena="hash_demo_no_real",
        estado="ACTIVO",
        id_perfil=perfil.id_perfil,
    )
    db.add(usuario)

    est1 = Estudiante(
        identificacion="1710034065",
        nombres="Ana",
        apellidos="Pérez",
        fecha_nacimiento=date(2012, 5, 10),
        direccion="Av. Principal 100",
        contacto="0991112222",
        representante_legal="Luis Pérez",
    )
    est2 = Estudiante(
        identificacion="0926687856",
        nombres="Mateo",
        apellidos="Gómez",
        fecha_nacimiento=date(2012, 8, 22),
        direccion="Calle Secundaria 200",
        contacto="0993334444",
        representante_legal="María Gómez",
    )
    db.add_all([est1, est2])

    nivel = NivelEducativo(nombre="Octavo EGB")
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
    db.add_all([nivel, p1, p2])
    db.flush()

    plan = PlanEstudio(nombre="Plan 2026", descripcion="Vigente", vigente=True, id_nivel=nivel.id_nivel)
    db.add(plan)
    db.flush()

    asig = Asignatura(codigo="MAT-01", nombre="Matemática", descripcion="Álgebra", id_plan=plan.id_plan)
    db.add(asig)

    grupo1 = Grupo(
        nombre="8vo-A",
        modalidad="PRESENCIAL",
        cupo=2,
        estado="ACTIVO",
        id_periodo=p1.id_periodo,
        id_nivel=nivel.id_nivel,
    )
    grupo2 = Grupo(
        nombre="8vo-A-2027",
        modalidad="PRESENCIAL",
        cupo=2,
        estado="ACTIVO",
        id_periodo=p2.id_periodo,
        id_nivel=nivel.id_nivel,
    )
    db.add_all([grupo1, grupo2])
    db.flush()

    ga1 = GrupoAsignatura(id_grupo=grupo1.id_grupo, id_asignatura=asig.id_asignatura)
    db.add(ga1)

    c_caja = CuentaContable(codigo="1.1.01", nombre="Caja General", clasificacion="ACTIVO")
    c_ing = CuentaContable(codigo="4.1.01", nombre="Ingresos Matrículas", clasificacion="INGRESO")
    c_egr = CuentaContable(codigo="5.1.01", nombre="Gastos Generales", clasificacion="EGRESO")
    db.add_all([c_caja, c_ing, c_egr])

    caja = Caja(saldo=Decimal("0.00"))
    db.add(caja)
    db.commit()

    return {
        "usuario": usuario,
        "est1": est1,
        "est2": est2,
        "nivel": nivel,
        "p1": p1,
        "p2": p2,
        "grupo1": grupo1,
        "grupo2": grupo2,
        "ga1": ga1,
        "c_caja": c_caja,
        "c_ing": c_ing,
        "c_egr": c_egr,
        "caja": caja,
    }


@pytest.fixture
def db_repo():
    """Fixture de sesión SQLite en memoria para pruebas pytest de repositorios."""
    session = _crear_sesion_memoria()
    try:
        yield session
    finally:
        session.close()


# ============================================================================
# Suite unittest.TestCase: Rubros, Matrículas y Comprobantes correlativos
# ============================================================================


class TestFinanceRepositoryCore(unittest.TestCase):
    """Pruebas unitarias con unittest.TestCase sobre repositorios de matrícula y comprobantes."""

    def setUp(self) -> None:
        self.db = _crear_sesion_memoria()
        self.ctx = _sembrar_contexto_base(self.db)
        self.rubro_repo = RubroRepository()
        self.matricula_repo = MatriculaRepository()
        self.mat_asig_repo = MatriculaAsignaturaRepository()
        self.mat_rubro_repo = MatriculaRubroRepository()
        self.pago_repo = PagoRepository()
        self.det_pago_repo = DetallePagoRepository()
        self.comp_repo = ComprobanteRepository()

    def tearDown(self) -> None:
        self.db.close()

    def test_rubro_find_by_codigo_and_periodo_insensible_mayusculas_retorna_rubro(self) -> None:
        rubro = Rubro(
            codigo="MAT-001",
            descripcion="Matrícula ordinaria",
            importe=Decimal("120.00"),
            condicion_tributaria="EXENTO",
            id_periodo=self.ctx["p1"].id_periodo,
        )
        self.rubro_repo.save(self.db, rubro)

        encontrado = self.rubro_repo.find_by_codigo_and_periodo(
            self.db, "  mat-001  ", self.ctx["p1"].id_periodo
        )
        en_otro_periodo = self.rubro_repo.find_by_codigo_and_periodo(
            self.db, "MAT-001", self.ctx["p2"].id_periodo
        )

        self.assertEqual(encontrado.id_rubro, rubro.id_rubro)
        self.assertEqual(encontrado.importe, Decimal("120.00"))
        self.assertIsNone(en_otro_periodo)

    def test_rubro_find_by_periodo_y_referencia_en_matricula_verifica_integridad(self) -> None:
        r1 = self.rubro_repo.save(
            self.db,
            Rubro(
                codigo="PEN-01",
                descripcion="Pensión 1",
                importe=Decimal("80.00"),
                condicion_tributaria="EXENTO",
                id_periodo=self.ctx["p1"].id_periodo,
            ),
        )
        r2 = self.rubro_repo.save(
            self.db,
            Rubro(
                codigo="MAT-02",
                descripcion="Matrícula 2027",
                importe=Decimal("130.00"),
                condicion_tributaria="IVA_15",
                id_periodo=self.ctx["p2"].id_periodo,
            ),
        )

        self.assertEqual(len(self.rubro_repo.find_by_periodo(self.db)), 2)
        lista_p1 = self.rubro_repo.find_by_periodo(self.db, self.ctx["p1"].id_periodo)
        self.assertEqual([r.codigo for r in lista_p1], ["PEN-01"])
        self.assertFalse(self.rubro_repo.is_referenced_in_matricula(self.db, r1.id_rubro))

        mat = self.matricula_repo.save(
            self.db,
            Matricula(
                fecha=date(2026, 9, 2),
                estado="REGISTRADA",
                id_estudiante=self.ctx["est1"].id_estudiante,
                id_periodo=self.ctx["p1"].id_periodo,
                id_nivel=self.ctx["nivel"].id_nivel,
                id_grupo=self.ctx["grupo1"].id_grupo,
            ),
        )
        self.mat_rubro_repo.save(
            self.db,
            MatriculaRubro(importe=Decimal("80.00"), id_matricula=mat.id_matricula, id_rubro=r1.id_rubro),
        )

        self.assertTrue(self.rubro_repo.is_referenced_in_matricula(self.db, r1.id_rubro))
        self.assertFalse(self.rubro_repo.is_referenced_in_matricula(self.db, r2.id_rubro))

    def test_matricula_doble_activa_y_cupo_excluye_estados_terminales(self) -> None:
        # Matrícula cancelada NO cuenta como activa ni ocupa cupo
        m_cancelada = self.matricula_repo.save(
            self.db,
            Matricula(
                fecha=date(2026, 9, 1),
                estado="CANCELADA",
                id_estudiante=self.ctx["est1"].id_estudiante,
                id_periodo=self.ctx["p1"].id_periodo,
                id_nivel=self.ctx["nivel"].id_nivel,
                id_grupo=self.ctx["grupo1"].id_grupo,
            ),
        )
        self.assertIsNone(
            self.matricula_repo.find_active_by_estudiante_and_periodo(
                self.db, self.ctx["est1"].id_estudiante, self.ctx["p1"].id_periodo
            )
        )
        self.assertEqual(
            self.matricula_repo.count_occupying_cupo_by_grupo(self.db, self.ctx["grupo1"].id_grupo),
            0,
        )

        # Matrícula ACTIVA sí bloquea doble matrícula y ocupa 1 cupo
        m_activa = self.matricula_repo.save(
            self.db,
            Matricula(
                fecha=date(2026, 9, 2),
                estado="ACTIVA",
                id_estudiante=self.ctx["est1"].id_estudiante,
                id_periodo=self.ctx["p1"].id_periodo,
                id_nivel=self.ctx["nivel"].id_nivel,
                id_grupo=self.ctx["grupo1"].id_grupo,
            ),
        )
        dup = self.matricula_repo.find_active_by_estudiante_and_periodo(
            self.db, self.ctx["est1"].id_estudiante, self.ctx["p1"].id_periodo
        )
        self.assertEqual(dup.id_matricula, m_activa.id_matricula)
        # Al excluir su propio ID no reporta conflicto
        self.assertIsNone(
            self.matricula_repo.find_active_by_estudiante_and_periodo(
                self.db,
                self.ctx["est1"].id_estudiante,
                self.ctx["p1"].id_periodo,
                exclude_matricula_id=m_activa.id_matricula,
            )
        )
        self.assertEqual(
            self.matricula_repo.count_occupying_cupo_by_grupo(self.db, self.ctx["grupo1"].id_grupo),
            1,
        )
        self.assertEqual(
            self.matricula_repo.count_occupying_cupo_by_grupo(
                self.db,
                self.ctx["grupo1"].id_grupo,
                exclude_matricula_id=m_activa.id_matricula,
            ),
            0,
        )

        # Filtros y búsqueda por estudiante
        por_est = self.matricula_repo.find_by_estudiante(self.db, self.ctx["est1"].id_estudiante)
        self.assertEqual([m.id_matricula for m in por_est], [m_cancelada.id_matricula, m_activa.id_matricula])

        filtradas = self.matricula_repo.find_by_filters(
            self.db,
            id_estudiante=self.ctx["est1"].id_estudiante,
            id_periodo=self.ctx["p1"].id_periodo,
            id_grupo=self.ctx["grupo1"].id_grupo,
            estado="activa",
        )
        self.assertEqual(len(filtradas), 1)
        self.assertEqual(filtradas[0].id_matricula, m_activa.id_matricula)

        # MatriculaAsignatura y MatriculaRubro por matrícula
        self.mat_asig_repo.save(
            self.db,
            MatriculaAsignatura(
                id_matricula=m_activa.id_matricula,
                id_grupo_asignatura=self.ctx["ga1"].id_grupo_asignatura,
            ),
        )
        asigs = self.mat_asig_repo.find_by_matricula(self.db, m_activa.id_matricula)
        self.assertEqual(len(asigs), 1)
        self.assertEqual(asigs[0].id_grupo_asignatura, self.ctx["ga1"].id_grupo_asignatura)

    def test_comprobante_get_next_numero_correlativo_por_serie_e_ignora_no_numericos(self) -> None:
        self.assertEqual(self.comp_repo.get_next_numero(self.db, "001-001"), "000000001")

        p1 = self.pago_repo.save(
            self.db,
            Pago(
                fecha=date(2026, 9, 10),
                pagador="Cliente Uno",
                identificacion_pagador="1710034065",
                forma_pago="EFECTIVO",
                importe=Decimal("100.00"),
                estado="CONFIRMADO",
            ),
        )
        p2 = self.pago_repo.save(
            self.db,
            Pago(
                fecha=date(2026, 9, 11),
                pagador="Cliente Dos",
                identificacion_pagador="0926687856",
                forma_pago="TRANSFERENCIA",
                importe=Decimal("200.00"),
                estado="CONFIRMADO",
            ),
        )
        self.det_pago_repo.save(
            self.db,
            DetallePago(
                concepto="Matrícula",
                subtotal=Decimal("100.00"),
                impuesto=Decimal("0.00"),
                id_pago=p1.id_pago,
            ),
        )

        c1 = self.comp_repo.save(
            self.db,
            Comprobante(
                serie="001-001",
                numero="000000001",
                fecha=date(2026, 9, 10),
                tipo="FACTURA",
                estado="EMITIDO",
                subtotal=Decimal("100.00"),
                impuestos=Decimal("0.00"),
                total=Decimal("100.00"),
                id_pago=p1.id_pago,
            ),
        )
        # Número no numérico en misma serie debe ser ignorado sin error
        self.comp_repo.save(
            self.db,
            Comprobante(
                serie="001-001",
                numero="MANUAL-A",
                fecha=date(2026, 9, 11),
                tipo="RECIBO",
                estado="ANULADO",
                subtotal=Decimal("200.00"),
                impuestos=Decimal("0.00"),
                total=Decimal("200.00"),
                id_pago=p2.id_pago,
            ),
        )

        self.assertEqual(self.comp_repo.get_next_numero(self.db, "001-001"), "000000002")
        self.assertEqual(self.comp_repo.get_next_numero(self.db, "002-001"), "000000001")

        por_pago = self.comp_repo.find_by_pago(self.db, p1.id_pago)
        self.assertEqual(por_pago.id_comprobante, c1.id_comprobante)

        por_serie = self.comp_repo.find_by_serie_and_numero(self.db, "001-001", "000000001")
        self.assertEqual(por_serie.total, Decimal("100.00"))

        detalles = self.det_pago_repo.find_by_pago(self.db, p1.id_pago)
        self.assertEqual(len(detalles), 1)
        self.assertEqual(detalles[0].concepto, "Matrícula")


# ============================================================================
# Pruebas pytest: Rangos de fechas para Pagos, Comprobantes, Caja y Asientos
# ============================================================================


@pytest.mark.parametrize(
    "fecha_ini,fecha_fin,estado,esperados",
    [
        (date(2026, 9, 1), date(2026, 9, 30), None, 2),
        (date(2026, 9, 1), date(2026, 9, 15), None, 1),
        (date(2026, 9, 1), date(2026, 9, 30), "EMITIDO", 1),
        (date(2026, 9, 1), date(2026, 9, 30), "ANULADO", 1),
        (date(2026, 10, 1), date(2026, 10, 31), None, 0),
    ],
)
def test_comprobante_find_by_date_range_filtros_retorna_cantidad_esperada(
    db_repo: Session,
    fecha_ini: date,
    fecha_fin: date,
    estado: str,
    esperados: int,
) -> None:
    _sembrar_contexto_base(db_repo)
    pago_repo = PagoRepository()
    comp_repo = ComprobanteRepository()

    p1 = pago_repo.save(
        db_repo,
        Pago(
            fecha=date(2026, 9, 10),
            pagador="Pagador 1",
            identificacion_pagador="1710034065",
            forma_pago="EFECTIVO",
            importe=Decimal("50.00"),
            estado="CONFIRMADO",
        ),
    )
    p2 = pago_repo.save(
        db_repo,
        Pago(
            fecha=date(2026, 9, 25),
            pagador="Pagador 2",
            identificacion_pagador="0926687856",
            forma_pago="EFECTIVO",
            importe=Decimal("75.00"),
            estado="ANULADO",
        ),
    )
    comp_repo.save(
        db_repo,
        Comprobante(
            serie="001-001",
            numero="000000001",
            fecha=date(2026, 9, 10),
            tipo="FACTURA",
            estado="EMITIDO",
            subtotal=Decimal("50.00"),
            impuestos=Decimal("0.00"),
            total=Decimal("50.00"),
            id_pago=p1.id_pago,
        ),
    )
    comp_repo.save(
        db_repo,
        Comprobante(
            serie="001-001",
            numero="000000002",
            fecha=date(2026, 9, 25),
            tipo="FACTURA",
            estado="ANULADO",
            subtotal=Decimal("75.00"),
            impuestos=Decimal("0.00"),
            total=Decimal("75.00"),
            id_pago=p2.id_pago,
        ),
    )

    resultado = comp_repo.find_by_date_range(
        db_repo, fecha_inicio=fecha_ini, fecha_fin=fecha_fin, estado=estado
    )
    assert len(resultado) == esperados


def test_pago_find_by_filters_rango_fechas_y_estado_retorna_coincidencias(db_repo: Session) -> None:
    ctx = _sembrar_contexto_base(db_repo)
    mat_repo = MatriculaRepository()
    pago_repo = PagoRepository()

    mat = mat_repo.save(
        db_repo,
        Matricula(
            fecha=date(2026, 9, 1),
            estado="REGISTRADA",
            id_estudiante=ctx["est1"].id_estudiante,
            id_periodo=ctx["p1"].id_periodo,
            id_nivel=ctx["nivel"].id_nivel,
            id_grupo=ctx["grupo1"].id_grupo,
        ),
    )
    p1 = pago_repo.save(
        db_repo,
        Pago(
            fecha=date(2026, 9, 5),
            pagador="Luis Pérez",
            identificacion_pagador="1710034065",
            forma_pago="EFECTIVO",
            importe=Decimal("120.00"),
            estado="CONFIRMADO",
            id_matricula=mat.id_matricula,
        ),
    )
    pago_repo.save(
        db_repo,
        Pago(
            fecha=date(2026, 10, 5),
            pagador="Externo",
            identificacion_pagador="0926687856",
            forma_pago="TRANSFERENCIA",
            importe=Decimal("40.00"),
            estado="PENDIENTE",
            id_matricula=None,
        ),
    )

    encontrados = pago_repo.find_by_filters(
        db_repo,
        id_matricula=mat.id_matricula,
        estado="confirmado",
        fecha_inicio=date(2026, 9, 1),
        fecha_fin=date(2026, 9, 30),
    )
    assert len(encontrados) == 1
    assert encontrados[0].id_pago == p1.id_pago


def test_caja_movimientos_y_asientos_repositorios_consultas_completas(db_repo: Session) -> None:
    ctx = _sembrar_contexto_base(db_repo)
    caja_repo = CajaRepository()
    mov_repo = MovimientoCajaRepository()
    asiento_repo = AsientoContableRepository()
    det_asiento_repo = DetalleAsientoRepository()
    pago_repo = PagoRepository()

    caja_default = caja_repo.find_default(db_repo)
    assert caja_default.id_caja == ctx["caja"].id_caja

    pago = pago_repo.save(
        db_repo,
        Pago(
            fecha=date(2026, 9, 15),
            pagador="Pagador Caja",
            identificacion_pagador="1710034065",
            forma_pago="EFECTIVO",
            importe=Decimal("150.00"),
            estado="CONFIRMADO",
        ),
    )

    m1 = mov_repo.save(
        db_repo,
        MovimientoCaja(
            fecha=date(2026, 9, 15),
            hora=time(9, 30, 0),
            concepto="Ingreso matrícula",
            respaldo="001-001-000000001",
            importe=Decimal("150.00"),
            tipo="INGRESO",
            estado="REVERTIDO",
            id_caja=caja_default.id_caja,
            id_pago=pago.id_pago,
            id_responsable=ctx["usuario"].id_usuario,
        ),
    )
    m2 = mov_repo.save(
        db_repo,
        MovimientoCaja(
            fecha=date(2026, 9, 16),
            hora=time(10, 0, 0),
            concepto="Reversión ingreso",
            respaldo="REV-1",
            importe=Decimal("150.00"),
            tipo="EGRESO",
            estado="CONFIRMADO",
            id_caja=caja_default.id_caja,
            id_pago=None,
            id_responsable=ctx["usuario"].id_usuario,
            id_movimiento_origen=m1.id_movimiento,
        ),
    )

    assert mov_repo.find_by_pago(db_repo, pago.id_pago).id_movimiento == m1.id_movimiento
    assert mov_repo.find_reversion_by_origen(db_repo, m1.id_movimiento).id_movimiento == m2.id_movimiento

    filtrados = mov_repo.find_by_filters(
        db_repo,
        id_caja=caja_default.id_caja,
        fecha_inicio=date(2026, 9, 16),
        fecha_fin=date(2026, 9, 20),
        tipo="egreso",
        estado="confirmado",
    )
    assert [m.id_movimiento for m in filtrados] == [m2.id_movimiento]

    a1 = asiento_repo.save(
        db_repo,
        AsientoContable(
            fecha=date(2026, 9, 15),
            descripcion="Ingreso por matrícula",
            total_debe=Decimal("150.00"),
            total_haber=Decimal("150.00"),
            id_movimiento=m1.id_movimiento,
        ),
    )
    det_asiento_repo.save(
        db_repo,
        DetalleAsiento(
            debe=Decimal("150.00"),
            haber=Decimal("0.00"),
            id_asiento=a1.id_asiento,
            id_cuenta=ctx["c_caja"].id_cuenta,
        ),
    )
    det_asiento_repo.save(
        db_repo,
        DetalleAsiento(
            debe=Decimal("0.00"),
            haber=Decimal("150.00"),
            id_asiento=a1.id_asiento,
            id_cuenta=ctx["c_ing"].id_cuenta,
        ),
    )

    assert asiento_repo.find_by_movimiento(db_repo, m1.id_movimiento).id_asiento == a1.id_asiento
    en_rango = asiento_repo.find_by_date_range(
        db_repo, fecha_inicio=date(2026, 9, 1), fecha_fin=date(2026, 9, 30)
    )
    assert [a.id_asiento for a in en_rango] == [a1.id_asiento]

    detalles = det_asiento_repo.find_by_asiento(db_repo, a1.id_asiento)
    assert len(detalles) == 2
    assert sum(d.debe for d in detalles) == Decimal("150.00")
    assert sum(d.haber for d in detalles) == Decimal("150.00")
