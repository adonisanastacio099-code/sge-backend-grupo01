"""Controlador REST FastAPI para Autenticación y módulos RF-001 a RF-009."""

from datetime import date, datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.config.database import get_db
from app.config.security import get_current_user, require_roles
from app.response.response_rest import ResponseRest, ok_response
from app.service.config_service import config_service

router = APIRouter(prefix="/api/v1")


# ======================================================================
# Esquemas Pydantic (Request / Response)
# ======================================================================
class LoginRequest(BaseModel):
    nombre_usuario: str = Field(..., examples=["admin"])
    contrasena: str = Field(..., examples=["Admin123*"])


class PermisoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id_permiso: int
    nombre: str
    descripcion: Optional[str] = None


class PermisoCreate(BaseModel):
    nombre: str = Field(..., examples=["gestionar_usuarios"])
    descripcion: Optional[str] = Field(default=None, examples=["Permite crear y actualizar usuarios"])


class PerfilOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id_perfil: int
    nombre: str
    descripcion: Optional[str] = None
    permisos: List[PermisoOut] = Field(default_factory=list)


class PerfilCreate(BaseModel):
    nombre: str = Field(..., examples=["Auditor interno"])
    descripcion: Optional[str] = Field(default=None, examples=["Perfil de solo lectura para auditoría"])
    permiso_ids: Optional[List[int]] = Field(default=None)


class PerfilUpdate(BaseModel):
    nombre: Optional[str] = None
    descripcion: Optional[str] = None


class PerfilPermisosAssignRequest(BaseModel):
    permiso_ids: List[int] = Field(..., examples=[[1, 2]])


class UsuarioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id_usuario: int
    nombres: str
    apellidos: str
    correo: str
    nombre_usuario: str
    estado: str
    fecha_modificacion: datetime
    id_perfil: int
    perfil: Optional[PerfilOut] = None


class LoginOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    usuario: UsuarioOut


class UsuarioCreate(BaseModel):
    nombres: str = Field(..., examples=["Adonis Ariel"])
    apellidos: str = Field(..., examples=["Anastasio Montalván"])
    correo: str = Field(..., examples=["adonis.anastasio@ups.edu.ec"])
    nombre_usuario: str = Field(..., examples=["aanastasio"])
    contrasena: str = Field(..., examples=["ClaveSegura2027"])
    id_perfil: int = Field(..., examples=[1])
    estado: str = Field(default="ACTIVO", examples=["ACTIVO"])


class UsuarioUpdate(BaseModel):
    nombres: Optional[str] = None
    apellidos: Optional[str] = None
    correo: Optional[str] = None
    nombre_usuario: Optional[str] = None
    contrasena: Optional[str] = None
    estado: Optional[str] = None
    id_perfil: Optional[int] = None


class CuentaContableOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id_cuenta: int
    codigo: str
    nombre: str
    clasificacion: str
    id_cuenta_padre: Optional[int] = None


class CuentaContableCreate(BaseModel):
    codigo: str = Field(..., examples=["1.1.01"])
    nombre: str = Field(..., examples=["Caja General"])
    clasificacion: str = Field(..., examples=["ACTIVO"])
    id_cuenta_padre: Optional[int] = Field(default=None)


class CuentaContableUpdate(BaseModel):
    codigo: Optional[str] = None
    nombre: Optional[str] = None
    clasificacion: Optional[str] = None
    id_cuenta_padre: Optional[int] = None


class ParametroGeneralOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id_parametro_general: int
    clave: str
    valor: str


class ParametroGeneralCreate(BaseModel):
    clave: str = Field(..., examples=["ESCALA_MAX"])
    valor: str = Field(..., examples=["10"])


class ParametroGeneralUpdate(BaseModel):
    clave: Optional[str] = None
    valor: str = Field(..., examples=["10"])


class ParametroValorUpdate(BaseModel):
    valor: str = Field(..., examples=["10"])


class EstudianteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id_estudiante: int
    identificacion: str
    nombres: str
    apellidos: str
    fecha_nacimiento: date
    direccion: str
    contacto: str
    representante_legal: str


class EstudianteCreate(BaseModel):
    identificacion: str = Field(..., examples=["1710034065"])
    nombres: str = Field(..., examples=["Mateo Sebastián"])
    apellidos: str = Field(..., examples=["Pérez Gómez"])
    fecha_nacimiento: date = Field(..., examples=["2012-05-14"])
    direccion: str = Field(..., examples=["Av. 12 de Octubre y Patria, Quito"])
    contacto: str = Field(..., examples=["0991234567"])
    representante_legal: str = Field(..., examples=["Carlos Pérez"])


class EstudianteUpdate(BaseModel):
    identificacion: Optional[str] = None
    nombres: Optional[str] = None
    apellidos: Optional[str] = None
    fecha_nacimiento: Optional[date] = None
    direccion: Optional[str] = None
    contacto: Optional[str] = None
    representante_legal: Optional[str] = None


class DocenteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id_docente: int
    identificacion: str
    nombres: str
    apellidos: str
    contacto: str
    formacion_academica: str
    especialidad: str
    estado: str
    id_usuario: Optional[int] = None


class DocenteCreate(BaseModel):
    identificacion: str = Field(..., examples=["0912345675"])
    nombres: str = Field(..., examples=["María Fernanda"])
    apellidos: str = Field(..., examples=["López Vera"])
    contacto: str = Field(..., examples=["0987654321"])
    formacion_academica: str = Field(..., examples=["Magíster en Educación Matemática"])
    especialidad: str = Field(..., examples=["Matemáticas"])
    estado: str = Field(default="ACTIVO", examples=["ACTIVO"])
    id_usuario: Optional[int] = Field(default=None)


class DocenteUpdate(BaseModel):
    identificacion: Optional[str] = None
    nombres: Optional[str] = None
    apellidos: Optional[str] = None
    contacto: Optional[str] = None
    formacion_academica: Optional[str] = None
    especialidad: Optional[str] = None
    estado: Optional[str] = None
    id_usuario: Optional[int] = None


# ======================================================================
# 1. Autenticación
# ======================================================================
@router.post(
    "/auth/login",
    response_model=ResponseRest[LoginOut],
    tags=["Autenticación"],
    summary="Iniciar sesión y obtener token Bearer JWT",
    description="Autentica un usuario activo del SGE mediante nombre_usuario y contraseña, devolviendo un token JWT HS256 y los datos de su perfil.",
)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    result = config_service.login(
        db,
        nombre_usuario=payload.nombre_usuario,
        contrasena=payload.contrasena,
    )
    return ok_response([result])


@router.get(
    "/auth/me",
    response_model=ResponseRest[UsuarioOut],
    tags=["Autenticación"],
    summary="Consultar usuario autenticado actual",
    description="Devuelve la información del usuario autenticado actualmente junto con su perfil y permisos.",
)
def get_me(current_user=Depends(get_current_user)):
    return ok_response([config_service.serialize_usuario(current_user)])


# ======================================================================
# 2. Configuración: Usuarios (RF-001, RF-002)
# ======================================================================
@router.post(
    "/usuarios",
    response_model=ResponseRest[UsuarioOut],
    status_code=status.HTTP_201_CREATED,
    tags=["Configuración"],
    summary="Registrar usuario interno (RF-001)",
    description="Crea un nuevo usuario del SGE validando formato de correo, unicidad de nombre_usuario, existencia de perfil y almacenamiento seguro con hash PBKDF2.",
)
def crear_usuario(
    payload: UsuarioCreate,
    db: Session = Depends(get_db),
    _current_user=Depends(require_roles("Administrador")),
):
    creado = config_service.crear_usuario(
        db,
        nombres=payload.nombres,
        apellidos=payload.apellidos,
        correo=payload.correo,
        nombre_usuario=payload.nombre_usuario,
        contrasena=payload.contrasena,
        id_perfil=payload.id_perfil,
        estado=payload.estado,
    )
    return ok_response([creado])


