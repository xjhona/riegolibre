# Programa de escritorio sin QGIS (`riegolibre_escritorio/`)

Pedido del usuario el 2026-11-26: un programa tipo IRRICAD que se instale y corra **sin QGIS**. El prototipo
`riegolibre_app/` (ventana propia sobre las librerías de QGIS) se retiró del repositorio el 2026-12-01, y ese mismo día
también el complemento de QGIS: las menciones al «complemento» de abajo son historia.

## Arquitectura aprobada (2026-11-26)
- PySide6 (Qt) con lienzo propio sobre `QGraphicsView`; nada de `import qgis` (`tests/test_escritorio.py` lo revisa).
- Cálculo: `riegolibre/nucleo` tal cual; geometría (bloque, subdivisión, conector de válvulas): `mcp_riegolibre/motor.py`.
  El núcleo y el motor solo usan la biblioteca estándar. Requisitos del programa (`requisitos_escritorio.txt`):
  `PySide6-Essentials` y, para las curvas de nivel, `ezdxf`, `numpy` y `scipy` (decisión del usuario, 2026-11-27:
  librerías estándar antes que un lector propio; solo las importan `topografia.py` y `satelital.py`, y tarde).
- Proyecto: archivo `.riegolibre` = SQLite con los datos del diseño (formato del `…_datos.json` del MCP), parámetros
  de la red, estilos de la barra de capas, archivos (el DEM) y, de copia, el resumen y las geometrías en GeoJSON. Al
  abrir se vuelve a calcular desde los datos.
- Tema: `estilo.py` (`PALETAS`, `hoja_de_estilo`; venían de `riegolibre/gui/tema.py`, retirado con el complemento el
  2026-12-01); textos propios de Qt
  en español con `qtbase_es.qm` (`estilo.traducir_qt`).
- Pendiente por etapas: 2) edición (dibujar lotes, fuente, matriz con imán, deshacer, bloque por lote, info, tabla);
  3) terreno (curvas, lotes y líneas de DXF e imagen satelital: hecho; falta DEM .tif y otras proyecciones); 4) ventanas del complemento (hecho el 2026-11-29, ver abajo; la base dentro
  del proyecto, el 2026-12-01); 5) exportar DXF/GeoJSON (hecho, ver abajo), falta planos PDF; 6) icono
  propio (hecho), faltan PyInstaller e instalador.

## Decisiones del usuario
- **Barra de capas como la «Layer Bar» de IRRICAD**, no como el panel de QGIS (2026-11-26, con capturas de IRRICAD):
  capas fijas en mayúsculas, una fila compacta cada una, columnas ver (👁) e imprimir (🖨), y debajo «Propiedades de
  la capa» (color, tipo de línea, grosor). Sin leyendas desplegables; los diámetros de la red van en la descripción
  emergente de RED_PRINCIPAL. Código: `capas.py` (sin Qt) y `barra_capas.py`.

## Etapa 2: edición en el mapa (2026-11-26)
- El usuario aprobó el plan sin cambios (barra vertical, imán, deshacer, bloque por lote, info, tabla, proyecto nuevo).
  Se dibuja el lote y al cerrarlo se abre su «Bloque de goteo» (como el complemento). Confirmado y ampliado con el
  video de IRRICAD del 2026-11-27 (ver «Bloque desde una figura del dibujo»).
- Módulos: `edicion.py` (sin Qt: imán, objeto bajo el cursor, cambios que devuelven datos nuevos), `herramientas.py`
  (herramientas del lienzo; la ventana es su «editor»), `dialogo_bloque.py`, `dialogos.py` (nuevo, turnos, ficha,
  tabla de atributos), `fichas.py` (sin Qt: «Información del objeto» con `riegolibre/nucleo/ficha.py`).
