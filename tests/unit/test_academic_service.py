"""Pruebas unitarias para el servicio académico (T02.04 — Integrante 2).

Cubre `app/service/academic_service.py` utilizando:
- `unittest.TestCase` + `unittest.mock` (`MagicMock`, `patch`)
- `pytest` + `@pytest.mark.parametrize`
- SQLite en memoria aislado para flujos transaccionales y consultas complejas

Requerimientos cubiertos:
- RF-010, RF-011, RF-012: Niveles, periodos, planes de estudio y asignaturas.
- RF-013, RF-014, RF-015, RF-016 (DA-02): Oferta de grupos, docentes, espacios y horarios.
- RF-017: Calificaciones con validación de escala, ponderaciones y control de docente (403).
- RF-021: Consulta académica externa para emisión de certificados.
"""

from datetime import date, time
from decimal import Decimal
import json
import unittest
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.config.database import Base
from app.model import academic_models, config_models, finance_models  # noqa: F401
from app.model.academic_models import (
    Asignatura,
    Grupo,
    GrupoAsignatura,
    NivelEducativo,
    PeriodoLectivo,
    PlanEstudio,
)
from app.model.config_models import Docente, Estudiante, ParametroGeneral
from app.model.finance_models import Matricula, MatriculaAsignatura
from app.response.response_rest import SGEException
from app.service import academic_service


def _crear_db_memoria() -> Session:
    """Crea una sesión SQLAlchemy aislada sobre SQLite en memoria con FKs activas."""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    SessionTesting = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return SessionTesting()


def _crear_usuario_mock(id_usuario: int, rol: str) -> MagicMock:
    """Construye un Usuario simulado con su perfil para pruebas de autorización RF-017."""
    usuario = MagicMock()
    usuario.id_usuario = id_usuario
    usuario.perfil = MagicMock()
    usuario.perfil.nombre = rol
    return usuario


# ===========================================================================
# 1. RF-010, RF-011, RF-012: Niveles, Periodos, Planes y Asignaturas (unittest + mock)
# ===========================================================================


class TestPlanesYAsignaturasUnit(unittest.TestCase):
    """Pruebas unitarias aisladas con unittest.mock para RF-010, RF-011 y RF-012."""

    def setUp(self) -> None:
        self.mock_db = MagicMock(spec=Session)

    # --- Niveles educativos ---

    @patch("app.service.academic_service.nivel_repository")
    def test_crear_nivel_valido_retorna_nivel_creado(self, mock_repo) -> None:
        mock_repo.find_by_nombre.return_value = None

        def _asignar_id(_db, entity):
            entity.id_nivel = 10
            return entity

        mock_repo.save.side_effect = _asignar_id

        res = academic_service.crear_nivel(self.mock_db, "  Bachillerato General  ")
        self.assertEqual(res, {"id_nivel": 10, "nombre": "Bachillerato General"})
        mock_repo.save.assert_called_once()

    @patch("app.service.academic_service.nivel_repository")
    def test_crear_nivel_duplicado_lanza_409(self, mock_repo) -> None:
        mock_repo.find_by_nombre.return_value = NivelEducativo(id_nivel=1, nombre="Básica")
        with self.assertRaises(SGEException) as ctx:
            academic_service.crear_nivel(self.mock_db, "Básica")
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(ctx.exception.campo, "nombre")
        mock_repo.save.assert_not_called()

    def test_crear_nivel_nombre_vacio_lanza_400(self) -> None:
        with self.assertRaises(SGEException) as ctx:
            academic_service.crear_nivel(self.mock_db, "   ")
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertEqual(ctx.exception.campo, "nombre")

    @patch("app.service.academic_service.nivel_repository")
    def test_actualizar_y_eliminar_nivel_casos_exito_y_error(self, mock_repo) -> None:
        nivel = NivelEducativo(id_nivel=2, nombre="Inicial")
        nivel.planes = []
        nivel.grupos = []
        mock_repo.find_by_id.return_value = nivel
        mock_repo.find_by_nombre.return_value = None

        res_upd = academic_service.actualizar_nivel(self.mock_db, 2, "Inicial II")
        self.assertEqual(res_upd["nombre"], "Inicial II")

        # Eliminar con planes asociados -> 409
        nivel.planes = [MagicMock()]
        with self.assertRaises(SGEException) as ctx:
            academic_service.eliminar_nivel(self.mock_db, 2)
        self.assertEqual(ctx.exception.status_code, 409)

        # Eliminar con IntegrityError -> rollback y 409
        nivel.planes = []
        mock_repo.delete.side_effect = IntegrityError("stmt", {}, Exception("fk"))
        with self.assertRaises(SGEException) as ctx_int:
            academic_service.eliminar_nivel(self.mock_db, 2)
        self.assertEqual(ctx_int.exception.status_code, 409)
        self.mock_db.rollback.assert_called_once()

        # Inexistente -> 404
        mock_repo.find_by_id.return_value = None
        with self.assertRaises(SGEException) as ctx_404:
            academic_service.obtener_nivel(self.mock_db, 999)
        self.assertEqual(ctx_404.exception.status_code, 404)

    # --- Periodos lectivos ---

    @patch("app.service.academic_service.periodo_repository")
    def test_crear_periodo_fecha_fin_menor_o_igual_inicio_lanza_400(self, mock_repo) -> None:
        for fecha_fin in (date(2026, 9, 1), date(2026, 8, 31)):
            with self.subTest(fecha_fin=fecha_fin):
                with self.assertRaises(SGEException) as ctx:
                    academic_service.crear_periodo(
                        self.mock_db, "2026-2027", date(2026, 9, 1), fecha_fin
                    )
                self.assertEqual(ctx.exception.status_code, 400)
                self.assertEqual(ctx.exception.campo, "fecha_fin")
        mock_repo.save.assert_not_called()

    @patch("app.service.academic_service.periodo_repository")
    def test_crear_y_actualizar_periodo_duplicado_y_valido(self, mock_repo) -> None:
        mock_repo.find_by_nombre.return_value = None

        def _asignar_id(_db, entity):
            entity.id_periodo = 5
            return entity

        mock_repo.save.side_effect = _asignar_id
        creado = academic_service.crear_periodo(
            self.mock_db, "2026-2027", date(2026, 9, 1), date(2027, 6, 30)
        )
        self.assertEqual(creado["id_periodo"], 5)
        self.assertEqual(creado["fecha_inicio"], "2026-09-01")

        # Duplicado -> 409
        mock_repo.find_by_nombre.return_value = PeriodoLectivo(
            id_periodo=5,
            nombre="2026-2027",
            fecha_inicio=date(2026, 9, 1),
            fecha_fin=date(2027, 6, 30),
        )
        with self.assertRaises(SGEException) as ctx_dup:
            academic_service.crear_periodo(
                self.mock_db, "2026-2027", date(2026, 9, 1), date(2027, 6, 30)
            )
        self.assertEqual(ctx_dup.exception.status_code, 409)

        # Actualizar con fechas inválidas -> 400
        mock_repo.find_by_id.return_value = PeriodoLectivo(
            id_periodo=5,
            nombre="2026-2027",
            fecha_inicio=date(2026, 9, 1),
            fecha_fin=date(2027, 6, 30),
        )
        with self.assertRaises(SGEException) as ctx_upd:
            academic_service.actualizar_periodo(
                self.mock_db, 5, fecha_fin=date(2026, 9, 1)
            )
        self.assertEqual(ctx_upd.exception.status_code, 400)

    # --- Planes de estudio ---

    @patch("app.service.academic_service.nivel_repository")
    @patch("app.service.academic_service.plan_repository")
    def test_crear_plan_estudio_nivel_inexistente_lanza_404(self, mock_plan_repo, mock_nivel_repo) -> None:
        mock_nivel_repo.find_by_id.return_value = None
        with self.assertRaises(SGEException) as ctx:
            academic_service.crear_plan_estudio(self.mock_db, "Plan X", id_nivel=77)
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(ctx.exception.campo, "id_nivel")
        mock_plan_repo.save.assert_not_called()

    # --- RF-010, RF-011, RF-012: Asignaturas ---

    @patch("app.service.academic_service.asignatura_repository")
    @patch("app.service.academic_service.nivel_repository")
    @patch("app.service.academic_service.plan_repository")
    def test_crear_asignatura_codigo_duplicado_lanza_409(
        self, mock_plan_repo, mock_nivel_repo, mock_asig_repo
    ) -> None:
        mock_plan_repo.find_by_id.return_value = PlanEstudio(
            id_plan=1, nombre="Plan 2026", vigente=True, id_nivel=1
        )
        mock_nivel_repo.find_by_id.return_value = NivelEducativo(id_nivel=1, nombre="Básica")
        mock_asig_repo.find_by_codigo.return_value = Asignatura(
            id_asignatura=3, codigo="MAT-101", nombre="Matemáticas", id_plan=1
        )

        with self.assertRaises(SGEException) as ctx:
            academic_service.crear_asignatura(self.mock_db, "MAT-101", "Matemáticas II", id_plan=1)

        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(ctx.exception.campo, "codigo")
        self.assertIn("MAT-101", ctx.exception.mensaje)
        mock_asig_repo.save.assert_not_called()

    @patch("app.service.academic_service.asignatura_repository")
    @patch("app.service.academic_service.nivel_repository")
    @patch("app.service.academic_service.plan_repository")
    def test_crear_asignatura_valida_guarda_y_serializa(
        self, mock_plan_repo, mock_nivel_repo, mock_asig_repo
    ) -> None:
        nivel = NivelEducativo(id_nivel=1, nombre="Básica")
        plan = PlanEstudio(id_plan=1, nombre="Plan 2026", vigente=True, id_nivel=1)
        plan.nivel = nivel
        mock_plan_repo.find_by_id.return_value = plan
        mock_nivel_repo.find_by_id.return_value = nivel
        mock_asig_repo.find_by_codigo.return_value = None

        def _guardar(_db, entity):
            entity.id_asignatura = 12
            entity.plan = plan
            return entity

        mock_asig_repo.save.side_effect = _guardar

        res = academic_service.crear_asignatura(
            self.mock_db, "  LEN-101  ", "  Lengua y Literatura  ", id_plan=1, descripcion="Obligatoria"
        )

        self.assertEqual(res["id_asignatura"], 12)
        self.assertEqual(res["codigo"], "LEN-101")
        self.assertEqual(res["nombre"], "Lengua y Literatura")
        self.assertEqual(res["nivel_nombre"], "Básica")
        mock_asig_repo.save.assert_called_once()

    @patch("app.service.academic_service.asignatura_repository")
    def test_actualizar_asignatura_modificar_codigo_con_grupo_activo_lanza_409(
        self, mock_asig_repo
    ) -> None:
        asig = Asignatura(id_asignatura=4, codigo="MAT-101", nombre="Matemáticas", id_plan=1)
        mock_asig_repo.find_by_id.return_value = asig
        mock_asig_repo.has_active_grupo.return_value = True

        with self.assertRaises(SGEException) as ctx:
            academic_service.actualizar_asignatura(self.mock_db, 4, codigo="MAT-999")

        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(ctx.exception.campo, "codigo")
        self.assertIn("grupo activo", ctx.exception.mensaje.lower())
        self.assertEqual(asig.codigo, "MAT-101")
        mock_asig_repo.save.assert_not_called()

    @patch("app.service.academic_service.asignatura_repository")
    def test_actualizar_asignatura_modificar_codigo_sin_grupo_activo_es_exitoso(
        self, mock_asig_repo
    ) -> None:
        nivel = NivelEducativo(id_nivel=1, nombre="Básica")
        plan = PlanEstudio(id_plan=1, nombre="Plan 2026", vigente=True, id_nivel=1)
        plan.nivel = nivel
        asig = Asignatura(id_asignatura=4, codigo="MAT-101", nombre="Matemáticas", id_plan=1)
        asig.plan = plan

        mock_asig_repo.find_by_id.return_value = asig
        mock_asig_repo.has_active_grupo.return_value = False
        mock_asig_repo.find_by_codigo.return_value = None

        res = academic_service.actualizar_asignatura(
            self.mock_db, 4, codigo="MAT-102", nombre="Matemáticas Avanzadas"
        )

        self.assertEqual(res["codigo"], "MAT-102")
        self.assertEqual(res["nombre"], "Matemáticas Avanzadas")
        mock_asig_repo.save.assert_called_once_with(self.mock_db, asig)

    @patch("app.service.academic_service.asignatura_repository")
    def test_buscar_asignaturas_pasa_filtros_y_serializa_resultados(self, mock_asig_repo) -> None:
        nivel = NivelEducativo(id_nivel=2, nombre="Bachillerato")
        plan = PlanEstudio(id_plan=3, nombre="Plan BGU", vigente=True, id_nivel=2)
        plan.nivel = nivel
        asig = Asignatura(id_asignatura=7, codigo="FIS-201", nombre="Física I", id_plan=3)
        asig.plan = plan
        mock_asig_repo.search.return_value = [asig]

        res = academic_service.buscar_asignaturas(
            self.mock_db, nombre="Física", codigo="FIS", id_nivel=2
        )

        mock_asig_repo.search.assert_called_once_with(
            self.mock_db, nombre="Física", codigo="FIS", id_nivel=2, id_plan=None
        )
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["codigo"], "FIS-201")
        self.assertEqual(res[0]["id_nivel"], 2)

    @patch("app.service.academic_service.asignatura_repository")
    def test_eliminar_asignatura_vinculada_a_grupo_lanza_409(self, mock_asig_repo) -> None:
        mock_asig_repo.find_by_id.return_value = Asignatura(
            id_asignatura=9, codigo="QUI-101", nombre="Química", id_plan=1
        )
        mock_asig_repo.has_any_grupo.return_value = True

        with self.assertRaises(SGEException) as ctx:
            academic_service.eliminar_asignatura(self.mock_db, 9)
        self.assertEqual(ctx.exception.status_code, 409)
        mock_asig_repo.delete.assert_not_called()


