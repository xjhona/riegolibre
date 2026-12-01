# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Ventana principal del programa: mapa, barra de herramientas de dibujo, panel de capas, tablas, menús.

La ventana es el «editor» de las herramientas del mapa (`herramientas.py`): recibe los datos nuevos del diseño
y los guarda con deshacer (`QUndoStack`); cada cambio vuelve a calcular solo los lotes que cambiaron y, si la
red principal estaba calculada, también la red.
"""

import copy
import os
import subprocess
import sys
from typing import Optional

from PySide6.QtCore import QEventLoop, QRectF, QSize, QThread, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QKeySequence, QUndoCommand, QUndoStack
from PySide6.QtWidgets import (QApplication, QDialog, QDockWidget, QFileDialog, QHeaderView, QLabel, QMainWindow,
                               QMenu, QMessageBox, QProgressDialog, QTableWidget, QTableWidgetItem, QToolBar,
                               QToolButton)

from . import VERSION, archivo, edicion, fichas, herramientas, herramientas_dibujo, iconos
from .barra_capas import BarraCapas
from .barra_propiedades import BarraPropiedades
from .capas import aplicar_grosores
from .menu_mapa import armar_menu
from .dialogo_base_datos import DialogoBaseDatos
from .dialogo_biblioteca import DialogoBiblioteca
from .dialogo_bloque import DialogoBloque
from .dialogo_configuracion import DialogoConfiguracion, grosores_predeterminados
from .dialogos import DialogoFicha, DialogoNuevo, DialogoTurnos, TablaAtributos
from .dialogo_materiales import DialogoMateriales
from .dialogo_memoria import DialogoMemoria
from .dialogo_red import DialogoRed
from .dialogo_satelital import DialogoSatelital
from .dialogo_subunidad import DialogoSubunidad
from .dialogo_terreno import DialogoCurvas, DialogoDibujo
from .estilo import ROJO, TEMAS, VERDE, aplicar_tema, paleta, tema_actual
from .lienzo import Lienzo, dibujar_proyecto, imagen_plano
from .modelo import ProyectoRiego

FILTRO_PROYECTO = f"Proyecto de RiegoLibre (*{archivo.EXTENSION})"
FILTRO_MCP = "Diseño del servidor MCP (*_datos.json)"
FILTRO_DXF = "Dibujo de CAD (*.dxf)"
FILTRO_IMAGEN = "Imagen con archivo de mundo (*.jpg *.jpeg *.png)"
FILTRO_GEOJSON = "GeoJSON (*.geojson)"
FALTAN_LIBRERIAS = ("Para leer el DXF faltan librerías de Python ({}). Instálelas con:\n"
                    "python -m pip install -r requisitos_escritorio.txt")
# acción: icono de `iconos.py` (las herramientas del mapa usan el icono de su mismo nombre)
ICONOS_ACCIONES = {
    "nuevo": "nuevo", "abrir": "abrir", "guardar": "guardar", "deshacer": "deshacer", "rehacer": "rehacer",
    "borrar": "borrar", "importar_mcp": "importar", "memoria": "memoria", "bloque": "bloque", "goteo": "bloque",
    "turnos": "turnos", "red": "red", "curvas": "curvas", "dibujo": "dxf", "satelital": "satelital",
    "ver_todo": "ver_todo", "acercar": "acercar", "alejar": "alejar", "configuracion": "configuracion",
    "materiales": "materiales", "base_datos": "base_datos",
}


class _Trabajo(QThread):
    terminado = Signal()
    avance = Signal(float, str)

    def __init__(self, funcion, con_avance=False):
        super().__init__()
        self.funcion, self.resultado, self.error = funcion, None, None
        self.con_avance, self.cancelado = con_avance, False

    def _avisar(self, fraccion: float, texto: str) -> bool:
        """Lo llama la función desde su hilo; devuelve False si el usuario canceló."""
        self.avance.emit(float(fraccion), str(texto))
        return not self.cancelado

    def cancelar(self):
        self.cancelado = True

    def run(self):
        try:
            self.resultado = self.funcion(self._avisar) if self.con_avance else self.funcion()
        except Exception as error:  # se vuelve a lanzar en el hilo de la ventana
            self.error = error


def en_segundo_plano(ventana, texto: str, funcion, con_avance: bool = False):
    """Corre `funcion` en otro hilo con un aviso de espera, sin congelar la ventana; devuelve su resultado.

    Con `con_avance`, la función recibe `avance(fracción, texto)`, que mueve la barra y devuelve False si el
    usuario pulsó «Cancelar» (la función decide cómo detenerse)."""
    trabajo = _Trabajo(funcion, con_avance)
    aviso = QProgressDialog(texto, "Cancelar" if con_avance else None, 0, 100 if con_avance else 0, ventana)
    aviso.setWindowTitle("RiegoLibre")
    aviso.setWindowModality(Qt.WindowModality.WindowModal)
    aviso.setMinimumDuration(300)
    if con_avance:
        aviso.setAutoClose(False)
        aviso.setAutoReset(False)
        trabajo.avance.connect(lambda fraccion, t: (aviso.setValue(round(100 * fraccion)), aviso.setLabelText(t)))
        aviso.canceled.connect(trabajo.cancelar)
    bucle = QEventLoop()
    trabajo.finished.connect(bucle.quit)
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        trabajo.start()
        bucle.exec()
        trabajo.wait()
    finally:
        QApplication.restoreOverrideCursor()
        aviso.close()
    if trabajo.error is not None:
        raise trabajo.error
    return trabajo.resultado


class CambioDatos(QUndoCommand):
    """Un cambio del diseño: guarda los datos de antes y de después."""

    def __init__(self, ventana, antes: dict, despues: dict, texto: str):
        super().__init__(texto)
        self.ventana, self.antes, self.despues = ventana, antes, despues

    def redo(self):
        self.ventana._poner_datos(self.despues)

    def undo(self):
        self.ventana._poner_datos(self.antes)


class VentanaPrincipal(QMainWindow):
    def __init__(self):
        super().__init__()
        self.proyecto = ProyectoRiego()
        self.proyecto.activar_base()
        self._indice_iman = (None, None)  # (archivo, IndiceIman) de las líneas de referencia del DXF
        self.dialogo_red: Optional[DialogoRed] = None
        self.dialogo_ficha: Optional[DialogoFicha] = None
        self.dialogo_subunidad: Optional[DialogoSubunidad] = None
        self.dialogo_materiales: Optional[DialogoMateriales] = None
        self.dialogo_memoria: Optional[DialogoMemoria] = None
        self.pila = QUndoStack(self)
        self._ocupado = False
        self.resize(1280, 820)

        self.lienzo = Lienzo(self)
        self.setCentralWidget(self.lienzo)
        self.lienzo.coordenadas.connect(self._mostrar_coordenadas)
        self.lienzo.menu_contextual.connect(self._menu_mapa)
        self.lienzo.doble_escape.connect(self._volver_a_seleccionar)

        self.barra_capas = BarraCapas()
        self.barra_capas.visibilidad.connect(self._visibilidad_capa)
        self.barra_capas.estilo_cambiado.connect(self._estilo_capa)
        dock = QDockWidget("Barra de capas", self)
        dock.setObjectName("capas")
        dock.setWidget(self.barra_capas)
        dock.setMinimumWidth(230)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
        self.dock_capas = dock

        self.tabla_subunidades = QTableWidget(0, 9)
        self.tabla_subunidades.setHorizontalHeaderLabels(
            ["Subunidad", "Lote", "Turno", "Área (ha)", "Caudal (m³/h)", "P válvula (m)", "Variación (%)",
             "Portalateral", "Estado"])
        self.tabla_subunidades.verticalHeader().setVisible(False)
        self.tabla_subunidades.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tabla_subunidades.horizontalHeader().setStretchLastSection(True)
        self.tabla_subunidades.itemDoubleClicked.connect(self._ir_a_subunidad)
        dock = QDockWidget("Subunidades", self)
        dock.setObjectName("subunidades")
        dock.setWidget(self.tabla_subunidades)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
        self.dock_subunidades = dock

        self.tabla_atributos = TablaAtributos()
        self.tabla_atributos.elegido.connect(self._elegir_en_tabla)
        self.tabla_atributos.abrir_lote.connect(self.editar_lote)
        dock = QDockWidget("Tabla de atributos", self)
        dock.setObjectName("atributos")
        dock.setWidget(self.tabla_atributos)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
        self.tabifyDockWidget(self.dock_subunidades, dock)
        self.dock_subunidades.raise_()
        self.dock_atributos = dock

        self.etiqueta_coordenadas = QLabel()
        self.etiqueta_escala = QLabel()
        self.etiqueta_src = QLabel()
        for etiqueta in (self.etiqueta_coordenadas, self.etiqueta_escala, self.etiqueta_src):
            self.statusBar().addPermanentWidget(etiqueta)

        self._crear_acciones()
        self._crear_herramientas()
        self._crear_barras_iconos()
        self._actualizar()

    # ------------------------------------------------------------ menús

    def _accion(self, texto, funcion, atajo=None, ayuda=None):
        accion = QAction(texto, self)
        accion.triggered.connect(funcion)
        if atajo:
            accion.setShortcut(QKeySequence(atajo))
        if ayuda:
            accion.setStatusTip(ayuda)
        return accion

    def _crear_acciones(self):
        a = self.acciones = {
            "nuevo": self._accion("&Nuevo", self.nuevo, QKeySequence.StandardKey.New),
            "abrir": self._accion("&Abrir…", self.abrir, QKeySequence.StandardKey.Open),
            "guardar": self._accion("&Guardar", self.guardar, QKeySequence.StandardKey.Save),
            "guardar_como": self._accion("Guardar &como…", self.guardar_como, "Ctrl+Shift+S"),
            "importar_mcp": self._accion("&Importar diseño del MCP…", self.importar_mcp, "Ctrl+I",
                                         "Abre el …_datos.json que escribe exportar_proyecto del servidor MCP"),
            "exportar_dxf": self._accion("Exportar a &DXF…", self.exportar_dxf, "Ctrl+E",
                                         "Lotes, laterales, portalaterales, válvulas, matriz, red y dibujo a un DXF por "
                                         "capas, en coordenadas UTM"),
            "exportar_geojson": self._accion("Exportar a &GeoJSON…", self.exportar_geojson, None,
                                             "Subunidades, laterales, válvulas y red calculada para un SIG"),
            "memoria": self._accion("&Memoria de cálculo…", self.abrir_memoria, "Ctrl+M",
                                    "Vista previa de la memoria y exportación a PDF, Word/LibreOffice (ODT) o HTML"),
            "subunidad": self._accion("Resultados de la &subunidad…", self.abrir_subunidad, "Ctrl+U",
                                      "Presiones, caudales, diámetros evaluados y laterales de una subunidad"),
            "materiales": self._accion("&Lista de materiales y costos…", self.abrir_materiales, "Ctrl+L",
                                       "Metrado del diseño con precios de una lista CSV o de la base de datos"),
            "base_datos": self._accion("&Base de datos de materiales…", self.abrir_base_datos, None,
                                       "Ver, buscar y editar la base del proyecto: tuberías, laterales con gotero, "
                                       "válvulas y equipos"),
            "biblioteca": self._accion("Bi&blioteca de bases de datos…", self.abrir_biblioteca, None,
                                       "Elegir la base de datos del proyecto, importar bases (.mdb) y la "
                                       "predeterminada de los proyectos nuevos"),
            "salir": self._accion("&Salir", self.close, QKeySequence.StandardKey.Quit),
            "ver_todo": self._accion("&Toda la extensión", self.lienzo.ver_todo, "Ctrl+Shift+F"),
            "acercar": self._accion("A&cercar", self.lienzo.acercar, QKeySequence.StandardKey.ZoomIn),
            "alejar": self._accion("A&lejar", self.lienzo.alejar, QKeySequence.StandardKey.ZoomOut),
            "red": self._accion("&Red principal y bomba…", self.abrir_red, "Ctrl+R",
                                "Une las válvulas a la matriz, dimensiona la red y calcula la bomba"),
            "configuracion": self._accion("&Configuración…", self.configuracion, None,
                                          "Base de datos del proyecto, carpeta de trabajo y grosor de las "
                                          "líneas"),
            "acerca": self._accion("&Acerca de RiegoLibre", self.acerca_de),
            "acceso_directo": self._accion("Crear acceso directo en el &escritorio", self.crear_acceso_directo, None,
                                           "Acceso directo «RiegoLibre» con el icono del programa (reemplaza el que "
                                           "haya con ese nombre)"),
            "deshacer": self._accion("&Deshacer", self.deshacer, QKeySequence.StandardKey.Undo),
            "rehacer": self._accion("&Rehacer", self.rehacer, "Ctrl+Y"),
            "goteo": self._accion("&Bloque de goteo del proyecto…", self.editar_goteo, None,
                                  "Emisor, lateral, hileras, portalateral y válvula para todos los lotes"),
            "bloque": self._accion("Bloque de goteo del &lote seleccionado…", self.editar_lote_seleccionado,
                                   "Ctrl+B", "Con una figura cerrada del dibujo seleccionada, la vuelve un "
                                   "bloque de goteo"),
            "turnos": self._accion("&Turnos de riego…", self.editar_turnos, "Ctrl+T"),
            "borrar": self._accion("&Borrar lo seleccionado", self.borrar_seleccion),
            "curvas": self._accion("Importar &curvas de nivel (DXF)…", self.importar_curvas, None,
                                   "Lee las curvas de nivel de un plano de CAD y arma el DEM del terreno"),
            "dibujo": self._accion("Importar &lotes y líneas (DXF)…", self.importar_dibujo, None,
                                   "Lee lotes (polilíneas cerradas) y líneas de referencia (caminos, canales…) de "
                                   "un plano de CAD"),
            "quitar_dibujo": self._accion("Quitar las líneas de &referencia", self.quitar_dibujo, None,
                                          "Borra las líneas importadas del DXF (los lotes importados quedan)"),
            "quitar_terreno": self._accion("&Quitar el terreno (llano)", self.quitar_terreno, None,
                                           "El terreno vuelve a ser llano: se borran el DEM y las curvas"),
            "satelital": self._accion("Imagen &satelital…", self.imagen_satelital, None,
                                      "Descarga una imagen satelital de la zona y la deja de fondo del diseño"),
            "imagen_propia": self._accion("Cargar imagen &propia (con archivo de mundo)…", self.imagen_propia, None,
                                          "Una foto aérea o de dron JPG/PNG ubicada en UTM con su .jgw o .pgw"),
            "quitar_imagen": self._accion("Quitar la &imagen de fondo", self.quitar_imagen, None,
                                          "Borra la imagen satelital (o propia) del proyecto"),
        }
        a["rehacer"].setShortcuts([QKeySequence("Ctrl+Y"), QKeySequence("Ctrl+Shift+Z")])
        a["borrar"].setShortcut(QKeySequence(QKeySequence.StandardKey.Delete))
        a["borrar"].setShortcutContext(Qt.ShortcutContext.WidgetShortcut)  # Supr lo atiende el mapa
        self.pila.indexChanged.connect(lambda _=None: self._estado_deshacer())
        menu = self.menuBar().addMenu("&Proyecto")
        for clave in ("nuevo", "abrir", "guardar", "guardar_como", None, "importar_mcp"):
            menu.addSeparator() if clave is None else menu.addAction(a[clave])
        exportar = menu.addMenu("&Exportar")
        exportar.addAction(a["exportar_dxf"])
        exportar.addAction(a["exportar_geojson"])
        menu.addSeparator()
        menu.addAction(a["salir"])
        menu = self.menuBar().addMenu("&Editar")
        for clave in ("deshacer", "rehacer", None, "borrar", None, "bloque", "goteo", "turnos"):
            menu.addSeparator() if clave is None else menu.addAction(a[clave])
        self.menu_dibujo = self.menuBar().addMenu("&Dibujo")
        menu = self.menuBar().addMenu("&Terreno")
        for clave in ("curvas", "dibujo", "satelital", "imagen_propia", None, "quitar_terreno", "quitar_dibujo",
                      "quitar_imagen"):
            menu.addSeparator() if clave is None else menu.addAction(a[clave])
        menu = self.menuBar().addMenu("&Ver")
        for clave in ("ver_todo", "acercar", "alejar"):
            menu.addAction(a[clave])
        menu.addSeparator()
        menu.addAction(self.dock_capas.toggleViewAction())
        menu.addAction(self.dock_subunidades.toggleViewAction())
        menu.addAction(self.dock_atributos.toggleViewAction())
        temas = menu.addMenu("T&ema")
        grupo = QActionGroup(self)
        for nombre, texto in TEMAS.items():
            accion = temas.addAction(texto)
            accion.setCheckable(True)
            accion.setChecked(nombre == tema_actual())
            accion.triggered.connect(lambda _=False, n=nombre: self.cambiar_tema(n))
            grupo.addAction(accion)
        menu = self.menuBar().addMenu("&Red y bomba")
        menu.addAction(a["red"])
        menu = self.menuBar().addMenu("&Informes")
        for clave in ("subunidad", "materiales", "memoria"):
            menu.addAction(a[clave])
        menu = self.menuBar().addMenu("&Configuración")
        menu.addAction(a["configuracion"])
        menu.addAction(a["base_datos"])
        menu.addAction(a["biblioteca"])
        menu = self.menuBar().addMenu("A&yuda")
        if sys.platform == "win32":
            menu.addAction(a["acceso_directo"])
        menu.addAction(a["acerca"])

        self._estado_deshacer()

    def _crear_barras_iconos(self):
        """Barra de iconos arriba, como la de IRRICAD (proyecto, edición, riego, diseño, terreno, zooms) y, en una
        segunda fila, la barra de propiedades (capa, color, grosor, tipo de línea) y las figuras del dibujo libre."""
        a, h = self.acciones, self.acciones_herramientas
        barra = QToolBar("Barra de iconos", self)
        barra.setObjectName("herramientas")
        barra.setMovable(False)
        barra.setIconSize(QSize(24, 24))
        barra.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        for accion in (a["nuevo"], a["abrir"], a["guardar"], None, a["deshacer"], a["rehacer"], a["borrar"], None,
                       a["importar_mcp"], a["materiales"], a["memoria"], None, h["lote"], a["bloque"], h["fuente"], h["matriz"], None,
                       a["turnos"], a["red"], None, a["curvas"], a["dibujo"], a["satelital"], None, h["seleccion"],
                       h["info"], a["ver_todo"], a["acercar"], a["alejar"], None, a["configuracion"]):
            barra.addSeparator() if accion is None else barra.addAction(accion)
        self.addToolBar(barra)
        self.barra_iconos = barra

        self.addToolBarBreak()
        self.barra_propiedades = BarraPropiedades(self.barra_capas, self)
        self.barra_propiedades.setIconSize(QSize(24, 24))
        self.barra_propiedades.addSeparator()
        for clase, _, _ in herramientas_dibujo.HERRAMIENTAS_DIBUJO:
            self.barra_propiedades.addAction(h[clase.nombre])
        self.addToolBar(self.barra_propiedades)
        self._poner_iconos()

    def _poner_iconos(self):
        """Iconos de las acciones y estilo de las barras en el tema actual (se repite al cambiar de tema)."""
        for clave, nombre in ICONOS_ACCIONES.items():
            self.acciones[clave].setIcon(iconos.icono(nombre))
        for nombre, accion in self.acciones_herramientas.items():
            accion.setIcon(iconos.icono(nombre))
        p = paleta()
        hoja = (f"QToolBar {{ spacing: 1px; border: none; }} "
                f"QToolBar QToolButton {{ border: 1px solid transparent; padding: 2px; min-height: 0px; }} "
                f"QToolBar QToolButton:hover {{ background-color: {p['superficie']}; border-color: {p['borde']}; "
                f"color: {p['texto']}; }} "
                f"QToolBar QToolButton:checked {{ background-color: {p['superficie']}; border-color: {p['texto']}; }} "
                f"QToolBar QToolButton:pressed {{ background-color: {p['borde']}; }}")
        for barra in (self.barra_iconos, self.barra_propiedades, self.barra_dibujo):
            barra.setStyleSheet(hoja)
        self.barra_propiedades.refrescar()

    def cambiar_tema(self, nombre: str):
        aplicar_tema(QApplication.instance(), nombre)
        self._poner_iconos()
        if self.dialogo_subunidad is not None:  # el gráfico de matplotlib no sigue a la hoja de estilo
            self.dialogo_subunidad.actualizar()

    def _crear_herramientas(self):
        """Barra vertical de dibujo a la izquierda, como en IRRICAD; una herramienta activa a la vez."""
        textos = {"seleccion": ("Seleccionar", "Seleccionar y editar lotes, tramos de matriz y la fuente"),
                  "lote": ("Lote", "Dibujar un lote (área de riego): clics en sus vértices. Con una figura "
                           "cerrada del dibujo seleccionada, ofrece volverla bloque de goteo"),
                  "fuente": ("Fuente de agua", "Ubicar la fuente de agua (bomba y cabezal); reemplaza la anterior"),
                  "matriz": ("Tubería matriz", "Dibujar la tubería matriz desde la fuente"),
                  "info": ("Información", "Información del objeto: clic en un lote, válvula, tramo o fuente")}
        barra = QToolBar("Dibujo", self)
        barra.setObjectName("dibujo")
        barra.setMovable(False)
        barra.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        barra.setIconSize(QSize(20, 20))
        grupo = QActionGroup(self)
        self.herramientas = {}
        self.acciones_herramientas = {}
        for clase in herramientas.HERRAMIENTAS:
            herramienta = clase(self.lienzo, self)
            texto, ayuda = textos[clase.nombre]
            accion = QAction(texto, self)
            accion.setCheckable(True)
            accion.setToolTip(ayuda)
            accion.setStatusTip(ayuda)
            accion.triggered.connect(lambda _=False, n=clase.nombre: self.usar_herramienta(n))
            grupo.addAction(accion)
            barra.addAction(accion)
            self.menu_dibujo.addAction(accion)
            self.herramientas[clase.nombre] = herramienta
            self.acciones_herramientas[clase.nombre] = accion
        self._crear_boton_dibujo(barra, grupo)
        for nombre, accion in self.acciones_herramientas.items():  # antes de medir el ancho de los botones
            accion.setIcon(iconos.icono(nombre))
        self.addToolBar(Qt.ToolBarArea.LeftToolBarArea, barra)
        botones = [b for b in (barra.widgetForAction(a) for a in self.acciones_herramientas.values()) if b is not None]
        botones.append(self.boton_dibujo)
        for boton in botones:
            boton.setStyleSheet("text-align: left; padding-left: 8px;")
        ancho = max(b.sizeHint().width() for b in botones)
        figura = self.boton_dibujo.defaultAction()
        for accion in self.boton_dibujo.menu().actions():  # que quepa la figura de nombre más largo
            self.boton_dibujo.setDefaultAction(accion)
            ancho = max(ancho, self.boton_dibujo.sizeHint().width())
        self.boton_dibujo.setDefaultAction(figura)
        for boton in botones:  # todos del mismo ancho, alineados a la izquierda
            boton.setFixedWidth(ancho)
        self.barra_dibujo = barra
        self.usar_herramienta("seleccion")

    def _crear_boton_dibujo(self, barra, grupo):
        """Botón desplegable del dibujo libre (capa DIBUJO), como la barra «Draw» de IRRICAD: muestra la última
        figura elegida; la flecha abre la lista (polilínea, línea, polígono, rectángulo, circunferencia, arco)."""
        menu = QMenu(self)
        self.menu_dibujo.addSeparator()
        submenu = self.menu_dibujo.addMenu("Dibujo libre (capa DIBUJO)")
        boton = QToolButton(self)
        boton.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        boton.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        boton.setIconSize(QSize(20, 20))
        boton.setMenu(menu)
        for clase, texto, ayuda in herramientas_dibujo.HERRAMIENTAS_DIBUJO:
            accion = QAction(texto, self)
            accion.setCheckable(True)
            accion.setToolTip(ayuda + " (la flecha muestra las demás figuras)")
            accion.setStatusTip(ayuda)
            accion.triggered.connect(lambda _=False, n=clase.nombre: self.usar_herramienta(n))
            grupo.addAction(accion)
            menu.addAction(accion)
            submenu.addAction(accion)
            self.herramientas[clase.nombre] = clase(self.lienzo, self)
            self.acciones_herramientas[clase.nombre] = accion
            if boton.defaultAction() is None:
                boton.setDefaultAction(accion)
        barra.addSeparator()
        barra.addWidget(boton)
        self.boton_dibujo = boton

    def usar_herramienta(self, nombre: str):
        if nombre == "lote" and edicion.es_contorno(self.proyecto.datos, self.seleccion):
            # como el «Tape Irrigation Block» de IRRICAD con algo seleccionado: ofrece usar esa figura
            if self.bloque_desde_dibujo(self.seleccion[1]):
                return  # ya volvió a Seleccionar (o espera los dos clics de la dirección)
        self.acciones_herramientas[nombre].setChecked(True)
        if nombre.startswith("dibujo_"):
            self.boton_dibujo.setDefaultAction(self.acciones_herramientas[nombre])
        self.lienzo.fijar_herramienta(self.herramientas[nombre])
        self.lienzo.setFocus()

    def _volver_a_seleccionar(self):
        """Esc dos veces seguidas en el mapa: a la herramienta Seleccionar, venga de la herramienta que venga."""
        if not self._ocupado and self.lienzo.herramienta is not self.herramientas["seleccion"]:
            self.usar_herramienta("seleccion")

    @property
    def seleccion(self):
        return self.herramientas["seleccion"].seleccion if hasattr(self, "herramientas") else None

    def _estado_deshacer(self):
        try:
            self.pila.index()
        except RuntimeError:  # la ventana se está cerrando
            return
        a = self.acciones
        a["deshacer"].setEnabled(self.pila.canUndo())
        a["rehacer"].setEnabled(self.pila.canRedo())
        a["deshacer"].setText("&Deshacer: " + self.pila.undoText() if self.pila.canUndo() else "&Deshacer")
        a["rehacer"].setText("&Rehacer: " + self.pila.redoText() if self.pila.canRedo() else "&Rehacer")

    # ------------------------------------------------------------ editor (lo usan las herramientas)

    def datos(self) -> dict:
        return self.proyecto.datos

    def mensaje(self, texto: str):
        self.statusBar().showMessage(texto)

    def aplicar(self, datos: dict, texto: str):
        """Guarda los datos nuevos del diseño con deshacer y vuelve a calcular lo que cambió."""
        if self._ocupado or datos == self.proyecto.datos:
            return
        self.pila.push(CambioDatos(self, copy.deepcopy(self.proyecto.datos), copy.deepcopy(datos), texto))

    def _poner_datos(self, datos: dict, forzar: bool = False):
        """Pone los datos y vuelve a calcular (con `forzar`, todos los lotes: cambió la base de materiales)."""
        p = self.proyecto
        habia_red = p.red is not None or bool(p.error_red)
        p.datos = copy.deepcopy(datos)
        self._ocupado = True
        self.lienzo.setEnabled(False)
        try:
            try:
                en_segundo_plano(self, "Calculando los lotes…", lambda: p.disenar(forzar=forzar))
            except ValueError as error:  # nombres repetidos u otro dato que impide todo el cálculo
                p.errores.append(str(error))
            if habia_red and p.subunidades:
                try:
                    p.calcular_red()
                except ValueError:
                    pass  # queda en p.error_red y se ve en la ventana de la red
        finally:
            self._ocupado = False
            self.lienzo.setEnabled(True)
            self.lienzo.setFocus()
        self._actualizar(conservar_vista=True)
        if self.dialogo_red is not None:
            self.dialogo_red.mostrar()
        self._marcar(True)
        if p.errores:
            self.statusBar().showMessage("Lotes con errores: " + " | ".join(p.errores), 15000)
        elif habia_red and p.error_red:
            self.statusBar().showMessage(f"Red principal: {p.error_red}", 15000)

    def deshacer(self):
        if not self._ocupado:
            self.pila.undo()

    def rehacer(self):
        if not self._ocupado:
            self.pila.redo()

    def seleccion_cambiada(self, objeto):
        self.tabla_atributos.marcar(objeto)
        self._estado_bloque()

    def _estado_bloque(self):
        """«Bloque de goteo» vale para un lote o para una figura cerrada del dibujo (la vuelve bloque)."""
        objeto = self.seleccion
        self.acciones["bloque"].setEnabled(bool(objeto and objeto[0] == "lote")
                                           or edicion.es_contorno(self.proyecto.datos, objeto))

    def _elegir_en_tabla(self, objeto):
        self.seleccionar_objeto(objeto)
        self.acercar_a_objeto(objeto)

    def seleccionar_objeto(self, objeto):
        """Pasa a la herramienta Seleccionar con ese objeto (None: sin selección)."""
        self.usar_herramienta("seleccion")
        self.herramientas["seleccion"].seleccionar(objeto)

    def aplicar_cambio(self, funcion, *args, texto=""):
        """Un cambio de `edicion` pedido desde un menú; el error (ValueError) va a la barra de estado."""
        try:
            datos = funcion(self.proyecto.datos, *args)
        except ValueError as error:
            self.mensaje(str(error))
            return
        if funcion is edicion.borrar:
            self.herramientas["seleccion"].seleccionar(None)
        self.aplicar(datos, texto)

    def _menu_mapa(self, x, y, posicion):
        """Clic derecho en el mapa: el menú de `menu_mapa` (como el de IRRICAD)."""
        if not self._ocupado:
            armar_menu(self, x, y).exec(posicion)

    def acercar_a_objeto(self, objeto):
        if objeto is None:
            return
        puntos = [p for anillo in edicion.vertices(self.proyecto.datos, objeto) for p in anillo]
        if puntos:
            xs, ys = [p[0] for p in puntos], [p[1] for p in puntos]
            a, b = self.lienzo.a_escena(min(xs), max(ys)), self.lienzo.a_escena(max(xs), min(ys))
            self.lienzo.fitInView(QRectF(a, b).adjusted(-20, -20, 20, 20), Qt.AspectRatioMode.KeepAspectRatio)
            self._mostrar_escala()

    def mostrar_ficha(self, x, y, tolerancia):
        ficha = fichas.ficha_en(self.proyecto, (x, y), tolerancia)
        if ficha is None:
            self.mensaje("No hay ningún objeto en ese punto.")
            return
        if self.dialogo_ficha is None:
            self.dialogo_ficha = DialogoFicha(self)
        self.dialogo_ficha.mostrar(ficha)
        self.dialogo_ficha.show()
        self.dialogo_ficha.raise_()

    def _dialogo_bloque(self, indice):
        try:
            return DialogoBloque(self.proyecto.datos, indice, parent=self)
        except Exception as error:  # la base de datos de materiales puede faltar o estar dañada
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo abrir el bloque de goteo:\n{error}")
            return None

    def editar_lote(self, indice: int, base: Optional[dict] = None, texto: Optional[str] = None):
        """Cuadro del bloque de goteo del lote (también al terminar de dibujarlo). `base`: los datos sobre los que se
        abre (por omisión, los del proyecto; al crear el bloque desde el dibujo, los que ya traen el lote nuevo):
        si se cancela no cambia nada."""
        base = self.proyecto.datos if base is None else base
        if not 0 <= indice < len(base.get("lotes", [])):
            return
        try:
            dialogo = DialogoBloque(base, indice, parent=self)
        except Exception as error:  # la base de datos de materiales puede faltar o estar dañada
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo abrir el bloque de goteo:\n{error}")
            return
        if dialogo.exec() != QDialog.DialogCode.Accepted:
            return
        self.aplicar_bloque(indice, *dialogo.cambios(), base=base, texto=texto,
                            direccion_en_mapa=dialogo.direccion_en_mapa)

    def aplicar_bloque(self, indice, goteo: dict, lote: dict, base: Optional[dict] = None,
                       texto: Optional[str] = None, direccion_en_mapa: bool = False):
        base = self.proyecto.datos if base is None else base
        try:
            nuevos = edicion.cambiar_lote(edicion.cambiar_goteo(base, goteo), indice, lote)
        except ValueError as error:
            QMessageBox.warning(self, "RiegoLibre", str(error))
            return
        texto = texto or f"Bloque de goteo de «{nuevos['lotes'][indice]['nombre']}»"
        if direccion_en_mapa:
            self.pedir_direccion(nuevos, indice, texto)
        else:
            self.aplicar(nuevos, texto)

    def pedir_direccion(self, nuevos: dict, indice: int, texto: str):
        """Dos clics en el mapa dan la dirección de los laterales del lote; luego se aplica todo el bloque en un solo
        paso de deshacer. Con Esc (u otra herramienta) se aplica igual, con la dirección que tenía."""

        def al_terminar(azimut):
            self.usar_herramienta("seleccion")
            datos = nuevos
            if azimut is not None:
                datos = edicion.cambiar_lote(nuevos, indice, {"azimut_laterales_deg": azimut})
            self.aplicar(datos, texto)
            if azimut is None:
                self.mensaje("Dirección de los laterales sin cambiar.")
            else:
                self.mensaje(f"Dirección de los laterales: azimut {azimut:.1f}°.")

        self.lienzo.fijar_herramienta(herramientas.HerramientaDireccion(self.lienzo, self, al_terminar))
        self.lienzo.setFocus()

    def bloque_desde_dibujo(self, i: int, preguntar: bool = True) -> bool:
        """La figura cerrada i del dibujo pasa a ser un lote con su bloque de goteo (aviso de IRRICAD «Create
        block / block entities from selected items. Continue?»). False si no se hizo."""
        datos = self.proyecto.datos
        if not edicion.es_contorno(datos, ("dibujo", i)):
            self.mensaje("Solo una figura cerrada del dibujo (rectángulo, polígono, circunferencia o polilínea "
                         "cerrada) puede ser un bloque de goteo.")
            return False
        if preguntar:
            respuesta = QMessageBox.question(
                self, "RiegoLibre", f"¿Crear el bloque de goteo a partir del objeto seleccionado "
                f"({edicion.nombre_objeto(datos, ('dibujo', i))})?")
            if respuesta != QMessageBox.StandardButton.Yes:
                return False
        try:
            base = edicion.bloque_desde_dibujo(datos, i)
        except ValueError as error:
            QMessageBox.warning(self, "RiegoLibre", str(error))
            return False
        self.seleccionar_objeto(None)
        indice = len(base["lotes"]) - 1
        self.editar_lote(indice, base=base, texto=f"Bloque de goteo «{base['lotes'][indice]['nombre']}» desde el dibujo")
        return True

    def editar_lote_seleccionado(self):
        if self.seleccion and self.seleccion[0] == "lote":
            self.editar_lote(self.seleccion[1])
        elif edicion.es_contorno(self.proyecto.datos, self.seleccion):
            self.bloque_desde_dibujo(self.seleccion[1])

    def editar_goteo(self):
        dialogo = self._dialogo_bloque(None)
        if dialogo is not None and dialogo.exec() == QDialog.DialogCode.Accepted:
            goteo, _ = dialogo.cambios()
            self.aplicar(edicion.cambiar_goteo(self.proyecto.datos, goteo), "Bloque de goteo del proyecto")

    def editar_turnos(self):
        dialogo = DialogoTurnos(self.proyecto.datos, self)
        if dialogo.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            nuevos = edicion.fijar_turnos(self.proyecto.datos, dialogo.caja_turnos.value(), dialogo.turnos_fijos())
        except ValueError as error:
            QMessageBox.warning(self, "RiegoLibre", str(error))
            return
        self.aplicar(nuevos, "Turnos de riego")

    def borrar_seleccion(self):
        seleccion = self.herramientas["seleccion"]
        if seleccion.seleccion is None:
            return
        objeto = seleccion.seleccion
        texto = "Borrar " + edicion.nombre_objeto(self.proyecto.datos, objeto)
        seleccion.seleccionar(None)
        self.aplicar(edicion.borrar(self.proyecto.datos, objeto), texto)

    # ------------------------------------------------------------ estado

    def _actualizar(self, conservar_vista=False):
        """Redibuja mapa, capas y tabla de subunidades con el proyecto actual."""
        p = self.proyecto
        ruta = os.path.basename(p.ruta) if p.ruta else "sin guardar"
        self.setWindowTitle(f"RiegoLibre — {p.nombre} ({ruta})[*]")
        dibujar_proyecto(self.lienzo, p, conservar_vista)
        self.barra_capas.cargar(p.estilos_capas, self.lienzo.diametros, self.lienzo.texto_imagen)
        self.acciones["quitar_imagen"].setEnabled(bool(p.datos.get("imagen")))
        self.acciones["quitar_dibujo"].setEnabled(bool(p.datos.get("dibujo_cad")))
        self._llenar_subunidades()
        self.tabla_atributos.cargar(p.datos)
        self.tabla_atributos.marcar(self.seleccion)
        self._estado_bloque()
        self.etiqueta_src.setText(f"EPSG:{p.epsg}" if p.epsg else "SRC sin definir")
        self.acciones["red"].setEnabled(bool(p.subunidades))
        for clave in ("memoria", "subunidad", "materiales"):
            self.acciones[clave].setEnabled(bool(p.subunidades))
        self._refrescar_informes()
        self._mostrar_escala()
        if p.errores:
            self.statusBar().showMessage("Lotes con errores: " + " | ".join(p.errores), 15000)

    def _llenar_subunidades(self):
        subunidades = self.proyecto.subunidades
        self.tabla_subunidades.setRowCount(len(subunidades))
        for i, s in enumerate(subunidades):
            r = s.resumen()
            valores = [r["nombre"], r["lote"], r["turno"], r["area_ha"], r["caudal_m3h"], r["presion_valvula_m"],
                       r["variacion_caudal_pct"], r["portalateral"],
                       "Cumple" if r["cumple"] else "No cumple: " + "; ".join(r["motivos"])]
            for j, valor in enumerate(valores):
                item = QTableWidgetItem(f"{valor:.2f}" if isinstance(valor, float) else str(valor))
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if isinstance(valor, (int, float)):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if j == len(valores) - 1:
                    item.setForeground(QColor(VERDE if r["cumple"] else ROJO))
                self.tabla_subunidades.setItem(i, j, item)

    def _visibilidad_capa(self, nombre, visible):
        self.lienzo.mostrar_capa(nombre, visible)
        self._marcar(True)

    def _estilo_capa(self, _nombre):
        self._actualizar(conservar_vista=True)
        self._marcar(True)

    def _ir_a_subunidad(self, item):
        s = self.proyecto.subunidades[item.row()]
        self.abrir_subunidad(s.nombre)
        xs = [p[0] for a in s.anillos for p in a]
        ys = [p[1] for a in s.anillos for p in a]
        a, b = self.lienzo.a_escena(min(xs), max(ys)), self.lienzo.a_escena(max(xs), min(ys))
        self.lienzo.fitInView(QRectF(a, b).adjusted(-20, -20, 20, 20), Qt.AspectRatioMode.KeepAspectRatio)
        self._mostrar_escala()

    def _mostrar_coordenadas(self, x, y):
        self.etiqueta_coordenadas.setText(f"E {x:,.2f}   N {y:,.2f}".replace(",", " "))
        self._mostrar_escala()

    def _mostrar_escala(self):
        metros = self.lienzo.metros_por_pixel()
        if metros:
            escala = metros * self.lienzo.logicalDpiX() / 0.0254
            self.etiqueta_escala.setText(f"Escala 1:{escala:,.0f}".replace(",", " "))

    def _marcar(self, modificado=True):
        self.setWindowModified(modificado)

    # ------------------------------------------------------------ proyecto

    def _seguir_sin_guardar(self) -> bool:
        if not self.isWindowModified():
            return True
        respuesta = QMessageBox.question(
            self, "RiegoLibre", f"El proyecto «{self.proyecto.nombre}» tiene cambios sin guardar. ¿Guardarlos?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel)
        if respuesta == QMessageBox.StandardButton.Save:
            return self.guardar()
        return respuesta == QMessageBox.StandardButton.Discard

    def _cambiar_proyecto(self, proyecto: ProyectoRiego, modificado: bool):
        if self.dialogo_red is not None:
            self.dialogo_red.close()
            self.dialogo_red = None
        if self.dialogo_ficha is not None:
            self.dialogo_ficha.close()
        self._cerrar_informes()
        self.proyecto.cerrar()
        self.proyecto = proyecto
        self.proyecto.activar_base()
        self.pila.clear()
        self.usar_herramienta("seleccion")
        self.herramientas["seleccion"].seleccionar(None)
        self._actualizar()
        self._marcar(modificado)

    def nuevo(self, valores: Optional[dict] = None):
        """Proyecto desde cero: pide nombre, zona UTM, terreno y el punto donde empezar a dibujar."""
        from .estilo import ajustes
        if not self._seguir_sin_guardar():
            return
        if valores is None:
            dialogo = DialogoNuevo(self)
            guardado = ajustes()
            dialogo.caja_epsg.setValue(int(guardado.value("epsg", dialogo.caja_epsg.value())))
            if dialogo.exec() != QDialog.DialogCode.Accepted:
                return
            valores = dialogo.valores()
            guardado.setValue("epsg", valores["epsg"])
        proyecto = ProyectoRiego.nuevo(**valores)
        aplicar_grosores(proyecto.estilos_capas, grosores_predeterminados())
        self._cambiar_proyecto(proyecto, False)
        self.usar_herramienta("lote")

    def abrir(self, ruta=None):
        if not self._seguir_sin_guardar():
            return
        if not ruta:
            ruta, _ = QFileDialog.getOpenFileName(self, "Abrir proyecto", self._carpeta(), FILTRO_PROYECTO)
            if not ruta:
                return
        try:
            proyecto = en_segundo_plano(self, "Abriendo el proyecto y calculando los lotes…", lambda: archivo.abrir(ruta))
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo abrir el proyecto:\n{error}")
            return
        self._cambiar_proyecto(proyecto, False)
        self._recordar_carpeta(ruta)
        if proyecto.error_red:
            self.statusBar().showMessage(f"Red principal: {proyecto.error_red}", 15000)

    def importar_mcp(self, ruta=None):
        if not self._seguir_sin_guardar():
            return
        if not ruta:
            ruta, _ = QFileDialog.getOpenFileName(self, "Importar diseño del servidor MCP", self._carpeta(), FILTRO_MCP)
            if not ruta:
                return
        try:
            proyecto = en_segundo_plano(self, "Trazando y calculando los lotes…",
                                        lambda: ProyectoRiego.importar_mcp(ruta))
        except Exception as error:  # el diseño puede venir con cualquier dato malo
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo importar el diseño:\n{error}")
            return
        aplicar_grosores(proyecto.estilos_capas, grosores_predeterminados())
        self._cambiar_proyecto(proyecto, True)
        self._recordar_carpeta(ruta)
        cumplen = sum(1 for s in proyecto.subunidades if not s.motivos)
        self.statusBar().showMessage(
            f"Diseño importado: {len(proyecto.subunidades)} subunidades ({cumplen} cumplen), "
            f"{proyecto.turnos} turno(s). Siga con «Red principal y bomba».", 15000)

    def guardar(self) -> bool:
        if not self.proyecto.ruta:
            return self.guardar_como()
        return self._guardar_en(self.proyecto.ruta)

    def guardar_como(self) -> bool:
        sugerido = self.proyecto.ruta or os.path.join(self._carpeta(), self.proyecto.nombre + archivo.EXTENSION)
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar proyecto", sugerido, FILTRO_PROYECTO)
        if not ruta:
            return False
        if not ruta.lower().endswith(archivo.EXTENSION):
            ruta += archivo.EXTENSION
        return self._guardar_en(ruta)

    def _guardar_en(self, ruta) -> bool:
        try:
            archivo.guardar(self.proyecto, ruta)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo guardar:\n{error}")
            return False
        self._recordar_carpeta(ruta)
        self._marcar(False)
        self.setWindowTitle(f"RiegoLibre — {self.proyecto.nombre} ({os.path.basename(ruta)})[*]")
        self.statusBar().showMessage(f"Guardado en {ruta}", 8000)
        return True

    def importar_curvas(self, ruta=None):
        """Curvas de nivel de un DXF: elegir las capas, generar el DEM y dejarlo como terreno del proyecto."""
        if self._ocupado:
            return
        if not ruta:
            ruta, _ = QFileDialog.getOpenFileName(self, "Importar curvas de nivel", self._carpeta(), FILTRO_DXF)
            if not ruta:
                return
        try:
            from . import topografia
            contenido = en_segundo_plano(self, "Leyendo el DXF…", lambda: topografia.leer_dxf(ruta))
        except ImportError as error:
            QMessageBox.warning(self, "RiegoLibre", FALTAN_LIBRERIAS.format(error.name or error))
            return
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo leer el DXF:\n{error}")
            return
        self._recordar_carpeta(ruta)
        dialogo = DialogoCurvas(ruta, contenido, self.proyecto.extension(), self)
        if dialogo.exec() != QDialog.DialogCode.Accepted:
            return
        valores = dialogo.valores()

        def generar():
            resultado = topografia.generar_dem(ruta, **valores)
            return resultado, topografia.curvas_a_bytes(resultado.curvas)

        try:
            resultado, curvas = en_segundo_plano(self, "Generando el DEM de las curvas de nivel…", generar)
        except ImportError as error:
            QMessageBox.warning(self, "RiegoLibre", FALTAN_LIBRERIAS.format(error.name or error))
            return
        except (ValueError, OSError, MemoryError) as error:
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo generar el DEM:\n{error}")
            return
        descripcion = {"origen": os.path.basename(ruta), "capas": valores["capas_curvas"],
                       "celda_m": valores["paso_m"], "distancia_max_m": valores["distancia_max_m"]}
        habia_lotes = bool(self.proyecto.datos.get("lotes"))
        self.aplicar(self.proyecto.datos_con_curvas(resultado.rejilla, curvas, descripcion), "Curvas de nivel")
        if not habia_lotes:
            self.lienzo.ver_todo()
        texto = (f"Curvas de nivel: {len(resultado.curvas)} curvas, cotas {resultado.cota_min:.2f} a "
                 f"{resultado.cota_max:.2f} m; DEM de {resultado.columnas} × {resultado.filas} celdas de "
                 f"{resultado.paso_m:g} m ({resultado.cobertura:.0%} con cota).")
        self.statusBar().showMessage(" ".join([texto] + resultado.avisos), 20000)

    def importar_dibujo(self, ruta=None):
        """Lotes y líneas de referencia de un DXF: elegir qué hacer con cada capa y agregarlos al proyecto (un solo
        paso de deshacer). Las líneas se suman a las ya importadas."""
        if self._ocupado:
            return
        if not ruta:
            ruta, _ = QFileDialog.getOpenFileName(self, "Importar lotes y líneas", self._carpeta(), FILTRO_DXF)
            if not ruta:
                return
        try:
            from . import dibujo_cad
            contenido = en_segundo_plano(self, "Leyendo el DXF…", lambda: dibujo_cad.leer_dibujo(ruta))
        except ImportError as error:
            QMessageBox.warning(self, "RiegoLibre", FALTAN_LIBRERIAS.format(error.name or error))
            return
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo leer el DXF:\n{error}")
            return
        self._recordar_carpeta(ruta)
        dialogo = DialogoDibujo(ruta, contenido, self.proyecto.extension(), self)
        if dialogo.exec() != QDialog.DialogCode.Accepted:
            return
        valores = dialogo.valores()
        try:
            resultado = en_segundo_plano(self, "Importando el DXF…",
                                         lambda: dibujo_cad.importar_dibujo(ruta, **valores))
        except (ValueError, OSError, MemoryError) as error:
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo importar el DXF:\n{error}")
            return
        if not resultado.lotes and not resultado.lineas:
            QMessageBox.warning(self, "RiegoLibre", "No se importó nada.\n" + "\n".join(resultado.avisos))
            return
        habia = bool(self.proyecto.extension())
        anterior = self.proyecto.datos.get("dibujo_cad") or {}
        lineas = self.proyecto.dibujo + resultado.lineas
        origenes = list(anterior.get("origenes", []))
        if resultado.lineas and os.path.basename(ruta) not in origenes:
            origenes.append(os.path.basename(ruta))
        capas = list(anterior.get("capas", []))
        capas += [c for c in valores["capas_lineas"] if c not in capas]
        if resultado.lineas:
            self.proyecto.estilos_capas["DIBUJO_CAD"]["visible"] = True  # lo recién importado se ve
        datos = self.proyecto.datos_con_dibujo(lineas, {"origenes": origenes, "capas": capas}, resultado.lotes)
        self.aplicar(datos, "Importar lotes y líneas del DXF")
        if not habia:
            self.lienzo.ver_todo()
        partes = []
        if resultado.lotes:
            partes.append(f"{len(resultado.lotes)} lote{'s' if len(resultado.lotes) != 1 else ''}")
        if resultado.lineas:
            partes.append(f"{len(resultado.lineas)} línea{'s' if len(resultado.lineas) != 1 else ''} de referencia")
        texto = f"Importado de {os.path.basename(ruta)}: " + " y ".join(partes) + "."
        self.statusBar().showMessage(" ".join([texto] + resultado.avisos), 20000)

    def quitar_dibujo(self):
        if self._ocupado or not self.proyecto.datos.get("dibujo_cad"):
            return
        self.aplicar(self.proyecto.datos_con_dibujo([], {}), "Quitar las líneas de referencia")

    def iman_extra(self, p, tolerancia):
        """Vértices y tramos de las líneas de referencia cerca de p, para el imán de las herramientas."""
        nombre = (self.proyecto.datos.get("dibujo_cad") or {}).get("archivo")
        if not nombre or not self.proyecto.dibujo:
            return [], []
        if self._indice_iman[0] != nombre:
            from .dibujo_cad import IndiceIman
            self._indice_iman = (nombre, IndiceIman(self.proyecto.dibujo))
        return self._indice_iman[1].cerca(p, tolerancia)

    def quitar_terreno(self):
        if self._ocupado or not self.proyecto.datos.get("terreno"):
            return
        datos = copy.deepcopy(self.proyecto.datos)
        del datos["terreno"]
        self.aplicar(datos, "Quitar el terreno")

    # ------------------------------------------------------------ imagen de fondo

    def _zona_utm(self):
        """(zona, sur) del proyecto; None (con aviso) si su EPSG no es UTM WGS 84."""
        zona = edicion.zona_de_epsg(self.proyecto.epsg) if self.proyecto.epsg else None
        if zona is None:
            QMessageBox.warning(self, "RiegoLibre", "El proyecto necesita una zona UTM WGS 84 (EPSG 326xx o 327xx) "
                                "para ubicar la imagen satelital.")
        return zona

    def _poner_imagen(self, contenido: bytes, descripcion: dict, extension: str, texto: str):
        habia = bool(self.proyecto.extension())
        self.proyecto.estilos_capas["IMAGEN_SATELITAL"]["visible"] = True  # una imagen nueva se muestra
        self.aplicar(self.proyecto.datos_con_imagen(contenido, descripcion, extension), texto)
        if not habia:
            self.lienzo.ver_todo()

    def imagen_satelital(self):
        """Descarga la imagen de la zona del proyecto y la guarda dentro del proyecto, de fondo."""
        from . import satelital
        from .dialogo_satelital import codificar_jpeg, decodificar

        if self._ocupado:
            return
        zona = self._zona_utm()
        if zona is None:
            return
        extension = self.proyecto.extension()
        if extension is None:
            QMessageBox.warning(self, "RiegoLibre", "Dibuje o importe primero los lotes (o las curvas de nivel): la "
                                "imagen se descarga alrededor de ellos.")
            return
        dialogo = DialogoSatelital(extension, *zona, self)
        if dialogo.exec() != QDialog.DialogCode.Accepted:
            return
        valores = dialogo.valores()

        def descargar(avance):
            imagen = satelital.descargar_imagen(valores["fuente"], valores["zona_utm"], valores["resolucion_m"],
                                                *zona, decodificar, avance)
            avance(0.97, "Comprimiendo la imagen…")
            return imagen, codificar_jpeg(imagen.pixeles)

        try:
            imagen, contenido = en_segundo_plano(self, "Descargando la imagen satelital…", descargar, con_avance=True)
        except satelital.Cancelado:
            self.statusBar().showMessage("Descarga de la imagen satelital cancelada.", 8000)
            return
        except ImportError as error:
            QMessageBox.warning(self, "RiegoLibre", FALTAN_LIBRERIAS.format(error.name or error))
            return
        except (ValueError, OSError, MemoryError) as error:
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo descargar la imagen satelital:\n{error}")
            return
        self._poner_imagen(contenido, imagen.descripcion(""), ".jpg", "Imagen satelital")
        c = imagen.cuadricula
        texto = (f"Imagen de «{imagen.fuente.nombre}», zoom {imagen.zoom} ({imagen.metros_por_pixel_fuente:.2f} m "
                 f"por píxel en el servicio): {c.columnas} × {c.filas} píxeles de {c.resolucion_m:g} m, "
                 f"{imagen.teselas} teselas, {len(contenido) / 1e6:.1f} MB.")
        self.statusBar().showMessage(" ".join([texto] + imagen.avisos), 20000)

    def imagen_propia(self, ruta=None):
        """Imagen JPG o PNG ya ubicada en UTM por su archivo de mundo (.jgw, .pgw o .wld)."""
        import datetime

        from . import satelital
        from .dialogo_satelital import tamano_imagen

        if self._ocupado:
            return
        if not ruta:
            ruta, _ = QFileDialog.getOpenFileName(self, "Cargar imagen propia", self._carpeta(), FILTRO_IMAGEN)
            if not ruta:
                return
        mundo = satelital.ruta_archivo_mundo(ruta)
        try:
            if mundo is None:
                raise ValueError("No está su archivo de mundo (.jgw para JPG, .pgw para PNG) junto a la imagen: "
                                 "sin él no se sabe dónde va.")
            columnas, filas = tamano_imagen(ruta)
            with open(mundo, encoding="utf-8", errors="replace") as archivo_mundo:
                esquinas = satelital.leer_archivo_mundo(archivo_mundo.read(), columnas, filas)
            if abs(esquinas[0]) <= 180 and abs(esquinas[3]) <= 90:
                raise ValueError("Las coordenadas del archivo de mundo parecen grados: la imagen debe estar en "
                                 "UTM, en la zona del proyecto.")
            with open(ruta, "rb") as archivo_imagen:
                contenido = archivo_imagen.read()
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo cargar la imagen:\n{error}")
            return
        self._recordar_carpeta(ruta)
        extension = os.path.splitext(ruta)[1].lower().replace(".jpeg", ".jpg")
        descripcion = {"esquinas": [round(v, 3) for v in esquinas], "columnas": columnas, "filas": filas,
                       "resolucion_m": (esquinas[2] - esquinas[0]) / columnas,
                       "fuente": f"Imagen propia ({os.path.basename(ruta)})", "zoom": None,
                       "fecha": datetime.date.today().isoformat(), "atribucion": ""}
        self._poner_imagen(contenido, descripcion, extension, "Imagen propia")
        self.statusBar().showMessage(f"Imagen propia: {columnas} × {filas} píxeles de "
                                     f"{descripcion['resolucion_m']:.2f} m.", 15000)

    def quitar_imagen(self):
        if self._ocupado or not self.proyecto.datos.get("imagen"):
            return
        datos = copy.deepcopy(self.proyecto.datos)
        del datos["imagen"]
        self.aplicar(datos, "Quitar la imagen de fondo")

    # ------------------------------------------------------------ informes

    def _mostrar(self, dialogo):
        dialogo.show()
        dialogo.raise_()
        dialogo.activateWindow()

    def abrir_subunidad(self, nombre: Optional[str] = None):
        """«Resultados de la subunidad»: la de `nombre`, la del lote seleccionado o la que estaba."""
        if nombre is None:
            objeto = self.herramientas["seleccion"].seleccion
            if objeto and objeto[0] == "lote":
                lote = self.proyecto.datos["lotes"][objeto[1]].get("nombre")
                nombre = next((s.nombre for s in self.proyecto.subunidades if s.lote == lote), None)
        if self.dialogo_subunidad is None:
            self.dialogo_subunidad = DialogoSubunidad(self.proyecto, self)
            self.dialogo_subunidad.boton_bloque.clicked.connect(self._bloque_de_subunidad)
        if nombre:
            self.dialogo_subunidad.mostrar_subunidad(nombre)
        self._mostrar(self.dialogo_subunidad)

    def _bloque_de_subunidad(self):
        s = self.dialogo_subunidad.subunidad if self.dialogo_subunidad else None
        if s is None:
            return
        indice = next((i for i, l in enumerate(self.proyecto.datos.get("lotes", [])) if l.get("nombre") == s.lote),
                      None)
        if indice is not None:
            self.editar_lote(indice)

    def abrir_materiales(self):
        if self.dialogo_materiales is None:
            self.dialogo_materiales = DialogoMateriales(self.proyecto, self)
            self.dialogo_materiales.modificado.connect(self._marcar)
        else:
            self.dialogo_materiales.actualizar_metrado(self.proyecto)
        self._mostrar(self.dialogo_materiales)

    def abrir_memoria(self):
        if self.dialogo_memoria is None:
            self.dialogo_memoria = DialogoMemoria(self.proyecto, self.plano_general, self)
            self.dialogo_memoria.modificado.connect(self._marcar)
        elif self.dialogo_memoria.isVisible():
            self.dialogo_memoria.actualizar()
        self._mostrar(self.dialogo_memoria)

    def plano_general(self):
        """PNG del mapa (capas visibles) encuadrado en el proyecto, para la memoria de cálculo."""
        return imagen_plano(self.lienzo, self.proyecto.extension())

    def abrir_base_datos(self):
        dialogo = DialogoBaseDatos(self.proyecto, self)
        cambios = []
        dialogo.base_cambiada.connect(lambda: cambios.append(True))
        dialogo.exec()
        dialogo.deleteLater()
        if cambios:  # una sola vez al cerrar: recalcular tras cada registro editado sería lento
            self.base_cambiada()

    def abrir_biblioteca(self):
        dialogo = DialogoBiblioteca(self.proyecto, self)
        cambios = []
        dialogo.base_cambiada.connect(lambda: cambios.append(True))
        dialogo.exec()
        dialogo.deleteLater()
        if cambios:
            self.base_cambiada()

    def _refrescar_informes(self):
        """Tras recalcular, las ventanas de informes abiertas muestran los resultados nuevos."""
        if self.dialogo_subunidad is not None and self.dialogo_subunidad.isVisible():
            self.dialogo_subunidad.actualizar(self.proyecto)
        if self.dialogo_materiales is not None and self.dialogo_materiales.isVisible():
            self.dialogo_materiales.actualizar_metrado(self.proyecto)

    def _cerrar_informes(self):
        for nombre in ("dialogo_subunidad", "dialogo_materiales", "dialogo_memoria"):
            dialogo = getattr(self, nombre)
            if dialogo is not None:
                dialogo.close()
                dialogo.deleteLater()
                setattr(self, nombre, None)

    # ------------------------------------------------------------ exportar

    def _ruta_para_guardar(self, titulo: str, extension: str, filtro: str) -> Optional[str]:
        sugerido = os.path.join(self._carpeta(), self.proyecto.nombre + extension)
        ruta, _ = QFileDialog.getSaveFileName(self, titulo, sugerido, filtro)
        if not ruta:
            return None
        if not ruta.lower().endswith(extension):
            ruta += extension
        self._recordar_carpeta(ruta)
        return ruta

    def exportar_dxf(self, ruta: Optional[str] = None, capas=None):
        """Exporta el diseño a DXF por capas (como «File → Export → DXF» de IRRICAD). Devuelve la ruta o None."""
        from .dialogo_exportar import DialogoExportarDxf
        from .exportar_dxf import exportar_dxf
        if capas is None:
            dialogo = DialogoExportarDxf(self.proyecto.estilos_capas, self)
            if dialogo.exec() != QDialog.DialogCode.Accepted:
                return None
            capas = dialogo.capas()
            if not capas:
                QMessageBox.information(self, "RiegoLibre", "Marque al menos una capa para exportar.")
                return None
        ruta = ruta or self._ruta_para_guardar("Exportar a DXF", ".dxf", FILTRO_DXF)
        if not ruta:
            return None
        try:
            cuenta = exportar_dxf(self.proyecto, ruta, capas)
        except (OSError, RuntimeError) as error:
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo exportar el DXF:\n{error}")
            return None
        resumen = ", ".join(f"{capa} {n}" for capa, n in cuenta.items())
        self.statusBar().showMessage(f"DXF guardado en {ruta} ({resumen or 'sin entidades'})", 15000)
        return ruta

    def exportar_geojson(self, ruta: Optional[str] = None):
        """Subunidades, laterales, válvulas y red calculada en un GeoJSON (el mismo del servidor MCP)."""
        import json
        if not self.proyecto.subunidades:
            QMessageBox.information(self, "RiegoLibre", "No hay subunidades calculadas para exportar.")
            return None
        ruta = ruta or self._ruta_para_guardar("Exportar a GeoJSON", ".geojson", FILTRO_GEOJSON)
        if not ruta:
            return None
        try:
            with open(ruta, "w", encoding="utf-8") as salida:
                json.dump(self.proyecto.geojson(), salida, ensure_ascii=False)
        except OSError as error:
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo exportar el GeoJSON:\n{error}")
            return None
        self.statusBar().showMessage(f"GeoJSON guardado en {ruta}", 10000)
        return ruta

    def _carpeta(self):
        """Proyecto guardado → su carpeta; si no, la de «Configuración → General»; si no, la última usada."""
        from .dialogo_configuracion import carpeta_inicial
        return carpeta_inicial(self.proyecto.ruta or "")

    def _recordar_carpeta(self, ruta):
        from .dialogo_configuracion import CLAVE_ULTIMA
        from .estilo import ajustes
        ajustes().setValue(CLAVE_ULTIMA, os.path.dirname(os.path.abspath(ruta)))

    # ------------------------------------------------------------ red

    def abrir_red(self):
        if self.dialogo_red is None:
            self.dialogo_red = DialogoRed(self.proyecto, self)
            self.dialogo_red.calculada.connect(self._red_calculada)
        self.dialogo_red.show()
        self.dialogo_red.raise_()
        self.dialogo_red.activateWindow()

    def _red_calculada(self):
        self._actualizar(conservar_vista=True)
        self._marcar(True)

    def configuracion(self):
        """Ventana «Configuración»: base de datos del proyecto, carpeta de trabajo y grosor de las líneas."""
        dialogo = DialogoConfiguracion(self.proyecto, self)
        dialogo.exec()
        if dialogo.base_fue_cambiada:
            self.base_cambiada()
        elif dialogo.grosores_cambiados:
            self._estilo_capa(None)

    def base_cambiada(self):
        """Con otra base de materiales se vuelven a calcular todos los lotes (y la red, si estaba calculada).

        La base va dentro del proyecto: el proyecto queda modificado."""
        self.proyecto.activar_base()
        self._marcar(True)
        if self.dialogo_red is not None:  # sus listas de tuberías son de la base anterior
            self.dialogo_red.close()
            self.dialogo_red = None
        self._cerrar_informes()  # la lista de materiales guarda las tuberías del catálogo anterior
        if not self.proyecto.datos.get("lotes"):
            self._actualizar(conservar_vista=True)
            return
        self._poner_datos(self.proyecto.datos, forzar=True)
        if self.proyecto.errores:  # p. ej. el emisor o la tubería del diseño no están en la base nueva
            QMessageBox.warning(self, "RiegoLibre",
                                "El diseño se volvió a calcular con la nueva base de datos, pero hay lotes con "
                                "errores:\n\n" + "\n".join(self.proyecto.errores[:10]) +
                                "\n\nElija otros materiales en «Editar → Bloque de goteo del proyecto».")
        else:
            self.statusBar().showMessage("Base de datos del proyecto cambiada: el diseño se volvió a calcular "
                                         "con ella.", 15000)

    def crear_acceso_directo(self):
        from .acceso_directo import crear_acceso_directo
        try:
            ruta = crear_acceso_directo()
        except (OSError, subprocess.SubprocessError) as error:
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo crear el acceso directo:\n{error}")
            return
        self.statusBar().showMessage(f"Acceso directo creado: {ruta}", 10000)

    def acerca_de(self):
        QMessageBox.about(self, "Acerca de RiegoLibre",
                          f"<h3>RiegoLibre {VERSION}</h3><p>Diseño de riego tecnificado por goteo.</p>"
                          "<p>Programa de escritorio independiente de QGIS. Software libre bajo la licencia "
                          "GPL-3.0.</p><p>© 2026 Jhonatan Chilet</p>")

    def closeEvent(self, evento):  # noqa: N802 (Qt)
        if self._seguir_sin_guardar():
            self.proyecto.cerrar()
            evento.accept()
        else:
            evento.ignore()