@router.get(
    "/usuarios",
    response_model=ResponseRest[UsuarioOut],
    tags=["Configuración"],
    summary="Listar y buscar usuarios (RF-002)",
    description="Lista usuarios del SGE o filtra por criterio textual `q` (mínimo 3 caracteres), estado o id_perfil.",
)
def listar_usuarios(
    q: Optional[str] = Query(
        default=None,
        description="Filtro parcial por nombres, apellidos, nombre_usuario o correo (mínimo 3 caracteres)",
    ),
    estado: Optional[str] = Query(default=None, description="ACTIVO o INACTIVO"),
    id_perfil: Optional[int] = Query(default=None, description="ID del perfil"),
    db: Session = Depends(get_db),
    _current_user=Depends(require_roles("Administrador", "Director")),
):
    usuarios = config_service.buscar_usuarios(db, q=q, estado=estado, id_perfil=id_perfil)
    return ok_response(usuarios)


@router.get(
    "/usuarios/{id_usuario}",
    response_model=ResponseRest[UsuarioOut],
    tags=["Configuración"],
    summary="Obtener usuario por ID (RF-002)",
    description="Consulta el detalle de un usuario específico junto con su perfil.",
)
def obtener_usuario(
    id_usuario: int,
    db: Session = Depends(get_db),
    _current_user=Depends(require_roles("Administrador", "Director")),
):
    usuario = config_service.obtener_usuario(db, id_usuario)
    return ok_response([usuario])


@router.put(
    "/usuarios/{id_usuario}",
    response_model=ResponseRest[UsuarioOut],
    tags=["Configuración"],
    summary="Actualizar datos de usuario (RF-002)",
    description="Actualiza los datos, estado, contraseña o perfil de un usuario registrando automáticamente la fecha_modificacion.",
)
def actualizar_usuario(
    id_usuario: int,
    payload: UsuarioUpdate,
    db: Session = Depends(get_db),
    _current_user=Depends(require_roles("Administrador")),
):
    actualizado = config_service.actualizar_usuario(
        db,
        id_usuario,
        nombres=payload.nombres,
        apellidos=payload.apellidos,
        correo=payload.correo,
        nombre_usuario=payload.nombre_usuario,
        contrasena=payload.contrasena,
        estado=payload.estado,
        id_perfil=payload.id_perfil,
    )
    return ok_response([actualizado])


# ======================================================================
# 3. Configuración: Perfiles y Permisos (RF-003)
# ======================================================================
@router.get(
    "/perfiles",
    response_model=ResponseRest[PerfilOut],
    tags=["Configuración"],
    summary="Listar perfiles y sus permisos (RF-003)",
    description="Retorna todos los perfiles configurados junto con los permisos asignados a cada perfil.",
)
def listar_perfiles(
    db: Session = Depends(get_db),
    _current_user=Depends(require_roles("Administrador", "Director")),
):
    return ok_response(config_service.listar_perfiles(db))


@router.get(
    "/perfiles/{id_perfil}",
    response_model=ResponseRest[PerfilOut],
    tags=["Configuración"],
    summary="Obtener perfil por ID (RF-003)",
)
def obtener_perfil(
    id_perfil: int,
    db: Session = Depends(get_db),
    _current_user=Depends(require_roles("Administrador", "Director")),
):
    return ok_response([config_service.obtener_perfil(db, id_perfil)])


@router.post(
    "/perfiles",
    response_model=ResponseRest[PerfilOut],
    status_code=status.HTTP_201_CREATED,
    tags=["Configuración"],
    summary="Crear perfil de acceso (RF-003)",
    description="Registra un nuevo perfil único en el SGE y opcionalmente le asigna permisos existentes.",
)
def crear_perfil(
    payload: PerfilCreate,
    db: Session = Depends(get_db),
    _current_user=Depends(require_roles("Administrador")),
):
    perfil = config_service.crear_perfil(
        db,
        nombre=payload.nombre,
        descripcion=payload.descripcion,
        permiso_ids=payload.permiso_ids,
    )
    return ok_response([perfil])


