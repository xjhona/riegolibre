# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Metrado, presupuesto y datos de la memoria de cálculo de un proyecto del programa (sin Qt ni QGIS).

Hace lo que en el complemento hacen `integracion/materiales_mapa.py` y `integracion/memoria_mapa.py`, pero con
las subunidades y la red calculadas de `ProyectoRiego` en vez de las capas del mapa. Las partidas, los precios y
el documento son los del núcleo (`riegolibre.nucleo.materiales` y `riegolibre.nucleo.memoria`).

Lo que el usuario elige en las ventanas va en los datos del proyecto (se guarda en el `.riegolibre`):
- `datos["materiales"]["articulos"]`: {clave de partida: clave de artículo} elegidos a mano;
- `datos["memoria"]`: título, proyecto, cliente, ubicación, proyectista y observaciones del documento.
La lista de precios (CSV), la moneda y el desperdicio son ajustes del usuario (valen para todos los proyectos).
"""

import os
from typing import Dict, List, Optional, Tuple

from riegolibre.nucleo.base_datos import base_activa
from riegolibre.nucleo.materiales import (Partida, articulos_de_base, asignar_articulos, clave_articulo,
                                          ordenar)
from riegolibre.nucleo.memoria import DatosMemoria, Presupuesto, resumen_red, resumen_subunidad
from riegolibre.nucleo.red import bomba_critica

KW_POR_HP = 0.7457
CAMPOS_MEMORIA = ("titulo", "proyecto", "cliente", "ubicacion", "proyectista", "notas")
NOTA_EMISORES = "Si la manguera ya trae los goteros incorporados, deje esta partida sin precio."


def _lateral(s):
    """El primer lateral de la subunidad (todos llevan la misma manguera y el mismo emisor)."""
    return s.diseno.subunidad.ramas[0].conexiones[0].laterales[0]


def partidas_del_proyecto(proyecto) -> Tuple[List[Partida], dict]:
    """(partidas ordenadas, resumen) con las cantidades de las subunidades y de la red calculadas.

    resumen: número de subunidades, laterales y válvulas, y si hay red principal.
    """
    metros: Dict[Tuple[str, str], float] = {}
    emisores: Dict[str, int] = {}
    laterales_por_tuberia: Dict[str, int] = {}

    def sumar(categoria, nombre, cantidad):
        metros[(categoria, nombre)] = metros.get((categoria, nombre), 0.0) + cantidad

    for s in proyecto.subunidades:
        lateral = _lateral(s)
        tubo = lateral.tuberia.nombre
        sumar("Laterales", tubo, s.bloque.longitud_laterales_m)
        emisores[lateral.emisor.nombre] = emisores.get(lateral.emisor.nombre, 0) + s.diseno.resultado.numero_emisores
        laterales_por_tuberia[tubo] = laterales_por_tuberia.get(tubo, 0) + len(s.bloque.laterales)
        for rama in s.diseno.subunidad.ramas:
            for tuberia, a, b in rama.piezas(0.0, rama.longitud_m):
                sumar("Portalaterales", tuberia.nombre, b - a)
        if s.bloque.conexiones:  # prolongaciones y ramal de la válvula: la tubería del portalateral
            sumar("Portalaterales", s.diseno.tuberia.nombre, s.bloque.longitud_conexiones_m)
    red = proyecto.red
    if red is not None:
        for t in red.red.tramos:
            sumar("Red principal", red.resultado.asignacion[t.id].nombre, t.longitud_m)

    partidas = [Partida(categoria, nombre, cantidad, "m", f"tuberia:{nombre}")
                for (categoria, nombre), cantidad in metros.items() if cantidad > 0]
    partidas += [Partida("Emisores", nombre, cantidad, "und", f"emisor:{nombre}", nota=NOTA_EMISORES)
                 for nombre, cantidad in emisores.items()]
    for tubo, cantidad in laterales_por_tuberia.items():
        partidas.append(Partida("Accesorios", f"Conector inicial para {tubo}", cantidad, "und", f"conector:{tubo}"))
        partidas.append(Partida("Accesorios", f"Cierre final de lateral ({tubo})", cantidad, "und", f"cierre:{tubo}"))
    valvulas = len(proyecto.subunidades)
    if valvulas:
        partidas.append(Partida("Válvulas y equipos", "Válvula de subunidad", valvulas, "und", "valvula_subunidad"))
    if red is not None and red.bombas:
        b = bomba_critica(red.bombas)
        partidas.append(Partida(
            "Válvulas y equipos",
            f"Bomba {b.caudal_lh / 3600:.2f} L/s a {b.carga_dinamica_total_m:.1f} m de CDT "
            f"({b.potencia_kw / KW_POR_HP:.1f} HP)", 1, "und", "bomba"))
    resumen = {"subunidades": len(proyecto.subunidades),
               "laterales": sum(len(s.bloque.laterales) for s in proyecto.subunidades),
               "valvulas": valvulas, "red": red is not None}
    return ordenar(partidas), resumen


# ------------------------------------------------------------ artículos elegidos (en los datos del proyecto)

def elecciones(proyecto) -> Dict[str, str]:
    return dict((proyecto.datos.get("materiales") or {}).get("articulos") or {})


def guardar_eleccion(proyecto, clave: str, articulo) -> bool:
    """Recuerda en el proyecto el artículo elegido para una partida (None lo olvida). True si cambió algo."""
    elegidos = elecciones(proyecto)
    antes = dict(elegidos)
    if articulo is None:
        elegidos.pop(clave, None)
    else:
        elegidos[clave] = clave_articulo(articulo)
    if elegidos == antes:
        return False
    materiales = dict(proyecto.datos.get("materiales") or {})
    materiales["articulos"] = elegidos
    proyecto.datos["materiales"] = materiales
    return True


def tuberias_del_catalogo() -> dict:
    """{nombre: Tuberia} del catálogo activo (la base del equipo o el genérico), para buscar precios."""
    from riegolibre.nucleo import cargar_catalogo_tuberias
    return {t.nombre: t for t in cargar_catalogo_tuberias()}


def fuentes_de_precios(ruta_lista: str, usar_base: bool = True):
    """(artículos de la lista de precios CSV, precios de la base de datos, nombre para mostrar)."""
    from riegolibre.nucleo.precios import cargar_lista_precios
    articulos = cargar_lista_precios(ruta_lista) if ruta_lista and os.path.exists(ruta_lista) else []
    propios = articulos_de_base(base_activa()) if usar_base else {}
    partes = ([os.path.basename(ruta_lista)] if articulos else []) + (["base de datos"] if propios else [])
    return articulos, propios, " + ".join(partes)


def presupuesto_del_proyecto(proyecto, ruta_lista: str, moneda: str, desperdicio: float,
                             usar_base: bool = True) -> Optional[Presupuesto]:
    """Metrado con precios (lista CSV y base de datos), o None si no hay precios o no hay nada calculado.

    `desperdicio` es una fracción (0.05 = 5 %)."""
    articulos, propios, nombre = fuentes_de_precios(ruta_lista, usar_base)
    if not articulos and not propios:
        return None
    partidas, _ = partidas_del_proyecto(proyecto)
    if not partidas:
        return None
    asignar_articulos(partidas, articulos, tuberias_del_catalogo(), elecciones(proyecto), propios)
    return Presupuesto(partidas, desperdicio, moneda, nombre)


# ------------------------------------------------------------ memoria de cálculo

def campos_memoria(proyecto, proyectista: str = "") -> Dict[str, str]:
    """Datos del documento guardados en el proyecto, con los valores por omisión donde falten."""
    guardados = proyecto.datos.get("memoria") or {}
    por_omision = {"titulo": DatosMemoria.titulo, "proyecto": proyecto.nombre,
                   "cliente": proyecto.datos.get("cliente", ""), "ubicacion": proyecto.datos.get("ubicacion", ""),
                   "proyectista": proyectista, "notas": ""}
    return {c: (guardados.get(c) or por_omision[c]) for c in CAMPOS_MEMORIA}


def guardar_campos_memoria(proyecto, valores: Dict[str, str]) -> bool:
    """Guarda los datos del documento en el proyecto. True si cambió algo."""
    nuevos = {c: str(valores.get(c, "")).strip() if c != "notas" else str(valores.get(c, ""))
              for c in CAMPOS_MEMORIA}
    if nuevos == {c: (proyecto.datos.get("memoria") or {}).get(c, "") for c in CAMPOS_MEMORIA}:
        return False
    proyecto.datos["memoria"] = nuevos
    return True


def resumenes_subunidades(proyecto) -> List[dict]:
    """Resumen de cada subunidad para la memoria (el mismo del complemento), ordenados por nombre."""
    salida = []
    for s in proyecto.subunidades:
        salida.append(resumen_subunidad(s.nombre, s.diseno, s.criterios, s.metodo, s.bloque.area_regada_m2,
                                        [lat.longitud_m for lat in s.bloque.laterales], None, s.avisos))
    return sorted(salida, key=lambda r: r["nombre"].lower())


def resumen_de_red(proyecto) -> Optional[dict]:
    red = proyecto.red
    if red is None:
        return None
    return resumen_red(red.red, red.resultado, red.bombas, red.datos_bomba, sin_dem=not proyecto.terreno.tiene_cotas)


def datos_memoria(proyecto, campos: Dict[str, str], fecha: str, presupuesto: Optional[Presupuesto] = None,
                  version: str = "") -> DatosMemoria:
    avisos = list(proyecto.errores)
    if proyecto.error_red:
        avisos.append(f"Red principal: {proyecto.error_red}")
    return DatosMemoria(
        titulo=campos.get("titulo") or DatosMemoria.titulo, proyecto=campos.get("proyecto", ""),
        cliente=campos.get("cliente", ""), ubicacion=campos.get("ubicacion", ""),
        proyectista=campos.get("proyectista", ""), fecha=fecha, notas=campos.get("notas", ""),
        subunidades=resumenes_subunidades(proyecto), red=resumen_de_red(proyecto), presupuesto=presupuesto,
        avisos=avisos, version=version)
