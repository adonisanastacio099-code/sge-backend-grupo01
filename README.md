# Sistema de Gestión Escolar (SGE) — Backend API REST

Proyecto integrador de la asignatura **Ingeniería de Software** (Tarea **T02.03 — Construcción del Prototipo Funcional Backend** y **T02.04 — Pruebas Unitarias y Cobertura**), desarrollado por el **Grupo 1** de la **Universidad Politécnica Salesiana (UPS)**, periodo académico 2027.

El **SGE Backend** implementa un servicio API REST en **Python + FastAPI + SQLAlchemy 2.0** que cubre los **10 módulos funcionales** y los **28 requerimientos funcionales (`RF-001` a `RF-028`)** especificados en la SRS (`T02.01`), respetando la arquitectura en capas y las decisiones arquitectónicas críticas (`DA-01` y `DA-02`) definidas en la SDD (`T02.02`).

---

## Integrantes — Grupo 1

| # | Integrante | Rol en el Proyecto | Rama Git | Módulos y Requerimientos |
| :-: | :--- | :--- | :--- | :--- |
| 1 | **Anastacio Montalván Adonis Ariel** | Líder de Repositorio & Desarrollador Backend | `feature/configuracion-personas` | Infraestructura base (`config/`, `response/`, `base_repository.py`, `main.py`) + **Mód. 1** Configuración (`RF-001`–`RF-005`), **Mód. 2** Inscripciones/Estudiantes (`RF-006`–`RF-007`), **Mód. 3** Docentes (`RF-008`–`RF-009`) |
| 2 | **Castro Burbano Danna Emilia** | Desarrolladora Backend | `feature/academico-horarios-certificados` | **Mód. 4** Planes de Estudio (`RF-010`–`RF-012`), **Mód. 5** Oferta de Grupos y Horarios con validador DA-02 (`RF-013`–`RF-016`), **Mód. 6** Calificaciones (`RF-017`), **Mód. 8** Certificados API Externa (`RF-021`) |
| 3 | **Segura Olaya Santiago Roberto** | Desarrollador Backend | `feature/matriculas-finanzas-reportes` | **Mód. 7** Matrículas (máquina de estados) y Rubros (`RF-018`–`RF-020`), **Mód. 9** Pagos, Comprobantes, Caja y Contabilidad ACID DA-01 (`RF-022`–`RF-024`), **Mód. 10** Reportes PDF/CSV/JSON (`RF-025`–`RF-028`) |

---

## Documentación del Proyecto (`docs/`)

- **[Resumen de Requisitos — SRS (T02.01)](docs/T02_01_resumen_requisitos.md):** Propósito, alcance (10 módulos), 5 perfiles internos RBAC y matriz completa de trazabilidad de `RF-001` a `RF-028`.
- **[Arquitectura y Diseño — SDD (T02.02)](docs/T02_02_arquitectura_y_diseno.md):** Stakeholders, arquitectura en 3 capas, correspondencia con la Figura 1 de T02.03, decisiones `DA-01` y `DA-02`, y diagramas Mermaid.
- **[Borrador del Entregable T02.03](docs/BORRADOR_T02_03_ENTREGABLE.md):** Documento entregable de la Tarea T02.03 con conclusiones y declaración de uso de IA.

---

## Stack Tecnológico

- **Lenguaje:** Python 3.10+
- **Framework Web / API REST:** FastAPI + Uvicorn (ASGI)
- **ORM y Persistencia:** SQLAlchemy 2.0 (SQLite para desarrollo y pruebas locales; compatible con PostgreSQL vía `DATABASE_URL`)
- **Validación y Contratos:** Pydantic v2
- **Seguridad:** Autenticación JWT (HS256), contraseñas hasheadas con PBKDF2-HMAC-SHA256, control de acceso basado en roles (RBAC) para 5 perfiles internos y `X-API-Key` para integración externa (`RF-021`)
- **Documentación Interactiva:** OpenAPI 3.1 / Swagger UI (`/docs`) y ReDoc (`/redoc`)
- **Generación de Reportes:** `fpdf2` (exportación PDF) y `csv` estándar (exportación CSV)
- **Pruebas Automatizadas:** Pytest + HTTPX (`TestClient`), `doctest`, `unittest`, `unittest.mock` y `coverage.py`

---

## Arquitectura en Capas (Correspondencia con Figura 1 de T02.03)

El proyecto implementa estrictamente el patrón arquitectónico en capas establecido en la **SDD (T02.02)** y la **Figura 1 de la guía T02.03**, evitando lógica de negocio o acceso directo a SQL dentro de los controladores:

| Componente Figura 1 (T02.03) | Paquete / Archivo en este Repositorio | Responsabilidad |
| :--- | :--- | :--- |
| **`RestController`** | `app/controller/` (`config_controller.py`, `academic_controller.py`, `finance_controller.py`) | Expone endpoints `/api/v1/*`, valida esquemas Pydantic, aplica RBAC (`require_roles`) y delega en la capa `service`. |
| **`Service`** | `app/service/` (`config_service.py`, `academic_service.py`, `finance_service.py`) | Contiene las reglas de negocio, máquina de estados, validadores **DA-02** y transacciones ACID **DA-01**. |
| **`CrudRepository`** | `app/repository/base_repository.py` + `*_repository.py` | Implementa operaciones CRUD genéricas (`save`, `find_by_id`, `find_all`, `delete`, `exists_by_id`, `count`) y consultas especializadas. |
| **`Model / Entity`** | `app/model/` (`config_models.py`, `academic_models.py`, `finance_models.py`) | Mapeo ORM de las tablas del diagrama Entidad-Relación de la SDD. |
| **`ResponseRest<T>` / `ErrorRest`** | `app/response/response_rest.py` | Estandariza todas las respuestas JSON bajo el contrato `{"data": [...], "errors": [...]}` y manejo uniforme de `SGEException`. |
| **`Config`** | `app/config/` (`database.py`, `security.py`, `validators.py`) | Sesión SQLAlchemy, seguridad JWT/RBAC/API Key y validadores reutilizables (cédula ecuatoriana, correo, código contable). |

### Decisiones Arquitectónicas Implementadas

- **DA-01 — Transaccionalidad ACID en Caja y Contabilidad de Partida Doble sin Borrado Físico:** Cada cobro confirmado o movimiento de caja inserta `MovimientoCaja`, actualiza `Caja.saldo`, genera `AsientoContable` y crea sus `DetalleAsiento` verificando `total_debe == total_haber > 0` dentro de una sola transacción SQL. Ante cualquier fallo se ejecuta `rollback()` completo. No se permite borrado físico de movimientos o asientos confirmados; las correcciones se realizan mediante reversiones trazables (contra-movimiento y contra-asiento).
- **DA-02 — Validadores de Dominio Pre-Commit:** Antes de persistir cambios se validan invariantes críticas: cédula ecuatoriana de 10 dígitos (algoritmo módulo 10), unicidad de identificadores, capacidad del espacio físico `>=` cupo del grupo, cero solapamientos de horario (docente, grupo y espacio físico en el mismo día/período), prohibición de doble matrícula activa/registrada en un mismo período y bloqueo de cambio de código de asignatura en grupos activos.

---

## Estructura del Proyecto

```text
sge-backend-grupo01/
├── app/
│   ├── main.py                              # Punto de entrada FastAPI, handlers globales y seed inicial
│   ├── config/
│   │   ├── database.py                      # Motor SQLAlchemy, SessionLocal, Base, get_db
│   │   ├── security.py                      # Hash PBKDF2, JWT HS256, RBAC y X-API-Key
│   │   └── validators.py                    # Cédula ecuatoriana, email, código contable jerárquico
│   ├── response/
│   │   └── response_rest.py                 # ResponseRest<T>, ErrorRest, SGEException
│   ├── model/
│   │   ├── config_models.py                 # Perfil, Permiso, Usuario, Docente, Estudiante, Parámetro, CuentaContable
│   │   ├── academic_models.py               # Nivel, Período, Plan, Asignatura, Grupo, Espacio, Horario, Calificación
│   │   └── finance_models.py                # Rubro, Matrícula, Pago, Comprobante, Caja, MovimientoCaja, AsientoContable
│   ├── repository/
│   │   ├── base_repository.py               # CrudRepository genérico (Figura 1)
│   │   ├── config_repository.py             # Repositorios de configuración y personas
│   │   ├── academic_repository.py           # Repositorios académicos y horarios
│   │   └── finance_repository.py            # Repositorios de matrículas, finanzas y reportes
│   ├── service/
│   │   ├── config_service.py                # Lógica RF-001 a RF-009
│   │   ├── academic_service.py              # Lógica RF-010 a RF-017 y RF-021 (DA-02)
│   │   └── finance_service.py               # Lógica RF-018 a RF-020 y RF-022 a RF-028 (DA-01)
│   └── controller/
│       ├── config_controller.py             # Endpoints de autenticación, configuración, estudiantes y docentes
│       ├── academic_controller.py           # Endpoints de planes, grupos, horarios, calificaciones y certificados
│       └── finance_controller.py            # Endpoints de matrículas, pagos, caja, contabilidad y reportes
├── docs/
│   ├── T02_01_resumen_requisitos.md
│   ├── T02_02_arquitectura_y_diseno.md
│   ├── BORRADOR_T02_03_ENTREGABLE.md
│   ├── T02_04_pruebas_y_cobertura.md
│   └── BORRADOR_T02_04_ENTREGABLE.md
├── scripts/
│   └── run_coverage.ps1                     # Ejecución de pruebas y reportes de cobertura
├── tests/                                   # Pruebas automatizadas E2E y unitarias (tests/unit/)
├── .env.example                             # Plantilla de variables de entorno
├── .gitignore
├── requirements.txt
└── README.md

---

## Instalación y Ejecución en Visual Studio Code (Windows PowerShell)

### 1. Abrir el proyecto en Visual Studio Code

1. Clone el repositorio (o abra la carpeta del proyecto desde **File → Open Folder...**).
2. Abra la terminal integrada de VS Code con `Ctrl + ñ` (o **Terminal → New Terminal**) asegurándose de usar **PowerShell**.

### 2. Crear y activar el entorno virtual (`venv`)

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

> **Nota:** Si PowerShell restringe la ejecución de scripts locales, ejecute una sola vez:
> `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser`

### 3. Instalar dependencias

```powershell
pip install -r requirements.txt
```

### 4. Configurar variables de entorno (opcional)

El sistema funciona de inmediato con SQLite (`sge.db`) y valores por defecto. Si desea personalizarlos, copie la plantilla:

```powershell
Copy-Item .env.example .env
```

### 5. Levantar el servidor FastAPI

```powershell
uvicorn app.main:app --reload
```

Verifique que el servidor responda en:

- **Swagger UI (pruebas interactivas):** `http://127.0.0.1:8000/docs`
- **ReDoc:** `http://127.0.0.1:8000/redoc`