- Deshacer: `QUndoStack` con la copia de los datos de antes y de después (`CambioDatos`). `ProyectoRiego.disenar`
  guarda los lotes calculados por sus datos (lote, goteo, terreno y, solo con válvula automática, la fuente): editar
  un lote del Fundo demo tarda ~3.5 s y deshacer es inmediato. La red tarda milisegundos: si estaba calculada, se
  recalcula sola tras cada cambio.
- Lote en el formato del MCP: al editarlo, `anillos` pasa a `contorno` + `huecos`. Turnos fijos en
  `red.turnos_fijos` por nombre de lote (renombrar o borrar el lote los arrastra). Un lote no puede anular un valor
  del proyecto con None (`_config_goteo` ignora los None); para la cinta se usa `""`.
- Proyecto nuevo: `referencia` (E, N) en los datos, solo para abrir el mapa ahí; el EPSG elegido se recuerda en
  los ajustes. La escena mide ±200 km alrededor del origen para poder recorrer un proyecto vacío; con
  `conservar_vista` el origen no cambia al redibujar.
- No se hizo: diámetro por tramo al dibujar la matriz («Pipe Properties»): el motor del MCP siempre dimensiona;
  escribir coordenadas a mano; modo orto. Verificación en pantalla: capturas con la plataforma `windows`; el usuario
  no dio acceso a la pantalla (computer use), falta su prueba a mano.

## Etapa 3: curvas de nivel de un DXF (2026-11-27)
- Pedido del usuario: importar un DXF con curvas de nivel y que el programa lo lea. Solo las curvas (no el lindero ni
  los lotes del DXF). Menú «Terreno → Importar curvas de nivel (DXF)…» y «Quitar el terreno (llano)».
- `topografia.py` (sin Qt) hace lo del complemento sin GDAL: ezdxf lee LWPOLYLINE, POLYLINE (2D y 3D), LINE y SPLINE
  del espacio modelo (`ezdxf.path.make_path` + aplanado a 0.1 m); TIN de Delaunay (scipy) con los vértices; cada
  triángulo marca sus celdas (rasterizado con numpy, como `gdal_grid -a linear`); se borran las celdas a más de la
  distancia máxima de una curva (`distance_transform_edt`, como ComputeProximity) y se recorta al recuadro con datos.
  `LinearNDInterpolator` no sirve: buscar el triángulo de cada celda se atasca con los triángulos finos de las curvas.
- DEM binario del motor `.rdem` (`motor.rejilla_a_bytes`, solo biblioteca estándar: float32 + zlib): el plano de Fruveg
  a 1 m tiene 14.5 millones de celdas; en `.asc` pesaba 142 MB y leerlo en Python puro tardaba minutos en cada
  proceso; en `.rdem`, 5 MB. El terreno queda `{"tipo": "dem", "archivo": "dem_<hash>.rdem", "curvas":
  "curvas_<hash>.json.gz", "origen", "capas", "celda_m", "distancia_max_m"}`; nombres por contenido para que deshacer
  vuelva al terreno anterior; al guardar solo van los archivos en uso (`archivos_en_uso`).
- Capa CURVAS_NIVEL (al fondo de la barra de capas): un elemento por cota, con la cota en la descripción emergente; las
  maestras (cada 5 equidistancias) al doble de grosor. La extensión del proyecto incluye las curvas.
- Fruveg (`Downloads/prueba fruveg.dxf`, 43 MB, capas `_CV` y `_CVD`, 1215 curvas, 520 000 vértices): DEM en ~30 s;
  contra el DEM de GDAL del complemento (`muestras/fruveg_mcp/fruveg_dem.asc`) 4 mm como máximo; con el diseño del MCP,
  presión en las válvulas a 1 cm como máximo y los mismos portalaterales. Falta la prueba a mano del usuario.

## Etapa 3: imagen satelital de fondo (2026-11-27)
- Menú «Terreno → Imagen satelital…» (fuente Google Satélite o Esri World Imagery, las URL del complemento;
  resolución, por omisión 0.5 m; zona = `extension()` del proyecto + 50 m de margen, editable), «Cargar imagen propia
  (con archivo de mundo)…» (JPG/PNG con .jgw/.pgw/.wld en UTM, sin giro) y «Quitar la imagen de fondo».
