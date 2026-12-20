# Borrador del Entregable — Tarea T02.03 

## Encabezado del Documento

- **Institución:** Universidad Politécnica Salesiana (UPS)
- **Carrera:** Ingeniería de Software / Computación
- **Asignatura:** Ingeniería de Software
- **Tarea:** T02.03 — Construcción del Prototipo Funcional Backend (API REST)
- **Proyecto:** Sistema de Gestión Escolar (SGE) — Backend API REST
- **Grupo:** Grupo 1
- **Fecha:** 20 de diciembre de 2026

---

## 1. Integrantes del Grupo 1

| # | Apellidos y Nombres | Rol y Rama Git | Módulos y Requerimientos Implementados |
| :-: | :--- | :--- | :--- |
| 1 | **Anastasio Montalván Adonis Ariel** | Líder de Repositorio & Integrante 1 (`feature/configuracion-personas`) | Infraestructura base (`config/`, `response/`, `base_repository.py`, `main.py`) + Módulo 1 Configuración (`RF-001`–`RF-005`), Módulo 2 Estudiantes (`RF-006`–`RF-007`), Módulo 3 Docentes (`RF-008`–`RF-009`), Documentación y QA |
| 2 | **Castro Burbano Danna Emilia** | Integrante 2 (`feature/academico-horarios-certificados`) | Módulo 4 Planes de Estudio (`RF-010`–`RF-012`), Módulo 5 Oferta de Grupos y Horarios con validador DA-02 (`RF-013`–`RF-016`), Módulo 6 Calificaciones (`RF-017`), Módulo 8 Certificados API Externa (`RF-021`) |
| 3 | **Segura Olaya Santiago Roberto** | Integrante 3 (`feature/matriculas-finanzas-reportes`) | Módulo 7 Matrículas (máquina de estados) y Rubros (`RF-018`–`RF-020`), Módulo 9 Pagos, Comprobantes, Caja y Contabilidad ACID DA-01 (`RF-022`–`RF-024`), Módulo 10 Reportes PDF/CSV/JSON (`RF-025`–`RF-028`) |

---

## 2. Enlace al Repositorio de Código y Gestión del Proyecto

- **Repositorio GitHub:** https://github.com/adonisanastacio099-code/sge-backend-grupo01
- **Tablero Kanban (GitHub Projects):** https://github.com/users/adonisanastacio099-code/projects/1
- **Documentación del Proyecto en el Repositorio:**
  - `README.md` (instalación, stack, credenciales demo y pruebas)
  - `docs/T02_01_resumen_requisitos.md` (trazabilidad RF-001 a RF-028)
  - `docs/T02_02_arquitectura_y_diseno.md` (arquitectura Figura 1, DA-01, DA-02 y diagramas)

---

## 3. Conclusiones de la Tarea

*(Extensión verificada: 196 palabras — cumple el rango solicitado de 190–200 palabras.)*

La construcción del prototipo backend del Sistema de Gestión Escolar (SGE) en FastAPI y SQLAlchemy 2.0 permitió validar de forma práctica la trazabilidad entre la especificación de requisitos (SRS T02.01), el diseño arquitectónico (SDD T02.02) y el código fuente ejecutable. La organización en capas —controladores REST, servicios de dominio, repositorios genéricos basados en CrudRepository, modelos ORM y respuestas estandarizadas mediante ResponseRest y ErrorRest— evitó el acoplamiento entre la capa HTTP y la lógica de negocio, facilitando el desarrollo paralelo de los tres integrantes mediante ramas independientes sin conflictos de integración.

La implementación de las decisiones arquitectónicas resultó determinante para la calidad del sistema: mediante DA-02 se blindaron reglas críticas previas a la persistencia, como la validación de cédula ecuatoriana, la capacidad física frente al cupo, la ausencia de cruces horarios y la prevención de doble matrícula; mientras que DA-01 garantizó la atomicidad ACID entre caja y contabilidad de partida doble con reversiones trazables sin borrado físico. Finalmente, la autenticación JWT con RBAC para los cinco perfiles internos, la documentación interactiva en Swagger y las pruebas automatizadas con Pytest demostraron que el prototipo satisface los 28 requerimientos funcionales con rigor técnico y trabajo colaborativo verificable en GitHub.

---

## 4. Anexo: Declaración de Uso de Inteligencia Artificial (IA)

