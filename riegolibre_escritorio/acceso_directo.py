# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Acceso directo de Windows al programa, con su icono propio (`riegolibre.ico`) en vez del de Python.

Se escribe con el objeto WScript.Shell de Windows a través de PowerShell (sin librerías extra). El acceso abre
`pythonw.exe -m riegolibre_escritorio` en la carpeta del repositorio, como `RiegoLibre_escritorio.bat`.
"""

import os
import subprocess
import sys
from typing import Optional

from .icono_app import RUTA_ICO, escribir_ico

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOMBRE = "RiegoLibre"


def pythonw() -> str:
    """pythonw.exe (sin ventana de consola): el del gestor de Python, como `RiegoLibre_escritorio.bat` (no cambia al
    actualizar Python); si no está, el que corre el programa."""
    gestor = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Python", "bin", "pythonw.exe")
    if os.environ.get("LOCALAPPDATA") and os.path.exists(gestor):
        return gestor
    carpeta = os.path.dirname(sys.executable)
    candidato = os.path.join(carpeta, "pythonw.exe")
    return candidato if os.path.exists(candidato) else sys.executable


def carpeta_escritorio() -> str:
    """El escritorio del usuario (también si está en OneDrive)."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        ruta = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0x0010, None, 0, ruta) == 0:  # CSIDL_DESKTOPDIRECTORY
            return ruta.value
    return os.path.join(os.path.expanduser("~"), "Desktop")


def _comillas(texto: str) -> str:
    return "'" + texto.replace("'", "''") + "'"


def crear_acceso_directo(carpeta: Optional[str] = None, nombre: str = NOMBRE) -> str:
    """Crea o reemplaza `<carpeta>/<nombre>.lnk` (por omisión, en el escritorio). Devuelve su ruta.

    Lanza OSError si no es Windows o si PowerShell no lo puede escribir."""
    if sys.platform != "win32":
        raise OSError("El acceso directo solo se puede crear en Windows.")
    if not os.path.exists(RUTA_ICO):
        escribir_ico()
    ruta = os.path.join(carpeta or carpeta_escritorio(), nombre + ".lnk")
    guion = "; ".join([
        f"$a = (New-Object -ComObject WScript.Shell).CreateShortcut({_comillas(ruta)})",
        f"$a.TargetPath = {_comillas(pythonw())}",
        "$a.Arguments = '-m riegolibre_escritorio'",
        f"$a.WorkingDirectory = {_comillas(RAIZ)}",
        f"$a.IconLocation = {_comillas(RUTA_ICO + ',0')}",
        "$a.Description = 'RiegoLibre: diseño de riego por goteo'",
        "$a.Save()",
    ])
    resultado = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", guion],
                               capture_output=True, text=True, timeout=60,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if resultado.returncode != 0 or not os.path.exists(ruta):
        raise OSError((resultado.stderr or resultado.stdout or "PowerShell no pudo crear el acceso directo").strip())
    return ruta
