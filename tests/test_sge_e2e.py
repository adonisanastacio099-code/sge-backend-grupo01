"""Pruebas E2E integrales del SGE Backend (RF-001 a RF-028, DA-01 y DA-02).

Verifica:
- Salud del servicio, OpenAPI/Swagger (/openapi.json, /docs) y semilla idempotente.
- Autenticación JWT y control de acceso RBAC 403 (RF-001 a RF-003).
- Plan de cuentas jerárquico y parámetros generales (RF-004, RF-005).
- Estudiantes y Docentes con validación de cédula ecuatoriana DA-02 (RF-006 a RF-009).
- Planes, Asignaturas (bloqueo cambio código en grupo activo RF-011), Grupos
  (plan vigente RF-013), Espacios (capacidad >= cupo RF-015) y Horarios sin
  solapamientos docente/grupo/espacio (DA-02, RF-016).
- Rubros y Matrículas (no doble matrícula activa DA-02 y máquina de estados SDD 2.4.4).
- Calificaciones ponderadas con control de docente (RF-017) y API Externa de
  Certificados (RF-021: 401 sin clave, 200 con X-API-Key, 404 controlado).
- Pagos, Comprobantes correlativos, Caja y Contabilidad ACID DA-01 (rollback
  atómico, partida doble, bloqueo DELETE 409 y reversión trazable).
- Reportes RF-025 a RF-028 en JSON, CSV y PDF (%PDF) excluyendo anulados.
"""

from typing import Any, Dict

from fastapi.testclient import TestClient

# Cédulas ecuatorianas válidas (algoritmo módulo 10 verificado)
CEDULA_DOCENTE_SEED = "1710034065"
CEDULA_DOCENTE_EXTRA = "0912345675"
CEDULA_ESTUDIANTE_1 = "1713175071"
CEDULA_ESTUDIANTE_2 = "1722222229"
CEDULA_INVALIDA_DIGITO = "1713175079"
CEDULA_INVALIDA_PROVINCIA = "9912345678"

EXTERNAL_API_KEY = "sge-external-api-key-2027"


# ============================================================================
# 1. Salud del servicio y Swagger / OpenAPI
# ============================================================================


def test_health_root_and_swagger_openapi(client: TestClient) -> None:
    resp_root = client.get("/")
    assert resp_root.status_code == 200
    body_root = resp_root.json()
    assert body_root["errors"] == []
    assert body_root["data"][0]["version"] == "1.0.0"

    resp_health = client.get("/health")
    assert resp_health.status_code == 200
    assert resp_health.json()["data"][0]["status"] == "ok"

    resp_openapi = client.get("/openapi.json")
    assert resp_openapi.status_code == 200
    spec = resp_openapi.json()
    assert "Sistema de Gestión Educativa" in spec["info"]["title"]
    assert "/api/v1/auth/login" in spec["paths"]
    assert "/api/v1/horarios" in spec["paths"]
    assert "/api/v1/reportes/libro-diario" in spec["paths"]

    resp_docs = client.get("/docs")
    assert resp_docs.status_code == 200
    assert "swagger-ui" in resp_docs.text.lower()


# ============================================================================
# 2. Autenticación, Usuarios y RBAC 403 (RF-001 a RF-003)
# ============================================================================