- `satelital.py` (sin Qt): UTM ↔ geográficas con las series de Krüger hasta n⁶ (Karney 2011; contra PROJ, nanómetros),
  teselas Web Mercator, zoom = el menor que da la resolución pedida sin pasar del mayor con imagen real en el centro
  (Esri: `tilemap`; Google: 404 donde no hay), descarga con `urllib` (8 a la vez, User-Agent genérico), mosaico y
  reproyección bilineal a la cuadrícula UTM con numpy por bloques de 512 filas. Teselas que faltan: gris; más de 1/4
  sin respuesta: error «Revise la conexión a internet». JPEG/PNG se leen y escriben con Qt (`dialogo_satelital.py`:
  `decodificar`, `codificar_jpeg`) y se pasan como función. Límites: 40 millones de píxeles, 3000 teselas.
- `en_segundo_plano(..., con_avance=True)`: la función recibe `avance(fracción, texto)`, que devuelve False al pulsar
  «Cancelar» (la descarga lanza `satelital.Cancelado`).
- Dentro del proyecto como el DEM: `imagen_<hash>.jpg` en `proyecto.archivos` y `datos["imagen"]` = {archivo,
  esquinas [xmin, ymin, xmax, ymax] UTM, columnas, filas, resolucion_m, fuente, zoom, fecha, atribucion}; entra en
  `archivos_en_uso`. La imagen no agranda `extension()` (si no, cada descarga con margen agrandaría la zona), salvo en
  un proyecto sin nada más.
- Capa IMAGEN_SATELITAL, la última de la barra: un `QGraphicsPixmapItem` en z = −10, sin descripción emergente (taparía
  todo el mapa; la fuente y la fecha van en la descripción de la fila de la capa). En «Propiedades de la capa» solo
  «Transparencia» (0–95 %, `estilos_capas[...]["transparencia"]`); el color y la línea se ocultan. El `QPixmap` se
  guarda en el lienzo por nombre de archivo: redibujar no vuelve a leer el JPEG.
- Fruveg (importado del MCP, valores por omisión): Google, zoom 19 (0.30 m en el servicio), 336 teselas en 16 s,
  2876 × 2209 píxeles de 0.5 m, 1.9 MB en el proyecto; los bordes de los lotes caen sobre los caminos de la imagen.
  Falta la prueba a mano del usuario (descargar, ocultar, transparencia, guardar y abrir sin internet).
- Trampa de los guiones de captura: el cálculo en paralelo de los lotes arranca procesos que vuelven a importar el
  guion; sin `if __name__ == "__main__":` cada proceso abre otra ventana y todo se cuelga.

## Etapa 3: lotes y líneas de un DXF (2026-11-27)
- Pedido del usuario: como las curvas, un botón para importar los lotes y cualquier otra línea o polilínea útil
  para el diseño. Menú «Terreno → Importar lotes y líneas (DXF)…» y «Quitar las líneas de referencia».
- `dibujo_cad.py` (sin Qt; lee con `topografia._abrir/_lineas`). Ventana `DialogoDibujo` (en `dialogo_terreno.py`):
  cada capa del DXF se importa como «Lotes», «Líneas de referencia» o «No importar». Por omisión: capas cuyas líneas
  tienen todas cota (curvas) no se importan; con cerradas y nombre de lote (lote, parcela, sector, cuartel…), lotes;
  el resto, líneas de referencia.
- Lotes: polilíneas cerradas (marca de cerrada o último vértice a menos de 1 cm del primero), de 1 m² o más; una
  dentro de otra es su hueco y una dentro del hueco, otro lote. Nombre: el texto (TEXT/MTEXT) de la capa elegida que
  cae dentro del lote, el más cercano a su centro; sin texto, «Lote n»; repetidos, «nombre (2)»
  (`edicion.agregar_lotes`). Las líneas abiertas de una capa de lotes se avisan y no se usan.
