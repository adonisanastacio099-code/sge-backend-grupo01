"""Pruebas unitarias de ConfigService (RF-001..RF-009) aislando repositorios con unittest.mock."""

from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.config.security import decode_access_token, hash_password, verify_password
from app.model.config_models import (
    CuentaContable,
    Docente,
    Estudiante,
    ParametroGeneral,
    Perfil,
    Permiso,
    Usuario,
)
from app.response.response_rest import SGEException
from app.service.config_service import ConfigService


def _build_usuario(
    id_usuario: int = 1,
    nombre_usuario: str = "admin",
    password_plain: str = "Admin123*",
    estado: str = "ACTIVO",
    perfil_nombre: str = "Administrador",
) -> SimpleNamespace:
    perm = SimpleNamespace(id_permiso=1, nombre="gestion_total", descripcion="Control total")
    perfil = SimpleNamespace(
        id_perfil=1,
        nombre=perfil_nombre,
        descripcion="Perfil base",
        permisos=[perm],
    )
    return SimpleNamespace(
        id_usuario=id_usuario,
        nombres="Adonis",
        apellidos="Anastasio",
        correo="adonis@ups.edu.ec",
        nombre_usuario=nombre_usuario,
        hash_contrasena=hash_password(password_plain),
        estado=estado,
        fecha_modificacion=datetime.now(timezone.utc),
        id_perfil=1,
        perfil=perfil,
    )


# ======================================================================
# 1. Autenticación (Login)
# ======================================================================
def test_login_credenciales_validas_genera_jwt_y_retorna_usuario(mock_db) -> None:
    svc = ConfigService()
    usuario = _build_usuario(password_plain="Admin123*")

    with patch.object(svc.usuario_repo, "find_by_nombre_usuario", return_value=usuario):
        res = svc.login(mock_db, "admin", "Admin123*")

    assert res["token_type"] == "bearer"
    assert res["usuario"]["nombre_usuario"] == "admin"
    assert res["usuario"]["perfil"]["nombre"] == "Administrador"
    claims = decode_access_token(res["access_token"])
    assert claims["id_usuario"] == 1
    assert claims["perfil"] == "Administrador"


def test_login_contrasena_incorrecta_lanza_401(mock_db) -> None:
    svc = ConfigService()
    usuario = _build_usuario(password_plain="Admin123*")

    with patch.object(svc.usuario_repo, "find_by_nombre_usuario", return_value=usuario):
        with pytest.raises(SGEException) as exc_info:
            svc.login(mock_db, "admin", "ClaveEquivocada")

    assert exc_info.value.status_code == 401
    assert exc_info.value.campo == "credenciales"


def test_login_usuario_inactivo_lanza_401(mock_db) -> None:
    svc = ConfigService()
    usuario = _build_usuario(password_plain="Admin123*", estado="INACTIVO")

    with patch.object(svc.usuario_repo, "find_by_nombre_usuario", return_value=usuario):
        with pytest.raises(SGEException) as exc_info:
            svc.login(mock_db, "admin", "Admin123*")

    assert exc_info.value.status_code == 401


def test_login_usuario_inexistente_lanza_401(mock_db) -> None:
    svc = ConfigService()
    with patch.object(svc.usuario_repo, "find_by_nombre_usuario", return_value=None):
        with pytest.raises(SGEException) as exc_info:
            svc.login(mock_db, "fantasma", "Admin123*")

    assert exc_info.value.status_code == 401


# ======================================================================
# 2. RF-001 y RF-002: Usuarios
# ======================================================================
def test_crear_usuario_valido_hashea_contrasena_y_persiste(mock_db) -> None:
    svc = ConfigService()
    perfil = Perfil(id_perfil=1, nombre="Administrador", descripcion="", permisos=[])
    guardado_ref = {}

    def _fake_save(db, entidad, commit=True):
        entidad.id_usuario = 15
        entidad.perfil = perfil
        guardado_ref["entidad"] = entidad
        return entidad

    with (
        patch.object(svc.usuario_repo, "find_by_nombre_usuario", return_value=None),
        patch.object(svc.perfil_repo, "find_by_id_with_permisos", return_value=perfil),
        patch.object(svc.usuario_repo, "save", side_effect=_fake_save),
        patch.object(svc.usuario_repo, "find_by_id_with_perfil", side_effect=lambda db, uid: guardado_ref["entidad"]),
    ):
        creado = svc.crear_usuario(
            mock_db,
            nombres="Adonis",
            apellidos="Anastasio",
            correo="ADONIS@UPS.EDU.EC",
            nombre_usuario="aanastasio",
            contrasena="Password2027",
            id_perfil=1,
        )

    assert creado["id_usuario"] == 15
    assert creado["correo"] == "adonis@ups.edu.ec"
    assert creado["estado"] == "ACTIVO"
    assert guardado_ref["entidad"].hash_contrasena != "Password2027"
    assert verify_password("Password2027", guardado_ref["entidad"].hash_contrasena) is True


def test_crear_usuario_correo_invalido_lanza_400(mock_db) -> None:
    svc = ConfigService()
    with pytest.raises(SGEException) as exc_info:
        svc.crear_usuario(
            mock_db,
            nombres="Adonis",
            apellidos="Anastasio",
            correo="correo-invalido",
            nombre_usuario="aanastasio",
            contrasena="Password2027",
            id_perfil=1,
        )
    assert exc_info.value.status_code == 400
    assert exc_info.value.campo == "correo"