# ===========================================================================
# 2. Fixtures locales y pruebas pytest para RF-013, RF-014, RF-015, RF-016
# ===========================================================================


@pytest.fixture()
def db_academico():
    """Fixture SQLite en memoria con catálogos base (nivel, periodo, planes, asignaturas y docentes)."""
    db = _crear_db_memoria()
    nivel = academic_service.crear_nivel(db, "Bachillerato")
    periodo = academic_service.crear_periodo(
        db, "2026-2027", date(2026, 9, 1), date(2027, 6, 30)
    )
    plan_vigente = academic_service.crear_plan_estudio(
        db, "Plan Curricular 2026", id_nivel=nivel["id_nivel"], vigente=True
    )
    plan_inactivo = academic_service.crear_plan_estudio(
        db, "Plan Obsoleto 2019", id_nivel=nivel["id_nivel"], vigente=False
    )
    asig_mat = academic_service.crear_asignatura(
        db, "MAT-101", "Matemáticas", id_plan=plan_vigente["id_plan"]
    )
    asig_fis = academic_service.crear_asignatura(
        db, "FIS-101", "Física", id_plan=plan_vigente["id_plan"]
    )
    asig_obsoleta = academic_service.crear_asignatura(
        db, "OLD-001", "Materia Obsoleta", id_plan=plan_inactivo["id_plan"]
    )

    doc_activo_1 = Docente(
        identificacion="1710034065",
        nombres="Elena",
        apellidos="Vargas",
        contacto="elena@sge.edu.ec",
        formacion_academica="Magíster",
        especialidad="Matemáticas",
        estado="ACTIVO",
    )
    doc_activo_2 = Docente(
        identificacion="0910034066",
        nombres="Jorge",
        apellidos="Salazar",
        contacto="jorge@sge.edu.ec",
        formacion_academica="Ingeniero",
        especialidad="Física",
        estado="ACTIVO",
    )
    doc_inactivo = Docente(
        identificacion="1102345678",
        nombres="Pedro",
        apellidos="Ruiz",
        contacto="pedro@sge.edu.ec",
        formacion_academica="Licenciado",
        especialidad="Historia",
        estado="INACTIVO",
    )
    db.add_all([doc_activo_1, doc_activo_2, doc_inactivo])
    db.commit()

    contexto = {
        "nivel": nivel,
        "periodo": periodo,
        "plan_vigente": plan_vigente,
        "plan_inactivo": plan_inactivo,
        "asig_mat": asig_mat,
        "asig_fis": asig_fis,
        "asig_obsoleta": asig_obsoleta,
        "doc_activo_1": doc_activo_1,
        "doc_activo_2": doc_activo_2,
        "doc_inactivo": doc_inactivo,
    }
    try:
        yield db, contexto
    finally:
        db.close()


