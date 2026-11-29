# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Ventana «Base de datos de materiales» del programa: ver, buscar y editar la base, como la del complemento.

Cuatro pestañas (tuberías, laterales con gotero, válvulas y otros hidráulicos) con «Agregar…», «Editar…» (también
doble clic), «Duplicar» y «Eliminar». El formulario de cada registro se arma con `riegolibre.nucleo.edicion_base`
(los mismos campos y validaciones del complemento). La base es la del equipo (`ruta_base_usuario()`), la misma del
complemento de QGIS; importar un .mdb de IRRICAD también se puede desde aquí (además de «Configuración»).
"""

import copy
import os

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QScrollArea, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from riegolibre.nucleo.base_datos import base_activa, desactivar_base, guardar_base, recargar_base, ruta_base_usuario
from riegolibre.nucleo.edicion_base import (CAMPOS, CATEGORIAS, NUMERO, NUMERO_OPCIONAL, SI_NO, TEXTO, TITULOS, USOS,
                                            USOS_TUBERIA, base_nueva, duplicar, eliminar_registros,
                                            guardar_registro, registro_nuevo, validar)
from riegolibre.nucleo.mdb import ErrorMdb

from . import estilo
from .dialogo_configuracion import CLAVE_MDB, FILTRO_MDB, importar_mdb, informe_importacion
from .estilo import ROJO


def _n(valor, decimales=2):
    """Número para la tabla (vacío si no hay dato)."""
    if valor is None:
        return ""
    return f"{valor:.{decimales}f}".rstrip("0").rstrip(".") if isinstance(valor, float) else str(valor)


def _si_no(valor):
    return "Sí" if valor else "No"


COLUMNAS_TUBERIAS = [
    ("Descripción", lambda t: t.nombre), ("Uso", lambda t: ", ".join(t.usos)),
    ("Material", lambda t: t.material), ("DN (mm)", lambda t: _n(t.diametro_nominal_mm)),
    ("DI (mm)", lambda t: _n(t.diametro_interior_mm)), ("C", lambda t: _n(t.c_hazen)),
    ("Presión admisible (m)", lambda t: _n(t.presion_nominal_m)), ("Etiqueta", lambda t: t.etiqueta),
    ("Proveedor", lambda t: t.proveedor), ("Código", lambda t: t.codigo),
    ("Costo / m", lambda t: _n(t.costo_m, 4)), ("Precio / m", lambda t: _n(t.precio_m, 4)),
]
COLUMNAS_CINTAS = [
    ("Descripción", lambda c: c.nombre), ("Seleccionable", lambda c: _si_no(c.seleccionable)),
    ("Caudal (L/h)", lambda c: _n(c.caudal_nominal_lh, 3)), ("Autocompensado", lambda c: _si_no(c.autocompensado)),
    ("k", lambda c: _n(c.k_emisor, 4)), ("x", lambda c: _n(c.exponente_emisor, 4)),
    ("Espaciamiento (m)", lambda c: _n(c.espaciamiento_m, 3)), ("L/h por m", lambda c: _n(c.caudal_por_metro_lhm, 3)),
    ("DN (mm)", lambda c: _n(c.diametro_nominal_mm)), ("DI (mm)", lambda c: _n(c.diametro_interior_mm)),
    ("C", lambda c: _n(c.c_hazen)), ("Factor de inserción (m)", lambda c: _n(c.longitud_equivalente_m, 3)),
    ("CV", lambda c: _n(c.cv, 3)), ("Presión de entrada (m)", lambda c: _n(c.presion_entrada_m)),
    ("Presión mín. (m)", lambda c: _n(c.presion_min_m)), ("Presión máx. (m)", lambda c: _n(c.presion_max_m)),
    ("Mín. compensación (m)", lambda c: _n(c.presion_min_compensacion_m)),
    ("Proveedor", lambda c: c.proveedor), ("Código", lambda c: c.codigo),
]
COLUMNAS_HIDRAULICOS = [
    ("Descripción", lambda h: h.nombre), ("Seleccionable", lambda h: _si_no(h.seleccionable)),
    ("K", lambda h: _n(h.k, 8)), ("n", lambda h: _n(h.n, 5)), ("C (m)", lambda h: _n(h.c, 3)),
    ("Q mín. (m³/h)", lambda h: _n(h.caudal_min_m3h)), ("Q máx. (m³/h)", lambda h: _n(h.caudal_max_m3h)),
    ("D entrada (mm)", lambda h: _n(h.diametro_entrada_mm)), ("D salida (mm)", lambda h: _n(h.diametro_salida_mm)),
    ("Conexión entrada", lambda h: h.conexion_entrada), ("Conexión salida", lambda h: h.conexion_salida),
    ("Etiqueta", lambda h: h.etiqueta), ("Proveedor", lambda h: h.proveedor), ("Código", lambda h: h.codigo),
    ("Costo", lambda h: _n(h.costo)), ("Precio", lambda h: _n(h.precio)),
]
TITULOS_PESTANAS = ("Tuberías", "Laterales con gotero", "Válvulas", "Otros hidráulicos")


def _tabla(columnas):
    tabla = QTableWidget(0, len(columnas))
    tabla.setHorizontalHeaderLabels([titulo for titulo, _ in columnas])
    tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    tabla.setAlternatingRowColors(True)
    tabla.verticalHeader().setVisible(False)
    tabla.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    tabla.columnas = columnas
    tabla.registros = []
    return tabla


def _llenar(tabla, registros):
    tabla.registros = list(registros)  # la fila i es el registro i
    tabla.setRowCount(len(registros))
    for fila, registro in enumerate(registros):
        for columna, (_, valor) in enumerate(tabla.columnas):
            tabla.setItem(fila, columna, QTableWidgetItem(valor(registro)))
    tabla.resizeColumnsToContents()
    tabla.setColumnWidth(0, min(tabla.columnWidth(0), 320))


class DialogoRegistro(QDialog):
    """Formulario de un registro de la base (se arma con `edicion_base.CAMPOS`)."""

    def __init__(self, categoria, registro, base, parent=None, nuevo=False):
        super().__init__(parent)
        self.categoria, self.base, self.original = categoria, base, registro
        self.registro = None  # el registro editado, solo si se aceptó
        self.setWindowTitle(f"RiegoLibre · {'Nuevo registro' if nuevo else 'Editar registro'} ({TITULOS[categoria]})")
        self.resize(520, 640)
        self.controles = {}
        formulario = QFormLayout()
        for campo in CAMPOS[categoria]:
            valor = getattr(registro, campo.nombre)
            if campo.tipo == SI_NO:
                control = QCheckBox()
                control.setChecked(bool(valor))
            elif campo.tipo == USOS:
                control = QWidget()
                fila = QHBoxLayout(control)
                fila.setContentsMargins(0, 0, 0, 0)
                for uso in USOS_TUBERIA:
                    caja = QCheckBox(uso)
                    caja.setChecked(uso in valor)
                    fila.addWidget(caja)
                fila.addStretch()
            else:
                control = QLineEdit("" if valor is None else valor if campo.tipo == TEXTO else f"{valor:.10g}")
                if campo.tipo == NUMERO_OPCIONAL:
                    control.setPlaceholderText("vacío")
            if campo.ayuda:
                control.setToolTip(campo.ayuda)
            self.controles[campo.nombre] = control
            formulario.addRow(campo.etiqueta + ":", control)
        contenido = QWidget()
        contenido.setLayout(formulario)
        zona = QScrollArea()
        zona.setWidgetResizable(True)
        zona.setWidget(contenido)

        self.etiqueta_error = QLabel()
        self.etiqueta_error.setStyleSheet(f"color: {ROJO}")
        self.etiqueta_error.setWordWrap(True)
        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        botones.button(QDialogButtonBox.StandardButton.Ok).setText("Guardar")
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        principal = QVBoxLayout(self)
        principal.addWidget(zona, 1)
        principal.addWidget(self.etiqueta_error)
        principal.addWidget(botones)

    def _leer(self):
        """Copia del registro con lo escrito en el formulario, y los errores de formato."""
        copia = copy.deepcopy(self.original)
        errores = []
        for campo in CAMPOS[self.categoria]:
            control = self.controles[campo.nombre]
            if campo.tipo == SI_NO:
                valor = control.isChecked()
            elif campo.tipo == USOS:
                valor = [c.text() for c in control.findChildren(QCheckBox) if c.isChecked()]
            elif campo.tipo == TEXTO:
                valor = control.text().strip()
            else:
                texto = control.text().strip().replace(",", ".")
                try:
                    valor = float(texto) if texto else None
                except ValueError:
                    errores.append(f"«{campo.etiqueta}» no es un número.")
                    continue
                if valor is None and campo.tipo == NUMERO:
                    errores.append(f"Escriba «{campo.etiqueta}».")
                    continue
            setattr(copia, campo.nombre, valor)
        return copia, errores

    def accept(self):
        copia, errores = self._leer()
        if not errores:
            errores = validar(self.base, self.categoria, copia, self.original)
        if errores:
            self.etiqueta_error.setText("\n".join(errores))
            return
        self.registro = copia
        super().accept()


class DialogoBaseDatos(QDialog):
    """`base_cambiada` se emite cada vez que se guarda, importa o deja la base (el diseño se debe recalcular)."""

    base_cambiada = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("RiegoLibre · Base de datos de materiales")
        self.resize(1200, 680)

        self.etiqueta_estado = QLabel()
        self.etiqueta_estado.setWordWrap(True)
        self.etiqueta_estado.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        boton_importar = QPushButton("Importar base de IRRICAD (.mdb)…")
        boton_importar.clicked.connect(self.elegir_e_importar)
        boton_carpeta = QPushButton("Abrir carpeta")
        boton_carpeta.setToolTip("Carpeta donde se guarda la base y su copia de respaldo.")
        boton_carpeta.clicked.connect(self._abrir_carpeta)
        self.boton_generico = QPushButton("Volver al catálogo genérico")
        self.boton_generico.clicked.connect(self.volver_al_generico)
        fila_botones = QHBoxLayout()
        for boton in (boton_importar, boton_carpeta, self.boton_generico):
            fila_botones.addWidget(boton)
        fila_botones.addStretch()

        fila_edicion = QHBoxLayout()
        for texto, funcion in (("Agregar…", self.agregar), ("Editar…", self.editar),
                               ("Duplicar", self.duplicar_seleccion), ("Eliminar", self.eliminar)):
            boton = QPushButton(texto)
            boton.clicked.connect(funcion)
            fila_edicion.addWidget(boton)
        fila_edicion.addStretch()

        self.edit_buscar = QLineEdit()
        self.edit_buscar.setPlaceholderText("Buscar en la pestaña (descripción, código, proveedor…)")
        self.edit_buscar.setClearButtonEnabled(True)
        self.edit_buscar.textChanged.connect(self._filtrar)

        self.pestanas = QTabWidget()
        self.tablas = [_tabla(c) for c in (COLUMNAS_TUBERIAS, COLUMNAS_CINTAS, COLUMNAS_HIDRAULICOS,
                                           COLUMNAS_HIDRAULICOS)]
        for tabla in self.tablas:
            self.pestanas.addTab(tabla, "")
            tabla.cellDoubleClicked.connect(lambda _fila, _columna: self.editar())
        self.pestanas.currentChanged.connect(lambda _i: self._filtrar())

        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        botones.rejected.connect(self.reject)

        principal = QVBoxLayout(self)
        principal.addWidget(self.etiqueta_estado)
        principal.addLayout(fila_botones)
        principal.addLayout(fila_edicion)
        principal.addWidget(self.edit_buscar)
        principal.addWidget(self.pestanas, 1)
        principal.addWidget(botones)
        self.actualizar()

    # ------------------------------------------------------------ vista

    def actualizar(self):
        ruta = ruta_base_usuario()
        try:
            base = base_activa()
        except (OSError, ValueError, TypeError) as error:
            base = None
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo leer la base de datos:\n{ruta}\n\n{error}")
        if base is None:
            self.etiqueta_estado.setText(
                "<b>Sin base de datos propia.</b> El programa usa el catálogo genérico de RiegoLibre. Importe la "
                "base de IRRICAD que usa en sus proyectos, o agregue sus propios registros.")
            registros = ([], [], [], [])
        else:
            self.etiqueta_estado.setText(
                f"<b>Base de datos activa</b> ({base.origen or 'sin origen'})<br>{ruta}<br>"
                "El diseño elige las tuberías y los laterales con gotero de esta base.")
            registros = (base.tuberias, base.cintas, base.valvulas, base.hidraulicos)
        self.boton_generico.setEnabled(base is not None)
        for i, (tabla, titulo, lista) in enumerate(zip(self.tablas, TITULOS_PESTANAS, registros)):
            _llenar(tabla, lista)
            self.pestanas.setTabText(i, f"{titulo} ({len(lista)})")
        self._filtrar()

    def _filtrar(self):
        palabras = self.edit_buscar.text().casefold().split()
        tabla = self.pestanas.currentWidget()
        for fila in range(tabla.rowCount()):
            texto = " ".join(tabla.item(fila, c).text() for c in range(tabla.columnCount())).casefold()
            tabla.setRowHidden(fila, not all(p in texto for p in palabras))

    def _abrir_carpeta(self):
        carpeta = os.path.dirname(ruta_base_usuario())
        os.makedirs(carpeta, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(carpeta))

    # ------------------------------------------------------------ importar o dejar la base

    def elegir_e_importar(self):
        anterior = estilo.ajustes().value(CLAVE_MDB, "") or ""
        ruta, _ = QFileDialog.getOpenFileName(self, "Base de datos de IRRICAD", os.path.dirname(anterior), FILTRO_MDB)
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
            resultado = importar_mdb(ruta)
        except (ErrorMdb, OSError) as error:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo importar la base de datos:\n{error}")
            return
        QApplication.restoreOverrideCursor()
        self.actualizar()
        self.base_cambiada.emit()
        QMessageBox.information(self, "RiegoLibre", informe_importacion(resultado))

    def volver_al_generico(self):
        respuesta = QMessageBox.question(
            self, "RiegoLibre", "El programa volverá a usar el catálogo genérico de RiegoLibre.\n"
            "La base actual queda guardada como copia de respaldo (.bak).\n\n¿Continuar?")
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        desactivar_base()
        self.actualizar()
        self.base_cambiada.emit()

    # ------------------------------------------------------------ edición

    def _seleccionados(self):
        """(categoría, registros seleccionados) de la pestaña actual."""
        tabla = self.pestanas.currentWidget()
        filas = sorted({indice.row() for indice in tabla.selectionModel().selectedRows()})
        return CATEGORIAS[self.pestanas.currentIndex()], [tabla.registros[f] for f in filas]

    @staticmethod
    def _base_para_editar():
        """La base activa, o una vacía si todavía no hay (se crea al guardar el primer registro)."""
        try:
            return base_activa() or base_nueva()
        except (OSError, ValueError, TypeError):
            return base_nueva()

    def _guardar(self, base):
        try:
            guardar_base(base, ruta_base_usuario())
        except OSError as error:
            recargar_base()  # descarta los cambios hechos en memoria
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo guardar la base de datos:\n{error}")
        self.actualizar()
        self.base_cambiada.emit()

    def agregar(self):
        categoria = CATEGORIAS[self.pestanas.currentIndex()]
        base = self._base_para_editar()
        dialogo = DialogoRegistro(categoria, registro_nuevo(categoria, base), base, self, nuevo=True)
        if dialogo.exec() and dialogo.registro is not None:
            guardar_registro(base, categoria, dialogo.registro)
            self._guardar(base)

    def editar(self):
        categoria, elegidos = self._seleccionados()
        if len(elegidos) != 1:
            QMessageBox.information(self, "RiegoLibre", "Elija un solo registro para editarlo.")
            return
        base = self._base_para_editar()
        dialogo = DialogoRegistro(categoria, elegidos[0], base, self)
        if dialogo.exec() and dialogo.registro is not None:
            guardar_registro(base, categoria, dialogo.registro, original=elegidos[0])
            self._guardar(base)

    def duplicar_seleccion(self):
        categoria, elegidos = self._seleccionados()
        if not elegidos:
            QMessageBox.information(self, "RiegoLibre", "Elija los registros que quiere duplicar.")
            return
        base = self._base_para_editar()
        for registro in elegidos:
            guardar_registro(base, categoria, duplicar(base, categoria, registro))
        self._guardar(base)

    def eliminar(self):
        categoria, elegidos = self._seleccionados()
        if not elegidos:
            QMessageBox.information(self, "RiegoLibre", "Elija los registros que quiere eliminar.")
            return
        respuesta = QMessageBox.question(
            self, "RiegoLibre", f"Se eliminarán {len(elegidos)} registro(s) de «{TITULOS[categoria]}».\n"
            "La base anterior queda guardada como copia de respaldo (.bak).\n\n¿Continuar?")
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        base = self._base_para_editar()
        eliminar_registros(base, categoria, elegidos)
        self._guardar(base)
