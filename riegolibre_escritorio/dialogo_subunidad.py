# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Ventana «Resultados de la subunidad»: el panel de resultados de la ventana «Subunidad» del complemento.

Pestañas Resumen (datos y gráfico de presiones a lo largo del portalateral), Diámetros del portalateral (cada
tubería evaluada y por qué cumple o no) y Laterales (presión y caudal en cada conexión). Los parámetros de la
subunidad se cambian en el «Bloque de goteo» del lote; aquí solo se ven los resultados.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView,
                               QLabel, QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget,
                               QTextBrowser, QVBoxLayout, QWidget)

from riegolibre.nucleo import incumplimientos
from riegolibre.nucleo.graficos import dibujar_perfil_subunidad, puntos_perfil_subunidad, referencia_emisor
from riegolibre.nucleo.memoria import avisos_subunidad, descripcion_telescopico

from .estilo import VERDE, html_avisos, html_estado, html_tabla, lienzo_grafico, pintar_figura

M_POR_BAR = 10.197
COLUMNAS_DIAMETROS = ["Tubería", "DI (mm)", "Presión entrada (m)", "Velocidad (m/s)", "Var. caudal", "EU (%)",
                      "Resultado"]
COLUMNAS_LATERALES = ["Rama", "Posición (m)", "Laterales", "Presión portalateral (m)", "Caudal (L/h)",
                      "Presión mín. emisor (m)", "Presión máx. emisor (m)", "Caudal mín. emisor (L/h)",
                      "Fuera de rango"]


def nombre_rama(resultado, rama) -> str:
    if len(resultado.ramas) == 1:
        return "Única"
    return "Hacia el final" if rama.sentido > 0 else "Hacia el inicio"


def filas_resumen(s) -> list:
    """(dato, valor en HTML) del resumen de una subunidad calculada (`motor.Subunidad`)."""
    diseno = s.diseno
    r, tuberia = diseno.resultado, diseno.tuberia
    presiones = [p for rama in r.ramas for p in rama.presiones_m]
    q = r.caudal_total_lh
    area = s.bloque.area_regada_m2
    laterales = sum(len(c.laterales) for rama in diseno.subunidad.ramas for c in rama.conexiones)
    modo = "automática" if diseno.automatica else "elegida"
    return [
        ("Lote / turno", f"{s.lote} / {s.turno}"),
        ("Tubería del portalateral", f"<b>{tuberia.nombre}</b> ({modo})" if not diseno.telescopico
         else f"<b>Telescópico</b> ({modo}): {descripcion_telescopico(diseno)} desde la válvula"),
        ("Presión en la entrada (válvula)",
         f"<b>{r.presion_entrada_m:.2f} m</b> ({r.presion_entrada_m / M_POR_BAR:.2f} bar)"),
        ("Caudal de la subunidad", f"<b>{q:,.0f} L/h</b> ({q / 3600:.2f} L/s · {q / 1000:.2f} m³/h)"),
        ("Laterales / emisores", f"{laterales} / {r.numero_emisores:,}"),
        ("Área", f"{area / 10000:.3f} ha (regada)"),
        ("Precipitación horaria", f"{q / area:.2f} mm/h" if area else "—"),
        ("Velocidad máxima en portalateral", f"{r.velocidad_max_ms:.2f} m/s"),
        ("Pérdida por fricción en portalateral", f"{r.perdida_friccion_max_m:.2f} m"),
        ("Presión en entrada de laterales", f"{min(presiones):.2f} – {max(presiones):.2f} m"),
        ("Presión en emisores (mín. / máx.)", f"{r.presion_min_emisor_m:.2f} / {r.presion_max_emisor_m:.2f} m"),
        ("Caudal de emisores (mín. / medio / máx.)",
         f"{r.caudal_min_lh:.3f} / {r.caudal_medio_lh:.3f} / {r.caudal_max_lh:.3f} L/h"),
        ("Variación de caudal", f"{r.variacion_caudal:.1%}"),
        ("Uniformidad de emisión (EU)", f"{r.uniformidad_emision:.1f} %"),
        ("Emisores fuera de rango", f"{r.emisores_fuera_de_rango}"),
    ]


def filas_laterales(resultado) -> list:
    """Filas de la pestaña Laterales, de la rama del inicio a la del final."""
    filas = []
    for rama in resultado.ramas:
        nombre = nombre_rama(resultado, rama)
        for i, d in enumerate(rama.distancias_m):
            n = len(rama.laterales[i]) if rama.laterales else ""
            filas.append((rama.sentido * d, [
                nombre, f"{rama.sentido * d:.1f}", f"{n}", f"{rama.presiones_m[i]:.2f}",
                f"{rama.caudales_lh[i]:.1f}", f"{rama.h_min_m[i]:.2f}", f"{rama.h_max_m[i]:.2f}",
                f"{rama.q_min_lh[i]:.3f}", "Sí" if rama.fuera_de_rango[i] else "No"]))
    return [valores for _, valores in sorted(filas, key=lambda f: f[0])]


def _tabla(columnas):
    tabla = QTableWidget(0, len(columnas))
    tabla.setHorizontalHeaderLabels(columnas)
    tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    tabla.verticalHeader().setVisible(False)
    tabla.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    tabla.horizontalHeader().setStretchLastSection(True)
    return tabla