# --- RF-013: Grupos ---


@pytest.mark.parametrize(
    "nombre,modalidad,cupo,estado,usar_asig_vacia,campo_esperado",
    [
        ("1ro A", "PRESENCIAL", 30, "ACTIVO", True, "asignatura_ids"),
        ("1ro A", "HIBRIDA", 30, "ACTIVO", False, "modalidad"),
        ("1ro A", "VIRTUAL", 0, "ACTIVO", False, "cupo"),
        ("1ro A", "VIRTUAL", -10, "ACTIVO", False, "cupo"),
        ("1ro A", "PRESENCIAL", 25, "BORRADOR", False, "estado"),
        ("   ", "PRESENCIAL", 25, "ACTIVO", False, "nombre"),
    ],
)
def test_crear_grupo_parametros_invalidos_rechaza_400(
    db_academico,
    nombre: str,
    modalidad: str,
    cupo: int,
    estado: str,
    usar_asig_vacia: bool,
    campo_esperado: str,
) -> None:
    """RF-013: Rechaza grupos sin asignaturas, modalidad inválida, cupo <= 0 o estado inválido."""
    db, ctx = db_academico
    asig_ids = [] if usar_asig_vacia else [ctx["asig_mat"]["id_asignatura"]]

    with pytest.raises(SGEException) as exc_info:
        academic_service.crear_grupo(
            db,
            nombre=nombre,
            modalidad=modalidad,
            cupo=cupo,
            id_periodo=ctx["periodo"]["id_periodo"],
            id_nivel=ctx["nivel"]["id_nivel"],
            asignatura_ids=asig_ids,
            estado=estado,
        )

    assert exc_info.value.status_code == 400
    assert exc_info.value.campo == campo_esperado
    assert db.query(Grupo).count() == 0


def test_crear_grupo_plan_no_vigente_rechaza_400_sin_persistir_grupo(db_academico) -> None:
    """RF-013: Rechaza asignaturas pertenecientes a planes de estudio no vigentes."""
    db, ctx = db_academico

    with pytest.raises(SGEException) as exc_info:
        academic_service.crear_grupo(
            db,
            nombre="1ro Obsoleto",
            modalidad="PRESENCIAL",
            cupo=25,
            id_periodo=ctx["periodo"]["id_periodo"],
            id_nivel=ctx["nivel"]["id_nivel"],
            asignatura_ids=[ctx["asig_obsoleta"]["id_asignatura"]],
        )

    assert exc_info.value.status_code == 400
    assert exc_info.value.campo == "asignatura_ids"
    assert "vigente" in exc_info.value.mensaje.lower()
    assert db.query(Grupo).count() == 0
    assert db.query(GrupoAsignatura).count() == 0


def test_crear_grupo_valido_crea_grupo_y_grupo_asignaturas_atomicamente(db_academico) -> None:
    """RF-013: Crea grupo y registros GrupoAsignatura deduplicando IDs."""
    db, ctx = db_academico
    id_mat = ctx["asig_mat"]["id_asignatura"]
    id_fis = ctx["asig_fis"]["id_asignatura"]

    grupo = academic_service.crear_grupo(
        db,
        nombre="1ro A",
        modalidad="presencial",
        cupo=30,
        id_periodo=ctx["periodo"]["id_periodo"],
        id_nivel=ctx["nivel"]["id_nivel"],
        asignatura_ids=[id_mat, id_fis, id_mat],
    )

    assert grupo["nombre"] == "1ro A"
    assert grupo["modalidad"] == "PRESENCIAL"
    assert grupo["cupo"] == 30
    assert grupo["estado"] == "ACTIVO"
    assert len(grupo["asignaturas"]) == 2
    assert {a["codigo"] for a in grupo["asignaturas"]} == {"MAT-101", "FIS-101"}
    assert db.query(GrupoAsignatura).filter_by(id_grupo=grupo["id_grupo"]).count() == 2

    # Consultas y actualización de grupo
    assert len(academic_service.listar_grupos(db, id_periodo=ctx["periodo"]["id_periodo"])) == 1
    assert academic_service.obtener_grupo(db, grupo["id_grupo"])["id_grupo"] == grupo["id_grupo"]

    actualizado = academic_service.actualizar_grupo(
        db, grupo["id_grupo"], nombre="1ro A Actualizado", modalidad="VIRTUAL", cupo=28
    )
    assert actualizado["nombre"] == "1ro A Actualizado"
    assert actualizado["modalidad"] == "VIRTUAL"
    assert actualizado["cupo"] == 28


def test_agregar_asignatura_a_grupo_duplicada_409_y_no_vigente_400(db_academico) -> None:
    """Verifica reglas al añadir asignaturas a un grupo ya existente."""
    db, ctx = db_academico
    grupo = academic_service.crear_grupo(
        db,
        nombre="1ro B",
        modalidad="PRESENCIAL",
        cupo=25,
        id_periodo=ctx["periodo"]["id_periodo"],
        id_nivel=ctx["nivel"]["id_nivel"],
        asignatura_ids=[ctx["asig_mat"]["id_asignatura"]],
    )

    with pytest.raises(SGEException) as exc_dup:
        academic_service.agregar_asignatura_a_grupo(
            db, grupo["id_grupo"], ctx["asig_mat"]["id_asignatura"]
        )
    assert exc_dup.value.status_code == 409

    with pytest.raises(SGEException) as exc_old:
        academic_service.agregar_asignatura_a_grupo(
            db, grupo["id_grupo"], ctx["asig_obsoleta"]["id_asignatura"]
        )
    assert exc_old.value.status_code == 400

    res = academic_service.agregar_asignatura_a_grupo(
        db, grupo["id_grupo"], ctx["asig_fis"]["id_asignatura"]
    )
    assert len(res["asignaturas"]) == 2


# --- RF-014: Asignación docente ---


def test_asignar_docente_inactivo_rechaza_400_y_activo_acepta(db_academico) -> None:
    """RF-014: Rechaza docente INACTIVO y acepta docente ACTIVO sin duplicados."""
    db, ctx = db_academico
    grupo = academic_service.crear_grupo(
        db,
        nombre="2do A",
        modalidad="PRESENCIAL",
        cupo=25,
        id_periodo=ctx["periodo"]["id_periodo"],
        id_nivel=ctx["nivel"]["id_nivel"],
        asignatura_ids=[ctx["asig_mat"]["id_asignatura"]],
    )
    id_ga = grupo["asignaturas"][0]["id_grupo_asignatura"]

    # Docente inactivo -> 400
    with pytest.raises(SGEException) as exc_inactivo:
        academic_service.asignar_docente(db, id_ga, ctx["doc_inactivo"].id_docente)
    assert exc_inactivo.value.status_code == 400
    assert exc_inactivo.value.campo == "id_docente"
    assert "ACTIVO" in exc_inactivo.value.mensaje

    # Docente activo -> éxito
    asignacion = academic_service.asignar_docente(db, id_ga, ctx["doc_activo_1"].id_docente)
    assert asignacion["id_grupo_asignatura"] == id_ga
    assert asignacion["docente_estado"] == "ACTIVO"
    assert asignacion["docente_nombre"] == "Elena Vargas"

    # Duplicado -> 409
    with pytest.raises(SGEException) as exc_dup:
        academic_service.asignar_docente(db, id_ga, ctx["doc_activo_1"].id_docente)
    assert exc_dup.value.status_code == 409

    # Listar y eliminar asignación sin horarios
    lista = academic_service.listar_asignaciones_docente(db, id_grupo=grupo["id_grupo"])
    assert len(lista) == 1
    eliminado = academic_service.eliminar_asignacion_docente(db, asignacion["id_asignacion"])
    assert eliminado == {"id_asignacion": asignacion["id_asignacion"], "eliminado": True}


# --- RF-015 (DA-02): Espacios físicos y aforo ---