def test_crear_usuario_contrasena_corta_lanza_400(mock_db) -> None:
    svc = ConfigService()
    with pytest.raises(SGEException) as exc_info:
        svc.crear_usuario(
            mock_db,
            nombres="Adonis",
            apellidos="Anastasio",
            correo="adonis@ups.edu.ec",
            nombre_usuario="aanastasio",
            contrasena="123",
            id_perfil=1,
        )
    assert exc_info.value.status_code == 400
    assert exc_info.value.campo == "contrasena"


def test_crear_usuario_nombre_usuario_duplicado_lanza_409(mock_db) -> None:
    svc = ConfigService()
    with patch.object(svc.usuario_repo, "find_by_nombre_usuario", return_value=_build_usuario()):
        with pytest.raises(SGEException) as exc_info:
            svc.crear_usuario(
                mock_db,
                nombres="Otro",
                apellidos="Usuario",
                correo="otro@ups.edu.ec",
                nombre_usuario="admin",
                contrasena="Password2027",
                id_perfil=1,
            )
    assert exc_info.value.status_code == 409
    assert exc_info.value.campo == "nombre_usuario"


def test_crear_usuario_perfil_inexistente_lanza_404(mock_db) -> None:
    svc = ConfigService()
    with (
        patch.object(svc.usuario_repo, "find_by_nombre_usuario", return_value=None),
        patch.object(svc.perfil_repo, "find_by_id_with_permisos", return_value=None),
    ):
        with pytest.raises(SGEException) as exc_info:
            svc.crear_usuario(
                mock_db,
                nombres="Otro",
                apellidos="Usuario",
                correo="otro@ups.edu.ec",
                nombre_usuario="nuevo",
                contrasena="Password2027",
                id_perfil=99,
            )
    assert exc_info.value.status_code == 404
    assert exc_info.value.campo == "id_perfil"


def test_buscar_usuarios_menos_de_3_caracteres_lanza_400_rf002(mock_db) -> None:
    svc = ConfigService()
    with pytest.raises(SGEException) as exc_info:
        svc.buscar_usuarios(mock_db, q="ab")

    assert exc_info.value.status_code == 400
    assert exc_info.value.campo == "q"


def test_buscar_usuarios_criterio_valido_retorna_lista(mock_db) -> None:
    svc = ConfigService()
    usuario = _build_usuario()
    with patch.object(svc.usuario_repo, "search", return_value=[usuario]) as mock_search:
        res = svc.buscar_usuarios(mock_db, q="adm", estado="activo")

    assert len(res) == 1
    assert res[0]["nombre_usuario"] == "admin"
    mock_search.assert_called_once_with(mock_db, q="adm", estado="ACTIVO", id_perfil=None)


def test_actualizar_usuario_actualiza_fecha_modificacion_y_contrasena(mock_db) -> None:
    svc = ConfigService()
    fecha_anterior = datetime(2025, 1, 1, tzinfo=timezone.utc)
    usuario = _build_usuario()
    usuario.fecha_modificacion = fecha_anterior

    with (
        patch.object(svc.usuario_repo, "find_by_id_with_perfil", return_value=usuario),
        patch.object(svc.usuario_repo, "find_by_nombre_usuario", return_value=None),
        patch.object(svc.perfil_repo, "find_by_id", return_value=SimpleNamespace(id_perfil=2)),
        patch.object(svc.usuario_repo, "save", return_value=usuario),
    ):
        actualizado = svc.actualizar_usuario(
            mock_db,
            1,
            nombres="Adonis Actualizado",
            correo="nuevo@ups.edu.ec",
            nombre_usuario="adonis2",
            contrasena="NuevaClave2027",
            estado="inactivo",
            id_perfil=2,
        )

    assert actualizado["nombres"] == "Adonis Actualizado"
    assert actualizado["estado"] == "INACTIVO"
    assert usuario.fecha_modificacion > fecha_anterior
    assert verify_password("NuevaClave2027", usuario.hash_contrasena) is True


def test_obtener_y_actualizar_usuario_inexistente_lanzan_404(mock_db) -> None:
    svc = ConfigService()
    with patch.object(svc.usuario_repo, "find_by_id_with_perfil", return_value=None):
        with pytest.raises(SGEException) as exc_get:
            svc.obtener_usuario(mock_db, 777)
        with pytest.raises(SGEException) as exc_upd:
            svc.actualizar_usuario(mock_db, 777, nombres="X")

    assert exc_get.value.status_code == 404
    assert exc_upd.value.status_code == 404


# ======================================================================
# 3. RF-003: Perfiles y Permisos
# ======================================================================
def test_crear_perfil_duplicado_lanza_409(mock_db) -> None:
    svc = ConfigService()
    with patch.object(svc.perfil_repo, "find_by_nombre", return_value=SimpleNamespace(id_perfil=1)):
        with pytest.raises(SGEException) as exc_info:
            svc.crear_perfil(mock_db, nombre="Administrador")
    assert exc_info.value.status_code == 409