- Líneas de referencia: `dibujo_<hash>.json.gz` en `proyecto.archivos`, `datos["dibujo_cad"]` = {archivo, origenes,
  capas}; una segunda importación las suma. Capa DIBUJO_CAD (sobre las curvas), un elemento por capa del DXF con su
  nombre como descripción. El imán de todas las herramientas se pega a sus vértices y tramos (`IndiceIman`: cuadrícula
  de 25 m, para no recorrer miles de tramos en cada movimiento del ratón). Cuentan en `extension()`.
- Lotes y líneas entran en un solo paso de deshacer. Falta la prueba a mano del usuario con un plano real.

## Matriz en tramos con nodos y menú del clic derecho (2026-11-27)
- Pedido del usuario con captura de IRRICAD: la matriz no es un solo elemento; se parte en un tramo por cada par de
  clics (5 clics = 4 tramos y 5 nodos) y los nodos van en su propia capa (NODOS_MATRIZ, como MAINLINE_JUNCTIONS).
- `edicion.partir_en_tramos`: `red.matriz` se guarda en polilíneas de dos puntos; las de más puntos (diseños del MCP)
  se parten al leerlas, y un tramo se parte donde otro termina sobre él (una T). Un nodo es `("nodo", i)`: se
  selecciona antes que el tramo, se arrastra con todos sus tramos; quitarlo une sus dos tramos (o borra el tramo si es
  un extremo suelto; con tres o más tramos no se puede). Doble clic en un tramo lo parte con un nodo nuevo.
- La red se calcula con los tramos (`modelo.calcular_red` pasa `cfg["matriz"]` partida): cada codo es un nodo de la
  red y puede cambiar de diámetro. Por eso el Fundo demo puede dar otra repartición de diámetros que el servidor MCP
  con la polilínea entera (no se volvió a medir: `muestras/` no está en este computador).
- Clic derecho = menú de IRRICAD (`menu_mapa.py`): Seleccionar objeto, Quitar la selección, Capas (ver/ocultar),
  Información del objeto, Terminar y Reiniciar el trazo (solo mientras se dibuja; antes el clic derecho terminaba el
  trazo), Modificar (partir tramo, quitar nodo o vértice, bloque de goteo, borrar) y Zooms. No se hicieron «Invert
  Selection», «Selection Filter» ni «Select ▸»: el programa selecciona un objeto a la vez.

## Números de referencia (Fundo demo, `muestras/demo_mcp/Fundo_demo_datos.json`)
- Complemento en QGIS (importar + «Red principal y bomba» con valores por omisión): 31.257 L/s, **CDT 30.056 m,
  13.166 kW**; 140 mm 681.7 m, 200 mm 14.1 m, 63 mm 432.5 m, 90 mm 375.1 m.
- Programa de escritorio: 31.26 L/s, **CDT 30.042 m, 13.16 kW**, mismos metros. Válvulas a menos de 0.015 m: el
  complemento lee el plano como DEM `.asc` por celda; el programa usa el plano exacto.
- Diferencia de 2 m que se vio al principio: la ventana de la red del complemento empieza con **pérdida en cada válvula
  = 2 m** y el servidor MCP con 0 m. El programa usa 2 m salvo que el diseño traiga `red.perdida_valvula_m`.

## Trampas
- Diseñar el Fundo demo tarda unos 9 s (todo en Python puro): importar y abrir corren en un hilo (`en_segundo_plano`).
- `pythonw.exe` no muestra errores: para depurar, `python -m riegolibre_escritorio`.
- La ventana activa la base de su proyecto para todo el proceso (`usar_base_proyecto`): las pruebas que crean una
  `VentanaPrincipal` deben llamar `soltar_base_proyecto` al terminar, o la base se filtra a las pruebas siguientes.