def test_asignar_espacio_a_grupo_da02_capacidad_menor_y_caso_limite_igual(db_academico) -> None:
    """RF-015 (DA-02): Rechaza capacidad < cupo y acepta el caso límite capacidad == cupo."""
    db, ctx = db_academico
    grupo = academic_service.crear_grupo(
        db,
        nombre="3ro A",
        modalidad="PRESENCIAL",
        cupo=30,
        id_periodo=ctx["periodo"]["id_periodo"],
        id_nivel=ctx["nivel"]["id_nivel"],
        asignatura_ids=[ctx["asig_mat"]["id_asignatura"]],
    )

    aula_pequena = academic_service.crear_espacio_fisico(db, "Aula Pequeña", 29, "AULA")
    aula_exacta = academic_service.crear_espacio_fisico(db, "Aula Exacta", 30, "AULA")

    # Capacidad 29 < cupo 30 -> 400
    with pytest.raises(SGEException) as exc_cap:
        academic_service.asignar_espacio_a_grupo(
            db, grupo["id_grupo"], aula_pequena["id_espacio"]
        )
    assert exc_cap.value.status_code == 400
    assert exc_cap.value.campo == "id_espacio"
    assert "capacidad insuficiente" in exc_cap.value.mensaje.lower()

    # Caso límite: capacidad 30 == cupo 30 -> ACEPTADO
    asignado = academic_service.asignar_espacio_a_grupo(
        db, grupo["id_grupo"], aula_exacta["id_espacio"]
    )
    assert asignado["id_grupo"] == grupo["id_grupo"]
    assert asignado["espacio_capacidad"] == 30
    assert asignado["grupo_cupo"] == 30

    # No se puede reducir capacidad del espacio asignado por debajo del cupo
    with pytest.raises(SGEException) as exc_red:
        academic_service.actualizar_espacio_fisico(db, aula_exacta["id_espacio"], capacidad=25)
    assert exc_red.value.status_code == 400
    assert exc_red.value.campo == "capacidad"

    # No se puede aumentar cupo del grupo por encima de la capacidad del espacio asignado
    with pytest.raises(SGEException) as exc_cupo:
        academic_service.actualizar_grupo(db, grupo["id_grupo"], cupo=35)
    assert exc_cupo.value.status_code == 400
    assert exc_cupo.value.campo == "cupo"

    # No se puede eliminar espacio asignado a un grupo
    with pytest.raises(SGEException) as exc_del:
        academic_service.eliminar_espacio_fisico(db, aula_exacta["id_espacio"])
    assert exc_del.value.status_code == 409


# --- RF-016 (DA-02): Horarios sin solapamientos ---


def _preparar_entorno_horarios(db: Session, ctx: dict) -> dict:
    """Construye 2 grupos, 2 aulas y asignaciones docentes para aislar cada tipo de cruce DA-02."""
    grupo_a = academic_service.crear_grupo(
        db,
        nombre="Grupo A",
        modalidad="PRESENCIAL",
        cupo=25,
        id_periodo=ctx["periodo"]["id_periodo"],
        id_nivel=ctx["nivel"]["id_nivel"],
        asignatura_ids=[ctx["asig_mat"]["id_asignatura"], ctx["asig_fis"]["id_asignatura"]],
    )
    grupo_b = academic_service.crear_grupo(
        db,
        nombre="Grupo B",
        modalidad="PRESENCIAL",
        cupo=25,
        id_periodo=ctx["periodo"]["id_periodo"],
        id_nivel=ctx["nivel"]["id_nivel"],
        asignatura_ids=[ctx["asig_mat"]["id_asignatura"]],
    )

    ga_a_mat = next(a["id_grupo_asignatura"] for a in grupo_a["asignaturas"] if a["codigo"] == "MAT-101")
    ga_a_fis = next(a["id_grupo_asignatura"] for a in grupo_a["asignaturas"] if a["codigo"] == "FIS-101")
    ga_b_mat = grupo_b["asignaturas"][0]["id_grupo_asignatura"]

    # Doc1 dicta MAT en Grupo A y también MAT en Grupo B
    # Doc2 dicta FIS en Grupo A y también MAT en Grupo B
    asig_a_doc1 = academic_service.asignar_docente(db, ga_a_mat, ctx["doc_activo_1"].id_docente)
    asig_a_doc2 = academic_service.asignar_docente(db, ga_a_fis, ctx["doc_activo_2"].id_docente)
    asig_b_doc1 = academic_service.asignar_docente(db, ga_b_mat, ctx["doc_activo_1"].id_docente)
    asig_b_doc2 = academic_service.asignar_docente(db, ga_b_mat, ctx["doc_activo_2"].id_docente)

    aula_1 = academic_service.crear_espacio_fisico(db, "Aula 1", 30, "AULA")
    aula_2 = academic_service.crear_espacio_fisico(db, "Aula 2", 30, "AULA")

    ge_a_aula1 = academic_service.asignar_espacio_a_grupo(db, grupo_a["id_grupo"], aula_1["id_espacio"])
    ge_a_aula2 = academic_service.asignar_espacio_a_grupo(db, grupo_a["id_grupo"], aula_2["id_espacio"])
    ge_b_aula1 = academic_service.asignar_espacio_a_grupo(db, grupo_b["id_grupo"], aula_1["id_espacio"])
    ge_b_aula2 = academic_service.asignar_espacio_a_grupo(db, grupo_b["id_grupo"], aula_2["id_espacio"])

    return {
        "grupo_a": grupo_a,
        "grupo_b": grupo_b,
        "asig_a_doc1": asig_a_doc1,
        "asig_a_doc2": asig_a_doc2,
        "asig_b_doc1": asig_b_doc1,
        "asig_b_doc2": asig_b_doc2,
        "ge_a_aula1": ge_a_aula1,
        "ge_a_aula2": ge_a_aula2,
        "ge_b_aula1": ge_b_aula1,
        "ge_b_aula2": ge_b_aula2,
    }


@pytest.mark.parametrize(
    "hora_inicio,hora_fin",
    [
        (time(8, 0), time(8, 0)),
        (time(10, 0), time(9, 0)),
    ],
)
def test_registrar_horario_hora_fin_menor_o_igual_inicio_lanza_400(
    db_academico, hora_inicio: time, hora_fin: time
) -> None:
    """RF-016: Rechaza horarios donde hora_fin <= hora_inicio."""
    db, ctx = db_academico
    ent = _preparar_entorno_horarios(db, ctx)

    with pytest.raises(SGEException) as exc_info:
        academic_service.registrar_horario(
            db,
            dia="LUNES",
            hora_inicio=hora_inicio,
            hora_fin=hora_fin,
            id_asignacion=ent["asig_a_doc1"]["id_asignacion"],
            id_grupo_espacio=ent["ge_a_aula1"]["id_grupo_espacio"],
        )

    assert exc_info.value.status_code == 400
    assert exc_info.value.campo == "hora_fin"


def test_registrar_horario_grupo_inconsistente_y_dia_invalido_lanza_400(db_academico) -> None:
    """RF-016: Rechaza día inválido y desajuste entre el grupo de asignación y grupo_espacio."""
    db, ctx = db_academico
    ent = _preparar_entorno_horarios(db, ctx)

    with pytest.raises(SGEException) as exc_dia:
        academic_service.registrar_horario(
            db,
            dia="FERIADO",
            hora_inicio=time(8, 0),
            hora_fin=time(9, 0),
            id_asignacion=ent["asig_a_doc1"]["id_asignacion"],
            id_grupo_espacio=ent["ge_a_aula1"]["id_grupo_espacio"],
        )
    assert exc_dia.value.status_code == 400
    assert exc_dia.value.campo == "dia"

    with pytest.raises(SGEException) as exc_grp:
        academic_service.registrar_horario(
            db,
            dia="LUNES",
            hora_inicio=time(8, 0),
            hora_fin=time(9, 0),
            id_asignacion=ent["asig_a_doc1"]["id_asignacion"],      # Grupo A
            id_grupo_espacio=ent["ge_b_aula1"]["id_grupo_espacio"],  # Grupo B
        )
    assert exc_grp.value.status_code == 400
    assert exc_grp.value.campo == "id_grupo_espacio"