def test_asignar_permisos_a_perfil_con_id_faltante_lanza_404(mock_db) -> None:
    svc = ConfigService()
    perfil = SimpleNamespace(id_perfil=1, nombre="Docente", descripcion="", permisos=[])
    perm_1 = SimpleNamespace(id_permiso=1, nombre="ver_notas", descripcion="")

    with (
        patch.object(svc.perfil_repo, "find_by_id_with_permisos", return_value=perfil),
        patch.object(svc.permiso_repo, "find_by_ids", return_value=[perm_1]),
    ):
        with pytest.raises(SGEException) as exc_info:
            svc.asignar_permisos_a_perfil(mock_db, 1, [1, 99])

    assert exc_info.value.status_code == 404
    assert exc_info.value.campo == "permiso_ids"


def test_asignar_permisos_a_perfil_exitoso_actualiza_lista(mock_db) -> None:
    svc = ConfigService()
    perfil = SimpleNamespace(id_perfil=2, nombre="Docente", descripcion="Rol docente", permisos=[])
    perm_1 = SimpleNamespace(id_permiso=1, nombre="registrar_calificaciones", descripcion="")
    perm_2 = SimpleNamespace(id_permiso=2, nombre="ver_horarios", descripcion="")

    with (
        patch.object(svc.perfil_repo, "find_by_id_with_permisos", return_value=perfil),
        patch.object(svc.permiso_repo, "find_by_ids", return_value=[perm_1, perm_2]),
        patch.object(svc.perfil_repo, "save", return_value=perfil),
    ):
        res = svc.asignar_permisos_a_perfil(mock_db, 2, [1, 2, 1])

    assert [p["id_permiso"] for p in res["permisos"]] == [1, 2]


def test_crear_permiso_duplicado_lanza_409(mock_db) -> None:
    svc = ConfigService()
    with patch.object(svc.permiso_repo, "find_by_nombre", return_value=SimpleNamespace(id_permiso=1)):
        with pytest.raises(SGEException) as exc_info:
            svc.crear_permiso(mock_db, nombre="ver_reportes")
    assert exc_info.value.status_code == 409


# ======================================================================
# 4. RF-004: Plan de Cuentas Contables Jerárquico
# ======================================================================
def test_crear_cuenta_codigo_no_jerarquico_lanza_400(mock_db) -> None:
    svc = ConfigService()
    with pytest.raises(SGEException) as exc_info:
        svc.crear_cuenta(mock_db, codigo="1..01", nombre="Caja", clasificacion="ACTIVO")
    assert exc_info.value.status_code == 400
    assert exc_info.value.campo == "codigo"


def test_crear_cuenta_codigo_duplicado_lanza_409(mock_db) -> None:
    svc = ConfigService()
    with patch.object(svc.cuenta_repo, "find_by_codigo", return_value=SimpleNamespace(id_cuenta=1)):
        with pytest.raises(SGEException) as exc_info:
            svc.crear_cuenta(mock_db, codigo="1.1.01", nombre="Caja", clasificacion="ACTIVO")
    assert exc_info.value.status_code == 409
    assert exc_info.value.campo == "codigo"


def test_crear_cuenta_padre_inexistente_lanza_404(mock_db) -> None:
    svc = ConfigService()
    with (
        patch.object(svc.cuenta_repo, "find_by_codigo", return_value=None),
        patch.object(svc.cuenta_repo, "find_by_id", return_value=None),
    ):
        with pytest.raises(SGEException) as exc_info:
            svc.crear_cuenta(
                mock_db,
                codigo="1.1.01",
                nombre="Caja",
                clasificacion="ACTIVO",
                id_cuenta_padre=55,
            )
    assert exc_info.value.status_code == 404
    assert exc_info.value.campo == "id_cuenta_padre"


def test_actualizar_cuenta_auto_padre_y_ciclo_jerarquico_lanzan_400(mock_db) -> None:
    svc = ConfigService()
    c1 = CuentaContable(id_cuenta=1, codigo="1", nombre="Activos", clasificacion="ACTIVO", id_cuenta_padre=None)
    c2 = CuentaContable(id_cuenta=2, codigo="1.1", nombre="Corriente", clasificacion="ACTIVO", id_cuenta_padre=1)
    cuentas = {1: c1, 2: c2}

    with patch.object(svc.cuenta_repo, "find_by_id", side_effect=lambda db, cid: cuentas.get(cid)):
        # Auto-padre
        with pytest.raises(SGEException) as exc_self:
            svc.actualizar_cuenta(mock_db, 1, id_cuenta_padre=1, actualizar_padre=True)
        assert exc_self.value.status_code == 400

        # Ciclo: hacer que c1 tenga como padre a su hijo c2
        with pytest.raises(SGEException) as exc_cycle:
            svc.actualizar_cuenta(mock_db, 1, id_cuenta_padre=2, actualizar_padre=True)
        assert exc_cycle.value.status_code == 400
        assert "circular" in exc_cycle.value.mensaje.lower()


# ======================================================================
# 5. RF-005: Parámetros Generales
# ======================================================================
def test_crear_parametro_valor_vacio_lanza_400(mock_db) -> None:
    svc = ConfigService()
    with pytest.raises(SGEException) as exc_info:
        svc.crear_parametro(mock_db, clave="ESCALA_MAX", valor="   ")
    assert exc_info.value.status_code == 400
    assert exc_info.value.campo == "valor"


def test_crear_parametro_clave_duplicada_lanza_409(mock_db) -> None:
    svc = ConfigService()
    with patch.object(
        svc.parametro_repo,
        "find_by_clave",
        return_value=ParametroGeneral(id_parametro_general=1, clave="ESCALA_MAX", valor="10"),
    ):
        with pytest.raises(SGEException) as exc_info:
            svc.crear_parametro(mock_db, clave="escala_max", valor="20")
    assert exc_info.value.status_code == 409


