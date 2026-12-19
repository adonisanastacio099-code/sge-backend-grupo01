# Guía Paso a Paso: GitHub + Visual Studio Code para el Equipo (Grupo 1)

Esta guía explica **desde cero y sin saltarse ningún paso** cómo los **3 integrantes del Grupo 1** deben configurar **GitHub** y **Visual Studio Code (Windows PowerShell)** —incluso si ningún compañero ha abierto VS Code todavía y solo han recibido la invitación al repositorio— trabajando con **commits incrementales por capa** (`model`, `repository`, `service`, `controller`), **12 Issues trazables** y **Pull Requests con Code Review cruzado** para obtener **10/10** en la rúbrica de **T02.03**.

---

## Datos Exactos del Equipo (GitHub + `git config`)

> **CRÍTICO PARA LA RÚBRICA:** Cada integrante debe configurar exactamente el correo vinculado a su cuenta de GitHub antes de hacer su primer commit, para que sus aportes aparezcan en **GitHub → Insights → Contributors**.

| # | Integrante | Rol | Correo GitHub exacto | `git config user.name` | Rama asignada | Issues |
| :-: | :--- | :--- | :--- | :--- | :--- | :---: |
| 1 | **Anastasio Montalván Adonis Ariel** | Líder de Repositorio & Integrante 1 | `adonisanastacio099@gmail.com` | `Adonis Anastasio` | `feature/configuracion-personas` | `#1`–`#4` |
| 2 | **Castro Burbano Danna Emilia** | Integrante 2 (Académico) | `dannacg54@gmail.com` | `Danna Castro` | `feature/academico-horarios-certificados` | `#5`–`#8` |
| 3 | **Segura Olaya Santiago Roberto** | Integrante 3 (Finanzas/Reportes) | `ssegurao2004@gmail.com` | `Santiago Segura` | `feature/matriculas-finanzas-reportes` | `#9`–`#12` |

---

## Requisitos Previos (en la PC de cada integrante)

1. **Aceptar la invitación de GitHub (Danna y Santiago):** Abrir su correo (`dannacg54@gmail.com` / `ssegurao2004@gmail.com`) o las notificaciones de GitHub y hacer clic en **Accept invitation**.
2. **Tener instalado:**
   - **Git for Windows** (`https://git-scm.com/download/win`) — verificar en PowerShell con `git --version`.
   - **Visual Studio Code** (`https://code.visualstudio.com/`) con la extensión **Python** (Microsoft).
   - **Python 3.10+** (`https://www.python.org/downloads/`, marcando *"Add python.exe to PATH"*) — obligatorio para Adonis al ejecutar `pytest` y `uvicorn` (recomendado también para Danna y Santiago).
3. **Configurar identidad Git en la terminal de VS Code (`Ctrl + ñ` o `Terminal → New Terminal`):**

```powershell
# Integrante 1 (Adonis):
git config --global user.name "Adonis Anastasio"
git config --global user.email "adonisanastacio099@gmail.com"

# Integrante 2 (Danna):
git config --global user.name "Danna Castro"
git config --global user.email "dannacg54@gmail.com"

# Integrante 3 (Santiago):
git config --global user.name "Santiago Segura"
git config --global user.email "ssegurao2004@gmail.com"
```

---

## Paso 1: Configuración en GitHub (Líder — Adonis)

### 1.1 Repositorio y Colaboradores
1. En GitHub, cree el repositorio `sge-backend-grupo01` (**Public**, dejando **DESMARCADAS** las opciones de README, `.gitignore` y licencia para evitar conflictos en el primer `push`).
2. En **Settings → Collaborators → Add people**, verifique que estén invitadas y aceptadas:
   - `dannacg54@gmail.com` (Danna Castro)
   - `ssegurao2004@gmail.com` (Santiago Segura)

### 1.2 Crear las 5 Etiquetas (*Issues → Labels → New label*)

