# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Ventana «Memoria de cálculo» del programa: datos del documento, vista previa y exportación a PDF, ODT y HTML.

Como la del complemento: el documento es el de `riegolibre.nucleo.memoria` (el mismo del complemento y del
servidor MCP), con los resúmenes de las subunidades y de la red calculadas (`informes.datos_memoria`), los
gráficos de presiones (matplotlib, si está instalado), el plano general (el mapa del programa, que dibuja la
ventana) y el presupuesto de la ventana de materiales.
"""

import base64
import os
import re
from datetime import date

from PySide6.QtCore import QMarginsF, Qt, QUrl, Signal
from PySide6.QtGui import QImage, QPageLayout, QPageSize, QPdfWriter, QTextDocument, QTextDocumentWriter
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
                               QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QTextBrowser,
                               QVBoxLayout, QWidget)

from riegolibre.nucleo.memoria import graficos_memoria, memoria_html

from . import VERSION, estilo, informes
from .dialogo_materiales import ajustes_de_precios
from .estilo import ROJO

AJUSTE_PROYECTISTA = "memoria/proyectista"
FILTROS = {"PDF (*.pdf)": ".pdf", "Word / LibreOffice (*.odt)": ".odt", "Página web (*.html)": ".html"}
# La vista previa es una hoja blanca en cualquier tema: el CSS del documento fija el color del texto para el papel.
ESTILO_PAPEL = "QTextBrowser { background-color: #ffffff; color: #212121; }"


class DialogoMemoria(QDialog):
    """`plano`: función sin argumentos que devuelve el PNG del plano general (o None).
    `modificado` se emite cuando cambian los datos del documento guardados en el proyecto."""

    modificado = Signal()

    def __init__(self, proyecto, plano=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("RiegoLibre · Memoria de cálculo")
        self.resize(1200, 820)
        self.proyecto = proyecto
        self.plano = plano
        self.datos_memoria = None
        self.imagenes = {}  # clave -> PNG (bytes)

        grupo_datos = QGroupBox("Datos del documento")
        formulario = QFormLayout(grupo_datos)
        self.controles = {c: QLineEdit() for c in informes.CAMPOS_MEMORIA if c != "notas"}
        self.edit_fecha = QLineEdit(f"{date.today():%d/%m/%Y}")
        for clave, etiqueta in (("titulo", "Título:"), ("proyecto", "Proyecto:"), ("cliente", "Cliente:"),
                                ("ubicacion", "Ubicación:"), ("proyectista", "Proyectista:")):
            formulario.addRow(etiqueta, self.controles[clave])
        formulario.addRow("Fecha:", self.edit_fecha)
        self.edit_notas = QPlainTextEdit()
        self.edit_notas.setPlaceholderText("Observaciones y recomendaciones que se añaden al final.")
        self.edit_notas.setMaximumHeight(120)
        formulario.addRow("Observaciones:", self.edit_notas)

        grupo_contenido = QGroupBox("Contenido")
        capa_contenido = QVBoxLayout(grupo_contenido)
        self.check_mapa = QCheckBox("Plano general (capas visibles del mapa)")
        self.check_graficos = QCheckBox("Gráficos de presiones")
        self.check_presupuesto = QCheckBox("Presupuesto (lista de precios de la ventana de materiales)")
        self.check_detalle = QCheckBox("Detalle de todas las partidas del presupuesto")
        for control in (self.check_mapa, self.check_graficos, self.check_presupuesto, self.check_detalle):
            control.setChecked(True)
            capa_contenido.addWidget(control)
        self.check_mapa.setEnabled(plano is not None)
        self.check_presupuesto.toggled.connect(self.check_detalle.setEnabled)

        self.etiqueta_estado = QLabel()
        self.etiqueta_estado.setWordWrap(True)
        self.etiqueta_estado.setTextFormat(Qt.TextFormat.RichText)
        boton_actualizar = QPushButton("Actualizar vista previa")
        boton_actualizar.clicked.connect(self.actualizar)

        izquierda = QWidget()
        capa_izquierda = QVBoxLayout(izquierda)
        capa_izquierda.addWidget(grupo_datos)
        capa_izquierda.addWidget(grupo_contenido)
        capa_izquierda.addWidget(boton_actualizar)
        capa_izquierda.addWidget(self.etiqueta_estado)
        capa_izquierda.addStretch()
        izquierda.setMinimumWidth(360)
        izquierda.setMaximumWidth(460)

        self.vista = QTextBrowser()
        self.vista.setOpenLinks(False)
        self.vista.setStyleSheet(ESTILO_PAPEL)
        divisor = QSplitter(Qt.Orientation.Horizontal)
        divisor.addWidget(izquierda)
        divisor.addWidget(self.vista)
        divisor.setStretchFactor(1, 1)

        botones = QHBoxLayout()
        botones.addWidget(QLabel("La memoria se arma con los resultados calculados en el proyecto."))
        botones.addStretch()
        boton_exportar = QPushButton("Exportar…")
        boton_exportar.clicked.connect(self._elegir_exportacion)
        boton_cerrar = QPushButton("Cerrar")
        boton_cerrar.clicked.connect(self.close)
        botones.addWidget(boton_exportar)
        botones.addWidget(boton_cerrar)

        principal = QVBoxLayout(self)
        principal.addWidget(divisor)
        principal.addLayout(botones)
        self.cargar_campos()

    def showEvent(self, evento):  # noqa: N802 (nombre de Qt)
        super().showEvent(evento)
        self.actualizar()

    # ------------------------------------------------------------ campos

    def cargar_campos(self, proyecto=None):
        """Datos del documento guardados en el proyecto (o los de por omisión)."""
        if proyecto is not None:
            self.proyecto = proyecto
        valores = informes.campos_memoria(self.proyecto, estilo.ajustes().value(AJUSTE_PROYECTISTA, "") or "")
        for clave, control in self.controles.items():
            control.setText(valores[clave])
        self.edit_notas.setPlainText(valores["notas"])

    def campos(self) -> dict:
        valores = {clave: control.text().strip() for clave, control in self.controles.items()}
        valores["notas"] = self.edit_notas.toPlainText()
        return valores

    def _guardar_campos(self):
        valores = self.campos()
        if informes.guardar_campos_memoria(self.proyecto, valores):
            self.modificado.emit()
        if valores["proyectista"]:
            estilo.ajustes().setValue(AJUSTE_PROYECTISTA, valores["proyectista"])

    # ------------------------------------------------------------ contenido

    def _datos(self):
        presupuesto, aviso = None, None
        if self.check_presupuesto.isChecked():
            ruta, moneda, desperdicio = ajustes_de_precios()
            try:
                presupuesto = informes.presupuesto_del_proyecto(self.proyecto, ruta, moneda, desperdicio)
            except (OSError, ValueError, UnicodeDecodeError) as error:
                aviso = f"No se pudo leer la lista de precios: {error}"
            if presupuesto is not None:
                presupuesto.detalle = self.check_detalle.isChecked()
        datos = informes.datos_memoria(self.proyecto, self.campos(), self.edit_fecha.text().strip(), presupuesto,
                                       version=f"escritorio {VERSION}")
        if aviso:
            datos.avisos.append(aviso)
        return datos

    def actualizar(self):
        """Vuelve a leer los resultados del proyecto y regenera la vista previa."""
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self._guardar_campos()
            self.datos_memoria = datos = self._datos()
            self.imagenes = {}
            if self.check_mapa.isChecked() and self.plano is not None and (datos.subunidades or datos.red):
                mapa = self.plano()
                if mapa:
                    self.imagenes["mapa"] = mapa
            if self.check_graficos.isChecked():
                self.imagenes.update(graficos_memoria(datos))
            self.vista.setDocument(self._documento())
        finally:
            QApplication.restoreOverrideCursor()
        self._mostrar_estado(datos)

    def _mostrar_estado(self, datos):
        if not datos.subunidades and datos.red is None:
            self.etiqueta_estado.setText(
                f"<span style='color:{ROJO}'>No hay resultados de diseño en el proyecto. Dibuje o importe los "
                "lotes y calcule la red principal; luego pulse <i>Actualizar vista previa</i>.</span>")
            return
        partes = [f"{len(datos.subunidades)} subunidades",
                  "red principal y bomba" if datos.red else "sin red principal"]
        if datos.presupuesto is not None:
            partes.append(f"presupuesto con {len(datos.presupuesto.partidas)} partidas")
        elif self.check_presupuesto.isChecked():
            partes.append("sin presupuesto (abra una lista de precios en la ventana de materiales)")
        if self.check_graficos.isChecked() and not any(c != "mapa" for c in self.imagenes):
            partes.append("sin gráficos (instale matplotlib)")
        texto = "Incluye: " + ", ".join(partes) + "."
        if datos.avisos:
            texto += f"<br><span style='color:{ROJO}'>" + "<br>".join("⚠ " + a for a in datos.avisos) + "</span>"
        self.etiqueta_estado.setText(texto)

    def _documento(self):
        """QTextDocument de la memoria, con las imágenes como recursos (para la vista, PDF y ODT)."""
        documento = QTextDocument(self)
        for clave, png in self.imagenes.items():
            documento.addResource(QTextDocument.ResourceType.ImageResource, QUrl(f"{clave}.png"),
                                  QImage.fromData(png, "PNG"))
        documento.setHtml(memoria_html(self.datos_memoria, {c: f"{c}.png" for c in self.imagenes}))
        return documento

    def html_autonomo(self):
        """HTML con las imágenes incrustadas: un solo archivo que se abre en cualquier navegador."""
        fuentes = {c: "data:image/png;base64," + base64.b64encode(d).decode("ascii") for c, d in self.imagenes.items()}
        return memoria_html(self.datos_memoria, fuentes)

    # ------------------------------------------------------------ exportación

    def _elegir_exportacion(self):
        nombre = re.sub(r"[^\w\- ]+", "", self.controles["proyecto"].text()).strip() or "proyecto"
        from .dialogo_configuracion import carpeta_inicial
        carpeta = carpeta_inicial(self.proyecto.ruta or "")
        ruta, filtro = QFileDialog.getSaveFileName(self, "Exportar memoria de cálculo",
                                                   os.path.join(carpeta, f"Memoria de cálculo - {nombre}.pdf"),
                                                   ";;".join(FILTROS))
        if not ruta:
            return
        if os.path.splitext(ruta)[1].lower() not in FILTROS.values():
            ruta += FILTROS.get(filtro, ".pdf")
        guardada = self.exportar(ruta)
        if guardada and self.parent() is not None and hasattr(self.parent(), "statusBar"):
            self.parent().statusBar().showMessage(f"Memoria de cálculo guardada en {guardada}", 8000)

    def exportar(self, ruta):
        """Exporta según la extensión (.pdf, .odt o .html). Devuelve la ruta, o None si falla."""
        self.actualizar()
        extension = os.path.splitext(ruta)[1].lower()
        try:
            if extension == ".pdf":
                self._exportar_pdf(ruta)
            elif extension == ".odt":
                escritor = QTextDocumentWriter(ruta, b"odf")
                if not escritor.write(self._documento()):
                    raise OSError(f"no se pudo escribir {ruta}")
            else:
                with open(ruta, "w", encoding="utf-8") as archivo:
                    archivo.write(self.html_autonomo())
        except OSError as error:
            QMessageBox.warning(self, "RiegoLibre", f"No se pudo guardar la memoria:\n{error}")
            return None
        return ruta

    def _exportar_pdf(self, ruta):
        escritor = QPdfWriter(ruta)
        escritor.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        # Sin márgenes propios, QTextDocument.print usa 2 mm de la hoja más 2 cm del documento y numera las páginas.
        escritor.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter)
        escritor.setTitle(self.datos_memoria.titulo)
        escritor.setCreator("RiegoLibre")
        documento = self._documento()
        imprimir = getattr(documento, "print_", None) or getattr(documento, "print")
        imprimir(escritor)
        del escritor  # cierra el archivo
        if not os.path.exists(ruta) or os.path.getsize(ruta) == 0:
            raise OSError(f"no se pudo escribir {ruta}")