def test_registrar_horario_da02_cruces_docente_grupo_espacio_y_contiguo_valido(db_academico) -> None:
    """RF-016 (DA-02): Verifica por separado cruces de docente, grupo, espacio y bloque contiguo."""
    db, ctx = db_academico
    ent = _preparar_entorno_horarios(db, ctx)

    # Bloque base: Grupo A, Doc1, Aula 1, MIERCOLES 07:00-08:00 (con tilde normalizada)
    base = academic_service.registrar_horario(
        db,
        dia="Miércoles",
        hora_inicio=time(7, 0),
        hora_fin=time(8, 0),
        id_asignacion=ent["asig_a_doc1"]["id_asignacion"],
        id_grupo_espacio=ent["ge_a_aula1"]["id_grupo_espacio"],
    )
    assert base["dia"] == "MIERCOLES"
    assert base["hora_inicio"] == "07:00:00"
    assert base["hora_fin"] == "08:00:00"

    # 1) Cruce SOLO de DOCENTE: Doc1 en Grupo B y Aula 2 de 07:30 a 08:30 -> 409 docente
    with pytest.raises(SGEException) as exc_doc:
        academic_service.registrar_horario(
            db,
            dia="MIERCOLES",
            hora_inicio=time(7, 30),
            hora_fin=time(8, 30),
            id_asignacion=ent["asig_b_doc1"]["id_asignacion"],
            id_grupo_espacio=ent["ge_b_aula2"]["id_grupo_espacio"],
        )
    assert exc_doc.value.status_code == 409
    assert exc_doc.value.campo == "id_asignacion"
    assert "docente" in exc_doc.value.mensaje.lower()

    # 2) Cruce SOLO de GRUPO: Grupo A con Doc2 y Aula 2 de 07:15 a 07:45 -> 409 grupo
    with pytest.raises(SGEException) as exc_grp:
        academic_service.registrar_horario(
            db,
            dia="MIERCOLES",
            hora_inicio=time(7, 15),
            hora_fin=time(7, 45),
            id_asignacion=ent["asig_a_doc2"]["id_asignacion"],
            id_grupo_espacio=ent["ge_a_aula2"]["id_grupo_espacio"],
        )
    assert exc_grp.value.status_code == 409
    assert exc_grp.value.campo == "id_asignacion"
    assert "grupo" in exc_grp.value.mensaje.lower()

    # 3) Cruce SOLO de ESPACIO: Aula 1 con Grupo B y Doc2 de 07:00 a 08:00 -> 409 espacio
    with pytest.raises(SGEException) as exc_esp:
        academic_service.registrar_horario(
            db,
            dia="MIERCOLES",
            hora_inicio=time(7, 0),
            hora_fin=time(8, 0),
            id_asignacion=ent["asig_b_doc2"]["id_asignacion"],
            id_grupo_espacio=ent["ge_b_aula1"]["id_grupo_espacio"],
        )
    assert exc_esp.value.status_code == 409
    assert exc_esp.value.campo == "id_grupo_espacio"
    assert "espacio" in exc_esp.value.mensaje.lower()

    # 4) Caso límite CONTIGUO: fin 08:00 / inicio 08:00 con mismo docente, grupo y aula -> ACEPTADO
    contiguo = academic_service.registrar_horario(
        db,
        dia="MIERCOLES",
        hora_inicio=time(8, 0),
        hora_fin=time(9, 0),
        id_asignacion=ent["asig_a_doc1"]["id_asignacion"],
        id_grupo_espacio=ent["ge_a_aula1"]["id_grupo_espacio"],
    )
    assert contiguo["hora_inicio"] == "08:00:00"
    assert contiguo["hora_fin"] == "09:00:00"

    # 5) Actualizar horario sin auto-conflicto y listar/eliminar
    actualizado = academic_service.actualizar_horario(
        db, contiguo["id_horario"], hora_inicio=time(8, 0), hora_fin=time(9, 30)
    )
    assert actualizado["hora_fin"] == "09:30:00"

    horarios_miercoles = academic_service.listar_horarios(
        db, id_periodo=ctx["periodo"]["id_periodo"], dia="Miércoles"
    )
    assert len(horarios_miercoles) == 2

    # Asignación con horarios no puede eliminarse -> 409
    with pytest.raises(SGEException) as exc_del_asig:
        academic_service.eliminar_asignacion_docente(db, ent["asig_a_doc1"]["id_asignacion"])
    assert exc_del_asig.value.status_code == 409

    # GrupoEspacio con horarios no puede eliminarse -> 409
    with pytest.raises(SGEException) as exc_del_ge:
        academic_service.eliminar_grupo_espacio(db, ent["ge_a_aula1"]["id_grupo_espacio"])
    assert exc_del_ge.value.status_code == 409

    eliminado = academic_service.eliminar_horario(db, contiguo["id_horario"])
    assert eliminado == {"id_horario": contiguo["id_horario"], "eliminado": True}


# ===========================================================================
# 3. RF-017 (Calificaciones) y RF-021 (Certificados API Externa) — unittest.TestCase
# ===========================================================================