| Etiqueta (`Label`) | Color sugerido | Descripción |
| :--- | :--- | :--- |
| `modulo-config` | `#0052CC` (Azul) | Infraestructura base y Módulos 1, 2 y 3 (Configuración, Estudiantes, Docentes) |
| `modulo-academico` | `#0E8A16` (Verde) | Módulos 4, 5, 6 y 8 (Planes, Grupos/Horarios DA-02, Calificaciones, Certificados) |
| `modulo-finanzas` | `#D93F0B` (Naranja) | Módulos 7, 9 y 10 (Matrículas, Pagos, Caja/Contabilidad DA-01, Reportes) |
| `qa` | `#5319E7` (Morado) | Integración `app/main.py`, semilla inicial y pruebas `pytest` |
| `docs` | `#1D76DB` (Celeste) | README, SRS/SDD, guía colaborativa y borrador T02.03 |

### 1.3 Crear los 12 GitHub Issues (4 por integrante — 1 por capa)

Cree los **12 Issues en orden exacto `#1` a `#12`** (*Issues → New issue*), asígnelos al integrante indicado y agregue su etiqueta:

#### Issues de Adonis Anastasio (`#1` a `#4`, Label: `modulo-config`)
1. **Issue #1:** `[MOD-1/2/3][Model] Implementar modelos ORM de configuración, usuarios, perfiles, cuentas, estudiantes y docentes`
   - Descripción: Crear `app/model/config_models.py` con las tablas `perfil`, `permiso`, `perfil_permiso`, `usuario`, `docente`, `estudiante`, `parametro_general` y `cuenta_contable` según la SDD.
2. **Issue #2:** `[MOD-1/2/3][Repository] Implementar repositorios CRUD de configuración y personas (RF-001 a RF-009)`
   - Descripción: Crear `app/repository/config_repository.py` extendiendo `CrudRepository` con búsquedas por identificación y filtros parciales.
3. **Issue #3:** `[MOD-1/2/3][Service] Implementar lógica de negocio RF-001..RF-009, RBAC y validador de cédula DA-02`
   - Descripción: Crear `app/service/config_service.py` con login JWT, gestión de usuarios (`fecha_modificacion`), perfiles/permisos, plan de cuentas jerárquico, parámetros, estudiantes y docentes con cédula ecuatoriana de 10 dígitos.
4. **Issue #4:** `[MOD-1/2/3][Controller] Exponer endpoints REST de autenticación, configuración, estudiantes y docentes`
   - Descripción: Crear `app/controller/config_controller.py` con prefijo `/api/v1`, esquemas Pydantic v2, RBAC (`require_roles`) y contrato `ResponseRest`.

#### Issues de Danna Castro (`#5` a `#8`, Label: `modulo-academico`)
5. **Issue #5:** `[MOD-4/5/6][Model] Implementar modelos ORM académicos: niveles, períodos, planes, asignaturas, grupos, horarios y calificaciones`
   - Descripción: Crear `app/model/academic_models.py` con las 11 tablas académicas de la SDD (`nivel_educativo`, `periodo_lectivo`, `plan_estudio`, `asignatura`, `grupo`, `grupo_asignatura`, `asignacion_docente`, `espacio_fisico`, `grupo_espacio`, `horario`, `calificacion`).
6. **Issue #6:** `[MOD-4/5/6][Repository] Implementar repositorios académicos CRUD y consultas de cruces de horarios DA-02`
   - Descripción: Crear `app/repository/academic_repository.py` extendiendo `CrudRepository` con búsquedas `RF-012`, detección de grupos activos `RF-011` y detección de solapamientos `RF-016`.
7. **Issue #7:** `[MOD-4/5/6][Service] Implementar reglas académicas RF-010..RF-017 con validadores DA-02 (aforo, cero cruces y ponderaciones)`
   - Descripción: Crear `app/service/academic_service.py` validando bloqueo de código en grupos activos (`409`), capacidad `>=` cupo, cero cruces de horarios (docente/grupo/espacio) y cálculo ponderado de calificaciones.
