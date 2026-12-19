# Resumen de Requisitos del Software — SRS (T02.01)

**Proyecto:** Sistema de Gestión Escolar (SGE) — Backend API REST  
**Institución:** Universidad Politécnica Salesiana (UPS) — Ingeniería de Software (2027)  
**Equipo:** Grupo 1 (Anastasio Montalván Adonis Ariel, Castro Burbano Danna Emilia, Segura Olaya Santiago Roberto)

---

## 1. Propósito y Alcance del Sistema

El **Sistema de Gestión Escolar (SGE)** centraliza la administración académica, escolar y financiero-contable de una institución educativa mediante una API REST modular de **10 módulos funcionales** y **28 requerimientos funcionales (`RF-001` a `RF-028`)**.

### Alcance Funcional (10 Módulos)

1. **Módulo 1 — Configuración y Seguridad:** Gestión de usuarios, perfiles/permisos RBAC, plan de cuentas jerárquico y parámetros generales.
2. **Módulo 2 — Inscripciones (Estudiantes):** Registro y consulta de ficha estudiantil con validación de cédula ecuatoriana.
3. **Módulo 3 — Docentes:** Registro, vinculación opcional a cuenta de usuario y consulta del cuerpo docente.
4. **Módulo 4 — Planes de Estudio y Asignaturas:** Niveles educativos, períodos lectivos, mallas/planes vigentes y asignaturas.
5. **Módulo 5 — Oferta de Grupos y Horarios:** Creación de grupos por período/nivel, asignación de docentes, espacios físicos y horarios libres de conflictos.
6. **Módulo 6 — Calificaciones:** Registro de componentes de calificación y cálculo ponderado basado en parámetros generales.
7. **Módulo 7 — Matrículas y Rubros:** Catálogo de rubros por período, proceso de matrícula con máquina de estados y control de cupos/duplicidad.
8. **Módulo 8 — Certificados (API Externa):** Servicio web protegido para consulta académica por sistemas externos autorizados.
9. **Módulo 9 — Pagos, Comprobantes, Caja y Contabilidad:** Cobros de matrículas y otros ingresos, emisión/anulación de comprobantes, movimientos de caja y asientos contables automáticos en partida doble.
10. **Módulo 10 — Reportes:** Libro diario (JSON/CSV/PDF), récord académico (JSON/PDF), horario de clases (JSON/PDF) y resumen de comprobantes de venta (JSON/PDF).

### Exclusión Explícita de Alcance

De acuerdo con la SRS (T02.01), el SGE es una plataforma de **operación interna institucional**: **se excluye expresamente el autoservicio web/móvil para estudiantes y representantes legales**. Todas las operaciones son ejecutadas exclusivamente por los **5 perfiles internos** autenticados (más la consulta de solo lectura para sistemas externos autorizados en `RF-021`).

---

## 2. Perfiles de Usuario y Control de Acceso (RBAC)

| Perfil / Actor | Tipo | Responsabilidades Principales en el SGE |
| :--- | :--- | :--- |
| **Administrador** | Interno | Gestión total de usuarios, perfiles/permisos, plan de cuentas, parámetros generales y respaldo operativo de todos los módulos. |
| **Director** | Interno | Supervisión institucional, consulta de reportes contables, académicos, horarios y resúmenes de recaudación (`RF-025`–`RF-028`). |
| **Personal administrativo** | Interno | Gestión de estudiantes, rubros, matrículas, pagos, emisión/anulación de comprobantes, caja, movimientos y reportes administrativos. |
| **Coordinador académico** | Interno | Gestión de docentes, planes de estudio, asignaturas, oferta de grupos, espacios físicos, horarios y consultas académicas. |
| **Docente** | Interno | Registro y actualización de calificaciones únicamente en las asignaturas donde está asignado; consulta de horarios y récord académico. |
| **Sistema externo autorizado** | Externo (API Key) | Consumo exclusivo del servicio web de consulta académica para emisión de certificados (`RF-021`) mediante `X-API-Key` o token Bearer. |