class TestCalificacionesYCertificadosUnit(unittest.TestCase):
    """Pruebas unitarias unittest.TestCase + MagicMock para RF-017 y RF-021."""

    def setUp(self) -> None:
        self.db = _crear_db_memoria()

        self.nivel = academic_service.crear_nivel(self.db, "Bachillerato")
        self.periodo = academic_service.crear_periodo(
            self.db, "2026-2027", date(2026, 9, 1), date(2027, 6, 30)
        )
        self.plan = academic_service.crear_plan_estudio(
            self.db, "Plan 2026", id_nivel=self.nivel["id_nivel"], vigente=True
        )
        self.asig_mat = academic_service.crear_asignatura(
            self.db, "MAT-101", "Matemáticas", id_plan=self.plan["id_plan"]
        )
        self.asig_fis = academic_service.crear_asignatura(
            self.db, "FIS-101", "Física", id_plan=self.plan["id_plan"]
        )
        self.grupo = academic_service.crear_grupo(
            self.db,
            nombre="1ro A",
            modalidad="PRESENCIAL",
            cupo=25,
            id_periodo=self.periodo["id_periodo"],
            id_nivel=self.nivel["id_nivel"],
            asignatura_ids=[self.asig_mat["id_asignatura"], self.asig_fis["id_asignatura"]],
        )
        self.ga_mat = next(
            a["id_grupo_asignatura"] for a in self.grupo["asignaturas"] if a["codigo"] == "MAT-101"
        )
        self.ga_fis = next(
            a["id_grupo_asignatura"] for a in self.grupo["asignaturas"] if a["codigo"] == "FIS-101"
        )

        # Docente asignado a MAT (vinculado a id_usuario=10) y docente no asignado (id_usuario=20)
        self.doc_asignado = Docente(
            identificacion="1710034065",
            nombres="Sofía",
            apellidos="Molina",
            contacto="sofia@sge.edu.ec",
            formacion_academica="Licenciada",
            especialidad="Matemáticas",
            estado="ACTIVO",
            id_usuario=None,
        )
        self.doc_otro = Docente(
            identificacion="0910034066",
            nombres="Mario",
            apellidos="Paredes",
            contacto="mario@sge.edu.ec",
            formacion_academica="Ingeniero",
            especialidad="Física",
            estado="ACTIVO",
            id_usuario=None,
        )
        self.db.add_all([self.doc_asignado, self.doc_otro])
        self.db.flush()

        # Se vinculan usuarios reales mínimos para respetar FK docente.id_usuario -> usuario.id_usuario
        from app.model.config_models import Perfil, Usuario

        perfil_doc = Perfil(nombre="Docente", descripcion="Perfil docente")
        self.db.add(perfil_doc)
        self.db.flush()

        usr_doc_1 = Usuario(
            nombres="Sofía",
            apellidos="Molina",
            correo="sofia@sge.edu.ec",
            nombre_usuario="doc_sofia",
            hash_contrasena="hash",
            estado="ACTIVO",
            id_perfil=perfil_doc.id_perfil,
        )
        usr_doc_2 = Usuario(
            nombres="Mario",
            apellidos="Paredes",
            correo="mario@sge.edu.ec",
            nombre_usuario="doc_mario",
            hash_contrasena="hash",
            estado="ACTIVO",
            id_perfil=perfil_doc.id_perfil,
        )
        self.db.add_all([usr_doc_1, usr_doc_2])
        self.db.flush()

        self.doc_asignado.id_usuario = usr_doc_1.id_usuario
        self.doc_otro.id_usuario = usr_doc_2.id_usuario
        self.usr_doc_asignado_id = usr_doc_1.id_usuario
        self.usr_doc_otro_id = usr_doc_2.id_usuario

        academic_service.asignar_docente(self.db, self.ga_mat, self.doc_asignado.id_docente)

        self.estudiante = Estudiante(
            identificacion="1720034066",
            nombres="Lucía",
            apellidos="Gómez",
            fecha_nacimiento=date(2010, 4, 15),
            direccion="Quito",
            contacto="0991112222",
            representante_legal="Rosa Gómez",
        )
        self.db.add(self.estudiante)
        self.db.flush()

        self.matricula = Matricula(
            fecha=date(2026, 9, 2),
            estado="ACTIVA",
            id_estudiante=self.estudiante.id_estudiante,
            id_periodo=self.periodo["id_periodo"],
            id_nivel=self.nivel["id_nivel"],
            id_grupo=self.grupo["id_grupo"],
        )
        self.db.add(self.matricula)
        self.db.flush()

        self.ma_mat = MatriculaAsignatura(
            id_matricula=self.matricula.id_matricula,
            id_grupo_asignatura=self.ga_mat,
        )
        self.ma_fis = MatriculaAsignatura(
            id_matricula=self.matricula.id_matricula,
            id_grupo_asignatura=self.ga_fis,
        )
        self.db.add_all([self.ma_mat, self.ma_fis])
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()

    def _configurar_parametro(self, clave: str, valor: str) -> None:
        existente = self.db.query(ParametroGeneral).filter_by(clave=clave).first()
        if existente is None:
            self.db.add(ParametroGeneral(clave=clave, valor=valor))
        else:
            existente.valor = valor
        self.db.commit()

    def test_registrar_calificacion_fuera_de_escala_lanza_400(self) -> None:
        """RF-017: Rechaza notas menores que ESCALA_MIN o mayores que ESCALA_MAX."""
        self._configurar_parametro("ESCALA_MIN", "0")
        self._configurar_parametro("ESCALA_MAX", "10")
        user_admin = _crear_usuario_mock(1, "Administrador")

        for nota_invalida in (-0.1, 10.01, 15.0):
            with self.subTest(nota_invalida=nota_invalida):
                with self.assertRaises(SGEException) as ctx:
                    academic_service.registrar_calificacion(
                        self.db,
                        self.ma_mat.id_matricula_asignatura,
                        {"aporte1": nota_invalida},
                        current_user=user_admin,
                    )
                self.assertEqual(ctx.exception.status_code, 400)
                self.assertEqual(ctx.exception.campo, "componentes")

    def test_registrar_calificacion_con_ponderaciones_calcula_nota_final_exacta(self) -> None:
        """RF-017: Calcula nota_final ponderada exacta tanto en suma 1.0 como en suma 100."""
        self._configurar_parametro("ESCALA_MIN", "0")
        self._configurar_parametro("ESCALA_MAX", "10")
        self._configurar_parametro(
            "PONDERACIONES_CALIFICACION",
            json.dumps({"aporte1": 0.3, "aporte2": 0.3, "examen": 0.4}),
        )
        user_doc_ok = _crear_usuario_mock(self.usr_doc_asignado_id, "Docente")

        res = academic_service.registrar_calificacion(
            self.db,
            self.ma_mat.id_matricula_asignatura,
            {"aporte1": 8.5, "aporte2": 9.0, "examen": 9.25},
            current_user=user_doc_ok,
        )
        # 8.5*0.3 + 9.0*0.3 + 9.25*0.4 = 2.55 + 2.70 + 3.70 = 8.95
        self.assertTrue(res["nota_calculada"])
        self.assertAlmostEqual(res["nota_final"], 8.95, places=2)
        self.assertEqual(res["ponderaciones"], {"aporte1": 0.3, "aporte2": 0.3, "examen": 0.4})

        # Actualización (upsert) con ponderaciones en escala 100
        self._configurar_parametro(
            "PONDERACIONES_CALIFICACION",
            json.dumps({"aporte1": 30, "aporte2": 30, "examen": 40}),
        )
        res_upd = academic_service.registrar_calificacion(
            self.db,
            self.ma_mat.id_matricula_asignatura,
            {"aporte1": 10.0, "aporte2": 8.0, "examen": 9.0},
            current_user=user_doc_ok,
        )
        # 10*0.3 + 8*0.3 + 9*0.4 = 3.0 + 2.4 + 3.6 = 9.00
        self.assertEqual(res_upd["id_calificacion"], res["id_calificacion"])
        self.assertAlmostEqual(res_upd["nota_final"], 9.00, places=2)

    def test_registrar_calificacion_sin_ponderaciones_deja_nota_final_none(self) -> None:
        """RF-017: Sin PONDERACIONES_CALIFICACION guarda componentes y mantiene nota_final=None."""
        user_coord = _crear_usuario_mock(2, "Coordinador académico")

        res = academic_service.registrar_calificacion(
            self.db,
            self.ma_mat.id_matricula_asignatura,
            {"aporte1": 8.0, "examen": 9.0},
            current_user=user_coord,
        )

        self.assertIsNone(res["nota_final"])
        self.assertFalse(res["nota_calculada"])
        self.assertEqual(res["ponderaciones"], {})
        self.assertEqual(res["componentes"], {"aporte1": 8.0, "examen": 9.0})
        self.assertIn("PONDERACIONES_CALIFICACION", res["observacion"])

    def test_registrar_calificacion_componentes_incompletos_o_suma_invalida_deja_nota_none(self) -> None:
        """RF-017: Si faltan componentes ponderados o pesos no suman 1/100, nota_final es None."""
        user_admin = _crear_usuario_mock(1, "Administrador")
        self._configurar_parametro(
            "PONDERACIONES_CALIFICACION",
            json.dumps({"aporte1": 0.5, "examen": 0.5}),
        )

        res_parcial = academic_service.registrar_calificacion(
            self.db,
            self.ma_mat.id_matricula_asignatura,
            {"aporte1": 9.0},
            current_user=user_admin,
        )
        self.assertIsNone(res_parcial["nota_final"])
        self.assertIn("examen", res_parcial["observacion"])

        self._configurar_parametro(
            "PONDERACIONES_CALIFICACION",
            json.dumps({"aporte1": 0.4, "examen": 0.4}),
        )
        res_suma_mal = academic_service.registrar_calificacion(
            self.db,
            self.ma_mat.id_matricula_asignatura,
            {"aporte1": 9.0, "examen": 9.0},
            current_user=user_admin,
        )
        self.assertIsNone(res_suma_mal["nota_final"])
        self.assertIn("deben sumar 1.0 o 100", res_suma_mal["observacion"])

    def test_registrar_y_obtener_calificacion_docente_no_asignado_lanza_403(self) -> None:
        """RF-017: Un docente no asignado a la asignatura recibe 403 al registrar o consultar."""
        user_doc_no_asignado = _crear_usuario_mock(self.usr_doc_otro_id, "Docente")
        user_admin = _crear_usuario_mock(1, "Administrador")

        with self.assertRaises(SGEException) as ctx_reg:
            academic_service.registrar_calificacion(
                self.db,
                self.ma_mat.id_matricula_asignatura,
                {"aporte1": 9.0},
                current_user=user_doc_no_asignado,
            )
        self.assertEqual(ctx_reg.exception.status_code, 403)
        self.assertEqual(ctx_reg.exception.campo, "id_matricula_asignatura")

        # Admin registra una calificación y el docente no asignado intenta leerla -> 403
        creada = academic_service.registrar_calificacion(
            self.db,
            self.ma_mat.id_matricula_asignatura,
            {"aporte1": 8.0},
            current_user=user_admin,
        )
        with self.assertRaises(SGEException) as ctx_get:
            academic_service.obtener_calificacion(
                self.db, creada["id_calificacion"], current_user=user_doc_no_asignado
            )
        self.assertEqual(ctx_get.exception.status_code, 403)

        # Docente no asignado al listar solo ve vacío; docente asignado sí la ve
        self.assertEqual(
            academic_service.listar_calificaciones(self.db, current_user=user_doc_no_asignado),
            [],
        )
        user_doc_ok = _crear_usuario_mock(self.usr_doc_asignado_id, "Docente")
        visibles = academic_service.listar_calificaciones(
            self.db,
            current_user=user_doc_ok,
            id_matricula_asignatura=self.ma_mat.id_matricula_asignatura,
        )
        self.assertEqual(len(visibles), 1)
        self.assertEqual(visibles[0]["id_calificacion"], creada["id_calificacion"])

    # --- RF-021: Servicio Web de Certificados ---

    def test_consultar_academico_certificado_estudiante_inexistente_lanza_404(self) -> None:
        """RF-021: Estudiante inexistente retorna 404 controlado."""
        with self.assertRaises(SGEException) as ctx:
            academic_service.consultar_academico_certificado(self.db, "0000000000", "2026-2027")
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(ctx.exception.campo, "identificacion")

    def test_consultar_academico_certificado_periodo_invalido_lanza_404(self) -> None:
        """RF-021: Periodo inexistente retorna 404 controlado."""
        with self.assertRaises(SGEException) as ctx:
            academic_service.consultar_academico_certificado(
                self.db, self.estudiante.identificacion, "2099-2100"
            )
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(ctx.exception.campo, "periodo")

    def test_consultar_academico_certificado_valido_retorna_asignaturas_notas_y_promedio(
        self,
    ) -> None:
        """RF-021: Consulta válida (por nombre y por ID) retorna asignaturas, notas y promedio."""
        self._configurar_parametro(
            "PONDERACIONES_CALIFICACION",
            json.dumps({"aporte1": 0.5, "examen": 0.5}),
        )
        user_admin = _crear_usuario_mock(1, "Administrador")
        academic_service.registrar_calificacion(
            self.db,
            self.ma_mat.id_matricula_asignatura,
            {"aporte1": 9.0, "examen": 10.0},  # nota_final = 9.50
            current_user=user_admin,
        )
        academic_service.registrar_calificacion(
            self.db,
            self.ma_fis.id_matricula_asignatura,
            {"aporte1": 8.0, "examen": 9.0},   # nota_final = 8.50
            current_user=user_admin,
        )

        # Consulta por nombre del periodo
        res_nombre = academic_service.consultar_academico_certificado(
            self.db, self.estudiante.identificacion, "2026-2027"
        )
        self.assertEqual(res_nombre["estudiante"]["identificacion"], "1720034066")
        self.assertEqual(res_nombre["periodo"]["nombre"], "2026-2027")
        self.assertEqual(len(res_nombre["matriculas"]), 1)
        self.assertEqual(len(res_nombre["asignaturas"]), 2)
        notas_por_codigo = {
            a["codigo"]: a["calificacion"]["nota_final"] for a in res_nombre["asignaturas"]
        }
        self.assertAlmostEqual(notas_por_codigo["MAT-101"], 9.50, places=2)
        self.assertAlmostEqual(notas_por_codigo["FIS-101"], 8.50, places=2)
        self.assertAlmostEqual(res_nombre["promedio_periodo"], 9.00, places=2)

        # Consulta por ID numérico del periodo
        res_id = academic_service.consultar_academico_certificado(
            self.db, self.estudiante.identificacion, str(self.periodo["id_periodo"])
        )
        self.assertEqual(res_id["periodo"]["id_periodo"], self.periodo["id_periodo"])
        self.assertAlmostEqual(res_id["promedio_periodo"], 9.00, places=2)

    def test_registrar_calificacion_errores_de_entrada_y_parametros_corruptos(self) -> None:
        """RF-017: Valida 404 de matrícula, componentes vacíos/inválidos y fallback de parámetros."""
        user_admin = _crear_usuario_mock(1, "Administrador")

        # Matrícula-asignatura inexistente -> 404
        with self.assertRaises(SGEException) as ctx_404:
            academic_service.registrar_calificacion(self.db, 99999, {"aporte1": 8.0}, user_admin)
        self.assertEqual(ctx_404.exception.status_code, 404)

        # Componentes vacíos -> 400
        with self.assertRaises(SGEException) as ctx_empty:
            academic_service.registrar_calificacion(
                self.db, self.ma_mat.id_matricula_asignatura, {}, user_admin
            )
        self.assertEqual(ctx_empty.exception.status_code, 400)

        # Clave de componente vacía y valor no numérico -> 400
        with self.assertRaises(SGEException) as ctx_blank:
            academic_service.registrar_calificacion(
                self.db, self.ma_mat.id_matricula_asignatura, {"  ": 8.0}, user_admin
            )
        self.assertEqual(ctx_blank.exception.status_code, 400)

        with self.assertRaises(SGEException) as ctx_nan:
            academic_service.registrar_calificacion(
                self.db, self.ma_mat.id_matricula_asignatura, {"aporte1": "abc"}, user_admin
            )
        self.assertEqual(ctx_nan.exception.status_code, 400)

        # Escalas no numéricas caen a [0, 10] y ponderaciones inválidas no calculan nota_final
        self._configurar_parametro("ESCALA_MIN", "no_num")
        self._configurar_parametro("ESCALA_MAX", "no_num")
        for pond_valor, fragmento_obs in [
            ("{json_roto", "JSON válido"),
            ("{}", "vacío"),
            (json.dumps({"aporte1": "texto"}), "ponderación inválida"),
            (json.dumps({"aporte1": -0.5}), "debe ser positiva"),
        ]:
            with self.subTest(pond_valor=pond_valor):
                self._configurar_parametro("PONDERACIONES_CALIFICACION", pond_valor)
                res = academic_service.registrar_calificacion(
                    self.db, self.ma_mat.id_matricula_asignatura, {"aporte1": 9.0}, user_admin
                )
                self.assertIsNone(res["nota_final"])
                self.assertEqual(res["escala_min"], 0.0)
                self.assertEqual(res["escala_max"], 10.0)
                self.assertIn(fragmento_obs, res["observacion"])

        # Consultas filtradas y obtener_calificacion por ID + 404
        lista_filtrada = academic_service.listar_calificaciones(
            self.db,
            current_user=user_admin,
            id_grupo_asignatura=self.ga_mat,
            id_matricula=self.matricula.id_matricula,
            id_estudiante=self.estudiante.id_estudiante,
        )
        self.assertEqual(len(lista_filtrada), 1)
        obtenida = academic_service.obtener_calificacion(
            self.db, lista_filtrada[0]["id_calificacion"], current_user=user_admin
        )
        self.assertEqual(obtenida["id_calificacion"], lista_filtrada[0]["id_calificacion"])

        with self.assertRaises(SGEException) as ctx_cal_404:
            academic_service.obtener_calificacion(self.db, 99999, current_user=user_admin)
        self.assertEqual(ctx_cal_404.exception.status_code, 404)


