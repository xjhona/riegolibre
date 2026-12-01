# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Tema visual del programa (claro/oscuro, grises, Bahnschrift), con PySide6.

La paleta solo tiene grises, negro y blanco: los colores de estado (verde «cumple», rojo «no cumple») y los de los
turnos no pasan por aquí; siguen fijos donde se usan y la hoja de estilo no los toca.
"""

import html
import os
import tempfile

from PySide6.QtCore import QLibraryInfo, QLocale, QSettings, QTranslator
from PySide6.QtGui import QFontDatabase

CLAVE = "tema"
TEMAS = {"claro": "Claro", "oscuro": "Oscuro"}
VERDE, ROJO = "#2e7d32", "#c62828"

# Tipografías en orden de preferencia: la primera instalada. Bahnschrift (DIN geométrica) viene con Windows 10/11.
FUENTES = ("Bahnschrift", "D-DIN", "Barlow", "Segoe UI", "Arial")

PALETAS = {
    "claro": {
        "fondo": "#ffffff", "superficie": "#f4f4f4", "borde": "#c9c9c9", "texto": "#0a0a0a",
        "suave": "#585858", "acento": "#000000", "sobre_acento": "#ffffff", "apagado": "#a1a1a1",
    },
    "oscuro": {
        "fondo": "#0a0a0a", "superficie": "#161616", "borde": "#3b3b3b", "texto": "#f5f5f5",
        "suave": "#a3a3a3", "acento": "#ffffff", "sobre_acento": "#000000", "apagado": "#5d5d5d",
    },
}

_plantilla = """
QDialog, QWidget {{ background-color: {fondo}; color: {texto}; font-family: "{familia}"; }}
QLabel, QCheckBox, QRadioButton {{ background-color: transparent; }}
QToolTip {{ background-color: {superficie}; color: {texto}; border: 1px solid {borde}; }}

QGroupBox {{ border: 1px solid {borde}; margin-top: 14px; padding-top: 10px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {suave}; }}

QPushButton, QToolButton {{ background-color: transparent; color: {texto}; border: 1px solid {texto};
    padding: 5px 16px; min-height: 18px; }}
QPushButton:hover, QToolButton:hover {{ background-color: {acento}; color: {sobre_acento}; }}
QPushButton:pressed, QToolButton:pressed {{ background-color: {suave}; color: {fondo}; }}
QPushButton:disabled, QToolButton:disabled {{ color: {apagado}; border-color: {apagado};
    background-color: transparent; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit, QTextBrowser, QListView, QTreeView,
QTableView, QTableWidget {{ background-color: {superficie}; border: 1px solid {borde}; padding: 3px;
    selection-background-color: {acento}; selection-color: {sobre_acento}; }}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{ border-color: {texto}; }}
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {{ color: {apagado}; }}
QComboBox QAbstractItemView {{ background-color: {superficie}; border: 1px solid {texto};
    selection-background-color: {acento}; selection-color: {sobre_acento}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: url("{flecha_abajo}"); width: 10px; height: 10px; }}
QSpinBox, QDoubleSpinBox {{ padding-right: 22px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right;
    width: 18px; border: none; background-color: transparent; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-origin: border;
    subcontrol-position: bottom right; width: 18px; border: none; background-color: transparent; }}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover, QSpinBox::down-button:hover,
QDoubleSpinBox::down-button:hover {{ background-color: {borde}; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url("{flecha_arriba}"); width: 8px; height: 8px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url("{flecha_abajo}"); width: 8px; height: 8px; }}

QCheckBox::indicator, QRadioButton::indicator {{ width: 14px; height: 14px; border: 1px solid {texto};
    background-color: {superficie}; }}
QRadioButton::indicator {{ border-radius: 8px; }}
QCheckBox::indicator:checked {{ background-color: {acento}; image: url("{marca}"); }}
QRadioButton::indicator:checked {{ background-color: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
    stop:0 {acento}, stop:0.5 {acento}, stop:0.6 {superficie}, stop:1 {superficie}); }}
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled {{ border-color: {apagado}; }}

