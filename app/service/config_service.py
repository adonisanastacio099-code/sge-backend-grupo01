"""Capa de servicios con reglas de negocio para Autenticación y RF-001 a RF-009."""

from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.config.security import create_access_token, hash_password, verify_password
from app.config.validators import (
    validar_cedula_ecuatoriana,
    validar_codigo_cuenta_jerarquico,
    validar_correo,
)
from app.model.config_models import (
    CuentaContable,
    Docente,
    Estudiante,
    ParametroGeneral,
    Perfil,
    Permiso,
    Usuario,
)
from app.repository.config_repository import (
    CuentaContableRepository,
    DocenteRepository,
    EstudianteRepository,
    ParametroGeneralRepository,
    PerfilRepository,
    PermisoRepository,
    UsuarioRepository,
)
from app.response.response_rest import SGEException

ESTADOS_VALIDOS = {"ACTIVO", "INACTIVO"}
CLASIFICACIONES_CONTABLES_SUGERIDAS = {
    "ACTIVO",
    "PASIVO",
    "PATRIMONIO",
    "INGRESO",
    "INGRESOS",
    "EGRESO",
    "EGRESOS",
    "GASTO",
    "GASTOS",
    "COSTO",
    "COSTOS",
}


def _require_non_empty(value: Optional[str], field: str, label: str) -> str:
    if value is None or not str(value).strip():
        raise SGEException(
            status_code=400,
            codigo=400,
            mensaje=f"El campo '{label}' es obligatorio y no puede estar vacío",
            campo=field,
        )
    return str(value).strip()


def _validate_estado(estado: Optional[str], default: str = "ACTIVO") -> str:
    if estado is None:
        return default
    normalizado = estado.strip().upper()
    if normalizado not in ESTADOS_VALIDOS:
        raise SGEException(
            status_code=400,
            codigo=400,
            mensaje="El estado debe ser 'ACTIVO' o 'INACTIVO'",
            campo="estado",
        )
    return normalizado


