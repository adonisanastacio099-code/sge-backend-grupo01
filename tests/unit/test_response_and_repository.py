"""Pruebas unitarias para response_rest, database y CrudRepository (mock + SQLite memoria)."""

from datetime import date
from unittest.mock import MagicMock, patch

from app.config import database
from app.model.config_models import (
    CuentaContable,
    Docente,
    Estudiante,
    ParametroGeneral,
    Perfil,
    Permiso,
    Usuario,
)
from app.repository.base_repository import CrudRepository
from app.repository.config_repository import (
    CuentaContableRepository,
    DocenteRepository,
    EstudianteRepository,
    ParametroGeneralRepository,
    PerfilRepository,
    PermisoRepository,
    UsuarioRepository,
)
from app.response.response_rest import (
    ErrorRest,
    ResponseRest,
    SGEException,
    error_response,
    ok_response,
)


# ======================================================================
# 1. ResponseRest, ErrorRest, SGEException y helpers
# ======================================================================
def test_ok_response_construye_estructura_estandar_figura_1() -> None:
    respuesta = ok_response([{"id": 1, "nombre": "Administrador"}])
    assert respuesta == {"data": [{"id": 1, "nombre": "Administrador"}], "errors": []}


def test_error_response_construye_estructura_con_codigo_mensaje_y_campo() -> None:
    respuesta = error_response(409, "Código duplicado", "codigo")
    assert respuesta["data"] is None
    assert len(respuesta["errors"]) == 1
    assert respuesta["errors"][0] == {
        "codigo": 409,
        "mensaje": "Código duplicado",
        "campo": "codigo",
    }


def test_sge_exception_almacena_atributos_y_mensaje_base() -> None:
    exc = SGEException(status_code=403, codigo=403, mensaje="Sin permisos", campo="perfil")
    assert exc.status_code == 403
    assert exc.codigo == 403
    assert exc.mensaje == "Sin permisos"
    assert exc.campo == "perfil"
    assert str(exc) == "Sin permisos"


def test_response_rest_pydantic_serializa_datos_y_errores() -> None:
    err = ErrorRest(codigo=400, mensaje="Dato inválido", campo="correo")
    modelo = ResponseRest[dict](data=None, errors=[err])
    dumped = modelo.model_dump()
    assert dumped["data"] is None
    assert dumped["errors"][0]["codigo"] == 400
    assert dumped["errors"][0]["campo"] == "correo"


# ======================================================================
# 2. get_db en app/config/database.py
# ======================================================================
def test_get_db_entrega_sesion_y_cierra_al_finalizar() -> None:
    sesion_mock = MagicMock()
    with patch.object(database, "SessionLocal", return_value=sesion_mock):
        gen = database.get_db()
        obtenida = next(gen)
        assert obtenida is sesion_mock
        try:
            next(gen)
        except StopIteration:
            pass
    sesion_mock.close.assert_called_once()


# ======================================================================
# 3. CrudRepository con mock de Session (unittest.mock)
# ======================================================================
def test_crud_repository_save_con_commit_agrega_confirma_y_refresca(mock_db) -> None:
    repo = CrudRepository(Perfil)
    entidad = Perfil(nombre="Administrador", descripcion="Acceso total")

    guardada = repo.save(mock_db, entidad, commit=True)

    assert guardada is entidad
    mock_db.add.assert_called_once_with(entidad)
    mock_db.commit.assert_called_once()
    mock_db.refresh.assert_called_once_with(entidad)
    mock_db.flush.assert_not_called()


def test_crud_repository_save_sin_commit_ejecuta_flush_para_transaccion_atomica(mock_db) -> None:
    repo = CrudRepository(Perfil)
    entidad = Perfil(nombre="Docente")

    repo.save(mock_db, entidad, commit=False)

    mock_db.add.assert_called_once_with(entidad)
    mock_db.flush.assert_called_once()
    mock_db.commit.assert_not_called()
    mock_db.refresh.assert_not_called()


def test_crud_repository_find_by_id_y_exists_by_id_delegan_a_session_get(mock_db) -> None:
    repo = CrudRepository(Perfil)
    perfil = Perfil(id_perfil=10, nombre="Director")
    mock_db.get.return_value = perfil

    assert repo.find_by_id(mock_db, 10) is perfil
    assert repo.exists_by_id(mock_db, 10) is True

    mock_db.get.return_value = None
    assert repo.exists_by_id(mock_db, 999) is False


def test_crud_repository_delete_by_id_inexistente_retorna_false_sin_borrar(mock_db) -> None:
    repo = CrudRepository(Perfil)
    mock_db.get.return_value = None

    eliminado = repo.delete_by_id(mock_db, 404)

    assert eliminado is False
    mock_db.delete.assert_not_called()
    mock_db.commit.assert_not_called()


