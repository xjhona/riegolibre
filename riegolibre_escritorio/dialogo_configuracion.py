# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Ventana «Configuración», como «Settings» de IRRICAD.

Pestaña «General»: carpeta de trabajo predeterminada, donde empiezan los cuadros de abrir, importar y exportar
(`carpeta_inicial`).

Pestaña «Riego: diseño» («Irrigation - Design Specific»):
- Base de datos de componentes: importar un .mdb de IRRICAD (queda como la base de materiales del equipo, la misma
  que usa el complemento de QGIS: `riegolibre.nucleo.base_datos.ruta_base_usuario()`) o volver al catálogo genérico.
- Líneas: grosor de laterales, portalaterales, tubería matriz y red calculada. Se aplican al proyecto abierto;
  «Guardar como predeterminados» los deja para los proyectos nuevos y «Restaurar predeterminados» los vuelve a poner.
"""

import json
import os
from typing import Dict

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QTabWidget,
                               QToolButton, QVBoxLayout, QWidget)

from riegolibre.nucleo.base_datos import base_activa, desactivar_base, guardar_base, ruta_base_usuario
from riegolibre.nucleo.importar_irricad import importar_irricad
from riegolibre.nucleo.mdb import ErrorMdb

from . import estilo
from .capas import LINEAS_RIEGO, grosores_por_omision, limpiar_grosores

CLAVE_GROSORES = "configuracion/grosores"
CLAVE_MDB = "configuracion/base_mdb"  # ruta completa del último .mdb importado
CLAVE_CARPETA = "configuracion/carpeta_trabajo"  # carpeta predeterminada de los cuadros de abrir y guardar
CLAVE_ULTIMA = "carpeta"  # última carpeta usada (se recuerda sola)
FILTRO_MDB = "Base de datos de IRRICAD (*.mdb);;Todos los archivos (*)"


def carpeta_de_trabajo() -> str:
    """La carpeta predeterminada elegida en «Configuración → General» ("" si no hay o ya no existe)."""
    carpeta = estilo.ajustes().value(CLAVE_CARPETA, "") or ""
    return carpeta if carpeta and os.path.isdir(carpeta) else ""


def carpeta_inicial(ruta_proyecto: str = "") -> str:
    """Dónde empiezan los cuadros de abrir, importar y exportar: la carpeta del proyecto guardado; si no, la
    carpeta de trabajo predeterminada; si no hay, la última usada; y si tampoco existe, la del usuario."""
    if ruta_proyecto and os.path.isdir(os.path.dirname(ruta_proyecto)):
        return os.path.dirname(ruta_proyecto)
    ultima = estilo.ajustes().value(CLAVE_ULTIMA, "") or ""
    for carpeta in (carpeta_de_trabajo(), ultima):
        if carpeta and os.path.isdir(carpeta):
            return carpeta
    return os.path.expanduser("~")


def grosores_predeterminados() -> Dict[str, float]:
    """Los grosores guardados con «Guardar como predeterminados» sobre los del programa."""
    try:
        guardados = json.loads(estilo.ajustes().value(CLAVE_GROSORES, "") or "{}")
    except (TypeError, ValueError):
        guardados = {}
    return {**grosores_por_omision(), **limpiar_grosores(guardados)}


def guardar_grosores_predeterminados(grosores: Dict[str, float]):
    estilo.ajustes().setValue(CLAVE_GROSORES, json.dumps(limpiar_grosores(grosores)))


def importar_mdb(ruta: str):
    """Importa el .mdb de IRRICAD y lo deja como base activa del equipo (lanza ErrorMdb u OSError si no puede)."""
    resultado = importar_irricad(ruta)
    guardar_base(resultado.base, ruta_base_usuario())
    estilo.ajustes().setValue(CLAVE_MDB, os.path.abspath(ruta))
    return resultado


def informe_importacion(resultado) -> str:
    lineas = ["Base de datos importada:"]
    lineas += [f"   {titulo}: {cantidad}" for titulo, cantidad in resultado.base.resumen().items()]
    omitidos = sum(resultado.omitidos_por_pestana.values())
    if omitidos:
        lineas.append(f"\n{omitidos} registros de otras pestañas (bombas, aspersores, boquillas…) aún no se usan.")
    if resultado.avisos:
        lineas.append("\nAvisos:")
        lineas += [f"   {aviso}" for aviso in resultado.avisos[:15]]
        if len(resultado.avisos) > 15:
            lineas.append(f"   … y {len(resultado.avisos) - 15} más.")
    return "\n".join(lineas)


def _caja_grosor():
    caja = QDoubleSpinBox()
    caja.setRange(0.1, 12.0)
    caja.setSingleStep(0.2)
    caja.setDecimals(1)
    caja.setSuffix(" px")
    return caja


class DialogoConfiguracion(QDialog):
    """`estilos`: los estilos de capa del proyecto abierto (Aceptar les pone los grosores en el sitio)."""

    base_cambiada = Signal()

    def __init__(self, estilos: Dict[str, dict], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Configuración")
        self.estilos = estilos
        self.base_fue_cambiada = False
        self.grosores_cambiados = False

        pestanas = QTabWidget()
        pestanas.addTab(self._pestana_general(), "General")
        pestanas.addTab(self._pestana_riego(), "Riego: diseño")
        self.pestanas = pestanas

        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.boton_restaurar = botones.addButton("Restaurar predeterminados", QDialogButtonBox.ButtonRole.ResetRole)
        self.boton_predeterminar = botones.addButton("Guardar como predeterminados",
                                                     QDialogButtonBox.ButtonRole.ActionRole)
        self.boton_restaurar.setToolTip("Vuelve a poner los grosores guardados como predeterminados")
        self.boton_predeterminar.setToolTip("Los grosores de esta ventana serán los de cada proyecto nuevo")
        self.boton_restaurar.clicked.connect(self.restaurar_predeterminados)
        self.boton_predeterminar.clicked.connect(self.guardar_predeterminados)
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)

        disposicion = QVBoxLayout(self)
        disposicion.addWidget(pestanas)
        disposicion.addWidget(botones)
        self.resize(560, 0)
        self.mostrar_base()

    # ------------------------------------------------------------ pestañas

    def _pestana_general(self) -> QWidget:
        pagina = QWidget()
        grupo = QGroupBox("Carpeta de trabajo")
        self.edit_carpeta = QLineEdit(estilo.ajustes().value(CLAVE_CARPETA, "") or "")
        self.edit_carpeta.setReadOnly(True)
        self.edit_carpeta.setPlaceholderText("(ninguna: se usa la última carpeta abierta)")
        self.boton_carpeta = QToolButton()
        self.boton_carpeta.setText("…")
        self.boton_carpeta.setToolTip("Elegir la carpeta predeterminada")
        self.boton_carpeta.clicked.connect(self.elegir_carpeta)
        self.boton_quitar_carpeta = QPushButton("Quitar")
        self.boton_quitar_carpeta.setToolTip("Volver a empezar en la última carpeta usada")
        self.boton_quitar_carpeta.clicked.connect(lambda: self.edit_carpeta.setText(""))
        fila = QHBoxLayout()
        fila.addWidget(self.edit_carpeta, 1)
        fila.addWidget(self.boton_carpeta)
        fila.addWidget(self.boton_quitar_carpeta)
        nota = QLabel("Los cuadros de abrir, importar (DXF, imágenes, diseños) y exportar empiezan en esta carpeta, "
                      "también en los proyectos futuros. Con un proyecto ya guardado empiezan en la carpeta del "
                      "proyecto.")
        nota.setWordWrap(True)
        nota.setEnabled(False)
        caja = QVBoxLayout(grupo)
        caja.addLayout(fila)
        caja.addWidget(nota)
        disposicion = QVBoxLayout(pagina)
        disposicion.addWidget(grupo)
        disposicion.addStretch(1)
        return pagina

    def elegir_carpeta(self):
        inicio = self.edit_carpeta.text() or carpeta_inicial()
        carpeta = QFileDialog.getExistingDirectory(self, "Carpeta de trabajo predeterminada", inicio)
        if carpeta:
            self.edit_carpeta.setText(os.path.normpath(carpeta))

    def _pestana_riego(self) -> QWidget:
        pagina = QWidget()

        grupo_base = QGroupBox("Base de datos de componentes")
        self.edit_base = QLineEdit()
        self.edit_base.setReadOnly(True)
        self.boton_mdb = QToolButton()
        self.boton_mdb.setText("…")
        self.boton_mdb.setToolTip("Importar una base de datos de IRRICAD (.mdb)")
        self.boton_mdb.clicked.connect(self.elegir_mdb)
        fila = QHBoxLayout()
        fila.addWidget(self.edit_base, 1)
        fila.addWidget(self.boton_mdb)
        self.etiqueta_resumen = QLabel()
        self.etiqueta_resumen.setWordWrap(True)
        self.boton_generico = QPushButton("Volver al catálogo genérico")
        self.boton_generico.clicked.connect(self.volver_al_generico)
        abajo = QHBoxLayout()
        abajo.addWidget(self.etiqueta_resumen, 1)
        abajo.addWidget(self.boton_generico, 0, Qt.AlignmentFlag.AlignTop)
        caja = QVBoxLayout(grupo_base)
        caja.addLayout(fila)
        caja.addLayout(abajo)

        grupo_lineas = QGroupBox("Líneas")
        formulario = QFormLayout(grupo_lineas)
        self.cajas_grosor = {}
        for nombre, texto in LINEAS_RIEGO.items():
            caja_grosor = _caja_grosor()
            caja_grosor.setValue(float(self.estilos[nombre]["ancho"]))
            caja_grosor.setToolTip(f"Grosor en pantalla de la capa {nombre}")
            formulario.addRow(texto, caja_grosor)
            self.cajas_grosor[nombre] = caja_grosor
        nota = QLabel("(El color y el tipo de línea se cambian en la barra de capas)")
        nota.setEnabled(False)
        formulario.addRow(nota)

        disposicion = QVBoxLayout(pagina)
        disposicion.addWidget(grupo_base)
        disposicion.addWidget(grupo_lineas)
        disposicion.addStretch(1)
        return pagina

    # ------------------------------------------------------------ base de datos

    def mostrar_base(self):
        try:
            base = base_activa()
        except (OSError, ValueError, TypeError) as error:
            base = None
            self.etiqueta_resumen.setText(f"No se pudo leer la base de datos: {error}")
        ruta_json = ruta_base_usuario()
        if base is None:
            self.edit_base.setText("Catálogo genérico de RiegoLibre")
            if not self.etiqueta_resumen.text():
                self.etiqueta_resumen.setText("No hay ninguna base importada: se usan los emisores y tuberías "
                                              "genéricos. Pulse «…» para importar la de IRRICAD.")
            self.boton_generico.setEnabled(False)
        else:
            mdb = estilo.ajustes().value(CLAVE_MDB, "") or ""
            mostrar = mdb if mdb and base.origen.endswith(os.path.basename(mdb)) else base.origen
            self.edit_base.setText(mostrar or ruta_json)
            self.edit_base.setCursorPosition(len(self.edit_base.text()))  # se ve el nombre del archivo
            self.etiqueta_resumen.setText(" · ".join(f"{t}: {n}" for t, n in base.resumen().items()))
            self.boton_generico.setEnabled(True)
        self.edit_base.setToolTip(f"Base de materiales del equipo: {ruta_json}\n"
                                  "(la misma que usa el complemento de QGIS)")

    def elegir_mdb(self):
        guardado = estilo.ajustes().value(CLAVE_MDB, "") or ""
        ruta, _ = QFileDialog.getOpenFileName(self, "Base de datos de IRRICAD", os.path.dirname(guardado), FILTRO_MDB)
        if not ruta:
            return
        if base_activa() is not None:
            respuesta = QMessageBox.question(
                self, "RiegoLibre", "Se reemplazará la base de datos actual por la importada.\n"
                "La actual queda guardada como copia de respaldo (.bak).\n\n¿Continuar?")
            if respuesta != QMessageBox.StandardButton.Yes:
                return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            resultado = self.importar(ruta)
        except (ErrorMdb, OSError) as error:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo importar la base de datos:\n{error}")
            return
        QApplication.restoreOverrideCursor()
        QMessageBox.information(self, "RiegoLibre", informe_importacion(resultado))

    def importar(self, ruta: str):
        resultado = importar_mdb(ruta)
        self._base_cambio()
        return resultado

    def volver_al_generico(self):
        respuesta = QMessageBox.question(
            self, "RiegoLibre", "El programa volverá a usar el catálogo genérico de RiegoLibre.\n"
            "La base actual queda guardada como copia de respaldo (.bak).\n\n¿Continuar?")
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        desactivar_base()
        self._base_cambio()

    def _base_cambio(self):
        self.base_fue_cambiada = True
        self.mostrar_base()
        self.base_cambiada.emit()

    # ------------------------------------------------------------ líneas

    def grosores(self) -> Dict[str, float]:
        return {nombre: caja.value() for nombre, caja in self.cajas_grosor.items()}

    def restaurar_predeterminados(self):
        for nombre, valor in grosores_predeterminados().items():
            self.cajas_grosor[nombre].setValue(valor)

    def guardar_predeterminados(self):
        guardar_grosores_predeterminados(self.grosores())
        QMessageBox.information(self, "RiegoLibre", "Los grosores quedan como predeterminados de los "
                                "proyectos nuevos.")

    def accept(self):
        estilo.ajustes().setValue(CLAVE_CARPETA, self.edit_carpeta.text())
        for nombre, valor in self.grosores().items():
            if self.estilos[nombre]["ancho"] != valor:
                self.estilos[nombre]["ancho"] = valor
                self.grosores_cambiados = True
        super().accept()