| Campo | Detalle |
| :--- | :--- |
| **Herramienta de IA utilizada** | Antigravity (Google DeepMind — modelo Gemini) |
| **Propósito de uso** | Apoyo puntual únicamente para la resolución de errores específicos (*debugging*), consultas de sintaxis en FastAPI/SQLAlchemy 2.0 y la generación de una función utilitaria aislada (`validar_cedula_ecuatoriana`). El diseño y la codificación integral de los 10 módulos fueron realizados por el equipo. |
| **Prompt real empleado** | *"Genera en Python una función pura `validar_cedula_ecuatoriana(identificacion: str) -> bool` para la capa `app/config/validators.py` del SGE (decisión arquitectónica DA-02) que valide exactamente 10 dígitos numéricos ASCII, código de provincia ecuatoriana (01 a 24 o 30), tercer dígito menor a 6 para persona natural y el décimo dígito verificador mediante el algoritmo módulo 10, retornando False ante entradas inválidas sin lanzar excepciones."* |
| **Resumen de la respuesta obtenida** | La herramienta entregó únicamente el algoritmo de validación de cédula ecuatoriana solicitado y orientaciones puntuales para corregir errores de sintaxis en Pytest y SQLAlchemy. El equipo integró esta función en `app/config/validators.py` y programó de forma autónoma toda la arquitectura en capas, los 10 módulos (RF-001 a RF-028), las transacciones ACID (DA-01) y los reportes. |

### 4.1 Fragmento de Código Identificado Generado con IA (Numeral 7.6.1)

- **Archivo y ubicación en el repositorio:** `app/config/validators.py` — función `validar_cedula_ecuatoriana` (líneas 9–41, validador de dominio DA-02 aplicado en RF-006 Estudiantes y RF-008 Docentes).
- **Prompt específico utilizado:**

> *"Genera en Python una función pura `validar_cedula_ecuatoriana(identificacion: str) -> bool` para la capa `app/config/validators.py` del SGE (decisión arquitectónica DA-02) que valide exactamente 10 dígitos numéricos ASCII, código de provincia ecuatoriana (01 a 24 o 30), tercer dígito menor a 6 para persona natural y el décimo dígito verificador mediante el algoritmo módulo 10, retornando False ante entradas inválidas sin lanzar excepciones."*

- **Respuesta obtenida (fragmento exacto integrado en `app/config/validators.py`):**

```python
def validar_cedula_ecuatoriana(identificacion: str) -> bool:
    """Valida una cédula ecuatoriana de 10 dígitos usando el algoritmo módulo 10.
    Reglas:
    - Exactamente 10 dígitos numéricos ASCII.
    - Código de provincia entre 01 y 24, o 30 (ecuatorianos en el exterior).
    - Tercer dígito menor a 6 (persona natural).
    - Dígito verificador (décimo dígito) calculado por módulo 10.
    """
    if not isinstance(identificacion, str):
        return False
    if len(identificacion) != 10 or not identificacion.isascii() or not identificacion.isdigit():
        return False
    provincia = int(identificacion[0:2])
    if not ((1 <= provincia <= 24) or provincia == 30):
        return False
    tercer_digito = int(identificacion[2])
    if tercer_digito >= 6:
        return False
    coeficientes = (2, 1, 2, 1, 2, 1, 2, 1, 2)
    suma = 0
    for i, coef in enumerate(coeficientes):
        producto = int(identificacion[i]) * coef
        if producto >= 10:
            producto -= 9
        suma += producto
    residuo = suma % 10
    digito_verificador = 0 if residuo == 0 else 10 - residuo
    return digito_verificador == int(identificacion[9])

```
### 4.2 Revisión Crítica del Equipo (máximo 100 palabras — verificada: 87 palabras)

El equipo diseñó y programó de forma autónoma la arquitectura en capas y los 10 módulos del SGE, limitando el uso de IA únicamente a consultas de depuración y a la función utilitaria `validar_cedula_ecuatoriana`. Antes de integrar dicho fragmento en `app/config/validators.py`, se auditó su lógica frente a DA-02: se verificó el rechazo de caracteres no ASCII, el rango de provincias válidas (01–24 y 30) y el retorno seguro sin excepciones. La función se acopló a nuestra capa de servicios y se validó manualmente en Swagger y Pytest.
