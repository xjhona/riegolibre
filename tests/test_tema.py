# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Tema visual del programa: paletas monocromáticas de alto contraste que no pisan los colores de estado ni turnos."""

import re
import unittest

try:
    from riegolibre_escritorio import estilo
except ImportError:  # sin PySide6
    estilo = None


def _luminancia(hexa):
    canales = [int(hexa[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in canales]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contraste(a, b):
    la, lb = sorted((_luminancia(a), _luminancia(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@unittest.skipIf(estilo is None, "requiere PySide6")
class TestPaletas(unittest.TestCase):
    def test_paletas_monocromaticas(self):
        for nombre, paleta in estilo.PALETAS.items():
            for clave, color in paleta.items():
                r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
                self.assertEqual(r, g, f"{nombre}/{clave} no es gris")
                self.assertEqual(g, b, f"{nombre}/{clave} no es gris")

    def test_alto_contraste(self):
        for nombre, p in estilo.PALETAS.items():
            self.assertGreaterEqual(_contraste(p["texto"], p["fondo"]), 15, nombre)
            self.assertGreaterEqual(_contraste(p["texto"], p["superficie"]), 12, nombre)
            self.assertGreaterEqual(_contraste(p["suave"], p["fondo"]), 7, nombre)  # AAA
            self.assertGreaterEqual(_contraste(p["sobre_acento"], p["acento"]), 15, nombre)

    def test_la_hoja_no_toca_colores_de_estado_ni_turnos(self):
        for nombre in estilo.PALETAS:
            hoja = estilo.hoja_de_estilo(nombre, familia="Prueba")
            usados = set(re.findall(r"#[0-9a-fA-F]{6}", hoja))
            self.assertLessEqual(usados, set(estilo.PALETAS[nombre].values()), nombre)
            self.assertNotIn(estilo.VERDE, hoja.lower())  # verde de «cumple»
            self.assertNotIn(estilo.ROJO, hoja.lower())  # rojo de «no cumple»

    def test_los_temas_del_programa_tienen_paleta(self):
        self.assertEqual(set(estilo.TEMAS), set(estilo.PALETAS))

    def test_tema_desconocido(self):
        with self.assertRaises(ValueError):
            estilo.hoja_de_estilo("neon", familia="Prueba")


if __name__ == "__main__":
    unittest.main()
