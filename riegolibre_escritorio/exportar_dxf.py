# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Exportar el diseño a un DXF (como «File → Export → DXF» de IRRICAD). Sin Qt; escribe con ezdxf.

Cada capa de la barra de capas es una capa del DXF con su color, tipo de línea y grosor (los nombres sin tildes,
para los programas de CAD antiguos: VÁLVULAS → VALVULAS). Coordenadas en metros, las mismas UTM del proyecto
($INSUNITS = metros), así el DXF cae en su sitio sobre el plano topográfico.

- LOTES: polilínea cerrada por anillo; LATERALES: una línea por lateral; PORTALATERALES: polilínea.
- VALVULAS: bloque «VALVULA» con atributos (subunidad, turno, presión y caudal); FUENTE: bloque «FUENTE».
- MATRIZ_DIBUJADA: una línea por tramo; NODOS_MATRIZ: bloque «NODO».
- RED_PRINCIPAL: una polilínea por tramo con el color de su diámetro (el del mapa) y, en TEXTO, la tubería.
- DIBUJO: circunferencias y arcos como CIRCLE y ARC; lo demás, polilíneas. DIBUJO_CAD: polilíneas.
- CURVAS_NIVEL: polilíneas con su cota como elevación; las maestras, más gruesas.
- TEXTO: nombre y turno de cada lote, «Fuente» y las tuberías de la red.
La imagen satelital no se exporta.
"""

import math
import unicodedata
from typing import Dict, Iterable, Optional

from mcp_riegolibre.motor import _anillos_de

from . import dibujos
from .capas import CAPAS, CAPAS_IMAGEN, PALETA_DIAMETROS
from .edicion import nodos_matriz

CADA_MAESTRA = 5  # como en el mapa: una curva maestra cada cinco equidistancias
TIPOS_LINEA_DXF = {"solida": "Continuous", "discontinua": "DASHED", "punteada": "DOT", "punto_raya": "DASHDOT"}
MM_POR_PIXEL = 0.25  # grosor en el DXF por cada píxel de pantalla
FALTA_EZDXF = "Para exportar a DXF falta la librería ezdxf. Instálela con: python -m pip install -r requisitos_escritorio.txt"


def nombre_capa(capa: str) -> str:
    """Nombre de la capa en el DXF: sin tildes ni eñes (VÁLVULAS → VALVULAS)."""
    return "".join(c for c in unicodedata.normalize("NFKD", capa) if not unicodedata.combining(c))


def _rgb(color: str):
    color = color.lstrip("#")[-6:]
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def _grosor(pixeles: float) -> int:
    """El grosor válido del DXF (centésimas de mm) más cercano al del mapa."""
    from ezdxf.lldxf.const import VALID_DXF_LINEWEIGHTS
    return min(VALID_DXF_LINEWEIGHTS, key=lambda g: abs(g - pixeles * MM_POR_PIXEL * 100))


def altura_texto(extension) -> float:
    """Alto de los rótulos (m): proporcional al tamaño del proyecto, redondeado a 0.25 m (mínimo 0.5 m)."""
    if not extension:
        return 1.0
    diagonal = math.hypot(extension[2] - extension[0], extension[3] - extension[1])
    return max(0.5, round(diagonal / 300 * 4) / 4)


def _bloques(documento, lado: float):
    """Bloques de la válvula (cuadrado con atributos), la fuente (círculo con cruz) y el nodo (cuadrado chico)."""
    m = lado / 2
    valvula = documento.blocks.new("VALVULA")
    valvula.add_lwpolyline([(-m, -m), (m, -m), (m, m), (-m, m)], close=True, dxfattribs={"layer": "0"})
    valvula.add_line((-m, -m), (m, m), dxfattribs={"layer": "0"})
    valvula.add_line((-m, m), (m, -m), dxfattribs={"layer": "0"})
    for i, (etiqueta, texto) in enumerate((("SUBUNIDAD", "Subunidad"), ("TURNO", "Turno"),
                                           ("PRESION_M", "Presión en la válvula (m)"),
                                           ("CAUDAL_M3H", "Caudal (m³/h)"))):
        valvula.add_attdef(etiqueta, (m * 1.4, -i * lado * 0.9), dxfattribs={
            "height": lado * 0.6, "prompt": texto, "flags": 1, "layer": "0"})  # 1 = invisible
    fuente = documento.blocks.new("FUENTE")
    fuente.add_circle((0, 0), lado, dxfattribs={"layer": "0"})
    fuente.add_line((-lado, 0), (lado, 0), dxfattribs={"layer": "0"})
    fuente.add_line((0, -lado), (0, lado), dxfattribs={"layer": "0"})
    nodo = documento.blocks.new("NODO")
    n = lado / 3
    nodo.add_lwpolyline([(-n, -n), (n, -n), (n, n), (-n, n)], close=True, dxfattribs={"layer": "0"})


def _texto(msp, texto: str, punto, alto: float, capa: str, angulo: float = 0.0, color: Optional[str] = None):
    from ezdxf.enums import TextEntityAlignment
    atributos = {"layer": capa, "height": alto, "rotation": angulo}
    if color:
        atributos["true_color"] = _color_entero(color)
    msp.add_text(texto, dxfattribs=atributos).set_placement(tuple(punto[:2]), align=TextEntityAlignment.MIDDLE_CENTER)


def _color_entero(color: str) -> int:
    from ezdxf import colors
    return colors.rgb2int(_rgb(color))


def _angulo_legible(a, b) -> float:
    """Ángulo del tramo en grados, girado para que el texto no quede de cabeza."""
    angulo = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
    if angulo > 90:
        angulo -= 180
    elif angulo <= -90:
        angulo += 180
    return angulo


def _punto_medio(linea):
    """(punto, tramo que lo contiene) a mitad del largo de una polilínea."""
    largos = [math.dist(a, b) for a, b in zip(linea, linea[1:])]
    falta = sum(largos) / 2
    for (a, b), largo in zip(zip(linea, linea[1:]), largos):
        if falta <= largo and largo > 0:
            t = falta / largo
            return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])), (a, b)
        falta -= largo
    return tuple(linea[0]), (linea[0], linea[-1])


def documento_dxf(proyecto, capas: Optional[Iterable[str]] = None):
    """El documento ezdxf del diseño. `capas`: las capas de la barra que se exportan (todas si None)."""
    try:
        import ezdxf
        from ezdxf import zoom
    except ImportError as error:
        raise RuntimeError(FALTA_EZDXF) from error
    elegidas = set(CAPAS if capas is None else capas) - CAPAS_IMAGEN
    documento = ezdxf.new("R2013", setup=True, units=6)  # 6 = metros
    documento.header["$MEASUREMENT"] = 1  # métrico
    estilos = proyecto.estilos_capas
    for capa in CAPAS:
        if capa in CAPAS_IMAGEN:
            continue
        estilo = estilos[capa]
        nueva = documento.layers.add(nombre_capa(capa))
        nueva.rgb = _rgb(estilo["color"])
        nueva.dxf.linetype = TIPOS_LINEA_DXF.get(estilo["linea"], "Continuous")
        nueva.dxf.lineweight = _grosor(estilo["ancho"])
        if capa not in elegidas:
            nueva.off()
    msp = documento.modelspace()
    extension = proyecto.extension()
    alto = altura_texto(extension)
    _bloques(documento, alto)
    capa = {c: nombre_capa(c) for c in CAPAS}

    def quiere(c):
        return c in elegidas

    # Lotes y subunidades
    calculados = {s.lote for s in proyecto.subunidades}
    if quiere("LOTES"):
        for lote in proyecto.datos.get("lotes", []):
            if lote.get("nombre") in calculados:
                continue
            try:
                anillos = _anillos_de(lote)
            except ValueError:
                continue
            for anillo in anillos:
                msp.add_lwpolyline(anillo, close=True, dxfattribs={"layer": capa["LOTES"], "color": 1})  # rojo
    for s in proyecto.subunidades:
        b = s.bloque
        if quiere("LOTES"):
            for anillo in s.anillos:
                msp.add_lwpolyline(anillo, close=True, dxfattribs={"layer": capa["LOTES"]})
        if quiere("LATERALES"):
            for lat in b.laterales:
                msp.add_line(tuple(lat.inicio), tuple(lat.fin), dxfattribs={"layer": capa["LATERALES"]})
        if quiere("PORTALATERALES"):
            msp.add_lwpolyline(b.portalateral, dxfattribs={"layer": capa["PORTALATERALES"]})
        if quiere("VÁLVULAS"):
            r = s.resumen()
            msp.add_blockref("VALVULA", tuple(b.valvula), dxfattribs={"layer": capa["VÁLVULAS"]}).add_auto_attribs({
                "SUBUNIDAD": s.nombre, "TURNO": str(s.turno), "PRESION_M": f"{r['presion_valvula_m']:.2f}",
                "CAUDAL_M3H": f"{r['caudal_m3h']:.3f}"})
        if quiere("TEXTO"):
            xs = [p[0] for a in s.anillos for p in a]
            ys = [p[1] for a in s.anillos for p in a]
            _texto(msp, f"{s.nombre}  T{s.turno}", ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2), alto,
                   capa["TEXTO"])

    # Tubería matriz dibujada y sus nodos
    if quiere("MATRIZ_DIBUJADA"):
        for a, b in proyecto.matriz:
            msp.add_line(tuple(a), tuple(b), dxfattribs={"layer": capa["MATRIZ_DIBUJADA"]})
    if quiere("NODOS_MATRIZ"):
        for p in nodos_matriz(proyecto.datos):
            msp.add_blockref("NODO", tuple(p), dxfattribs={"layer": capa["NODOS_MATRIZ"]})

    # Red principal calculada: color por diámetro, como en el mapa
    if proyecto.red is not None and (quiere("RED_PRINCIPAL") or quiere("TEXTO")):
        r = proyecto.red.resultado
        tuberias = sorted({t.nombre: t for t in r.asignacion.values()}.values(), key=lambda t: t.diametro_interior_mm)
        colores = {t.nombre: PALETA_DIAMETROS[min(i, len(PALETA_DIAMETROS) - 1)] for i, t in enumerate(tuberias)}
        for tramo in proyecto.red.red.tramos:
            linea = [tuple(p) for p in proyecto.red.geometrias[tramo.id]]
            tuberia = r.asignacion[tramo.id].nombre
            if quiere("RED_PRINCIPAL"):
                msp.add_lwpolyline(linea, dxfattribs={"layer": capa["RED_PRINCIPAL"],
                                                      "true_color": _color_entero(colores[tuberia])})
            if quiere("TEXTO") and len(linea) >= 2:
                medio, (a, b) = _punto_medio(linea)
                _texto(msp, tuberia, medio, alto * 0.6, capa["TEXTO"], _angulo_legible(a, b))

    # Fuente de agua
    if proyecto.fuente:
        if quiere("FUENTE"):
            msp.add_blockref("FUENTE", proyecto.fuente, dxfattribs={"layer": capa["FUENTE"]})
        if quiere("TEXTO"):
            _texto(msp, "Fuente", (proyecto.fuente[0], proyecto.fuente[1] + 2.2 * alto), alto, capa["TEXTO"])

    # Dibujo libre
    if quiere("DIBUJO"):
        for entidad in dibujos.lista(proyecto.datos):
            puntos = [tuple(p) for p in entidad.get("puntos") or []]
            tipo = entidad.get("tipo")
            atributos = {"layer": capa["DIBUJO"]}
            if tipo == "circulo" and len(puntos) >= 2:
                msp.add_circle(puntos[0], math.dist(puntos[0], puntos[1]), dxfattribs=atributos)
                continue
            if tipo == "arco" and len(puntos) >= 3:
                arco = dibujos.barrido_arco(*puntos[:3])
                if arco is not None:
                    centro, radio, inicio, barrido = arco
                    desde, hasta = (inicio, inicio + barrido) if barrido > 0 else (inicio + barrido, inicio)
                    msp.add_arc(centro, radio, math.degrees(desde), math.degrees(hasta), dxfattribs=atributos)
                    continue
            if len(puntos) >= 2:
                cerrada = tipo in dibujos.CERRADOS
                msp.add_lwpolyline(puntos, close=cerrada, dxfattribs=atributos)

    # Líneas de referencia y curvas de nivel
    if quiere("DIBUJO_CAD"):
        for _nombre, linea in proyecto.dibujo:
            if len(linea) >= 2:
                msp.add_lwpolyline([tuple(p[:2]) for p in linea], dxfattribs={"layer": capa["DIBUJO_CAD"]})
    if quiere("CURVAS_NIVEL") and proyecto.curvas:
        from .topografia import equidistancia
        paso = equidistancia(proyecto.curvas)
        gruesa = _grosor(estilos["CURVAS_NIVEL"]["ancho"] * 2)
        for cota, linea in proyecto.curvas:
            if len(linea) < 2:
                continue
            atributos = {"layer": capa["CURVAS_NIVEL"]}
            if cota is not None:
                atributos["elevation"] = float(cota)
                if paso and abs(cota / (paso * CADA_MAESTRA) - round(cota / (paso * CADA_MAESTRA))) < 1e-6:
                    atributos["lineweight"] = gruesa
            msp.add_lwpolyline([tuple(p[:2]) for p in linea], dxfattribs=atributos)

    if extension:
        zoom.extents(msp, factor=1.05)
    return documento


def exportar_dxf(proyecto, ruta: str, capas: Optional[Iterable[str]] = None) -> Dict[str, int]:
    """Escribe el DXF y devuelve cuántas entidades quedaron en cada capa del DXF."""
    documento = documento_dxf(proyecto, capas)
    documento.saveas(ruta)
    cuenta: Dict[str, int] = {}
    for entidad in documento.modelspace():
        cuenta[entidad.dxf.layer] = cuenta.get(entidad.dxf.layer, 0) + 1
    return cuenta
