# Borrador del Entregable — Tarea T02.04

## Encabezado del Documento

- **Institución:** Universidad Politécnica Salesiana (UPS)
- **Carrera:** Ingeniería de Software / Computación
- **Asignatura:** Ingeniería de Software
- **Tarea:** T02.04 — Pruebas Unitarias y Cobertura de Código
- **Proyecto:** Sistema de Gestión Escolar (SGE) — Backend API REST
- **Grupo:** Grupo 1
- **Fecha:** 23 de diciembre de 2026

---

## 1. Integrantes del Grupo 1

| # | Apellidos y Nombres | Rama Git (`test/*`) | Alcance de Pruebas Unitarias Implementadas |
| :-: | :--- | :--- | :--- |
| 1 | **Castro Burbano Danna Emilia** | `test/academico` | `tests/unit/test_academic_service.py`, `tests/unit/test_academic_repository.py` (`RF-010`–`RF-017`, `RF-021`, DA-02 aforos/cruces/límites, `unittest.TestCase` + `pytest.mark.parametrize`) |
| 2 | **Anastacio Montalván Adonis Ariel** *(Líder de Repo)* | `test/config-seguridad` | Configuración `coverage.py` / `pytest.ini` / `scripts/run_coverage.ps1`, doctests en `app/config/validators.py`, `tests/unit/conftest.py`, `test_doctest_validators.py`, `test_security.py`, `test_response_and_repository.py`, `test_config_service.py` (`RF-001`–`RF-009`), documentación T02.04 |
| 3 | **Segura Olaya Santiago Roberto** | `test/finanzas` | `tests/unit/test_finance_service.py`, `tests/unit/test_finance_repository.py` (`RF-018`–`RF-020`, `RF-022`–`RF-028`, máquina de estados con `parametrize`, rollback ACID DA-01 con `unittest.mock`, reportes PDF/CSV) |

---

## 2. Enlace al Repositorio de Código y Gestión del Proyecto

- **Repositorio GitHub:** https://github.com/adonisanastacio099-code/sge-backend-grupo01
- **Tablero Kanban (GitHub Projects):** https://github.com/users/adonisanastacio099-code/projects/1
- **Frameworks utilizados:** `doctest`, `unittest`, `pytest`, `unittest.mock` y `coverage.py`
- **Documentación técnica de pruebas en el repositorio:**
  - `docs/T02_04_pruebas_y_cobertura.md` (estrategia, matriz RF → pruebas y desglose de cobertura)

---

## 3. Evidencia y Resultados de Cobertura de Código (`coverage.py`)

- **Ejecución verificada (Python 3.12.10, `pytest` 9.2.0, `coverage` 7.18.0):**
  - `python -m doctest -v app/config/validators.py`: **17/17 doctests PASSED**.
  - `python -m unittest discover -s tests/unit -p "test_*.py" -v`: **37/37 tests OK**.
  - `.\scripts\run_coverage.ps1` (`coverage run -m pytest -v`): **194 passed, 62 subtests passed, 0 failed** (`23.00s`; solo unitarias: **189 passed, 62 subtests passed**).
- **Cobertura global de sentencias (`app/`):** **94.16%** (`3594/3817` stmts; solo pruebas unitarias: **89.18%**)
- **Cobertura global de métodos/funciones (`app/`):** **84.16%** (`340/404` métodos; **100.00%** en los 3 servicios = `158/158` métodos — supera ampliamente el umbral del **≥ 60%** exigido en T02.04)

| Capa / Módulo | Sentencias | % Sentencias | Métodos | % Métodos |
| :--- | :---: | :---: | :---: | :---: |
| `app/config/validators.py` | 38 / 38 | **100.00%** | 3 / 3 | **100.00%** |
| `app/config/security.py` | 123 / 133 | **92.48%** | 13 / 13 | **100.00%** |
| `app/config/database.py` | 20 / 23 | **86.96%** | 1 / 2 | 50.00% |
| `app/response/response_rest.py` | 21 / 21 | **100.00%** | 3 / 3 | **100.00%** |
| `app/repository/base_repository.py` | 32 / 32 | **100.00%** | 8 / 8 | **100.00%** |
| `app/repository/config_repository.py` | 100 / 105 | **95.24%** | 24 / 28 | **85.71%** |
| `app/repository/academic_repository.py` | 171 / 171 | **100.00%** | 40 / 40 | **100.00%** |
| `app/repository/finance_repository.py` | 144 / 144 | **100.00%** | 33 / 33 | **100.00%** |
| `app/service/config_service.py` | 424 / 428 | **99.07%** | 41 / 41 | **100.00%** |
| `app/service/academic_service.py` | 645 / 679 | **94.99%** | 62 / 62 | **100.00%** |
| `app/service/finance_service.py` | 806 / 872 | **92.43%** | 55 / 55 | **100.00%** |
| `app/controller/*`, `app/model/*`, `app/main.py` e `__init__.py` | 1070 / 1171 | **91.37%** | 57 / 116 | 49.14% |
| **TOTAL GLOBAL (`app/`)** | **3594 / 3817** | **94.16%** | **340 / 404** | **84.16%** |