def test_auth_demo_users_and_rbac_enforcement(client: TestClient, auth_headers) -> None:
    # Los 5 usuarios demo documentados en README.md deben autenticarse correctamente
    demo_users = [
        ("admin", "Admin123*", "Administrador"),
        ("director", "Director123*", "Director"),
        ("administrativo", "Administ123*", "Personal administrativo"),
        ("coordinador", "Coord123*", "Coordinador académico"),
        ("docente", "Docente123*", "Docente"),
    ]
    for username, password, expected_role in demo_users:
        resp = client.post(
            "/api/v1/auth/login",
            json={"nombre_usuario": username, "contrasena": password},
        )
        assert resp.status_code == 200
        data = resp.json()["data"][0]
        assert data["token_type"] == "bearer"
        assert data["usuario"]["perfil"]["nombre"] == expected_role

    # Sin token -> 401 controlado en ResponseRest
    unauth = client.get("/api/v1/usuarios")
    assert unauth.status_code == 401
    assert unauth.json()["data"] is None
    assert unauth.json()["errors"][0]["codigo"] == 401

    admin_hdr = auth_headers("admin", "Admin123*")
    docente_hdr = auth_headers("docente", "Docente123*")

    # /auth/me devuelve usuario autenticado
    me_resp = client.get("/api/v1/auth/me", headers=admin_hdr)
    assert me_resp.status_code == 200
    assert me_resp.json()["data"][0]["nombre_usuario"] == "admin"

    # RF-003: Docente no puede crear usuarios -> 403 sin modificar BD
    usuarios_antes = len(client.get("/api/v1/usuarios", headers=admin_hdr).json()["data"])
    forbidden = client.post(
        "/api/v1/usuarios",
        headers=docente_hdr,
        json={
            "nombres": "Intruso",
            "apellidos": "Test",
            "correo": "intruso@ups.edu.ec",
            "nombre_usuario": "intruso",
            "contrasena": "Password123*",
            "id_perfil": 1,
        },
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["errors"][0]["codigo"] == 403
    usuarios_despues = len(client.get("/api/v1/usuarios", headers=admin_hdr).json()["data"])
    assert usuarios_despues == usuarios_antes

    # RF-001: Validación de correo y creación de usuario
    bad_email = client.post(
        "/api/v1/usuarios",
        headers=admin_hdr,
        json={
            "nombres": "Juan",
            "apellidos": "Prueba",
            "correo": "correo-invalido",
            "nombre_usuario": "jprueba",
            "contrasena": "Password123*",
            "id_perfil": 5,
        },
    )
    assert bad_email.status_code == 400
    assert bad_email.json()["errors"][0]["campo"] == "correo"

    created = client.post(
        "/api/v1/usuarios",
        headers=admin_hdr,
        json={
            "nombres": "Juan",
            "apellidos": "Prueba",
            "correo": "juan.prueba@ups.edu.ec",
            "nombre_usuario": "jprueba",
            "contrasena": "Password123*",
            "id_perfil": 5,
        },
    )
    assert created.status_code == 201
    uid = created.json()["data"][0]["id_usuario"]

    # RF-002: Búsqueda requiere >= 3 caracteres
    short_q = client.get("/api/v1/usuarios?q=ju", headers=admin_hdr)
    assert short_q.status_code == 400
    valid_q = client.get("/api/v1/usuarios?q=jprueba", headers=admin_hdr)
    assert valid_q.status_code == 200
    assert len(valid_q.json()["data"]) == 1

    # RF-002: Actualización registra fecha_modificacion
    updated = client.put(
        f"/api/v1/usuarios/{uid}",
        headers=admin_hdr,
        json={"nombres": "Juan Carlos"},
    )
    assert updated.status_code == 200
    assert updated.json()["data"][0]["nombres"] == "Juan Carlos"
    assert updated.json()["data"][0]["fecha_modificacion"] is not None

    # RF-003: Perfiles y permisos
    perm_resp = client.post(
        "/api/v1/permisos",
        headers=admin_hdr,
        json={"nombre": "auditoria.lectura", "descripcion": "Solo lectura auditoría"},
    )
    assert perm_resp.status_code == 201
    perm_id = perm_resp.json()["data"][0]["id_permiso"]

    perfil_resp = client.post(
        "/api/v1/perfiles",
        headers=admin_hdr,
        json={"nombre": "Auditor", "descripcion": "Perfil auditor", "permiso_ids": [perm_id]},
    )
    assert perfil_resp.status_code == 201
    perfil_id = perfil_resp.json()["data"][0]["id_perfil"]
    assert len(perfil_resp.json()["data"][0]["permisos"]) == 1

    assign_resp = client.put(
        f"/api/v1/perfiles/{perfil_id}/permisos",
        headers=admin_hdr,
        json={"permiso_ids": [perm_id]},
    )
    assert assign_resp.status_code == 200


# ============================================================================
# 3. Plan de Cuentas Jerárquico y Parámetros Generales (RF-004, RF-005)
# ============================================================================


def test_plan_cuentas_jerarquico_and_parametros(client: TestClient, auth_headers) -> None:
    admin_hdr = auth_headers("admin", "Admin123*")

    cuentas = client.get("/api/v1/cuentas-contables", headers=admin_hdr)
    assert cuentas.status_code == 200
    codigos = {c["codigo"]: c for c in cuentas.json()["data"]}
    assert "1.1.01" in codigos
    assert "4.1.01" in codigos
    assert "5.1.01" in codigos

    # Código contable no jerárquico -> 400
    bad_code = client.post(
        "/api/v1/cuentas-contables",
        headers=admin_hdr,
        json={"codigo": "CTA-ABC", "nombre": "Inválida", "clasificacion": "ACTIVO"},
    )
    assert bad_code.status_code == 400

    # Crear subcuenta válida bajo 1.1
    padre_11 = codigos["1.1"]["id_cuenta"]
    new_cta = client.post(
        "/api/v1/cuentas-contables",
        headers=admin_hdr,
        json={
            "codigo": "1.1.02",
            "nombre": "Bancos",
            "clasificacion": "ACTIVO",
            "id_cuenta_padre": padre_11,
        },
    )
    assert new_cta.status_code == 201
    assert new_cta.json()["data"][0]["id_cuenta_padre"] == padre_11

    # Duplicado -> 409
    dup_cta = client.post(
        "/api/v1/cuentas-contables",
        headers=admin_hdr,
        json={
            "codigo": "1.1.02",
            "nombre": "Bancos Duplicado",
            "clasificacion": "ACTIVO",
        },
    )
    assert dup_cta.status_code == 409

    # RF-005: Parámetros generales
    params = client.get("/api/v1/parametros", headers=admin_hdr)
    assert params.status_code == 200
    claves = {p["clave"]: p["valor"] for p in params.json()["data"]}
    assert claves["ESCALA_MIN"] == "0"
    assert claves["ESCALA_MAX"] == "10"
    assert claves["SERIE_COMPROBANTE_DEFAULT"] == "001-001"

    upd_param = client.put(
        "/api/v1/parametros/clave/TELEFONO",
        headers=admin_hdr,
        json={"valor": "02-3962999"},
    )
    assert upd_param.status_code == 200
    get_param = client.get("/api/v1/parametros/TELEFONO", headers=admin_hdr)
    assert get_param.status_code == 200
    assert get_param.json()["data"][0]["valor"] == "02-3962999"


# ============================================================================
# 4. Estudiantes y Docentes con Cédula Ecuatoriana DA-02 (RF-006 a RF-009)
# ============================================================================


def test_estudiantes_and_docentes_cedula_da02(client: TestClient, auth_headers) -> None:
    administ_hdr = auth_headers("administrativo", "Administ123*")
    coord_hdr = auth_headers("coordinador", "Coord123*")

    # Cédula inválida (dígito verificador incorrecto y provincia inválida) -> 400
    for bad_ced in (CEDULA_INVALIDA_DIGITO, CEDULA_INVALIDA_PROVINCIA, "12345"):
        resp = client.post(
            "/api/v1/estudiantes",
            headers=administ_hdr,
            json={
                "identificacion": bad_ced,
                "nombres": "Estudiante",
                "apellidos": "Inválido",
                "fecha_nacimiento": "2012-03-10",
                "direccion": "Quito",
                "contacto": "0990000000",
                "representante_legal": "Rep Legal",
            },
        )
        assert resp.status_code == 400
        assert resp.json()["errors"][0]["campo"] == "identificacion"

    # Registro exitoso de estudiante
    est_resp = client.post(
        "/api/v1/estudiantes",
        headers=administ_hdr,
        json={
            "identificacion": CEDULA_ESTUDIANTE_1,
            "nombres": "Mateo Sebastián",
            "apellidos": "Pérez Gómez",
            "fecha_nacimiento": "2012-05-14",
            "direccion": "Av. 12 de Octubre",
            "contacto": "0991234567",
            "representante_legal": "Carlos Pérez",
        },
    )
    assert est_resp.status_code == 201

    # Duplicado -> 409 controlado
    dup_est = client.post(
        "/api/v1/estudiantes",
        headers=administ_hdr,
        json={
            "identificacion": CEDULA_ESTUDIANTE_1,
            "nombres": "Mateo",
            "apellidos": "Duplicado",
            "fecha_nacimiento": "2012-05-14",
            "direccion": "Av. 12 de Octubre",
            "contacto": "0991234567",
            "representante_legal": "Carlos Pérez",
        },
    )
    assert dup_est.status_code == 409

    # Consulta exacta y búsqueda >= 3 caracteres (RF-007)
    by_id = client.get(
        f"/api/v1/estudiantes/identificacion/{CEDULA_ESTUDIANTE_1}",
        headers=administ_hdr,
    )
    assert by_id.status_code == 200
    assert by_id.json()["data"][0]["nombres"] == "Mateo Sebastián"

    assert client.get("/api/v1/estudiantes?q=Ma", headers=administ_hdr).status_code == 400
    search_est = client.get("/api/v1/estudiantes?q=Mateo", headers=administ_hdr)
    assert search_est.status_code == 200
    assert len(search_est.json()["data"]) == 1

    # Docentes (RF-008, RF-009): cédula inválida -> 400, válida -> 201, duplicada -> 409
    bad_doc = client.post(
        "/api/v1/docentes",
        headers=coord_hdr,
        json={
            "identificacion": CEDULA_INVALIDA_DIGITO,
            "nombres": "Doc",
            "apellidos": "Mal",
            "contacto": "0981111111",
            "formacion_academica": "Licenciado",
            "especialidad": "Física",
        },
    )
    assert bad_doc.status_code == 400

    doc_ok = client.post(
        "/api/v1/docentes",
        headers=coord_hdr,
        json={
            "identificacion": CEDULA_DOCENTE_EXTRA,
            "nombres": "María Fernanda",
            "apellidos": "López Vera",
            "contacto": "0987654321",
            "formacion_academica": "Magíster en Física",
            "especialidad": "Física",
        },
    )
    assert doc_ok.status_code == 201

    doc_dup = client.post(
        "/api/v1/docentes",
        headers=coord_hdr,
        json={
            "identificacion": CEDULA_DOCENTE_EXTRA,
            "nombres": "María",
            "apellidos": "Duplicada",
            "contacto": "0987654321",
            "formacion_academica": "Magíster",
            "especialidad": "Física",
        },
    )
    assert doc_dup.status_code == 409

    # El docente semilla con cédula 1710034065 existe y se consulta por identificación
    doc_seed = client.get(
        f"/api/v1/docentes?identificacion={CEDULA_DOCENTE_SEED}",
        headers=coord_hdr,
    )
    assert doc_seed.status_code == 200
    assert len(doc_seed.json()["data"]) == 1


# ============================================================================
# 5. Flujo Académico, Matrículas, Calificaciones, Certificados, Finanzas DA-01
#    y Reportes RF-025..RF-028 (End-to-End completo)
# ============================================================================


def test_full_academic_finance_da01_da02_and_reports_e2e(
    client: TestClient,
    auth_headers,
) -> None:
    admin_hdr = auth_headers("admin", "Admin123*")
    coord_hdr = auth_headers("coordinador", "Coord123*")
    administ_hdr = auth_headers("administrativo", "Administ123*")
    director_hdr = auth_headers("director", "Director123*")
    docente_hdr = auth_headers("docente", "Docente123*")

    # --- A. Setup académico (RF-010..RF-016) ---
    nivel = client.post(
        "/api/v1/niveles",
        headers=coord_hdr,
        json={"nombre": "Bachillerato General"},
    )
    assert nivel.status_code == 201
    id_nivel = nivel.json()["data"][0]["id_nivel"]

    # Periodo con fechas inválidas -> 400
    bad_per = client.post(
        "/api/v1/periodos",
        headers=coord_hdr,
        json={"nombre": "2026-BAD", "fecha_inicio": "2027-07-01", "fecha_fin": "2026-09-01"},
    )
    assert bad_per.status_code == 400

    periodo = client.post(
        "/api/v1/periodos",
        headers=coord_hdr,
        json={"nombre": "2026-2027", "fecha_inicio": "2026-09-01", "fecha_fin": "2027-06-30"},
    )
    assert periodo.status_code == 201
    id_periodo = periodo.json()["data"][0]["id_periodo"]

    plan_vigente = client.post(
        "/api/v1/planes-estudio",
        headers=coord_hdr,
        json={"nombre": "Plan 2026", "vigente": True, "id_nivel": id_nivel},
    )
    assert plan_vigente.status_code == 201
    id_plan_vigente = plan_vigente.json()["data"][0]["id_plan"]

    plan_no_vigente = client.post(
        "/api/v1/planes-estudio",
        headers=coord_hdr,
        json={"nombre": "Plan Antiguo 2020", "vigente": False, "id_nivel": id_nivel},
    )
    assert plan_no_vigente.status_code == 201
    id_plan_no_vigente = plan_no_vigente.json()["data"][0]["id_plan"]

    asig_mat = client.post(
        "/api/v1/asignaturas",
        headers=coord_hdr,
        json={"codigo": "MAT-101", "nombre": "Matemáticas I", "id_plan": id_plan_vigente},
    )
    assert asig_mat.status_code == 201
    id_asig_mat = asig_mat.json()["data"][0]["id_asignatura"]

    asig_fis = client.post(
        "/api/v1/asignaturas",
        headers=coord_hdr,
        json={"codigo": "FIS-101", "nombre": "Física I", "id_plan": id_plan_vigente},
    )
    assert asig_fis.status_code == 201
    id_asig_fis = asig_fis.json()["data"][0]["id_asignatura"]

    asig_old = client.post(
        "/api/v1/asignaturas",
        headers=coord_hdr,
        json={"codigo": "OLD-001", "nombre": "Historia Antigua", "id_plan": id_plan_no_vigente},
    )
    assert asig_old.status_code == 201
    id_asig_old = asig_old.json()["data"][0]["id_asignatura"]

    # RF-013: Grupo rechazado si asignatura no pertenece a plan vigente
    bad_grp = client.post(
        "/api/v1/grupos",
        headers=coord_hdr,
        json={
            "nombre": "Paralelo Inválido",
            "modalidad": "PRESENCIAL",
            "cupo": 25,
            "id_periodo": id_periodo,
            "id_nivel": id_nivel,
            "asignatura_ids": [id_asig_old],
        },
    )
    assert bad_grp.status_code == 400

    # Crear Grupo A (cupo 25) con MAT-101 y FIS-101
    grp_a = client.post(
        "/api/v1/grupos",
        headers=coord_hdr,
        json={
            "nombre": "1ro BGU - Paralelo A",
            "modalidad": "PRESENCIAL",
            "cupo": 25,
            "id_periodo": id_periodo,
            "id_nivel": id_nivel,
            "asignatura_ids": [id_asig_mat, id_asig_fis],
        },
    )
    assert grp_a.status_code == 201
    grp_a_data = grp_a.json()["data"][0]
    id_grupo_a = grp_a_data["id_grupo"]
    ga_by_code = {a["codigo"]: a["id_grupo_asignatura"] for a in grp_a_data["asignaturas"]}
    id_ga_mat_a = ga_by_code["MAT-101"]
    id_ga_fis_a = ga_by_code["FIS-101"]

    # Crear Grupo B (cupo 20) para probar conflicto de espacio físico
    grp_b = client.post(
        "/api/v1/grupos",
        headers=coord_hdr,
        json={
            "nombre": "1ro BGU - Paralelo B",
            "modalidad": "PRESENCIAL",
            "cupo": 20,
            "id_periodo": id_periodo,
            "id_nivel": id_nivel,
            "asignatura_ids": [id_asig_fis],
        },
    )
    assert grp_b.status_code == 201
    grp_b_data = grp_b.json()["data"][0]
    id_grupo_b = grp_b_data["id_grupo"]
    id_ga_fis_b = grp_b_data["asignaturas"][0]["id_grupo_asignatura"]

    # RF-011: Bloquear cambio de código cuando asignatura pertenece a grupo ACTIVO -> 409
    block_code = client.put(
        f"/api/v1/asignaturas/{id_asig_mat}",
        headers=coord_hdr,
        json={"codigo": "MAT-999"},
    )
    assert block_code.status_code == 409

    # Permitir editar nombre sin cambiar código
    ok_name = client.put(
        f"/api/v1/asignaturas/{id_asig_mat}",
        headers=coord_hdr,
        json={"nombre": "Matemáticas Avanzadas I"},
    )
    assert ok_name.status_code == 200

    # Obtener docente semilla (vinculado al usuario 'docente') y crear 2do docente activo
    doc_seed = client.get(
        f"/api/v1/docentes?identificacion={CEDULA_DOCENTE_SEED}",
        headers=coord_hdr,
    ).json()["data"][0]
    id_docente_seed = doc_seed["id_docente"]

    doc_extra = client.post(
        "/api/v1/docentes",
        headers=coord_hdr,
        json={
            "identificacion": CEDULA_DOCENTE_EXTRA,
            "nombres": "Ana",
            "apellidos": "Mendoza",
            "contacto": "0988888888",
            "formacion_academica": "PhD Física",
            "especialidad": "Física",
            "estado": "ACTIVO",
        },
    ).json()["data"][0]
    id_docente_extra = doc_extra["id_docente"]

    # Asignaciones docentes (RF-014)
    asig_doc_1 = client.post(
        "/api/v1/asignaciones-docente",
        headers=coord_hdr,
        json={"id_grupo_asignatura": id_ga_mat_a, "id_docente": id_docente_seed},
    )
    assert asig_doc_1.status_code == 201
    id_asig_doc_1 = asig_doc_1.json()["data"][0]["id_asignacion"]

    asig_doc_2 = client.post(
        "/api/v1/asignaciones-docente",
        headers=coord_hdr,
        json={"id_grupo_asignatura": id_ga_fis_a, "id_docente": id_docente_extra},
    )
    assert asig_doc_2.status_code == 201
    id_asig_doc_2 = asig_doc_2.json()["data"][0]["id_asignacion"]

    asig_doc_3 = client.post(
        "/api/v1/asignaciones-docente",
        headers=coord_hdr,
        json={"id_grupo_asignatura": id_ga_fis_b, "id_docente": id_docente_extra},
    )
    assert asig_doc_3.status_code == 201
    id_asig_doc_3 = asig_doc_3.json()["data"][0]["id_asignacion"]

    # Espacios físicos (RF-015 / DA-02: capacidad < cupo rechazado)
    esp_small = client.post(
        "/api/v1/espacios-fisicos",
        headers=coord_hdr,
        json={"nombre": "Sala Pequeña", "capacidad": 10, "tipo": "AULA"},
    ).json()["data"][0]
    esp_aula_101 = client.post(
        "/api/v1/espacios-fisicos",
        headers=coord_hdr,
        json={"nombre": "Aula 101", "capacidad": 30, "tipo": "AULA"},
    ).json()["data"][0]
    esp_aula_102 = client.post(
        "/api/v1/espacios-fisicos",
        headers=coord_hdr,
        json={"nombre": "Aula 102", "capacidad": 30, "tipo": "AULA"},
    ).json()["data"][0]

    bad_ge = client.post(
        "/api/v1/grupo-espacios",
        headers=coord_hdr,
        json={"id_grupo": id_grupo_a, "id_espacio": esp_small["id_espacio"]},
    )
    assert bad_ge.status_code == 400

    ge_a_101 = client.post(
        "/api/v1/grupo-espacios",
        headers=coord_hdr,
        json={"id_grupo": id_grupo_a, "id_espacio": esp_aula_101["id_espacio"]},
    )
    assert ge_a_101.status_code == 201
    id_ge_a_101 = ge_a_101.json()["data"][0]["id_grupo_espacio"]

    ge_a_102 = client.post(
        "/api/v1/grupo-espacios",
        headers=coord_hdr,
        json={"id_grupo": id_grupo_a, "id_espacio": esp_aula_102["id_espacio"]},
    )
    assert ge_a_102.status_code == 201
    id_ge_a_102 = ge_a_102.json()["data"][0]["id_grupo_espacio"]

    ge_b_101 = client.post(
        "/api/v1/grupo-espacios",
        headers=coord_hdr,
        json={"id_grupo": id_grupo_b, "id_espacio": esp_aula_101["id_espacio"]},
    )
    assert ge_b_101.status_code == 201
    id_ge_b_101 = ge_b_101.json()["data"][0]["id_grupo_espacio"]

    # Horarios DA-02 (RF-016): crear bloque base y probar 3 tipos de solapamiento
    hor_1 = client.post(
        "/api/v1/horarios",
        headers=coord_hdr,
        json={
            "dia": "LUNES",
            "hora_inicio": "08:00:00",
            "hora_fin": "10:00:00",
            "id_asignacion": id_asig_doc_1,
            "id_grupo_espacio": id_ge_a_101,
        },
    )
    assert hor_1.status_code == 201

    # Conflicto de docente (mismo docente, franja solapada) -> 409
    overlap_doc = client.post(
        "/api/v1/horarios",
        headers=coord_hdr,
        json={
            "dia": "LUNES",
            "hora_inicio": "09:00:00",
            "hora_fin": "11:00:00",
            "id_asignacion": id_asig_doc_1,
            "id_grupo_espacio": id_ge_a_102,
        },
    )
    assert overlap_doc.status_code == 409

    # Conflicto de grupo (mismo grupo A, otro docente, otra aula, franja solapada) -> 409
    overlap_grp = client.post(
        "/api/v1/horarios",
        headers=coord_hdr,
        json={
            "dia": "LUNES",
            "hora_inicio": "08:30:00",
            "hora_fin": "09:30:00",
            "id_asignacion": id_asig_doc_2,
            "id_grupo_espacio": id_ge_a_102,
        },
    )
    assert overlap_grp.status_code == 409

    # Conflicto de espacio (otro grupo B, otro docente, misma Aula 101, franja solapada) -> 409
    overlap_esp = client.post(
        "/api/v1/horarios",
        headers=coord_hdr,
        json={
            "dia": "LUNES",
            "hora_inicio": "08:30:00",
            "hora_fin": "09:30:00",
            "id_asignacion": id_asig_doc_3,
            "id_grupo_espacio": id_ge_b_101,
        },
    )
    assert overlap_esp.status_code == 409

    # --- B. Rubros y Matrículas (RF-018, RF-019, DA-02, SDD 2.4.4) ---
    est = client.post(
        "/api/v1/estudiantes",
        headers=administ_hdr,
        json={
            "identificacion": CEDULA_ESTUDIANTE_1,
            "nombres": "Sofía",
            "apellidos": "Herrera",
            "fecha_nacimiento": "2010-08-20",
            "direccion": "Av. Amazonas",
            "contacto": "0995555555",
            "representante_legal": "Luis Herrera",
        },
    ).json()["data"][0]
    id_estudiante = est["id_estudiante"]

    rubro = client.post(
        "/api/v1/rubros",
        headers=administ_hdr,
        json={
            "codigo": "MAT-2026",
            "descripcion": "Matrícula ordinaria 2026-2027",
            "importe": 150.00,
            "condicion_tributaria": "EXENTO",
            "id_periodo": id_periodo,
        },
    )
    assert rubro.status_code == 201
    id_rubro = rubro.json()["data"][0]["id_rubro"]

    # Código de rubro duplicado en mismo período -> 409
    dup_rubro = client.post(
        "/api/v1/rubros",
        headers=administ_hdr,
        json={
            "codigo": "MAT-2026",
            "descripcion": "Duplicado",
            "importe": 100.00,
            "condicion_tributaria": "EXENTO",
            "id_periodo": id_periodo,
        },
    )
    assert dup_rubro.status_code == 409

    # Registrar matrícula en PENDIENTE y verificar máquina de estados SDD 2.4.4
    mat_resp = client.post(
        "/api/v1/matriculas",
        headers=administ_hdr,
        json={
            "estado": "PENDIENTE",
            "id_estudiante": id_estudiante,
            "id_periodo": id_periodo,
            "id_nivel": id_nivel,
            "id_grupo": id_grupo_a,
            "rubro_ids": [id_rubro],
        },
    )
    assert mat_resp.status_code == 201
    mat_data = mat_resp.json()["data"][0]
    id_matricula = mat_data["id_matricula"]
    id_mat_rubro = mat_data["rubros"][0]["id_matricula_rubro"]
    ma_by_code = {a["codigo"]: a["id_matricula_asignatura"] for a in mat_data["asignaturas"]}
    id_ma_mat = ma_by_code["MAT-101"]

    # Transición inválida PENDIENTE -> FINALIZADA -> 409
    bad_trans = client.patch(
        f"/api/v1/matriculas/{id_matricula}/estado",
        headers=administ_hdr,
        json={"estado": "FINALIZADA"},
    )
    assert bad_trans.status_code == 409

    # Transiciones válidas: PENDIENTE -> VALIDANDO -> REGISTRADA
    assert (
        client.patch(
            f"/api/v1/matriculas/{id_matricula}/estado",
            headers=administ_hdr,
            json={"estado": "VALIDANDO"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/matriculas/{id_matricula}/estado",
            headers=administ_hdr,
            json={"estado": "REGISTRADA"},
        ).status_code
        == 200
    )

    # DA-02: Bloquear doble matrícula REGISTRADA/ACTIVA en el mismo período -> 409
    dup_mat = client.post(
        "/api/v1/matriculas",
        headers=administ_hdr,
        json={
            "estado": "REGISTRADA",
            "id_estudiante": id_estudiante,
            "id_periodo": id_periodo,
            "id_nivel": id_nivel,
            "id_grupo": id_grupo_b,
        },
    )
    assert dup_mat.status_code == 409

    # --- C. Calificaciones (RF-017) y API Externa de Certificados (RF-021) ---
    # Crear un segundo usuario con perfil Docente sin asignación para probar 403
    perfiles = client.get("/api/v1/perfiles", headers=admin_hdr).json()["data"]
    id_perfil_docente = next(p["id_perfil"] for p in perfiles if p["nombre"] == "Docente")
    client.post(
        "/api/v1/usuarios",
        headers=admin_hdr,
        json={
            "nombres": "Docente",
            "apellidos": "No Asignado",
            "correo": "docente2@ups.edu.ec",
            "nombre_usuario": "docente2",
            "contrasena": "Docente2*123",
            "id_perfil": id_perfil_docente,
        },
    )
    docente2_hdr = auth_headers("docente2", "Docente2*123")

    unassigned_grade = client.post(
        "/api/v1/calificaciones",
        headers=docente2_hdr,
        json={
            "id_matricula_asignatura": id_ma_mat,
            "componentes": {"aporte1": 8.0, "aporte2": 8.0, "examen": 8.0},
        },
    )
    assert unassigned_grade.status_code == 403

    # Nota fuera de escala [0, 10] -> 400
    out_of_scale = client.post(
        "/api/v1/calificaciones",
        headers=docente_hdr,
        json={
            "id_matricula_asignatura": id_ma_mat,
            "componentes": {"aporte1": 12.5, "aporte2": 8.0, "examen": 9.0},
        },
    )
    assert out_of_scale.status_code == 400

    # Registro válido por docente asignado: 9.0*0.3 + 8.0*0.3 + 10.0*0.4 = 9.10
    grade_ok = client.post(
        "/api/v1/calificaciones",
        headers=docente_hdr,
        json={
            "id_matricula_asignatura": id_ma_mat,
            "componentes": {"aporte1": 9.0, "aporte2": 8.0, "examen": 10.0},
        },
    )
    assert grade_ok.status_code == 201
    assert grade_ok.json()["data"][0]["nota_final"] == 9.1

    # RF-021: API Externa de Certificados (401 sin clave, 200 con X-API-Key, 404 controlado)
    cert_no_key = client.get(
        f"/api/v1/certificados/consulta-academica?identificacion={CEDULA_ESTUDIANTE_1}&periodo=2026-2027"
    )
    assert cert_no_key.status_code == 401

    cert_ok = client.get(
        f"/api/v1/certificados/consulta-academica?identificacion={CEDULA_ESTUDIANTE_1}&periodo=2026-2027",
        headers={"X-API-Key": EXTERNAL_API_KEY},
    )
    assert cert_ok.status_code == 200
    cert_data = cert_ok.json()["data"][0]
    assert cert_data["estudiante"]["identificacion"] == CEDULA_ESTUDIANTE_1
    assert cert_data["promedio_periodo"] == 9.1

    cert_404 = client.get(
        f"/api/v1/certificados/consulta-academica?identificacion={CEDULA_ESTUDIANTE_2}&periodo=2026-2027",
        headers={"X-API-Key": EXTERNAL_API_KEY},
    )
    assert cert_404.status_code == 404
    assert cert_404.json()["errors"][0]["codigo"] == 404

    # --- D. Pagos, Comprobantes, Caja y Contabilidad DA-01 (RF-020, RF-022..RF-024) ---
    # 1) Rollback atómico DA-01: cuenta contable inválida debe revertir TODO
    rollback_pago = client.post(
        "/api/v1/pagos",
        headers=administ_hdr,
        json={
            "pagador": "Luis Herrera",
            "identificacion_pagador": CEDULA_ESTUDIANTE_1,
            "forma_pago": "EFECTIVO",
            "id_matricula": id_matricula,
            "id_cuenta_debe": 999999,
            "detalles": [
                {
                    "concepto": "Matrícula fallida",
                    "subtotal": 150.00,
                    "id_matricula_rubro": id_mat_rubro,
                }
            ],
        },
    )
    assert rollback_pago.status_code == 400
    assert client.get("/api/v1/pagos", headers=administ_hdr).json()["data"] == []
    assert client.get("/api/v1/comprobantes", headers=administ_hdr).json()["data"] == []
    assert client.get("/api/v1/contabilidad/asientos", headers=administ_hdr).json()["data"] == []
    assert client.get("/api/v1/caja", headers=administ_hdr).json()["data"][0]["saldo"] == 0.0

    # 2) Pago confirmado de matrícula (RF-020 + DA-01 + activación automática de matrícula)
    pago_1 = client.post(
        "/api/v1/pagos",
        headers=administ_hdr,
        json={
            "pagador": "Luis Herrera",
            "identificacion_pagador": CEDULA_ESTUDIANTE_1,
            "forma_pago": "EFECTIVO",
            "id_matricula": id_matricula,
            "detalles": [
                {
                    "concepto": "Matrícula ordinaria 2026-2027",
                    "subtotal": 150.00,
                    "id_matricula_rubro": id_mat_rubro,
                }
            ],
        },
    )
    assert pago_1.status_code == 201
    p1_data = pago_1.json()["data"][0]
    assert p1_data["comprobante"]["numero_completo"] == "001-001-000000001"
    assert p1_data["comprobante"]["tipo"] == "FACTURA"
    id_comp_1 = p1_data["comprobante"]["id_comprobante"]
    id_mov_1 = p1_data["id_movimiento_caja"]
    id_asiento_1 = p1_data["id_asiento_contable"]

    # Verificar matrícula activada automáticamente y saldo de caja = 150.00
    mat_after = client.get(f"/api/v1/matriculas/{id_matricula}", headers=administ_hdr).json()["data"][0]
    assert mat_after["estado"] == "ACTIVA"
    assert client.get("/api/v1/caja", headers=administ_hdr).json()["data"][0]["saldo"] == 150.0

    # Verificar asiento en partida doble (total_debe == total_haber == 150.00)
    asiento_1 = client.get(
        f"/api/v1/contabilidad/asientos/{id_asiento_1}",
        headers=administ_hdr,
    ).json()["data"][0]
    assert asiento_1["total_debe"] == 150.0
    assert asiento_1["total_haber"] == 150.0

    # Descargar PDF del comprobante -> magic bytes %PDF
    comp_pdf = client.get(f"/api/v1/comprobantes/{id_comp_1}/pdf", headers=administ_hdr)
    assert comp_pdf.status_code == 200
    assert comp_pdf.content.startswith(b"%PDF")

    # 3) Pago de otros ingresos sin matrícula (RF-022) con correlativo 000000002
    pago_2 = client.post(
        "/api/v1/pagos",
        headers=administ_hdr,
        json={
            "pagador": "Externo S.A.",
            "identificacion_pagador": CEDULA_ESTUDIANTE_2,
            "forma_pago": "TRANSFERENCIA",
            "id_matricula": None,
            "detalles": [{"concepto": "Certificado institucional", "subtotal": 50.00}],
        },
    )
    assert pago_2.status_code == 201
    p2_data = pago_2.json()["data"][0]
    assert p2_data["comprobante"]["numero_completo"] == "001-001-000000002"
    id_comp_2 = p2_data["comprobante"]["id_comprobante"]
    assert client.get("/api/v1/caja", headers=administ_hdr).json()["data"][0]["saldo"] == 200.0

    # 4) DA-01: Borrado físico bloqueado con 409
    assert client.delete(f"/api/v1/caja/movimientos/{id_mov_1}", headers=administ_hdr).status_code == 409
    assert client.delete(f"/api/v1/contabilidad/asientos/{id_asiento_1}", headers=administ_hdr).status_code == 409

    # 5) Anulación trazable del comprobante 2 -> saldo vuelve a 150.00
    anul_resp = client.post(
        f"/api/v1/comprobantes/{id_comp_2}/anular",
        headers=administ_hdr,
        json={"motivo": "Solicitud del pagador"},
    )
    assert anul_resp.status_code == 200
    assert anul_resp.json()["data"][0]["estado"] == "ANULADO"
    assert anul_resp.json()["data"][0]["id_movimiento_reversion"] is not None
    assert client.get("/api/v1/caja", headers=administ_hdr).json()["data"][0]["saldo"] == 150.0

    # 6) Movimiento directo de caja: egreso > saldo -> 409; egreso válido + reversión trazable
    bad_egreso = client.post(
        "/api/v1/caja/movimientos",
        headers=administ_hdr,
        json={
            "concepto": "Compra excesiva",
            "respaldo": "FAC-999",
            "importe": 500.00,
            "tipo": "EGRESO",
        },
    )
    assert bad_egreso.status_code == 409

    egreso_ok = client.post(
        "/api/v1/caja/movimientos",
        headers=administ_hdr,
        json={
            "concepto": "Compra papelería",
            "respaldo": "FAC-100",
            "importe": 30.00,
            "tipo": "EGRESO",
        },
    )
    assert egreso_ok.status_code == 201
    id_mov_egreso = egreso_ok.json()["data"][0]["id_movimiento"]
    assert client.get("/api/v1/caja", headers=administ_hdr).json()["data"][0]["saldo"] == 120.0

    rev_egreso = client.post(
        f"/api/v1/caja/movimientos/{id_mov_egreso}/revertir",
        headers=administ_hdr,
        json={"motivo": "Devolución a proveedor"},
    )
    assert rev_egreso.status_code == 200
    assert rev_egreso.json()["data"][0]["id_movimiento_origen"] == id_mov_egreso
    assert client.get("/api/v1/caja", headers=administ_hdr).json()["data"][0]["saldo"] == 150.0

    # --- E. Reportes RF-025 a RF-028 (JSON, CSV, PDF) ---
    # RF-025: Libro Diario (JSON, CSV, PDF)
    ld_json = client.get("/api/v1/reportes/libro-diario?formato=json", headers=director_hdr)
    assert ld_json.status_code == 200
    ld_data: Dict[str, Any] = ld_json.json()["data"][0]
    assert ld_data["cantidad_asientos"] >= 4
    assert ld_data["total_debe"] == ld_data["total_haber"]
    assert ld_data["diferencia"] == 0.0

    ld_csv = client.get("/api/v1/reportes/libro-diario?formato=csv", headers=director_hdr)
    assert ld_csv.status_code == 200
    assert "text/csv" in ld_csv.headers["content-type"]
    assert "id_asiento,fecha,descripcion" in ld_csv.text

    ld_pdf = client.get("/api/v1/reportes/libro-diario?formato=pdf", headers=director_hdr)
    assert ld_pdf.status_code == 200
    assert ld_pdf.content.startswith(b"%PDF")

    # RF-026: Récord Académico (JSON, PDF)
    rec_json = client.get(
        f"/api/v1/reportes/record-academico?identificacion={CEDULA_ESTUDIANTE_1}&formato=json",
        headers=director_hdr,
    )
    assert rec_json.status_code == 200
    assert rec_json.json()["data"][0]["promedio_general"] == 9.1

    rec_pdf = client.get(
        f"/api/v1/reportes/record-academico?identificacion={CEDULA_ESTUDIANTE_1}&formato=pdf",
        headers=director_hdr,
    )
    assert rec_pdf.status_code == 200
    assert rec_pdf.content.startswith(b"%PDF")

    # RF-027: Horario de Clases (JSON, PDF)
    hor_json = client.get(
        f"/api/v1/reportes/horario-clases?id_periodo={id_periodo}&formato=json",
        headers=director_hdr,
    )
    assert hor_json.status_code == 200
    assert hor_json.json()["data"][0]["total_bloques"] == 1

    hor_pdf = client.get(
        f"/api/v1/reportes/horario-clases?id_periodo={id_periodo}&formato=pdf",
        headers=director_hdr,
    )
    assert hor_pdf.status_code == 200
    assert hor_pdf.content.startswith(b"%PDF")

    # RF-028: Resumen Comprobantes de Venta (JSON, PDF; ANULADO excluido de recaudado)
    cv_json = client.get(
        "/api/v1/reportes/comprobantes-venta?formato=json",
        headers=director_hdr,
    )
    assert cv_json.status_code == 200
    cv_data = cv_json.json()["data"][0]
    assert cv_data["cantidad_emitidos"] == 1
    assert cv_data["cantidad_anulados"] == 1
    assert cv_data["total_recaudado"] == 150.0
    assert cv_data["total_anulado"] == 50.0

    cv_pdf = client.get(
        "/api/v1/reportes/comprobantes-venta?formato=pdf",
        headers=director_hdr,
    )
    assert cv_pdf.status_code == 200
    assert cv_pdf.content.startswith(b"%PDF")