def test_upsert_parametro_actualiza_existente_y_crea_nuevo(mock_db) -> None:
    svc = ConfigService()
    existente = ParametroGeneral(id_parametro_general=3, clave="ESCALA_MAX", valor="10")

    with (
        patch.object(svc.parametro_repo, "find_by_clave", return_value=existente),
        patch.object(svc.parametro_repo, "save", return_value=existente) as mock_save,
    ):
        actualizado = svc.upsert_parametro_por_clave(mock_db, "escala_max", "20")
    assert actualizado["valor"] == "20"
    mock_save.assert_called_once()

    def _save_new(db, entity, commit=True):
        entity.id_parametro_general = 4
        return entity

    with (
        patch.object(svc.parametro_repo, "find_by_clave", return_value=None),
        patch.object(svc.parametro_repo, "save", side_effect=_save_new),
    ):
        creado = svc.upsert_parametro_por_clave(mock_db, "iva_porcentaje", "15")
    assert creado["clave"] == "IVA_PORCENTAJE"
    assert creado["valor"] == "15"


# ======================================================================
# 6. RF-006 y RF-007: Estudiantes
# ======================================================================
def test_crear_estudiante_cedula_invalida_lanza_400_da02(mock_db) -> None:
    svc = ConfigService()
    with pytest.raises(SGEException) as exc_info:
        svc.crear_estudiante(
            mock_db,
            identificacion="1710034064",
            nombres="Mateo",
            apellidos="Pérez",
            fecha_nacimiento=date(2012, 5, 14),
            direccion="Quito",
            contacto="0991234567",
            representante_legal="Carlos Pérez",
        )
    assert exc_info.value.status_code == 400
    assert exc_info.value.campo == "identificacion"


def test_crear_estudiante_fecha_futura_lanza_400(mock_db) -> None:
    svc = ConfigService()
    manana = date.today() + timedelta(days=1)
    with pytest.raises(SGEException) as exc_info:
        svc.crear_estudiante(
            mock_db,
            identificacion="1710034065",
            nombres="Mateo",
            apellidos="Pérez",
            fecha_nacimiento=manana,
            direccion="Quito",
            contacto="0991234567",
            representante_legal="Carlos Pérez",
        )
    assert exc_info.value.status_code == 400
    assert exc_info.value.campo == "fecha_nacimiento"


def test_crear_estudiante_cedula_duplicada_lanza_409_con_referencia_a_id(mock_db) -> None:
    svc = ConfigService()
    existente = Estudiante(id_estudiante=42, identificacion="1710034065")
    with patch.object(svc.estudiante_repo, "find_by_identificacion", return_value=existente):
        with pytest.raises(SGEException) as exc_info:
            svc.crear_estudiante(
                mock_db,
                identificacion="1710034065",
                nombres="Mateo",
                apellidos="Pérez",
                fecha_nacimiento=date(2012, 5, 14),
                direccion="Quito",
                contacto="0991234567",
                representante_legal="Carlos Pérez",
            )
    assert exc_info.value.status_code == 409
    assert "ID: 42" in exc_info.value.mensaje


def test_buscar_estudiantes_con_q_menor_a_3_caracteres_lanza_400_rf007(mock_db) -> None:
    svc = ConfigService()
    with pytest.raises(SGEException) as exc_info:
        svc.buscar_estudiantes(mock_db, q="Ma")
    assert exc_info.value.status_code == 400
    assert exc_info.value.campo == "q"


def test_obtener_estudiante_por_identificacion_inexistente_lanza_404(mock_db) -> None:
    svc = ConfigService()
    with patch.object(svc.estudiante_repo, "find_by_identificacion", return_value=None):
        with pytest.raises(SGEException) as exc_info:
            svc.obtener_estudiante_por_identificacion(mock_db, "1710034065")
    assert exc_info.value.status_code == 404


# ======================================================================
# 7. RF-008 y RF-009: Docentes
# ======================================================================
def test_crear_docente_cedula_invalida_lanza_400(mock_db) -> None:
    svc = ConfigService()
    with pytest.raises(SGEException) as exc_info:
        svc.crear_docente(
            mock_db,
            identificacion="1799999999",
            nombres="María",
            apellidos="López",
            contacto="0987654321",
            formacion_academica="Licenciada",
            especialidad="Física",
        )
    assert exc_info.value.status_code == 400
    assert exc_info.value.campo == "identificacion"


def test_crear_docente_duplicado_lanza_409(mock_db) -> None:
    svc = ConfigService()
    existente = Docente(id_docente=8, identificacion="0912345675")
    with patch.object(svc.docente_repo, "find_by_identificacion", return_value=existente):
        with pytest.raises(SGEException) as exc_info:
            svc.crear_docente(
                mock_db,
                identificacion="0912345675",
                nombres="María",
                apellidos="López",
                contacto="0987654321",
                formacion_academica="Licenciada",
                especialidad="Física",
            )
    assert exc_info.value.status_code == 409
    assert "ID: 8" in exc_info.value.mensaje