---

## Credenciales Demo por Defecto (5 Perfiles Internos + API Externa)

Al iniciar la aplicación por primera vez, el sistema crea automáticamente los 5 perfiles RBAC, el plan de cuentas base (`1.1.01` Caja, `4.1.01` Ingresos, `5.1.01` Egresos), parámetros generales (`ESCALA_MIN`, `ESCALA_MAX`, `PONDERACIONES_CALIFICACION`, `TIPO_COMPROBANTE_DEFAULT`), una caja operativa y usuarios demo para probar todos los roles desde Swagger UI:

| Rol / Perfil Interno | Usuario (`nombre_usuario`) | Contraseña | Alcance Principal |
| :--- | :--- | :--- | :--- |
| **Administrador** | `admin` | `Admin123*` | Acceso integral a configuración, perfiles, parámetros, plan de cuentas y administración general |
| **Director** | `director` | `Director123*` | Supervisión institucional y reportes financieros/académicos (`RF-025` a `RF-028`) |
| **Personal administrativo** | `administrativo` | `Administ123*` | Estudiantes, rubros, matrículas, pagos, comprobantes, caja y contabilidad (`RF-006`, `RF-018`–`RF-024`) |
| **Coordinador académico** | `coordinador` | `Coord123*` | Docentes, planes de estudio, asignaturas, grupos, espacios, horarios y récord académico (`RF-008`–`RF-016`, `RF-026`–`RF-027`) |
| **Docente** | `docente` | `Docente123*` | Registro de calificaciones en sus asignaturas asignadas y consulta de horarios (`RF-017`, `RF-027`) |

- **Cómo autenticarse en Swagger (`/docs`):**
  1. Ejecute `POST /api/v1/auth/login` con cualquiera de las credenciales anteriores.
  2. Copie el campo `access_token` devuelto en la respuesta.
  3. Haga clic en el botón **Authorize** (candado superior derecho de Swagger), pegue el token y confirme.
- **Autenticación de API Externa (`RF-021` — Certificados):**
  - Envíe el encabezado HTTP `X-API-Key: sge-external-api-key-2027` (configurable en `.env` mediante `EXTERNAL_API_KEY`) o un token Bearer válido al endpoint `GET /api/v1/certificados/consulta-academica`.

> *Nota:* Si el archivo `app/main.py` define usuarios demo adicionales o contraseñas personalizadas en su semilla inicial, consulte la sección de inicialización en `app/main.py` para confirmar los valores activos en su entorno.

---

## Ejecución de Pruebas Automatizadas (`pytest`)

Con el entorno virtual activo en la terminal de Visual Studio Code, ejecute:

```powershell
pytest -v
```

La suite de pruebas verifica los flujos principales, el control de acceso RBAC, las validaciones de dominio **DA-02** (cédula, capacidad de aula, cruces de horarios, doble matrícula), la transaccionalidad ACID **DA-01** (caja + partida doble + reversión sin borrado físico) y la generación de reportes PDF/CSV.

## Pruebas Unitarias y Cobertura (T02.04)

Para la Tarea T02.04, el proyecto incorpora una suite dedicada de pruebas unitarias en tests/unit/ utilizando los 5 frameworks de Python requeridos (doctest, unittest, pytest, unittest.mock y coverage.py).

**Comandos de ejecución (Windows PowerShell en VS Code)**

# Activar entorno virtual e instalar dependencias (incluye coverage y pytest-cov)
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Ejecutar únicamente las pruebas unitarias (incluye doctests en app/config/validators.py)
.\.venv\Scripts\python.exe -m pytest tests/unit -v

# Ejecutar el script completo de pruebas + cobertura (consola, HTML y XML)
.\scripts\run_coverage.ps1

# O ejecutar coverage.py paso a paso
.\.venv\Scripts\python.exe -m coverage run -m pytest -v
.\.venv\Scripts\python.exe -m coverage report -m
.\.venv\Scripts\python.exe -m coverage html
Start-Process .\htmlcov\index.html