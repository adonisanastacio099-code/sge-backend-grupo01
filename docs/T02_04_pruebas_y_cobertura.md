# Pruebas Unitarias y Cobertura de Código — Tarea T02.04

**Proyecto:** Sistema de Gestión Escolar (SGE) — Backend API REST  
**Institución:** Universidad Politécnica Salesiana (UPS) — Ingeniería de Software (2027)  
**Equipo:** Grupo 1 (Castro Burbano Danna Emilia, Anastasio Montalván Adonis Ariel, Segura Olaya Santiago Roberto)  
**Repositorio:** `https://github.com/adonisanastacio099-code/sge-backend-grupo01`

---

## 1. Estrategia de Pruebas (Pirámide Unit vs. E2E)

Para validar rigurosamente el prototipo construido en la Tarea T02.03 sin depender únicamente de pruebas de extremo a extremo, el equipo adopta una **pirámide de pruebas de dos niveles**:

1. **Base — Pruebas Unitarias (`tests/unit/`):** Verifican de manera aislada validadores de dominio, utilidades de seguridad, contratos REST, repositorios CRUD y cada método de la capa `service` (`config_service.py`, `academic_service.py`, `finance_service.py`).
   - **Aislamiento de dependencias:** Se utiliza `unittest.mock` (`MagicMock`, `patch`) para sustituir repositorios, sesiones SQLAlchemy y usuarios autenticados cuando se prueba lógica de negocio pura, y una base **SQLite en memoria** (`sqlite:///:memory:` con `PRAGMA foreign_keys=ON`) para validar consultas complejas de solapamientos, correlativos y transacciones ACID sin tocar `sge.db`.
   - **Casos cubiertos:** Cada método se prueba con casos de **éxito**, **error esperado** (verificando código HTTP, código de error, mensaje y campo de `SGEException`) y **valores límite** (capacidad `==` cupo, horarios contiguos `08:00`/`08:00`, longitud exacta de 3 caracteres en búsquedas, escala mínima/máxima).
   - **Convención de nombres:** `test_<metodo>_<escenario>_<resultado_esperado>` en español para trazabilidad inmediata.
2. **Cima — Pruebas E2E (`tests/test_sge_e2e.py`):** Valida el flujo HTTP completo sobre FastAPI (`TestClient`), documentación OpenAPI/Swagger (`/docs`, `/openapi.json`), RBAC y exportación de reportes PDF/CSV.

---

## 2. Uso de los 5 Frameworks de Pruebas en Python

El proyecto integra explícitamente los **5 frameworks exigidos en T02.04**:

| Framework | Rol en el Proyecto | Archivos donde se utiliza |
| :--- | :--- | :--- |
| **`doctest`** | Verifica ejemplos ejecutables incrustados en los docstrings de validadores puros (cédula ecuatoriana, correo y código contable jerárquico). | `app/config/validators.py`, `tests/unit/test_doctest_validators.py`, `pytest.ini` |
| **`unittest`** | Estructura suites orientadas a objetos (`unittest.TestCase`) con `subTest`, `assertEqual`, `assertAlmostEqual` y `assertRaises`. | `tests/unit/test_doctest_validators.py`, `tests/unit/test_academic_service.py`, `tests/unit/test_finance_service.py` |
| **`pytest`** | Ejecutor principal de pruebas, fixtures reutilizables (`mock_db`, `db_memoria`) y casos parametrizados (`@pytest.mark.parametrize`) para máquina de estados y escenarios límite. | `pytest.ini`, `tests/unit/conftest.py`, `tests/unit/test_*.py`, `tests/test_sge_e2e.py` |
| **`unittest.mock`** | Aísla dependencias con `MagicMock` y `patch` (repositorios, `Session`, `db.rollback()`, usuarios autenticados RBAC y `datetime`) para comprobar comportamiento exacto y llamadas transaccionales. | `tests/unit/test_security.py`, `tests/unit/test_response_and_repository.py`, `tests/unit/test_config_service.py`, `tests/unit/test_academic_service.py`, `tests/unit/test_finance_service.py` |
| **`coverage.py`** | Mide cobertura de sentencias y métodos/funciones sobre el paquete `app/`, generando reportes en consola, HTML (`htmlcov/index.html`) y XML (`coverage.xml`). | `.coveragerc`, `scripts/run_coverage.ps1`, `requirements.txt` |

### Ejemplos Representativos por Framework

- **`doctest` (`app/config/validators.py` + `tests/unit/test_doctest_validators.py`):**
  - Ejecuta `doctest.testmod(validators)` dentro de pytest verificando ejemplos reales como `validar_cedula_ecuatoriana("1710034065") -> True` y casos inválidos.