QCheckBox:disabled, QRadioButton:disabled, QLabel:disabled {{ color: {apagado}; }}

QTableView, QTableWidget {{ gridline-color: {borde}; padding: 0; }}
QListView, QTableView, QTreeView {{ alternate-background-color: {fondo}; }}
QListView::indicator, QTableView::indicator, QTreeView::indicator {{ width: 14px; height: 14px;
    border: 1px solid {texto}; background-color: {superficie}; }}
QListView::indicator:checked, QTableView::indicator:checked, QTreeView::indicator:checked {{
    background-color: {acento}; image: url("{marca}"); }}

QProgressBar {{ border: 1px solid {borde}; background-color: {superficie}; text-align: center; min-height: 14px; }}
QProgressBar::chunk {{ background-color: {borde}; }}

QMenu {{ background-color: {superficie}; border: 1px solid {texto}; padding: 2px; }}
QMenu::item {{ padding: 5px 22px; background-color: transparent; }}
QMenu::item:selected {{ background-color: {acento}; color: {sobre_acento}; }}
QMenu::item:disabled {{ color: {apagado}; }}
QMenu::separator {{ height: 1px; background-color: {borde}; margin: 3px 0; }}
QHeaderView::section {{ background-color: {fondo}; color: {suave}; border: none;
    border-bottom: 1px solid {texto}; padding: 5px 6px; }}

QTabWidget::pane {{ border: 1px solid {borde}; top: -1px; }}
QTabBar::tab {{ background-color: transparent; color: {suave}; padding: 7px 16px;
    border: none; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {texto}; border-bottom: 2px solid {texto}; }}
QTabBar::tab:hover {{ color: {texto}; }}

QSplitter::handle {{ background-color: {borde}; }}
QSplitter::handle:horizontal {{ width: 3px; }}
QSplitter::handle:vertical {{ height: 3px; }}
QScrollBar:vertical {{ background-color: {fondo}; width: 10px; margin: 0; }}
QScrollBar:horizontal {{ background-color: {fondo}; height: 10px; margin: 0; }}
QScrollBar::handle {{ background-color: {borde}; min-height: 28px; min-width: 28px; }}
QScrollBar::handle:hover {{ background-color: {suave}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
"""


def _iconos(nombre):
    """Flechas y marca de verificación del tema, como SVG en la carpeta temporal (QSS solo acepta archivos).

    Se regeneran en cada llamada porque cuestan casi nada y así siguen a la paleta.
    """
    paleta = PALETAS[nombre]
    carpeta = os.path.join(tempfile.gettempdir(), "riegolibre_tema")
    os.makedirs(carpeta, exist_ok=True)
    formas = {
        "flecha_abajo": ("M1 3 L5 7 L9 3", paleta["texto"]),
        "flecha_arriba": ("M1 7 L5 3 L9 7", paleta["texto"]),
        "marca": ("M2 5.5 L4.3 8 L8.2 2.2", paleta["sobre_acento"]),
    }
    rutas = {}
    for clave, (trazo, color) in formas.items():
        ruta = os.path.join(carpeta, f"{clave}_{nombre}.svg")
        with open(ruta, "w", encoding="utf-8") as archivo:
            archivo.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
                          f'<path d="{trazo}" fill="none" stroke="{color}" stroke-width="1.6"/></svg>')
        rutas[clave] = ruta.replace("\\", "/")
    return rutas


def hoja_de_estilo(nombre, familia):
    """Hoja de estilo (QSS) del tema `nombre`."""
    if nombre not in PALETAS:
        raise ValueError(f"Tema desconocido: {nombre!r}")
    return _plantilla.format(familia=familia, **PALETAS[nombre], **_iconos(nombre))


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
    """Fondo, ejes y texto de una figura de matplotlib con la paleta del tema (las series conservan su color)."""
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
