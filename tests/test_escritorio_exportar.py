# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Programa de escritorio: exportar a DXF (como «File → Export → DXF» de IRRICAD) y GeoJSON, y el icono propio.

El DXF se vuelve a leer con ezdxf y con el importador de lotes del propio programa.
"""

import json
import os
import struct
import sys
import tempfile
import unittest
from unittest import mock

from riegolibre.nucleo.base_datos import VARIABLE_RUTA, recargar_base
from riegolibre_escritorio.modelo import ProyectoRiego
from tests.test_escritorio import X0, Y0, datos_prueba

try:
    import ezdxf
    HAY_EZDXF = True
except ImportError:
    HAY_EZDXF = False
try:
    import PySide6  # noqa: F401
    HAY_PYSIDE = "qgis" not in sys.modules
except ImportError:
    HAY_PYSIDE = False

DIBUJOS = [{"tipo": "circulo", "puntos": [[X0, Y0 - 40], [X0 + 5, Y0 - 40]]},
           {"tipo": "arco", "puntos": [[X0 + 20, Y0 - 40], [X0 + 25, Y0 - 35], [X0 + 30, Y0 - 40]]},
           {"tipo": "rectangulo", "puntos": [[X0 + 40, Y0 - 45], [X0 + 50, Y0 - 45], [X0 + 50, Y0 - 38],
                                             [X0 + 40, Y0 - 38]]},
           {"tipo": "polilinea", "puntos": [[X0 + 60, Y0 - 45], [X0 + 70, Y0 - 40], [X0 + 80, Y0 - 45]]}]
CURVAS = [(100.0, [(X0, Y0 + 50), (X0 + 100, Y0 + 50)]), (100.5, [(X0, Y0 + 55), (X0 + 100, Y0 + 55)]),
          (102.5, [(X0, Y0 + 60), (X0 + 100, Y0 + 60)])]


class _ConProyecto(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.carpeta.cleanup)
        parche = mock.patch.dict(os.environ, {VARIABLE_RUTA: os.path.join(self.carpeta.name, "base.json")})
        parche.start()
        self.addCleanup(parche.stop)
        self.addCleanup(recargar_base)
        recargar_base()
        datos = datos_prueba()
        datos["dibujos"] = DIBUJOS
        self.p = ProyectoRiego(datos)
        self.addCleanup(self.p.cerrar)
        self.p.disenar()
        self.p.calcular_red()

    def ruta(self, nombre):
        return os.path.join(self.carpeta.name, nombre)


@unittest.skipUnless(HAY_EZDXF, "hace falta ezdxf")
class PruebasDxf(_ConProyecto):
    def exportar(self, capas=None, nombre="diseno.dxf"):
        from riegolibre_escritorio.exportar_dxf import exportar_dxf
        ruta = self.ruta(nombre)
        cuenta = exportar_dxf(self.p, ruta, capas)
        documento = ezdxf.readfile(ruta)
        return cuenta, documento

    def test_nombres_de_capas(self):
        from riegolibre_escritorio.exportar_dxf import altura_texto, nombre_capa
        self.assertEqual(nombre_capa("VÁLVULAS"), "VALVULAS")
        self.assertEqual(nombre_capa("LOTES"), "LOTES")
        self.assertEqual(altura_texto(None), 1.0)
        self.assertEqual(altura_texto((0, 0, 30, 40)), 0.5)
        self.assertEqual(altura_texto((0, 0, 3000, 4000)), 16.75)

    def test_todo_el_diseno_por_capas(self):
        p = self.p
        cuenta, documento = self.exportar()
        self.assertEqual(documento.audit().errors, [])
        self.assertEqual(documento.header["$INSUNITS"], 6)  # metros
        msp = documento.modelspace()
        laterales = sum(len(s.bloque.laterales) for s in p.subunidades)
        self.assertEqual(cuenta["LATERALES"], laterales)
        self.assertEqual(cuenta["LOTES"], 3)
        self.assertEqual(cuenta["PORTALATERALES"], 3)
        self.assertEqual(cuenta["VALVULAS"], 3)
        self.assertEqual(cuenta["MATRIZ_DIBUJADA"], len(p.matriz))
        self.assertEqual(cuenta["RED_PRINCIPAL"], len(p.red.red.tramos))
        self.assertEqual(cuenta["FUENTE"], 1)
        self.assertEqual(cuenta["DIBUJO"], 4)
        self.assertNotIn("CURVAS_NIVEL", cuenta)  # el proyecto no tiene curvas
        # Capas con el color, el tipo de línea y el grosor de la barra de capas
        capa = documento.layers.get("PORTALATERALES")
        estilo = p.estilos_capas["PORTALATERALES"]
        self.assertEqual(capa.rgb, tuple(int(estilo["color"][i:i + 2], 16) for i in (1, 3, 5)))
        self.assertEqual(capa.dxf.linetype, "Continuous")
        self.assertEqual(capa.dxf.lineweight, 60)  # 2.6 px × 0.25 mm = 0.65 mm: entre 0.60 y 0.70, el menor
        self.assertNotIn("IMAGEN_SATELITAL", [c.dxf.name for c in documento.layers])
        # Coordenadas UTM tal cual
        lateral = msp.query("LINE[layer=='LATERALES']").first
        primero = p.subunidades[0].bloque.laterales[0]
        self.assertAlmostEqual(lateral.dxf.start.x, primero.inicio[0], places=6)
        self.assertAlmostEqual(lateral.dxf.start.y, primero.inicio[1], places=6)
        # Válvulas: bloque con atributos
        valvulas = {}
        for insercion in msp.query("INSERT[name=='VALVULA']"):
            atributos = {a.dxf.tag: a.dxf.text for a in insercion.attribs}
            valvulas[atributos["SUBUNIDAD"]] = (atributos, insercion.dxf.insert)
        for s in p.subunidades:
            atributos, punto = valvulas[s.nombre]
            self.assertEqual(atributos["TURNO"], str(s.turno))
            self.assertEqual(atributos["PRESION_M"], f"{s.resumen()['presion_valvula_m']:.2f}")
            self.assertAlmostEqual(punto.x, s.bloque.valvula[0], places=6)
        # Red: cada diámetro con su color y su rótulo
        colores = {e.dxf.true_color for e in msp.query("LWPOLYLINE[layer=='RED_PRINCIPAL']")}
        self.assertEqual(len(colores), len({t.nombre for t in p.red.resultado.asignacion.values()}))
        textos = [e.dxf.text for e in msp.query("TEXT[layer=='TEXTO']")]
        self.assertIn("Fuente", textos)
        self.assertIn(f"{p.subunidades[0].nombre}  T{p.subunidades[0].turno}", textos)
        self.assertEqual(sum(t in {x.nombre for x in p.red.resultado.asignacion.values()} for t in textos),
                         len(p.red.red.tramos))
        # Dibujo libre: circunferencia y arco exactos
        circulo = msp.query("CIRCLE[layer=='DIBUJO']").first
        self.assertAlmostEqual(circulo.dxf.radius, 5.0)
        arco = msp.query("ARC[layer=='DIBUJO']").first
        self.assertAlmostEqual(arco.dxf.radius, 5.0, places=6)
        self.assertAlmostEqual(arco.dxf.center.x, X0 + 25, places=6)
        self.assertAlmostEqual(arco.dxf.start_angle % 360, 0.0, places=6)
        self.assertAlmostEqual(arco.dxf.end_angle % 360, 180.0, places=6)
        rectangulo = [e for e in msp.query("LWPOLYLINE[layer=='DIBUJO']") if e.closed]
        self.assertEqual(len(rectangulo), 1)

    def test_solo_las_capas_elegidas(self):
        cuenta, documento = self.exportar(["LOTES", "VÁLVULAS"])
        self.assertEqual(set(cuenta), {"LOTES", "VALVULAS"})
        self.assertFalse(documento.layers.get("VALVULAS").is_off())
        self.assertTrue(documento.layers.get("LATERALES").is_off())

    def test_curvas_con_cota_y_maestras(self):
        with mock.patch.object(ProyectoRiego, "curvas", new_callable=mock.PropertyMock, return_value=CURVAS):
            cuenta, documento = self.exportar(["CURVAS_NIVEL"])
        self.assertEqual(cuenta, {"CURVAS_NIVEL": 3})
        curvas = sorted(documento.modelspace().query("LWPOLYLINE"), key=lambda e: e.dxf.elevation)
        self.assertEqual([c.dxf.elevation for c in curvas], [100.0, 100.5, 102.5])
        # equidistancia 0.5 m: maestras cada 2.5 m (100 y 102.5), más gruesas
        self.assertEqual([c.dxf.hasattr("lineweight") for c in curvas], [True, False, True])

    def test_el_programa_vuelve_a_leer_los_lotes(self):
        from riegolibre_escritorio.dibujo_cad import area, importar_dibujo
        self.exportar(["LOTES", "TEXTO"])
        resultado = importar_dibujo(self.ruta("diseno.dxf"), ["LOTES"], capa_nombres="TEXTO")
        self.assertEqual(len(resultado.lotes), 3)
        nombres = sorted(l["nombre"].split()[0] for l in resultado.lotes)
        self.assertEqual(nombres, ["A", "B", "C"])
        areas = sorted(round(area(l["contorno"]), 3) for l in resultado.lotes)
        self.assertEqual(areas, sorted(round(area(s.anillos[0]), 3) for s in self.p.subunidades))

    def test_proyecto_sin_calcular(self):
        p = ProyectoRiego({"nombre": "Vacío", "lotes": [], "fuente": [X0, Y0]})
        from riegolibre_escritorio.exportar_dxf import exportar_dxf
        self.assertEqual(exportar_dxf(p, self.ruta("vacio.dxf")), {"FUENTE": 1, "TEXTO": 1})


@unittest.skipUnless(HAY_PYSIDE and HAY_EZDXF, "hace falta PySide6 y ezdxf (y no el Python de QGIS)")
class PruebasVentana(_ConProyecto):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        super().setUp()
        from PySide6.QtCore import QSettings
        from riegolibre_escritorio import estilo, ventana
        ajustes = os.path.join(self.carpeta.name, "ajustes.ini")
        for parche in (mock.patch.object(estilo, "ajustes", lambda: QSettings(ajustes, QSettings.Format.IniFormat)),
                       mock.patch.object(ventana, "QMessageBox")):
            parche.start()
            self.addCleanup(parche.stop)
        self.v = ventana.VentanaPrincipal()
        from riegolibre.nucleo.base_datos import soltar_base_proyecto
        self.addCleanup(soltar_base_proyecto)  # la ventana activa la base de su proyecto
        self.addCleanup(self.v.deleteLater)
        self.v._cambiar_proyecto(self.p, False)

    def test_menu_exportar(self):
        proyecto = self.v.menuBar().actions()[0].menu()
        exportar = next(a.menu() for a in proyecto.actions() if a.menu() is not None)
        self.assertEqual([a.text().replace("&", "") for a in exportar.actions()],
                         ["Exportar a DXF…", "Exportar a GeoJSON…"])

    def test_dialogo_marca_las_capas_visibles(self):
        from riegolibre_escritorio.dialogo_exportar import DialogoExportarDxf
        self.p.estilos_capas["LATERALES"]["visible"] = False
        d = DialogoExportarDxf(self.p.estilos_capas, self.v)
        self.addCleanup(d.deleteLater)
        self.assertNotIn("IMAGEN_SATELITAL", d.casillas)
        self.assertNotIn("LATERALES", d.capas())
        self.assertIn("LOTES", d.capas())
        self.assertEqual(d.casillas["VÁLVULAS"].text(), "VALVULAS")

    def test_exportar_dxf_y_geojson(self):
        ruta = self.v.exportar_dxf(os.path.join(self.carpeta.name, "plano"), ["LOTES", "LATERALES"])
        self.assertTrue(ruta.endswith(".dxf") or os.path.exists(ruta))
        self.assertEqual({e.dxf.layer for e in ezdxf.readfile(ruta).modelspace()}, {"LOTES", "LATERALES"})
        self.assertIn("DXF guardado", self.v.statusBar().currentMessage())
        ruta = self.v.exportar_geojson(os.path.join(self.carpeta.name, "diseno.geojson"))
        with open(ruta, encoding="utf-8") as entrada:
            geojson = json.load(entrada)
        self.assertEqual(geojson, json.loads(json.dumps(self.p.geojson())))


@unittest.skipUnless(HAY_PYSIDE, "hace falta PySide6 (y no el Python de QGIS)")
class PruebasIcono(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def leer_ico(self, contenido):
        reservado, tipo, cantidad = struct.unpack_from("<HHH", contenido, 0)
        self.assertEqual((reservado, tipo), (0, 1))
        imagenes = []
        for i in range(cantidad):
            ancho, alto, _, _, _, _, largo, desde = struct.unpack_from("<BBBBHHII", contenido, 6 + 16 * i)
            png = contenido[desde:desde + largo]
            self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
            imagenes.append(ancho or 256)
        return imagenes

    def test_ico_con_todos_los_tamanos(self):
        from riegolibre_escritorio import icono_app
        self.assertEqual(self.leer_ico(icono_app.contenido_ico()), list(icono_app.TAMANOS_ICO))
        with open(icono_app.RUTA_ICO, "rb") as entrada:  # el del repositorio, para el acceso directo
            self.assertEqual(self.leer_ico(entrada.read()), list(icono_app.TAMANOS_ICO))

    def test_icono_dibujado(self):
        from riegolibre_escritorio import icono_app
        for lado in (16, 32, 256):
            imagen = icono_app.pixmap(lado).toImage()
            centro = imagen.pixelColor(lado // 2, lado // 2)
            esquina = imagen.pixelColor(0, 0)
            self.assertEqual(centro.alpha(), 255)  # la gota
            self.assertLess(esquina.alpha(), 255)  # esquina redondeada
        self.assertFalse(icono_app.icono().isNull())

    @unittest.skipUnless(sys.platform == "win32", "solo en Windows")
    def test_acceso_directo_con_el_icono(self):
        import subprocess
        from riegolibre_escritorio import acceso_directo, icono_app
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as carpeta:
            ruta = acceso_directo.crear_acceso_directo(carpeta, "Prueba")
            guion = (f"$a = (New-Object -ComObject WScript.Shell).CreateShortcut('{ruta}'); "
                     "$a.TargetPath; $a.Arguments; $a.IconLocation")
            salida = subprocess.run(["powershell", "-NoProfile", "-Command", guion], capture_output=True,
                                    text=True, timeout=60).stdout.splitlines()
        self.assertTrue(salida[0].lower().endswith("pythonw.exe"))
        self.assertEqual(salida[1], "-m riegolibre_escritorio")
        self.assertEqual(salida[2].lower(), (icono_app.RUTA_ICO + ",0").lower())


if __name__ == "__main__":
    unittest.main()