- **`unittest` + `subTest` (`tests/unit/test_doctest_validators.py`):**
  - Agrupa casos de cédulas ecuatorianas inválidas (longitud incorrecta, letras, provincia `00`/`25`, tercer dígito `>= 6`, dígito verificador erróneo) verificando fallos individuales sin abortar la batería.
- **`pytest.mark.parametrize` (`tests/unit/test_academic_service.py`, `tests/unit/test_finance_service.py`):**
  - Valida de forma exhaustiva transiciones válidas e inválidas de la máquina de estados de `Matricula` (SDD 2.4.4) y casos límite de horarios/cupos (DA-02).
- **`unittest.mock` (`tests/unit/test_config_service.py`, `tests/unit/test_finance_service.py`):**
  - Parchea repositorios en `config_service` para aislar `RF-001`–`RF-009` y verifica explícitamente `db.rollback()` en fallos de asiento contable **DA-01** comprobando que el saldo de caja permanezca intacto.

---

## 3. Matriz de Trazabilidad: Requisitos (`RF-001`–`RF-028`) → Pruebas Unitarias

| Módulo / Decisión | Requerimientos Cubiertos | Archivos de Prueba Unitaria (`tests/unit/`) | Integrante Responsable (Rama `test/*`) |
| :--- | :--- | :--- | :--- |
| **Validadores DA-02 y Core** | Validación cédula ecuatoriana, correo, código contable, `ResponseRest`, `ErrorRest`, `CrudRepository` | `test_doctest_validators.py`<br>`test_response_and_repository.py` | **Adonis Anastasio** (`test/config-seguridad`) |
| **Seguridad JWT / RBAC / API Key** | `RF-001`, `RF-003`, `RF-021` (hash PBKDF2, JWT expirado/alterado, `require_roles` 403 con normalización de tildes, `X-API-Key`) | `test_security.py` | **Adonis Anastasio** (`test/config-seguridad`) |
| **Mód. 1, 2 y 3 (Configuración, Estudiantes, Docentes)** | `RF-001` a `RF-009` (login, usuario duplicado/inactivo, búsqueda `< 3` chars, plan cuentas jerárquico, parámetros, estudiantes/docentes DA-02) | `test_config_service.py` | **Adonis Anastasio** (`test/config-seguridad`) |
| **Mód. 4, 5, 6 y 8 (Planes, Grupos/Horarios DA-02, Calificaciones, Certificados)** | `RF-010` a `RF-017` y `RF-021` (código duplicado/grupo activo `409`, aforo `capacidad == cupo`, 3 cruces horarios + contiguos `08:00`, ponderaciones `assertAlmostEqual`, docente no asignado `403`, API externa `404`/éxito) | `test_academic_service.py`<br>`test_academic_repository.py` | **Danna Castro** (`test/academico`) |
| **Mód. 7, 9 y 10 (Matrículas, Pagos/Caja ACID DA-01 y Reportes PDF/CSV)** | `RF-018` a `RF-020`, `RF-022` a `RF-028` (rubros por período, doble matrícula/cupo, máquina de estados completa, `Decimal` subtotal/IVA/total, correlativos, rollback ACID DA-01, bloqueo `DELETE` `409`, reversión trazable, reportes PDF `%PDF` y CSV) | `test_finance_service.py`<br>`test_finance_repository.py` | **Santiago Segura** (`test/finanzas`) |

---

## 4. Cómo Ejecutar las Pruebas y Generar el Reporte de Cobertura

Desde la raíz del proyecto en **Visual Studio Code (Windows PowerShell)** con el entorno virtual activo:

```powershell
# 1. Activar entorno virtual
.\.venv\Scripts\Activate.ps1

# 2. Instalar dependencias (incluye pytest, coverage y pytest-cov)
pip install -r requirements.txt

# 3. Ejecutar script completo de pruebas + cobertura (consola, HTML y XML)
.\scripts\run_coverage.ps1
```

Comandos equivalentes paso a paso:

```powershell
# Ejecutar doctests + pruebas unitarias + pruebas E2E bajo coverage.py
.\.venv\Scripts\python.exe -m coverage run -m pytest -v

# Ver tabla de cobertura línea por línea en consola
.\.venv\Scripts\python.exe -m coverage report -m

# Generar reporte HTML interactivo y XML
.\.venv\Scripts\python.exe -m coverage html
.\.venv\Scripts\python.exe -m coverage xml
```

Para inspeccionar la cobertura archivo por archivo de forma visual, abra en el navegador:

```powershell
Start-Process .\htmlcov\index.html
```

---

## 5. Resultados de Ejecución y Cobertura de Código