@router.put(
    "/perfiles/{id_perfil}",
    response_model=ResponseRest[PerfilOut],
    tags=["Configuración"],
    summary="Modificar perfil existente (RF-003)",
)
def actualizar_perfil(
    id_perfil: int,
    payload: PerfilUpdate,
    db: Session = Depends(get_db),
    _current_user=Depends(require_roles("Administrador")),
):
    perfil = config_service.actualizar_perfil(
        db,
        id_perfil,
        nombre=payload.nombre,
        descripcion=payload.descripcion,
    )
    return ok_response([perfil])


@router.put(
    "/perfiles/{id_perfil}/permisos",
    response_model=ResponseRest[PerfilOut],
    tags=["Configuración"],
    summary="Asignar permisos a un perfil (RF-003)",
    description="Reemplaza la lista de permisos asignados a un perfil específico para controlar el acceso RBAC.",
)
def asignar_permisos_perfil(
    id_perfil: int,
    payload: PerfilPermisosAssignRequest,
    db: Session = Depends(get_db),
    _current_user=Depends(require_roles("Administrador")),
):
    perfil = config_service.asignar_permisos_a_perfil(db, id_perfil, payload.permiso_ids)
    return ok_response([perfil])


@router.get(
    "/permisos",
    response_model=ResponseRest[PermisoOut],
    tags=["Configuración"],
    summary="Listar permisos disponibles (RF-003)",
)
def listar_permisos(
    db: Session = Depends(get_db),
    _current_user=Depends(require_roles("Administrador", "Director")),
):
    return ok_response(config_service.listar_permisos(db))


@router.post(
    "/permisos",
    response_model=ResponseRest[PermisoOut],
    status_code=status.HTTP_201_CREATED,
    tags=["Configuración"],
    summary="Crear permiso del sistema (RF-003)",
)
def crear_permiso(
    payload: PermisoCreate,
    db: Session = Depends(get_db),
    _current_user=Depends(require_roles("Administrador")),
):
    permiso = config_service.crear_permiso(
        db,
        nombre=payload.nombre,
        descripcion=payload.descripcion,
    )
    return ok_response([permiso])


# ======================================================================
# 4. Configuración: Plan de Cuentas Contables (RF-004)
# ======================================================================
@router.get(
    "/cuentas-contables",
    response_model=ResponseRest[CuentaContableOut],
    tags=["Configuración"],
    summary="Consultar plan de cuentas contables (RF-004)",
    description="Lista las cuentas contables ordenadas jerárquicamente por código, con filtros opcionales por búsqueda o clasificación.",
)
def listar_cuentas_contables(
    q: Optional[str] = Query(default=None, description="Búsqueda parcial por código o nombre"),
    clasificacion: Optional[str] = Query(default=None, description="ACTIVO, PASIVO, PATRIMONIO, INGRESOS, EGRESOS"),
    db: Session = Depends(get_db),
    _current_user=Depends(require_roles("Administrador", "Personal administrativo", "Director")),
):
    return ok_response(config_service.listar_cuentas(db, q=q, clasificacion=clasificacion))


@router.get(
    "/cuentas-contables/{id_cuenta}",
    response_model=ResponseRest[CuentaContableOut],
    tags=["Configuración"],
    summary="Obtener cuenta contable por ID (RF-004)",
)
def obtener_cuenta_contable(
    id_cuenta: int,
    db: Session = Depends(get_db),
    _current_user=Depends(require_roles("Administrador", "Personal administrativo", "Director")),
):
    return ok_response([config_service.obtener_cuenta(db, id_cuenta)])


