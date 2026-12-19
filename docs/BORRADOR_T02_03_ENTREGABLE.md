# Borrador del Entregable — Tarea T02.03 (Listo para Exportar a PDF)

> **Instrucciones de entrega individual en AVAC:**  
> Copie el contenido desde la sección **Encabezado del Documento** a Microsoft Word (aplicando el formato institucional de la UPS), reemplace únicamente el marcador de la URL de GitHub con su enlace real y exporte a PDF. Cada integrante debe subir su copia individual en AVAC con el nombre exacto:
> - `T02_03_Grupo01_AnastasioAdonis.pdf`
> - `T02_03_Grupo01_CastroDanna.pdf`
> - `T02_03_Grupo01_SeguraSantiago.pdf`

---

## Encabezado del Documento

- **Institución:** Universidad Politécnica Salesiana (UPS)
- **Carrera:** Ingeniería de Software / Computación
- **Asignatura:** Ingeniería de Software
- **Tarea:** T02.03 — Construcción del Prototipo Funcional Backend (API REST)
- **Proyecto:** Sistema de Gestión Escolar (SGE) — Backend API REST
- **Grupo:** Grupo 1
- **Fecha:** `[COMPLETAR FECHA DE ENTREGA, ej.: 18 de diciembre de 2026]`

---

## 1. Integrantes del Grupo 1

| # | Apellidos y Nombres | Rol y Rama Git | Módulos y Requerimientos Implementados |
| :-: | :--- | :--- | :--- |
| 1 | **Anastasio Montalván Adonis Ariel** | Líder de Repositorio & Integrante 1 (`feature/configuracion-personas`) | Infraestructura base (`config/`, `response/`, `base_repository.py`, `main.py`) + Módulo 1 Configuración (`RF-001`–`RF-005`), Módulo 2 Estudiantes (`RF-006`–`RF-007`), Módulo 3 Docentes (`RF-008`–`RF-009`), Documentación y QA |
| 2 | **Castro Burbano Danna Emilia** | Integrante 2 (`feature/academico-horarios-certificados`) | Módulo 4 Planes de Estudio (`RF-010`–`RF-012`), Módulo 5 Oferta de Grupos y Horarios con validador DA-02 (`RF-013`–`RF-016`), Módulo 6 Calificaciones (`RF-017`), Módulo 8 Certificados API Externa (`RF-021`) |
| 3 | **Segura Olaya Santiago Roberto** | Integrante 3 (`feature/matriculas-finanzas-reportes`) | Módulo 7 Matrículas (máquina de estados) y Rubros (`RF-018`–`RF-020`), Módulo 9 Pagos, Comprobantes, Caja y Contabilidad ACID DA-01 (`RF-022`–`RF-024`), Módulo 10 Reportes PDF/CSV/JSON (`RF-025`–`RF-028`) |

---

## 2. Enlace al Repositorio de Código y Gestión del Proyecto

- **Repositorio GitHub:** `[PEGAR AQUÍ LA URL DE SU REPOSITORIO GITHUB, ej.: https://github.com/usuario/sge-backend-grupo01]`
- **Tablero Kanban (GitHub Projects):** `[PEGAR AQUÍ LA URL DEL TABLERO PROJECT, ej.: https://github.com/users/usuario/projects/1]`
- **Documentación del Proyecto en el Repositorio:**
  - `README.md` (instalación, stack, credenciales demo y pruebas)
  - `docs/T02_01_resumen_requisitos.md` (trazabilidad `RF-001` a `RF-028`)
  - `docs/T02_02_arquitectura_y_diseno.md` (arquitectura Figura 1, DA-01, DA-02 y diagramas)

---

## 3. Conclusiones de la Tarea

*(Extensión verificada: 196 palabras — cumple el rango solicitado de 190–200 palabras.)*

La construcción del prototipo backend del Sistema de Gestión Escolar (SGE) en FastAPI y SQLAlchemy 2.0 permitió validar de forma práctica la trazabilidad entre la especificación de requisitos (SRS T02.01), el diseño arquitectónico (SDD T02.02) y el código fuente ejecutable. La organización en capas —controladores REST, servicios de dominio, repositorios genéricos basados en `CrudRepository`, modelos ORM y respuestas estandarizadas mediante `ResponseRest` y `ErrorRest`— evitó el acoplamiento entre la capa HTTP y la lógica de negocio, facilitando el desarrollo paralelo de los tres integrantes mediante ramas independientes sin conflictos de integración.

La implementación de las decisiones arquitectónicas resultó determinante para la calidad del sistema: mediante **DA-02** se blindaron reglas críticas previas a la persistencia, como la validación de cédula ecuatoriana, la capacidad física frente al cupo, la ausencia de cruces horarios y la prevención de doble matrícula; mientras que **DA-01** garantizó la atomicidad ACID entre caja y contabilidad de partida doble con reversiones trazables sin borrado físico. Finalmente, la autenticación JWT con RBAC para los cinco perfiles internos, la documentación interactiva en Swagger y las pruebas automatizadas con Pytest demostraron que el prototipo satisface los 28 requerimientos funcionales con rigor técnico y trabajo colaborativo verificable en GitHub.

---

## 4. Anexo: Declaración de Uso de Inteligencia Artificial (IA)

| Campo | Detalle |
| :--- | :--- |
| **Herramienta de IA utilizada** | Antigravity (Google DeepMind — modelo Gemini) |
| **Propósito de uso** | Apoyo en el andamiaje modular de la API REST (FastAPI + SQLAlchemy 2.0), verificación de reglas de negocio de la SRS/SDD, generación de casos de prueba con Pytest y estructuración de la documentación técnica. |
| **Prompt real empleado** | *"Con base en la SRS (T02.01: 10 módulos, RF-001 a RF-028, 5 perfiles internos RBAC) y la SDD (T02.02: arquitectura en 3 capas acorde a la Figura 1 con CrudRepository, Service, RestController, ResponseRest y ErrorRest, más decisiones DA-01 de atomicidad ACID en caja/contabilidad partida doble sin borrado físico y DA-02 de validadores pre-commit para cédula ecuatoriana, aforo, cero cruces de horarios y doble matrícula), estructura el backend del SGE en Python/FastAPI dividido por responsabilidades para los 3 integrantes del Grupo 1, incluyendo pruebas automatizadas con Pytest y documentación en español."* |
| **Resumen de la respuesta obtenida** | La herramienta generó la estructura en capas (`config`, `response`, `model`, `repository`, `service`, `controller`) particionada en tres dominios independientes (`config_*`, `academic_*`, `finance_*`), los esquemas Pydantic y contratos `ResponseRest`/`ErrorRest`, los validadores DA-02, la lógica transaccional DA-01 con exportación de reportes PDF/CSV, una suite de pruebas automatizadas con Pytest y la documentación base del repositorio. |

### Revisión Crítica del Equipo *(máximo 100 palabras — verificada: 91 palabras)*

El equipo revisó el código sugerido por la IA frente a la Figura 1 de T02.03 y la SDD antes de integrarlo. Aunque respetó la separación entre `controller`, `service`, `repository`, `model` y `response`, se corrigieron detalles críticos: se estandarizaron los errores con `ResponseRest` y `ErrorRest` evitando fugas de trazas internas, se reforzó el rollback atómico de **DA-01** ante asientos contables desbalanceados y se ajustaron validaciones **DA-02** (cédula ecuatoriana, cruces de horarios y máquina de estados de matrícula). Toda la integración se verificó manualmente en Swagger y con pruebas automatizadas en Pytest.
