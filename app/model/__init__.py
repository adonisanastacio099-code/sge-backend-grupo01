"""Registro central de modelos ORM SQLAlchemy 2.0 del SGE.

Al importar este paquete se registran todas las entidades de los tres dominios
en `Base.metadata` para que `Base.metadata.create_all(...)` cree las 30 tablas
con sus llaves foráneas inter-módulo resueltas correctamente.
"""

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
    PerfilPermiso,
    Permiso,
    Usuario,
)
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

__all__ = [
    # Configuración y Personas
    "Perfil",
    "Permiso",
    "PerfilPermiso",
    "Usuario",
    "Docente",
    "Estudiante",
    "ParametroGeneral",
    "CuentaContable",
    # Académico y Horarios
    "NivelEducativo",
    "PeriodoLectivo",
    "PlanEstudio",
    "Asignatura",
    "Grupo",
    "GrupoAsignatura",
    "AsignacionDocente",
    "EspacioFisico",
    "GrupoEspacio",
    "Horario",
    "Calificacion",
    # Matrículas, Finanzas, Caja y Contabilidad
    "Rubro",
    "Matricula",
    "MatriculaAsignatura",
    "MatriculaRubro",
    "Pago",
    "DetallePago",
    "Comprobante",
    "Caja",
    "MovimientoCaja",
    "AsientoContable",
    "DetalleAsiento",
]
