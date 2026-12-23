"""Pruebas unitarias con doctest y unittest (subTest) para app/config/validators.py."""

import doctest
import unittest

from app.config import validators
from app.config.validators import (
    validar_cedula_ecuatoriana,
    validar_codigo_cuenta_jerarquico,
    validar_correo,
)


def test_doctest_validators_todos_los_ejemplos_aprobados() -> None:
    """Ejecuta todos los doctests embebidos en app.config.validators y exige 0 fallos."""
    resultado = doctest.testmod(validators, verbose=False)
    assert resultado.attempted >= 15, (
        f"Se esperaban al menos 15 doctests ejecutados, solo se ejecutaron {resultado.attempted}"
    )
    assert resultado.failed == 0, f"Fallaron {resultado.failed} doctests en app.config.validators"


class TestValidadoresDominio(unittest.TestCase):
    """Suite unittest con subTest cubriendo casos válidos, inválidos y límites (DA-02)."""

    def test_validar_cedula_ecuatoriana_casos_validos_retorna_true(self) -> None:
        cedulas_validas = [
            ("Pichincha residuo distinto de 0", "1710034065"),
            ("Guayas válida", "0912345675"),
            ("Residuo exacto 0 (dígito verificador 0)", "1710034040"),
            ("Provincia 01 Azuay límite inferior", "0102030400"),
            ("Provincia 24 Santa Elena límite superior", "2400000028"),
            ("Provincia 30 ecuatorianos en el exterior", "3010034068"),
        ]
        # Verificar matemáticamente y contra el validador cada caso
        for descripcion, cedula in cedulas_validas:
            with self.subTest(caso=descripcion, cedula=cedula):
                self.assertTrue(validar_cedula_ecuatoriana(cedula))

    def test_validar_cedula_ecuatoriana_casos_invalidos_retorna_false(self) -> None:
        cedulas_invalidas = [
            ("Longitud menor a 10", "171003406"),
            ("Longitud mayor a 10", "17100340650"),
            ("Cadena vacía", ""),
            ("Contiene letras", "171003406A"),
            ("Contiene espacios", "1710 34065"),
            ("Dígitos Unicode no ASCII", "171003406²"),
            ("Provincia 00 inválida", "0010034065"),
            ("Provincia 25 inválida", "2510034065"),
            ("Provincia 29 inválida", "2910034065"),
            ("Provincia 31 inválida", "3110034065"),
            ("Tercer dígito igual a 6 (límite)", "1760034065"),
            ("Tercer dígito igual a 9 (RUC jurídico)", "1790034065"),
            ("Dígito verificador incorrecto (esperado 5, recibido 4)", "1710034064"),
            ("Dígito verificador incorrecto cuando esperado es 0", "1710034041"),
            ("Tipo no string (None)", None),
            ("Tipo no string (int)", 1710034065),
        ]
        for descripcion, cedula in cedulas_invalidas:
            with self.subTest(caso=descripcion, cedula=cedula):
                self.assertFalse(validar_cedula_ecuatoriana(cedula))

    def test_validar_correo_casos_validos_e_invalidos(self) -> None:
        casos = [
            ("Correo institucional UPS", "adonis.anastasio@ups.edu.ec", True),
            ("Correo con signo + y guion", "adm_sge+2027@mi-colegio.ec", True),
            ("Correo con espacios extremos válidos tras strip", "  docente@ups.edu.ec  ", True),
            ("Sin símbolo arroba", "admin.ups.edu.ec", False),
            ("Sin dominio TLD", "admin@localhost", False),
            ("TLD de un solo carácter", "admin@colegio.c", False),
            ("TLD numérico inválido", "admin@colegio.12", False),
            ("Puntos consecutivos prohibidos", "admin..sge@ups.edu.ec", False),
            ("Dominio con puntos consecutivos", "admin@ups..ec", False),
            ("Espacio interno", "ad min@ups.edu.ec", False),
            ("Cadena vacía", "", False),
            ("Tipo None", None, False),
        ]
        for descripcion, correo, esperado in casos:
            with self.subTest(caso=descripcion, correo=correo):
                self.assertEqual(validar_correo(correo), esperado)

    def test_validar_codigo_cuenta_jerarquico_casos_validos_e_invalidos(self) -> None:
        casos = [
            ("Nivel 1 raíz", "1", True),
            ("Nivel 2 subgrupo", "1.1", True),
            ("Nivel 3 cuenta detalle", "1.1.01", True),
            ("Nivel 4 subcuenta", "4.1.01.002", True),
            ("Punto inicial inválido", ".1.1", False),
            ("Punto final inválido", "1.1.", False),
            ("Doble punto inválido", "1..01", False),
            ("Contiene letras", "1.A.01", False),
            ("Contiene guion", "1-1-01", False),
            ("Contiene espacios", "1.1 01", False),
            ("Cadena vacía", "", False),
            ("Tipo entero no string", 101, False),
        ]
        for descripcion, codigo, esperado in casos:
            with self.subTest(caso=descripcion, codigo=codigo):
                self.assertEqual(validar_codigo_cuenta_jerarquico(codigo), esperado)
