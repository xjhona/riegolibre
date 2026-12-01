# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Ventana «Configuración» del programa.

Pestaña «General»: carpeta de trabajo predeterminada, donde empiezan los cuadros de abrir, importar y exportar
(`carpeta_inicial`).

Pestaña «Riego: diseño»:
- Base de datos del proyecto: la que el proyecto guarda dentro de su archivo. «…» abre la biblioteca de bases
  (`dialogo_biblioteca`) para elegir otra; también se puede importar un .mdb a la biblioteca y usarlo, traer los
  cambios de la base de la biblioteca con el mismo nombre o volver al catálogo genérico.
- Líneas: grosor de laterales, portalaterales, tubería matriz y red calculada. Se aplican al proyecto abierto;
  «Guardar como predeterminados» los deja para los proyectos nuevos y «Restaurar predeterminados» los vuelve a poner.
"""

import json
import os
from typing import Dict

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QTabWidget,
                               QToolButton, QVBoxLayout, QWidget)

from riegolibre.nucleo.base_datos import cargar_de_biblioteca, existe_en_biblioteca

from . import estilo
from .capas import LINEAS_RIEGO, grosores_por_omision, limpiar_grosores
from .dialogo_biblioteca import (DialogoBiblioteca, descripcion_base, informe_importacion, pedir_e_importar,
                                 resumen_base)

CLAVE_GROSORES = "configuracion/grosores"
CLAVE_CARPETA = "configuracion/carpeta_trabajo"  # carpeta predeterminada de los cuadros de abrir y guardar
CLAVE_ULTIMA = "carpeta"  # última carpeta usada (se recuerda sola)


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


def _caja_grosor():
    caja = QDoubleSpinBox()
    caja.setRange(0.1, 12.0)
    caja.setSingleStep(0.2)
    caja.setDecimals(1)
    caja.setSuffix(" px")
    return caja


class DialogoConfiguracion(QDialog):
    """`proyecto`: el proyecto abierto. Aceptar pone los grosores en sus estilos de capa; la base se le cambia en el
    momento (y se emite `base_cambiada`)."""

    base_cambiada = Signal()

    def __init__(self, proyecto, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Configuración")
        self.proyecto = proyecto
        self.estilos: Dict[str, dict] = proyecto.estilos_capas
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

        grupo_base = QGroupBox("Base de datos del proyecto")
        self.edit_base = QLineEdit()
        self.edit_base.setReadOnly(True)
        self.boton_biblioteca = QToolButton()
        self.boton_biblioteca.setText("…")
        self.boton_biblioteca.setToolTip("Elegir otra base de la biblioteca para este proyecto")
        self.boton_biblioteca.clicked.connect(self.abrir_biblioteca)
        fila = QHBoxLayout()
        fila.addWidget(self.edit_base, 1)
        fila.addWidget(self.boton_biblioteca)
        self.etiqueta_resumen = QLabel()
        self.etiqueta_resumen.setWordWrap(True)
        self.boton_importar = QPushButton("Importar (.mdb)…")
        self.boton_importar.setToolTip("Importa una base de componentes de Access a la biblioteca y la usa en el "
                                       "proyecto")
        self.boton_importar.clicked.connect(lambda: self.importar())
        self.boton_actualizar = QPushButton("Actualizar desde la biblioteca")
        self.boton_actualizar.setToolTip("Trae al proyecto los cambios de la base de la biblioteca con el mismo "
                                         "nombre")
        self.boton_actualizar.clicked.connect(self.actualizar_desde_biblioteca)
        self.boton_generico = QPushButton("Catálogo genérico")
        self.boton_generico.setToolTip("El proyecto usa los emisores y tuberías genéricos de RiegoLibre")
        self.boton_generico.clicked.connect(self.volver_al_generico)
        fila_botones = QHBoxLayout()
        for boton in (self.boton_importar, self.boton_actualizar, self.boton_generico):
            fila_botones.addWidget(boton)
        fila_botones.addStretch()
        nota = QLabel("La base se guarda dentro del proyecto: se abre igual en otro equipo y no cambia si después "
                      "se edita la de la biblioteca.")
        nota.setWordWrap(True)
        nota.setEnabled(False)
        caja = QVBoxLayout(grupo_base)
        caja.addLayout(fila)
        caja.addWidget(self.etiqueta_resumen)
        caja.addLayout(fila_botones)
        caja.addWidget(nota)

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
        base = self.proyecto.base
        self.edit_base.setText(descripcion_base(base))
        self.edit_base.setCursorPosition(0)
        self.etiqueta_resumen.setText(resumen_base(base))
        self.boton_generico.setEnabled(base is not None)
        self.boton_actualizar.setEnabled(base is not None and existe_en_biblioteca(base.nombre))

    def abrir_biblioteca(self):
        dialogo = DialogoBiblioteca(self.proyecto, self)
        dialogo.base_cambiada.connect(self._base_cambio)
        dialogo.exec()
        dialogo.deleteLater()

    def importar(self, ruta: str = None):
        """Importa un .mdb a la biblioteca y lo deja como base del proyecto."""
        resultado = pedir_e_importar(self, ruta)
        if resultado is None:
            return None
        self.proyecto.cambiar_base(cargar_de_biblioteca(resultado.base.nombre))
        self._base_cambio()
        QMessageBox.information(self, "RiegoLibre", informe_importacion(resultado) +
                                "\n\nEl proyecto usa ahora esta base.")
        return resultado

    def actualizar_desde_biblioteca(self):
        nombre = self.proyecto.base.nombre
        respuesta = QMessageBox.question(
            self, "RiegoLibre", f"La copia de «{nombre}» guardada en el proyecto se reemplazará por la de la "
            "biblioteca, y el diseño se volverá a calcular.\n\n¿Continuar?")
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        try:
            base = cargar_de_biblioteca(nombre)
        except (OSError, ValueError, TypeError) as error:
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo leer la base «{nombre}»:\n{error}")
            return
        self.proyecto.cambiar_base(base)
        self._base_cambio()

    def volver_al_generico(self):
        respuesta = QMessageBox.question(
            self, "RiegoLibre", "El proyecto usará el catálogo genérico de RiegoLibre y el diseño se volverá a "
            "calcular. La base sigue en la biblioteca.\n\n¿Continuar?")
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        self.proyecto.cambiar_base(None)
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
