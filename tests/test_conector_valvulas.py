# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Pruebas del conector de válvulas: el cálculo geométrico (Python puro)."""

import unittest
from math import sqrt

from riegolibre.nucleo.conector_valvulas import conectar_valvulas, punto_mas_cercano

PRINCIPAL = [(0, 0), (100, 0)]
LATERAL_QUEBRADA = [(0, 50), (0, 100), (100, 100)]


class PruebasConectorNucleo(unittest.TestCase):
    def test_punto_mas_cercano_cae_en_el_lado_o_en_el_vertice(self):
        distancia, punto = punto_mas_cercano(PRINCIPAL, (30, 8))
        self.assertAlmostEqual(distancia, 8.0)
        self.assertEqual(punto, (30.0, 0.0))
        distancia, punto = punto_mas_cercano(PRINCIPAL, (-3, 4))  # más allá del extremo: el extremo
        self.assertAlmostEqual(distancia, 5.0)
        self.assertEqual(punto, (0.0, 0.0))
        distancia, _ = punto_mas_cercano([(0, 0), (4, 3)], (4, 0))  # lado inclinado: 12/5
        self.assertAlmostEqual(distancia, 2.4)

    def test_polilinea_degenerada(self):
        with self.assertRaises(ValueError):
            punto_mas_cercano([(0, 0)], (1, 1))

    def test_une_con_el_punto_mas_cercano_de_la_tubería_mas_cercana(self):
        lineas = [("a", PRINCIPAL), ("b", LATERAL_QUEBRADA)]
        resultado = conectar_valvulas(lineas, [("V1", (40, 12)), ("V2", (60, 80))], 100)
        self.assertEqual([c.valvula for c in resultado.conectores], ["V1", "V2"])
        primero, segundo = resultado.conectores
        self.assertEqual((primero.linea, primero.hasta), ("a", (40.0, 0.0)))
        self.assertAlmostEqual(primero.largo_m, 12.0)
        self.assertEqual((segundo.linea, segundo.hasta), ("b", (60.0, 100.0)))
        self.assertAlmostEqual(segundo.largo_m, 20.0)
        self.assertEqual(primero.desde, (40, 12))

    def test_respeta_la_longitud_maxima(self):
        resultado = conectar_valvulas([("a", PRINCIPAL)], [("cerca", (50, 10)), ("lejos", (50, 10.5))], 10)
        self.assertEqual([c.valvula for c in resultado.conectores], ["cerca"])  # justo en el límite se conecta
        self.assertEqual(resultado.fuera_de_alcance, [("lejos", 10.5)])

    def test_la_valvula_sobre_la_matriz_ya_esta_conectada(self):
        resultado = conectar_valvulas([("a", PRINCIPAL)], [("V", (50, 0.3)), ("W", (100, 0))], 100, 0.5)
        self.assertEqual(resultado.ya_conectadas, ["V", "W"])
        self.assertEqual(resultado.conectores, [])

    def test_sin_tuberias_nada_se_conecta(self):
        resultado = conectar_valvulas([], [("V", (1, 1))], 100)
        self.assertEqual(resultado.conectores, [])
        self.assertEqual(resultado.fuera_de_alcance[0][0], "V")
        self.assertEqual(resultado.fuera_de_alcance[0][1], float("inf"))

    def test_largo_diagonal(self):
        resultado = conectar_valvulas([("a", [(0, 0), (10, 10)])], [("V", (10, 0))], 100)
        self.assertAlmostEqual(resultado.conectores[0].largo_m, 10 / sqrt(2))
        self.assertAlmostEqual(resultado.conectores[0].hasta[0], 5.0)


if __name__ == "__main__":
    unittest.main()