- `Tuberia` no es hashable (tiene una lista): agrupar por nombre.
- Computer use: la ventana es de `pythonw.exe` (pedir acceso con ese nombre); el cuadro Guardar no acepta rutas en
  la carpeta temporal de Claude.

## Dibujo libre: capa DIBUJO (2026-11-27)
- Pedido del usuario con captura de IRRICAD (botón «Polyline» de la barra «Draw»): dibujar polilíneas,
  circunferencias, etc. en la capa «DRAWING», en español DIBUJO. No entra en el cálculo.
- Botón desplegable al pie de la barra vertical (`QToolButton` con `MenuButtonPopup`): muestra la última figura
  elegida y la flecha abre Polilínea, Línea, Polígono, Rectángulo, Circunferencia y Arco (también en el menú Dibujo).
- `dibujos.py` (sin Qt): `datos["dibujos"]` = [{"tipo", "puntos"}]; circunferencia = [centro, punto de ella];
  arco = [inicio, intermedio, fin]; rectángulo = 4 esquinas (editar una esquina lo vuelve polígono).
  `edicion.py` delega en él los objetos `("dibujo", i)`: selección (antes que el lote), vértices, imán, borrar,
  deshacer. Ficha de información con radio, longitud, perímetro y área. Herramientas: `herramientas_dibujo.py`.
- Falta la prueba a mano del usuario.

## Doble Esc: volver a Seleccionar (2026-11-29)
- Pedido del usuario: Esc dos veces seguidas vuelve a la herramienta Seleccionar, sea cual sea la activa. El lienzo
  lo detecta (`DOBLE_ESC_S` = 0.7 s, sin repetición de tecla; un clic entre los dos lo anula) y emite
  `doble_escape`; la ventana llama `usar_herramienta("seleccion")`. El primer Esc sigue llegando a la herramienta
  (cancela el trazo); el segundo no. Solo con el foco en el mapa. Falta la prueba a mano del usuario.

## Bloque desde una figura del dibujo (2026-11-27)
- Video del usuario en IRRICAD (sin audio): rectángulo en DRAWING → seleccionarlo → botón «Tape Irrigation Block» →
  aviso IMPT 42 «Create block / block entities from selected items. Continue?» Sí → cuadro del bloque (pestaña Block:
  portalateral «Computer Selected», posición Start; válvula al centro; Lateral Direction «User Defined») → OK →
  «Block Lateral: Enter First Point»: dos clics sobre el borde → bloque con laterales, portalateral y válvula.
- Hecho: con una figura cerrada de DIBUJO seleccionada (rectángulo, polígono, circunferencia o polilínea que vuelve
  a su inicio, `dibujos.contorno`), el botón «Lote», Ctrl+B o el clic derecho («Crear bloque de goteo con esta
  figura…») la vuelven un lote (`edicion.bloque_desde_dibujo`: la figura deja el dibujo). Con «No» al aviso sigue la
  herramienta Lote. Cancelar el cuadro no cambia nada; todo queda en un solo paso de deshacer.
- Dirección «User Defined»: casilla «Indicarla en el mapa con dos clics al aceptar» del cuadro (solo para un lote);
  `HerramientaDireccion` (fuera de la barra) da el azimut de 0 a 180° (`edicion.azimut_de`). Esc u otra herramienta:
  se aplica el bloque con la dirección que tenía. Vale también al editar un lote existente.
- Falta la prueba a mano del usuario.

## Menú «Configuración» (2026-11-27)
- Pedido del usuario con capturas de IRRICAD («Settings», pestaña «Irrigation - Design Specific»): el programa no tenía
  dónde cargar la base de datos. `dialogo_configuracion.py`: pestaña «Riego: diseño» con «Base de datos de componentes»
  (ruta del último .mdb en los ajustes, `configuracion/base_mdb`; «…» importa con `importar_irricad` y guarda en
  `ruta_base_usuario()`, la misma base del complemento; «Volver al catálogo genérico») y «Líneas» (grosor de LATERALES,
  PORTALATERALES, MATRIZ_DIBUJADA y RED_PRINCIPAL, `capas.LINEAS_RIEGO`). Los «Wires» de IRRICAD no aplican.