> **Umbral exigido por T02.04:** Cobertura **≥ 60% en los métodos**.  
> **Metas del Grupo 1:** ≥ 80% en `app/service/*` y `app/config/*`, ≥ 70% global.

### 5.1 Resumen Global (Ejecución Real con Python 3.12.10, `pytest` 9.2.0 y `coverage` 7.18.0)

| Métrica | Resultado Obtenido | Umbral / Meta | Estado |
| :--- | :---: | :---: | :---: |
| **`doctest` (`app/config/validators.py`)** | **17 / 17 doctests PASSED** | 100% aprobados | **APROBADO** |
| **`unittest discover` (`tests/unit`)** | **37 / 37 tests OK** (`1.49s`) | 100% aprobados | **APROBADO** |
| **Solo pruebas unitarias (`tests/unit` + doctests)** | **189 passed, 62 subtests passed** (`16.04s`) | 100% aprobadas | **APROBADO** |
| **Suite completa (`.\scripts\run_coverage.ps1`)** | **194 passed, 62 subtests passed, 0 failed** (`23.00s`) | 100% aprobadas | **APROBADO** |
| **Cobertura global de sentencias (`app/`)** | **94.16%** (`3594/3817` stmts; solo unitarias: **89.18%**) | ≥ 70% | **SUPERADO** |
| **Cobertura global de métodos/funciones (`app/`)** | **84.16%** (`340/404` métodos; **100.00%** en los 3 servicios = `158/158`) | **≥ 60% (T02.04)** | **SUPERADO** |

> **Desglose de tests por integrante:** Adonis (`core-config`) = **82 tests + 46 subtests + 17 doctests**; Danna (`mod-academic`) = **53 tests + 9 subtests**; Santiago (`mod-finance`) = **51 tests + 7 subtests**; E2E = **5 tests**.

### 5.2 Desglose de Cobertura por Módulo y Métodos (`coverage.py` 7.18.0)

| Módulo / Archivo | Sentencias Cubiertas | % Sentencias | Métodos Cubiertos | % Métodos | Meta / Estado |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `app/config/validators.py` | 38 / 38 | **100.00%** | 3 / 3 | **100.00%** | ≥ 80% — Cumplido |
| `app/config/security.py` | 123 / 133 | **92.48%** | 13 / 13 | **100.00%** | ≥ 80% — Cumplido |
| `app/config/database.py` | 20 / 23 | **86.96%** | 1 / 2 | 50.00% | ≥ 80% — Cumplido |
| `app/response/response_rest.py` | 21 / 21 | **100.00%** | 3 / 3 | **100.00%** | ≥ 80% — Cumplido |
| `app/repository/base_repository.py` | 32 / 32 | **100.00%** | 8 / 8 | **100.00%** | ≥ 80% — Cumplido |
| `app/repository/config_repository.py` | 100 / 105 | **95.24%** | 24 / 28 | **85.71%** | ≥ 70% — Cumplido |
| `app/repository/academic_repository.py` | 171 / 171 | **100.00%** | 40 / 40 | **100.00%** | ≥ 70% — Cumplido |
| `app/repository/finance_repository.py` | 144 / 144 | **100.00%** | 33 / 33 | **100.00%** | ≥ 70% — Cumplido |
| `app/service/config_service.py` | 424 / 428 | **99.07%** | 41 / 41 | **100.00%** | ≥ 80% — Cumplido |
| `app/service/academic_service.py` | 645 / 679 | **94.99%** | 62 / 62 | **100.00%** | ≥ 80% — Cumplido |
| `app/service/finance_service.py` | 806 / 872 | **92.43%** | 55 / 55 | **100.00%** | ≥ 80% — Cumplido |
| `app/controller/config_controller.py` | 244 / 265 | **92.08%** | 19 / 31 | **61.29%** | ≥ 60% — Cumplido |
| `app/controller/academic_controller.py` | 206 / 247 | **83.40%** | 12 / 45 | 26.67% | Cubierto vía service |
| `app/controller/finance_controller.py` | 201 / 225 | **89.33%** | 20 / 31 | **64.52%** | ≥ 60% — Cumplido |
| `app/model/*` (30 entidades ORM) | 291 / 291 | **100.00%** | 1 / 1 | **100.00%** | Cumplido |
| `app/main.py` | 114 / 129 | **88.37%** | 5 / 8 | **62.50%** | ≥ 60% — Cumplido |
| `app/**/__init__.py` (inicialización de paquetes) | 14 / 14 | **100.00%** | — | — | Cumplido |
| **TOTAL GLOBAL (`app/`)** | **3594 / 3817** | **94.16%** | **340 / 404** | **84.16%** | **SUPERADO (≥ 60%)** |
