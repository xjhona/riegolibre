# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Ventana «Base de datos de materiales» del programa: ver, buscar y editar la base, como la del complemento.

Cuatro pestañas (tuberías, laterales con gotero, válvulas y otros hidráulicos) con «Agregar…», «Editar…» (también
doble clic), «Duplicar» y «Eliminar». El formulario de cada registro se arma con `riegolibre.nucleo.edicion_base`
(los mismos campos y validaciones del complemento). La base es la del proyecto abierto (la copia que guarda su
archivo): editarla cambia solo este proyecto; «Guardar en la biblioteca» la deja también para otros. Desde aquí se
puede importar un .mdb a la biblioteca, elegir otra base de la biblioteca o volver al catálogo genérico.

Con `biblioteca=<nombre>` (botón «Editar…» de la biblioteca) edita en cambio esa base de la biblioteca: cada cambio
se guarda en su archivo (la versión anterior queda como «.bak») y el proyecto abierto no cambia (conserva su copia).
"""

import copy
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea, QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from riegolibre.nucleo.base_datos import (base_del_equipo, cargar_de_biblioteca, existe_en_biblioteca,
                                          guardar_en_biblioteca, hacer_predeterminada, nombre_sugerido)
from riegolibre.nucleo.edicion_base import (CAMPOS, CATEGORIAS, NUMERO, NUMERO_OPCIONAL, SI_NO, TEXTO, TITULOS, USOS,
                                            USOS_TUBERIA, base_nueva, duplicar, eliminar_registros,
                                            guardar_registro, registro_nuevo, validar)

from .dialogo_biblioteca import (DialogoBiblioteca, descripcion_base, informe_importacion, pedir_e_importar,
                                 pedir_nombre_y_guardar, resumen_base)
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
    """`proyecto`: el proyecto abierto, cuya base se edita. `base_cambiada` se emite cada vez que la base del
    proyecto cambia (el diseño se debe recalcular).

    `biblioteca`: nombre de una base de la biblioteca para editarla a ella en vez de la del proyecto (lanza OSError o
    ValueError si no se puede leer). En ese modo nunca se emite `base_cambiada`.
    """

    base_cambiada = Signal()

    def __init__(self, proyecto, parent=None, biblioteca: Optional[str] = None):
        super().__init__(parent)
        self.proyecto = proyecto
        self.nombre_biblioteca = biblioteca
        self.base_biblioteca = cargar_de_biblioteca(biblioteca) if biblioteca else None
        self._actualizar_predeterminada = None  # en modo biblioteca: la respuesta a «¿también la predeterminada?»
        self._aviso_proyecto_dado = False
        if self.en_biblioteca:
            self.setWindowTitle(f"RiegoLibre · Base de datos de la biblioteca: {biblioteca}")
        else:
            self.setWindowTitle("RiegoLibre · Base de datos de materiales")
        self.resize(1200, 680)

        self.etiqueta_estado = QLabel()
        self.etiqueta_estado.setWordWrap(True)
        self.etiqueta_estado.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.boton_importar = QPushButton("Importar base (.mdb)…")
        self.boton_importar.setToolTip("Importa una base de componentes de Access a la biblioteca y la usa en el "
                                       "proyecto")
        self.boton_importar.clicked.connect(lambda: self.elegir_e_importar())
        self.boton_biblioteca = QPushButton("Biblioteca…")
        self.boton_biblioteca.setToolTip("Elegir otra base para el proyecto, o la predeterminada de los proyectos "
                                         "nuevos")
        self.boton_biblioteca.clicked.connect(self.abrir_biblioteca)
        self.boton_guardar_biblioteca = QPushButton("Guardar en la biblioteca…")
        self.boton_guardar_biblioteca.setToolTip("Guarda una copia de esta base (con sus cambios) en la biblioteca, "
                                                 "para usarla en otros proyectos")
        self.boton_guardar_biblioteca.clicked.connect(self.guardar_en_biblioteca)
        self.boton_generico = QPushButton("Volver al catálogo genérico")
        self.boton_generico.clicked.connect(self.volver_al_generico)
        fila_botones = QHBoxLayout()
        for boton in (self.boton_importar, self.boton_biblioteca, self.boton_guardar_biblioteca,
                      self.boton_generico):
            fila_botones.addWidget(boton)
            boton.setVisible(not self.en_biblioteca)  # en modo biblioteca no aplican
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

    @property
    def en_biblioteca(self) -> bool:
        """True si se edita una base de la biblioteca y no la del proyecto."""
        return self.nombre_biblioteca is not None

    # ------------------------------------------------------------ vista

    def actualizar(self):
        base = self.base_biblioteca if self.en_biblioteca else self.proyecto.base
        if self.en_biblioteca:
            self.etiqueta_estado.setText(
                f"<b>Base de datos de la biblioteca:</b> {self.nombre_biblioteca} ({resumen_base(base)})<br>"
                "Cada cambio se guarda en la biblioteca (la versión anterior queda como copia de respaldo .bak). "
                "Los proyectos que la usan conservan su copia hasta que la actualicen.")
            registros = (base.tuberias, base.cintas, base.valvulas, base.hidraulicos)
        elif base is None:
            self.etiqueta_estado.setText(
                "<b>El proyecto usa el catálogo genérico de RiegoLibre.</b> Importe una base de componentes "
                "(.mdb), elija una de la biblioteca o agregue sus propios registros.")
            registros = ([], [], [], [])
        else:
            biblioteca = ("Está en la biblioteca con este nombre." if existe_en_biblioteca(base.nombre)
                          else "No está en la biblioteca.")
            self.etiqueta_estado.setText(
                f"<b>Base de datos del proyecto:</b> {descripcion_base(base)} ({resumen_base(base)})<br>"
                f"El diseño elige las tuberías y los laterales con gotero de esta base. Los cambios quedan en este "
                f"proyecto. {biblioteca}")
            registros = (base.tuberias, base.cintas, base.valvulas, base.hidraulicos)
        self.boton_generico.setEnabled(base is not None)
        self.boton_guardar_biblioteca.setEnabled(base is not None)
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

    # ------------------------------------------------------------ importar, elegir o dejar la base

    def _cambio(self):
        self.actualizar()
        self.base_cambiada.emit()

    def elegir_e_importar(self, ruta: Optional[str] = None):
        resultado = pedir_e_importar(self, ruta)
        if resultado is None:
            return
        self.proyecto.cambiar_base(cargar_de_biblioteca(resultado.base.nombre))
        self._cambio()
        QMessageBox.information(self, "RiegoLibre", informe_importacion(resultado) +
                                "\n\nEl proyecto usa ahora esta base.")

    def abrir_biblioteca(self):
        dialogo = DialogoBiblioteca(self.proyecto, self)
        dialogo.base_cambiada.connect(self._cambio)
        dialogo.exec()
        dialogo.deleteLater()
        self.actualizar()  # pudo cambiar el nombre o la predeterminada

    def guardar_en_biblioteca(self):
        if self.proyecto.base is not None and pedir_nombre_y_guardar(self, self.proyecto.base):
            self.actualizar()

    def volver_al_generico(self):
        respuesta = QMessageBox.question(
            self, "RiegoLibre", "El proyecto usará el catálogo genérico de RiegoLibre. Su base actual se quita del "
            "proyecto (si la editó y quiere conservarla, guárdela antes en la biblioteca).\n\n¿Continuar?")
        if respuesta != QMessageBox.StandardButton.Yes:
            return
        self.proyecto.cambiar_base(None)
        self._cambio()

    # ------------------------------------------------------------ edición

    def _seleccionados(self):
        """(categoría, registros seleccionados) de la pestaña actual."""
        tabla = self.pestanas.currentWidget()
        filas = sorted({indice.row() for indice in tabla.selectionModel().selectedRows()})
        return CATEGORIAS[self.pestanas.currentIndex()], [tabla.registros[f] for f in filas]

    def _base_para_editar(self):
        """La base de la biblioteca que se edita; si no, la del proyecto, o una vacía si usa el catálogo genérico
        (queda en el proyecto al guardar)."""
        if self.en_biblioteca:
            return self.base_biblioteca
        return self.proyecto.base or base_nueva()

    def _guardar(self, base):
        """La base editada queda como la del proyecto (se guarda con él), o se escribe en la biblioteca."""
        if self.en_biblioteca:
            self._guardar_en_biblioteca(base)
            return
        self.proyecto.cambiar_base(base)
        self._cambio()

    def _guardar_en_biblioteca(self, base):
        nombre = self.nombre_biblioteca
        try:
            guardar_en_biblioteca(base, nombre)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "RiegoLibre",
                                f"No se pudo guardar la base «{nombre}» en la biblioteca:\n{error}")
            try:  # la tabla vuelve a mostrar lo que hay en el archivo
                self.base_biblioteca = cargar_de_biblioteca(nombre)
            except (OSError, ValueError, TypeError):
                pass
            self.actualizar()
            return
        self.actualizar()
        self._actualizar_la_predeterminada(base)
        self._avisar_al_proyecto()

    def _es_predeterminada(self) -> bool:
        try:
            predeterminada = base_del_equipo()
        except (OSError, ValueError, TypeError):
            return False
        return predeterminada is not None and nombre_sugerido(predeterminada) == self.nombre_biblioteca

    def _actualizar_la_predeterminada(self, base):
        """Si la base editada es la predeterminada del equipo, pregunta una vez si también se actualiza esa."""
        if self._actualizar_predeterminada is None:
            if not self._es_predeterminada():
                return
            respuesta = QMessageBox.question(
                self, "RiegoLibre", f"«{self.nombre_biblioteca}» es la base predeterminada para los proyectos "
                "nuevos (y la que usa el complemento de QGIS).\n\n¿Actualizar también la predeterminada con estos "
                "cambios? (se pregunta una sola vez mientras esta ventana siga abierta)")
            self._actualizar_predeterminada = respuesta == QMessageBox.StandardButton.Yes
        if self._actualizar_predeterminada:
            try:
                hacer_predeterminada(base)
            except (OSError, ValueError) as error:
                QMessageBox.warning(self, "RiegoLibre", f"No se pudo actualizar la base predeterminada:\n{error}")

    def _avisar_al_proyecto(self):
        """Si el proyecto abierto usa una base con este nombre, avisa (una vez) que conserva su copia."""
        base = getattr(self.proyecto, "base", None)
        if self._aviso_proyecto_dado or base is None or base.nombre != self.nombre_biblioteca:
            return
        self._aviso_proyecto_dado = True
        QMessageBox.information(
            self, "RiegoLibre", f"El proyecto abierto usa una copia de «{self.nombre_biblioteca}» y la conserva sin "
            "estos cambios. Para traerlos: «Configuración → Riego: diseño → Actualizar desde la biblioteca».")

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
