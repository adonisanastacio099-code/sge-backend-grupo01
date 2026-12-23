"""Pruebas unitarias para los repositorios académicos (T02.04 — Integrante 2).

Cubre `app/repository/academic_repository.py` usando SQLite en memoria con datos
mínimos controlados: búsqueda de asignaturas (RF-012), detección de grupos activos
(RF-011), consultas de solapamiento horario DA-02 (RF-016) y lookup de periodos
por ID o nombre (RF-021).
"""

from datetime import date, time
import unittest

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.config.database import Base
from app.model import academic_models, config_models, finance_models  # noqa: F401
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
from app.model.config_models import Docente, Estudiante
from app.model.finance_models import Matricula, MatriculaAsignatura
from app.repository.academic_repository import (
    asignacion_docente_repository,
    asignatura_repository,
    calificacion_repository,
    espacio_repository,
    grupo_asignatura_repository,
    grupo_espacio_repository,
    grupo_repository,
    horario_repository,
    nivel_repository,
    periodo_repository,
    plan_repository,
)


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


def _poblar_escenario_horarios(db: Session) -> dict:
    """Crea el grafo mínimo de entidades para probar solapamientos en HorarioRepository."""
    nivel = NivelEducativo(nombre="Bachillerato")
    periodo_1 = PeriodoLectivo(
        nombre="2026-2027",
        fecha_inicio=date(2026, 9, 1),
        fecha_fin=date(2027, 6, 30),
    )
    periodo_2 = PeriodoLectivo(
        nombre="2027-2028",
        fecha_inicio=date(2027, 9, 1),
        fecha_fin=date(2028, 6, 30),
    )
    db.add_all([nivel, periodo_1, periodo_2])
    db.flush()

    plan = PlanEstudio(nombre="Plan Vigente", vigente=True, id_nivel=nivel.id_nivel)
    db.add(plan)
    db.flush()

    asig_mat = Asignatura(codigo="MAT-101", nombre="Matemáticas", id_plan=plan.id_plan)
    asig_fis = Asignatura(codigo="FIS-101", nombre="Física", id_plan=plan.id_plan)
    db.add_all([asig_mat, asig_fis])
    db.flush()

    grupo_a = Grupo(
        nombre="1ro A",
        modalidad="PRESENCIAL",
        cupo=25,
        estado="ACTIVO",
        id_periodo=periodo_1.id_periodo,
        id_nivel=nivel.id_nivel,
    )
    grupo_b = Grupo(
        nombre="1ro B",
        modalidad="PRESENCIAL",
        cupo=25,
        estado="ACTIVO",
        id_periodo=periodo_1.id_periodo,
        id_nivel=nivel.id_nivel,
    )
    db.add_all([grupo_a, grupo_b])
    db.flush()

    ga_a_mat = GrupoAsignatura(id_grupo=grupo_a.id_grupo, id_asignatura=asig_mat.id_asignatura)
    ga_b_fis = GrupoAsignatura(id_grupo=grupo_b.id_grupo, id_asignatura=asig_fis.id_asignatura)
    db.add_all([ga_a_mat, ga_b_fis])
    db.flush()

    doc_1 = Docente(
        identificacion="1710034065",
        nombres="Ana",
        apellidos="Torres",
        contacto="ana@sge.edu.ec",
        formacion_academica="Licenciada",
        especialidad="Matemáticas",
        estado="ACTIVO",
    )
    doc_2 = Docente(
        identificacion="0910034066",
        nombres="Luis",
        apellidos="Mendoza",
        contacto="luis@sge.edu.ec",
        formacion_academica="Ingeniero",
        especialidad="Física",
        estado="ACTIVO",
    )
    db.add_all([doc_1, doc_2])
    db.flush()

    asig_doc_1 = AsignacionDocente(
        id_grupo_asignatura=ga_a_mat.id_grupo_asignatura,
        id_docente=doc_1.id_docente,
    )
    asig_doc_2 = AsignacionDocente(
        id_grupo_asignatura=ga_b_fis.id_grupo_asignatura,
        id_docente=doc_2.id_docente,
    )
    db.add_all([asig_doc_1, asig_doc_2])
    db.flush()

    aula_101 = EspacioFisico(nombre="Aula 101", capacidad=30, tipo="AULA")
    aula_102 = EspacioFisico(nombre="Aula 102", capacidad=30, tipo="AULA")
    db.add_all([aula_101, aula_102])
    db.flush()

    ge_a = GrupoEspacio(id_grupo=grupo_a.id_grupo, id_espacio=aula_101.id_espacio)
    ge_b = GrupoEspacio(id_grupo=grupo_b.id_grupo, id_espacio=aula_102.id_espacio)
    db.add_all([ge_a, ge_b])
    db.flush()

    horario_base = Horario(
        dia="LUNES",
        hora_inicio=time(8, 0),
        hora_fin=time(10, 0),
        id_asignacion=asig_doc_1.id_asignacion,
        id_grupo_espacio=ge_a.id_grupo_espacio,
    )
    db.add(horario_base)
    db.commit()

    return {
        "nivel": nivel,
        "periodo_1": periodo_1,
        "periodo_2": periodo_2,
        "grupo_a": grupo_a,
        "grupo_b": grupo_b,
        "doc_1": doc_1,
        "doc_2": doc_2,
        "aula_101": aula_101,
        "aula_102": aula_102,
        "asig_doc_1": asig_doc_1,
        "ge_a": ge_a,
        "horario_base": horario_base,
    }


