# Vulcan's Hoard

La sonda de solo lectura `vulcan_link_health` comprueba la conexión HTTP autenticada del agente sin argumentos ni activar motores del estudio.

Vulcan's Hoard es un estudio 3D local: una biblioteca con búsqueda de tus modelos imprimibles y editores de relieve, imagen a 3D, siluetas, CAD medido y terreno.

[English](README.md)

## Qué es

Vulcan indexa los archivos STL, 3MF, OBJ, GLB y glTF de tu PC, y también los FBX si Blender está disponible. Mide las mallas que puede leer, genera miniaturas en la CPU si están activadas, encuentra duplicados y guarda etiquetas, notas y una ficha de marketplace por modelo. La misma biblioteca está disponible por MCP para buscar modelos, consultar sus dimensiones registradas y redactar fichas.

El estudio tiene siete mesas: la biblioteca (Vulcan), relieve editable de figuras y proyectos de Blender (Gepetto), generación y refinado de imagen a 3D (Daedalus), composición y extrusión de siluetas (Plato), CAD medido con ensamblajes (Heron), terreno y ciudades imprimibles (Gulliver) y la [cola de impresión](docs/PRINTING.md) (Imprimir). Todas empiezan apagadas y cada una se enciende al abrirla. En **Estudio** eliges cuáles se quedan encendidas y ves los proyectos compartidos. La automatización opcional vigila las carpetas de la biblioteca y las reescanea al activarla, o reanuda los trabajos de Daedalus que siguen en cola. Listar las herramientas MCP no arranca aplicaciones ni motores. Los proyectos compartidos guardan los identificadores y las revisiones nativas y conservan referencias con SHA-256 a los archivos exportados. Con la biblioteca activa puedes indexar los STL, 3MF y OBJ registrados y vincularlos al proyecto.

La biblioteca se queda en la máquina: SQLite con FTS5 y miniaturas WebP, sin cuenta.

## Qué hace

**Biblioteca**

