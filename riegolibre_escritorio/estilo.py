# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Tema visual del programa: el mismo de las ventanas del complemento (`riegolibre.gui.tema`), con PySide6.

De `riegolibre.gui.tema` solo se usan la paleta y la hoja de estilo, que no importan QGIS. Los colores de estado
(verde «cumple», rojo «no cumple») y los de los turnos no pasan por aquí.
"""

import html
import os

from PySide6.QtCore import QLibraryInfo, QLocale, QSettings, QTranslator
from PySide6.QtGui import QFontDatabase

from riegolibre.gui.tema import FUENTES, PALETAS, hoja_de_estilo

CLAVE = "tema"
TEMAS = {"claro": "Claro", "oscuro": "Oscuro"}
VERDE, ROJO = "#2e7d32", "#c62828"


def traducir_qt(aplicacion):
    """Textos propios de Qt en español (botones «Cerrar», «Guardar», «Cancelar» de los cuadros estándar).

    Números con punto decimal: español de Perú (es_PE), no el genérico (es_ES usa coma y los campos numéricos
    no aceptaban el punto). Sin separador de miles, para que «1,000» no se confunda con un decimal."""
    regional = QLocale(QLocale.Language.Spanish, QLocale.Country.Peru)
    regional.setNumberOptions(QLocale.NumberOption.OmitGroupSeparator)
    QLocale.setDefault(regional)
    traductor = QTranslator(aplicacion)
    if traductor.load("qtbase_es", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        aplicacion.installTranslator(traductor)
    return traductor


VARIABLE_AJUSTES = "RIEGOLIBRE_AJUSTES"  # archivo .ini en lugar del registro (las pruebas no tocan los del usuario)


def ajustes() -> QSettings:
    ini = os.environ.get(VARIABLE_AJUSTES)
    if ini:
        return QSettings(ini, QSettings.Format.IniFormat)
    return QSettings("RiegoLibre", "RiegoLibre escritorio")


def familia_tipografica() -> str:
    instaladas = set(QFontDatabase.families())
    return next((f for f in FUENTES if f in instaladas), FUENTES[-1])


def tema_actual() -> str:
    nombre = ajustes().value(CLAVE, "claro")
    return nombre if nombre in TEMAS else "claro"


def hoja_actual(nombre=None) -> str:
    return hoja_de_estilo(nombre or tema_actual(), familia_tipografica())


def aplicar_tema(aplicacion, nombre=None):
    """Aplica el tema a toda la aplicación (y lo recuerda si se da `nombre`)."""
    if nombre is not None:
        if nombre not in TEMAS:
            raise ValueError(f"Tema desconocido: {nombre!r}")
        ajustes().setValue(CLAVE, nombre)
    aplicacion.setStyleSheet(hoja_actual(nombre))


def paleta(nombre=None) -> dict:
    return PALETAS[nombre or tema_actual()]


def pintar_figura(figura, nombre=None):
    """Fondo, ejes y texto de una figura de matplotlib con la paleta del tema (las series conservan su color).

    Igual que `riegolibre.gui.tema.pintar_figura`, que no se puede importar aquí (lee el tema con QGIS)."""
    p = paleta(nombre)
    figura.set_facecolor(p["fondo"])
    for ejes in figura.axes:
        ejes.set_facecolor(p["fondo"])
        ejes.tick_params(which="both", colors=p["texto"])
        for rotulo in (ejes.xaxis.label, ejes.yaxis.label, ejes.title):
            rotulo.set_color(p["texto"])
        for espina in ejes.spines.values():
            espina.set_color(p["suave"])
        for linea in ejes.get_xgridlines() + ejes.get_ygridlines():
            linea.set_color(p["borde"])
        leyenda = ejes.get_legend()
        if leyenda is not None:
            leyenda.get_frame().set_facecolor(p["superficie"])
            leyenda.get_frame().set_edgecolor(p["borde"])
            for texto in leyenda.get_texts():
                texto.set_color(p["texto"])


def lienzo_grafico(ancho_pulg=6.0, alto_pulg=3.2):
    """(Figure, lienzo de Qt) de matplotlib, o (None, None) si matplotlib no está instalado."""
    try:
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        from matplotlib.figure import Figure
    except ImportError:
        return None, None
    figura = Figure(figsize=(ancho_pulg, alto_pulg), layout="constrained")
    return figura, FigureCanvasQTAgg(figura)


def html_tabla(filas) -> str:
    """Tabla de dos columnas (dato, valor) en HTML; los valores pueden traer marcas HTML."""
    return ("<table cellspacing='0' cellpadding='3'>" +
            "".join(f"<tr><td>{html.escape(k)}</td><td>{v}</td></tr>" for k, v in filas) + "</table>")


def html_estado(cumple: bool) -> str:
    if cumple:
        return f"<span style='color:{VERDE}'><b>✔ Cumple</b></span>"
    return f"<span style='color:{ROJO}'><b>✘ No cumple</b></span>"


def html_avisos(avisos) -> str:
    if not avisos:
        return ""
    return f"<p style='color:{ROJO}'>" + "<br>".join("⚠ " + html.escape(a) for a in avisos) + "</p>"