class TestAcademicRepositoriesUnit(unittest.TestCase):
    """Suite unittest.TestCase para los repositorios académicos sobre SQLite en memoria."""

    def setUp(self) -> None:
        self.db = _crear_db_memoria()

    def tearDown(self) -> None:
        self.db.close()

    def test_nivel_y_periodo_repository_busquedas_insensibles_a_mayusculas(self) -> None:
        nivel = NivelEducativo(nombre="Educación Básica")
        nivel_repository.save(self.db, nivel)

        encontrado = nivel_repository.find_by_nombre(self.db, "  educación básica  ")
        self.assertIsNotNone(encontrado)
        self.assertEqual(encontrado.id_nivel, nivel.id_nivel)
        self.assertIsNone(nivel_repository.find_by_nombre(self.db, "Inexistente"))

        periodo = PeriodoLectivo(
            nombre="2026-2027",
            fecha_inicio=date(2026, 9, 1),
            fecha_fin=date(2027, 6, 30),
        )
        periodo_repository.save(self.db, periodo)

        por_id = periodo_repository.find_by_id_or_nombre(self.db, str(periodo.id_periodo))
        por_nombre = periodo_repository.find_by_id_or_nombre(self.db, "  2026-2027 ")
        inexistente_num = periodo_repository.find_by_id_or_nombre(self.db, "99999")
        inexistente_txt = periodo_repository.find_by_id_or_nombre(self.db, "2099-2100")

        self.assertEqual(por_id.id_periodo, periodo.id_periodo)
        self.assertEqual(por_nombre.id_periodo, periodo.id_periodo)
        self.assertIsNone(inexistente_num)
        self.assertIsNone(inexistente_txt)

    def test_plan_y_asignatura_repository_filtros_busqueda_y_grupos_activos(self) -> None:
        nivel_1 = nivel_repository.save(self.db, NivelEducativo(nombre="Básica"))
        nivel_2 = nivel_repository.save(self.db, NivelEducativo(nombre="Bachillerato"))
        periodo = periodo_repository.save(
            self.db,
            PeriodoLectivo(
                nombre="2026-2027",
                fecha_inicio=date(2026, 9, 1),
                fecha_fin=date(2027, 6, 30),
            ),
        )

        plan_vig = plan_repository.save(
            self.db, PlanEstudio(nombre="Plan 2026", vigente=True, id_nivel=nivel_1.id_nivel)
        )
        plan_old = plan_repository.save(
            self.db, PlanEstudio(nombre="Plan 2020", vigente=False, id_nivel=nivel_2.id_nivel)
        )

        self.assertEqual(len(plan_repository.find_filtered(self.db, id_nivel=nivel_1.id_nivel)), 1)
        self.assertEqual(len(plan_repository.find_filtered(self.db, vigente=False)), 1)
        self.assertEqual(
            plan_repository.find_by_nombre_and_nivel(
                self.db, "plan 2026", nivel_1.id_nivel
            ).id_plan,
            plan_vig.id_plan,
        )

        asig_mat = asignatura_repository.save(
            self.db, Asignatura(codigo="MAT-101", nombre="Matemática Aplicada", id_plan=plan_vig.id_plan)
        )
        asig_his = asignatura_repository.save(
            self.db, Asignatura(codigo="HIS-201", nombre="Historia Universal", id_plan=plan_old.id_plan)
        )

        # Búsqueda por código, nombre parcial, id_nivel, id_plan y find_by_ids
        self.assertEqual(asignatura_repository.find_by_codigo(self.db, "mat-101").id_asignatura, asig_mat.id_asignatura)
        self.assertEqual(asignatura_repository.find_by_ids(self.db, []), [])
        self.assertEqual(len(asignatura_repository.find_by_ids(self.db, [asig_mat.id_asignatura, asig_his.id_asignatura])), 2)

        res_nombre = asignatura_repository.search(self.db, nombre="matemática")
        self.assertEqual([a.codigo for a in res_nombre], ["MAT-101"])

        res_codigo = asignatura_repository.search(self.db, codigo="HIS")
        self.assertEqual([a.codigo for a in res_codigo], ["HIS-201"])

        res_nivel = asignatura_repository.search(self.db, id_nivel=nivel_1.id_nivel)
        self.assertEqual([a.codigo for a in res_nivel], ["MAT-101"])

        res_plan = asignatura_repository.search(self.db, id_plan=plan_old.id_plan)
        self.assertEqual([a.codigo for a in res_plan], ["HIS-201"])

        # Grupo ACTIVO vs INACTIVO (RF-011)
        grupo_activo = grupo_repository.save(
            self.db,
            Grupo(
                nombre="Paralelo A",
                modalidad="PRESENCIAL",
                cupo=20,
                estado="ACTIVO",
                id_periodo=periodo.id_periodo,
                id_nivel=nivel_1.id_nivel,
            ),
        )
        grupo_inactivo = grupo_repository.save(
            self.db,
            Grupo(
                nombre="Paralelo Z",
                modalidad="VIRTUAL",
                cupo=20,
                estado="INACTIVO",
                id_periodo=periodo.id_periodo,
                id_nivel=nivel_2.id_nivel,
            ),
        )
        grupo_asignatura_repository.save(
            self.db, GrupoAsignatura(id_grupo=grupo_activo.id_grupo, id_asignatura=asig_mat.id_asignatura)
        )
        grupo_asignatura_repository.save(
            self.db, GrupoAsignatura(id_grupo=grupo_inactivo.id_grupo, id_asignatura=asig_his.id_asignatura)
        )

        self.assertTrue(asignatura_repository.has_active_grupo(self.db, asig_mat.id_asignatura))
        self.assertFalse(asignatura_repository.has_active_grupo(self.db, asig_his.id_asignatura))
        self.assertTrue(asignatura_repository.has_any_grupo(self.db, asig_his.id_asignatura))

    def test_grupo_docente_espacio_y_calificacion_repositories_consultas_relacionadas(self) -> None:
        datos = _poblar_escenario_horarios(self.db)
        grupo_a = datos["grupo_a"]
        periodo_1 = datos["periodo_1"]
        nivel = datos["nivel"]
        doc_1 = datos["doc_1"]
        aula_101 = datos["aula_101"]
        asig_doc_1 = datos["asig_doc_1"]
        ge_a = datos["ge_a"]

        # GrupoRepository y GrupoAsignaturaRepository
        grupo_full = grupo_repository.find_with_relations(self.db, grupo_a.id_grupo)
        self.assertEqual(grupo_full.periodo.nombre, "2026-2027")
        self.assertEqual(len(grupo_full.asignaturas), 1)
        self.assertEqual(len(grupo_full.espacios), 1)

        filtrados = grupo_repository.find_filtered(
            self.db, id_periodo=periodo_1.id_periodo, id_nivel=nivel.id_nivel, estado="activo"
        )
        self.assertEqual(len(filtrados), 2)

        ga_lista = grupo_asignatura_repository.find_by_grupo(self.db, grupo_a.id_grupo)
        self.assertEqual(len(ga_lista), 1)
        ga_unico = grupo_asignatura_repository.find_by_grupo_and_asignatura(
            self.db, grupo_a.id_grupo, ga_lista[0].id_asignatura
        )
        self.assertEqual(ga_unico.id_grupo_asignatura, ga_lista[0].id_grupo_asignatura)

        # AsignacionDocenteRepository
        self.assertTrue(
            asignacion_docente_repository.is_docente_assigned(
                self.db, doc_1.id_docente, ga_unico.id_grupo_asignatura
            )
        )
        self.assertFalse(
            asignacion_docente_repository.is_docente_assigned(
                self.db, datos["doc_2"].id_docente, ga_unico.id_grupo_asignatura
            )
        )
        asig_full = asignacion_docente_repository.find_with_relations(self.db, asig_doc_1.id_asignacion)
        self.assertEqual(asig_full.grupo_asignatura.grupo.nombre, "1ro A")
        asig_filtradas = asignacion_docente_repository.find_filtered(
            self.db, id_grupo=grupo_a.id_grupo, id_docente=doc_1.id_docente, id_periodo=periodo_1.id_periodo
        )
        self.assertEqual(len(asig_filtradas), 1)

        # EspacioFisicoRepository y GrupoEspacioRepository
        self.assertEqual(espacio_repository.find_by_nombre(self.db, "aula 101").id_espacio, aula_101.id_espacio)
        ge_full = grupo_espacio_repository.find_with_relations(self.db, ge_a.id_grupo_espacio)
        self.assertEqual(ge_full.espacio.nombre, "Aula 101")
        self.assertEqual(
            grupo_espacio_repository.find_by_grupo_and_espacio(
                self.db, grupo_a.id_grupo, aula_101.id_espacio
            ).id_grupo_espacio,
            ge_a.id_grupo_espacio,
        )
        self.assertEqual(
            len(grupo_espacio_repository.find_filtered(self.db, id_grupo=grupo_a.id_grupo, id_espacio=aula_101.id_espacio)),
            1,
        )

        # CalificacionRepository
        est = Estudiante(
            identificacion="1720034066",
            nombres="Carlos",
            apellidos="Pérez",
            fecha_nacimiento=date(2010, 5, 10),
            direccion="Av. Principal",
            contacto="0999999999",
            representante_legal="María Pérez",
        )
        self.db.add(est)
        self.db.flush()

        mat = Matricula(
            fecha=date(2026, 9, 2),
            estado="ACTIVA",
            id_estudiante=est.id_estudiante,
            id_periodo=periodo_1.id_periodo,
            id_nivel=nivel.id_nivel,
            id_grupo=grupo_a.id_grupo,
        )
        self.db.add(mat)
        self.db.flush()

        ma = MatriculaAsignatura(
            id_matricula=mat.id_matricula,
            id_grupo_asignatura=ga_unico.id_grupo_asignatura,
        )
        self.db.add(ma)
        self.db.flush()

        cal = calificacion_repository.save(
            self.db,
            Calificacion(
                id_matricula_asignatura=ma.id_matricula_asignatura,
                componentes={"aporte1": 9.0},
                ponderaciones={},
                nota_final=None,
            ),
        )
        self.assertEqual(
            calificacion_repository.find_by_matricula_asignatura(
                self.db, ma.id_matricula_asignatura
            ).id_calificacion,
            cal.id_calificacion,
        )
        self.assertEqual(calificacion_repository.find_by_matricula_asignatura_ids(self.db, []), [])
        self.assertEqual(
            len(calificacion_repository.find_by_matricula_asignatura_ids(self.db, [ma.id_matricula_asignatura])),
            1,
        )


