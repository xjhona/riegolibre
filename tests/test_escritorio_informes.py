# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Ventanas del complemento en el programa de escritorio: resultados de la subunidad, materiales y costos,
memoria de cálculo y base de datos de materiales.

El metrado y los datos de la memoria (`informes.py`) se prueban con el Python normal; las ventanas, solo si está
PySide6. La base de materiales y los ajustes van a una carpeta temporal: no se tocan los del usuario.
"""

import os
import sys
import tempfile
import unittest
from unittest import mock

from mcp_riegolibre import motor
from riegolibre.nucleo.base_datos import VARIABLE_RUTA, recargar_base
from riegolibre.nucleo.memoria import memoria_html
from riegolibre.nucleo.precios import cargar_lista_precios
from riegolibre_escritorio import archivo, informes
from riegolibre_escritorio.modelo import ProyectoRiego
from tests.test_escritorio import datos_prueba, escribir

try:
    import PySide6  # noqa: F401
    HAY_PYSIDE = "qgis" not in sys.modules
except ImportError:
    HAY_PYSIDE = False

MDB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "datos", "irricad_jet4.mdb")
LISTA = "codigo;descripcion;unidad;precio\nM16;MANGUERA CIEGA 16 mm rollo 400m;m;0,25\nV2;VALVULA HIDRAULICA 2\";und;85\n"


class _ConCarpeta(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.carpeta.cleanup)
        parche = mock.patch.dict(os.environ, {VARIABLE_RUTA: os.path.join(self.carpeta.name, "base.json")})
        parche.start()
        self.addCleanup(parche.stop)
        self.addCleanup(recargar_base)
        recargar_base()  # catálogo genérico

    def proyecto(self, red=True):
        p = ProyectoRiego.importar_mcp(escribir(self.carpeta.name, "Prueba_datos.json", datos_prueba()))
        self.addCleanup(p.cerrar)
        if red:
            p.calcular_red()
        return p


class PruebasMetrado(_ConCarpeta):
    def test_cantidades_como_el_servidor(self):
        p = self.proyecto()
        partidas, resumen = informes.partidas_del_proyecto(p)
        self.assertEqual(resumen, {"subunidades": 3, "laterales": sum(len(s.bloque.laterales) for s in p.subunidades),
                                   "valvulas": 3, "red": True})
        metros = {}
        for x in partidas:
            if x.unidad == "m":
                sufijo = {"Laterales": "laterales", "Portalaterales": "portalateral", "Red principal": "red principal"}
                metros[f"{x.material} ({sufijo[x.categoria]})"] = x.cantidad
        conexiones = sum(s.bloque.longitud_conexiones_m for s in p.subunidades)
        esperado = p._proyecto_motor().metrados()
        self.assertEqual(set(metros), set(esperado))
        for clave, valor in esperado.items():
            margen = conexiones + 0.1 if "(portalateral)" in clave else 0.1
            self.assertAlmostEqual(metros[clave], valor, delta=margen, msg=clave)
        emisores = [x for x in partidas if x.categoria == "Emisores"]
        self.assertEqual(len(emisores), 1)
        self.assertEqual(emisores[0].cantidad, sum(s.diseno.resultado.numero_emisores for s in p.subunidades))
        self.assertEqual(emisores[0].material, datos_prueba()["goteo"]["emisor"])
        claves = {x.clave for x in partidas}
        self.assertIn("valvula_subunidad", claves)
        self.assertIn("bomba", claves)
        bomba = next(x for x in partidas if x.clave == "bomba")
        self.assertIn(f"{p.resumen()['bomba']['cdt_m']:.1f} m de CDT", bomba.material)
        # Orden del núcleo: laterales primero, válvulas y equipos al final
        self.assertEqual(partidas[0].categoria, "Laterales")
        self.assertEqual(partidas[-1].categoria, "Válvulas y equipos")

    def test_sin_red_no_hay_bomba_ni_red_principal(self):
        partidas, resumen = informes.partidas_del_proyecto(self.proyecto(red=False))
        self.assertFalse(resumen["red"])
        self.assertFalse([x for x in partidas if x.categoria == "Red principal" or x.clave == "bomba"])

    def test_proyecto_vacio(self):
        partidas, resumen = informes.partidas_del_proyecto(ProyectoRiego())
        self.assertEqual(partidas, [])
        self.assertEqual(resumen["valvulas"], 0)


class PruebasPresupuesto(_ConCarpeta):
    def test_eleccion_a_mano_se_guarda_en_el_proyecto(self):
        p = self.proyecto()
        ruta = escribir(self.carpeta.name, "precios.csv", LISTA)
        self.assertIsNone(informes.presupuesto_del_proyecto(p, "", "USD", 0.05))  # sin precios
        lateral = datos_prueba()["goteo"]["tuberia_lateral"]
        articulo = next(a for a in cargar_lista_precios(ruta) if a.codigo == "M16")
        self.assertTrue(informes.guardar_eleccion(p, f"tuberia:{lateral}", articulo))
        self.assertFalse(informes.guardar_eleccion(p, f"tuberia:{lateral}", articulo))  # sin cambios
        valvula = next(a for a in cargar_lista_precios(ruta) if a.codigo == "V2")
        informes.guardar_eleccion(p, "valvula_subunidad", valvula)

        presupuesto = informes.presupuesto_del_proyecto(p, ruta, "USD", 0.05)
        self.assertEqual((presupuesto.moneda, presupuesto.desperdicio, presupuesto.lista_precios),
                         ("USD", 0.05, "precios.csv"))
        laterales = next(x for x in presupuesto.partidas if x.clave == f"tuberia:{lateral}")
        self.assertEqual(laterales.articulo.codigo, "M16")
        self.assertAlmostEqual(laterales.costo(0.05), laterales.cantidad * 1.05 * 0.25, places=6)
        valvulas = next(x for x in presupuesto.partidas if x.clave == "valvula_subunidad")
        self.assertAlmostEqual(valvulas.costo(0.05), 3 * 85)

        # Las elecciones viajan en el archivo del proyecto
        destino = os.path.join(self.carpeta.name, "p.riegolibre")
        archivo.guardar(p, destino)
        abierto = archivo.abrir(destino)
        self.addCleanup(abierto.cerrar)
        self.assertEqual(informes.elecciones(abierto), informes.elecciones(p))
        self.assertTrue(informes.guardar_eleccion(abierto, f"tuberia:{lateral}", None))
        self.assertNotIn(f"tuberia:{lateral}", informes.elecciones(abierto))

    def test_editar_las_elecciones_no_recalcula_los_lotes(self):
        p = self.proyecto(red=False)
        claves = [p._clave_lote(lote, p.datos["goteo"]) for lote in p.datos["lotes"]]
        informes.guardar_eleccion(p, "valvula_subunidad", cargar_lista_precios(
            escribir(self.carpeta.name, "precios.csv", LISTA))[1])
        informes.guardar_campos_memoria(p, {"cliente": "Fundo"})
        self.assertEqual(claves, [p._clave_lote(lote, p.datos["goteo"]) for lote in p.datos["lotes"]])


class PruebasMemoria(_ConCarpeta):
    def test_campos_por_omision_y_guardados(self):
        p = self.proyecto(red=False)
        campos = informes.campos_memoria(p, "Ing. Pérez")
        self.assertEqual(campos["proyecto"], "Prueba escritorio")
        self.assertEqual(campos["proyectista"], "Ing. Pérez")
        self.assertTrue(campos["titulo"].startswith("Memoria de cálculo"))
        self.assertTrue(informes.guardar_campos_memoria(p, {**campos, "cliente": " Fundo Sur "}))
        self.assertFalse(informes.guardar_campos_memoria(p, {**campos, "cliente": "Fundo Sur"}))
        self.assertEqual(informes.campos_memoria(p)["cliente"], "Fundo Sur")
        self.assertEqual(informes.campos_memoria(p)["proyectista"], "Ing. Pérez")

    def test_documento_con_subunidades_y_red(self):
        p = self.proyecto()
        datos = informes.datos_memoria(p, informes.campos_memoria(p), "29/11/2026", version="escritorio")
        self.assertEqual([s["nombre"] for s in datos.subunidades], sorted(s.nombre for s in p.subunidades))
        self.assertIsNotNone(datos.red)
        self.assertEqual(datos.fecha, "29/11/2026")
        documento = memoria_html(datos)
        for s in p.subunidades:
            self.assertIn(s.nombre, documento)
        # Mismo contenido de subunidades que la memoria del servidor MCP
        servidor = motor.disenar_proyecto(datos_prueba())
        self.assertEqual(len(datos.subunidades), len(servidor.subunidades))
        self.assertEqual(sorted(round(s["resultados"]["caudal_lh"], 1) for s in datos.subunidades),
                         sorted(round(s.caudal_lh, 1) for s in servidor.subunidades))

    def test_sin_red(self):
        p = self.proyecto(red=False)
        datos = informes.datos_memoria(p, informes.campos_memoria(p), "")
        self.assertIsNone(datos.red)
        self.assertEqual(len(datos.subunidades), 3)


@unittest.skipUnless(HAY_PYSIDE, "hace falta PySide6 (y no el Python de QGIS)")
class PruebasVentanas(_ConCarpeta):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        super().setUp()
        from PySide6.QtCore import QSettings
        from riegolibre_escritorio import dialogo_base_datos, dialogo_materiales, dialogo_memoria, estilo, ventana
        ajustes = os.path.join(self.carpeta.name, "ajustes.ini")
        parches = [mock.patch.object(estilo, "ajustes", lambda: QSettings(ajustes, QSettings.Format.IniFormat)),
                   mock.patch.object(ventana, "QMessageBox"), mock.patch.object(dialogo_materiales, "QMessageBox"),
                   mock.patch.object(dialogo_memoria, "QMessageBox"), mock.patch.object(dialogo_base_datos, "QMessageBox")]
        for parche in parches:
            parche.start()
            self.addCleanup(parche.stop)
        self.mensajes_base = dialogo_base_datos.QMessageBox
        self.mensajes_base.question.return_value = self.mensajes_base.StandardButton.Yes
        self.modulo_base = dialogo_base_datos
        self.ventana = ventana.VentanaPrincipal()
        from riegolibre.nucleo.base_datos import soltar_base_proyecto
        self.addCleanup(soltar_base_proyecto)  # la ventana activa la base de su proyecto
        self.addCleanup(self.ventana.deleteLater)
        self.ventana._cambiar_proyecto(self.proyecto(), False)
        self.ventana._actualizar()

    def test_menu_informes(self):
        barra = self.ventana.menuBar()
        titulos = [a.text().replace("&", "") for a in barra.actions()]
        self.assertLess(titulos.index("Red y bomba"), titulos.index("Informes"))
        self.assertLess(titulos.index("Informes"), titulos.index("Configuración"))
        menu = barra.actions()[titulos.index("Informes")].menu()
        self.assertEqual([a.text().replace("&", "") for a in menu.actions()],
                         ["Resultados de la subunidad…", "Lista de materiales y costos…", "Memoria de cálculo…"])
        configuracion = barra.actions()[titulos.index("Configuración")].menu()
        textos = [a.text().replace("&", "") for a in configuracion.actions()]
        self.assertIn("Base de datos de materiales…", textos)
        self.assertIn("Biblioteca de bases de datos…", textos)
        iconos = self.ventana.barra_iconos.actions()
        self.assertIn(self.ventana.acciones["materiales"], iconos)
        self.assertTrue(all(self.ventana.acciones[c].isEnabled() for c in ("subunidad", "materiales", "memoria")))

    def test_resultados_de_la_subunidad(self):
        p = self.ventana.proyecto
        self.ventana._ir_a_subunidad(self.ventana.tabla_subunidades.item(1, 0))
        d = self.ventana.dialogo_subunidad
        self.assertTrue(d.isVisible())
        self.assertEqual(d.combo.count(), 3)
        s = p.subunidades[1]
        self.assertIs(d.subunidad, s)
        self.assertIn(s.nombre, d.texto.toPlainText())
        self.assertIn(f"{s.diseno.resultado.presion_entrada_m:.2f} m", d.texto.toPlainText())
        self.assertEqual(d.tabla_diametros.rowCount(), len(s.diseno.evaluaciones))
        conexiones = sum(len(rama.distancias_m) for rama in s.diseno.resultado.ramas)
        self.assertEqual(d.tabla_laterales.rowCount(), conexiones)
        posiciones = [float(d.tabla_laterales.item(i, 1).text()) for i in range(conexiones)]
        self.assertEqual(posiciones, sorted(posiciones))
        if d.figura is not None:
            self.assertTrue(d.figura.axes)
        # Otra subunidad desde la lista; tras recalcular sigue la misma
        d.combo.setCurrentIndex(2)
        self.assertIs(d.subunidad, p.subunidades[2])
        self.ventana._poner_datos(p.datos, forzar=True)
        self.assertEqual(d.subunidad.nombre, p.subunidades[2].nombre)
        self.assertIs(d.subunidad, self.ventana.proyecto.subunidades[2])

    def test_materiales_elegir_y_exportar(self):
        lista = escribir(self.carpeta.name, "precios.csv", LISTA)
        self.ventana.abrir_materiales()
        d = self.ventana.dialogo_materiales
        partidas, _ = informes.partidas_del_proyecto(self.ventana.proyecto)
        self.assertEqual(d.tabla.rowCount(), len(partidas))
        self.assertIn("sin precio", d.tabla.item(0, 6).text())
        d.cargar_lista(lista)
        fila = next(i for i, x in enumerate(d.partidas) if x.clave == "valvula_subunidad")
        self.ventana._marcar(False)
        d.asignar(fila, d.articulos[1])
        self.assertTrue(self.ventana.isWindowModified())  # la elección queda en el proyecto
        self.assertEqual(informes.elecciones(self.ventana.proyecto)["valvula_subunidad"], "V2|" + d.articulos[1].descripcion)
        self.assertIn("255.00", d.etiqueta_total.text())
        ruta = d.exportar(os.path.join(self.carpeta.name, "materiales.csv"))
        with open(ruta, encoding="utf-8-sig") as entrada:
            texto = entrada.read()
        self.assertIn("Válvula de subunidad", texto)
        # Al reabrir la ventana la elección sigue
        d.close()
        self.ventana.abrir_materiales()
        self.assertEqual(d.partidas[fila].articulo.codigo, "V2")

    def test_memoria_vista_previa_y_exportar(self):
        self.ventana.abrir_memoria()
        d = self.ventana.dialogo_memoria
        self.assertTrue(d.isVisible())
        texto = d.vista.toPlainText()
        for s in self.ventana.proyecto.subunidades:
            self.assertIn(s.nombre, texto)
        self.assertIn("mapa", d.imagenes)
        self.assertTrue(d.imagenes["mapa"].startswith(b"\x89PNG"))
        self.ventana._marcar(False)
        d.controles["cliente"].setText("Fundo Sur")
        d.actualizar()
        self.assertTrue(self.ventana.isWindowModified())
        self.assertEqual(self.ventana.proyecto.datos["memoria"]["cliente"], "Fundo Sur")
        for extension in (".html", ".pdf", ".odt"):
            ruta = d.exportar(os.path.join(self.carpeta.name, "memoria" + extension))
            self.assertTrue(ruta and os.path.getsize(ruta) > 1000, extension)
        with open(os.path.join(self.carpeta.name, "memoria.html"), encoding="utf-8") as entrada:
            html = entrada.read()
        self.assertIn("Fundo Sur", html)
        self.assertIn("data:image/png;base64,", html)

    def test_cambiar_de_proyecto_cierra_los_informes(self):
        self.ventana.abrir_subunidad()
        self.ventana.abrir_materiales()
        self.ventana.abrir_memoria()
        self.ventana._cambiar_proyecto(ProyectoRiego(), False)
        self.assertIsNone(self.ventana.dialogo_subunidad)
        self.assertIsNone(self.ventana.dialogo_materiales)
        self.assertIsNone(self.ventana.dialogo_memoria)
        self.assertFalse(self.ventana.acciones["materiales"].isEnabled())

    def test_base_de_datos_ver_editar_y_recalcular(self):
        from riegolibre.nucleo.base_datos import (base_activa, base_del_equipo, cargar_de_biblioteca,
                                                  existe_en_biblioteca)
        from riegolibre.nucleo.edicion_base import CATEGORIAS
        from riegolibre_escritorio.dialogo_biblioteca import importar_mdb
        importar_mdb(MDB)
        proyecto = self.ventana.proyecto
        proyecto.cambiar_base(cargar_de_biblioteca("irricad_jet4"))
        d = self.modulo_base.DialogoBaseDatos(proyecto, self.ventana)
        self.addCleanup(d.deleteLater)
        self.assertTrue(d.pestanas.tabText(0).startswith("Tuberías (4)"))
        self.assertTrue(d.boton_generico.isEnabled())
        self.assertIn("irricad_jet4", d.etiqueta_estado.text())
        self.assertNotIn("IRRICAD", d.etiqueta_estado.text())
        d.edit_buscar.setText("no-existe-esto")
        self.assertTrue(all(d.tablas[0].isRowHidden(i) for i in range(d.tablas[0].rowCount())))
        d.edit_buscar.clear()
        # Duplicar la primera tubería cambia la base del proyecto (no la de la biblioteca ni la del equipo) y avisa
        avisos = []
        d.base_cambiada.connect(lambda: avisos.append(True))
        d.tablas[0].selectRow(0)
        d.duplicar_seleccion()
        self.assertEqual(len(base_activa().tuberias), 5)
        self.assertIs(base_activa(), proyecto.base)
        self.assertEqual(len(cargar_de_biblioteca("irricad_jet4").tuberias), 4)
        self.assertEqual(len(base_del_equipo().tuberias), 4)
        self.assertTrue(d.pestanas.tabText(0).startswith("Tuberías (5)"))
        self.assertEqual(avisos, [True])
        # El formulario: un número mal escrito no se guarda
        tubo = base_activa().tuberias[0]
        formulario = self.modulo_base.DialogoRegistro(CATEGORIAS[0], tubo, base_activa(), d)
        self.addCleanup(formulario.deleteLater)
        numerico = next(nombre for nombre, c in formulario.controles.items()
                        if hasattr(c, "text") and c.text().replace(".", "").isdigit())
        formulario.controles[numerico].setText("abc")
        formulario.accept()
        self.assertIsNone(formulario.registro)
        self.assertIn("no es un número", formulario.etiqueta_error.text())
        # «Guardar en la biblioteca» con otro nombre deja la base editada para otros proyectos
        from riegolibre_escritorio import dialogo_biblioteca
        with mock.patch.object(dialogo_biblioteca.QInputDialog, "getText", return_value=("Mi base: 2026", True)):
            d.guardar_en_biblioteca()
        self.assertTrue(existe_en_biblioteca("Mi base 2026"))
        self.assertEqual(len(cargar_de_biblioteca("Mi base 2026").tuberias), 5)
        self.assertEqual(proyecto.base.nombre, "Mi base 2026")
        # Eliminar y volver al genérico
        d.tablas[0].selectRow(4)
        d.eliminar()
        self.assertEqual(len(base_activa().tuberias), 4)
        d.volver_al_generico()
        self.assertIsNone(base_activa())
        self.assertIsNone(proyecto.base)

    def test_agregar_registro_con_el_catalogo_generico(self):
        from riegolibre.nucleo.base_datos import base_activa, base_del_equipo
        proyecto = self.ventana.proyecto
        self.assertIsNone(proyecto.base)
        d = self.modulo_base.DialogoBaseDatos(proyecto, self.ventana)
        self.addCleanup(d.deleteLater)
        self.assertIn("catálogo genérico", d.etiqueta_estado.text())
        self.assertFalse(d.boton_guardar_biblioteca.isEnabled())
        with mock.patch.object(self.modulo_base.DialogoRegistro, "exec",
                               lambda dialogo: (setattr(dialogo, "registro", dialogo.original), True)[1]):
            d.agregar()
        self.assertIsNotNone(proyecto.base)  # el proyecto tiene ahora su propia base, con ese registro
        self.assertIs(base_activa(), proyecto.base)
        self.assertEqual(len(proyecto.base.tuberias), 1)
        self.assertIsNone(base_del_equipo())  # el equipo no cambia

    def test_abrir_base_recalcula_al_cerrar(self):
        with mock.patch.object(self.modulo_base.DialogoBaseDatos, "exec",
                               lambda dialogo: dialogo.base_cambiada.emit()), \
             mock.patch.object(self.ventana, "base_cambiada") as recalcular:
            self.ventana.abrir_base_datos()
        recalcular.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
