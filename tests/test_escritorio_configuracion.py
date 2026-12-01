# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Ventana «Configuración» del programa de escritorio: base de datos del proyecto y grosores.

La base de materiales y los ajustes del programa van a una carpeta temporal: la prueba no toca los del usuario.
"""

import os
import sys
import tempfile
import unittest
from unittest import mock

from riegolibre.nucleo.base_datos import (VARIABLE_RUTA, base_activa, base_del_equipo, bases_biblioteca,
                                          recargar_base)
from riegolibre_escritorio.capas import (CAPAS, LINEAS_RIEGO, aplicar_grosores, completar_estilos,
                                         grosores_por_omision, limpiar_grosores)
from tests.test_escritorio import datos_prueba, escribir

try:
    import PySide6  # noqa: F401
    HAY_PYSIDE = "qgis" not in sys.modules
except ImportError:
    HAY_PYSIDE = False

MDB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "datos", "irricad_jet4.mdb")


class PruebasGrosores(unittest.TestCase):
    def test_por_omision_son_los_de_las_capas(self):
        self.assertEqual(grosores_por_omision(), {n: CAPAS[n][2] for n in LINEAS_RIEGO})
        self.assertEqual(set(LINEAS_RIEGO), {"LATERALES", "PORTALATERALES", "MATRIZ_DIBUJADA", "RED_PRINCIPAL"})

    def test_limpiar_ignora_lo_invalido(self):
        self.assertEqual(limpiar_grosores({"LATERALES": "2.5", "LOTES": 3, "RED_PRINCIPAL": 99,
                                           "PORTALATERALES": "x", "MATRIZ_DIBUJADA": 0.1}),
                         {"LATERALES": 2.5, "MATRIZ_DIBUJADA": 0.1})
        self.assertEqual(limpiar_grosores(None), {})
        self.assertEqual(limpiar_grosores([1, 2]), {})

    def test_aplicar(self):
        estilos = completar_estilos(None)
        self.assertFalse(aplicar_grosores(estilos, grosores_por_omision()))
        self.assertTrue(aplicar_grosores(estilos, {"LATERALES": 3.0}))
        self.assertEqual(estilos["LATERALES"]["ancho"], 3.0)
        self.assertEqual(estilos["LOTES"]["ancho"], CAPAS["LOTES"][2])


@unittest.skipUnless(HAY_PYSIDE, "hace falta PySide6 (y no el Python de QGIS)")
class PruebasDialogo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from PySide6.QtCore import QSettings
        from riegolibre_escritorio import dialogo_biblioteca, dialogo_configuracion, estilo, ventana
        self.carpeta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.carpeta.cleanup)
        self.ruta_base = os.path.join(self.carpeta.name, "RiegoLibre", "base_datos.json")
        ajustes = os.path.join(self.carpeta.name, "ajustes.ini")
        parches = [mock.patch.dict(os.environ, {VARIABLE_RUTA: self.ruta_base}),
                   mock.patch.object(estilo, "ajustes", lambda: QSettings(ajustes, QSettings.Format.IniFormat)),
                   mock.patch.object(dialogo_configuracion, "QMessageBox"),
                   mock.patch.object(dialogo_biblioteca, "QMessageBox"),
                   mock.patch.object(ventana, "QMessageBox")]
        for parche in parches:
            parche.start()
            self.addCleanup(parche.stop)
        self.addCleanup(recargar_base)
        recargar_base()
        self.mensajes = dialogo_configuracion.QMessageBox
        self.ventana_mensajes = ventana.QMessageBox
        self.mensajes.question.return_value = self.mensajes.StandardButton.Yes
        self.mensajes_biblioteca = dialogo_biblioteca.QMessageBox
        self.mensajes_biblioteca.question.return_value = self.mensajes_biblioteca.StandardButton.Yes
        self.modulo = dialogo_configuracion
        self.biblioteca = dialogo_biblioteca
        self.ventana = ventana.VentanaPrincipal()
        from riegolibre.nucleo.base_datos import soltar_base_proyecto
        self.addCleanup(soltar_base_proyecto)  # la ventana activa la base de su proyecto
        self.addCleanup(self.ventana.deleteLater)

    def dialogo(self):
        d = self.modulo.DialogoConfiguracion(self.ventana.proyecto, self.ventana)
        self.addCleanup(d.deleteLater)
        return d

    def test_menu_configuracion(self):
        titulos = [a.text().replace("&", "") for a in self.ventana.menuBar().actions()]
        self.assertIn("Configuración", titulos)
        self.assertLess(titulos.index("Red y bomba"), titulos.index("Configuración"))
        self.assertLess(titulos.index("Configuración"), titulos.index("Ayuda"))

    def test_importar_y_volver_al_generico(self):
        d = self.dialogo()
        self.assertEqual(d.edit_base.text(), "Catálogo genérico de RiegoLibre")
        self.assertFalse(d.boton_generico.isEnabled())
        self.assertFalse(d.boton_actualizar.isEnabled())
        recibida = []
        d.base_cambiada.connect(lambda: recibida.append(True))

        resultado = d.importar(MDB)
        # Queda en la biblioteca con el nombre del archivo, como predeterminada (no había) y en el proyecto
        self.assertEqual([n for n, _ in bases_biblioteca()], ["irricad_jet4"])
        self.assertEqual(base_del_equipo().nombre, "irricad_jet4")
        proyecto = self.ventana.proyecto
        self.assertEqual(proyecto.base.nombre, "irricad_jet4")
        self.assertIs(base_activa(), proyecto.base)
        self.assertEqual(proyecto.base.resumen(), resultado.base.resumen())
        self.assertEqual(d.edit_base.text(), "irricad_jet4")
        self.assertIn("Importada de irricad_jet4.mdb", d.etiqueta_resumen.text())
        self.assertIn("Tuberías: 4", d.etiqueta_resumen.text())
        self.assertNotIn("IRRICAD", d.etiqueta_resumen.text())
        self.assertTrue(d.boton_generico.isEnabled())
        self.assertTrue(d.boton_actualizar.isEnabled())
        self.assertTrue(d.base_fue_cambiada)
        self.assertEqual(recibida, [True])
        self.assertIn("Laterales con gotero: 2", self.biblioteca.informe_importacion(resultado))

        d.volver_al_generico()
        self.assertIsNone(proyecto.base)
        self.assertIsNone(base_activa())  # el proyecto usa el genérico…
        self.assertIsNotNone(base_del_equipo())  # …y la predeterminada del equipo sigue ahí
        self.assertEqual(d.edit_base.text(), "Catálogo genérico de RiegoLibre")

    def test_actualizar_desde_la_biblioteca(self):
        from riegolibre.nucleo.base_datos import cargar_de_biblioteca, guardar_en_biblioteca
        d = self.dialogo()
        d.importar(MDB)
        proyecto = self.ventana.proyecto
        # Se edita la base de la biblioteca: el proyecto no cambia hasta que se pide
        base = cargar_de_biblioteca("irricad_jet4")
        del base.tuberias[0]
        guardar_en_biblioteca(base)
        self.assertEqual(len(proyecto.base.tuberias), 4)
        d.actualizar_desde_biblioteca()
        self.assertEqual(len(proyecto.base.tuberias), 3)
        self.assertEqual(len(base_activa().tuberias), 3)

    def test_mdb_malo_se_avisa(self):
        d = self.dialogo()
        malo = escribir(self.carpeta.name, "malo.mdb", "no es una base")
        with mock.patch.object(self.biblioteca.QFileDialog, "getOpenFileName", return_value=(malo, "")):
            d.importar()
        self.mensajes_biblioteca.warning.assert_called_once()
        self.assertIsNone(base_activa())
        self.assertEqual(bases_biblioteca(), [])
        self.assertFalse(d.base_fue_cambiada)

    def test_grosores_al_aceptar_y_predeterminados(self):
        v = self.ventana
        v.importar_mcp(escribir(self.carpeta.name, "Prueba_datos.json", datos_prueba()))
        d = self.dialogo()
        self.assertEqual(d.grosores(), grosores_por_omision())
        d.cajas_grosor["LATERALES"].setValue(3.0)
        d.guardar_predeterminados()
        d.cajas_grosor["LATERALES"].setValue(5.0)
        d.restaurar_predeterminados()
        self.assertEqual(d.cajas_grosor["LATERALES"].value(), 3.0)
        d.cajas_grosor["PORTALATERALES"].setValue(4.0)
        d.accept()
        self.assertTrue(d.grosores_cambiados)
        self.assertEqual(v.proyecto.estilos_capas["LATERALES"]["ancho"], 3.0)
        self.assertEqual(v.proyecto.estilos_capas["PORTALATERALES"]["ancho"], 4.0)
        v._estilo_capa(None)
        self.assertEqual(v.lienzo.capas["LATERALES"].elementos[0].pen().widthF(), 3.0)

        # Proyecto nuevo: los grosores guardados como predeterminados (no los 4.0 de este proyecto)
        v.setWindowModified(False)
        v.nuevo({"nombre": "Vacío", "epsg": 32717, "terreno": None, "referencia": None})
        self.assertEqual(v.proyecto.estilos_capas["LATERALES"]["ancho"], 3.0)
        self.assertEqual(v.proyecto.estilos_capas["PORTALATERALES"]["ancho"], CAPAS["PORTALATERALES"][2])

    def test_carpeta_de_trabajo(self):
        v = self.ventana
        trabajo = os.path.join(self.carpeta.name, "Proyectos")
        ultima = os.path.join(self.carpeta.name, "Descargas")
        os.makedirs(trabajo)
        os.makedirs(ultima)
        v._recordar_carpeta(os.path.join(ultima, "lotes.dxf"))
        self.assertEqual(v._carpeta(), ultima)  # sin carpeta predeterminada: la última usada

        d = self.dialogo()
        self.assertEqual(d.pestanas.tabText(0), "General")
        self.assertEqual(d.edit_carpeta.text(), "")
        with mock.patch.object(self.modulo.QFileDialog, "getExistingDirectory", return_value=trabajo):
            d.elegir_carpeta()
        self.assertEqual(d.edit_carpeta.text(), os.path.normpath(trabajo))
        d.reject()
        self.assertEqual(v._carpeta(), ultima)  # cancelar no la guarda

        d = self.dialogo()
        d.edit_carpeta.setText(trabajo)
        d.accept()
        self.assertEqual(v._carpeta(), trabajo)
        v._recordar_carpeta(os.path.join(ultima, "otro.dxf"))
        self.assertEqual(v._carpeta(), trabajo)  # la predeterminada gana a la última usada
        self.assertEqual(self.dialogo().edit_carpeta.text(), trabajo)  # queda para la próxima vez

        v.proyecto.ruta = os.path.join(ultima, "finca.riegolibre")
        self.assertEqual(v._carpeta(), ultima)  # proyecto guardado: su carpeta
        v.proyecto.ruta = None

        os.rmdir(trabajo)  # carpeta borrada: vuelve a la última usada
        self.assertEqual(v._carpeta(), ultima)
        os.rmdir(ultima)
        self.assertEqual(v._carpeta(), os.path.expanduser("~"))

        d = self.dialogo()
        d.boton_quitar_carpeta.click()
        d.accept()
        self.assertEqual(self.modulo.carpeta_de_trabajo(), "")

    def test_cancelar_no_cambia_los_grosores(self):
        d = self.dialogo()
        d.cajas_grosor["LATERALES"].setValue(6.0)
        d.reject()
        self.assertFalse(d.grosores_cambiados)
        self.assertEqual(self.ventana.proyecto.estilos_capas["LATERALES"]["ancho"], CAPAS["LATERALES"][2])

    def test_otra_base_vuelve_a_calcular_todo(self):
        v = self.ventana
        v.importar_mcp(escribir(self.carpeta.name, "Prueba_datos.json", datos_prueba()))
        v.abrir_red()
        v.dialogo_red.calcular()
        self.assertIsNotNone(v.proyecto.red)
        v.setWindowModified(False)
        self.biblioteca.importar_mdb(MDB)
        v.proyecto.cambiar_base(self.biblioteca.cargar_de_biblioteca("irricad_jet4"))
        llamadas = []
        original = v.proyecto.disenar
        with mock.patch.object(v.proyecto, "disenar",
                               side_effect=lambda forzar=False: (llamadas.append(forzar), original(forzar))):
            v.base_cambiada()
        self.assertEqual(llamadas, [True])
        self.assertIsNone(v.dialogo_red)
        self.assertTrue(v.isWindowModified())  # la base va dentro del proyecto
        # La base de prueba no tiene la manguera del diseño: se avisa para elegir otros materiales
        self.assertEqual(v.tabla_subunidades.rowCount(), 0)
        self.ventana_mensajes.warning.assert_called_once()
        self.assertIn("Bloque de goteo del proyecto", self.ventana_mensajes.warning.call_args[0][2])

        # De vuelta al catálogo genérico, el diseño vuelve a calcularse sin errores
        v.proyecto.cambiar_base(None)
        self.ventana_mensajes.reset_mock()
        v.base_cambiada()
        self.ventana_mensajes.warning.assert_not_called()
        self.assertEqual(v.tabla_subunidades.rowCount(), 3)

    def test_la_red_se_recalcula_con_la_base_nueva(self):
        v = self.ventana
        v.importar_mcp(escribir(self.carpeta.name, "Prueba_datos.json", datos_prueba()))
        v.abrir_red()
        v.dialogo_red.calcular()
        red = v.proyecto.red
        v.base_cambiada()  # misma base (genérica): todo se recalcula, también la red
        self.assertEqual(v.tabla_subunidades.rowCount(), 3)
        self.assertIsNotNone(v.proyecto.red)
        self.assertIsNot(v.proyecto.red, red)


@unittest.skipUnless(HAY_PYSIDE, "PySide6 no instalado (o se corre dentro de QGIS)")
class PruebasPuntoDecimal(unittest.TestCase):
    """Los campos numéricos usan punto decimal (antes, con es_ES, solo aceptaban coma)."""

    def test_campo_acepta_punto(self):
        from PySide6.QtCore import QLocale
        from PySide6.QtGui import QValidator
        from PySide6.QtWidgets import QApplication, QDoubleSpinBox
        from riegolibre_escritorio.estilo import traducir_qt
        app = QApplication.instance() or QApplication([])
        anterior = QLocale()
        try:
            traducir_qt(app)
            campo = QDoubleSpinBox()
            campo.setDecimals(2)
            campo.setRange(0, 10000)
            self.assertEqual(campo.validate("1.5", 3)[0], QValidator.State.Acceptable)
            campo.setValue(1234.5)
            self.assertEqual(campo.text(), "1234.50")
        finally:
            QLocale.setDefault(anterior)


if __name__ == "__main__":
    unittest.main()