def test_crud_repository_delete_by_id_existente_elimina_y_retorna_true(mock_db) -> None:
    repo = CrudRepository(Perfil)
    perfil = Perfil(id_perfil=3, nombre="Temporal")
    mock_db.get.return_value = perfil

    eliminado = repo.delete_by_id(mock_db, 3, commit=True)

    assert eliminado is True
    mock_db.delete.assert_called_once_with(perfil)
    mock_db.commit.assert_called_once()


def test_crud_repository_delete_sin_commit_hace_flush(mock_db) -> None:
    repo = CrudRepository(Perfil)
    perfil = Perfil(id_perfil=4, nombre="Temporal2")

    repo.delete(mock_db, perfil, commit=False)

    mock_db.delete.assert_called_once_with(perfil)
    mock_db.flush.assert_called_once()
    mock_db.commit.assert_not_called()


def test_crud_repository_count_y_find_all_consultan_modelo(mock_db) -> None:
    repo = CrudRepository(Perfil)
    mock_db.query.return_value.count.return_value = 5
    mock_db.query.return_value.all.return_value = [Perfil(nombre="A"), Perfil(nombre="B")]

    assert repo.count(mock_db) == 5
    assert len(repo.find_all(mock_db)) == 2


# ======================================================================
# 4. Repositorios de Configuración con SQLite en memoria (db_memoria)
# ======================================================================
def test_config_repositories_busquedas_insensibles_a_mayusculas(db_memoria) -> None:
    perfil_repo = PerfilRepository()
    permiso_repo = PermisoRepository()
    usuario_repo = UsuarioRepository()
    estudiante_repo = EstudianteRepository()
    docente_repo = DocenteRepository()
    param_repo = ParametroGeneralRepository()
    cuenta_repo = CuentaContableRepository()

    perm = permiso_repo.save(db_memoria, Permiso(nombre="ver_reportes", descripcion="Ver"))
    perfil = perfil_repo.save(db_memoria, Perfil(nombre="Administrador", permisos=[perm]))
    assert perfil_repo.find_by_nombre(db_memoria, "administrador").id_perfil == perfil.id_perfil
    assert len(permiso_repo.find_by_ids(db_memoria, [perm.id_permiso])) == 1
    assert permiso_repo.find_by_ids(db_memoria, []) == []

    usuario = usuario_repo.save(
        db_memoria,
        Usuario(
            nombres="Adonis Ariel",
            apellidos="Anastasio Montalván",
            correo="adonis@ups.edu.ec",
            nombre_usuario="AdonisAdmin",
            hash_contrasena="hash",
            estado="ACTIVO",
            id_perfil=perfil.id_perfil,
        ),
    )
    assert usuario_repo.find_by_nombre_usuario(db_memoria, "adonisadmin").id_usuario == usuario.id_usuario
    assert len(usuario_repo.search(db_memoria, q="anastasio", estado="activo", id_perfil=perfil.id_perfil)) == 1

    est = estudiante_repo.save(
        db_memoria,
        Estudiante(
            identificacion="1710034065",
            nombres="Mateo",
            apellidos="Pérez",
            fecha_nacimiento=date(2012, 5, 14),
            direccion="Quito",
            contacto="0991112223",
            representante_legal="Carlos Pérez",
        ),
    )
    assert estudiante_repo.find_by_identificacion(db_memoria, "1710034065").id_estudiante == est.id_estudiante
    assert len(estudiante_repo.search(db_memoria, q="pér")) == 1

    doc = docente_repo.save(
        db_memoria,
        Docente(
            identificacion="0912345675",
            nombres="María",
            apellidos="López",
            contacto="0981112223",
            formacion_academica="Mgtr.",
            especialidad="Matemáticas",
            estado="ACTIVO",
            id_usuario=usuario.id_usuario,
        ),
    )
    assert docente_repo.find_by_id_usuario(db_memoria, usuario.id_usuario).id_docente == doc.id_docente
    assert len(docente_repo.search(db_memoria, q="lópez", especialidad="mate", estado="ACTIVO")) == 1

    param_repo.save(db_memoria, ParametroGeneral(clave="ESCALA_MAX", valor="10"))
    assert param_repo.find_by_clave(db_memoria, "escala_max").valor == "10"

    cuenta_repo.save(
        db_memoria,
        CuentaContable(codigo="1.1.01", nombre="Caja General", clasificacion="ACTIVO"),
    )
    assert len(cuenta_repo.search(db_memoria, q="caja", clasificacion="activo")) == 1