class DialogoSubunidad(QDialog):
    """Resultados de una subunidad del proyecto; la lista de arriba cambia de subunidad."""

    def __init__(self, proyecto, parent=None):
        super().__init__(parent)
        self.setWindowTitle("RiegoLibre · Resultados de la subunidad")
        self.resize(980, 720)
        self.proyecto = proyecto
        self.subunidad = None

        self.combo = QComboBox()
        self.combo.setMinimumContentsLength(30)
        self.combo.currentIndexChanged.connect(self._elegida)
        self.boton_bloque = QPushButton("Bloque de goteo del lote…")
        self.boton_bloque.setToolTip("Cambiar los parámetros del lote de esta subunidad")
        arriba = QHBoxLayout()
        arriba.addWidget(QLabel("Subunidad:"))
        arriba.addWidget(self.combo, 1)
        arriba.addWidget(self.boton_bloque)

        self.pestanas = QTabWidget()
        self.texto = QTextBrowser()
        resumen = QSplitter(Qt.Orientation.Vertical)
        resumen.addWidget(self.texto)
        self.figura, self.lienzo = lienzo_grafico()
        if self.lienzo is not None:
            resumen.addWidget(self.lienzo)
        else:
            resumen.addWidget(QLabel("Para ver el gráfico de presiones instale matplotlib "
                                     "(python -m pip install matplotlib)."))
        resumen.setSizes([330, 330])
        self.pestanas.addTab(resumen, "Resumen")
        self.tabla_diametros = _tabla(COLUMNAS_DIAMETROS)
        self.pestanas.addTab(self.tabla_diametros, "Diámetros del portalateral")
        self.tabla_laterales = _tabla(COLUMNAS_LATERALES)
        self.pestanas.addTab(self.tabla_laterales, "Laterales")

        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        botones.rejected.connect(self.close)
        disposicion = QVBoxLayout(self)
        disposicion.addLayout(arriba)
        disposicion.addWidget(self.pestanas, 1)
        disposicion.addWidget(botones)
        self.actualizar()

    def actualizar(self, proyecto=None, nombre=None):
        """Vuelve a llenar la lista (tras recalcular) y muestra la subunidad `nombre` o la que estaba."""
        if proyecto is not None:
            self.proyecto = proyecto
        nombre = nombre or (self.subunidad.nombre if self.subunidad else None)
        nombres = [s.nombre for s in self.proyecto.subunidades]
        self.combo.blockSignals(True)
        self.combo.clear()
        self.combo.addItems(nombres)
        self.combo.blockSignals(False)
        indice = nombres.index(nombre) if nombre in nombres else (0 if nombres else -1)
        self.combo.setCurrentIndex(indice)
        self._elegida(indice)

    def mostrar_subunidad(self, nombre: str):
        indice = self.combo.findText(nombre, Qt.MatchFlag.MatchExactly)
        if indice >= 0:
            self.combo.setCurrentIndex(indice)

    def _elegida(self, indice):
        subunidades = self.proyecto.subunidades
        self.subunidad = subunidades[indice] if 0 <= indice < len(subunidades) else None
        self.boton_bloque.setEnabled(self.subunidad is not None)
        if self.subunidad is None:
            self.texto.setHtml("<p>No hay subunidades calculadas: dibuje o importe los lotes.</p>")
            self.tabla_diametros.setRowCount(0)
            self.tabla_laterales.setRowCount(0)
            if self.figura is not None:
                self.figura.clear()
                self.lienzo.draw()
            return
        s = self.subunidad
        diseno = s.diseno
        lateral = diseno.subunidad.ramas[0].conexiones[0].laterales[0]
        motivos = incumplimientos(diseno.resultado, s.criterios, diseno.tuberia)
        avisos = avisos_subunidad(diseno, s.criterios, lateral.tuberia, s.avisos)
        self.texto.setHtml(f"<h3>{s.nombre} — {html_estado(not motivos)}</h3>" + html_tabla(filas_resumen(s))
                           + html_avisos(avisos))
        self._llenar_diametros(diseno)
        self._llenar(self.tabla_laterales, filas_laterales(diseno.resultado), derecha=range(1, 8))
        if self.figura is not None:
            r = diseno.resultado
            dibujar_perfil_subunidad(self.figura, puntos_perfil_subunidad(r), r.presion_entrada_m,
                                     *referencia_emisor(lateral.emisor))
            pintar_figura(self.figura)
            self.lienzo.draw()

    def _llenar_diametros(self, diseno):
        filas = []
        for e in diseno.evaluaciones:
            r = e.resultado
            valores = [e.tuberia.nombre, f"{e.tuberia.diametro_interior_mm:.1f}"]
            valores += (["—"] * 4 if r is None else
                        [f"{r.presion_entrada_m:.2f}", f"{r.velocidad_max_ms:.2f}", f"{r.variacion_caudal:.1%}",
                         f"{r.uniformidad_emision:.1f}"])
            valores.append("✔ cumple" if e.cumple else "✘ " + "; ".join(e.motivos))
            filas.append(valores)
        self._llenar(self.tabla_diametros, filas, derecha=range(1, 6))
        for fila, e in enumerate(diseno.evaluaciones):
            for columna in range(self.tabla_diametros.columnCount()):
                item = self.tabla_diametros.item(fila, columna)
                if e.cumple:
                    item.setForeground(QColor(VERDE))
                if e.tuberia is diseno.tuberia:
                    fuente = QFont(item.font())
                    fuente.setBold(True)
                    item.setFont(fuente)
                if fila == diseno.elegida:
                    item.setBackground(QColor(46, 125, 50, 40))

    @staticmethod
    def _llenar(tabla, filas, derecha=()):
        tabla.setRowCount(len(filas))
        for i, valores in enumerate(filas):
            for j, valor in enumerate(valores):
                item = QTableWidgetItem(valor)
                if j in derecha:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                tabla.setItem(i, j, item)
