# RiegoLibre

Programa de escritorio libre (GPL-3.0) para diseñar riego tecnificado. La primera etapa es **riego por goteo**.
No necesita QGIS: basta Python con PySide6.

> ⚠️ Está en desarrollo. Verifique los resultados con cálculos manuales o con los catálogos del fabricante antes de usarlos en un proyecto real.

## Estructura

```
riegolibre/
└── nucleo/                 Motor de cálculo en Python puro
    ├── hidraulica.py       Darcy-Weisbach, Hazen-Williams, factor F de Christiansen
    ├── emisores.py         Goteros y cintas: q = k·h^x, autocompensados
    ├── tuberias.py         Tuberías y catálogo
    ├── lateral.py          Lateral emisor por emisor, presión requerida, longitud máxima
    ├── aspersion.py        Aspersión: aspersor y elevador, marco, pluviometría, lateral de aspersores
    ├── portalateral.py     Portalateral (laterales a uno o ambos lados)
    ├── subunidad.py        Subunidad (entrada en extremo o centro) y selección de diámetro
    ├── red.py              Red principal ramificada: turnos, diámetros, clases y bomba
    ├── economia.py         Diámetros de la red por costo total: tubería + energía de bombeo
    ├── precios.py          Lectura de listas de precios e identificación de tuberías
    ├── base_datos.py       Base de datos de materiales: tuberías, laterales con gotero, válvulas, otros
    ├── importar_irricad.py Importación de una base de datos de IRRICAD (.mdb)
    ├── mdb.py              Lector de bases de Access (.mdb, Jet 3 y Jet 4) en Python puro
    ├── ficha.py            Fichas de información de un objeto (formato «Object Info»)
    ├── trazado.py          Trazado automático: orientación, portalaterales y subunidades de un terreno
    ├── materiales.py       Partidas, tubos, desperdicio, costos y exportación a Excel
    ├── memoria.py          Resúmenes de resultados y documento de la memoria de cálculo
    ├── graficos.py         Gráficos de presiones (matplotlib)
    ├── uniformidad.py      EU (Keller-Karmeli), variación de caudal, CU
    └── datos/              Catálogos editables (JSON)
riegolibre_escritorio/      Programa de escritorio (PySide6)
mcp_riegolibre/             Servidor MCP que diseña proyectos con el mismo motor
tests/                      Pruebas automáticas
```

## Instalación y pruebas

```powershell
python -m pip install -r requisitos_escritorio.txt
```

Se abre con doble clic en `RiegoLibre_escritorio.bat` o:

```powershell
.\RiegoLibre_escritorio.bat "C:\ruta\al\proyecto.riegolibre"
```

Pruebas (Python 3.10 o superior; las de las ventanas se omiten sin PySide6):

```powershell
python -m unittest discover -s tests -t .
```

## Programa de escritorio

- **Proyecto → Importar diseño del MCP…** abre el `…_datos.json` de `exportar_proyecto` y rehace los bloques con el
  motor del servidor (`mcp_riegolibre/motor.py`) y el núcleo; los lotes de un GeoJSON aparte y el DEM (`.asc`) quedan
  dentro del proyecto.
- Lienzo propio: zoom con la rueda, desplazamiento arrastrando, **Ver → Toda la extensión**; coordenadas y escala en
  la barra de estado. Al pasar el ratón por un lote, una válvula o un tramo se ven sus datos.
- **Barra de capas** a la derecha, como la de IRRICAD: TEXTO, FUENTE, VÁLVULAS, RED_PRINCIPAL, MATRIZ_DIBUJADA,
  PORTALATERALES, LATERALES y LOTES, con casillas «ver» e «imprimir» y las propiedades de la capa elegida (color,
  tipo de línea y grosor). Los lotes se rellenan con el color de su turno y la red con un color por diámetro.
- Tabla de subunidades abajo (doble clic: acercar a esa subunidad).
- **Red y bomba → Red principal y bomba…**: pérdida en cada válvula 2 m, cabezal 7 m, succión 2 m, eficiencia
  70 %…; une las válvulas a la matriz, dimensiona la red y muestra resumen, tramos, turnos y válvulas.