8. **Issue #8:** `[MOD-4/5/6/8][Controller] Exponer endpoints REST académicos y servicio externo de certificados RF-021`
   - Descripción: Crear `app/controller/academic_controller.py` con endpoints `/api/v1/niveles`, `/periodos`, `/planes-estudio`, `/asignaturas`, `/grupos`, `/espacios-fisicos`, `/grupo-espacios`, `/horarios`, `/calificaciones` y `/certificados/consulta-academica` (`X-API-Key`).

#### Issues de Santiago Segura (`#9` a `#12`, Label: `modulo-finanzas`)
9. **Issue #9:** `[MOD-7/9][Model] Implementar modelos ORM de rubros, matrículas, pagos, comprobantes, caja y contabilidad`
   - Descripción: Crear `app/model/finance_models.py` con las 11 tablas de matrículas, pagos, comprobantes, caja y asientos contables según SDD 2.4.2.
10. **Issue #10:** `[MOD-7/9][Repository] Implementar repositorios financieros CRUD, control de cupos/doble matrícula y correlativos`
    - Descripción: Crear `app/repository/finance_repository.py` extendiendo `CrudRepository` con consultas DA-02 de doble matrícula/cupo y numeración correlativa de comprobantes.
11. **Issue #11:** `[MOD-7/9/10][Service] Implementar máquina de estados de matrícula, transacciones ACID DA-01 y reportes PDF/CSV`
    - Descripción: Crear `app/service/finance_service.py` con `RF-018`–`RF-020`, `RF-022`–`RF-024` (partida doble `Debe == Haber`, rollback atómico y reversión sin borrado físico) y `RF-025`–`RF-028` (`json`/`csv`/`pdf`).
12. **Issue #12:** `[MOD-7/9/10][Controller] Exponer endpoints REST de matrículas, pagos, caja, asientos y reportes RF-018..RF-028`
    - Descripción: Crear `app/controller/finance_controller.py` con endpoints de rubros, matrículas (`PATCH /estado`), pagos, comprobantes (PDF/anulación), caja/reversión, asientos y los 4 reportes.

*(Opcional: puede crear un Issue `#13` con etiqueta `qa` asignado a Adonis para la integración final de `app/main.py` y `tests/`.)*

### 1.4 Crear el Tablero GitHub Project (Kanban)
1. En el repositorio vaya a **Projects → Link a project → New project → Board**.
2. Nómbrelo `SGE Backend T02.03 — Grupo 1` con columnas **`To Do`**, **`In Progress`** y **`Done`**.
3. Agregue los **12 Issues (`#1` a `#12`)** en `To Do`.

---

## Paso 2: Subir la Base Inicial a `main` desde VS Code (Adonis)

1. Cree una carpeta limpia (por ejemplo `C:\Proyectos\sge-backend-grupo01`), ábrala en **VS Code** y copie únicamente la base común (`.gitignore`, `.env.example`, `requirements.txt`, `README.md`, `docs/`, `app/__init__.py`, `app/config/`, `app/response/`, `app/repository/base_repository.py`).
2. En la terminal de VS Code (`Ctrl + ñ`):

```powershell
git init
git branch -M main
git remote add origin https://github.com/<usuario-adonis>/sge-backend-grupo01.git

git add .gitignore .env.example requirements.txt README.md docs/ app/__init__.py app/config/ app/response/ app/repository/base_repository.py
git commit -m "chore: infraestructura base, seguridad JWT/RBAC, ResponseRest, CrudRepository y docs SRS/SDD"
git push -u origin main
```

> Apenas termine este `push`, avise a **Danna** y **Santiago** por WhatsApp enviándoles la URL HTTPS del repositorio y su carpeta individual del paquete (`integrante_2_Danna` / `integrante_3_Santiago`).

---

## Paso 3: Trabajo en Ramas con Commits Incrementales por Capa (los 3 Integrantes)

Cada integrante trabaja en su propia rama haciendo **4 commits incrementales** (1 por capa: `model` → `repository` → `service` → `controller`). Como ningún integrante modifica archivos de otro, habrá **cero conflictos de merge**.