@router.post(
    "/cuentas-contables",
    response_model=ResponseRest[CuentaContableOut],
    status_code=status.HTTP_201_CREATED,
    tags=["Configuración"],
    summary="Registrar cuenta en el plan contable (RF-004)",
    description="Crea una cuenta contable validando código jerárquico numérico, unicidad del código y existencia de cuenta padre si se especifica.",
)
def crear_cuenta_contable(
    payload: CuentaContableCreate,
    db: Session = Depends(get_db),
    _current_user=Depends(require_roles("Administrador", "Personal administrativo")),
):
    cuenta = config_service.crear_cuenta(
        db,
        codigo=payload.codigo,
        nombre=payload.nombre,
        clasificacion=payload.clasificacion,
        id_cuenta_padre=payload.id_cuenta_padre,
    )
    return ok_response([cuenta])


@router.put(
    "/cuentas-contables/{id_cuenta}",
    response_model=ResponseRest[CuentaContableOut],
    tags=["Configuración"],
    summary="Modificar cuenta contable (RF-004)",
)
def actualizar_cuenta_contable(
    id_cuenta: int,
    payload: CuentaContableUpdate,
    db: Session = Depends(get_db),
    _current_user=Depends(require_roles("Administrador", "Personal administrativo")),
):
    campos_enviados = payload.model_fields_set
    cuenta = config_service.actualizar_cuenta(
        db,
        id_cuenta,
        codigo=payload.codigo,
        nombre=payload.nombre,
        clasificacion=payload.clasificacion,
        id_cuenta_padre=payload.id_cuenta_padre,
        actualizar_padre="id_cuenta_padre" in campos_enviados,
    )
    return ok_response([cuenta])


# ======================================================================
# 5. Configuración: Parámetros Generales (RF-005)
# ======================================================================
@router.get(
    "/parametros",
    response_model=ResponseRest[ParametroGeneralOut],
    tags=["Configuración"],
    summary="Listar parámetros generales (RF-005)",
    description="Consulta todos los parámetros generales vigentes del SGE.",
)
def listar_parametros(
    db: Session = Depends(get_db),
    _current_user=Depends(
        require_roles("Administrador", "Director", "Coordinador académico", "Personal administrativo")
    ),
):
    return ok_response(config_service.listar_parametros(db))


@router.put(
    "/parametros/clave/{clave}",
    response_model=ResponseRest[ParametroGeneralOut],
    tags=["Configuración"],
    summary="Crear o actualizar parámetro general por clave (RF-005)",
    description="Registra o modifica un parámetro por su clave con aplicación inmediata en los demás módulos del sistema.",
)
def upsert_parametro_por_clave(
    clave: str,
    payload: ParametroValorUpdate,
    db: Session = Depends(get_db),
    _current_user=Depends(require_roles("Administrador")),
):
    parametro = config_service.upsert_parametro_por_clave(db, clave=clave, valor=payload.valor)
    return ok_response([parametro])


@router.get(
    "/parametros/{clave}",
    response_model=ResponseRest[ParametroGeneralOut],
    tags=["Configuración"],
    summary="Consultar parámetro general por clave (RF-005)",
)
def obtener_parametro_por_clave(
    clave: str,
    db: Session = Depends(get_db),
    _current_user=Depends(
        require_roles("Administrador", "Director", "Coordinador académico", "Personal administrativo")
    ),
):
    return ok_response([config_service.obtener_parametro_por_clave(db, clave)])


@router.post(
    "/parametros",
    response_model=ResponseRest[ParametroGeneralOut],
    status_code=status.HTTP_201_CREATED,
    tags=["Configuración"],
    summary="Registrar parámetro general (RF-005)",
)
def crear_parametro(
    payload: ParametroGeneralCreate,
    db: Session = Depends(get_db),
    _current_user=Depends(require_roles("Administrador")),
):
    parametro = config_service.crear_parametro(db, clave=payload.clave, valor=payload.valor)
    return ok_response([parametro])


@router.put(
    "/parametros/{id_parametro_general}",
    response_model=ResponseRest[ParametroGeneralOut],
    tags=["Configuración"],
    summary="Modificar parámetro general por ID (RF-005)",
)
def actualizar_parametro(
    id_parametro_general: int,
    payload: ParametroGeneralUpdate,
    db: Session = Depends(get_db),
    _current_user=Depends(require_roles("Administrador")),
):
    parametro = config_service.actualizar_parametro(
        db,
        id_parametro_general,
        valor=payload.valor,
        clave=payload.clave,
    )
    return ok_response([parametro])