- [Articulación de mallas inferidas](docs/ARTICULATION.md) por MCP con marcas de contacto vinculadas al origen desde el visor, primeros planos comparables, reparación local de encastres, retoque de color y superficie por material a partir de referencias conservadas, limpieza configurable de motas claras aisladas, sustitución reversible de regiones articuladas, piezas reconstruidas por separado, paneles con una esquina cortada a partir de un expediente de revisión fija y exportación articulada para juego con límite de triángulos.
- [Bloqueo de primitivas](docs/blocking.md) por MCP. Crea una toma editable con dos manos sencillas y accesorios opcionales, exporta un GLB articulado y obtiene mapas de la misma cámara, capas transparentes y contactos de agarre por clave.
- [Composición de bloqueos con un rig detallado](docs/blocking.md#composición-detallada). Renderiza color y profundidad con la cámara, la escalera y las claves de agarre a una mano conservadas.
- [Pase de hoja en modelos detallados](docs/blocking-pass.md) por MCP, con articulaciones para ambas manos, medida de los agarres, poses congeladas y guías de vídeo.
- Tú eliges las carpetas raíz, con patrones de inclusión y exclusión, política de miniaturas por raíz y tamaño mínimo de archivo. El escaneo incremental compara el tamaño y la fecha de modificación, y después el SHA-256. Usa un grupo de procesos cuando hay varios configurados y muestra el progreso y el tiempo estimado. Activa la automatización de la biblioteca para vigilar las raíces configuradas para ello.
- Geometría con `trimesh`: triángulos, caja envolvente en mm, volumen, superficie, estanqueidad, número de cuerpos y estimación de unidades. GLB y glTF se miden como escenas; FBX pasa por Blender si está instalado.
- Miniaturas en Python puro (numpy y Pillow, sin GPU ni OpenGL) y un visor three.js con órbita y rejilla de cama de impresión.
- Por dónde ibas: una pieza que llevas días sin abrir vuelve con la misma hoja y el mismo punto de vista, y un aviso dice qué le hiciste y qué tenías abierto al lado (con el Hub de la familia en marcha).
- Búsqueda con SQLite FTS5 (sin distinguir acentos, por prefijo) sobre nombre, etiquetas, notas, colección y texto de la ficha, con filtros por raíz, formato, etiqueta, colección, álbum, estanqueidad, ficha, duplicados, estado, tamaño, rango de tamaño registrado y rango de triángulos.
- Duplicados exactos por hash y casi duplicados por triángulos, volumen y extensiones, con una página de revisión para ambos.
- La galería enseña una vez los archivos iguales, con cuántos hay, y una vez lo que dejó un trabajo (las capas de una exportación, las versiones de un mapa), con su nombre. Las dos cosas se abren para ver sus archivos. Primero lo más reciente, hasta que elijas otro orden.
- Colecciones por carpeta y álbumes manuales. Descarga un álbum en ZIP con sus archivos principales y un manifiesto con referencias, dimensiones y archivos ausentes. Las etiquetas y notas se conservan al reescanear. Con ratón, los modelos arrastrados a «Colecciones» en el menú entran en un álbum, con deshacer.
- Comparación de revisiones de dos STL, OBJ o 3MF en unidades físicas, con alineación rígida opcional y vista de desviación.
- Variantes LOD con desviación máxima medida sobre muestras, renders multivista, fotos de ficha renderizadas con Blender, exportación GLB para web, validación glTF con el validador de Khronos y detección del laminador.
- [Figuras para imprimir a color](docs/mesh-tools.md#figures-to-print-in-colour-and-a-picture-of-any-mesh): una malla generada o escaneada a su altura, cerrada, con peana y con su textura reducida a unos pocos filamentos, y un render de cualquier malla con sus colores.
- [Piezas para vender](docs/PRODUCTS.md): fotos de producto hechas con Blender, vídeo girando, comprobación de impresión con gramos y horas, y un 3MF colocado para imprimir, para una pieza o una carpeta entera con el mismo aspecto.
- [Etiquetas impresas](docs/LABELS.md) con código QR o Data Matrix, nombre y agujero o hueco para adhesivo, varias por placa, en STL y en 3MF con su cambio de filamento.
- Piezas vinculadas a la cosa de HomeHoard para la que se hicieron, que se vuelven a imprimir con la capa, las paredes, el relleno y los soportes de la última vez, escritos a mano o leídos de los archivos del laminador.
- [Cola de impresión](docs/PRINTING.md): qué hace falta y para cuándo, repartido en camas según material, altura, colores y las horas en que hay alguien en casa; piezas que se mueven a mano, laminado sin abrir el laminador, rollos con lo que queda, avance y cámara mientras imprime, lo que falló y el ajuste que funcionó, y el coste de cada pieza. Impresoras con Klipper, OctoPrint o PrusaLink, o sin conectar.
- Texturizado con IA por proyección de vistas (Blender y ComfyUI) y mesa 3D con muchos modelos mediante impostores octaédricos.
- Habitaciones texturizadas a partir de un boceto o un plano fotografiado. Permite ajustar un tabique horizontal o vertical, comparar las superficies y guardar un nuevo GLB conservando el original.

**Fichas de marketplace**
- Una ficha por modelo (título, descripción en markdown, etiquetas, categoría, precio orientativo, idioma) y un botón de copiar ficha.
- Fichas de carpeta para productos que ocupan una carpeta entera: `cults3d.json` con título, descripción en inglés y exactamente 20 etiquetas únicas, validada contra un `cults3d_template.json` opcional. Estados: sin ficha, borrador, revisada y aprobada. Puedes redactarlas con el modelo global de Faustus o generar un borrador determinista para cada carpeta de una raíz. Exportación a CSV, Markdown o JSON.
- Organiza una colección: pega una lista de grupos y miembros y Vulcan planifica, aplica y deshace los movimientos de carpetas. Omite las colisiones y, al deshacer, puede retirar las carpetas vacías que creó.
- Exportación combinada de fichas de modelos y carpetas en JSON desde **Fichas** o con `listings_export_catalog` para importarlas en Mercator. Un catálogo grande se puede leer por páginas (`page`, con `has_more` y `next_page`).

**Estudio**
- [Piezas a medida](docs/PIECES.md): soportes, tapas, ganchos, cajas, clips, adaptadores, macetas, marcos y hasta 50 recetas desde una frase, un boceto o una foto junto a una moneda. Las medidas se arrastran o se escriben sobre la pieza. Dice por dónde se parte y con cuántos kilos, con el arreglo listo, y una prueba de encaje corta ajusta las holguras a tu impresora y tu plástico (Heron).
- De texto o especificación a CAD paramétrico en milímetros: primitivas, booleanas, patrones, bocetos acotados, extrusiones, revoluciones, parámetros con nombre, informes de intención de diseño, ajuste de una receta a una malla medida, regeneración y variantes.
- Bocetos con restricciones, operaciones sobre caras con nombre, ensamblajes con relaciones, comprobaciones de interferencia y holgura de rosca y exportación STEP y STL (Heron).
- Modelado con código: ejecuta un programa que proporciones o pide al modelo global de Faustus que lo redacte. Un entorno Python separado basado en Blender lo ejecuta y Vulcan comprueba la malla obtenida con las medidas solicitadas. Consulta [la guía del motor](docs/code-model.md).
- Inspección para configuradores web, impresión FDM y entrega de activos animados. La preparación guarda un archivo nuevo con un recibo. Las herramientas de animación comprueban esqueletos y clips, recortan y remuestrean clips, importan y exportan FBX y transfieren animaciones a otro esqueleto.
- Imagen a 3D con recorte de fondo y reconstrucción multivista conjunta en una GPU. La generación a partir de una sola imagen puede repartir etapas entre las GPU reservadas. Relieve editable de figuras, extrusión de siluetas y terrenos y ciudades con vista 3D previa del área y exportación STL o 3MF.
- Maquetas en relieve de mapas inventados: costa, ríos, bosques, villas, nombres, un viaje y nubes sobre lo desconocido, en losetas que encajan y separadas por colores ([detalle](docs/WORLD-MODELS.md)).
- Maqueta de una excursión: suelta en **Mapas** un archivo GPX, KML o GeoJSON y el recorrido encuadra el terreno, le da nombre y queda en relieve y en su propio color, listo para imprimir.
- Análisis espacial: dónde colocar sedes de servicio para cubrir la demanda dentro de un tiempo de viaje y cribado de parcelas por pendiente, acceso y restricciones.

El estudio, la biblioteca, el espacio de figuras y los mapas están en castellano y en inglés: usan inglés si el navegador está en inglés y castellano en los demás casos.

## Inspeccionar y crear atlas UV

En un GLB rígido sin texturas, elige la resolución y pulsa **Crear variante UV**. El nuevo modelo tiene islas planas a la misma escala en todos los materiales. Descarga el GLB y una guía de pintura PNG transparente por material. Al pulsar **Medir UV** en la variante guardada recuperas sus plantillas. Consulta la [guía de atlas UV](docs/UV-LAYOUT.md) para conocer los límites y la geometría admitida.

Abre un GLB en la biblioteca y pulsa **Medir UV** en **Preparar**. Selecciona un material para ver su atlas. El verde marca las zonas cubiertas una vez y el naranja los solapes. Una arista compartida cuenta una vez. La simetría y las repeticiones pueden ser intencionadas. Revisa el material señalado antes de mover islas o volver a desplegar caras sin área.

El informe cuenta los triángulos sin UV, sin área o fuera del cuadro por primitiva de malla. La ocupación y el solape se estiman sobre todo el cuadro con 128 × 128 centros de muestra. La ocupación incluye el solape. Pueden pasar inadvertidos detalles pequeños. Se mide el canal `TEXCOORD_0` original una vez por definición de malla, sin aplicar transformaciones de textura, repetir instancias ni cruzar materiales. El original queda intacto.

Admite GLB sin compresión con triángulos y datos internos, hasta un millón de triángulos, 128 materiales y 2048 primitivas. El mismo informe está disponible en `GET /library/api/models/{id}/uv-inspection` y en MCP con `asset_uv_inspect` y el `id` de biblioteca o la ruta absoluta `path` del GLB.

## Cambiar una pieza

Haz un agujero donde pulses, une o resta un bloque, un cilindro u otra pieza de la biblioteca, corta por un plano o escala. Sirve para cualquier pieza, también las descargadas. El visor enseña encima lo que se añade y lo que se quita, con las medidas, el volumen y los gramos de antes y después. El archivo original no cambia y cada cambio se puede quitar. Las piezas hechas con una receta CAD tienen sus medidas en los parámetros CAD.

Cuando un agente trabaja en modo propuesta, sus cambios esperan sobre la pieza: conserva unos, descarta otros y deshaz cualquiera. Con las herramientas `piece_edit`, `piece_changes_get` y `print_weight_set`. Todo está en [cambios sobre una pieza](docs/PART-CHANGES.md).

## Con las demás apps

Vulcan entrega y recibe materiales de la familia: modelos, piezas CAD, siluetas, figuras, generaciones, terrenos y proyectos, cada uno con su vista previa. Se arrastran a la bandeja y se abren con `Ctrl K`. También acepta una imagen o un SVG para cortar su silueta (`vulcan_silhouette_from_image`), una imagen para generar un modelo (`vulcan_model_from_image`), un lugar o una ruta para levantar su terreno (`vulcan_terrain_from_place`) y el relieve de un mapa inventado para imprimirlo (`vulcan_model_from_map`). Lo que declara está en `x-family.materials` de `faustus-plugin.json`.

## Variantes de una pieza

La ficha de un modelo muestra las variantes hechas desde el mismo original: copias simplificadas, atlas UV y las versiones coloreadas o remodeladas que entregan otras apps de la familia. Cada una lleva su imagen, medidas, volumen, colores y el cambio respecto al original. Compara dos lado a lado con una sola cámara y mide la separación entre sus superficies. **Llevar a otra app** envía la variante exacta a un estudio térmico, a un proyecto de color, a uno de escultura, a un plan de taller o al registro de un sensor, y la respuesta queda enlazada en ella. En [variantes de una pieza](docs/PIECE-VARIANTS.md) están las herramientas MCP y las rutas HTTP.

## Cómo ejecutarlo

El paquete declara Python 3.11 o superior y requiere SQLite con FTS5. Para compilar la interfaz y usar las herramientas basadas en Node, usa Node 22.13 o superior. El escaneo y las miniaturas usan la CPU. Blender, ComfyUI, el motor de modelado con código y el entorno GPU y los pesos de Daedalus solo hacen falta para las operaciones que los usan. Consulta [la instalación del estudio](docs/STUDIO.md).

Windows:

```powershell
git clone https://github.com/Luissalet/VulcanHoard.git
cd VulcanHoard
python -m venv venv
venv\Scripts\python -m pip install -r requirements.txt
venv\Scripts\python scripts/build_studio.py   # compila las interfaces
venv\Scripts\python -m vulcan                 # http://127.0.0.1:5186
```

Linux y macOS:

```sh
git clone https://github.com/Luissalet/VulcanHoard.git
cd VulcanHoard
python3 -m venv venv
venv/bin/python -m pip install -r requirements.txt
venv/bin/python scripts/build_studio.py   # compila las interfaces
venv/bin/python -m vulcan                 # http://127.0.0.1:5186
```


Abre la URL que aparece al arrancar (http://127.0.0.1:5186 por defecto). Abre **Biblioteca** y añade una carpeta en **Carpetas** (**Folders**). `scripts/launch.py` busca un puerto libre a partir del preferido, o usa ese puerto si `PORT_STRICT=1`. Después arranca el estudio y abre el navegador cuando está listo. `scripts/dev.py` ejecuta la API de la biblioteca y Vite para desarrollo. `scripts/selftest.py <carpeta>` escanea una carpeta en un directorio de datos temporal e imprime un informe. Ejecuta los guiones con el Python del entorno virtual.

| Variable | Por defecto | Significado |
|---|---|---|
| `VULCAN_PORT` | 5186 | Puerto preferido del estudio. `--port` tiene prioridad. `PORT_STRICT=1` exige el puerto elegido. El lanzador y el servidor de desarrollo de la biblioteca también aceptan `PORT` como alternativa. |
| `VULCAN_DATA_DIR` | `<repo>/data` | Ajustes y proyectos del estudio, base de datos y miniaturas de la biblioteca, token de la aplicación, planes y exportaciones. `--data-dir` tiene prioridad con `python -m vulcan`. |
| `VULCAN_ALLOWED_HOSTS` | | Nombres de host extra aceptados tras un túnel, separados por comas |
| `VULCAN_THUMBS` | 1 | 0 omite las miniaturas |
| `VULCAN_THUMB_SIZE` | 512 | Lado base de la miniatura en píxeles. Las miniaturas adaptativas de mallas con pocas caras pueden usar tres cuartas partes del tamaño base. |
| `VULCAN_MAX_FILE_MB` | 300 | Los archivos mayores se listan como omitidos |
| `VULCAN_SCAN_WORKERS` | Número de CPU menos 2, como mínimo 1 | Procesos para calcular el hash, analizar mallas y generar miniaturas. Con 1 se ejecuta en el mismo proceso. |
| `VULCAN_SKIP_SMALL_BYTES` | 0 | Tamaño mínimo por defecto de las raíces nuevas |
| `VULCAN_WATCH` | 1 | Vigilancia de carpetas en la biblioteca autónoma. En el estudio la controla el interruptor de automatización de la biblioteca. |
| `VULCAN_AUTOSTART` | 1 | Reescaneo de las raíces activas al arrancar la biblioteca autónoma. En el estudio lo controla el interruptor de automatización de la biblioteca. |
| `VULCAN_FAUSTUS_URL` / `HOARD_FAUSTUS_URL` | Detección local de Faustus | La primera indica la dirección de Faustus para el copiloto de Vulcan. La segunda también configura la dirección de Faustus para las consultas al modelo global. |
| `VULCAN_BLENDER` / `VULCAN_BLENDER_VERSION` | La instalación de Windows más reciente que se detecte, después `PATH` | Indica el ejecutable de Blender de la biblioteca o selecciona una versión mayor y menor detectada en Windows. |
| `HOARD_COMFY_URL` | http://127.0.0.1:8188 | Dirección de ComfyUI para generar texturas. Si se indica, tiene prioridad sobre `comfy.url` en `backend.json`. |
| `VITE_PORT` | 5173 | Puerto preferido de Vite para desarrollar la biblioteca. |

El estudio escucha por defecto en `127.0.0.1`. Su guarda HTTP admite `localhost`, `127.0.0.1` y `[::1]` como nombres de host. Usa `VULCAN_ALLOWED_HOSTS` para añadir nombres, por ejemplo si accedes por un túnel. Vulcan usa el modelo global configurado en Faustus para redactar fichas, generar CAD y otras tareas de texto o visión. Indica la dirección de Faustus con `HOARD_FAUSTUS_URL`. La biblioteca también admite `faustus.url` en `<DATA_DIR>/backend.json`. Vulcan también puede detectar la dirección de Faustus que comunica el Hub.

## Conexión con Faustus y el Hoard Hub

**Direcciones de familia.** `faustus-plugin.json` declara `x-family.open`, de modo que la paleta y la búsqueda del Hub abren el elemento exacto: `hoard://vulcan/model/<id>` abre la ficha del modelo (`/library/#/modelo/<id>`) y el trabajo de cada módulo alojado se abre dentro de él (`hoard://daedalus/job/<id>`, `hoard://gepetto/project/<id>`, `hoard://platos/document/<id>`, `hoard://heron/build/<id>`, `hoard://gulliver/model/<id>`). La ficha del modelo muestra **Relacionado en la familia**: lo que guardan las demás Hoards sobre ese modelo. El servidor arma la consulta solo con el nombre guardado (más la colección cuando la hay), siempre en la esfera personal, envíe lo que envíe la página; un elemento desconocido no pregunta nada. Las fichas, anuncios y notas de modelos, las carpetas y los proyectos de Studio se pueden abrir en el elemento indicado por la dirección.

El Hub puede listar y activar o parar los módulos nativos. El manifiesto de producción declara tres relevos: de hoja de personaje a malla de referencia, de malla de referencia a malla articulada, recurso de juego o figura posada, y de 3MF con color a validación de malla para comprobarla en el laminador.

- Vulcan es un plugin de Faustus (`faustus-plugin.json`, puerto 5186 por defecto) y miembro de la familia del Hoard Hub. Incluye Hoard Link en `vulcan/hoard_link/`.
- El bloque `x-knowledge` del manifiesto dice a la memoria central de la familia qué sabe esta app: no escribe ningún tipo; los eventos que emite (`vulcan.model.added`, `vulcan.model.annotation_changed`, `vulcan.job.done`, `gepetto.export.done`, `plato.export.done`, `gulliver.model.ready`, `gulliver.export.done`); y las tablas que su catálogo puede leer (`models`, `listings`, `albums`, `album_models` sin sus columnas ocultas). Ver docs/KNOWLEDGE.md del Hub.
- El botón flotante de Faustus abre el panel copiloto compartido. En la biblioteca puede pasar el modelo, la ficha de carpeta, la raíz o el álbum, los filtros, la selección y el borrador del formulario actuales. Faustus gestiona la conversación y ejecuta las herramientas. Consulta [el contrato del copiloto](docs/copilot.md).
- La pantalla principal del estudio registra cuatro acciones del App Dock junto a un chat de Faustus: `vulcan_project` selecciona un proyecto compartido, `vulcan_filter` filtra proyectos, `vulcan_module` abre un módulo activo y `vulcan_view` muestra Funciones o Proyectos compartidos.
- MCP: `mcp_server.py` sirve el catálogo estático por stdio. El estudio en ejecución también ofrece el catálogo base en `GET /api/agent/tools`. Las llamadas van a `POST /api/agent/call` con el token del estudio de `<DATA_DIR>/mcp-token` (`VULCAN_URL`, `VULCAN_TOKEN_FILE`). Usa `vulcan_modules` para consultar la disponibilidad, `vulcan_set_module` para activar o parar el módulo solicitado expresamente y las herramientas `vulcan_studio_*` para trabajar con proyectos compartidos. El catálogo base tiene más de doscientas herramientas, entre ellas búsqueda, fichas, etiquetas, notas, borrado, estadísticas, duplicados, raíces, reescaneo, importación y comparación de la biblioteca, además de CAD, preparación, animación, validación, texturizado, modelado con código, impostores, habitaciones, análisis espacial y herramientas con prefijo propio para los demás módulos. Las instrucciones usan los datos medidos de la biblioteca para describir los modelos.
- La [biblioteca compartida de skills](docs/mcp-skills.md) puede exponer `print-ready-3d-model`, `web-3d-asset-pipeline`, `blender-asset-production`, `verification-loop`, `studio-vulcan-image-to-3d` y `studio-figure-print-and-slice` cuando están disponibles.
- Las identidades antiguas de MCP y Hub siguen funcionando mediante adaptadores de compatibilidad en frío (`docs/NATIVE-CONNECTIONS.md`).

La [guía de la API](docs/API.md) recoge las rutas del estudio bajo `/api/` y los prefijos de los módulos nativos. Las rutas de estado, raíces, modelos, búsqueda, colecciones, fichas, organización, CAD, inspección y animación de la biblioteca están bajo `/library/api/` en el estudio.

## Estructura

| Ruta | Contenido |
|---|---|
| `vulcan/` | Paquete Python: escáner, geometría, miniaturas, base de datos, API, CAD, herramientas MCP |
| `vulcan/studio_native/` | Los módulos del estudio (Daedalus, Gepetto, Gulliver, Heron, Plato) |
| `vulcan/hoard_link/` | Hoard Link copiado |
| `client/` | Interfaz React de la biblioteca |
| `vulcan/studio/` | Pantalla principal del estudio, controles de módulos, proyectos compartidos y catálogo estático de herramientas |
| `scripts/` | Lanzador, servidor de desarrollo, autoprueba, compilación del estudio, ayudas en Node |
| `docs/` | Guías: estudio, ajuste CAD, comparación, herramientas de malla, habitaciones, análisis espacial, copiloto |
| `tests/` | Tests de pytest y Node |
| `data/` | Directorio de datos locales por defecto (fuera de Git) |

## Pruebas

```bat
venv\Scripts\python -m pytest -q
node --test tests/test_copilot_forms.mjs
```

## Límites

- La biblioteca escanea STL, 3MF, OBJ, GLB y glTF, y también FBX con Blender. STEP, AMF y PLY quedan fuera de los formatos de escaneo.
- El volumen de una malla abierta es una estimación por volumen con signo. Los grupos de casi duplicados son sugerencias, no prueba de copias.
- El generador CAD de la biblioteca exporta STL. Usa el motor booleano instalado o el motor integrado en Python, sujeto a un límite de tiempo. Para exportar a STEP, usa Heron.
- El grosor mínimo de pared es una estimación por muestreo, no una cota.
- Los bocetos de habitación producen una escena paramétrica con muros verticales, no medidas certificadas.

## Licencia

GPL-3.0 para el estudio combinado. Las concesiones de los componentes originales se conservan en [NOTICE-STUDIO.md](NOTICE-STUDIO.md).
