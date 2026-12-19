# Arquitectura y Diseño del Software — SDD (T02.02)

**Proyecto:** Sistema de Gestión Escolar (SGE) — Backend API REST  
**Institución:** Universidad Politécnica Salesiana (UPS) — Ingeniería de Software (2027)  
**Equipo:** Grupo 1 (Anastasio Montalván Adonis Ariel, Castro Burbano Danna Emilia, Segura Olaya Santiago Roberto)

---

## 1. Stakeholders y Preocupaciones (Concerns)

| Stakeholder | Preocupaciones Clave (Concerns) | Respuesta Arquitectónica |
| :--- | :--- | :--- |
| **Dirección Institucional** | Visibilidad confiable de recaudación, libro diario y trazabilidad financiera sin alteraciones indebidas. | Reportes `RF-025`/`RF-028` + inmutabilidad y trazabilidad contable (**DA-01**). |
| **Personal Administrativo / Tesorería** | Cobros rápidos, emisión correlativa de comprobantes y cuadre exacto entre caja y contabilidad. | Transacción ACID única para pagos, caja y asientos en partida doble (**DA-01**). |
| **Coordinación Académica** | Planificación sin cruces de horarios, respeto de aforos y control de mallas vigentes. | Validadores de dominio pre-commit (**DA-02**) y bloqueo de cambios en asignaturas activas. |
| **Docentes** | Registro ágil y seguro de calificaciones únicamente en sus grupos asignados. | RBAC + verificación de asignación docente-grupo y cálculo automático parametrizado (`RF-017`). |
| **Auditoría / TI** | Mantenibilidad, pruebas automatizadas, desacople por capas y seguridad sin exposición de trazas internas. | Arquitectura en 3 capas + contrato `ResponseRest`/`ErrorRest` + manejo global de excepciones. |
| **Sistemas Externos (Certificados)** | Integración segura y estándar para consultar historial académico sin acceso directo a la base de datos. | Endpoint REST dedicado `RF-021` protegido por `X-API-Key` o Bearer token. |

---

## 2. Estilo Arquitectónico y Correspondencia con la Figura 1 (T02.03)

El SGE adopta una **Arquitectura en 3 Capas + API REST** (Presentación/API, Lógica de Negocio y Persistencia de Datos), implementada en Python/FastAPI manteniendo correspondencia uno a uno con el diagrama de clases de la **Figura 1 de la Tarea T02.03**:

| Elemento en Figura 1 (T02.03) | Implementación en el Proyecto | Descripción Técnica |
| :--- | :--- | :--- |
| **`RestController`** | `app/controller/*_controller.py` | Enrutadores `APIRouter(prefix="/api/v1")`. Reciben solicitudes HTTP, validan DTOs Pydantic, aplican `Depends(require_roles(...))` y delegan la ejecución al `Service`. |
| **`Service`** | `app/service/*_service.py` | Orquesta reglas de negocio, validaciones de dominio (**DA-02**), máquina de estados de matrícula y límites transaccionales ACID (**DA-01**). |
| **`CrudRepository<T>`** | `app/repository/base_repository.py` y `*_repository.py` | Encapsula las operaciones `save`, `find_by_id`, `find_all`, `exists_by_id`, `count`, `delete` y `delete_by_id`, más consultas específicas con SQLAlchemy 2.0. |
| **`Entity / Model`** | `app/model/*_models.py` | Clases declarativas SQLAlchemy mapeadas a las tablas del Modelo Entidad-Relación de la SDD (`perfil`, `usuario`, `estudiante`, `docente`, `grupo`, `horario`, `matricula`, `pago`, `caja`, `asiento_contable`, etc.). |
| **`ResponseRest<T>`** | `app/response/response_rest.py` | Envoltorio genérico `{"data": [...], "errors": []}` utilizado en todas las respuestas JSON exitosas y de error. |
| **`ErrorRest`** | `app/response/response_rest.py` | Estructura estándar `{"codigo": int, "mensaje": str, "campo": Optional[str]}` poblada automáticamente por `SGEException` y manejadores globales en `app/main.py`. |

---

## 3. Decisiones Arquitectónicas Críticas (ADRs)

### DA-01: Transaccionalidad ACID en Caja y Contabilidad de Partida Doble sin Borrado Físico

- **Contexto:** Un error parcial al registrar un pago, actualizar el saldo de caja o generar el asiento contable produciría descuadres graves e inconsistencias auditables.
- **Decisión:**
  1. Toda operación financiera confirmada (`Pago` confirmado o `MovimientoCaja`) se ejecuta dentro de una **única transacción SQLAlchemy** (`commit()` al final o `rollback()` íntegro ante cualquier excepción).
  2. Dentro de esa transacción se inserta `MovimientoCaja`, se actualiza `Caja.saldo` (`+importe` en `INGRESO`, `-importe` en `EGRESO` verificando saldo suficiente), se crea `AsientoContable` y se registran al menos dos `DetalleAsiento` verificando `total_debe == total_haber > 0` sobre cuentas existentes en `CuentaContable`.
  3. **Prohibición de borrado físico:** No se permite ejecutar `DELETE` sobre `MovimientoCaja`, `AsientoContable` ni `Comprobante` emitidos. Las anulaciones y correcciones se ejecutan mediante **reversiones trazables** (`POST /api/v1/caja/movimientos/{id}/revertir` y `POST /api/v1/comprobantes/{id}/anular`), generando un contra-movimiento vinculado (`id_movimiento_origen`) y un contra-asiento equilibrado.

