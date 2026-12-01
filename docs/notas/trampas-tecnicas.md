# Trampas técnicas (RiegoLibre)

## Entorno de este computador
- El complemento de QGIS se retiró el 2026-12-01; QGIS ya no hace falta.
- Pruebas: `QT_QPA_PLATFORM=offscreen` y `timeout`, porque un `QMessageBox` en una prueba la deja colgada.
  Para ver texto en capturas sin pantalla: `QT_QPA_FONTDIR=C:\Windows\Fonts`.
  El `python` de bash es el alias de la Tienda y no sirve; usar `C:\Users\Jhonatan\AppData\Local\Python\bin\python.exe`.
- Falta `%APPDATA%\RiegoLibre\base_datos.json` en este computador: las pruebas usan el catálogo genérico (menor PVC: 63 mm).
- La lista de precios `BaseDatos_Costos_COT-2026-001.csv` no está en el repo (dato comercial): copiarla a mano.
- `muestras/` está ignorada en git (datos del cliente: DXF de Fruveg, videos).

## Código
- Ni el núcleo ni el programa importan QGIS. Compatibilidad Qt6: enums con nombre completo, `exec()` en vez de `exec_()`.
- En este entorno Bash y Edit convierten `\u200b` y `\n` dentro de cadenas escritas por heredoc en caracteres reales: usar `chr()`.
- Con otra sesión trabajando en el mismo árbol: commitear solo los cambios propios.
- Lienzo del programa de escritorio (Qt raster): una pluma cosmética de más de 1 px cuesta ~30 veces más que una de
  1 px (Qt contornea vértice a vértice; extremos y uniones redondos lo triplican). Las curvas de nivel van en
  `ElementoCurvas` (tramos, simplificación por zoom, caché de pantalla y borrador de 1 px mientras se hace zoom):
  no volver a un `QGraphicsPathItem` por cota. `QPolygonF` desde numpy: copiar la memoria (`poligono_de`).

## Ver videos del usuario
Ahora hay `ffmpeg` en el PATH: `ffmpeg -i video -vf fps=… salida_%03d.png` y leer los fotogramas con Read.
(Antes se servían con `http.server` desde `.claude/launch.json` y se cargaban como blob en el navegador del panel.)

## Hechos sin probar a mano
La lista detallada de qué confirmar está en `PENDIENTES.md` («Por confirmar»).
