"""Repositorios de acceso a datos para Configuración, Personas y Plan Contable."""

from typing import List, Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.model.config_models import (
    CuentaContable,
    Docente,
    Estudiante,
    ParametroGeneral,
    Perfil,
    PerfilPermiso,
    Permiso,
    Usuario,
)
from app.repository.base_repository import CrudRepository


class PerfilRepository(CrudRepository[Perfil]):
    def __init__(self) -> None:
        super().__init__(Perfil)

    def find_by_nombre(self, db: Session, nombre: str) -> Optional[Perfil]:
        return (
            db.query(Perfil)
            .options(joinedload(Perfil.permisos))
            .filter(func.lower(Perfil.nombre) == nombre.strip().lower())
            .first()
        )

    def find_all_with_permisos(self, db: Session) -> List[Perfil]:
        return (
            db.query(Perfil)
            .options(joinedload(Perfil.permisos))
            .order_by(Perfil.id_perfil.asc())
            .all()
        )

    def find_by_id_with_permisos(self, db: Session, id_perfil: int) -> Optional[Perfil]:
        return (
            db.query(Perfil)
            .options(joinedload(Perfil.permisos))
            .filter(Perfil.id_perfil == id_perfil)
            .first()
        )


class PermisoRepository(CrudRepository[Permiso]):
    def __init__(self) -> None:
        super().__init__(Permiso)

    def find_by_nombre(self, db: Session, nombre: str) -> Optional[Permiso]:
        return (
            db.query(Permiso)
            .filter(func.lower(Permiso.nombre) == nombre.strip().lower())
            .first()
        )

    def find_by_ids(self, db: Session, permiso_ids: List[int]) -> List[Permiso]:
        if not permiso_ids:
            return []
        return (
            db.query(Permiso)
            .filter(Permiso.id_permiso.in_(permiso_ids))
            .order_by(Permiso.id_permiso.asc())
            .all()
        )


class PerfilPermisoRepository(CrudRepository[PerfilPermiso]):
    def __init__(self) -> None:
        super().__init__(PerfilPermiso)

    def find_by_perfil(self, db: Session, id_perfil: int) -> List[PerfilPermiso]:
        return (
            db.query(PerfilPermiso)
            .filter(PerfilPermiso.id_perfil == id_perfil)
            .all()
        )


class UsuarioRepository(CrudRepository[Usuario]):
    def __init__(self) -> None:
        super().__init__(Usuario)

    def find_by_id_with_perfil(self, db: Session, id_usuario: int) -> Optional[Usuario]:
        return (
            db.query(Usuario)
            .options(joinedload(Usuario.perfil).joinedload(Perfil.permisos))
            .filter(Usuario.id_usuario == id_usuario)
            .first()
        )

    def find_by_nombre_usuario(self, db: Session, nombre_usuario: str) -> Optional[Usuario]:
        return (
            db.query(Usuario)
            .options(joinedload(Usuario.perfil).joinedload(Perfil.permisos))
            .filter(func.lower(Usuario.nombre_usuario) == nombre_usuario.strip().lower())
            .first()
        )

    def find_by_correo(self, db: Session, correo: str) -> Optional[Usuario]:
        return (
            db.query(Usuario)
            .filter(func.lower(Usuario.correo) == correo.strip().lower())
            .first()
        )

    def search(
        self,
        db: Session,
        q: Optional[str] = None,
        estado: Optional[str] = None,
        id_perfil: Optional[int] = None,
    ) -> List[Usuario]:
        query = db.query(Usuario).options(joinedload(Usuario.perfil).joinedload(Perfil.permisos))
        if q:
            pattern = f"%{q.strip().lower()}%"
            nombre_completo = func.lower(Usuario.nombres + " " + Usuario.apellidos)
            query = query.filter(
                or_(
                    func.lower(Usuario.nombres).like(pattern),
                    func.lower(Usuario.apellidos).like(pattern),
                    func.lower(Usuario.nombre_usuario).like(pattern),
                    func.lower(Usuario.correo).like(pattern),
                    nombre_completo.like(pattern),
                )
            )
        if estado:
            query = query.filter(func.upper(Usuario.estado) == estado.strip().upper())
        if id_perfil is not None:
            query = query.filter(Usuario.id_perfil == id_perfil)
        return query.order_by(Usuario.id_usuario.asc()).all()


