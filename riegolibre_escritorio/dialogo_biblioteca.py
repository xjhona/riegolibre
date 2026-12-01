# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Ventana «Biblioteca de bases de datos»: las bases de materiales del equipo y cuál usa el proyecto.

La biblioteca (`riegolibre.nucleo.base_datos.carpeta_biblioteca`) guarda varias bases con nombre (por fabricante,
por cliente…). El proyecto lleva una copia de la que se elija, guardada dentro del archivo del proyecto: así se
abre igual en otro equipo y no cambia si después se edita la base de la biblioteca («Actualizar desde la
biblioteca» trae esos cambios cuando el usuario lo decide). La predeterminada es la que reciben los proyectos
nuevos (y la que usa el complemento de QGIS).

«Editar…» abre la ventana de la base sobre una base de la biblioteca: los cambios van a su archivo.

Aquí también está lo que comparten la configuración y la ventana de la base: importar un .mdb a la biblioteca.
"""

import os
from typing import Optional

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout,
                               QHeaderView, QInputDialog, QLabel, QMessageBox, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from riegolibre.nucleo.base_datos import (BaseDatos, base_del_equipo, bases_biblioteca, cargar_de_biblioteca,
                                          carpeta_biblioteca, copia_de, eliminar_de_biblioteca, existe_en_biblioteca,
                                          guardar_en_biblioteca, hacer_predeterminada,
                                          llevar_predeterminada_a_biblioteca, nombre_sugerido, nombre_valido)
from riegolibre.nucleo.importar_irricad import importar_irricad
from riegolibre.nucleo.mdb import ErrorMdb

from . import estilo

CLAVE_MDB = "configuracion/base_mdb"  # ruta completa del último .mdb importado
FILTRO_MDB = "Base de datos de componentes (*.mdb);;Todos los archivos (*)"
GENERICO = "Catálogo genérico de RiegoLibre"


def descripcion_base(base: Optional[BaseDatos]) -> str:
    """Nombre con que se muestra una base (o el catálogo genérico)."""
    return GENERICO if base is None else nombre_sugerido(base)


def resumen_base(base: Optional[BaseDatos]) -> str:
    if base is None:
        return "Emisores y tuberías genéricos de RiegoLibre."
    cuentas = " · ".join(f"{t}: {n}" for t, n in base.resumen().items())
    return f"{base.origen} · {cuentas}" if base.origen else cuentas


def importar_mdb(ruta: str, nombre: Optional[str] = None):
    """Importa un .mdb a la biblioteca con ese nombre (por omisión, el del archivo) y lo devuelve.

    Si el equipo aún no tiene base predeterminada, la importada queda también como predeterminada. Lanza
    ErrorMdb u OSError si no se puede leer.
    """
    resultado = importar_irricad(ruta)
    nombre = nombre or nombre_valido(os.path.splitext(os.path.basename(ruta))[0]) or "Base importada"
    guardar_en_biblioteca(resultado.base, nombre)
    if base_del_equipo() is None:
        hacer_predeterminada(resultado.base)
    estilo.ajustes().setValue(CLAVE_MDB, os.path.abspath(ruta))
    return resultado


def informe_importacion(resultado) -> str:
    lineas = [f"Base de datos «{resultado.base.nombre}» importada a la biblioteca:"]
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


def pedir_e_importar(parent, ruta: Optional[str] = None):
    """Pide un .mdb (si no se da), confirma si reemplaza una base de la biblioteca y lo importa.

    Devuelve el resultado de la importación, o None si se canceló o falló (el error ya se mostró).
    """
    if not ruta:
        anterior = estilo.ajustes().value(CLAVE_MDB, "") or ""
        ruta, _ = QFileDialog.getOpenFileName(parent, "Importar base de datos de componentes",
                                              os.path.dirname(anterior), FILTRO_MDB)
        if not ruta:
            return None
    nombre = nombre_valido(os.path.splitext(os.path.basename(ruta))[0]) or "Base importada"
    if existe_en_biblioteca(nombre):
        respuesta = QMessageBox.question(
            parent, "RiegoLibre", f"La biblioteca ya tiene una base «{nombre}». Se reemplazará por la importada "
            "(la anterior queda como copia de respaldo .bak).\n\n¿Continuar?")
        if respuesta != QMessageBox.StandardButton.Yes:
            return None
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        resultado = importar_mdb(ruta, nombre)
    except (ErrorMdb, OSError) as error:
        QApplication.restoreOverrideCursor()
        QMessageBox.warning(parent, "RiegoLibre", f"No se pudo importar la base de datos:\n{error}")
        return None
    QApplication.restoreOverrideCursor()
    return resultado


def pedir_nombre_y_guardar(parent, base: BaseDatos) -> Optional[str]:
    """Guarda una copia de la base del proyecto en la biblioteca con el nombre que se elija. Devuelve el nombre."""
    nombre, aceptado = QInputDialog.getText(parent, "Guardar en la biblioteca", "Nombre de la base de datos:",
                                            text=nombre_sugerido(base))
    nombre = nombre_valido(nombre)
    if not aceptado or not nombre:
        return None
    if existe_en_biblioteca(nombre):
        respuesta = QMessageBox.question(
            parent, "RiegoLibre", f"La biblioteca ya tiene una base «{nombre}». Se reemplazará por la del proyecto "
            "(la anterior queda como copia de respaldo .bak).\n\n¿Continuar?")
        if respuesta != QMessageBox.StandardButton.Yes:
            return None
    copia = copia_de(base)
    try:
        guardar_en_biblioteca(copia, nombre)
    except (OSError, ValueError) as error:
        QMessageBox.warning(parent, "RiegoLibre", f"No se pudo guardar en la biblioteca:\n{error}")
        return None
    base.nombre = nombre  # la del proyecto queda con el nombre con que está en la biblioteca
    return nombre


COLUMNAS = ("Nombre", "Origen", "Tuberías", "Laterales con gotero", "Válvulas", "Otros hidráulicos",
            "Predeterminada")


class DialogoBiblioteca(QDialog):
    """`proyecto`: el proyecto abierto (se le cambia la base). `base_cambiada` se emite al cambiar la del proyecto."""

    base_cambiada = Signal()

    def __init__(self, proyecto, parent=None):
        super().__init__(parent)
        self.proyecto = proyecto
        self.setWindowTitle("RiegoLibre · Biblioteca de bases de datos")
        self.resize(900, 460)
        try:
            llevar_predeterminada_a_biblioteca()  # la base de antes de la biblioteca aparece en ella
        except (OSError, ValueError, TypeError):
            pass

        self.etiqueta_proyecto = QLabel()
        self.etiqueta_proyecto.setWordWrap(True)
        self.etiqueta_proyecto.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self.tabla = QTableWidget(0, len(COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        self.tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.tabla.horizontalHeader().setStretchLastSection(True)
        self.tabla.cellDoubleClicked.connect(lambda _f, _c: self.usar_en_proyecto())
        self.tabla.itemSelectionChanged.connect(self._habilitar)

        self.boton_usar = QPushButton("Usar en este proyecto")
        self.boton_usar.setToolTip("El proyecto guarda una copia de esta base y calcula con ella")
        self.boton_usar.clicked.connect(lambda: self.usar_en_proyecto())
        self.boton_editar = QPushButton("Editar…")
        self.boton_editar.setToolTip("Abre esta base de la biblioteca para ver y editar sus materiales (el proyecto "
                                     "conserva su copia)")
        self.boton_editar.clicked.connect(lambda: self.editar())
        self.boton_predeterminada = QPushButton("Predeterminada para proyectos nuevos")
        self.boton_predeterminada.setToolTip("La reciben los proyectos nuevos (y la usa el complemento de QGIS)")
        self.boton_predeterminada.clicked.connect(lambda: self.hacer_predeterminada())
        self.boton_eliminar = QPushButton("Eliminar")
        self.boton_eliminar.setToolTip("Quita la base de la biblioteca (los proyectos que la usan conservan su copia)")
        self.boton_eliminar.clicked.connect(lambda: self.eliminar())
        fila_seleccion = QHBoxLayout()
        for boton in (self.boton_usar, self.boton_editar, self.boton_predeterminada, self.boton_eliminar):
            fila_seleccion.addWidget(boton)
        fila_seleccion.addStretch()

        boton_importar = QPushButton("Importar base (.mdb)…")
        boton_importar.setToolTip("Agrega a la biblioteca una base de componentes de Access (.mdb)")
        boton_importar.clicked.connect(lambda: self.importar())
        self.boton_generico = QPushButton("Usar el catálogo genérico en este proyecto")
        self.boton_generico.clicked.connect(lambda: self.usar_generico())
        boton_carpeta = QPushButton("Abrir carpeta")
        boton_carpeta.setToolTip("Carpeta donde se guardan las bases de la biblioteca")
        boton_carpeta.clicked.connect(self._abrir_carpeta)
        fila_general = QHBoxLayout()
        for boton in (boton_importar, self.boton_generico, boton_carpeta):
            fila_general.addWidget(boton)
        fila_general.addStretch()

        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        botones.rejected.connect(self.reject)

        principal = QVBoxLayout(self)
        principal.addWidget(self.etiqueta_proyecto)
        principal.addWidget(self.tabla, 1)
        principal.addLayout(fila_seleccion)
        principal.addLayout(fila_general)
        principal.addWidget(botones)
        self.actualizar()

    # ------------------------------------------------------------ vista

    def actualizar(self, elegir: Optional[str] = None):
        base = self.proyecto.base
        self.etiqueta_proyecto.setText(
            f"<b>Base de datos del proyecto:</b> {descripcion_base(base)}<br>{resumen_base(base)}<br>"
            "El proyecto guarda su propia copia: editar o reemplazar una base de la biblioteca no lo cambia.")
        try:
            predeterminada = base_del_equipo()
        except (OSError, ValueError, TypeError):
            predeterminada = None
        nombre_predeterminada = nombre_sugerido(predeterminada) if predeterminada is not None else None
        filas = []
        for nombre, _ruta in bases_biblioteca():
            try:
                registro = cargar_de_biblioteca(nombre)
            except (OSError, ValueError, TypeError):
                continue  # un archivo dañado no impide ver los demás
            filas.append((nombre, registro))
        self.tabla.clearSelection()
        self.nombres = [nombre for nombre, _ in filas]
        self.tabla.setRowCount(len(filas))
        for fila, (nombre, registro) in enumerate(filas):
            cuentas = list(registro.resumen().values())
            valores = [nombre, registro.origen, *map(str, cuentas), "Sí" if nombre == nombre_predeterminada else ""]
            for columna, valor in enumerate(valores):
                self.tabla.setItem(fila, columna, QTableWidgetItem(valor))
        self.tabla.resizeColumnsToContents()
        self.tabla.setColumnWidth(1, min(self.tabla.columnWidth(1), 280))
        actual = elegir or (base.nombre if base is not None else None)
        if actual in self.nombres:
            self.tabla.selectRow(self.nombres.index(actual))
        self.boton_generico.setEnabled(base is not None)
        self._habilitar()

    def _habilitar(self):
        hay = self.nombre_elegido() is not None
        for boton in (self.boton_usar, self.boton_editar, self.boton_predeterminada, self.boton_eliminar):
            boton.setEnabled(hay)

    def nombre_elegido(self) -> Optional[str]:
        filas = self.tabla.selectionModel().selectedRows()
        if not filas or filas[0].row() >= len(self.nombres):
            return None
        return self.nombres[filas[0].row()]

    def elegir(self, nombre: str):
        self.tabla.selectRow(self.nombres.index(nombre))

    def _abrir_carpeta(self):
        carpeta = carpeta_biblioteca()
        os.makedirs(carpeta, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(carpeta))

    # ------------------------------------------------------------ acciones

    def _poner_en_proyecto(self, base: Optional[BaseDatos]):
        self.proyecto.cambiar_base(base)
        self.actualizar()
        self.base_cambiada.emit()

    def usar_en_proyecto(self, nombre: Optional[str] = None):
        nombre = nombre or self.nombre_elegido()
        if nombre is None:
            return
        try:
            base = cargar_de_biblioteca(nombre)
        except (OSError, ValueError, TypeError) as error:
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo leer la base «{nombre}»:\n{error}")
            return
        self._poner_en_proyecto(base)

    def editar(self, nombre: Optional[str] = None):
        """Abre el editor de materiales sobre esa base de la biblioteca (los cambios van a su archivo)."""
        nombre = nombre or self.nombre_elegido()
        if nombre is None:
            return
        from .dialogo_base_datos import DialogoBaseDatos  # aquí: ese módulo importa este
        try:
            dialogo = DialogoBaseDatos(self.proyecto, self, biblioteca=nombre)
        except (OSError, ValueError, TypeError) as error:
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo leer la base «{nombre}»:\n{error}")
            self.actualizar()  # pudo desaparecer de la carpeta
            return
        dialogo.exec()
        dialogo.deleteLater()
        self.actualizar(nombre)  # las cuentas de la tabla pudieron cambiar

    def usar_generico(self):
        self._poner_en_proyecto(None)

    def hacer_predeterminada(self, nombre: Optional[str] = None):
        nombre = nombre or self.nombre_elegido()
        if nombre is None:
            return
        try:
            hacer_predeterminada(cargar_de_biblioteca(nombre))
        except (OSError, ValueError, TypeError) as error:
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo dejar «{nombre}» como predeterminada:\n{error}")
            return
        self.actualizar(nombre)

    def eliminar(self, nombre: Optional[str] = None):
        nombre = nombre or self.nombre_elegido()
        if nombre is None:
            return
        respuesta = QMessageBox.question(
            self, "RiegoLibre", f"Se quitará «{nombre}» de la biblioteca (queda como copia de respaldo .bak en su "
            "carpeta). Los proyectos que la usan conservan su copia.\n\n¿Continuar?")
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        eliminar_de_biblioteca(nombre)
        self.actualizar()

    def importar(self, ruta: Optional[str] = None):
        resultado = pedir_e_importar(self, ruta)
        if resultado is None:
            return
        self.actualizar(resultado.base.nombre)
        respuesta = QMessageBox.question(
            self, "RiegoLibre", informe_importacion(resultado) + "\n\n¿Usarla en este proyecto?")
        if respuesta == QMessageBox.StandardButton.Yes:
            self.usar_en_proyecto(resultado.base.nombre)