def test_crear_docente_usuario_inexistente_o_ya_vinculado_lanza_error(mock_db) -> None:
    svc = ConfigService()

    # Usuario inexistente -> 404
    with (
        patch.object(svc.docente_repo, "find_by_identificacion", return_value=None),
        patch.object(svc.usuario_repo, "find_by_id", return_value=None),
    ):
        with pytest.raises(SGEException) as exc_404:
            svc.crear_docente(
                mock_db,
                identificacion="0912345675",
                nombres="María",
                apellidos="López",
                contacto="0987654321",
                formacion_academica="Licenciada",
                especialidad="Física",
                id_usuario=50,
            )
    assert exc_404.value.status_code == 404

    # Usuario ya vinculado a otro docente -> 409
    with (
        patch.object(svc.docente_repo, "find_by_identificacion", return_value=None),
        patch.object(svc.usuario_repo, "find_by_id", return_value=SimpleNamespace(id_usuario=5)),
        patch.object(svc.docente_repo, "find_by_id_usuario", return_value=SimpleNamespace(id_docente=9)),
    ):
        with pytest.raises(SGEException) as exc_409:
            svc.crear_docente(
                mock_db,
                identificacion="0912345675",
                nombres="María",
                apellidos="López",
                contacto="0987654321",
                formacion_academica="Licenciada",
                especialidad="Física",
                id_usuario=5,
            )
    assert exc_409.value.status_code == 409
    assert exc_409.value.campo == "id_usuario"


def test_crear_y_actualizar_docente_valido_retorna_datos_serializados(mock_db) -> None:
    svc = ConfigService()

    def _save_doc(db, entity, commit=True):
        entity.id_docente = 12
        return entity

    with (
        patch.object(svc.docente_repo, "find_by_identificacion", return_value=None),
        patch.object(svc.usuario_repo, "find_by_id", return_value=SimpleNamespace(id_usuario=5)),
        patch.object(svc.docente_repo, "find_by_id_usuario", return_value=None),
        patch.object(svc.docente_repo, "save", side_effect=_save_doc),
    ):
        creado = svc.crear_docente(
            mock_db,
            identificacion="0912345675",
            nombres="María",
            apellidos="López",
            contacto="0987654321",
            formacion_academica="Magíster",
            especialidad="Matemáticas",
            estado="activo",
            id_usuario=5,
        )

    assert creado["id_docente"] == 12
    assert creado["estado"] == "ACTIVO"
    assert creado["id_usuario"] == 5

    docente_obj = Docente(
        id_docente=12,
        identificacion="0912345675",
        nombres="María",
        apellidos="López",
        contacto="0987654321",
        formacion_academica="Magíster",
        especialidad="Matemáticas",
        estado="ACTIVO",
        id_usuario=5,
    )
    with (
        patch.object(svc.docente_repo, "find_by_id", return_value=docente_obj),
        patch.object(svc.docente_repo, "save", return_value=docente_obj),
    ):
        actualizado = svc.actualizar_docente(
            mock_db,
            12,
            especialidad="Matemáticas Avanzadas",
            estado="inactivo",
        )

    assert actualizado["especialidad"] == "Matemáticas Avanzadas"
    assert actualizado["estado"] == "INACTIVO"


# ======================================================================
# 8. Cobertura completa de rutas válidas, listados y actualizaciones (RF-001..RF-009)
# ======================================================================
def test_crear_usuario_estado_invalido_lanza_400(mock_db) -> None:
    svc = ConfigService()
    with (
        patch.object(svc.usuario_repo, "find_by_nombre_usuario", return_value=None),
        patch.object(
            svc.perfil_repo,
            "find_by_id_with_permisos",
            return_value=Perfil(id_perfil=1, nombre="Administrador"),
        ),
    ):
        with pytest.raises(SGEException) as exc_info:
            svc.crear_usuario(
                mock_db,
                nombres="Adonis",
                apellidos="Anastasio",
                correo="adonis@ups.edu.ec",
                nombre_usuario="nuevo_est",
                contrasena="Password2027",
                id_perfil=1,
                estado="BLOQUEADO",
            )
    assert exc_info.value.status_code == 400
    assert exc_info.value.campo == "estado"


def test_actualizar_usuario_validaciones_correo_duplicado_clave_y_perfil(mock_db) -> None:
    svc = ConfigService()
    usuario = _build_usuario(id_usuario=1, nombre_usuario="admin")
    otro = _build_usuario(id_usuario=2, nombre_usuario="director")

    with patch.object(svc.usuario_repo, "find_by_id_with_perfil", return_value=usuario):
        with pytest.raises(SGEException) as exc_mail:
            svc.actualizar_usuario(mock_db, 1, correo="invalido@")
        assert exc_mail.value.status_code == 400

        with patch.object(svc.usuario_repo, "find_by_nombre_usuario", return_value=otro):
            with pytest.raises(SGEException) as exc_dup:
                svc.actualizar_usuario(mock_db, 1, nombre_usuario="director")
        assert exc_dup.value.status_code == 409

        with pytest.raises(SGEException) as exc_pwd:
            svc.actualizar_usuario(mock_db, 1, contrasena="12")
        assert exc_pwd.value.status_code == 400

        with patch.object(svc.perfil_repo, "find_by_id", return_value=None):
            with pytest.raises(SGEException) as exc_perf:
                svc.actualizar_usuario(mock_db, 1, id_perfil=999)
        assert exc_perf.value.status_code == 404