class ConfigService:
    """Servicio de negocio para Autenticación, Configuración, Estudiantes y Docentes."""

    def __init__(self) -> None:
        self.perfil_repo = PerfilRepository()
        self.permiso_repo = PermisoRepository()
        self.usuario_repo = UsuarioRepository()
        self.docente_repo = DocenteRepository()
        self.estudiante_repo = EstudianteRepository()
        self.parametro_repo = ParametroGeneralRepository()
        self.cuenta_repo = CuentaContableRepository()

    # ------------------------------------------------------------------
    # Autenticación (JWT Bearer)
    # ------------------------------------------------------------------
    def login(self, db: Session, nombre_usuario: str, contrasena: str) -> Dict[str, Any]:
        username = _require_non_empty(nombre_usuario, "nombre_usuario", "nombre_usuario")
        password = _require_non_empty(contrasena, "contrasena", "contrasena")

        usuario = self.usuario_repo.find_by_nombre_usuario(db, username)
        if (
            usuario is None
            or (usuario.estado or "").upper() != "ACTIVO"
            or not verify_password(password, usuario.hash_contrasena)
        ):
            raise SGEException(
                status_code=401,
                codigo=401,
                mensaje="Credenciales inválidas o usuario inactivo",
                campo="credenciales",
            )

        perfil_nombre = usuario.perfil.nombre if usuario.perfil else ""
        token = create_access_token(
            {
                "sub": str(usuario.id_usuario),
                "id_usuario": usuario.id_usuario,
                "nombre_usuario": usuario.nombre_usuario,
                "perfil": perfil_nombre,
            }
        )
        return {
            "access_token": token,
            "token_type": "bearer",
            "usuario": self.serialize_usuario(usuario),
        }

    # ------------------------------------------------------------------
    # Serializadores limpios para respuestas REST
    # ------------------------------------------------------------------
    @staticmethod
    def serialize_permiso(permiso: Permiso) -> Dict[str, Any]:
        return {
            "id_permiso": permiso.id_permiso,
            "nombre": permiso.nombre,
            "descripcion": permiso.descripcion,
        }

    def serialize_perfil(self, perfil: Perfil) -> Dict[str, Any]:
        permisos = sorted(perfil.permisos or [], key=lambda p: p.id_permiso)
        return {
            "id_perfil": perfil.id_perfil,
            "nombre": perfil.nombre,
            "descripcion": perfil.descripcion,
            "permisos": [self.serialize_permiso(p) for p in permisos],
        }

    def serialize_usuario(self, usuario: Usuario) -> Dict[str, Any]:
        perfil_data = None
        if usuario.perfil is not None:
            perfil_data = {
                "id_perfil": usuario.perfil.id_perfil,
                "nombre": usuario.perfil.nombre,
                "descripcion": usuario.perfil.descripcion,
                "permisos": [
                    self.serialize_permiso(p)
                    for p in sorted(usuario.perfil.permisos or [], key=lambda x: x.id_permiso)
                ],
            }
        return {
            "id_usuario": usuario.id_usuario,
            "nombres": usuario.nombres,
            "apellidos": usuario.apellidos,
            "correo": usuario.correo,
            "nombre_usuario": usuario.nombre_usuario,
            "estado": usuario.estado,
            "fecha_modificacion": usuario.fecha_modificacion,
            "id_perfil": usuario.id_perfil,
            "perfil": perfil_data,
        }

    @staticmethod
    def serialize_cuenta(cuenta: CuentaContable) -> Dict[str, Any]:
        return {
            "id_cuenta": cuenta.id_cuenta,
            "codigo": cuenta.codigo,
            "nombre": cuenta.nombre,
            "clasificacion": cuenta.clasificacion,
            "id_cuenta_padre": cuenta.id_cuenta_padre,
        }

    @staticmethod
    def serialize_parametro(parametro: ParametroGeneral) -> Dict[str, Any]:
        return {
            "id_parametro_general": parametro.id_parametro_general,
            "clave": parametro.clave,
            "valor": parametro.valor,
        }

    @staticmethod
    def serialize_estudiante(estudiante: Estudiante) -> Dict[str, Any]:
        return {
            "id_estudiante": estudiante.id_estudiante,
            "identificacion": estudiante.identificacion,
            "nombres": estudiante.nombres,
            "apellidos": estudiante.apellidos,
            "fecha_nacimiento": estudiante.fecha_nacimiento,
            "direccion": estudiante.direccion,
            "contacto": estudiante.contacto,
            "representante_legal": estudiante.representante_legal,
        }

    @staticmethod
    def serialize_docente(docente: Docente) -> Dict[str, Any]:
        return {
            "id_docente": docente.id_docente,
            "identificacion": docente.identificacion,
            "nombres": docente.nombres,
            "apellidos": docente.apellidos,
            "contacto": docente.contacto,
            "formacion_academica": docente.formacion_academica,
            "especialidad": docente.especialidad,
            "estado": docente.estado,
            "id_usuario": docente.id_usuario,
        }

    # ------------------------------------------------------------------
    # RF-001 y RF-002: Gestión de Usuarios
    # ------------------------------------------------------------------
    def crear_usuario(
        self,
        db: Session,
        *,
        nombres: str,
        apellidos: str,
        correo: str,
        nombre_usuario: str,
        contrasena: str,
        id_perfil: int,
        estado: str = "ACTIVO",
    ) -> Dict[str, Any]:
        nombres_clean = _require_non_empty(nombres, "nombres", "nombres")
        apellidos_clean = _require_non_empty(apellidos, "apellidos", "apellidos")
        correo_clean = _require_non_empty(correo, "correo", "correo").lower()
        username_clean = _require_non_empty(nombre_usuario, "nombre_usuario", "nombre_usuario")
        password_clean = _require_non_empty(contrasena, "contrasena", "contrasena")

        if len(password_clean) < 4:
            raise SGEException(
                status_code=400,
                codigo=400,
                mensaje="La contraseña debe tener al menos 4 caracteres",
                campo="contrasena",
            )

        if not validar_correo(correo_clean):
            raise SGEException(
                status_code=400,
                codigo=400,
                mensaje="El formato del correo electrónico no es válido",
                campo="correo",
            )

        if self.usuario_repo.find_by_nombre_usuario(db, username_clean) is not None:
            raise SGEException(
                status_code=409,
                codigo=409,
                mensaje=f"El nombre de usuario '{username_clean}' ya se encuentra registrado",
                campo="nombre_usuario",
            )

        perfil = self.perfil_repo.find_by_id_with_permisos(db, id_perfil)
        if perfil is None:
            raise SGEException(
                status_code=404,
                codigo=404,
                mensaje=f"No existe el perfil con ID {id_perfil}",
                campo="id_perfil",
            )

        estado_clean = _validate_estado(estado, default="ACTIVO")

        usuario = Usuario(
            nombres=nombres_clean,
            apellidos=apellidos_clean,
            correo=correo_clean,
            nombre_usuario=username_clean,
            hash_contrasena=hash_password(password_clean),
            estado=estado_clean,
            fecha_modificacion=datetime.now(timezone.utc),
            id_perfil=id_perfil,
        )
        self.usuario_repo.save(db, usuario)
        cargado = self.usuario_repo.find_by_id_with_perfil(db, usuario.id_usuario)
        return self.serialize_usuario(cargado or usuario)

    def buscar_usuarios(
        self,
        db: Session,
        q: Optional[str] = None,
        estado: Optional[str] = None,
        id_perfil: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        q_clean: Optional[str] = None
        if q is not None:
            q_clean = q.strip()
            if len(q_clean) < 3:
                raise SGEException(
                    status_code=400,
                    codigo=400,
                    mensaje="La búsqueda de usuarios requiere al menos 3 caracteres",
                    campo="q",
                )
        estado_clean = _validate_estado(estado) if estado is not None else None
        usuarios = self.usuario_repo.search(
            db,
            q=q_clean,
            estado=estado_clean,
            id_perfil=id_perfil,
        )
        return [self.serialize_usuario(u) for u in usuarios]

    def obtener_usuario(self, db: Session, id_usuario: int) -> Dict[str, Any]:
        usuario = self.usuario_repo.find_by_id_with_perfil(db, id_usuario)
        if usuario is None:
            raise SGEException(
                status_code=404,
                codigo=404,
                mensaje=f"Usuario con ID {id_usuario} no encontrado",
                campo="id_usuario",
            )
        return self.serialize_usuario(usuario)

    def actualizar_usuario(
        self,
        db: Session,
        id_usuario: int,
        *,
        nombres: Optional[str] = None,
        apellidos: Optional[str] = None,
        correo: Optional[str] = None,
        nombre_usuario: Optional[str] = None,
        contrasena: Optional[str] = None,
        estado: Optional[str] = None,
        id_perfil: Optional[int] = None,
    ) -> Dict[str, Any]:
        usuario = self.usuario_repo.find_by_id_with_perfil(db, id_usuario)
        if usuario is None:
            raise SGEException(
                status_code=404,
                codigo=404,
                mensaje=f"Usuario con ID {id_usuario} no encontrado",
                campo="id_usuario",
            )

        if nombres is not None:
            usuario.nombres = _require_non_empty(nombres, "nombres", "nombres")
        if apellidos is not None:
            usuario.apellidos = _require_non_empty(apellidos, "apellidos", "apellidos")
        if correo is not None:
            correo_clean = _require_non_empty(correo, "correo", "correo").lower()
            if not validar_correo(correo_clean):
                raise SGEException(
                    status_code=400,
                    codigo=400,
                    mensaje="El formato del correo electrónico no es válido",
                    campo="correo",
                )
            usuario.correo = correo_clean
        if nombre_usuario is not None:
            username_clean = _require_non_empty(nombre_usuario, "nombre_usuario", "nombre_usuario")
            existente = self.usuario_repo.find_by_nombre_usuario(db, username_clean)
            if existente is not None and existente.id_usuario != id_usuario:
                raise SGEException(
                    status_code=409,
                    codigo=409,
                    mensaje=f"El nombre de usuario '{username_clean}' ya está en uso",
                    campo="nombre_usuario",
                )
            usuario.nombre_usuario = username_clean
        if contrasena is not None:
            password_clean = _require_non_empty(contrasena, "contrasena", "contrasena")
            if len(password_clean) < 4:
                raise SGEException(
                    status_code=400,
                    codigo=400,
                    mensaje="La contraseña debe tener al menos 4 caracteres",
                    campo="contrasena",
                )
            usuario.hash_contrasena = hash_password(password_clean)
        if estado is not None:
            usuario.estado = _validate_estado(estado)
        if id_perfil is not None:
            if self.perfil_repo.find_by_id(db, id_perfil) is None:
                raise SGEException(
                    status_code=404,
                    codigo=404,
                    mensaje=f"No existe el perfil con ID {id_perfil}",
                    campo="id_perfil",
                )
            usuario.id_perfil = id_perfil

        usuario.fecha_modificacion = datetime.now(timezone.utc)
        self.usuario_repo.save(db, usuario)
        actualizado = self.usuario_repo.find_by_id_with_perfil(db, id_usuario)
        return self.serialize_usuario(actualizado or usuario)

    # ------------------------------------------------------------------
    # RF-003: Perfiles y Permisos
    # ------------------------------------------------------------------
    def listar_perfiles(self, db: Session) -> List[Dict[str, Any]]:
        perfiles = self.perfil_repo.find_all_with_permisos(db)
        return [self.serialize_perfil(p) for p in perfiles]

    def obtener_perfil(self, db: Session, id_perfil: int) -> Dict[str, Any]:
        perfil = self.perfil_repo.find_by_id_with_permisos(db, id_perfil)
        if perfil is None:
            raise SGEException(
                status_code=404,
                codigo=404,
                mensaje=f"Perfil con ID {id_perfil} no encontrado",
                campo="id_perfil",
            )
        return self.serialize_perfil(perfil)

    def crear_perfil(
        self,
        db: Session,
        *,
        nombre: str,
        descripcion: Optional[str] = None,
        permiso_ids: Optional[List[int]] = None,
    ) -> Dict[str, Any]:
        nombre_clean = _require_non_empty(nombre, "nombre", "nombre")
        if self.perfil_repo.find_by_nombre(db, nombre_clean) is not None:
            raise SGEException(
                status_code=409,
                codigo=409,
                mensaje=f"Ya existe un perfil con el nombre '{nombre_clean}'",
                campo="nombre",
            )

        permisos_obj: List[Permiso] = []
        if permiso_ids:
            unique_ids = list(dict.fromkeys(permiso_ids))
            permisos_obj = self.permiso_repo.find_by_ids(db, unique_ids)
            if len(permisos_obj) != len(unique_ids):
                encontrados = {p.id_permiso for p in permisos_obj}
                faltantes = [pid for pid in unique_ids if pid not in encontrados]
                raise SGEException(
                    status_code=404,
                    codigo=404,
                    mensaje=f"No existen los permisos con IDs: {faltantes}",
                    campo="permiso_ids",
                )

        perfil = Perfil(
            nombre=nombre_clean,
            descripcion=descripcion.strip() if isinstance(descripcion, str) else descripcion,
            permisos=permisos_obj,
        )
        self.perfil_repo.save(db, perfil)
        cargado = self.perfil_repo.find_by_id_with_permisos(db, perfil.id_perfil)
        return self.serialize_perfil(cargado or perfil)

    def actualizar_perfil(
        self,
        db: Session,
        id_perfil: int,
        *,
        nombre: Optional[str] = None,
        descripcion: Optional[str] = None,
    ) -> Dict[str, Any]:
        perfil = self.perfil_repo.find_by_id_with_permisos(db, id_perfil)
        if perfil is None:
            raise SGEException(
                status_code=404,
                codigo=404,
                mensaje=f"Perfil con ID {id_perfil} no encontrado",
                campo="id_perfil",
            )

        if nombre is not None:
            nombre_clean = _require_non_empty(nombre, "nombre", "nombre")
            existente = self.perfil_repo.find_by_nombre(db, nombre_clean)
            if existente is not None and existente.id_perfil != id_perfil:
                raise SGEException(
                    status_code=409,
                    codigo=409,
                    mensaje=f"Ya existe otro perfil con el nombre '{nombre_clean}'",
                    campo="nombre",
                )
            perfil.nombre = nombre_clean

        if descripcion is not None:
            perfil.descripcion = descripcion.strip()

        self.perfil_repo.save(db, perfil)
        cargado = self.perfil_repo.find_by_id_with_permisos(db, id_perfil)
        return self.serialize_perfil(cargado or perfil)

    def listar_permisos(self, db: Session) -> List[Dict[str, Any]]:
        permisos = sorted(self.permiso_repo.find_all(db), key=lambda p: p.id_permiso)
        return [self.serialize_permiso(p) for p in permisos]

    def crear_permiso(
        self,
        db: Session,
        *,
        nombre: str,
        descripcion: Optional[str] = None,
    ) -> Dict[str, Any]:
        nombre_clean = _require_non_empty(nombre, "nombre", "nombre")
        if self.permiso_repo.find_by_nombre(db, nombre_clean) is not None:
            raise SGEException(
                status_code=409,
                codigo=409,
                mensaje=f"Ya existe un permiso con el nombre '{nombre_clean}'",
                campo="nombre",
            )
        permiso = Permiso(
            nombre=nombre_clean,
            descripcion=descripcion.strip() if isinstance(descripcion, str) else descripcion,
        )
        self.permiso_repo.save(db, permiso)
        return self.serialize_permiso(permiso)

    def asignar_permisos_a_perfil(
        self,
        db: Session,
        id_perfil: int,
        permiso_ids: List[int],
    ) -> Dict[str, Any]:
        perfil = self.perfil_repo.find_by_id_with_permisos(db, id_perfil)
        if perfil is None:
            raise SGEException(
                status_code=404,
                codigo=404,
                mensaje=f"Perfil con ID {id_perfil} no encontrado",
                campo="id_perfil",
            )

        unique_ids = list(dict.fromkeys(permiso_ids))
        permisos_obj = self.permiso_repo.find_by_ids(db, unique_ids)
        if len(permisos_obj) != len(unique_ids):
            encontrados = {p.id_permiso for p in permisos_obj}
            faltantes = [pid for pid in unique_ids if pid not in encontrados]
            raise SGEException(
                status_code=404,
                codigo=404,
                mensaje=f"No existen los permisos con IDs: {faltantes}",
                campo="permiso_ids",
            )

        perfil.permisos = permisos_obj
        self.perfil_repo.save(db, perfil)
        actualizado = self.perfil_repo.find_by_id_with_permisos(db, id_perfil)
        return self.serialize_perfil(actualizado or perfil)

    # ------------------------------------------------------------------
    # RF-004: Plan de Cuentas Contables Jerárquico
    # ------------------------------------------------------------------
    def listar_cuentas(
        self,
        db: Session,
        q: Optional[str] = None,
        clasificacion: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        cuentas = self.cuenta_repo.search(db, q=q, clasificacion=clasificacion)
        return [self.serialize_cuenta(c) for c in cuentas]

    def obtener_cuenta(self, db: Session, id_cuenta: int) -> Dict[str, Any]:
        cuenta = self.cuenta_repo.find_by_id(db, id_cuenta)
        if cuenta is None:
            raise SGEException(
                status_code=404,
                codigo=404,
                mensaje=f"Cuenta contable con ID {id_cuenta} no encontrada",
                campo="id_cuenta",
            )
        return self.serialize_cuenta(cuenta)

    def crear_cuenta(
        self,
        db: Session,
        *,
        codigo: str,
        nombre: str,
        clasificacion: str,
        id_cuenta_padre: Optional[int] = None,
    ) -> Dict[str, Any]:
        codigo_clean = _require_non_empty(codigo, "codigo", "codigo")
        nombre_clean = _require_non_empty(nombre, "nombre", "nombre")
        clasificacion_clean = _require_non_empty(
            clasificacion, "clasificacion", "clasificacion"
        ).upper()

        if not validar_codigo_cuenta_jerarquico(codigo_clean):
            raise SGEException(
                status_code=400,
                codigo=400,
                mensaje="El código de cuenta debe seguir un formato jerárquico numérico separado por puntos (ej. 1, 1.1, 1.1.01)",
                campo="codigo",
            )

        if self.cuenta_repo.find_by_codigo(db, codigo_clean) is not None:
            raise SGEException(
                status_code=409,
                codigo=409,
                mensaje=f"Ya existe una cuenta contable con el código '{codigo_clean}'",
                campo="codigo",
            )

        if id_cuenta_padre is not None:
            if self.cuenta_repo.find_by_id(db, id_cuenta_padre) is None:
                raise SGEException(
                    status_code=404,
                    codigo=404,
                    mensaje=f"La cuenta padre con ID {id_cuenta_padre} no existe",
                    campo="id_cuenta_padre",
                )

        cuenta = CuentaContable(
            codigo=codigo_clean,
            nombre=nombre_clean,
            clasificacion=clasificacion_clean,
            id_cuenta_padre=id_cuenta_padre,
        )
        self.cuenta_repo.save(db, cuenta)
        return self.serialize_cuenta(cuenta)

    def _hay_ciclo_jerarquia(
        self,
        db: Session,
        id_cuenta: int,
        candidato_padre_id: int,
    ) -> bool:
        actual_id: Optional[int] = candidato_padre_id
        visitados = {id_cuenta}
        while actual_id is not None:
            if actual_id in visitados:
                return True
            visitados.add(actual_id)
            padre = self.cuenta_repo.find_by_id(db, actual_id)
            if padre is None:
                break
            actual_id = padre.id_cuenta_padre
        return False

    def actualizar_cuenta(
        self,
        db: Session,
        id_cuenta: int,
        *,
        codigo: Optional[str] = None,
        nombre: Optional[str] = None,
        clasificacion: Optional[str] = None,
        id_cuenta_padre: Optional[int] = None,
        actualizar_padre: bool = False,
    ) -> Dict[str, Any]:
        cuenta = self.cuenta_repo.find_by_id(db, id_cuenta)
        if cuenta is None:
            raise SGEException(
                status_code=404,
                codigo=404,
                mensaje=f"Cuenta contable con ID {id_cuenta} no encontrada",
                campo="id_cuenta",
            )

        if codigo is not None:
            codigo_clean = _require_non_empty(codigo, "codigo", "codigo")
            if not validar_codigo_cuenta_jerarquico(codigo_clean):
                raise SGEException(
                    status_code=400,
                    codigo=400,
                    mensaje="El código de cuenta debe seguir un formato jerárquico numérico separado por puntos (ej. 1, 1.1, 1.1.01)",
                    campo="codigo",
                )
            existente = self.cuenta_repo.find_by_codigo(db, codigo_clean)
            if existente is not None and existente.id_cuenta != id_cuenta:
                raise SGEException(
                    status_code=409,
                    codigo=409,
                    mensaje=f"Ya existe otra cuenta contable con el código '{codigo_clean}'",
                    campo="codigo",
                )
            cuenta.codigo = codigo_clean

        if nombre is not None:
            cuenta.nombre = _require_non_empty(nombre, "nombre", "nombre")

        if clasificacion is not None:
            cuenta.clasificacion = _require_non_empty(
                clasificacion, "clasificacion", "clasificacion"
            ).upper()

        if actualizar_padre or id_cuenta_padre is not None:
            if id_cuenta_padre is not None:
                if id_cuenta_padre == id_cuenta:
                    raise SGEException(
                        status_code=400,
                        codigo=400,
                        mensaje="Una cuenta contable no puede ser padre de sí misma",
                        campo="id_cuenta_padre",
                    )
                if self.cuenta_repo.find_by_id(db, id_cuenta_padre) is None:
                    raise SGEException(
                        status_code=404,
                        codigo=404,
                        mensaje=f"La cuenta padre con ID {id_cuenta_padre} no existe",
                        campo="id_cuenta_padre",
                    )
                if self._hay_ciclo_jerarquia(db, id_cuenta, id_cuenta_padre):
                    raise SGEException(
                        status_code=400,
                        codigo=400,
                        mensaje="La cuenta padre seleccionada genera una referencia circular en el plan contable",
                        campo="id_cuenta_padre",
                    )
            cuenta.id_cuenta_padre = id_cuenta_padre

        self.cuenta_repo.save(db, cuenta)
        return self.serialize_cuenta(cuenta)

    # ------------------------------------------------------------------
    # RF-005: Parámetros Generales
    # ------------------------------------------------------------------
    def listar_parametros(self, db: Session) -> List[Dict[str, Any]]:
        return [self.serialize_parametro(p) for p in self.parametro_repo.find_all_ordered(db)]

    def obtener_parametro_por_clave(self, db: Session, clave: str) -> Dict[str, Any]:
        clave_clean = _require_non_empty(clave, "clave", "clave").upper()
        parametro = self.parametro_repo.find_by_clave(db, clave_clean)
        if parametro is None:
            raise SGEException(
                status_code=404,
                codigo=404,
                mensaje=f"Parámetro general '{clave_clean}' no encontrado",
                campo="clave",
            )
        return self.serialize_parametro(parametro)

    def crear_parametro(self, db: Session, *, clave: str, valor: str) -> Dict[str, Any]:
        clave_clean = _require_non_empty(clave, "clave", "clave").upper()
        valor_clean = _require_non_empty(valor, "valor", "valor")

        if self.parametro_repo.find_by_clave(db, clave_clean) is not None:
            raise SGEException(
                status_code=409,
                codigo=409,
                mensaje=f"El parámetro general '{clave_clean}' ya existe",
                campo="clave",
            )

        parametro = ParametroGeneral(clave=clave_clean, valor=valor_clean)
        self.parametro_repo.save(db, parametro)
        return self.serialize_parametro(parametro)

    def actualizar_parametro(
        self,
        db: Session,
        id_parametro_general: int,
        *,
        valor: str,
        clave: Optional[str] = None,
    ) -> Dict[str, Any]:
        parametro = self.parametro_repo.find_by_id(db, id_parametro_general)
        if parametro is None:
            raise SGEException(
                status_code=404,
                codigo=404,
                mensaje=f"Parámetro general con ID {id_parametro_general} no encontrado",
                campo="id_parametro_general",
            )

        if clave is not None:
            clave_clean = _require_non_empty(clave, "clave", "clave").upper()
            existente = self.parametro_repo.find_by_clave(db, clave_clean)
            if existente is not None and existente.id_parametro_general != id_parametro_general:
                raise SGEException(
                    status_code=409,
                    codigo=409,
                    mensaje=f"Ya existe otro parámetro con la clave '{clave_clean}'",
                    campo="clave",
                )
            parametro.clave = clave_clean

        parametro.valor = _require_non_empty(valor, "valor", "valor")
        self.parametro_repo.save(db, parametro)
        return self.serialize_parametro(parametro)

    def upsert_parametro_por_clave(self, db: Session, clave: str, valor: str) -> Dict[str, Any]:
        clave_clean = _require_non_empty(clave, "clave", "clave").upper()
        valor_clean = _require_non_empty(valor, "valor", "valor")
        existente = self.parametro_repo.find_by_clave(db, clave_clean)
        if existente is not None:
            existente.valor = valor_clean
            self.parametro_repo.save(db, existente)
            return self.serialize_parametro(existente)
        nuevo = ParametroGeneral(clave=clave_clean, valor=valor_clean)
        self.parametro_repo.save(db, nuevo)
        return self.serialize_parametro(nuevo)

    # ------------------------------------------------------------------
    # RF-006 y RF-007: Estudiantes
    # ------------------------------------------------------------------
    def crear_estudiante(
        self,
        db: Session,
        *,
        identificacion: str,
        nombres: str,
        apellidos: str,
        fecha_nacimiento: date,
        direccion: str,
        contacto: str,
        representante_legal: str,
    ) -> Dict[str, Any]:
        identificacion_clean = _require_non_empty(identificacion, "identificacion", "identificacion")
        nombres_clean = _require_non_empty(nombres, "nombres", "nombres")
        apellidos_clean = _require_non_empty(apellidos, "apellidos", "apellidos")
        direccion_clean = _require_non_empty(direccion, "direccion", "direccion")
        contacto_clean = _require_non_empty(contacto, "contacto", "contacto")
        representante_clean = _require_non_empty(
            representante_legal, "representante_legal", "representante_legal"
        )

        if not validar_cedula_ecuatoriana(identificacion_clean):
            raise SGEException(
                status_code=400,
                codigo=400,
                mensaje="La cédula ecuatoriana ingresada no es válida (debe contener 10 dígitos y cumplir el dígito verificador)",
                campo="identificacion",
            )

        if fecha_nacimiento > date.today():
            raise SGEException(
                status_code=400,
                codigo=400,
                mensaje="La fecha de nacimiento no puede ser posterior a la fecha actual",
                campo="fecha_nacimiento",
            )

        existente = self.estudiante_repo.find_by_identificacion(db, identificacion_clean)
        if existente is not None:
            raise SGEException(
                status_code=409,
                codigo=409,
                mensaje=(
                    f"Ya existe un estudiante registrado con la identificación "
                    f"{identificacion_clean} (ID: {existente.id_estudiante}). "
                    f"Puede consultar el registro existente en /api/v1/estudiantes/{existente.id_estudiante}."
                ),
                campo="identificacion",
            )

        estudiante = Estudiante(
            identificacion=identificacion_clean,
            nombres=nombres_clean,
            apellidos=apellidos_clean,
            fecha_nacimiento=fecha_nacimiento,
            direccion=direccion_clean,
            contacto=contacto_clean,
            representante_legal=representante_clean,
        )
        self.estudiante_repo.save(db, estudiante)
        return self.serialize_estudiante(estudiante)

    def buscar_estudiantes(
        self,
        db: Session,
        q: Optional[str] = None,
        identificacion: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        ident_clean = identificacion.strip() if isinstance(identificacion, str) and identificacion.strip() else None
        q_clean: Optional[str] = None
        if q is not None:
            q_clean = q.strip()
            if len(q_clean) < 3:
                raise SGEException(
                    status_code=400,
                    codigo=400,
                    mensaje="La búsqueda de estudiantes por nombre o apellido requiere al menos 3 caracteres",
                    campo="q",
                )
        estudiantes = self.estudiante_repo.search(
            db,
            q=q_clean,
            identificacion=ident_clean,
        )
        return [self.serialize_estudiante(e) for e in estudiantes]

    def obtener_estudiante(self, db: Session, id_estudiante: int) -> Dict[str, Any]:
        estudiante = self.estudiante_repo.find_by_id(db, id_estudiante)
        if estudiante is None:
            raise SGEException(
                status_code=404,
                codigo=404,
                mensaje=f"Estudiante con ID {id_estudiante} no encontrado",
                campo="id_estudiante",
            )
        return self.serialize_estudiante(estudiante)

    def obtener_estudiante_por_identificacion(
        self,
        db: Session,
        identificacion: str,
    ) -> Dict[str, Any]:
        ident_clean = _require_non_empty(identificacion, "identificacion", "identificacion")
        estudiante = self.estudiante_repo.find_by_identificacion(db, ident_clean)
        if estudiante is None:
            raise SGEException(
                status_code=404,
                codigo=404,
                mensaje=f"No se encontró un estudiante con identificación '{ident_clean}'",
                campo="identificacion",
            )
        return self.serialize_estudiante(estudiante)

    def actualizar_estudiante(
        self,
        db: Session,
        id_estudiante: int,
        *,
        identificacion: Optional[str] = None,
        nombres: Optional[str] = None,
        apellidos: Optional[str] = None,
        fecha_nacimiento: Optional[date] = None,
        direccion: Optional[str] = None,
        contacto: Optional[str] = None,
        representante_legal: Optional[str] = None,
    ) -> Dict[str, Any]:
        estudiante = self.estudiante_repo.find_by_id(db, id_estudiante)
        if estudiante is None:
            raise SGEException(
                status_code=404,
                codigo=404,
                mensaje=f"Estudiante con ID {id_estudiante} no encontrado",
                campo="id_estudiante",
            )

        if identificacion is not None:
            ident_clean = _require_non_empty(identificacion, "identificacion", "identificacion")
            if not validar_cedula_ecuatoriana(ident_clean):
                raise SGEException(
                    status_code=400,
                    codigo=400,
                    mensaje="La cédula ecuatoriana ingresada no es válida (debe contener 10 dígitos y cumplir el dígito verificador)",
                    campo="identificacion",
                )
            existente = self.estudiante_repo.find_by_identificacion(db, ident_clean)
            if existente is not None and existente.id_estudiante != id_estudiante:
                raise SGEException(
                    status_code=409,
                    codigo=409,
                    mensaje=f"Ya existe otro estudiante registrado con la identificación {ident_clean}",
                    campo="identificacion",
                )
            estudiante.identificacion = ident_clean

        if nombres is not None:
            estudiante.nombres = _require_non_empty(nombres, "nombres", "nombres")
        if apellidos is not None:
            estudiante.apellidos = _require_non_empty(apellidos, "apellidos", "apellidos")
        if fecha_nacimiento is not None:
            if fecha_nacimiento > date.today():
                raise SGEException(
                    status_code=400,
                    codigo=400,
                    mensaje="La fecha de nacimiento no puede ser posterior a la fecha actual",
                    campo="fecha_nacimiento",
                )
            estudiante.fecha_nacimiento = fecha_nacimiento
        if direccion is not None:
            estudiante.direccion = _require_non_empty(direccion, "direccion", "direccion")
        if contacto is not None:
            estudiante.contacto = _require_non_empty(contacto, "contacto", "contacto")
        if representante_legal is not None:
            estudiante.representante_legal = _require_non_empty(
                representante_legal, "representante_legal", "representante_legal"
            )

        self.estudiante_repo.save(db, estudiante)
        return self.serialize_estudiante(estudiante)

    # ------------------------------------------------------------------
    # RF-008 y RF-009: Docentes
    # ------------------------------------------------------------------
    def crear_docente(
        self,
        db: Session,
        *,
        identificacion: str,
        nombres: str,
        apellidos: str,
        contacto: str,
        formacion_academica: str,
        especialidad: str,
        estado: str = "ACTIVO",
        id_usuario: Optional[int] = None,
    ) -> Dict[str, Any]:
        ident_clean = _require_non_empty(identificacion, "identificacion", "identificacion")
        nombres_clean = _require_non_empty(nombres, "nombres", "nombres")
        apellidos_clean = _require_non_empty(apellidos, "apellidos", "apellidos")
        contacto_clean = _require_non_empty(contacto, "contacto", "contacto")
        formacion_clean = _require_non_empty(
            formacion_academica, "formacion_academica", "formacion_academica"
        )
        especialidad_clean = _require_non_empty(especialidad, "especialidad", "especialidad")
        estado_clean = _validate_estado(estado, default="ACTIVO")

        if not validar_cedula_ecuatoriana(ident_clean):
            raise SGEException(
                status_code=400,
                codigo=400,
                mensaje="La cédula ecuatoriana ingresada no es válida (debe contener 10 dígitos y cumplir el dígito verificador)",
                campo="identificacion",
            )

        existente = self.docente_repo.find_by_identificacion(db, ident_clean)
        if existente is not None:
            raise SGEException(
                status_code=409,
                codigo=409,
                mensaje=(
                    f"Ya existe un docente registrado con la identificación "
                    f"{ident_clean} (ID: {existente.id_docente})"
                ),
                campo="identificacion",
            )

        if id_usuario is not None:
            if self.usuario_repo.find_by_id(db, id_usuario) is None:
                raise SGEException(
                    status_code=404,
                    codigo=404,
                    mensaje=f"No existe el usuario con ID {id_usuario}",
                    campo="id_usuario",
                )
            vinculado = self.docente_repo.find_by_id_usuario(db, id_usuario)
            if vinculado is not None:
                raise SGEException(
                    status_code=409,
                    codigo=409,
                    mensaje=f"El usuario con ID {id_usuario} ya está vinculado al docente ID {vinculado.id_docente}",
                    campo="id_usuario",
                )

        docente = Docente(
            identificacion=ident_clean,
            nombres=nombres_clean,
            apellidos=apellidos_clean,
            contacto=contacto_clean,
            formacion_academica=formacion_clean,
            especialidad=especialidad_clean,
            estado=estado_clean,
            id_usuario=id_usuario,
        )
        self.docente_repo.save(db, docente)
        return self.serialize_docente(docente)

    def buscar_docentes(
        self,
        db: Session,
        q: Optional[str] = None,
        identificacion: Optional[str] = None,
        especialidad: Optional[str] = None,
        estado: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        ident_clean = identificacion.strip() if isinstance(identificacion, str) and identificacion.strip() else None
        q_clean = q.strip() if isinstance(q, str) and q.strip() else None
        esp_clean = especialidad.strip() if isinstance(especialidad, str) and especialidad.strip() else None
        estado_clean = _validate_estado(estado) if estado is not None else None
        docentes = self.docente_repo.search(
            db,
            q=q_clean,
            identificacion=ident_clean,
            especialidad=esp_clean,
            estado=estado_clean,
        )
        return [self.serialize_docente(d) for d in docentes]

    def obtener_docente(self, db: Session, id_docente: int) -> Dict[str, Any]:
        docente = self.docente_repo.find_by_id(db, id_docente)
        if docente is None:
            raise SGEException(
                status_code=404,
                codigo=404,
                mensaje=f"Docente con ID {id_docente} no encontrado",
                campo="id_docente",
            )
        return self.serialize_docente(docente)

    def actualizar_docente(
        self,
        db: Session,
        id_docente: int,
        *,
        identificacion: Optional[str] = None,
        nombres: Optional[str] = None,
        apellidos: Optional[str] = None,
        contacto: Optional[str] = None,
        formacion_academica: Optional[str] = None,
        especialidad: Optional[str] = None,
        estado: Optional[str] = None,
        id_usuario: Optional[int] = None,
        actualizar_usuario_vinculado: bool = False,
    ) -> Dict[str, Any]:
        docente = self.docente_repo.find_by_id(db, id_docente)
        if docente is None:
            raise SGEException(
                status_code=404,
                codigo=404,
                mensaje=f"Docente con ID {id_docente} no encontrado",
                campo="id_docente",
            )

        if identificacion is not None:
            ident_clean = _require_non_empty(identificacion, "identificacion", "identificacion")
            if not validar_cedula_ecuatoriana(ident_clean):
                raise SGEException(
                    status_code=400,
                    codigo=400,
                    mensaje="La cédula ecuatoriana ingresada no es válida (debe contener 10 dígitos y cumplir el dígito verificador)",
                    campo="identificacion",
                )
            existente = self.docente_repo.find_by_identificacion(db, ident_clean)
            if existente is not None and existente.id_docente != id_docente:
                raise SGEException(
                    status_code=409,
                    codigo=409,
                    mensaje=f"Ya existe otro docente con la identificación {ident_clean}",
                    campo="identificacion",
                )
            docente.identificacion = ident_clean

        if nombres is not None:
            docente.nombres = _require_non_empty(nombres, "nombres", "nombres")
        if apellidos is not None:
            docente.apellidos = _require_non_empty(apellidos, "apellidos", "apellidos")
        if contacto is not None:
            docente.contacto = _require_non_empty(contacto, "contacto", "contacto")
        if formacion_academica is not None:
            docente.formacion_academica = _require_non_empty(
                formacion_academica, "formacion_academica", "formacion_academica"
            )
        if especialidad is not None:
            docente.especialidad = _require_non_empty(especialidad, "especialidad", "especialidad")
        if estado is not None:
            docente.estado = _validate_estado(estado)

        if actualizar_usuario_vinculado or id_usuario is not None:
            if id_usuario is not None:
                if self.usuario_repo.find_by_id(db, id_usuario) is None:
                    raise SGEException(
                        status_code=404,
                        codigo=404,
                        mensaje=f"No existe el usuario con ID {id_usuario}",
                        campo="id_usuario",
                    )
                vinculado = self.docente_repo.find_by_id_usuario(db, id_usuario)
                if vinculado is not None and vinculado.id_docente != id_docente:
                    raise SGEException(
                        status_code=409,
                        codigo=409,
                        mensaje=f"El usuario con ID {id_usuario} ya está vinculado a otro docente",
                        campo="id_usuario",
                    )
            docente.id_usuario = id_usuario

        self.docente_repo.save(db, docente)
        return self.serialize_docente(docente)


config_service = ConfigService()
