# RiegoLibre

Programa de escritorio libre (GPL-3.0) para diseñar riego tecnificado, réplica de lo esencial de IRRICAD. Primero goteo,
luego aspersión. El complemento de QGIS se retiró el 2026-12-01 (decisión del usuario): solo queda el programa de escritorio.
El usuario (Jhonatan, habla español) da las instrucciones y valida la hidráulica y la interfaz; Claude escribe el código.
Repositorio: https://github.com/xjhona/riegolibre (rama `main`, cuenta gh `xjhona`).

## Estructura
- `riegolibre/nucleo/`: motor de cálculo en Python puro, sin Qt.
- `riegolibre_escritorio/`: el programa (PySide6, `RiegoLibre_escritorio.bat`). Nunca `import qgis`.
  Leer `docs/notas/programa-escritorio.md` antes de tocarlo.
- `mcp_riegolibre/`: servidor MCP que diseña con el mismo motor.
- `tests/`, `muestras/` (datos del cliente, no se sube a git).
- Detalle de cada módulo y de los métodos de cálculo: `README.md`.

## Ejecutar y probar
- Pruebas, desde la raíz del repo, con un Python que tenga PySide6 (`requisitos_escritorio.txt`):
  `QT_QPA_PLATFORM=offscreen timeout 600 python -m unittest discover -s tests -t .`
  (el `python` de bash es el alias de la Tienda y no sirve: usar la ruta completa o `py -3.13`).
- Estado: 450 pruebas pasan (2026-12-01, tras retirar el complemento y sus pruebas).

## Reglas
- Nada de QGIS. Compatibilidad Qt6: enums con nombre completo, `exec()`.
- Textos de la interfaz solo en español y sin mencionar IRRICAD (decisión legal del usuario; en código y notas sí).
  Moneda USD.
- Validar los cálculos con pruebas contra valores teóricos.
- La zona UTM varía por proyecto (32717, 32718…): nunca fijarla.
- Commits en español, estilo de los existentes. No subir a GitHub sin que el usuario lo pida. Commitear solo cambios propios.
- Cuando el usuario explique algo de IRRICAD (videos, capturas), replicar su comportamiento; lo que descarta, no se hace
  («Number of Laterals», «Even Flow», «Flushing»).
- Toda herramienta nueva va dentro de uno de los menús existentes del programa (o de la barra de iconos). Si no guarda
  relación con ninguno, se crea un menú nuevo. Nunca un botón suelto fuera de ellos.
- Tema visual (claro/oscuro, grises, Bahnschrift): `riegolibre_escritorio/estilo.py` (`tests/test_tema.py` revisa las
  paletas). Los colores de estado (verde/rojo) y de turnos NO se tocan. Falta el CSS verde de la memoria (la vista previa
  es una hoja blanca) y aclarar la serie marrón del terreno en oscuro.
  Para capturas: correr con la plataforma `windows` (no `offscreen`, que rompe la fuente) y `WA_DontShowOnScreen`.
- Todo `.py` nuevo empieza con las tres líneas de autoría (copiarlas de otro archivo; `tests/test_autoria.py` lo exige).
  `LICENSE` y `NOTICE` están en la raíz; el texto legal no se traduce ni se edita.

## Trampas que no hay que olvidar
- Un `QMessageBox` dentro de una prueba la deja colgada: usar `QT_QPA_PLATFORM=offscreen` y `timeout`.
- Bash y Edit convierten `\u200b` y `\n` escritos en heredoc: usar `chr()`.
- La lista de precios `BaseDatos_Costos_COT-2026-001.csv` no está en el repo. En este computador sí existe
  `%APPDATA%\RiegoLibre\base_datos.json` (importada el 2026-10-11): las ventanas muestran sus tuberías, no las genéricas.

## Estado al 2026-12-01
Programa de escritorio: importar del MCP, lienzo y barra de capas, edición en el mapa (lotes, fuente, matriz en tramos,
imán, deshacer), bloque de goteo por lote, turnos, red y bomba, curvas y lotes de DXF, imagen satelital, dibujo libre,
informes (subunidad, materiales y costos, memoria), base de datos por proyecto y biblioteca de bases, exportar a DXF.

Pendientes principales (lista viva y «Por confirmar» en `PENDIENTES.md`):
1. Probar a mano el programa de escritorio con un terreno real; planos en PDF, DEM .tif e instalador.
2. Riego por aspersión: hecha la calculadora de lateral (`nucleo/aspersion.py`); falta el bloque en el mapa y
   las pestañas Outlets/Nozzles del .mdb (las dará el usuario).
3. Importar bombas (pestaña Pumps) y precios de válvulas/equipos en la lista de materiales.
4. Turnos automáticos que equilibren el caudal.
5. Presión estática: ignora la presión de entrada (subestima un poco con bomba).

## Índice de docs/notas/
- `docs/notas/decisiones-usuario.md`: decisiones y criterios del usuario, réplica de IRRICAD.
- `docs/notas/trampas-tecnicas.md`: entorno de este computador, trampas de código, cómo ver videos, qué falta probar.
- `docs/notas/programa-escritorio.md`: el programa: arquitectura, etapas, barra de capas IRRICAD, referencias.
Leer la que corresponda antes de tocar ese tema. Historial detallado de lo construido: `PENDIENTES.md`.