### 3A. Integrante 1 — Adonis (`feature/configuracion-personas` — Issues `#1` a `#4`)

```powershell
git checkout main
git pull origin main
git checkout -b feature/configuracion-personas

New-Item -ItemType Directory -Force -Path app\model, app\repository, app\service, app\controller | Out-Null

# 1) Pegar/copiar app\model\config_models.py
git add app/model/config_models.py
git commit -m "feat(config): capa model - entidades ORM configuracion, estudiantes y docentes (Closes #1)"

# 2) Pegar/copiar app\repository\config_repository.py
git add app/repository/config_repository.py
git commit -m "feat(config): capa repository - repositorios CRUD RF-001 a RF-009 (Closes #2)"

# 3) Pegar/copiar app\service\config_service.py
git add app/service/config_service.py
git commit -m "feat(config): capa service - reglas de negocio, RBAC y cedula DA-02 (Closes #3)"

# 4) Pegar/copiar app\controller\config_controller.py
git add app/controller/config_controller.py
git commit -m "feat(config): capa controller - endpoints REST RF-001 a RF-009 (Closes #4)"

git push -u origin feature/configuracion-personas
```

### 3B. Integrante 2 — Danna (`feature/academico-horarios-certificados` — Issues `#5` a `#8`)

```powershell
git clone https://github.com/<usuario-adonis>/sge-backend-grupo01.git
cd sge-backend-grupo01
code .
# (En la terminal de VS Code, verificar git config con dannacg54@gmail.com)
git checkout -b feature/academico-horarios-certificados

New-Item -ItemType Directory -Force -Path app\model, app\repository, app\service, app\controller | Out-Null

# 1) Crear y pegar app\model\academic_models.py
git add app/model/academic_models.py
git commit -m "feat(academic): capa model - entidades ORM academicas, horarios y calificaciones (Closes #5)"

# 2) Crear y pegar app\repository\academic_repository.py
git add app/repository/academic_repository.py
git commit -m "feat(academic): capa repository - repositorios CRUD y consultas de cruces DA-02 (Closes #6)"

# 3) Crear y pegar app\service\academic_service.py
git add app/service/academic_service.py
git commit -m "feat(academic): capa service - reglas RF-010 a RF-017, DA-02 y certificados RF-021 (Closes #7)"

# 4) Crear y pegar app\controller\academic_controller.py
git add app/controller/academic_controller.py
git commit -m "feat(academic): capa controller - endpoints REST academicos y API externa RF-021 (Closes #8)"

git push -u origin feature/academico-horarios-certificados
```

### 3C. Integrante 3 — Santiago (`feature/matriculas-finanzas-reportes` — Issues `#9` a `#12`)

```powershell
git clone https://github.com/<usuario-adonis>/sge-backend-grupo01.git
cd sge-backend-grupo01
code .
# (En la terminal de VS Code, verificar git config con ssegurao2004@gmail.com)
git checkout -b feature/matriculas-finanzas-reportes

New-Item -ItemType Directory -Force -Path app\model, app\repository, app\service, app\controller | Out-Null

# 1) Crear y pegar app\model\finance_models.py
git add app/model/finance_models.py
git commit -m "feat(finance): capa model - entidades ORM rubros, matriculas, pagos, caja y contabilidad (Closes #9)"

# 2) Crear y pegar app\repository\finance_repository.py
git add app/repository/finance_repository.py
git commit -m "feat(finance): capa repository - repositorios CRUD, cupos DA-02 y correlativos (Closes #10)"

# 3) Crear y pegar app\service\finance_service.py
git add app/service/finance_service.py
git commit -m "feat(finance): capa service - maquina de estados, caja/asientos ACID DA-01 y reportes PDF/CSV (Closes #11)"

# 4) Crear y pegar app\controller\finance_controller.py
git add app/controller/finance_controller.py
git commit -m "feat(finance): capa controller - endpoints REST RF-018 a RF-028 (Closes #12)"

git push -u origin feature/matriculas-finanzas-reportes
```

