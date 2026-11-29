# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Ventana «Exportar a DXF»: qué capas de la barra de capas van al DXF (por omisión, las que se ven en el mapa)."""

from typing import Dict, List

from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
                               QPushButton, QVBoxLayout)

from .capas import CAPAS, CAPAS_IMAGEN
from .exportar_dxf import nombre_capa


class DialogoExportarDxf(QDialog):
    def __init__(self, estilos: Dict[str, dict], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Exportar a DXF")
        explicacion = QLabel("Cada capa del diseño pasa al DXF como una capa con su color, tipo de línea y grosor, en "
                             "las coordenadas UTM del proyecto (metros). Las válvulas llevan como atributos la "
                             "subunidad, el turno, la presión y el caudal.")
        explicacion.setWordWrap(True)
        grupo = QGroupBox("Capas")
        rejilla = QGridLayout(grupo)
        self.casillas: Dict[str, QCheckBox] = {}
        exportables = [c for c in CAPAS if c not in CAPAS_IMAGEN]
        mitad = (len(exportables) + 1) // 2
        for i, capa in enumerate(exportables):
            casilla = QCheckBox(nombre_capa(capa))
            casilla.setToolTip(CAPAS[capa][3])
            casilla.setChecked(bool(estilos.get(capa, {}).get("visible", True)))
            rejilla.addWidget(casilla, i % mitad, i // mitad)
            self.casillas[capa] = casilla
        todas, ninguna = QPushButton("Todas"), QPushButton("Ninguna")
        todas.clicked.connect(lambda: self._marcar(True))
        ninguna.clicked.connect(lambda: self._marcar(False))
        fila = QHBoxLayout()
        fila.addWidget(todas)
        fila.addWidget(ninguna)
        fila.addStretch()
        nota = QLabel("La imagen satelital no se exporta.")
        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        botones.button(QDialogButtonBox.StandardButton.Ok).setText("Exportar…")
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        disposicion = QVBoxLayout(self)
        disposicion.addWidget(explicacion)
        disposicion.addWidget(grupo)
        disposicion.addLayout(fila)
        disposicion.addWidget(nota)
        disposicion.addWidget(botones)
        self.resize(460, 0)

    def _marcar(self, marcado: bool):
        for casilla in self.casillas.values():
            casilla.setChecked(marcado)

    def capas(self) -> List[str]:
        return [capa for capa, casilla in self.casillas.items() if casilla.isChecked()]