# ===========================================================================
# 4. Cobertura completa de ciclos CRUD y validaciones de recursos inexistentes
# ===========================================================================


def test_crud_completo_niveles_periodos_planes_asignaturas_y_espacios_en_memoria() -> None:
    """Verifica creación, listado, consulta, actualización y eliminación en memoria."""
    db = _crear_db_memoria()
    try:
        # Niveles
        n1 = academic_service.crear_nivel(db, "Inicial")
        n2 = academic_service.crear_nivel(db, "Básica")
        assert len(academic_service.listar_niveles(db)) == 2
        assert academic_service.obtener_nivel(db, n1["id_nivel"])["nombre"] == "Inicial"
        with pytest.raises(SGEException) as exc_n_dup:
            academic_service.actualizar_nivel(db, n1["id_nivel"], "Básica")
        assert exc_n_dup.value.status_code == 409
        assert academic_service.eliminar_nivel(db, n1["id_nivel"])["eliminado"] is True

        # Periodos
        p1 = academic_service.crear_periodo(db, "2026-2027", date(2026, 9, 1), date(2027, 6, 30))
        p2 = academic_service.crear_periodo(db, "2027-2028", date(2027, 9, 1), date(2028, 6, 30))
        assert len(academic_service.listar_periodos(db)) == 2
        assert academic_service.obtener_periodo(db, p1["id_periodo"])["nombre"] == "2026-2027"
        p1_upd = academic_service.actualizar_periodo(
            db, p1["id_periodo"], nombre="2026-2027 Revisado", fecha_fin=date(2027, 7, 15)
        )
        assert p1_upd["nombre"] == "2026-2027 Revisado"
        with pytest.raises(SGEException) as exc_p_dup:
            academic_service.actualizar_periodo(db, p1["id_periodo"], nombre="2027-2028")
        assert exc_p_dup.value.status_code == 409
        assert academic_service.eliminar_periodo(db, p2["id_periodo"])["eliminado"] is True
        with pytest.raises(SGEException) as exc_p_404:
            academic_service.obtener_periodo(db, 99999)
        assert exc_p_404.value.status_code == 404

        # Planes de estudio
        pl1 = academic_service.crear_plan_estudio(
            db, "Plan Base", id_nivel=n2["id_nivel"], descripcion="Inicial", vigente=True
        )
        assert len(academic_service.listar_planes_estudio(db, id_nivel=n2["id_nivel"], vigente=True)) == 1
        assert academic_service.obtener_plan_estudio(db, pl1["id_plan"])["nombre"] == "Plan Base"
        pl1_upd = academic_service.actualizar_plan_estudio(
            db, pl1["id_plan"], nombre="Plan Actualizado", descripcion="Desc", vigente=True, id_nivel=n2["id_nivel"]
        )
        assert pl1_upd["nombre"] == "Plan Actualizado"
        with pytest.raises(SGEException) as exc_pl_niv:
            academic_service.actualizar_plan_estudio(db, pl1["id_plan"], id_nivel=99999)
        assert exc_pl_niv.value.status_code == 404

        # Asignaturas (obtener, duplicado al actualizar, eliminar libre y 404)
        a1 = academic_service.crear_asignatura(db, "BIO-101", "Biología", id_plan=pl1["id_plan"])
        a2 = academic_service.crear_asignatura(db, "QUI-101", "Química", id_plan=pl1["id_plan"])
        assert academic_service.obtener_asignatura(db, a1["id_asignatura"])["codigo"] == "BIO-101"
        with pytest.raises(SGEException) as exc_a_dup:
            academic_service.actualizar_asignatura(db, a1["id_asignatura"], codigo="QUI-101")
        assert exc_a_dup.value.status_code == 409
        with pytest.raises(SGEException) as exc_a_plan:
            academic_service.actualizar_asignatura(db, a1["id_asignatura"], id_plan=99999)
        assert exc_a_plan.value.status_code == 404
        # Plan con asignaturas no puede eliminarse -> 409
        with pytest.raises(SGEException) as exc_pl_del:
            academic_service.eliminar_plan_estudio(db, pl1["id_plan"])
        assert exc_pl_del.value.status_code == 409
        assert academic_service.eliminar_asignatura(db, a2["id_asignatura"])["eliminado"] is True
        assert academic_service.eliminar_asignatura(db, a1["id_asignatura"])["eliminado"] is True
        assert academic_service.eliminar_plan_estudio(db, pl1["id_plan"])["eliminado"] is True

        # Espacios físicos CRUD completo + validaciones
        with pytest.raises(SGEException) as exc_e_cap:
            academic_service.crear_espacio_fisico(db, "Aula 0", 0, "AULA")
        assert exc_e_cap.value.status_code == 400
        e1 = academic_service.crear_espacio_fisico(db, "Lab 1", 20, "LABORATORIO")
        e2 = academic_service.crear_espacio_fisico(db, "Lab 2", 25, "LABORATORIO")
        with pytest.raises(SGEException) as exc_e_dup:
            academic_service.crear_espacio_fisico(db, "Lab 1", 20, "LABORATORIO")
        assert exc_e_dup.value.status_code == 409
        assert len(academic_service.listar_espacios_fisicos(db)) == 2
        assert academic_service.obtener_espacio_fisico(db, e1["id_espacio"])["nombre"] == "Lab 1"
        e1_upd = academic_service.actualizar_espacio_fisico(
            db, e1["id_espacio"], nombre="Lab 1A", capacidad=30, tipo="LAB_COMPUTO"
        )
        assert e1_upd["nombre"] == "Lab 1A"
        assert e1_upd["capacidad"] == 30
        with pytest.raises(SGEException) as exc_e_upd_dup:
            academic_service.actualizar_espacio_fisico(db, e1["id_espacio"], nombre="Lab 2")
        assert exc_e_upd_dup.value.status_code == 409
        with pytest.raises(SGEException) as exc_e_upd_cap:
            academic_service.actualizar_espacio_fisico(db, e1["id_espacio"], capacidad=0)
        assert exc_e_upd_cap.value.status_code == 400
        assert academic_service.eliminar_espacio_fisico(db, e2["id_espacio"])["eliminado"] is True
    finally:
        db.close()