---

## Paso 4: Pull Requests, Code Review Cruzado, Merge e Integración Final

### 4.1 Abrir los 3 Pull Requests (`base: main`) y asignar Reviewer cruzado

| PR | Autor | Rama | Issues cerrados | Reviewer asignado |
| :-: | :--- | :--- | :---: | :--- |
| **PR #1** | Adonis Anastasio | `feature/configuracion-personas` | `Closes #1`, `#2`, `#3`, `#4` | **Danna Castro** |
| **PR #2** | Danna Castro | `feature/academico-horarios-certificados` | `Closes #5`, `#6`, `#7`, `#8` | **Santiago Segura** |
| **PR #3** | Santiago Segura | `feature/matriculas-finanzas-reportes` | `Closes #9`, `#10`, `#11`, `#12` | **Adonis Anastasio** (y Danna) |

### 4.2 Ejemplos de comentarios de Code Review (*Files changed → Review changes → Approve*)

- **Danna en PR de Adonis:** *"Verificado cumplimiento de Figura 1 (`ResponseRest`/`ErrorRest`), RBAC con `require_roles` y validación de cédula ecuatoriana (DA-02) en estudiantes y docentes. Aprobado para merge."*
- **Santiago en PR de Danna:** *"Verificadas las validaciones DA-02 (capacidad >= cupo, bloqueo de código en asignaturas activas, cero cruces de horarios por docente/grupo/espacio) y protección `X-API-Key` en RF-021. Aprobado."*
- **Adonis en PR de Santiago:** *"Confirmada la transaccionalidad ACID DA-01 en caja y asientos contables (`Debe == Haber`) con rollback atómico y reversión trazable sin borrado físico, más máquina de estados y exportación PDF/CSV. Aprobado."*

### 4.3 Merge de los 3 PR e Integración Final (`app/main.py` + `tests/`)

Tras hacer **Merge pull request** de los 3 PRs en GitHub, **Adonis** integra el punto de entrada y la suite de pruebas:

```powershell
git checkout main
git pull origin main
git checkout -b feature/integracion-qa

# Copiar app/model/__init__.py, app/repository/__init__.py, app/service/__init__.py,
# app/controller/__init__.py, app/main.py y la carpeta tests/

python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest -v
uvicorn app.main:app --reload
```

Verifique Swagger en `http://127.0.0.1:8000/docs`, luego haga commit, `push` y PR final hacia `main`:

```powershell
git add app/main.py app/model/__init__.py app/repository/__init__.py app/service/__init__.py app/controller/__init__.py tests/
git commit -m "feat(qa): integracion app/main.py, semilla inicial 5 perfiles y suite E2E pytest"
git push -u origin feature/integracion-qa
```

---

## Paso 5: Verificación Final de *Insights → Contributors* y Checklist T02.03

1. Verifique en la terminal de cada PC: `git config --list | Select-String "user."` (debe mostrar exactamente `adonisanastacio099@gmail.com`, `dannacg54@gmail.com` y `ssegurao2004@gmail.com`).
2. Verifique en GitHub:
   - **Insights → Contributors:** aparecen los **3 integrantes** con sus commits.
   - **Insights → Network:** se distinguen las ramas `feature/*` saliendo y fusionándose en `main`.
   - **Issues (Closed):** los **12 Issues** cerrados y enlazados a commits/PRs.
   - **Projects (Kanban):** todas las tarjetas en **Done**.
   - **Pull requests (Closed):** todos los PRs aprobados y fusionados.
3. Pegue la URL real del repositorio en `docs/BORRADOR_T02_03_ENTREGABLE.md`, exporte a PDF con los nombres individuales de AVAC (`T02_03_Grupo01_AnastasioAdonis.pdf`, `T02_03_Grupo01_CastroDanna.pdf`, `T02_03_Grupo01_SeguraSantiago.pdf`) y suba en la plataforma.