class DocenteRepository(CrudRepository[Docente]):
    def __init__(self) -> None:
        super().__init__(Docente)

    def find_by_identificacion(self, db: Session, identificacion: str) -> Optional[Docente]:
        return (
            db.query(Docente)
            .filter(Docente.identificacion == identificacion.strip())
            .first()
        )

    def find_by_id_usuario(self, db: Session, id_usuario: int) -> Optional[Docente]:
        return (
            db.query(Docente)
            .filter(Docente.id_usuario == id_usuario)
            .first()
        )

    def search(
        self,
        db: Session,
        q: Optional[str] = None,
        identificacion: Optional[str] = None,
        especialidad: Optional[str] = None,
        estado: Optional[str] = None,
    ) -> List[Docente]:
        query = db.query(Docente)
        if identificacion:
            query = query.filter(Docente.identificacion == identificacion.strip())
        if q:
            pattern = f"%{q.strip().lower()}%"
            nombre_completo = func.lower(Docente.nombres + " " + Docente.apellidos)
            query = query.filter(
                or_(
                    func.lower(Docente.identificacion).like(pattern),
                    func.lower(Docente.nombres).like(pattern),
                    func.lower(Docente.apellidos).like(pattern),
                    func.lower(Docente.especialidad).like(pattern),
                    nombre_completo.like(pattern),
                )
            )
        if especialidad:
            esp_pattern = f"%{especialidad.strip().lower()}%"
            query = query.filter(func.lower(Docente.especialidad).like(esp_pattern))
        if estado:
            query = query.filter(func.upper(Docente.estado) == estado.strip().upper())
        return query.order_by(Docente.id_docente.asc()).all()


class EstudianteRepository(CrudRepository[Estudiante]):
    def __init__(self) -> None:
        super().__init__(Estudiante)

    def find_by_identificacion(self, db: Session, identificacion: str) -> Optional[Estudiante]:
        return (
            db.query(Estudiante)
            .filter(Estudiante.identificacion == identificacion.strip())
            .first()
        )

    def search(
        self,
        db: Session,
        q: Optional[str] = None,
        identificacion: Optional[str] = None,
    ) -> List[Estudiante]:
        query = db.query(Estudiante)
        if identificacion:
            query = query.filter(Estudiante.identificacion == identificacion.strip())
        if q:
            pattern = f"%{q.strip().lower()}%"
            nombre_completo = func.lower(Estudiante.nombres + " " + Estudiante.apellidos)
            query = query.filter(
                or_(
                    func.lower(Estudiante.identificacion).like(pattern),
                    func.lower(Estudiante.nombres).like(pattern),
                    func.lower(Estudiante.apellidos).like(pattern),
                    func.lower(Estudiante.representante_legal).like(pattern),
                    nombre_completo.like(pattern),
                )
            )
        return query.order_by(Estudiante.id_estudiante.asc()).all()


class ParametroGeneralRepository(CrudRepository[ParametroGeneral]):
    def __init__(self) -> None:
        super().__init__(ParametroGeneral)

    def find_by_clave(self, db: Session, clave: str) -> Optional[ParametroGeneral]:
        return (
            db.query(ParametroGeneral)
            .filter(func.upper(ParametroGeneral.clave) == clave.strip().upper())
            .first()
        )

    def find_all_ordered(self, db: Session) -> List[ParametroGeneral]:
        return db.query(ParametroGeneral).order_by(ParametroGeneral.clave.asc()).all()


class CuentaContableRepository(CrudRepository[CuentaContable]):
    def __init__(self) -> None:
        super().__init__(CuentaContable)

    def find_by_codigo(self, db: Session, codigo: str) -> Optional[CuentaContable]:
        return (
            db.query(CuentaContable)
            .filter(CuentaContable.codigo == codigo.strip())
            .first()
        )

    def find_all_ordered(self, db: Session) -> List[CuentaContable]:
        return db.query(CuentaContable).order_by(CuentaContable.codigo.asc()).all()

    def search(
        self,
        db: Session,
        q: Optional[str] = None,
        clasificacion: Optional[str] = None,
    ) -> List[CuentaContable]:
        query = db.query(CuentaContable)
        if q:
            pattern = f"%{q.strip().lower()}%"
            query = query.filter(
                or_(
                    func.lower(CuentaContable.codigo).like(pattern),
                    func.lower(CuentaContable.nombre).like(pattern),
                )
            )
        if clasificacion:
            query = query.filter(
                func.upper(CuentaContable.clasificacion) == clasificacion.strip().upper()
            )
        return query.order_by(CuentaContable.codigo.asc()).all()