def test_errores_404_y_validaciones_grupos_espacios_y_horarios(db_academico) -> None:
    """Verifica respuestas 404/400/409 en recursos faltantes de grupos, asignaciones y horarios."""
    db, ctx = db_academico
    id_mat = ctx["asig_mat"]["id_asignatura"]

    # crear_grupo con periodo, nivel o asignatura inexistente -> 404
    with pytest.raises(SGEException) as exc_p:
        academic_service.crear_grupo(db, "G", "PRESENCIAL", 20, 9999, ctx["nivel"]["id_nivel"], [id_mat])
    assert exc_p.value.status_code == 404
    with pytest.raises(SGEException) as exc_n:
        academic_service.crear_grupo(db, "G", "PRESENCIAL", 20, ctx["periodo"]["id_periodo"], 9999, [id_mat])
    assert exc_n.value.status_code == 404
    with pytest.raises(SGEException) as exc_a:
        academic_service.crear_grupo(db, "G", "PRESENCIAL", 20, ctx["periodo"]["id_periodo"], ctx["nivel"]["id_nivel"], [9999])
    assert exc_a.value.status_code == 404

    grupo = academic_service.crear_grupo(
        db, "G1", "PRESENCIAL", 20, ctx["periodo"]["id_periodo"], ctx["nivel"]["id_nivel"], [id_mat]
    )
    with pytest.raises(SGEException) as exc_g_mod:
        academic_service.actualizar_grupo(db, grupo["id_grupo"], modalidad="MIXTA")
    assert exc_g_mod.value.status_code == 400
    with pytest.raises(SGEException) as exc_g_cupo:
        academic_service.actualizar_grupo(db, grupo["id_grupo"], cupo=0)
    assert exc_g_cupo.value.status_code == 400
    with pytest.raises(SGEException) as exc_g_est:
        academic_service.actualizar_grupo(db, grupo["id_grupo"], estado="DESCONOCIDO")
    assert exc_g_est.value.status_code == 400

    # Asignar espacio duplicado -> 409, listar y eliminar grupo_espacio libre
    espacio = academic_service.crear_espacio_fisico(db, "Aula Libre", 25, "AULA")
    ge = academic_service.asignar_espacio_a_grupo(db, grupo["id_grupo"], espacio["id_espacio"])
    with pytest.raises(SGEException) as exc_ge_dup:
        academic_service.asignar_espacio_a_grupo(db, grupo["id_grupo"], espacio["id_espacio"])
    assert exc_ge_dup.value.status_code == 409
    assert len(academic_service.listar_grupo_espacios(db, id_grupo=grupo["id_grupo"])) == 1
    assert academic_service.eliminar_grupo_espacio(db, ge["id_grupo_espacio"])["eliminado"] is True

    # 404 en operaciones sobre IDs inexistentes
    for fn, args in [
        (academic_service.obtener_grupo, (db, 9999)),
        (academic_service.actualizar_grupo, (db, 9999, "X")),
        (academic_service.asignar_docente, (db, 9999, ctx["doc_activo_1"].id_docente)),
        (academic_service.eliminar_asignacion_docente, (db, 9999)),
        (academic_service.obtener_espacio_fisico, (db, 9999)),
        (academic_service.eliminar_espacio_fisico, (db, 9999)),
        (academic_service.asignar_espacio_a_grupo, (db, 9999, espacio["id_espacio"])),
        (academic_service.asignar_espacio_a_grupo, (db, grupo["id_grupo"], 9999)),
        (academic_service.eliminar_grupo_espacio, (db, 9999)),
        (academic_service.registrar_horario, (db, "LUNES", time(8, 0), time(9, 0), 9999, 9999)),
        (academic_service.actualizar_horario, (db, 9999)),
        (academic_service.eliminar_horario, (db, 9999)),
    ]:
        with pytest.raises(SGEException) as exc_404:
            fn(*args)
        assert exc_404.value.status_code == 404
