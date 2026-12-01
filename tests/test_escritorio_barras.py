# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Barra de iconos (como la de IRRICAD) y barra de propiedades de la capa del programa de escritorio."""

import os
import sys
import tempfile
import unittest
from unittest import mock

from riegolibre_escritorio.capas import CAPAS
from tests.test_escritorio import datos_prueba, escribir

try:
    import PySide6  # noqa: F401
    HAY_PYSIDE = "qgis" not in sys.modules
except ImportError:
    HAY_PYSIDE = False


@unittest.skipUnless(HAY_PYSIDE, "hace falta PySide6 (y no el Python de QGIS)")
class PruebasBarras(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from PySide6.QtCore import QSettings
        from riegolibre_escritorio import estilo, ventana
        self.carpeta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.carpeta.cleanup)
        ajustes = os.path.join(self.carpeta.name, "ajustes.ini")
        for parche in (mock.patch.object(estilo, "ajustes", lambda: QSettings(ajustes, QSettings.Format.IniFormat)),
                       mock.patch.object(ventana, "QMessageBox")):
            parche.start()
            self.addCleanup(parche.stop)
        self.v = ventana.VentanaPrincipal()
        from riegolibre.nucleo.base_datos import soltar_base_proyecto
        self.addCleanup(soltar_base_proyecto)  # la ventana activa la base de su proyecto
        self.addCleanup(self.v.deleteLater)

    def test_todos_los_iconos_se_dibujan(self):
        from riegolibre_escritorio import iconos
        for tema in ("claro", "oscuro"):
            for nombre in iconos.DIBUJOS:
                imagen = iconos.pixmap(nombre, 24, tema).toImage()
                pintados = sum(1 for x in range(24) for y in range(24) if imagen.pixelColor(x, y).alpha() > 0)
                self.assertGreater(pintados, 20, f"{nombre} ({tema}) está casi vacío")

    def test_barra_de_iconos(self):
        v = self.v
        acciones = [a for a in v.barra_iconos.actions() if not a.isSeparator()]
        self.assertEqual(len(acciones), 24)
        for accion in acciones:
            self.assertFalse(accion.icon().isNull(), accion.text())
            self.assertTrue(accion.toolTip(), accion.text())
        for clave in ("nuevo", "abrir", "guardar", "deshacer", "red", "materiales", "memoria", "configuracion",
                      "ver_todo"):
            self.assertIn(v.acciones[clave], acciones)
        for nombre in ("seleccion", "lote", "fuente", "matriz", "info"):
            self.assertIn(v.acciones_herramientas[nombre], acciones)
        # Las figuras del dibujo libre en la segunda fila, con la misma acción que el botón desplegable
        figuras = [a for a in v.barra_propiedades.actions() if a in v.boton_dibujo.menu().actions()]
        self.assertEqual(len(figuras), 6)
        figuras[3].trigger()  # rectángulo
        self.assertTrue(figuras[3].isChecked())
        self.assertIs(v.boton_dibujo.defaultAction(), figuras[3])

    def test_propiedades_siguen_a_la_barra_de_capas(self):
        v = self.v
        v.importar_mcp(escribir(self.carpeta.name, "Prueba_datos.json", datos_prueba()))
        b = v.barra_propiedades
        fila = list(CAPAS).index("LATERALES")
        # Elegir la capa en la barra de propiedades la elige en la barra de capas
        b.combo_capa.setCurrentIndex(fila)
        b.combo_capa.activated.emit(fila)
        self.assertEqual(v.barra_capas.capa_actual(), "LATERALES")
        self.assertEqual(b.caja_ancho.value(), CAPAS["LATERALES"][2])
        # Grosor y tipo de línea desde la barra: cambian el proyecto y el mapa
        b.caja_ancho.setValue(3.0)
        self.assertEqual(v.proyecto.estilos_capas["LATERALES"]["ancho"], 3.0)
        self.assertEqual(v.lienzo.capas["LATERALES"].elementos[0].pen().widthF(), 3.0)
        self.assertEqual(v.barra_capas.caja_ancho.value(), 3.0)
        indice = b.combo_linea.findData("discontinua")
        b.combo_linea.setCurrentIndex(indice)
        b.combo_linea.activated.emit(indice)
        self.assertEqual(v.proyecto.estilos_capas["LATERALES"]["linea"], "discontinua")
        self.assertTrue(v.isWindowModified())
        # Y al revés: elegir otra capa en la barra de capas pone al día la barra de propiedades
        v.barra_capas.tabla.setCurrentCell(list(CAPAS).index("PORTALATERALES"), 1)
        self.assertEqual(b.combo_capa.currentText(), "PORTALATERALES")
        self.assertEqual(b.caja_ancho.value(), CAPAS["PORTALATERALES"][2])
        v.barra_capas.caja_ancho.setValue(5.0)
        self.assertEqual(b.caja_ancho.value(), 5.0)
        # La imagen de fondo no tiene color ni línea
        v.barra_capas.tabla.setCurrentCell(list(CAPAS).index("IMAGEN_SATELITAL"), 1)
        self.assertFalse(b.accion_color.isVisible())
        self.assertTrue(b.accion_imagen.isVisible())

    def test_cambiar_de_tema_redibuja_los_iconos(self):
        v = self.v
        antes = v.acciones["nuevo"].icon().pixmap(24).toImage()
        try:
            v.cambiar_tema("oscuro")
            despues = v.acciones["nuevo"].icon().pixmap(24).toImage()
            self.assertNotEqual(antes, despues)
        finally:
            v.cambiar_tema("claro")


if __name__ == "__main__":
    unittest.main()