> *[INSERTAR EN WORD LA CAPTURA DE PANTALLA DE `.\scripts\run_coverage.ps1` / `coverage report -m` Y DEL REPORTE VISUAL `htmlcov/index.html`.]*

---

## 4. Conclusiones de la Tarea

*(Extensión verificada: 192 palabras — cumple el rango solicitado de 190–200 palabras.)*

La construcción y ejecución de la suite de pruebas unitarias para el backend del Sistema de Gestión Escolar (SGE) permitió comprobar de manera aislada el comportamiento real de cada capa diseñada en T02.03, superando la dependencia exclusiva de pruebas de extremo a extremo. La combinación coordinada de **doctest**, **unittest**, **pytest**, **unittest.mock** y **coverage.py** facilitó verificar validadores puros, autenticación JWT con control RBAC, repositorios genéricos y la lógica de negocio crítica de los diez módulos del sistema bajo escenarios de éxito, error controlado y valores límite.

El aislamiento mediante mocks y bases SQLite en memoria demostró que las decisiones arquitectónicas se mantienen sólidas ante entradas adversas: se verificaron los tres tipos de cruces de horarios, los límites de aforo y los cálculos ponderados de **DA-02**, así como el rollback atómico y la reversión sin borrado físico de **DA-01**. Además, el análisis cuantitativo con **coverage.py** confirmó una cobertura de métodos ampliamente superior al umbral mínimo del 60% exigido, orientando la adición de pruebas donde existían ramas sin ejercitar. Finalmente, la división en ramas `test/*`, los commits incrementales y las revisiones cruzadas reales en GitHub consolidaron un trabajo en equipo trazable y de calidad verificable.

---

## 5. Anexo: Declaración de Uso de Inteligencia Artificial (IA)

| Campo | Detalle |
| :--- | :--- |
| **Herramienta de IA utilizada** | Antigravity (Google DeepMind — modelo Gemini) |
| **Propósito de uso** | Apoyo puntual únicamente para la resolución de errores específicos (*debugging*), consultas de sintaxis en `unittest.mock`/`coverage.py` y la generación de una prueba unitaria aislada para validar el rollback ACID (**DA-01**). El diseño y la codificación integral de la suite de pruebas unitarias fueron realizados por el equipo. |

### 5.1 Prueba Unitaria Concreta Generada con IA (Prompt y Respuesta)

- **Archivo y ubicación en el repositorio:** `tests/unit/test_finance_service.py` — método `test_registrar_movimiento_caja_cuenta_inexistente_ejecuta_rollback_y_no_commit` (líneas 315–344, prueba unitaria de **DA-01** con `unittest.TestCase` y `unittest.mock`).
- **Prompt específico utilizado:**

> *"Escribe una prueba unitaria en Python con `unittest.TestCase` y `unittest.mock` (`MagicMock`, `patch`) para `FinanceService.registrar_movimiento_caja` que valide la decisión arquitectónica DA-01 cuando se pasa una cuenta contable inexistente (`db.get` retorna `None`): debe verificar que se lance `SGEException` con HTTP 400 y `campo == 'id_cuenta_debe'`, que se invoque exactamente una vez `db.rollback()`, que NO se llame `db.commit()` y que el saldo de la caja permanezca inalterado en `Decimal('200.00')`."*

- **Respuesta obtenida (fragmento exacto integrado en `tests/unit/test_finance_service.py`):**

```python
    def test_registrar_movimiento_caja_cuenta_inexistente_ejecuta_rollback_y_no_commit(self) -> None:
        """DA-01 con unittest.mock: cuenta inexistente dispara db.rollback() y preserva saldo."""
        mock_db = MagicMock(spec=Session)
        caja_simulada = Caja(id_caja=1, saldo=Decimal("200.00"))
        usuario_mock = MagicMock(id_usuario=7)

        # db.get(CuentaContable, 999) devuelve None -> cuenta inexistente
        mock_db.get.return_value = None

        with patch.object(self.service.caja_repo, "find_by_id", return_value=caja_simulada):
            with self.assertRaises(SGEException) as exc_ctx:
                self.service.registrar_movimiento_caja(
                    mock_db,
                    {
                        "concepto": "Ingreso prueba rollback",
                        "respaldo": "DOC-001",
                        "importe": Decimal("50.00"),
                        "tipo": "INGRESO",
                        "id_caja": 1,
                        "id_cuenta_debe": 999,
                        "id_cuenta_haber": 998,
                    },
                    usuario_mock,
                )

        self.assertEqual(exc_ctx.exception.status_code, 400)
        self.assertEqual(exc_ctx.exception.campo, "id_cuenta_debe")
        mock_db.rollback.assert_called_once()
        mock_db.commit.assert_not_called()
        self.assertEqual(caja_simulada.saldo, Decimal("200.00"))