### DA-02: Validadores de Dominio Pre-Commit (Pre-commit Domain Validators)

- **Contexto:** Ciertas reglas de integridad académica y escolar no pueden garantizarse únicamente con restricciones `UNIQUE` o `NOT NULL` en base de datos.
- **Decisión:** Antes de persistir cambios en la base de datos, la capa `service` (apoyada por `app/config/validators.py`) ejecuta validadores deterministas que detienen la operación con `SGEException` (`400`/`409`/`422`):
  1. **Cédula ecuatoriana de 10 dígitos:** Verifica longitud numérica exacta de 10 dígitos, código de provincia válido (`01..24` o `30`), tercer dígito `< 6` y dígito verificador algoritmo módulo 10 (`RF-006`, `RF-008`).
  2. **Capacidad física vs. cupo del grupo:** Impide asignar un `EspacioFisico` a un `Grupo` si `espacio.capacidad < grupo.cupo` (`RF-015`).
  3. **Cero cruces de horarios:** Verifica ausencia de solapamientos temporales (`inicio_nuevo < fin_existente` y `fin_nuevo > inicio_existente`) en el mismo `dia` y `id_periodo` para: (a) el mismo docente, (b) el mismo grupo y (c) el mismo espacio físico (`RF-016`).
  4. **Sin doble matrícula activa ni exceso de cupo:** Impide matricular a un estudiante que ya tenga una matrícula `ACTIVA` o `REGISTRADA` en el mismo `id_periodo`, y bloquea la matrícula si el grupo alcanzó su `cupo` máximo (`RF-019`).
  5. **Integridad de asignaturas en grupos activos:** Impide modificar el `codigo` de una `Asignatura` mientras esté vinculada a un `Grupo` en estado `ACTIVO` (`RF-011`).

---

## 4. Diagrama de Arquitectura en Capas (Correspondencia Figura 1)

```mermaid
flowchart TD
    Client["Cliente HTTP / Swagger UI / Sistema Externo"] --> Controller["Capa Controller (RestController) - config / academic / finance_controller.py"]
    Controller --> Security["Seguridad JWT + RBAC / X-API-Key - app/config/security.py"]
    Security --> Service["Capa Service (Lógica de Negocio) - config / academic / finance_service.py"]

    Service --> DA02["Validadores Pre-Commit (DA-02) - Cédula, Cupo/Aforo, Cero Cruces, No Doble Matrícula"]
    Service --> DA01["Transacción ACID (DA-01) - Caja + Partida Doble + Reversión sin Borrado Físico"]

    DA02 --> Repo["Capa Repository (CrudRepository) - base_repository.py + *_repository.py"]
    DA01 --> Repo
    Repo --> Model["Capa Model (Entidades ORM) - config / academic / finance_models.py"]
    Model --> DB[("Base de Datos SQL - SQLite / PostgreSQL")]

    Controller -.-> Resp["Contrato Uniforme - ResponseRest / ErrorRest (response_rest.py)"]
```

---

## 5. Máquina de Estados de Matrícula (SDD 2.4.4 — `RF-019`)

El ciclo de vida de una `Matricula` controla las transiciones válidas mediante el endpoint `PATCH /api/v1/matriculas/{id_matricula}/estado`, rechazando transiciones no permitidas con HTTP `409 Conflict`:

```mermaid
stateDiagram-v2
    [*] --> PENDIENTE: Inicio de proceso de matrícula
    PENDIENTE --> VALIDANDO: Iniciar verificación académica/cupo
    PENDIENTE --> CANCELADA: Cancelación previa
    VALIDANDO --> REGISTRADA: Validaciones DA-02 aprobadas
    VALIDANDO --> RECHAZADA: Incumple requisitos o cupo
    REGISTRADA --> ACTIVA: Confirmación / pago registrado
    REGISTRADA --> CANCELADA: Anulación administrativa
    ACTIVA --> FINALIZADA: Cierre de período lectivo
    ACTIVA --> CANCELADA: Retiro formal autorizado
    RECHAZADA --> [*]
    CANCELADA --> [*]
    FINALIZADA --> [*]
```

---

## 6. Resumen del Modelo de Datos (4 Dominios ER de la SDD)

1. **Configuración y Personas (`config_models.py`):** `perfil`, `permiso`, `perfil_permiso`, `usuario`, `docente`, `estudiante`, `parametro_general`, `cuenta_contable`.
2. **Académico y Horarios (`academic_models.py`):** `nivel_educativo`, `periodo_lectivo`, `plan_estudio`, `asignatura`, `grupo`, `grupo_asignatura`, `asignacion_docente`, `espacio_fisico`, `grupo_espacio`, `horario`, `calificacion`.
3. **Matrículas y Rubros (`finance_models.py`):** `rubro`, `matricula`, `matricula_asignatura`, `matricula_rubro`.
4. **Pagos, Caja y Contabilidad (`finance_models.py`):** `pago`, `detalle_pago`, `comprobante`, `caja`, `movimiento_caja`, `asiento_contable`, `detalle_asiento`.