# ======================================================================
# 6. Inscripciones - Estudiantes (RF-006, RF-007)
# ======================================================================
@router.post(
    "/estudiantes",
    response_model=ResponseRest[EstudianteOut],
    status_code=status.HTTP_201_CREATED,
    tags=["Inscripciones - Estudiantes"],
    summary="Registrar estudiante (RF-006)",
    description="Registra un nuevo estudiante validando cédula ecuatoriana de 10 dígitos (DA-02) y unicidad de identificación con mensaje controlado.",
)
def crear_estudiante(
    payload: EstudianteCreate,
    db: Session = Depends(get_db),
    _current_user=Depends(require_roles("Personal administrativo", "Administrador")),
):
    estudiante = config_service.crear_estudiante(
        db,
        identificacion=payload.identificacion,
        nombres=payload.nombres,
        apellidos=payload.apellidos,
        fecha_nacimiento=payload.fecha_nacimiento,
        direccion=payload.direccion,
        contacto=payload.contacto,
        representante_legal=payload.representante_legal,
    )
    return ok_response([estudiante])


@router.get(
    "/estudiantes",
    response_model=ResponseRest[EstudianteOut],
    tags=["Inscripciones - Estudiantes"],
    summary="Consultar y buscar estudiantes (RF-007)",
    description="Busca estudiantes por identificación exacta o por texto `q` en nombres/apellidos (mínimo 3 caracteres).",
)
def listar_estudiantes(
    q: Optional[str] = Query(
        default=None,
        description="Búsqueda parcial por nombres, apellidos o identificación (mínimo 3 caracteres)",
    ),
    identificacion: Optional[str] = Query(
        default=None,
        description="Búsqueda exacta por número de identificación",
    ),
    db: Session = Depends(get_db),
    _current_user=Depends(
        require_roles(
            "Personal administrativo",
            "Administrador",
            "Coordinador académico",
            "Director",
            "Docente",
        )
    ),
):
    return ok_response(config_service.buscar_estudiantes(db, q=q, identificacion=identificacion))


@router.get(
    "/estudiantes/identificacion/{identificacion}",
    response_model=ResponseRest[EstudianteOut],
    tags=["Inscripciones - Estudiantes"],
    summary="Consultar estudiante por identificación exacta (RF-007)",
)
def obtener_estudiante_por_identificacion(
    identificacion: str,
    db: Session = Depends(get_db),
    _current_user=Depends(
        require_roles(
            "Personal administrativo",
            "Administrador",
            "Coordinador académico",
            "Director",
            "Docente",
        )
    ),
):
    return ok_response([config_service.obtener_estudiante_por_identificacion(db, identificacion)])


@router.get(
    "/estudiantes/{id_estudiante}",
    response_model=ResponseRest[EstudianteOut],
    tags=["Inscripciones - Estudiantes"],
    summary="Consultar estudiante por ID (RF-007)",
)
def obtener_estudiante(
    id_estudiante: int,
    db: Session = Depends(get_db),
    _current_user=Depends(
        require_roles(
            "Personal administrativo",
            "Administrador",
            "Coordinador académico",
            "Director",
            "Docente",
        )
    ),
):
    return ok_response([config_service.obtener_estudiante(db, id_estudiante)])


@router.put(
    "/estudiantes/{id_estudiante}",
    response_model=ResponseRest[EstudianteOut],
    tags=["Inscripciones - Estudiantes"],
    summary="Actualizar datos de estudiante (RF-006)",
)
def actualizar_estudiante(
    id_estudiante: int,
    payload: EstudianteUpdate,
    db: Session = Depends(get_db),
    _current_user=Depends(require_roles("Personal administrativo", "Administrador")),
):
    estudiante = config_service.actualizar_estudiante(
        db,
        id_estudiante,
        identificacion=payload.identificacion,
        nombres=payload.nombres,
        apellidos=payload.apellidos,
        fecha_nacimiento=payload.fecha_nacimiento,
        direccion=payload.direccion,
        contacto=payload.contacto,
        representante_legal=payload.representante_legal,
    )
    return ok_response([estudiante])


