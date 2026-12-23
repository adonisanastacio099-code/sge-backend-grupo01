"""Validadores de dominio reutilizables (DA-02) para el SGE."""

import re

_EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")
_HIERARCHICAL_ACCOUNT_REGEX = re.compile(r"^[0-9]+(?:\.[0-9]+)*$")


def validar_cedula_ecuatoriana(identificacion: str) -> bool:
    """Valida una cédula ecuatoriana de 10 dígitos usando el algoritmo módulo 10.

    Reglas:
    - Exactamente 10 dígitos numéricos ASCII.
    - Código de provincia entre 01 y 24, o 30 (ecuatorianos en el exterior).
    - Tercer dígito menor a 6 (persona natural).
    - Dígito verificador (décimo dígito) calculado por módulo 10.

    Ejemplos (doctest):
    >>> validar_cedula_ecuatoriana("1710034065")
    True
    >>> validar_cedula_ecuatoriana("1710034040")
    True
    >>> validar_cedula_ecuatoriana("3010034068")
    True
    >>> validar_cedula_ecuatoriana("1710034064")
    False
    >>> validar_cedula_ecuatoriana("0010034065")
    False
    >>> validar_cedula_ecuatoriana("1760034065")
    False
    >>> validar_cedula_ecuatoriana("171003406")
    False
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


def validar_correo(correo: str) -> bool:
    """Valida el formato básico de un correo electrónico (usuario@dominio.tld).

    Ejemplos (doctest):
    >>> validar_correo("admin@ups.edu.ec")
    True
    >>> validar_correo("usuario.prueba+1@colegio.ec")
    True
    >>> validar_correo("correo_sin_arroba.com")
    False
    >>> validar_correo("usuario@dominio..com")
    False
    >>> validar_correo("usuario@dominio")
    False
    """
    if not isinstance(correo, str):
        return False
    correo_limpio = correo.strip()
    if not correo_limpio or ".." in correo_limpio:
        return False
    if not _EMAIL_REGEX.match(correo_limpio):
        return False
    dominio_tld = correo_limpio.rsplit(".", 1)[-1]
    return len(dominio_tld) >= 2 and dominio_tld.isalpha()


def validar_codigo_cuenta_jerarquico(codigo: str) -> bool:
    """Valida un código contable jerárquico de dígitos separados por puntos (ej. 1, 1.1, 1.1.01).

    Ejemplos (doctest):
    >>> validar_codigo_cuenta_jerarquico("1")
    True
    >>> validar_codigo_cuenta_jerarquico("1.1.01")
    True
    >>> validar_codigo_cuenta_jerarquico("1..01")
    False
    >>> validar_codigo_cuenta_jerarquico("1.1.")
    False
    >>> validar_codigo_cuenta_jerarquico("A.1")
    False
    """
    if not isinstance(codigo, str):
        return False
    return bool(_HIERARCHICAL_ACCOUNT_REGEX.match(codigo))