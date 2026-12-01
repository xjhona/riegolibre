# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Pruebas de los avisos de autoría y licencia."""

import pathlib
import unittest

from riegolibre.nucleo.autoria import ATRIBUCION, COPYRIGHT

RAIZ = pathlib.Path(__file__).resolve().parent.parent
ENCABEZADO = [f"# {COPYRIGHT}",
              "# SPDX-License-Identifier: GPL-3.0-only",
              "# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales)."]


class TestAutoria(unittest.TestCase):
    def test_todo_archivo_de_codigo_lleva_el_encabezado(self):
        carpetas = (RAIZ / "riegolibre", RAIZ / "riegolibre_escritorio", RAIZ / "mcp_riegolibre", RAIZ / "tests")
        archivos = [a for carpeta in carpetas for a in carpeta.rglob("*.py")
                    if "__pycache__" not in a.parts]
        self.assertGreater(len(archivos), 90)
        sin_encabezado = [str(a.relative_to(RAIZ)) for a in archivos
                          if a.read_text(encoding="utf-8").splitlines()[:3] != ENCABEZADO]
        self.assertEqual(sin_encabezado, [])

    def test_aviso_de_autoria(self):
        aviso = (RAIZ / "NOTICE").read_text(encoding="utf-8")
        self.assertIn(COPYRIGHT, aviso)
        self.assertIn(f"«{ATRIBUCION}»", " ".join(aviso.split()))


if __name__ == "__main__":
    unittest.main()