> **Regla de Seguridad (`RF-003`):** Todo intento de acceso sin permisos suficientes retorna HTTP `403 Forbidden` bajo el contrato `ResponseRest` sin alterar ningún dato persistido.

---

## 3. Matriz de Trazabilidad Completa (`RF-001` a `RF-028`)

| ID RF | Módulo | Resumen Funcional y Regla Clave | Responsable (Rama Git) | Endpoints API REST (`/api/v1`) |
| :---: | :--- | :--- | :--- | :--- |
| **RF-001** | Mód. 1 Configuración | Registro de usuarios internos con correo válido, `nombre_usuario` único y contraseña hasheada. | Adonis Anastasio (`feature/configuracion-personas`) | `POST /api/v1/auth/login`<br>`GET /api/v1/auth/me`<br>`POST /api/v1/usuarios` |
| **RF-002** | Mód. 1 Configuración | Consulta (filtro `q` mínimo 3 caracteres) y actualización de usuarios registrando `fecha_modificacion`. | Adonis Anastasio (`feature/configuracion-personas`) | `GET /api/v1/usuarios`<br>`GET /api/v1/usuarios/{id_usuario}`<br>`PUT /api/v1/usuarios/{id_usuario}` |
| **RF-003** | Mód. 1 Configuración | Gestión de perfiles, permisos y asignación perfil-permiso; aplicación estricta de RBAC. | Adonis Anastasio (`feature/configuracion-personas`) | `GET/POST /api/v1/perfiles`<br>`GET/PUT /api/v1/perfiles/{id_perfil}`<br>`GET/POST /api/v1/permisos`<br>`PUT /api/v1/perfiles/{id_perfil}/permisos` |
| **RF-004** | Mód. 1 Configuración | Gestión del plan de cuentas contables jerárquico (validación de código `X.X.XX`, cuenta padre y unicidad). | Adonis Anastasio (`feature/configuracion-personas`) | `GET/POST /api/v1/cuentas-contables`<br>`GET/PUT /api/v1/cuentas-contables/{id_cuenta}` |
| **RF-005** | Mód. 1 Configuración | Registro, consulta y actualización de parámetros generales con aplicación inmediata. | Adonis Anastasio (`feature/configuracion-personas`) | `GET/POST /api/v1/parametros`<br>`GET /api/v1/parametros/{clave}`<br>`PUT /api/v1/parametros/clave/{clave}`<br>`PUT /api/v1/parametros/{id_parametro_general}` |
| **RF-006** | Mód. 2 Inscripciones | Registro de estudiantes validando cédula ecuatoriana (10 dígitos) y unicidad controlada. | Adonis Anastasio (`feature/configuracion-personas`) | `POST /api/v1/estudiantes`<br>`PUT /api/v1/estudiantes/{id_estudiante}` |
| **RF-007** | Mód. 2 Inscripciones | Consulta de estudiantes por identificación exacta o búsqueda parcial (`>= 3` caracteres). | Adonis Anastasio (`feature/configuracion-personas`) | `GET /api/v1/estudiantes`<br>`GET /api/v1/estudiantes/identificacion/{identificacion}`<br>`GET /api/v1/estudiantes/{id_estudiante}` |
| **RF-008** | Mód. 3 Docentes | Registro de docentes con validación de cédula ecuatoriana, especialidad y vínculo opcional a usuario. | Adonis Anastasio (`feature/configuracion-personas`) | `POST /api/v1/docentes`<br>`PUT /api/v1/docentes/{id_docente}` |
| **RF-009** | Mód. 3 Docentes | Consulta de docentes por identificación exacta o búsqueda parcial de nombres/apellidos. | Adonis Anastasio (`feature/configuracion-personas`) | `GET /api/v1/docentes`<br>`GET /api/v1/docentes/{id_docente}` |
| **RF-010** | Mód. 4 Planes de Estudio | Registro de niveles educativos, períodos lectivos, planes de estudio y asignaturas con código único. | Danna Castro (`feature/academico-horarios-certificados`) | `GET/POST /api/v1/niveles`<br>`GET/POST /api/v1/periodos`<br>`GET/POST /api/v1/planes-estudio`<br>`POST /api/v1/asignaturas` |
| **RF-011** | Mód. 4 Planes de Estudio | Modificación de asignaturas bloqueando cambio de `codigo` si pertenece a un grupo `ACTIVO` (HTTP 409). | Danna Castro (`feature/academico-horarios-certificados`) | `PUT /api/v1/asignaturas/{id_asignatura}` |
| **RF-012** | Mód. 4 Planes de Estudio | Búsqueda de asignaturas por `nombre`, `codigo`, `id_nivel` o `id_plan`. | Danna Castro (`feature/academico-horarios-certificados`) | `GET /api/v1/asignaturas`<br>`GET /api/v1/asignaturas/{id_asignatura}` |
| **RF-013** | Mód. 5 Grupos y Horarios | Creación de oferta de grupos por período/nivel/modalidad/cupo vinculados a asignaturas de un plan vigente. | Danna Castro (`feature/academico-horarios-certificados`) | `GET/POST /api/v1/grupos`<br>`PUT /api/v1/grupos/{id_grupo}`<br>`POST /api/v1/grupos/{id_grupo}/asignaturas` |
| **RF-014** | Mód. 5 Grupos y Horarios | Asignación de docente `ACTIVO` a una asignatura ofertada en un grupo (`GrupoAsignatura`). | Danna Castro (`feature/academico-horarios-certificados`) | `GET/POST /api/v1/asignaciones-docente`<br>`DELETE /api/v1/asignaciones-docente/{id_asignacion}` |
| **RF-015** | Mód. 5 Grupos y Horarios | Gestión de espacios físicos y asignación a grupos validando `capacidad >= cupo` (DA-02). | Danna Castro (`feature/academico-horarios-certificados`) | `GET/POST /api/v1/espacios-fisicos`<br>`GET/POST/DELETE /api/v1/grupo-espacios` |
| **RF-016** | Mód. 5 Grupos y Horarios | Registro de horarios validando `hora_fin > hora_inicio` y cero solapamientos por docente, grupo y espacio (DA-02). | Danna Castro (`feature/academico-horarios-certificados`) | `GET/POST /api/v1/horarios`<br>`PUT/DELETE /api/v1/horarios/{id_horario}` |
| **RF-017** | Mód. 6 Calificaciones | Registro/actualización de calificaciones validando asignación del docente, escala `[ESCALA_MIN, ESCALA_MAX]` y ponderaciones parametrizadas. | Danna Castro (`feature/academico-horarios-certificados`) | `GET/POST /api/v1/calificaciones`<br>`PUT /api/v1/calificaciones/{id_matricula_asignatura}`<br>`GET /api/v1/calificaciones/{id_calificacion}` |
| **RF-018** | Mód. 7 Matrículas y Rubros | Gestión de rubros económicos por período rechazando códigos duplicados en el mismo período. | Santiago Segura (`feature/matriculas-finanzas-reportes`) | `GET/POST /api/v1/rubros`<br>`PUT/DELETE /api/v1/rubros/{id_rubro}` |
| **RF-019** | Mód. 7 Matrículas y Rubros | Registro de matrículas (asignaturas + rubros), control de cupo, no doble matrícula activa (DA-02) y máquina de estados. | Santiago Segura (`feature/matriculas-finanzas-reportes`) | `GET/POST /api/v1/matriculas`<br>`GET /api/v1/matriculas/{id_matricula}`<br>`PATCH /api/v1/matriculas/{id_matricula}/estado` |
| **RF-020** | Mód. 7 Matrículas y Rubros | Cobro de matrículas/pensiones con cálculo de subtotales/impuestos, emisión de comprobante y asiento automático (DA-01). | Santiago Segura (`feature/matriculas-finanzas-reportes`) | `POST/GET /api/v1/pagos`<br>`GET /api/v1/pagos/{id_pago}`<br>`POST /api/v1/pagos/{id_pago}/confirmar` |
| **RF-021** | Mód. 8 Certificados | Servicio web para sistemas externos autorizados (`X-API-Key` o Bearer) que retorna asignaturas y calificaciones sin exponer internos. | Danna Castro (`feature/academico-horarios-certificados`) | `GET /api/v1/certificados/consulta-academica` |
| **RF-022** | Mód. 9 Pagos y Finanzas | Registro de otros ingresos institucionales (`id_matricula = null`), numeración correlativa de comprobantes y anulación trazable. | Santiago Segura (`feature/matriculas-finanzas-reportes`) | `POST /api/v1/pagos`<br>`GET /api/v1/comprobantes`<br>`GET /api/v1/comprobantes/{id_comprobante}/pdf`<br>`POST /api/v1/comprobantes/{id_comprobante}/anular` |
| **RF-023** | Mód. 9 Pagos y Finanzas | Administración de caja, registro de ingresos/egresos con control de saldo y reversión trazable sin borrado físico. | Santiago Segura (`feature/matriculas-finanzas-reportes`) | `GET/POST /api/v1/caja`<br>`GET/POST /api/v1/caja/movimientos`<br>`POST /api/v1/caja/movimientos/{id_movimiento}/revertir` |
| **RF-024** | Mód. 9 Pagos y Finanzas | Generación atómica ACID (DA-01) de asientos contables en partida doble (`Debe == Haber > 0`) vinculados a cada movimiento. | Santiago Segura (`feature/matriculas-finanzas-reportes`) | `GET /api/v1/contabilidad/asientos`<br>`GET /api/v1/contabilidad/asientos/{id_asiento}` (generado automáticamente con `RF-020`/`RF-022`/`RF-023`) |
| **RF-025** | Mód. 10 Reportes | Reporte **Libro Diario** por rango de fechas con totales de Debe, Haber y diferencia (`json`, `csv`, `pdf`). | Santiago Segura (`feature/matriculas-finanzas-reportes`) | `GET /api/v1/reportes/libro-diario` |
| **RF-026** | Mód. 10 Reportes | Reporte **Récord Académico** por estudiante con períodos, niveles, asignaturas, notas finales y promedio (`json`, `pdf`). | Santiago Segura (`feature/matriculas-finanzas-reportes`) | `GET /api/v1/reportes/record-academico` |
| **RF-027** | Mód. 10 Reportes | Reporte **Horario de Clases** filtrado por período y grupo, docente o espacio físico (`json`, `pdf`). | Santiago Segura (`feature/matriculas-finanzas-reportes`) | `GET /api/v1/reportes/horario-clases` |
| **RF-028** | Mód. 10 Reportes | Reporte **Resumen de Comprobantes de Venta** por rango de fechas excluyendo anulados del total recaudado (`json`, `pdf`). | Santiago Segura (`feature/matriculas-finanzas-reportes`) | `GET /api/v1/reportes/comprobantes-venta` |

---

## 4. Requisitos No Funcionales (RNF) Clave Verificados en el Prototipo

- **Seguridad y Auditoría:** Autenticación stateless con JWT (HS256), contraseñas protegidas con PBKDF2-HMAC-SHA256 con sal aleatoria, RBAC por endpoint y protección `X-API-Key` para servicios externos.
- **Integridad Financiera (DA-01):** Atomicidad ACID en operaciones de caja y contabilidad; prohibición absoluta de `DELETE` físico sobre movimientos y asientos confirmados.
- **Integridad Académica (DA-02):** Validación previa al commit de identificaciones ecuatorianas, capacidades físicas, solapamientos horarios y duplicidad de matrículas.
- **Interoperabilidad y Contratos Uniformes:** Respuestas JSON estandarizadas (`ResponseRest<T>` / `ErrorRest`) y documentación interactiva OpenAPI 3.1 en `/docs`.
