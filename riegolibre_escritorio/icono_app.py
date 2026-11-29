# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Icono propio del programa: una gota de agua sobre una línea de goteo, en un cuadro verde redondeado.

Se dibuja con QPainter (como los iconos de la barra, `iconos.py`), así se ve nítido en cualquier tamaño. De aquí
salen el icono de la ventana y de la barra de tareas (`icono()`) y el archivo `riegolibre.ico` del acceso directo
de Windows (`escribir_ico`, que guarda varios tamaños en PNG dentro del .ico).

En Windows, `fijar_id_de_aplicacion` le da al proceso su propio identificador; si no, la barra de tareas agrupa la
ventana con Python y muestra el icono de Python.
"""

import os
import struct
import sys
from typing import Dict, Iterable

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

ID_APLICACION = "RiegoLibre.Escritorio"
TAMANOS_ICO = (16, 20, 24, 32, 40, 48, 64, 128, 256)
RUTA_ICO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "riegolibre.ico")
VERDE_CLARO, VERDE_OSCURO = "#43a047", "#1b5e20"
AZUL_GOTA, AZUL_CLARO = "#e3f2fd", "#4fc3f7"


def _gota(cx: float, arriba: float, abajo: float, ancho: float) -> QPainterPath:
    """Gota con la punta arriba en `arriba` y el fondo redondo que llega a `abajo`."""
    r = ancho / 2
    cy = abajo - r
    camino = QPainterPath(QPointF(cx, arriba))
    camino.cubicTo(QPointF(cx + r * 0.25, arriba + (cy - arriba) * 0.45), QPointF(cx + r, cy - r * 0.55),
                   QPointF(cx + r, cy))
    camino.arcTo(QRectF(cx - r, cy - r, 2 * r, 2 * r), 0, -180)
    camino.cubicTo(QPointF(cx - r, cy - r * 0.55), QPointF(cx - r * 0.25, arriba + (cy - arriba) * 0.45),
                   QPointF(cx, arriba))
    return camino


def dibujar(pintor: QPainter, lado: int):
    """El icono en un cuadro de `lado` píxeles (con los detalles finos solo desde 32 px)."""
    pintor.save()
    pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = lado / 64  # se diseña en una cuadrícula de 64 × 64
    margen = 2 * s if lado >= 32 else 0.5
    fondo = QRectF(margen, margen, lado - 2 * margen, lado - 2 * margen)
    degradado = QLinearGradient(fondo.topLeft(), fondo.bottomRight())
    degradado.setColorAt(0, QColor(VERDE_CLARO))
    degradado.setColorAt(1, QColor(VERDE_OSCURO))
    pintor.setPen(Qt.PenStyle.NoPen)
    pintor.setBrush(QBrush(degradado))
    pintor.drawRoundedRect(fondo, 13 * s, 13 * s)

    detalle = lado >= 32
    # La gota
    gota = _gota(32 * s, 7 * s, (44 if detalle else 52) * s, (30 if detalle else 36) * s)
    pintor.setBrush(QColor(AZUL_GOTA))
    pintor.setPen(QPen(QColor(VERDE_OSCURO), max(1.0, 1.6 * s)) if detalle else Qt.PenStyle.NoPen)
    pintor.drawPath(gota)
    if detalle:  # brillo de la gota
        pintor.setPen(QPen(QColor("#ffffff"), 2.6 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        pintor.setBrush(Qt.BrushStyle.NoBrush)
        pintor.drawArc(QRectF(22 * s, 26 * s, 14 * s, 14 * s), 160 * 16, 70 * 16)
        # La línea de goteo con sus emisores
        pintor.setPen(QPen(QColor(AZUL_CLARO), 3.4 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        pintor.drawLine(QPointF(10 * s, 53 * s), QPointF(54 * s, 53 * s))
        pintor.setPen(Qt.PenStyle.NoPen)
        pintor.setBrush(QColor("#ffffff"))
        for x in (17, 32, 47):
            pintor.drawEllipse(QPointF(x * s, 53 * s), 3.2 * s, 3.2 * s)
    pintor.restore()


def pixmap(lado: int) -> QPixmap:
    imagen = QPixmap(lado, lado)
    imagen.fill(Qt.GlobalColor.transparent)
    pintor = QPainter(imagen)
    dibujar(pintor, lado)
    pintor.end()
    return imagen


def icono() -> QIcon:
    resultado = QIcon()
    for lado in TAMANOS_ICO:
        resultado.addPixmap(pixmap(lado))
    return resultado


def _png(lado: int) -> bytes:
    datos = QByteArray()
    buffer = QBuffer(datos)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap(lado).save(buffer, "PNG")
    buffer.close()
    return bytes(datos)


def contenido_ico(tamanos: Iterable[int] = TAMANOS_ICO) -> bytes:
    """Un archivo .ico con una imagen PNG por tamaño (Windows Vista y posteriores leen PNG dentro del .ico)."""
    imagenes: Dict[int, bytes] = {lado: _png(lado) for lado in tamanos}
    cabecera = struct.pack("<HHH", 0, 1, len(imagenes))
    desplazamiento = 6 + 16 * len(imagenes)
    entradas, cuerpo = b"", b""
    for lado, png in imagenes.items():
        medida = 0 if lado >= 256 else lado  # 0 significa 256
        entradas += struct.pack("<BBBBHHII", medida, medida, 0, 0, 1, 32, len(png), desplazamiento + len(cuerpo))
        cuerpo += png
    return cabecera + entradas + cuerpo


def escribir_ico(ruta: str = RUTA_ICO) -> str:
    with open(ruta, "wb") as salida:
        salida.write(contenido_ico())
    return ruta


def fijar_id_de_aplicacion():
    """En Windows, la barra de tareas muestra el icono del programa y no el de Python."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ID_APLICACION)
    except (AttributeError, OSError):
        pass
