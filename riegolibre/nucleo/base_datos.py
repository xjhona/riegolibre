# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Base de datos de materiales: tuberías, laterales con emisor integrado, válvulas y otros
elementos hidráulicos (filtros, reguladoras, etc.).

Es un formato propio de RiegoLibre (JSON); un .mdb solo se lee al importarlo. Hay tres lugares:

- la base predeterminada del equipo (`ruta_base_usuario`): la usa el complemento de QGIS y la reciben los
  proyectos nuevos del programa de escritorio;
- la biblioteca (`carpeta_biblioteca`): varias bases con nombre (por fabricante, por cliente…);
- la base del proyecto: el programa de escritorio guarda una copia dentro de cada proyecto y la deja activa con
  `usar_base_proyecto` (o, mientras dura un cálculo, con `con_base_proyecto`).

Sin ninguna base, el programa usa los catálogos genéricos de `nucleo/datos`.
"""

import contextlib
import json
import os
import re
import shutil
from dataclasses import asdict, dataclass, field, fields, replace
from typing import List, Optional, Tuple

from .emisores import Emisor
from .tuberias import Tuberia

VERSION = 1
VARIABLE_RUTA = "RIEGOLIBRE_BASE"
MATERIAL_CINTA = "Cinta"  # material de la tubería de un lateral con emisores integrados
EXPONENTE_AUTOCOMPENSADO = 0.05  # x menor o igual: emisor autocompensado


def _de_dict(clase, datos):
    """Construye un registro ignorando las claves que no conoce (bases de versiones futuras)."""
    nombres = {f.name for f in fields(clase)}
    return clase(**{k: v for k, v in datos.items() if k in nombres})


@dataclass
class RegistroTuberia:
    """Tubería de la pestaña «Tuberías»."""
    nombre: str
    diametro_interior_mm: float
    material: str = "PE"
    usos: List[str] = field(default_factory=list)  # lateral | portalateral | principal | lavado
    diametro_nominal_mm: Optional[float] = None
    rugosidad_mm: float = 0.0015
    c_hazen: float = 140.0
    presion_nominal_m: Optional[float] = None  # presión admisible
    etiqueta: str = ""
    codigo: str = ""  # código de almacén
    proveedor: str = ""
    costo_m: float = 0.0  # costo mayorista por metro
    precio_m: float = 0.0  # precio de venta por metro

    def tuberia(self) -> Tuberia:
        return Tuberia(nombre=self.nombre, diametro_interior_mm=self.diametro_interior_mm,
                       material=self.material, usos=list(self.usos),
                       diametro_nominal_mm=self.diametro_nominal_mm, rugosidad_mm=self.rugosidad_mm,
                       c_hazen=self.c_hazen, presion_nominal_m=self.presion_nominal_m)


@dataclass
class Cinta:
    """Lateral con emisores integrados (cinta o manguera con gotero), pestaña «Laterales».

    El emisor sigue q = k·h^x (q en L/h, h en m); con x = 0 es autocompensado y entrega k L/h.
    """
    nombre: str
    diametro_interior_mm: float
    k_emisor: float
    exponente_emisor: float
    espaciamiento_m: float
    diametro_nominal_mm: Optional[float] = None
    c_hazen: float = 140.0
    rugosidad_mm: float = 0.0015
    presion_nominal_m: Optional[float] = None  # presión admisible de la manguera
    longitud_equivalente_m: float = 0.0  # pérdida por la inserción de cada emisor («barb factor»)
    cv: float = 0.0  # coeficiente de variación de fabricación
    presion_entrada_m: float = 10.0  # presión de entrada por omisión
    presion_min_m: Optional[float] = None
    presion_max_m: Optional[float] = None
    presion_min_compensacion_m: Optional[float] = None  # desde donde compensa (autocompensados)
    tolerancia_sobre_pct: float = 0.0  # tolerancia de presión de la zona, por encima
    tolerancia_bajo_pct: float = 0.0  # y por debajo
    tipo_tuberia: str = ""  # tipo de tubería en IRRICAD (LDP, DLN…)
    seleccionable: bool = True
    etiqueta: str = ""
    codigo: str = ""
    proveedor: str = ""
    costo_m: float = 0.0
    precio_m: float = 0.0

    @property
    def autocompensado(self):
        return self.exponente_emisor <= EXPONENTE_AUTOCOMPENSADO

    @property
    def caudal_nominal_lh(self):
        if self.autocompensado:
            return self.k_emisor
        return self.k_emisor * self.presion_entrada_m ** self.exponente_emisor

    @property
    def caudal_por_metro_lhm(self):
        return self.caudal_nominal_lh / self.espaciamiento_m if self.espaciamiento_m > 0 else 0.0

    def tuberia(self) -> Tuberia:
        return Tuberia(nombre=self.nombre, diametro_interior_mm=self.diametro_interior_mm,
                       material=MATERIAL_CINTA, usos=["lateral"],
                       diametro_nominal_mm=self.diametro_nominal_mm, rugosidad_mm=self.rugosidad_mm,
                       c_hazen=self.c_hazen, presion_nominal_m=self.presion_nominal_m)

    def emisor(self) -> Emisor:
        if self.autocompensado:
            return Emisor(nombre=self.nombre, caudal_nominal_lh=self.k_emisor,
                          presion_nominal_m=self.presion_entrada_m, exponente=0.0, cv=self.cv,
                          autocompensado=True,
                          presion_min_m=self.presion_min_compensacion_m or self.presion_min_m,
                          presion_max_m=self.presion_max_m, tipo="cinta",
                          longitud_equivalente_m=self.longitud_equivalente_m)
        return Emisor(nombre=self.nombre, caudal_nominal_lh=self.caudal_nominal_lh,
                      presion_nominal_m=self.presion_entrada_m, exponente=self.exponente_emisor,
                      cv=self.cv, autocompensado=False, tipo="cinta",
                      longitud_equivalente_m=self.longitud_equivalente_m)


@dataclass
class ElementoHidraulico:
    """Válvula u otro elemento hidráulico (filtro, reguladora, hidrociclón…).

    Pérdida de carga: H = K·Q^n + C, con H en m y Q en m³/h.
    """
    nombre: str
    k: float = 0.0
    n: float = 2.0
    c: float = 0.0
    diametro_entrada_mm: Optional[float] = None
    diametro_salida_mm: Optional[float] = None
    conexion_entrada: str = ""
    conexion_salida: str = ""
    caudal_min_m3h: Optional[float] = None
    caudal_max_m3h: Optional[float] = None
    seleccionable: bool = True
    etiqueta: str = ""
    codigo: str = ""
    proveedor: str = ""
    costo: float = 0.0
    precio: float = 0.0

    def perdida(self, caudal_m3h):
        """Pérdida de carga (m) para un caudal en m³/h."""
        if caudal_m3h <= 0:
            return 0.0
        return self.k * caudal_m3h ** self.n + self.c

    def perdida_lh(self, caudal_lh):
        """Pérdida de carga (m) para un caudal en L/h."""
        return self.perdida(caudal_lh / 1000.0)

    def fuera_de_rango(self, caudal_m3h):
        return ((self.caudal_min_m3h is not None and caudal_m3h < self.caudal_min_m3h) or
                (self.caudal_max_m3h is not None and self.caudal_max_m3h > 0 and caudal_m3h > self.caudal_max_m3h))

    def motivo_rango(self, caudal_m3h) -> Optional[str]:
        """Descripción si el caudal (m³/h) sale del rango admitido, o None si está en rango."""
        if self.caudal_min_m3h is not None and caudal_m3h < self.caudal_min_m3h - 1e-9:
            return f"caudal {caudal_m3h:.2f} m³/h < mínimo {self.caudal_min_m3h:g} m³/h ({self.nombre})"
        if (self.caudal_max_m3h is not None and self.caudal_max_m3h > 0
                and caudal_m3h > self.caudal_max_m3h + 1e-9):
            return f"caudal {caudal_m3h:.2f} m³/h > máximo {self.caudal_max_m3h:g} m³/h ({self.nombre})"
        return None


@dataclass
class BaseDatos:
    tuberias: List[RegistroTuberia] = field(default_factory=list)
    cintas: List[Cinta] = field(default_factory=list)
    valvulas: List[ElementoHidraulico] = field(default_factory=list)
    hidraulicos: List[ElementoHidraulico] = field(default_factory=list)
    emisores: Optional[List[Emisor]] = None  # emisores sueltos; None: los del catálogo genérico
    origen: str = ""
    nombre: str = ""  # nombre en la biblioteca ("" en bases de antes de la biblioteca)

    def tuberias_motor(self, uso=None) -> List[Tuberia]:
        """Tuberías para el cálculo: las de la pestaña Tuberías y las de los laterales con gotero."""
        tuberias = [c.tuberia() for c in self.cintas if c.seleccionable]
        tuberias += [t.tuberia() for t in self.tuberias]
        if uso is not None:
            tuberias = [t for t in tuberias if uso in t.usos]
        return tuberias

    def emisores_motor(self, genericos=()) -> List[Emisor]:
        """Emisores sueltos (o los genéricos) seguidos de los de los laterales con gotero."""
        sueltos = list(self.emisores) if self.emisores is not None else list(genericos)
        return sueltos + [c.emisor() for c in self.cintas if c.seleccionable]

    def resumen(self):
        return {"Tuberías": len(self.tuberias), "Laterales con gotero": len(self.cintas),
                "Válvulas": len(self.valvulas), "Otros hidráulicos": len(self.hidraulicos)}


def base_a_dict(base: BaseDatos) -> dict:
    """La base en el formato de su archivo JSON (también se guarda así dentro de un proyecto)."""
    datos = {"version": VERSION, "nombre": base.nombre, "origen": base.origen,
             "tuberias": [asdict(t) for t in base.tuberias],
             "cintas": [asdict(c) for c in base.cintas],
             "valvulas": [asdict(v) for v in base.valvulas],
             "hidraulicos": [asdict(h) for h in base.hidraulicos]}
    if base.emisores is not None:
        datos["emisores"] = [asdict(e) for e in base.emisores]
    return datos


def _origen_neutro(origen: str) -> str:
    """Las bases importadas antes guardaban «IRRICAD: archivo.mdb»; se muestra «Importada de archivo.mdb»."""
    return re.sub(r"^IRRICAD:\s*", "Importada de ", origen or "")


def base_de_dict(datos: dict) -> BaseDatos:
    emisores = datos.get("emisores")
    return BaseDatos(
        tuberias=[_de_dict(RegistroTuberia, t) for t in datos.get("tuberias", [])],
        cintas=[_de_dict(Cinta, c) for c in datos.get("cintas", [])],
        valvulas=[_de_dict(ElementoHidraulico, v) for v in datos.get("valvulas", [])],
        hidraulicos=[_de_dict(ElementoHidraulico, h) for h in datos.get("hidraulicos", [])],
        emisores=None if emisores is None else [_de_dict(Emisor, e) for e in emisores],
        origen=_origen_neutro(datos.get("origen", "")), nombre=datos.get("nombre", "") or "")


def guardar_base(base: BaseDatos, ruta, respaldo=True):
    """Guarda la base en JSON. Si ya existía un archivo, lo deja como respaldo «.bak»."""
    carpeta = os.path.dirname(os.path.abspath(ruta))
    os.makedirs(carpeta, exist_ok=True)
    if respaldo and os.path.exists(ruta):
        shutil.copyfile(ruta, ruta + ".bak")
    temporal = ruta + ".tmp"
    with open(temporal, "w", encoding="utf-8") as archivo:
        json.dump(base_a_dict(base), archivo, ensure_ascii=False, indent=1)
    os.replace(temporal, ruta)
    _cache.clear()


def cargar_base(ruta) -> BaseDatos:
    with open(ruta, encoding="utf-8") as archivo:
        return base_de_dict(json.load(archivo))


def ruta_base_usuario():
    """Archivo de la base predeterminada del equipo.

    Se puede cambiar con la variable de entorno RIEGOLIBRE_BASE; si no, en Windows es
    %APPDATA%/RiegoLibre/base_datos.json y en otros sistemas ~/.config/riegolibre/base_datos.json.
    """
    ruta = os.environ.get(VARIABLE_RUTA)
    if ruta:
        return ruta
    if os.environ.get("APPDATA"):
        return os.path.join(os.environ["APPDATA"], "RiegoLibre", "base_datos.json")
    configuracion = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(configuracion, "riegolibre", "base_datos.json")


_cache = {}

# Base del proyecto abierto: {"base": BaseDatos o None (catálogo genérico)}; vacío = la del equipo.
_proyecto = {}


def base_del_equipo() -> Optional[BaseDatos]:
    """La base predeterminada del equipo (el archivo de `ruta_base_usuario`), o None si no hay."""
    ruta = ruta_base_usuario()
    try:
        marca = os.path.getmtime(ruta)
    except OSError:
        return None
    if _cache.get("clave") != (ruta, marca):
        _cache.update(clave=(ruta, marca), base=cargar_base(ruta))
    return _cache["base"]


def base_activa() -> Optional[BaseDatos]:
    """La base con la que se calcula: la del proyecto, si hay uno activo; si no, la del equipo.

    None: el catálogo genérico.
    """
    if _proyecto:
        return _proyecto["base"]
    return base_del_equipo()


def usar_base_proyecto(base: Optional[BaseDatos]):
    """Deja activa la base de un proyecto (None: el catálogo genérico) en lugar de la del equipo."""
    _proyecto.clear()
    _proyecto["base"] = base


def soltar_base_proyecto():
    """Vuelve a la base del equipo."""
    _proyecto.clear()


@contextlib.contextmanager
def con_base_proyecto(base: Optional[BaseDatos]):
    """La base de un proyecto activa solo dentro del bloque; al salir queda la que había."""
    anterior = dict(_proyecto)
    usar_base_proyecto(base)
    try:
        yield
    finally:
        _proyecto.clear()
        _proyecto.update(anterior)


def recargar_base():
    """Descarta la base en memoria; la próxima consulta la lee otra vez del archivo."""
    _cache.clear()


def cintas_activas():
    """Laterales con gotero de la base activa, por nombre ({} si no hay base)."""
    base = base_activa()
    return {} if base is None else {c.nombre: c for c in base.cintas if c.seleccionable}


RUTA_CINTAS_GENERICAS = os.path.join(os.path.dirname(__file__), "datos", "cintas.json")


def cintas_genericas() -> List[Cinta]:
    """Cintas y mangueras con gotero de referencia (`nucleo/datos/cintas.json`)."""
    with open(RUTA_CINTAS_GENERICAS, encoding="utf-8") as archivo:
        return [_de_dict(Cinta, c) for c in json.load(archivo)["cintas"]]


def cintas_disponibles():
    """Las cintas que ofrece el bloque de goteo, por nombre: las de la base activa o, si no hay ninguna base,
    las genéricas (como los emisores y las tuberías, que sin base salen del catálogo genérico)."""
    if base_activa() is None:
        return {c.nombre: c for c in cintas_genericas()}
    return cintas_activas()


def cinta_con_presion(cinta: Cinta, presion_entrada_m=None) -> Cinta:
    """La cinta con otra presión de entrada de diseño («Inlet Pressure» del bloque); None deja la suya."""
    if presion_entrada_m is None or float(presion_entrada_m) == cinta.presion_entrada_m:
        return cinta
    return replace(cinta, presion_entrada_m=float(presion_entrada_m))


def valvulas_activas() -> List[ElementoHidraulico]:
    """Válvulas seleccionables de la base activa ([] si no hay base)."""
    base = base_activa()
    return [] if base is None else [v for v in base.valvulas if v.seleccionable]


def hidraulicos_activos() -> List[ElementoHidraulico]:
    """Otros elementos hidráulicos seleccionables de la base activa ([] si no hay base)."""
    base = base_activa()
    return [] if base is None else [h for h in base.hidraulicos if h.seleccionable]


def desactivar_base():
    """El equipo vuelve al catálogo genérico: su base predeterminada queda guardada como «.bak»."""
    ruta = ruta_base_usuario()
    if os.path.exists(ruta):
        os.replace(ruta, ruta + ".bak")
    _cache.clear()


# ------------------------------------------------------------ biblioteca de bases

EXTENSION_BIBLIOTECA = ".json"


def carpeta_biblioteca() -> str:
    """Carpeta de la biblioteca: «bases», junto a la base predeterminada del equipo."""
    return os.path.join(os.path.dirname(os.path.abspath(ruta_base_usuario())), "bases")


def nombre_valido(nombre: str) -> str:
    """El nombre sin los caracteres que no puede llevar un archivo ("" si no queda nada)."""
    nombre = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", nombre or "")
    return re.sub(r"\s+", " ", nombre).strip(" .")


def nombre_sugerido(base: BaseDatos) -> str:
    """Nombre de una base sin nombre: el del archivo del que se importó, si no «Base de datos»."""
    if base.nombre:
        return base.nombre
    origen = re.sub(r"^(Importada de|IRRICAD:)\s*", "", base.origen or "")
    if origen and origen != "Creada en RiegoLibre":
        return nombre_valido(os.path.splitext(os.path.basename(origen))[0]) or "Base de datos"
    return "Base de datos"


def ruta_en_biblioteca(nombre: str) -> str:
    limpio = nombre_valido(nombre)
    if not limpio:
        raise ValueError("Escriba un nombre para la base de datos.")
    return os.path.join(carpeta_biblioteca(), limpio + EXTENSION_BIBLIOTECA)


def bases_biblioteca() -> List[Tuple[str, str]]:
    """(nombre, ruta) de las bases de la biblioteca, por nombre."""
    carpeta = carpeta_biblioteca()
    try:
        archivos = os.listdir(carpeta)
    except OSError:
        return []
    bases = [(os.path.splitext(a)[0], os.path.join(carpeta, a)) for a in archivos
             if a.lower().endswith(EXTENSION_BIBLIOTECA)]
    return sorted(bases, key=lambda b: b[0].casefold())


def existe_en_biblioteca(nombre: str) -> bool:
    try:
        return os.path.exists(ruta_en_biblioteca(nombre))
    except ValueError:
        return False


def cargar_de_biblioteca(nombre: str) -> BaseDatos:
    """Copia de la base `nombre` de la biblioteca (su nombre es el del archivo)."""
    base = cargar_base(ruta_en_biblioteca(nombre))
    base.nombre = nombre_valido(nombre)
    return base


def guardar_en_biblioteca(base: BaseDatos, nombre: Optional[str] = None) -> str:
    """Guarda una copia de la base en la biblioteca con ese nombre (o el suyo) y lo deja como su nombre.

    Si ya había una con ese nombre, la anterior queda como «.bak». Devuelve la ruta.
    """
    nombre = nombre_valido(nombre or base.nombre or nombre_sugerido(base))
    ruta = ruta_en_biblioteca(nombre)
    base.nombre = nombre
    guardar_base(base, ruta)
    return ruta


def eliminar_de_biblioteca(nombre: str):
    """Quita la base de la biblioteca (queda como «.bak», por si fue un error)."""
    ruta = ruta_en_biblioteca(nombre)
    if os.path.exists(ruta):
        os.replace(ruta, ruta + ".bak")


def hacer_predeterminada(base: Optional[BaseDatos]):
    """Deja una copia de la base como predeterminada del equipo (None: el catálogo genérico)."""
    if base is None:
        desactivar_base()
    else:
        guardar_base(base, ruta_base_usuario())


def llevar_predeterminada_a_biblioteca() -> Optional[str]:
    """Si la base predeterminada del equipo no está en la biblioteca, la copia ahí (la de antes de que hubiera
    biblioteca, por ejemplo). Devuelve su nombre, o None si no hay base predeterminada."""
    base = base_del_equipo()
    if base is None:
        return None
    nombre = nombre_sugerido(base)
    if not existe_en_biblioteca(nombre):
        copia = base_de_dict(base_a_dict(base))
        guardar_en_biblioteca(copia, nombre)
    if base.nombre != nombre:  # la predeterminada también queda con su nombre
        copia = base_de_dict(base_a_dict(base))
        copia.nombre = nombre
        guardar_base(copia, ruta_base_usuario(), respaldo=False)
    return nombre


def copia_de(base: Optional[BaseDatos]) -> Optional[BaseDatos]:
    """Copia independiente de una base (para que el proyecto no cambie la de la biblioteca ni la del equipo)."""
    return None if base is None else base_de_dict(base_a_dict(base))