- Los grosores se aplican al proyecto abierto al Aceptar; «Guardar como predeterminados» los guarda en los ajustes
  (`configuracion/grosores`) y se ponen en cada proyecto nuevo o diseño importado del MCP; los proyectos que se abren
  conservan los suyos.
- Otra base: `VentanaPrincipal.base_cambiada` cierra la ventana de la red y recalcula todos los lotes
  (`disenar(forzar=True)`) y la red si estaba calculada; si el emisor o la tubería del diseño no están en la base
  nueva, avisa que se elijan otros en «Bloque de goteo del proyecto».
- Las pruebas usan `RIEGOLIBRE_BASE` y un QSettings .ini temporales: nunca tocar la base ni los ajustes del usuario.

## Base de datos de cada proyecto y biblioteca (2026-12-01)
- Pedido del usuario (captura de «Settings → Irrigation - Design Specific → Component Database» de IRRICAD, que
  guarda solo la ruta al .mdb): asignar una base a cada proyecto. Se aprobó guardar una **copia dentro del proyecto**
  (no la ruta: el proyecto se abre igual en otro equipo) más una biblioteca de bases y una predeterminada.
- `riegolibre/nucleo/base_datos.py`: `BaseDatos.nombre`; `base_del_equipo()` = el archivo `ruta_base_usuario()`
  (la predeterminada, la del complemento); `base_activa()` = la del proyecto si hay una activa
  (`usar_base_proyecto`, `soltar_base_proyecto`, `con_base_proyecto` para un bloque), si no la del equipo; None =
  catálogo genérico. Biblioteca: `carpeta_biblioteca()` = `bases\` junto a la predeterminada, un `<nombre>.json` por
  base (`guardar_en_biblioteca`, `cargar_de_biblioteca`, `eliminar_de_biblioteca` deja `.bak`);
  `llevar_predeterminada_a_biblioteca` copia a la biblioteca la base importada antes (nombre = el del .mdb).
- `ProyectoRiego.base`: copia de la predeterminada al crear (None si no hay); `disenar`, `calcular_red`, `resumen`,
  `geojson` y `memoria_html` corren con `con_base_proyecto`; los procesos que calculan lotes la reciben en
  `_iniciar_trabajador`. La ventana la activa en `_cambiar_proyecto`; `base_cambiada` la activa, marca el proyecto
  como modificado y recalcula todo. En el `.riegolibre`: `datos["base_datos"]` (JSON de la base o null = genérico);
  un proyecto de antes, sin esa clave, toma la predeterminada.
- Ventanas: `dialogo_biblioteca.py` (nuevo; también `importar_mdb` y `pedir_e_importar`, que comparten las otras:
  importar va a la biblioteca con el nombre del archivo, pregunta si reemplaza, y si el equipo no tenía
  predeterminada la deja como tal); Configuración muestra la base del proyecto («…» = biblioteca, «Importar (.mdb)…»,
  «Actualizar desde la biblioteca», «Catálogo genérico»); la ventana de la base edita la del proyecto («Guardar en la
  biblioteca…» con nombre; «Abrir carpeta» pasó a la biblioteca). El complemento de QGIS sigue con la base del equipo.
- Editar una base de la biblioteca (pedido del usuario: IRRICAD tiene un editor de bases aparte): botón «Editar…» de
  la biblioteca (deshabilitado sin selección; el doble clic sigue siendo «Usar en este proyecto»). Abre
  `DialogoBaseDatos(proyecto, parent, biblioteca=nombre)`: mismo editor, pero `_base_para_editar` es la base leída de
  la biblioteca y `_guardar` la escribe con `guardar_en_biblioteca` (deja `.bak`) en cada cambio; título y etiqueta
  dicen qué base se edita; se ocultan importar, «Biblioteca…», «Guardar en la biblioteca…» y «Volver al catálogo
  genérico»; nunca emite `base_cambiada`. Si es la predeterminada del equipo, pregunta una vez por ventana si también
  la actualiza (`hacer_predeterminada`); si el proyecto abierto usa una base con ese nombre, avisa una vez que conserva
  su copia y que la trae «Configuración → Riego: diseño → Actualizar desde la biblioteca» (no la cambia sola).
- Decisión del usuario (2026-12-01): **ningún texto de la interfaz menciona IRRICAD** (riesgo legal). Las bases
  importadas antes guardaban el origen «IRRICAD: archivo.mdb»; se muestra «Importada de archivo.mdb». En comentarios,
  docstrings y notas internas sí se puede citar.
- Falta la prueba a mano del usuario.

## Barra de iconos y barra de propiedades (2026-11-28)
- Pedido del usuario con captura de las dos filas de iconos de IRRICAD. Iconos propios (no se copian los de IRRICAD:
  derechos de autor), dibujados con QPainter en una cuadrícula de 24 × 24 con la tinta del tema y colores de riego
  (`iconos.py`, `DIBUJOS`); `VentanaPrincipal.cambiar_tema` los vuelve a dibujar. Sin archivos SVG.
- Fila 1 (`_crear_barras_iconos`): solo funciones que existen; las de IRRICAD que faltan (aspersores, cables,
  informes, texto, sombreado…) no tienen botón. Las herramientas del mapa comparten su QAction con la barra vertical.
- Fila 2 (`barra_propiedades.py`): capa, color, grosor y tipo de línea; no guarda nada: maneja los controles de
  `BarraCapas` (señal nueva `capa_elegida`), y después las figuras del dibujo libre.
- Los textos de las herramientas ya no llevan glifos (↖, ▱…): la barra vertical muestra icono y texto.

## Ventanas del complemento: informes y base de datos (2026-11-29)
- Pedido del usuario: seguir con la etapa 4. Reescritas en PySide6 (el complemento usa `qgis.PyQt`, QgsSettings y
  las capas del mapa; no se pueden importar). Menú nuevo «Informes» (entre «Red y bomba» y «Configuración»):
  «Resultados de la subunidad…» (Ctrl+U; también doble clic en la tabla de subunidades), «Lista de materiales y
  costos…» (Ctrl+L) y «Memoria de cálculo…» (Ctrl+M; reemplaza «Exportar memoria (HTML)» del menú Proyecto).
  «Configuración → Base de datos de materiales…». Iconos nuevos `materiales` y `base_datos`.
- `informes.py` (sin Qt) hace lo de `integracion/materiales_mapa.py` y `memoria_mapa.py` con las subunidades y la red
  de `ProyectoRiego`: mismas partidas (laterales, emisores, portalaterales con sus prolongaciones, red, conector y
  cierre por lateral, válvula por subunidad, bomba) y los resúmenes de `nucleo.memoria`.
- Lo elegido se guarda en los datos del proyecto (va en el `.riegolibre`, no cambia la clave de cálculo de los lotes
  y marca el proyecto como modificado; no entra en deshacer): `datos["materiales"]["articulos"]` y
  `datos["memoria"]` (título, proyecto, cliente, ubicación, proyectista, observaciones). La lista de precios CSV, la
  moneda, el desperdicio y el proyectista son ajustes del usuario (`materiales/…`, `memoria/proyectista`).
- Resultados de la subunidad: pestañas Resumen (con gráfico), Diámetros del portalateral y Laterales, como el panel
  del complemento; solo muestra. El botón «Bloque de goteo del lote…» abre el bloque para cambiar parámetros (no se
  hizo el doble clic en un diámetro que recalcula con esa tubería).
- Memoria: el plano general es la escena del mapa con las capas visibles (`lienzo.imagen_plano`, fondo blanco,
  escala y norte, densidad 2 para que los trazos de grosor fijo no salgan finos). Exporta PDF, ODT y HTML.
- Base de datos: la ventana del complemento con «Agregar/Editar/Duplicar/Eliminar» y buscar; el diseño se recalcula
  una sola vez al cerrarla si hubo cambios. Al cambiar la base se cierran las ventanas de informes.
- matplotlib pasa a `requisitos_escritorio.txt` (sin él la ventana y la memoria salen sin gráficos y lo avisan).
- Pruebas: `tests/test_escritorio_informes.py`. Falta la prueba a mano del usuario.

## Exportar a DXF y GeoJSON (2026-11-29)
- Pedido del usuario: exportar a DXF como IRRICAD. «Proyecto → Exportar → Exportar a DXF…» (Ctrl+E): un cuadro con
  las capas de la barra (marcadas las visibles; la imagen satelital no se exporta) y luego dónde guardar.
- `exportar_dxf.py` (sin Qt, ezdxf, DXF R2013): una capa del DXF por capa de la barra, sin tildes (VÁLVULAS →
  VALVULAS), con su color (RGB), tipo de línea (Continuous, DASHED, DOT, DASHDOT) y grosor (0.25 mm por píxel, al
  grosor válido más cercano); las no elegidas quedan creadas pero apagadas. Coordenadas UTM en metros
  ($INSUNITS = 6). Lotes: polilíneas cerradas (sin calcular, en rojo); laterales: LINE; portalateral: polilínea;
  válvulas: bloque VALVULA con atributos invisibles SUBUNIDAD, TURNO, PRESION_M y CAUDAL_M3H; fuente: bloque
  FUENTE; matriz: LINE por tramo y bloque NODO en cada nodo; red: polilínea por tramo con el color de su diámetro
  (`capas.PALETA_DIAMETROS`, la del mapa) y la tubería como texto a lo largo; dibujo libre: CIRCLE y ARC exactos;
  curvas de nivel: polilíneas con su cota como elevación y las maestras más gruesas. Alto de los textos: diagonal
  del proyecto / 300, redondeado a 0.25 m (mínimo 0.5 m).
- El DXF pasa `audit()` de ezdxf y el propio programa vuelve a leer sus lotes (con los rótulos de TEXTO como nombre).
- «Exportar a GeoJSON…»: el GeoJSON del servidor MCP (`ProyectoRiego.geojson`).
- Falta: abrirlo a mano en AutoCAD/BricsCAD/LibreCAD para confirmar colores, grosores y bloques; IRRICAD puede tener
  opciones de exportación que aquí no están (por ejemplo, elegir la versión del DXF o exportar solo lo seleccionado).

## Icono propio y acceso directo (2026-11-29)
- Pedido del usuario: el acceso directo mostraba el icono de Python. `icono_app.py` dibuja con QPainter una gota sobre
  una línea de goteo en un cuadro verde redondeado (sin la línea por debajo de 32 px). Es el icono de la ventana
  (`app.setWindowIcon`) y, con `SetCurrentProcessExplicitAppUserModelID("RiegoLibre.Escritorio")`, el de la barra de
  tareas (sin eso Windows agrupa la ventana con Python).
- `riegolibre_escritorio/riegolibre.ico` (en el repositorio): PNG de 16 a 256 px dentro del .ico, escrito por
  `icono_app.escribir_ico()`; volver a correrlo si cambia el dibujo.
- `acceso_directo.py`: «Ayuda → Crear acceso directo en el escritorio» (solo Windows) escribe `RiegoLibre.lnk` con
  WScript.Shell por PowerShell: `%LOCALAPPDATA%\Python\bin\pythonw.exe -m riegolibre_escritorio` en la carpeta del
  repositorio, con el .ico. El acceso del escritorio del usuario (OneDrive\Escritorio) se actualizó así el 2026-11-29.

