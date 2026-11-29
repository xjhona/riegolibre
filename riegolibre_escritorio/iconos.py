# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Iconos propios del programa, dibujados con QPainter (no hay archivos de imagen ni iconos de IRRICAD).

Cada icono se dibuja en una cuadrícula de 24 × 24 con la «tinta» del tema (el color del texto) y unos pocos
colores de riego (verde de laterales, azul del agua, marrón de la matriz). `icono(nombre)` los devuelve en el
tema actual; al cambiar de tema hay que pedirlos otra vez.
"""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

from . import estilo

VERDE, AZUL, MARRON, ROJO, AMARILLO = "#43a047", "#1e88e5", "#8d6e63", "#e53935", "#f9a825"
ESCALAS = (1, 2)  # 24 px y 48 px (pantallas de alta densidad)


class _Lapiz:
    """Ayudas de dibujo sobre la cuadrícula de 24 × 24."""

    def __init__(self, pintor: QPainter, tinta: str, fondo: str):
        self.p, self.tinta, self.fondo = pintor, tinta, fondo

    def pluma(self, color=None, ancho=1.6, estilo=Qt.PenStyle.SolidLine):
        pluma = QPen(QColor(color or self.tinta), ancho, estilo)
        pluma.setCapStyle(Qt.PenCapStyle.RoundCap)
        pluma.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        self.p.setPen(pluma)

    def relleno(self, color=None):
        self.p.setBrush(Qt.BrushStyle.NoBrush if color is None else QBrush(QColor(color)))

    def linea(self, puntos, color=None, ancho=1.6, cerrada=False, rellenar=None, estilo=Qt.PenStyle.SolidLine):
        self.pluma(color, ancho, estilo)
        self.relleno(rellenar)
        poligono = QPolygonF([QPointF(x, y) for x, y in puntos])
        if cerrada:
            self.p.drawPolygon(poligono)
        else:
            self.p.drawPolyline(poligono)

    def rect(self, x, y, ancho, alto, color=None, rellenar=None, grosor=1.6, radio=0.0):
        self.pluma(color, grosor)
        self.relleno(rellenar)
        self.p.drawRoundedRect(QRectF(x, y, ancho, alto), radio, radio)

    def circulo(self, cx, cy, r, color=None, rellenar=None, grosor=1.6):
        self.pluma(color, grosor)
        self.relleno(rellenar)
        self.p.drawEllipse(QPointF(cx, cy), r, r)

    def punto(self, x, y, color=None, r=1.6):
        self.p.setPen(Qt.PenStyle.NoPen)
        self.relleno(color or self.tinta)
        self.p.drawEllipse(QPointF(x, y), r, r)

    def arco(self, cx, cy, r, desde, barrido, color=None, ancho=1.6):
        self.pluma(color, ancho)
        self.relleno(None)
        self.p.drawArc(QRectF(cx - r, cy - r, 2 * r, 2 * r), int(desde * 16), int(barrido * 16))

    def flecha(self, x, y, angulo, color=None, largo=4.0):
        """Punta de flecha en (x, y) apuntando al ángulo dado (grados, 0 = derecha, sentido antihorario)."""
        a = math.radians(angulo)
        puntos = []
        for giro in (150, -150):
            b = a + math.radians(giro)
            puntos.append((x + largo * math.cos(b), y - largo * math.sin(b)))
        self.linea([puntos[0], (x, y), puntos[1]], color)

    def texto(self, x, y, ancho, alto, texto, color=None, tamano=6.5, negrita=True):
        fuente = QFont(estilo.familia_tipografica())
        fuente.setPixelSize(max(1, round(tamano)))
        fuente.setBold(negrita)
        self.p.setFont(fuente)
        self.pluma(color)
        self.p.drawText(QRectF(x, y, ancho, alto), Qt.AlignmentFlag.AlignCenter, texto)

    def lupa(self):
        self.circulo(10, 10, 6)
        self.linea([(14.5, 14.5), (20.5, 20.5)], ancho=2.6)


# ------------------------------------------------------------ dibujos (uno por icono)

def _nuevo(l):
    l.linea([(6, 3), (14, 3), (19, 8), (19, 21), (6, 21)], cerrada=True, rellenar=l.fondo)
    l.linea([(14, 3), (14, 8), (19, 8)])


def _abrir(l):
    l.linea([(3, 6), (9, 6), (11, 8), (19, 8), (19, 11)], ancho=1.6)
    l.linea([(3, 6), (3, 19), (18, 19), (21, 11), (6, 11), (3, 19)], rellenar=AMARILLO)


def _guardar(l):
    l.linea([(4, 4), (17, 4), (20, 7), (20, 20), (4, 20)], cerrada=True, rellenar=l.fondo)
    l.rect(8, 4, 8, 5)
    l.rect(7, 13, 10, 7, rellenar=AZUL, grosor=1.2)


def _deshacer(l, espejo=False):
    if espejo:
        l.p.translate(24, 0)
        l.p.scale(-1, 1)
    l.arco(12, 14, 7, 0, 180)  # medio círculo de la derecha a la izquierda, por arriba
    l.linea([(19, 14), (19, 18)])
    l.flecha(5, 15, 270, largo=3.6)


def _rehacer(l):
    _deshacer(l, espejo=True)


def _borrar(l):
    l.linea([(6, 6), (18, 18)], ROJO, 2.6)
    l.linea([(18, 6), (6, 18)], ROJO, 2.6)


def _importar(l):
    l.linea([(4, 14), (4, 20), (20, 20), (20, 14)])
    l.linea([(12, 3), (12, 15)], AZUL, 2.2)
    l.flecha(12, 15, 270, AZUL, 5)


def _memoria(l):
    l.linea([(5, 3), (15, 3), (19, 7), (19, 21), (5, 21)], cerrada=True, rellenar=l.fondo)
    for y in (9, 12.5, 16):
        l.linea([(8, y), (16, y)], ancho=1.2)
    l.texto(5, 16, 14, 5, "m", tamano=5)


def _seleccion(l):
    l.linea([(6, 3), (6, 19), (10, 15), (13, 21), (15.5, 20), (12.5, 14), (18, 14)], cerrada=True,
            rellenar=l.fondo)


def _lote(l):
    contorno = [(3, 7), (15, 3), (21, 10), (17, 21), (5, 18)]
    l.linea(contorno, cerrada=True, ancho=1.8)
    for x in (8, 12, 16):
        l.linea([(x, 6), (x, 19)], VERDE, 1.2)


def _bloque(l):
    l.rect(3, 4, 18, 16, grosor=1.4)
    for x in (6, 9.5, 13, 16.5):
        l.linea([(x + 0.5, 6), (x + 0.5, 18)], VERDE, 1.2)
    l.linea([(3, 12), (21, 12)], AZUL, 2.2)
    l.rect(1, 10.5, 3, 3, AZUL, AZUL, 1)


def _fuente(l):
    path = QPainterPath(QPointF(12, 2.5))
    path.cubicTo(QPointF(12, 2.5), QPointF(5, 11), QPointF(5, 14.5))
    path.cubicTo(QPointF(5, 18.5), QPointF(8.2, 21.5), QPointF(12, 21.5))
    path.cubicTo(QPointF(15.8, 21.5), QPointF(19, 18.5), QPointF(19, 14.5))
    path.cubicTo(QPointF(19, 11), QPointF(12, 2.5), QPointF(12, 2.5))
    l.pluma(AZUL, 1.4)
    l.relleno(AZUL)
    l.p.drawPath(path)
    l.arco(12, 14.5, 4, 200, 70, "#ffffff", 1.4)


def _matriz(l):
    puntos = [(3, 19), (9, 9), (16, 13), (21, 4)]
    l.linea(puntos, MARRON, 3.2)
    for x, y in puntos:
        l.circulo(x, y, 1.9, l.tinta, l.fondo, 1.2)


def _info(l):
    l.circulo(12, 12, 9, AZUL, AZUL)
    l.punto(12, 7.5, "#ffffff", 1.5)
    l.linea([(12, 11), (12, 17)], "#ffffff", 2.4)


def _turnos(l):
    l.circulo(12, 12, 9)
    l.linea([(12, 6.5), (12, 12), (16, 14.5)], ancho=1.8)
    l.punto(12, 12, r=1.3)


def _red(l):
    l.linea([(1, 16), (6, 16)], AZUL, 3)
    l.linea([(18, 8), (23, 8)], AZUL, 3)
    l.circulo(12, 12, 7, rellenar=l.fondo)
    l.linea([(9, 8.5), (16, 12), (9, 15.5)], cerrada=True, rellenar=AZUL, ancho=1.2)


def _configuracion(l):
    l.pluma(None, 1.6)
    l.relleno(None)
    path = QPainterPath()
    dientes = 8
    for i in range(dientes * 2):
        a = math.pi * 2 * i / (dientes * 2)
        for k, r in enumerate((9.5, 9.5) if i % 2 == 0 else (7, 7)):
            b = a + (k - 0.5) * math.pi / (dientes * 2) * 0.9
            punto = QPointF(12 + r * math.cos(b), 12 + r * math.sin(b))
            path.moveTo(punto) if (i == 0 and k == 0) else path.lineTo(punto)
    path.closeSubpath()
    l.p.drawPath(path)
    l.circulo(12, 12, 3)


def _curvas(l):
    for i, r in enumerate((3, 6, 9)):
        l.p.save()
        l.pluma(MARRON if i else l.tinta, 1.4)
        l.relleno(None)
        l.p.drawEllipse(QPointF(12, 13), r * 1.15, r * 0.85)
        l.p.restore()
    l.punto(12, 13, r=1.2)


def _dxf(l):
    l.linea([(3, 18), (9, 5), (15, 14), (21, 7)], ancho=1.6)
    l.texto(2, 16, 20, 8, "DXF", tamano=7)


def _satelital(l):
    l.p.save()
    l.p.translate(12, 12)
    l.p.rotate(-35)
    l.rect(-3, -3, 6, 6, rellenar=l.fondo)
    l.rect(-11, -2.5, 6.5, 5, AZUL, AZUL, 1)
    l.rect(4.5, -2.5, 6.5, 5, AZUL, AZUL, 1)
    l.linea([(-4.5, 0), (-3, 0)])
    l.linea([(3, 0), (4.5, 0)])
    l.p.restore()
    l.arco(19, 19, 3, 90, 90, ancho=1.2)


def _ver_todo(l):
    for (x, y), (dx, dy) in (((3, 3), (1, 1)), ((21, 3), (-1, 1)), ((3, 21), (1, -1)), ((21, 21), (-1, -1))):
        l.linea([(x, y + 5 * dy), (x, y), (x + 5 * dx, y)], ancho=1.8)
    l.rect(8, 8, 8, 8, rellenar=VERDE, grosor=1.2)


def _acercar(l):
    l.lupa()
    l.linea([(7, 10), (13, 10)], ancho=1.8)
    l.linea([(10, 7), (10, 13)], ancho=1.8)


def _alejar(l):
    l.lupa()
    l.linea([(7, 10), (13, 10)], ancho=1.8)


def _polilinea(l):
    puntos = [(3, 19), (8, 6), (14, 15), (21, 5)]
    l.linea(puntos)
    for x, y in puntos:
        l.rect(x - 1.5, y - 1.5, 3, 3, rellenar=l.fondo, grosor=1)


def _linea(l):
    l.linea([(4, 20), (20, 4)])
    for x, y in ((4, 20), (20, 4)):
        l.rect(x - 1.5, y - 1.5, 3, 3, rellenar=l.fondo, grosor=1)


def _poligono(l):
    l.linea([(12, 3), (21, 10), (17.5, 21), (6.5, 21), (3, 10)], cerrada=True)


def _rectangulo(l):
    l.rect(3, 6, 18, 12)


def _circunferencia(l):
    l.circulo(12, 12, 8.5)
    l.punto(12, 12, r=1.2)


def _arco(l):
    l.arco(12, 16, 9, 10, 160)
    for x, y in ((20.9, 14.4), (3.1, 14.4)):
        l.rect(x - 1.5, y - 1.5, 3, 3, rellenar=l.fondo, grosor=1)


def _capas(l):
    for y, color in ((15, MARRON), (11, VERDE), (7, AZUL)):
        l.linea([(12, y - 4), (21, y), (12, y + 4), (3, y)], cerrada=True, rellenar=color, ancho=1.2)


def _materiales(l):
    l.rect(5, 4, 14, 17, rellenar=l.fondo, radio=1.5)
    l.rect(9, 2.5, 6, 3, rellenar=l.fondo, grosor=1.2)
    for y in (10, 14, 18):
        l.linea([(8, y - 1), (9.2, y), (11, y - 2)], VERDE, 1.4)
        l.linea([(12.5, y - 1), (16.5, y - 1)], ancho=1.2)


def _base_datos(l):
    """Cilindro (el símbolo usual de una base de datos) con la tapa azul."""
    l.pluma(None, 1.4)
    l.relleno(l.fondo)
    l.p.drawEllipse(QPointF(12, 18), 7, 2.5)
    l.p.setPen(Qt.PenStyle.NoPen)
    l.p.drawRect(QRectF(5, 7, 14, 11))
    l.linea([(5, 7), (5, 18)], ancho=1.4)
    l.linea([(19, 7), (19, 18)], ancho=1.4)
    l.pluma(None, 1.0)
    l.relleno(None)
    l.p.drawArc(QRectF(5, 10, 14, 5), 180 * 16, 180 * 16)  # separación de la mitad
    l.pluma(None, 1.4)
    l.relleno(AZUL)
    l.p.drawEllipse(QPointF(12, 7), 7, 2.5)


DIBUJOS = {
    "nuevo": _nuevo, "abrir": _abrir, "guardar": _guardar, "deshacer": _deshacer, "rehacer": _rehacer,
    "borrar": _borrar, "importar": _importar, "memoria": _memoria, "materiales": _materiales,
    "base_datos": _base_datos, "seleccion": _seleccion, "lote": _lote,
    "bloque": _bloque, "fuente": _fuente, "matriz": _matriz, "info": _info, "turnos": _turnos, "red": _red,
    "configuracion": _configuracion, "curvas": _curvas, "dxf": _dxf, "satelital": _satelital,
    "ver_todo": _ver_todo, "acercar": _acercar, "alejar": _alejar, "capas": _capas,
    "dibujo_polilinea": _polilinea, "dibujo_linea": _linea, "dibujo_poligono": _poligono,
    "dibujo_rectangulo": _rectangulo, "dibujo_circulo": _circunferencia, "dibujo_arco": _arco,
}


def pixmap(nombre: str, lado: int = 24, tema=None) -> QPixmap:
    paleta = estilo.paleta(tema)
    imagen = QPixmap(lado, lado)
    imagen.fill(Qt.GlobalColor.transparent)
    pintor = QPainter(imagen)
    pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
    pintor.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    pintor.scale(lado / 24, lado / 24)
    DIBUJOS[nombre](_Lapiz(pintor, paleta["texto"], paleta["fondo"]))
    pintor.end()
    return imagen


def icono(nombre: str, tema=None) -> QIcon:
    resultado = QIcon()
    for escala in ESCALAS:
        resultado.addPixmap(pixmap(nombre, 24 * escala, tema))
    return resultado


def muestra_linea(color: str, tipo: str, ancho: float = 2.0, largo: int = 40, alto: int = 12) -> QIcon:
    """Icono con un trazo del tipo de línea dado (para las listas de la barra de propiedades)."""
    from .lienzo import TIPOS_LINEA
    imagen = QPixmap(largo, alto)
    imagen.fill(Qt.GlobalColor.transparent)
    pintor = QPainter(imagen)
    pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
    pluma = QPen(QColor(color), ancho, TIPOS_LINEA.get(tipo, Qt.PenStyle.SolidLine))
    pluma.setCapStyle(Qt.PenCapStyle.FlatCap)
    pintor.setPen(pluma)
    pintor.drawLine(QPointF(2, alto / 2), QPointF(largo - 2, alto / 2))
    pintor.end()
    return QIcon(imagen)