def test_perfiles_y_permisos_crud_completo_y_errores_404_409(mock_db) -> None:
    svc = ConfigService()
    perm = Permiso(id_permiso=1, nombre="ver_todo", descripcion="Lectura")
    perfil = Perfil(id_perfil=1, nombre="Auditor", descripcion="Base", permisos=[perm])

    with patch.object(svc.perfil_repo, "find_all_with_permisos", return_value=[perfil]):
        lista = svc.listar_perfiles(mock_db)
    assert len(lista) == 1
    assert lista[0]["nombre"] == "Auditor"

    with patch.object(svc.perfil_repo, "find_by_id_with_permisos", return_value=perfil):
        assert svc.obtener_perfil(mock_db, 1)["id_perfil"] == 1
    with patch.object(svc.perfil_repo, "find_by_id_with_permisos", return_value=None):
        with pytest.raises(SGEException) as exc_get:
            svc.obtener_perfil(mock_db, 99)
        assert exc_get.value.status_code == 404
        with pytest.raises(SGEException) as exc_asg:
            svc.asignar_permisos_a_perfil(mock_db, 99, [1])
        assert exc_asg.value.status_code == 404

    # Crear perfil con permiso faltante -> 404
    with (
        patch.object(svc.perfil_repo, "find_by_nombre", return_value=None),
        patch.object(svc.permiso_repo, "find_by_ids", return_value=[]),
    ):
        with pytest.raises(SGEException) as exc_miss:
            svc.crear_perfil(mock_db, nombre="NuevoRol", permiso_ids=[77])
    assert exc_miss.value.status_code == 404

    # Crear perfil válido con permisos
    def _save_perfil(db, entity, commit=True):
        entity.id_perfil = 10
        return entity

    with (
        patch.object(svc.perfil_repo, "find_by_nombre", return_value=None),
        patch.object(svc.permiso_repo, "find_by_ids", return_value=[perm]),
        patch.object(svc.perfil_repo, "save", side_effect=_save_perfil),
        patch.object(svc.perfil_repo, "find_by_id_with_permisos", return_value=perfil),
    ):
        creado = svc.crear_perfil(mock_db, nombre="Auditor", descripcion="Base", permiso_ids=[1])
    assert creado["permisos"][0]["nombre"] == "ver_todo"

    # Actualizar perfil: 404, 409 y éxito
    with patch.object(svc.perfil_repo, "find_by_id_with_permisos", return_value=None):
        with pytest.raises(SGEException) as exc_u404:
            svc.actualizar_perfil(mock_db, 50, nombre="Otro")
    assert exc_u404.value.status_code == 404

    with (
        patch.object(svc.perfil_repo, "find_by_id_with_permisos", return_value=perfil),
        patch.object(svc.perfil_repo, "find_by_nombre", return_value=Perfil(id_perfil=2, nombre="Director")),
    ):
        with pytest.raises(SGEException) as exc_u409:
            svc.actualizar_perfil(mock_db, 1, nombre="Director")
    assert exc_u409.value.status_code == 409

    with (
        patch.object(svc.perfil_repo, "find_by_id_with_permisos", return_value=perfil),
        patch.object(svc.perfil_repo, "find_by_nombre", return_value=None),
        patch.object(svc.perfil_repo, "save", return_value=perfil),
    ):
        upd = svc.actualizar_perfil(mock_db, 1, nombre="Auditor Senior", descripcion="Actualizado")
    assert upd["nombre"] == "Auditor Senior"
    assert upd["descripcion"] == "Actualizado"

    # Listar y crear permiso válido
    with patch.object(svc.permiso_repo, "find_all", return_value=[perm]):
        assert len(svc.listar_permisos(mock_db)) == 1

    def _save_perm(db, entity, commit=True):
        entity.id_permiso = 5
        return entity

    with (
        patch.object(svc.permiso_repo, "find_by_nombre", return_value=None),
        patch.object(svc.permiso_repo, "save", side_effect=_save_perm),
    ):
        nuevo_perm = svc.crear_permiso(mock_db, nombre="exportar_pdf", descripcion="Exportar PDF")
    assert nuevo_perm["id_permiso"] == 5
    assert nuevo_perm["nombre"] == "exportar_pdf"


