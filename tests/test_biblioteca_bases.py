# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Biblioteca de bases de datos y base de datos de cada proyecto del programa de escritorio.

La base predeterminada, la biblioteca y los ajustes van a una carpeta temporal: no se tocan los del usuario.
"""

import json
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

from riegolibre.nucleo import base_datos as bd
from riegolibre.nucleo.importar_irricad import importar_irricad
from riegolibre_escritorio import archivo
from riegolibre_escritorio.modelo import ProyectoRiego, _iniciar_trabajador
from tests.test_escritorio import datos_prueba, escribir

try:
    import PySide6  # noqa: F401
    HAY_PYSIDE = "qgis" not in sys.modules
except ImportError:
    HAY_PYSIDE = False

MDB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "datos", "irricad_jet4.mdb")


class _ConCarpeta(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.carpeta.cleanup)
        self.ruta_base = os.path.join(self.carpeta.name, "RiegoLibre", "base_datos.json")
        parche = mock.patch.dict(os.environ, {bd.VARIABLE_RUTA: self.ruta_base})
        parche.start()
        self.addCleanup(parche.stop)
        self.addCleanup(bd.recargar_base)
        self.addCleanup(bd.soltar_base_proyecto)
        bd.recargar_base()
        bd.soltar_base_proyecto()

    @staticmethod
    def base_prueba(nombre=""):
        base = importar_irricad(MDB).base
        base.nombre = nombre
        return base


class PruebasBiblioteca(_ConCarpeta):
    def test_guardar_listar_cargar_y_eliminar(self):
        self.assertEqual(bd.bases_biblioteca(), [])
        self.assertEqual(bd.carpeta_biblioteca(), os.path.join(os.path.dirname(self.ruta_base), "bases"))
        base = self.base_prueba()
        ruta = bd.guardar_en_biblioteca(base, "Rivulis: 2026/J1")
        self.assertEqual(base.nombre, "Rivulis 2026 J1")  # sin los caracteres que no puede llevar un archivo
        self.assertEqual(ruta, os.path.join(bd.carpeta_biblioteca(), "Rivulis 2026 J1.json"))
        bd.guardar_en_biblioteca(self.base_prueba(), "Netafim")
        self.assertEqual([n for n, _ in bd.bases_biblioteca()], ["Netafim", "Rivulis 2026 J1"])
        copia = bd.cargar_de_biblioteca("Rivulis 2026 J1")
        self.assertEqual(copia.nombre, "Rivulis 2026 J1")
        self.assertEqual(copia.resumen(), base.resumen())
        self.assertIsNot(copia, bd.cargar_de_biblioteca("Rivulis 2026 J1"))  # cada vez una copia nueva
        bd.eliminar_de_biblioteca("Netafim")
        self.assertEqual([n for n, _ in bd.bases_biblioteca()], ["Rivulis 2026 J1"])
        self.assertTrue(os.path.exists(os.path.join(bd.carpeta_biblioteca(), "Netafim.json.bak")))
        with self.assertRaises(ValueError):
            bd.guardar_en_biblioteca(self.base_prueba(), " ?* ")

    def test_origen_sin_el_nombre_de_otro_programa(self):
        base = self.base_prueba()
        self.assertEqual(base.origen, "Importada de irricad_jet4.mdb")
        datos = bd.base_a_dict(base)
        datos["origen"] = "IRRICAD: Rivulis.V2 J1.mdb"  # bases importadas antes de este cambio
        self.assertEqual(bd.base_de_dict(datos).origen, "Importada de Rivulis.V2 J1.mdb")
        self.assertEqual(bd.nombre_sugerido(bd.base_de_dict(datos)), "Rivulis.V2 J1")

    def test_la_predeterminada_de_antes_pasa_a_la_biblioteca(self):
        base = self.base_prueba()
        datos = bd.base_a_dict(base)
        datos["origen"] = "IRRICAD: Rivulis.V2 J1.mdb"
        del datos["nombre"]
        os.makedirs(os.path.dirname(self.ruta_base))
        with open(self.ruta_base, "w", encoding="utf-8") as salida:
            json.dump(datos, salida)
        self.assertEqual(bd.llevar_predeterminada_a_biblioteca(), "Rivulis.V2 J1")
        self.assertEqual([n for n, _ in bd.bases_biblioteca()], ["Rivulis.V2 J1"])
        self.assertEqual(bd.base_del_equipo().nombre, "Rivulis.V2 J1")
        self.assertEqual(bd.llevar_predeterminada_a_biblioteca(), "Rivulis.V2 J1")  # una sola vez
        self.assertEqual(len(bd.bases_biblioteca()), 1)

    def test_sin_predeterminada_no_hace_nada(self):
        self.assertIsNone(bd.llevar_predeterminada_a_biblioteca())
        self.assertEqual(bd.bases_biblioteca(), [])


class PruebasBaseDelProyecto(_ConCarpeta):
    def test_la_del_proyecto_gana_a_la_del_equipo(self):
        equipo = self.base_prueba("Equipo")
        bd.hacer_predeterminada(equipo)
        self.assertEqual(bd.base_activa().nombre, "Equipo")
        propia = self.base_prueba("Proyecto")
        bd.usar_base_proyecto(propia)
        self.assertIs(bd.base_activa(), propia)
        bd.usar_base_proyecto(None)  # el proyecto usa el catálogo genérico aunque el equipo tenga base
        self.assertIsNone(bd.base_activa())
        self.assertEqual(bd.cintas_activas(), {})
        bd.soltar_base_proyecto()
        self.assertEqual(bd.base_activa().nombre, "Equipo")

    def test_con_base_proyecto_deja_la_que_habia(self):
        propia = self.base_prueba("Proyecto")
        otra = self.base_prueba("Otra")
        bd.usar_base_proyecto(propia)
        with bd.con_base_proyecto(otra):
            self.assertIs(bd.base_activa(), otra)
        self.assertIs(bd.base_activa(), propia)
        bd.soltar_base_proyecto()
        with self.assertRaises(RuntimeError):
            with bd.con_base_proyecto(otra):
                raise RuntimeError
        self.assertIsNone(bd.base_activa())  # sin base del equipo ni del proyecto
        self.assertEqual(bd._proyecto, {})

    def test_el_proceso_que_calcula_usa_la_base_del_proyecto(self):
        propia = self.base_prueba("Proyecto")
        _iniciar_trabajador(None, propia)
        self.assertIs(bd.base_activa(), propia)

    def test_proyecto_nuevo_lleva_copia_de_la_predeterminada(self):
        self.assertIsNone(ProyectoRiego().base)  # sin predeterminada: catálogo genérico
        bd.hacer_predeterminada(self.base_prueba("Equipo"))
        proyecto = ProyectoRiego.nuevo("Finca", 32717)
        self.assertEqual(proyecto.base.nombre, "Equipo")
        self.assertIsNot(proyecto.base, bd.base_del_equipo())  # editar la del proyecto no cambia la del equipo
        del proyecto.base.tuberias[0]
        self.assertEqual(len(bd.base_del_equipo().tuberias), 4)

    def test_el_diseno_se_calcula_con_la_base_del_proyecto(self):
        # El equipo tiene una base sin la manguera del diseño; el proyecto, el catálogo genérico: se calcula bien
        proyecto = ProyectoRiego.importar_mcp(escribir(self.carpeta.name, "Prueba_datos.json", datos_prueba()))
        self.addCleanup(proyecto.cerrar)
        self.assertIsNone(proyecto.base)
        bd.hacer_predeterminada(self.base_prueba("Equipo"))
        proyecto.disenar(forzar=True)
        self.assertEqual(proyecto.errores, [])
        self.assertEqual(len(proyecto.subunidades), 3)
        proyecto.calcular_red()
        self.assertEqual(bd._proyecto, {})  # el cálculo no deja la base del proyecto activa
        # Con la base del equipo, el mismo diseño falla: la base sí se usa
        proyecto.cambiar_base(self.base_prueba("Equipo"))
        proyecto.disenar(forzar=True)
        self.assertEqual(proyecto.subunidades, [])
        self.assertTrue(proyecto.errores)

    def test_la_base_va_dentro_del_archivo(self):
        bd.hacer_predeterminada(self.base_prueba("Equipo"))
        proyecto = ProyectoRiego.nuevo("Finca", 32717)
        del proyecto.base.tuberias[0]
        ruta = os.path.join(self.carpeta.name, "finca.riegolibre")
        archivo.guardar(proyecto, ruta)
        # En otro equipo (otra predeterminada) se abre con la suya
        bd.hacer_predeterminada(self.base_prueba("Otro equipo"))
        abierto = archivo.abrir(ruta)
        self.addCleanup(abierto.cerrar)
        self.assertEqual(abierto.base.nombre, "Equipo")
        self.assertEqual(len(abierto.base.tuberias), 3)
        # Con el catálogo genérico, se guarda así (null) y no toma la predeterminada al abrir
        proyecto.cambiar_base(None)
        archivo.guardar(proyecto, ruta)
        abierto = archivo.abrir(ruta)
        self.addCleanup(abierto.cerrar)
        self.assertIsNone(abierto.base)

    def test_proyecto_de_antes_toma_la_predeterminada(self):
        proyecto = ProyectoRiego.nuevo("Finca", 32717)
        ruta = os.path.join(self.carpeta.name, "viejo.riegolibre")
        archivo.guardar(proyecto, ruta)
        with sqlite3.connect(ruta) as conexion:
            conexion.execute("DELETE FROM datos WHERE clave = 'base_datos'")
        conexion.close()
        bd.hacer_predeterminada(self.base_prueba("Equipo"))
        abierto = archivo.abrir(ruta)
        self.addCleanup(abierto.cerrar)
        self.assertEqual(abierto.base.nombre, "Equipo")


@unittest.skipUnless(HAY_PYSIDE, "hace falta PySide6 (y no el Python de QGIS)")
class PruebasDialogoBiblioteca(_ConCarpeta):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        super().setUp()
        from PySide6.QtCore import QSettings
        from riegolibre_escritorio import dialogo_biblioteca, estilo
        ajustes = os.path.join(self.carpeta.name, "ajustes.ini")
        parches = [mock.patch.object(estilo, "ajustes", lambda: QSettings(ajustes, QSettings.Format.IniFormat)),
                   mock.patch.object(dialogo_biblioteca, "QMessageBox")]
        for parche in parches:
            parche.start()
            self.addCleanup(parche.stop)
        self.modulo = dialogo_biblioteca
        self.mensajes = dialogo_biblioteca.QMessageBox
        self.mensajes.question.return_value = self.mensajes.StandardButton.Yes
        self.proyecto = ProyectoRiego()
        self.addCleanup(self.proyecto.cerrar)

    def dialogo(self):
        d = self.modulo.DialogoBiblioteca(self.proyecto)
        self.addCleanup(d.deleteLater)
        self.cambios = []
        d.base_cambiada.connect(lambda: self.cambios.append(True))
        return d

    def test_importar_usar_y_predeterminada(self):
        d = self.dialogo()
        self.assertEqual(d.tabla.rowCount(), 0)
        self.assertIn("Catálogo genérico", d.etiqueta_proyecto.text())
        self.assertFalse(d.boton_usar.isEnabled())
        d.importar(MDB)  # «¿Usarla en este proyecto?» → Sí
        self.assertEqual(d.nombres, ["irricad_jet4"])
        self.assertEqual(d.tabla.item(0, 6).text(), "Sí")  # la primera importada queda como predeterminada
        self.assertEqual(self.proyecto.base.nombre, "irricad_jet4")
        self.assertIs(bd.base_activa(), self.proyecto.base)
        self.assertEqual(self.cambios, [True])
        self.assertIn("irricad_jet4", d.etiqueta_proyecto.text())

        # Otra base en la biblioteca, predeterminada para los proyectos nuevos, sin cambiar la del proyecto
        bd.guardar_en_biblioteca(self.base_prueba(), "Cliente A")
        d.actualizar()
        d.elegir("Cliente A")
        d.hacer_predeterminada()
        self.assertEqual(bd.base_del_equipo().nombre, "Cliente A")
        self.assertEqual(d.tabla.item(d.nombres.index("Cliente A"), 6).text(), "Sí")
        self.assertEqual(d.tabla.item(d.nombres.index("irricad_jet4"), 6).text(), "")
        self.assertEqual(self.proyecto.base.nombre, "irricad_jet4")

        d.elegir("Cliente A")
        d.usar_en_proyecto()
        self.assertEqual(self.proyecto.base.nombre, "Cliente A")
        d.usar_generico()
        self.assertIsNone(self.proyecto.base)
        self.assertIsNone(bd.base_activa())
        self.assertFalse(d.boton_generico.isEnabled())

        d.elegir("irricad_jet4")
        d.eliminar()
        self.assertEqual(d.nombres, ["Cliente A"])

    def test_importar_otra_vez_pide_reemplazar(self):
        d = self.dialogo()
        d.importar(MDB)
        self.mensajes.question.return_value = self.mensajes.StandardButton.No
        self.mensajes.question.reset_mock()
        self.assertIsNone(self.modulo.pedir_e_importar(d, MDB))
        self.assertIn("ya tiene una base «irricad_jet4»", self.mensajes.question.call_args[0][2])

    def test_mdb_malo_se_avisa(self):
        d = self.dialogo()
        malo = escribir(self.carpeta.name, "malo.mdb", "no es una base")
        d.importar(malo)
        self.mensajes.warning.assert_called_once()
        self.assertNotIn("IRRICAD", self.mensajes.warning.call_args[0][2])
        self.assertEqual(d.nombres, [])
        self.assertEqual(self.cambios, [])

    def test_la_base_de_antes_aparece_en_la_biblioteca(self):
        base = self.base_prueba()
        base.origen = "Importada de Rivulis.V2 J1.mdb"
        bd.guardar_base(base, self.ruta_base)
        d = self.dialogo()
        self.assertEqual(d.nombres, ["Rivulis.V2 J1"])
        self.assertEqual(d.tabla.item(0, 6).text(), "Sí")

    def editor(self, d, nombre):
        """Pulsa «Editar…» con `nombre` elegido y devuelve el editor que se abrió (sin mostrarlo)."""
        from riegolibre_escritorio import dialogo_base_datos
        parche = mock.patch.object(dialogo_base_datos, "QMessageBox")
        self.mensajes_editor = parche.start()
        self.addCleanup(parche.stop)
        self.mensajes_editor.question.return_value = self.mensajes_editor.StandardButton.Yes
        abiertos = []
        with mock.patch.object(dialogo_base_datos.DialogoBaseDatos, "exec", lambda editor: abiertos.append(editor)):
            d.elegir(nombre)
            d.boton_editar.click()
        self.assertEqual(len(abiertos), 1)
        editor = abiertos[0]
        editor.base_cambiada.connect(lambda: self.cambios.append("editor"))
        return editor

    def test_editar_una_base_de_la_biblioteca(self):
        from riegolibre_escritorio import dialogo_base_datos
        bd.guardar_en_biblioteca(self.base_prueba(), "Cliente A")
        bd.guardar_en_biblioteca(self.base_prueba(), "Cliente B")
        self.proyecto.cambiar_base(bd.cargar_de_biblioteca("Cliente B"))
        d = self.dialogo()
        d.tabla.clearSelection()
        self.assertFalse(d.boton_editar.isEnabled())  # sin base elegida
        d.elegir("Cliente A")
        self.assertTrue(d.boton_editar.isEnabled())
        editor = self.editor(d, "Cliente A")
        self.assertTrue(editor.en_biblioteca)
        self.assertIn("Cliente A", editor.windowTitle())
        self.assertIn("biblioteca:</b> Cliente A", editor.etiqueta_estado.text())
        for boton in (editor.boton_importar, editor.boton_biblioteca, editor.boton_guardar_biblioteca,
                      editor.boton_generico):
            self.assertTrue(boton.isHidden())
        self.assertTrue(editor.pestanas.tabText(0).startswith("Tuberías (4)"))
        ruta = bd.ruta_en_biblioteca("Cliente A")

        # Duplicar, editar, agregar y eliminar van solo al archivo de la biblioteca
        editor.tablas[0].selectRow(0)
        editor.duplicar_seleccion()
        self.assertEqual(len(bd.cargar_de_biblioteca("Cliente A").tuberias), 5)
        self.assertTrue(os.path.exists(ruta + ".bak"))
        self.assertTrue(editor.pestanas.tabText(0).startswith("Tuberías (5)"))
        tubo = editor.tablas[0].registros[0]
        def aceptar_con_otro_codigo(formulario):
            copia = formulario._leer()[0]
            copia.codigo = "COD-NUEVO"
            formulario.registro = copia
            return True
        with mock.patch.object(dialogo_base_datos.DialogoRegistro, "exec", aceptar_con_otro_codigo):
            editor.tablas[0].selectRow(0)
            editor.editar()
            editor.agregar()
        guardada = bd.cargar_de_biblioteca("Cliente A")
        self.assertEqual(len(guardada.tuberias), 6)
        self.assertIn("COD-NUEVO", [t.codigo for t in guardada.tuberias])
        self.assertNotEqual(tubo.codigo, "COD-NUEVO")
        editor.tablas[0].selectRow(0)
        editor.eliminar()
        self.assertEqual(len(bd.cargar_de_biblioteca("Cliente A").tuberias), 5)

        # El proyecto (con otra base), las otras bases y la predeterminada no cambian; no se pide recalcular
        self.assertEqual(self.proyecto.base.nombre, "Cliente B")
        self.assertEqual(len(self.proyecto.base.tuberias), 4)
        self.assertEqual(len(bd.cargar_de_biblioteca("Cliente B").tuberias), 4)
        self.assertIsNone(bd.base_del_equipo())
        self.assertEqual(self.cambios, [])
        self.mensajes_editor.information.assert_not_called()  # el proyecto no usa «Cliente A»
        textos = [llamada[0][2] for llamada in self.mensajes_editor.question.call_args_list]
        self.assertFalse(any("predeterminada" in t for t in textos))  # no es la predeterminada

        # Al cerrar el editor, la tabla de la biblioteca muestra las cuentas nuevas
        with mock.patch.object(dialogo_base_datos.DialogoBaseDatos, "exec", lambda editor: None):
            d.editar("Cliente A")
        self.assertEqual(d.tabla.item(d.nombres.index("Cliente A"), 2).text(), "5")
        self.assertEqual(d.nombre_elegido(), "Cliente A")

    def test_editar_la_predeterminada_y_la_del_proyecto(self):
        bd.guardar_en_biblioteca(self.base_prueba(), "Cliente A")
        bd.hacer_predeterminada(bd.cargar_de_biblioteca("Cliente A"))
        self.proyecto.cambiar_base(bd.cargar_de_biblioteca("Cliente A"))
        d = self.dialogo()
        editor = self.editor(d, "Cliente A")
        editor.tablas[0].selectRow(0)
        editor.duplicar_seleccion()
        # Pregunta (una vez) si también se actualiza la predeterminada: «Sí»
        self.mensajes_editor.question.assert_called_once()
        self.assertIn("predeterminada", self.mensajes_editor.question.call_args[0][2])
        self.assertEqual(len(bd.base_del_equipo().tuberias), 5)
        # Avisa que el proyecto conserva su copia y cómo traer los cambios, sin cambiarla
        self.mensajes_editor.information.assert_called_once()
        aviso = self.mensajes_editor.information.call_args[0][2]
        self.assertIn("Actualizar desde la biblioteca", aviso)
        self.assertNotIn("IRRICAD", aviso)
        self.assertEqual(len(self.proyecto.base.tuberias), 4)
        self.assertEqual(self.cambios, [])
        # Un segundo cambio no vuelve a preguntar ni avisar, y sigue actualizando la predeterminada
        editor.tablas[0].selectRow(0)
        editor.duplicar_seleccion()
        self.mensajes_editor.question.assert_called_once()
        self.mensajes_editor.information.assert_called_once()
        self.assertEqual(len(bd.base_del_equipo().tuberias), 6)
        self.assertEqual(len(bd.cargar_de_biblioteca("Cliente A").tuberias), 6)

    def test_editar_la_predeterminada_sin_actualizarla(self):
        bd.guardar_en_biblioteca(self.base_prueba(), "Cliente A")
        bd.hacer_predeterminada(bd.cargar_de_biblioteca("Cliente A"))
        d = self.dialogo()
        editor = self.editor(d, "Cliente A")
        self.mensajes_editor.question.return_value = self.mensajes_editor.StandardButton.No
        editor.tablas[0].selectRow(0)
        editor.duplicar_seleccion()
        self.assertEqual(len(bd.cargar_de_biblioteca("Cliente A").tuberias), 5)
        self.assertEqual(len(bd.base_del_equipo().tuberias), 4)

    def test_editar_una_base_que_ya_no_existe(self):
        bd.guardar_en_biblioteca(self.base_prueba(), "Cliente A")
        d = self.dialogo()
        bd.eliminar_de_biblioteca("Cliente A")
        d.elegir("Cliente A")
        d.editar()
        self.mensajes.warning.assert_called_once()
        self.assertEqual(d.nombres, [])  # la tabla se vuelve a leer


if __name__ == "__main__":
    unittest.main()