@pytest.fixture()
def db_horarios_repo():
    """Fixture SQLite en memoria con un horario base LUNES 08:00-10:00."""
    db = _crear_db_memoria()
    datos = _poblar_escenario_horarios(db)
    try:
        yield db, datos
    finally:
        db.close()


@pytest.mark.parametrize(
    "dia,hora_inicio,hora_fin,mismo_periodo,espera_conflicto",
    [
        ("LUNES", time(8, 0), time(10, 0), True, True),    # coincidencia exacta
        ("LUNES", time(7, 30), time(8, 30), True, True),   # solapamiento por izquierda
        ("LUNES", time(9, 30), time(10, 30), True, True),  # solapamiento por derecha
        ("LUNES", time(8, 30), time(9, 30), True, True),   # contenido dentro del bloque
        ("LUNES", time(7, 0), time(11, 0), True, True),    # envuelve al bloque completo
        ("LUNES", time(10, 0), time(12, 0), True, False),  # contiguo posterior (límite)
        ("LUNES", time(6, 0), time(8, 0), True, False),    # contiguo anterior (límite)
        ("MARTES", time(8, 0), time(10, 0), True, False),  # otro día
        ("LUNES", time(8, 0), time(10, 0), False, False),  # otro periodo lectivo
    ],
)
def test_horario_repository_find_docente_conflict_casos_y_limites(
    db_horarios_repo,
    dia: str,
    hora_inicio: time,
    hora_fin: time,
    mismo_periodo: bool,
    espera_conflicto: bool,
) -> None:
    """Verifica la detección exacta de solapamiento horario para docente (DA-02)."""
    db, datos = db_horarios_repo
    id_periodo = (
        datos["periodo_1"].id_periodo if mismo_periodo else datos["periodo_2"].id_periodo
    )

    conflicto = horario_repository.find_docente_conflict(
        db,
        id_docente=datos["doc_1"].id_docente,
        id_periodo=id_periodo,
        dia=dia,
        hora_inicio=hora_inicio,
        hora_fin=hora_fin,
    )

    if espera_conflicto:
        assert conflicto is not None
        assert conflicto.id_horario == datos["horario_base"].id_horario
    else:
        assert conflicto is None