def test_cuentas_contables_crud_y_validaciones_actualizacion(mock_db) -> None:
    svc = ConfigService()
    c_padre = CuentaContable(id_cuenta=1, codigo="1", nombre="Activos", clasificacion="ACTIVO")
    c_hija = CuentaContable(
        id_cuenta=2, codigo="1.1", nombre="Corriente", clasificacion="ACTIVO", id_cuenta_padre=1
    )

    with patch.object(svc.cuenta_repo, "search", return_value=[c_padre, c_hija]):
        assert len(svc.listar_cuentas(mock_db, q="1")) == 2

    with patch.object(svc.cuenta_repo, "find_by_id", return_value=c_hija):
        assert svc.obtener_cuenta(mock_db, 2)["codigo"] == "1.1"
    with patch.object(svc.cuenta_repo, "find_by_id", return_value=None):
        with pytest.raises(SGEException) as exc_404:
            svc.obtener_cuenta(mock_db, 999)
        assert exc_404.value.status_code == 404
        with pytest.raises(SGEException) as exc_u404:
            svc.actualizar_cuenta(mock_db, 999, nombre="X")
        assert exc_u404.value.status_code == 404

    def _save_cta(db, entity, commit=True):
        entity.id_cuenta = 3
        return entity

    with (
        patch.object(svc.cuenta_repo, "find_by_codigo", return_value=None),
        patch.object(svc.cuenta_repo, "find_by_id", return_value=c_hija),
        patch.object(svc.cuenta_repo, "save", side_effect=_save_cta),
    ):
        creada = svc.crear_cuenta(
            mock_db, codigo="1.1.01", nombre="Caja", clasificacion="activo", id_cuenta_padre=2
        )
    assert creada["id_cuenta"] == 3
    assert creada["clasificacion"] == "ACTIVO"

    # Errores de actualización: código inválido, duplicado, padre inexistente y actualización válida
    with patch.object(svc.cuenta_repo, "find_by_id", side_effect=lambda db, cid: {1: c_padre, 2: c_hija}.get(cid)):
        with pytest.raises(SGEException) as exc_cod:
            svc.actualizar_cuenta(mock_db, 2, codigo="1..2")
        assert exc_cod.value.status_code == 400

        with patch.object(svc.cuenta_repo, "find_by_codigo", return_value=c_padre):
            with pytest.raises(SGEException) as exc_dup:
                svc.actualizar_cuenta(mock_db, 2, codigo="1")
        assert exc_dup.value.status_code == 409

        with pytest.raises(SGEException) as exc_p404:
            svc.actualizar_cuenta(mock_db, 2, id_cuenta_padre=888, actualizar_padre=True)
        assert exc_p404.value.status_code == 404

        with (
            patch.object(svc.cuenta_repo, "find_by_codigo", return_value=None),
            patch.object(svc.cuenta_repo, "save", return_value=c_hija),
        ):
            upd = svc.actualizar_cuenta(
                mock_db,
                2,
                codigo="1.2",
                nombre="Activo No Corriente",
                clasificacion="activo",
                id_cuenta_padre=1,
                actualizar_padre=True,
            )
    assert upd["codigo"] == "1.2"
    assert upd["nombre"] == "Activo No Corriente"


def test_parametros_generales_crud_completo(mock_db) -> None:
    svc = ConfigService()
    p1 = ParametroGeneral(id_parametro_general=1, clave="ESCALA_MIN", valor="0")
    p2 = ParametroGeneral(id_parametro_general=2, clave="ESCALA_MAX", valor="10")

    with patch.object(svc.parametro_repo, "find_all_ordered", return_value=[p1, p2]):
        assert len(svc.listar_parametros(mock_db)) == 2

    with patch.object(svc.parametro_repo, "find_by_clave", return_value=p2):
        assert svc.obtener_parametro_por_clave(mock_db, "escala_max")["valor"] == "10"
    with patch.object(svc.parametro_repo, "find_by_clave", return_value=None):
        with pytest.raises(SGEException) as exc_404:
            svc.obtener_parametro_por_clave(mock_db, "INEXISTENTE")
        assert exc_404.value.status_code == 404

    def _save_param(db, entity, commit=True):
        entity.id_parametro_general = 3
        return entity

    with (
        patch.object(svc.parametro_repo, "find_by_clave", return_value=None),
        patch.object(svc.parametro_repo, "save", side_effect=_save_param),
    ):
        creado = svc.crear_parametro(mock_db, clave="moneda", valor="USD")
    assert creado["clave"] == "MONEDA"

    with patch.object(svc.parametro_repo, "find_by_id", return_value=None):
        with pytest.raises(SGEException) as exc_u404:
            svc.actualizar_parametro(mock_db, 99, valor="20")
        assert exc_u404.value.status_code == 404

    with (
        patch.object(svc.parametro_repo, "find_by_id", return_value=p1),
        patch.object(svc.parametro_repo, "find_by_clave", return_value=p2),
    ):
        with pytest.raises(SGEException) as exc_u409:
            svc.actualizar_parametro(mock_db, 1, valor="1", clave="ESCALA_MAX")
        assert exc_u409.value.status_code == 409

    with (
        patch.object(svc.parametro_repo, "find_by_id", return_value=p1),
        patch.object(svc.parametro_repo, "find_by_clave", return_value=None),
        patch.object(svc.parametro_repo, "save", return_value=p1),
    ):
        upd = svc.actualizar_parametro(mock_db, 1, valor="1", clave="escala_minima")
    assert upd["clave"] == "ESCALA_MINIMA"
    assert upd["valor"] == "1"