# ======================================================================
# 7. Docentes (RF-008, RF-009)
# ======================================================================
@router.post(
    "/docentes",
    response_model=ResponseRest[DocenteOut],
    status_code=status.HTTP_201_CREATED,
    tags=["Docentes"],
    summary="Registrar docente (RF-008)",
    description="Registra un docente validando cédula ecuatoriana de 10 dígitos, unicidad de identificación y vínculo opcional único con un usuario.",
)
def crear_docente(
    payload: DocenteCreate,
    db: Session = Depends(get_db),
    _current_user=Depends(
        require_roles("Coordinador académico", "Administrador", "Personal administrativo")
    ),
):
    docente = config_service.crear_docente(
        db,
        identificacion=payload.identificacion,
        nombres=payload.nombres,
        apellidos=payload.apellidos,
        contacto=payload.contacto,
        formacion_academica=payload.formacion_academica,
        especialidad=payload.especialidad,
        estado=payload.estado,
        id_usuario=payload.id_usuario,
    )
    return ok_response([docente])


@router.get(
    "/docentes",
    response_model=ResponseRest[DocenteOut],
    tags=["Docentes"],
    summary="Consultar y buscar docentes (RF-009)",
    description="Consulta docentes mediante búsqueda exacta por identificación o búsqueda parcial por nombre, apellido, especialidad o estado.",
)
def listar_docentes(
    q: Optional[str] = Query(
        default=None,
        description="Búsqueda parcial por identificación, nombres, apellidos o especialidad",
    ),
    identificacion: Optional[str] = Query(default=None, description="Búsqueda exacta por cédula"),
    especialidad: Optional[str] = Query(default=None, description="Filtro parcial por especialidad"),
    estado: Optional[str] = Query(default=None, description="ACTIVO o INACTIVO"),
    db: Session = Depends(get_db),
    _current_user=Depends(
        require_roles(
            "Coordinador académico",
            "Administrador",
            "Personal administrativo",
            "Director",
            "Docente",
        )
    ),
):
    return ok_response(
        config_service.buscar_docentes(
            db,
            q=q,
            identificacion=identificacion,
            especialidad=especialidad,
            estado=estado,
        )
    )


@router.get(
    "/docentes/{id_docente}",
    response_model=ResponseRest[DocenteOut],
    tags=["Docentes"],
    summary="Consultar docente por ID (RF-009)",
)
def obtener_docente(
    id_docente: int,
    db: Session = Depends(get_db),
    _current_user=Depends(
        require_roles(
            "Coordinador académico",
            "Administrador",
            "Personal administrativo",
            "Director",
            "Docente",
        )
    ),
):
    return ok_response([config_service.obtener_docente(db, id_docente)])


@router.put(
    "/docentes/{id_docente}",
    response_model=ResponseRest[DocenteOut],
    tags=["Docentes"],
    summary="Actualizar datos de docente (RF-008)",
)
def actualizar_docente(
    id_docente: int,
    payload: DocenteUpdate,
    db: Session = Depends(get_db),
    _current_user=Depends(
        require_roles("Coordinador académico", "Administrador", "Personal administrativo")
    ),
):
    campos_enviados = payload.model_fields_set
    docente = config_service.actualizar_docente(
        db,
        id_docente,
        identificacion=payload.identificacion,
        nombres=payload.nombres,
        apellidos=payload.apellidos,
        contacto=payload.contacto,
        formacion_academica=payload.formacion_academica,
        especialidad=payload.especialidad,
        estado=payload.estado,
        id_usuario=payload.id_usuario,
        actualizar_usuario_vinculado="id_usuario" in campos_enviados,
    )
    return ok_response([docente])
