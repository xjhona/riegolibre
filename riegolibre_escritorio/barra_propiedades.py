# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Barra de propiedades bajo la barra de iconos, como la segunda fila de IRRICAD: capa actual, color, grosor y tipo
de línea.

No guarda nada propio: maneja la «Barra de capas» (`BarraCapas`), así que elegir aquí la capa o cambiar su color
es lo mismo que hacerlo allá (y la barra de capas avisa a la ventana para redibujar).
"""

from PySide6.QtCore import QSize
from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QLabel, QToolBar, QToolButton

from .barra_capas import COL_NOMBRE, BarraCapas, _muestra
from .capas import CAPAS, CAPAS_IMAGEN, TIPOS_LINEA
from .iconos import muestra_linea


class BarraPropiedades(QToolBar):
    def __init__(self, barra_capas: BarraCapas, parent=None):
        super().__init__("Propiedades", parent)
        self.setObjectName("propiedades")
        self.setMovable(False)
        self.barra = barra_capas
        self._cargando = False

        self.addWidget(QLabel(" Capa: "))
        self.combo_capa = QComboBox()
        self.combo_capa.setToolTip("Capa actual (la misma que se elige en la barra de capas)")
        self.combo_capa.setMinimumContentsLength(16)
        for nombre, (color, _, _, descripcion) in CAPAS.items():
            self.combo_capa.addItem(_muestra(color), nombre, nombre)
            self.combo_capa.setItemData(self.combo_capa.count() - 1, descripcion, 3)  # 3: ToolTipRole
        self.combo_capa.activated.connect(self._elegir_capa)
        self.addWidget(self.combo_capa)

        self.boton_color = QToolButton()
        self.boton_color.setToolTip("Color de la capa")
        self.boton_color.setIconSize(QSize(28, 14))
        self.boton_color.clicked.connect(self.barra._elegir_color)
        self.accion_color = self.addWidget(self.boton_color)

        self.caja_ancho = QDoubleSpinBox()
        self.caja_ancho.setRange(0.1, 12.0)
        self.caja_ancho.setSingleStep(0.2)
        self.caja_ancho.setDecimals(1)
        self.caja_ancho.setSuffix(" px")
        self.caja_ancho.setToolTip("Grosor de la línea de la capa")
        self.caja_ancho.valueChanged.connect(self._cambiar_ancho)
        self.accion_ancho = self.addWidget(self.caja_ancho)

        self.combo_linea = QComboBox()
        self.combo_linea.setToolTip("Tipo de línea de la capa")
        self.combo_linea.setIconSize(QSize(48, 12))
        for clave, texto in TIPOS_LINEA.items():
            self.combo_linea.addItem(texto, clave)
        self.combo_linea.activated.connect(self._cambiar_linea)
        self.accion_linea = self.addWidget(self.combo_linea)

        self.etiqueta_imagen = QLabel()
        self.accion_imagen = self.addWidget(self.etiqueta_imagen)

        barra_capas.capa_elegida.connect(lambda _=None: self.refrescar())
        barra_capas.estilo_cambiado.connect(lambda _=None: self.refrescar())
        self.refrescar()

    def capa(self):
        return self.barra.capa_actual()

    def refrescar(self):
        """Muestra la capa elegida en la barra de capas y sus propiedades."""
        nombre = self.capa()
        estilos = self.barra.estilos
        habilitado = bool(nombre and estilos)
        for control in (self.combo_capa, self.boton_color, self.caja_ancho, self.combo_linea):
            control.setEnabled(habilitado)
        if not habilitado:
            return
        estilo = estilos[nombre]
        self._cargando = True
        try:
            for fila, capa in enumerate(CAPAS):
                if capa not in CAPAS_IMAGEN:
                    self.combo_capa.setItemIcon(fila, _muestra(estilos[capa]["color"]))
            self.combo_capa.setCurrentIndex(list(CAPAS).index(nombre))
            es_imagen = nombre in CAPAS_IMAGEN
            for accion in (self.accion_color, self.accion_ancho, self.accion_linea):
                accion.setVisible(not es_imagen)
            self.accion_imagen.setVisible(es_imagen)
            if es_imagen:
                self.etiqueta_imagen.setText(f"  Transparencia {int(estilo.get('transparencia', 0))} % "
                                             "(se cambia en la barra de capas)")
                return
            self.boton_color.setIcon(_muestra(estilo["color"], 28, 14))
            self.caja_ancho.setValue(float(estilo["ancho"]))
            for i in range(self.combo_linea.count()):
                self.combo_linea.setItemIcon(i, muestra_linea(estilo["color"], self.combo_linea.itemData(i)))
            self.combo_linea.setCurrentIndex(max(0, self.combo_linea.findData(estilo["linea"])))
        finally:
            self._cargando = False

    # ------------------------------------------------------------ cambios (los hace la barra de capas)

    def _elegir_capa(self, fila):
        self.barra.tabla.setCurrentCell(fila, COL_NOMBRE)

    def _cambiar_ancho(self, valor):
        if not self._cargando:
            self.barra.caja_ancho.setValue(valor)

    def _cambiar_linea(self, indice):
        if not self._cargando:
            self.barra.combo_linea.setCurrentIndex(indice)