def test_horario_repository_conflictos_grupo_espacio_y_exclude_id(db_horarios_repo) -> None:
    """Verifica detección de cruces por grupo y espacio, incluyendo exclusión por ID."""
    db, datos = db_horarios_repo
    id_periodo = datos["periodo_1"].id_periodo
    id_base = datos["horario_base"].id_horario

    # Cruce de grupo detectado y excluido al actualizar el mismo registro
    assert horario_repository.find_grupo_conflict(
        db, datos["grupo_a"].id_grupo, id_periodo, "LUNES", time(9, 0), time(11, 0)
    ).id_horario == id_base
    assert (
        horario_repository.find_grupo_conflict(
            db,
            datos["grupo_a"].id_grupo,
            id_periodo,
            "LUNES",
            time(9, 0),
            time(11, 0),
            exclude_horario_id=id_base,
        )
        is None
    )
    assert (
        horario_repository.find_grupo_conflict(
            db, datos["grupo_a"].id_grupo, id_periodo, "LUNES", time(10, 0), time(11, 0)
        )
        is None
    )

    # Cruce de espacio detectado y excluido al actualizar el mismo registro
    assert horario_repository.find_espacio_conflict(
        db, datos["aula_101"].id_espacio, id_periodo, "LUNES", time(8, 30), time(9, 30)
    ).id_horario == id_base
    assert (
        horario_repository.find_espacio_conflict(
            db,
            datos["aula_101"].id_espacio,
            id_periodo,
            "LUNES",
            time(8, 30),
            time(9, 30),
            exclude_horario_id=id_base,
        )
        is None
    )
    assert (
        horario_repository.find_docente_conflict(
            db,
            datos["doc_1"].id_docente,
            id_periodo,
            "LUNES",
            time(8, 30),
            time(9, 30),
            exclude_horario_id=id_base,
        )
        is None
    )


def test_horario_repository_find_with_relations_y_find_filtered(db_horarios_repo) -> None:
    """Verifica carga de relaciones y filtros combinados de HorarioRepository."""
    db, datos = db_horarios_repo
    id_base = datos["horario_base"].id_horario

    detalle = horario_repository.find_with_relations(db, id_base)
    assert detalle is not None
    assert detalle.asignacion.grupo_asignatura.asignatura.codigo == "MAT-101"
    assert detalle.grupo_espacio.espacio.nombre == "Aula 101"

    resultados = horario_repository.find_filtered(
        db,
        id_periodo=datos["periodo_1"].id_periodo,
        id_grupo=datos["grupo_a"].id_grupo,
        id_docente=datos["doc_1"].id_docente,
        id_espacio=datos["aula_101"].id_espacio,
        dia="lunes",
    )
    assert len(resultados) == 1
    assert resultados[0].id_horario == id_base

    sin_resultados = horario_repository.find_filtered(db, dia="VIERNES")
    assert sin_resultados == []