def test_estudiantes_crear_buscar_obtener_y_actualizar(mock_db) -> None:
    svc = ConfigService()
    est = Estudiante(
        id_estudiante=7,
        identificacion="1710034065",
        nombres="Mateo",
        apellidos="Pérez",
        fecha_nacimiento=date(2012, 5, 14),
        direccion="Quito",
        contacto="0991234567",
        representante_legal="Carlos Pérez",
    )

    def _save_est(db, entity, commit=True):
        entity.id_estudiante = 7
        return entity

    with (
        patch.object(svc.estudiante_repo, "find_by_identificacion", return_value=None),
        patch.object(svc.estudiante_repo, "save", side_effect=_save_est),
    ):
        creado = svc.crear_estudiante(
            mock_db,
            identificacion="1710034065",
            nombres="Mateo",
            apellidos="Pérez",
            fecha_nacimiento=date(2012, 5, 14),
            direccion="Quito",
            contacto="0991234567",
            representante_legal="Carlos Pérez",
        )
    assert creado["id_estudiante"] == 7

    with patch.object(svc.estudiante_repo, "search", return_value=[est]):
        assert len(svc.buscar_estudiantes(mock_db, q="Mat")) == 1

    with patch.object(svc.estudiante_repo, "find_by_id", return_value=est):
        assert svc.obtener_estudiante(mock_db, 7)["identificacion"] == "1710034065"
    with patch.object(svc.estudiante_repo, "find_by_identificacion", return_value=est):
        assert svc.obtener_estudiante_por_identificacion(mock_db, "1710034065")["id_estudiante"] == 7

    with patch.object(svc.estudiante_repo, "find_by_id", return_value=None):
        with pytest.raises(SGEException) as exc_404:
            svc.obtener_estudiante(mock_db, 999)
        assert exc_404.value.status_code == 404
        with pytest.raises(SGEException) as exc_u404:
            svc.actualizar_estudiante(mock_db, 999, nombres="X")
        assert exc_u404.value.status_code == 404

    otro_est = Estudiante(id_estudiante=8, identificacion="1710034040")
    with patch.object(svc.estudiante_repo, "find_by_id", return_value=est):
        with pytest.raises(SGEException) as exc_ced:
            svc.actualizar_estudiante(mock_db, 7, identificacion="1710034064")
        assert exc_ced.value.status_code == 400

        with patch.object(svc.estudiante_repo, "find_by_identificacion", return_value=otro_est):
            with pytest.raises(SGEException) as exc_dup:
                svc.actualizar_estudiante(mock_db, 7, identificacion="1710034040")
        assert exc_dup.value.status_code == 409

        with pytest.raises(SGEException) as exc_fec:
            svc.actualizar_estudiante(mock_db, 7, fecha_nacimiento=date.today() + timedelta(days=5))
        assert exc_fec.value.status_code == 400

        with (
            patch.object(svc.estudiante_repo, "find_by_identificacion", return_value=None),
            patch.object(svc.estudiante_repo, "save", return_value=est),
        ):
            upd = svc.actualizar_estudiante(
                mock_db,
                7,
                identificacion="1710034040",
                nombres="Mateo Andrés",
                apellidos="Pérez Silva",
                fecha_nacimiento=date(2012, 6, 1),
                direccion="Av. Amazonas",
                contacto="0999999999",
                representante_legal="Ana Silva",
            )
    assert upd["identificacion"] == "1710034040"
    assert upd["nombres"] == "Mateo Andrés"


def test_docentes_buscar_obtener_y_validaciones_actualizacion(mock_db) -> None:
    svc = ConfigService()
    doc = Docente(
        id_docente=12,
        identificacion="0912345675",
        nombres="María",
        apellidos="López",
        contacto="0987654321",
        formacion_academica="Magíster",
        especialidad="Matemáticas",
        estado="ACTIVO",
        id_usuario=5,
    )

    with patch.object(svc.docente_repo, "search", return_value=[doc]):
        res = svc.buscar_docentes(mock_db, q="Mar", estado="activo")
    assert len(res) == 1

    with patch.object(svc.docente_repo, "find_by_id", return_value=doc):
        assert svc.obtener_docente(mock_db, 12)["id_docente"] == 12
    with patch.object(svc.docente_repo, "find_by_id", return_value=None):
        with pytest.raises(SGEException) as exc_404:
            svc.obtener_docente(mock_db, 999)
        assert exc_404.value.status_code == 404
        with pytest.raises(SGEException) as exc_u404:
            svc.actualizar_docente(mock_db, 999, nombres="X")
        assert exc_u404.value.status_code == 404

    with patch.object(svc.docente_repo, "find_by_id", return_value=doc):
        with pytest.raises(SGEException) as exc_ced:
            svc.actualizar_docente(mock_db, 12, identificacion="0012345678")
        assert exc_ced.value.status_code == 400

        with patch.object(
            svc.docente_repo,
            "find_by_identificacion",
            return_value=Docente(id_docente=99, identificacion="1710034065"),
        ):
            with pytest.raises(SGEException) as exc_dup:
                svc.actualizar_docente(mock_db, 12, identificacion="1710034065")
        assert exc_dup.value.status_code == 409

        with patch.object(svc.usuario_repo, "find_by_id", return_value=None):
            with pytest.raises(SGEException) as exc_usr404:
                svc.actualizar_docente(mock_db, 12, id_usuario=88, actualizar_usuario_vinculado=True)
        assert exc_usr404.value.status_code == 404

        with (
            patch.object(svc.usuario_repo, "find_by_id", return_value=SimpleNamespace(id_usuario=9)),
            patch.object(svc.docente_repo, "find_by_id_usuario", return_value=SimpleNamespace(id_docente=99)),
        ):
            with pytest.raises(SGEException) as exc_usr409:
                svc.actualizar_docente(mock_db, 12, id_usuario=9, actualizar_usuario_vinculado=True)
        assert exc_usr409.value.status_code == 409

        with (
            patch.object(svc.docente_repo, "find_by_identificacion", return_value=None),
            patch.object(svc.usuario_repo, "find_by_id", return_value=SimpleNamespace(id_usuario=7)),
            patch.object(svc.docente_repo, "find_by_id_usuario", return_value=None),
            patch.object(svc.docente_repo, "save", return_value=doc),
        ):
            upd = svc.actualizar_docente(
                mock_db,
                12,
                identificacion="1710034065",
                nombres="María José",
                apellidos="López Ruiz",
                contacto="0980001112",
                formacion_academica="PhD",
                id_usuario=7,
                actualizar_usuario_vinculado=True,
            )
    assert upd["identificacion"] == "1710034065"
    assert upd["id_usuario"] == 7