- **Edición en el mapa** (barra vertical a la izquierda, como en IRRICAD): *Seleccionar*, *Lote* (polígono con
  clics; clic derecho, doble clic o Intro termina, Retroceso quita el último punto, Esc cancela), *Fuente de agua*
  (un punto; reemplaza la anterior), *Tubería matriz* (polilínea desde la fuente) e *Información* (ficha del lote,
  válvula, tramo o bomba). Imán a vértices y bordes de lotes, matriz y fuente (10 píxeles; Mayús lo apaga). Con
  *Seleccionar*: arrastrar un vértice o la fuente, doble clic en un borde agrega un vértice, Ctrl + clic lo quita,
  Supr borra, doble clic dentro de un lote abre su bloque de goteo. **Editar → Deshacer / Rehacer** (Ctrl+Z,
  Ctrl+Y) para todo lo dibujado y editado. Cada cambio recalcula solo los lotes que cambiaron y, si la red estaba
  calculada, la red.
- **Bloque de goteo** por lote (al terminar de dibujarlo o con doble clic) o del proyecto (**Editar → Bloque de
  goteo del proyecto…**): emisor y manguera o cinta de la base de datos, hileras, azimut, bordes, portalateral,
  válvula, criterios y subdivisión. En el lote se guarda solo lo que difiere del proyecto. **Editar → Turnos de
  riego…**: número de turnos y turno fijo por lote.
- **Proyecto → Nuevo**: nombre, zona UTM / EPSG, punto donde empezar a dibujar y terreno (llano o plano inclinado).
  Tabla de atributos (lotes y tramos de la matriz) junto a la de subunidades.
- Proyecto `.riegolibre`: una base SQLite con los datos del diseño, los parámetros, los estilos de capas, el DEM, la
  base de datos de materiales del proyecto y una copia del resumen y de las geometrías en GeoJSON. Exporta la memoria
  de cálculo en HTML.
- **Base de datos de cada proyecto** (2026-12-01): el proyecto guarda dentro de su archivo una copia de la base de
  materiales con que se diseña, así se abre igual en otro equipo y no cambia si después se edita la base de origen.
  **Configuración → Biblioteca de bases de datos…** reúne varias bases con nombre (`%APPDATA%\RiegoLibre\bases\`):
  importar un .mdb, usar una en el proyecto, elegir la predeterminada de los proyectos nuevos (es
  `base_datos.json`) y eliminar. **Configuración → Configuración… → Riego: diseño** muestra
  la base del proyecto, con «Actualizar desde la biblioteca» y «Catálogo genérico». **Base de datos de materiales…**
  edita la del proyecto y la puede guardar en la biblioteca. La base es un JSON propio de RiegoLibre; el .mdb solo
  se lee al importarlo.

Detalle en `docs/notas/programa-escritorio.md`; pruebas en `tests/test_escritorio*.py`.

## Cálculo de la red principal y bomba

- **Turnos**: en cada turno funcionan solo sus válvulas.
- **Carga en la fuente**: la necesaria para que la válvula más desfavorecida reciba su presión, con la pérdida de la válvula. Además, ningún punto de la red puede bajar de la presión mínima, incluidos los puntos altos del terreno según el DEM.
- **Diámetro de cada tramo**: el menor que cumple la velocidad máxima y, opcionalmente, la pérdida unitaria máxima.
- **Clase de presión**: la más baja que soporta la presión máxima real del tramo, incluidos los puntos bajos del terreno.
- **Bomba**: CDT = presión a la entrada de la red + pérdidas del cabezal + altura de succión. Potencia = ρ·g·Q·CDT / η.
- **Diámetros por costo total** (opcional): compara el costo de las tuberías con el valor presente de la energía de bombeo.
  - Los precios por metro salen de la última lista de precios abierta en la ventana de materiales, con sus artículos elegidos y su desperdicio. Las tuberías sin precio no se consideran.
  - Energía de cada turno = potencia al eje / eficiencia del motor × horas de bombeo. Las horas del año se reparten por igual entre los turnos.
  - Valor presente = energía anual × (1 − (1 + i)^−n) / i.
  - La búsqueda parte del menor diámetro que cumple y prueba, tramo a tramo, el diámetro inmediato superior e inferior. Aplica el cambio que más baja el costo y repite hasta que ninguno lo baja. Los criterios de velocidad y presión se siguen cumpliendo.

Por ahora solo se calculan redes ramificadas, sin circuitos cerrados.

## Base de datos de materiales

- **Importar base de IRRICAD (.mdb)** lee el archivo directamente, sin instalar Microsoft Access ni drivers (lector propio en Python, para Access 97 y 2000-2003). Se importan las pestañas *Pipes*, *Tapes*, *Valves* y *Other Hydraulics*. Las bombas, los aspersores y las boquillas se dejan para más adelante.
- La base se guarda en `%APPDATA%\RiegoLibre\base_datos.json`. Al importar otra vez o al volver al catálogo genérico, la anterior queda como copia de respaldo (`.bak`). La variable de entorno `RIEGOLIBRE_BASE` permite usar otro archivo.
- Las ventanas de diseño ofrecen las tuberías según su uso en IRRICAD: *L* para laterales, *Z* para portalaterales y *M* para la red principal. Las tuberías sin uso quedan en la base, pero no se ofrecen. Si la base no tiene tuberías para un uso, se usan las del catálogo genérico.
- Los laterales con gotero (*Tapes*) aparecen como tuberías de lateral. Al elegir uno, su emisor y su espaciamiento quedan fijados. El emisor sigue q = k·hˣ (L/h y m). Con x = 0 es autocompensado desde la *Minimum PC Pressure* (o, si no hay, desde la presión mínima) hasta la presión máxima. El *barb factor* se usa como longitud equivalente de cada emisor.
- Las válvulas y los otros elementos hidráulicos guardan su pérdida H = K·Qⁿ + C (H en m, Q en m³/h) y su rango de caudal. Todavía no entran en el cálculo.

## Método de cálculo

**Lateral.** Se calcula paso a paso desde el último emisor hacia la entrada. En cada tramo se suman el caudal real de los emisores aguas abajo, la pérdida por fricción y el desnivel del terreno, ya sea con pendiente uniforme o con el perfil del DEM. La inserción de cada emisor se modela como una longitud equivalente.

**Criterios de diseño.**
- Emisor no compensado: la presión de entrada se fija para que el caudal medio sea el nominal. La variación de caudal admisible es del 10 % por defecto.
- Emisor autocompensado: la presión de entrada se fija para que el emisor más desfavorecido reciba la presión mínima de compensación. Se exige además que ningún emisor quede fuera del rango.

**Portalateral.** Para cada lateral distinto se construye una sola vez su curva: caudal y presiones extremas de los emisores en función de la presión de entrada. Con ella se resuelve el portalateral rápidamente, y con la solución final se calcula cada lateral en detalle.

**Subunidad.** La válvula puede estar en un extremo del portalateral o en el centro. En el centro hay dos ramas que reciben la misma presión, y con pendiente una sube y la otra baja. Los laterales de cada lado pueden tener su propia pendiente transversal.

**Selección del diámetro del portalateral.** Se evalúan todas las tuberías del catálogo y se elige la de menor diámetro nominal que cumple estas condiciones. Entre tubos del mismo diámetro se prefiere la clase de presión más baja: pared más delgada, más diámetro interior y menor precio.
- variación de caudal en toda la subunidad,
- velocidad máxima en el portalateral,
- presión de entrada máxima, si se indica,
- presión nominal de la tubería,
- todos los emisores dentro de su rango de compensación.

**Portalateral telescópico.** Con *Diámetros: hasta dos* o *hasta tres*, el portalateral puede reducir su diámetro hacia el final, donde lleva menos caudal.
- La tubería de la entrada es la que cumpliría sola en todo el portalateral.
- Para el tramo final se prueba cada diámetro menor, con la clase de presión más baja que resiste. Una búsqueda binaria entre las conexiones encuentra el punto de cambio más cercano a la válvula que sigue cumpliendo los criterios: variación de caudal, velocidad en cada tramo y presión nominal de cada tubería.
- Se elige la alternativa con menos material (longitud × diámetro²) y se repite con el tramo siguiente.
- Con la válvula en el centro, el cambio de diámetro está a la misma distancia de la válvula en las dos ramas.
- En el mapa, cada tramo del portalateral lleva su tubería, de modo que el metrado sale por tubería.

**Fricción.**
- Darcy-Weisbach con factor de Swamee-Jain en régimen turbulento y 64/Re en laminar. Es la opción recomendada para laterales, que trabajan con números de Reynolds bajos al final.
- Hazen-Williams como alternativa.

**Convención de pendiente.** Positiva cuando el terreno sube desde la entrada hacia el final.

**Aspersión** (`nucleo/aspersion.py`, primera etapa).
- El aspersor sigue q = k·hᵇ con la presión en la boquilla. Entre el lateral y la boquilla se descuentan la altura del elevador y su pérdida (Darcy a lo largo del tubo más K = 1 de la te). Así el aspersor se comporta como un emisor más y el lateral se calcula con el mismo motor paso a paso del goteo.
- El primer aspersor va a medio espaciamiento de la entrada. La presión de entrada se fija para que el caudal medio sea el nominal (presión media = nominal).
- El lateral cumple si la diferencia de presión entre boquillas no pasa el 20 % de la nominal (regla de Christiansen, un 10 % de caudal) y ningún aspersor sale de su rango de trabajo. *Número máximo de aspersores* busca el lateral más largo que lo cumple.
- Marco rectangular o triangular: pluviometría = q / (Se·Sl). La separación máxima es una fracción del diámetro mojado según el viento: menos de 2 m/s, 60 %; de 2 a 4 m/s, 50 %; más de 4 m/s, 40 % (triangular, +5 %). Si la pluviometría supera la infiltración básica del suelo hay escorrentía. El tiempo de riego es la lámina bruta entre la pluviometría.
- El catálogo `datos/aspersores.json` trae aspersores genéricos (caudal de orificio con Cd 0.95). Los de IRRICAD llegarán con las pestañas *Outlets* y *Nozzles*.

## Servidor MCP

El servidor de [`mcp_riegolibre/`](mcp_riegolibre/README.md) diseña un proyecto a partir de instrucciones con el
mismo motor. El programa lo abre con **Proyecto → Importar diseño del MCP…**.

## Hoja de ruta

- [x] Motor hidráulico de laterales y portalaterales
- [x] Calculadora de lateral con perfil del terreno desde un DEM
- [x] Ventana de subunidad: portalateral y laterales, selección de diámetro
- [x] Portalateral telescópico (dos o tres diámetros)
- [x] Trazado automático de laterales, portalaterales y subunidades sobre un terreno de cualquier forma
- [x] Red principal, carga dinámica total y punto de diseño de la bomba
- [x] Lista de materiales y costos con lista de precios
- [x] Base de datos de materiales: importación desde IRRICAD (fase 1)
- [ ] Base de datos: edición de registros (fase 2) y válvulas y filtros en el cálculo (fase 3)
- [x] Memoria de cálculo (PDF, ODT y HTML)
- [x] Elección de diámetros de la red por costo (tubería + energía de bombeo)
- [x] Riego por aspersión, primera etapa: calculadora de lateral de aspersión
- [ ] Riego por aspersión: bloque en el mapa, red y aspersores de la base de IRRICAD
- [x] Programa de escritorio sin QGIS, primera etapa: importar del MCP, lienzo, barra de capas, red y bomba, proyecto propio
- [x] Programa de escritorio, segunda etapa: edición en el mapa (lotes, fuente, matriz, imán, deshacer, bloque por lote)
- [ ] Programa de escritorio: demás ventanas, planos e instalador
- [x] Se retira el complemento de QGIS (2026-12-01): solo queda el programa de escritorio

## Autoría y licencia

RiegoLibre fue creado por **Jhonatan Chilet**. Copyright (C) 2026 Jhonatan Chilet.

Es software libre bajo la licencia [GPL-3.0](LICENSE), con condiciones adicionales de la sección 7 de esa licencia: toda copia o versión modificada debe conservar la atribución al autor, y no se permite falsear el origen del programa. El texto completo está en [`NOTICE`](NOTICE) y en la ventana **Ayuda → Acerca de RiegoLibre**.

El código se escribió con asistencia de inteligencia artificial (Claude, de Anthropic). La dirección del proyecto, los criterios de diseño y la validación de la hidráulica y de la interfaz son de Jhonatan Chilet.

### Marcas y compatibilidad

RiegoLibre es un proyecto independiente: **no está afiliado, patrocinado ni respaldado por IRRICAD ni por Lindsay Corporation**. «IRRICAD» y los demás nombres de productos o empresas citados son marcas de sus respectivos dueños y se mencionan solo para indicar compatibilidad o para describir un flujo de trabajo parecido. El código es propio; no contiene código, iconos, textos de ayuda ni bases de datos de otros programas. Las bases de IRRICAD (`.mdb`) solo se leen cuando el usuario elige su propio archivo; este repositorio no las distribuye (los `.mdb` de `tests/datos/` son datos ficticios generados con `generar_mdb.ps1`).