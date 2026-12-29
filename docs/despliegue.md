# Actualización y publicación

[Estado por fuente](https://bbotella.github.io/observatorio-gasto-valenciano/estado) · [Ejecuciones](https://github.com/bbotella/observatorio-gasto-valenciano/actions) · [Catálogo de series](../analysis/portal/catalogo.py)

| Flujo | Cuándo se ejecuta | Resultado |
|---|---|---|
| [Publicar web](../.github/workflows/publicar.yml) | Cuando cambia `site/` en `main`, a mano o desde Actualizar datos | Compila con Node y Observable Framework. Prueba los filtros con Chrome y publica `site/dist` en GitHub Pages |
| [Actualizar datos](../.github/workflows/actualizar.yml) | Lunes y jueves a las 03:17 UTC o a mano | Recupera el histórico, descarga las novedades, reconstruye el almacén, contrasta y valida las salidas. En `main` conserva la copia cifrada y publica si hay cambios |
| [Carga inicial de datos](../.github/workflows/carga_inicial.yml) | A mano en `main`, para arrancar o recuperar el histórico | Descarga en paralelo lotes anuales de PLACSP y las fuentes de base, combina los resultados cifrados y llama a Actualizar datos |
| [CI](../.github/workflows/ci.yml) | Al enviar a `main` o abrir una propuesta de cambios | Ruff, pruebas de Python y pruebas de JavaScript |

## Puesta en marcha

1. Elegir **GitHub Actions** como origen en *Settings → Pages*. Para servir la copia del repositorio basta con ejecutar **Publicar web**. No requiere acceso al histórico.
2. Para actualizar, permitir a `GITHUB_TOKEN` escribir en la rama de datos y publicar en Pages. El flujo declara los permisos necesarios. Revisar las protecciones de la rama y del entorno `github-pages`.
3. En una instalación nueva, generar una clave aleatoria de uso exclusivo para este archivo y guardarla como secreto de Actions `OGV_CACHE_KEY`. La clave no debe escribirse en el terminal, el historial ni el repositorio. El siguiente comando sirve para una instalación **sin clave previa**. Si se cambia, las copias anteriores requerirán la clave anterior.

   ```sh
   openssl rand -base64 48 | gh secret set OGV_CACHE_KEY --app actions
   ```
4. Ejecutar **Carga inicial de datos**. Para una instalación con histórico válido se usa **Actualizar datos**. `completo` repasa el histórico de las fuentes principales. Se mantienen los plazos de reutilización de cada fichero auxiliar y los periodos cerrados. No implica volver a solicitar cada URL.

## Tratamiento del histórico

La [caché de Actions](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching) puede estar al alcance de ejecuciones de otras ramas, incluidas propuestas de cambios. Las fuentes en bruto contienen información personal. El límite de acceso de la caché no sirve como medida de confidencialidad.

- Cada ejecutor procesa `data/raw` en su disco efímero. [archivo.sh](../pipeline/archivo.sh) excluye los ZIP de PLACSP, empaqueta con tar y Zstandard y cifra con GnuPG antes de guardar. La comprobación de GnuPG debe completarse antes de extraer el contenido.
- La clave de caché `cifrada-v1-…` identifica una copia, **no es la contraseña**. El secreto se pasa únicamente a los pasos que necesitan abrir o guardar el archivo. Los lotes de arranque se transfieren cifrados y se solicita un día de retención. El almacén DuckDB se reconstruye en cada ejecución.
- La actualización filtra el registro público y solo envía al repositorio las salidas de `site/src/data` y las tablas de referencia revisadas. No se deben adjuntar datos en bruto, registros de depuración ni la base de datos a una incidencia.
- Si la caché caduca o desaparece, la web sigue disponible. El proceso de actualización se detiene y se recupera mediante **Carga inicial de datos**. Una fuente con ventana móvil puede haber retirado ediciones antiguas. Hay que contrastar la cobertura antes de sustituir la publicación.

## Frecuencias

| Fuente | Periodo consultado |
|---|---|
| PLACSP, TED, concesiones y convocatorias BDNS | Mes actual y dos anteriores. BDNS completa también fichas de convocatorias |
| BORME | Fechas pendientes desde la última descarga, con repaso de huecos recientes |
| GVA Oberta | Meses recientes de subvenciones y revisiones detectadas. REGCON revisa el ejercicio en curso y también el anterior en enero y febrero |
| Ejecución NEFIS | Ejercicio en curso y anterior si falta diciembre. El almacén busca ejercicios ausentes desde el inicio de la serie |
| BOE, DOGV y decretos DANA | Revisión de documentos y versiones |
| Festivos, CONPREL, Sindicatura, registros, inventario BDGEL, [dotaciones a grupos](../ingest/dotaciones.py) | Durante los siete primeros días del mes y en las cargas completas |
| Elecciones y relación de municipios de la DANA | Cargas completas |
| [Series adicionales](../analysis/portal/catalogo.py) | En cada actualización ordinaria. Cada descarga tiene su propio plazo y un recibo con fecha, URL y huella cuando la fuente lo permite |

Ante un fallo temporal, el [lector de series adicionales](../ingest/publicos.py) separa los intentos y respeta el tiempo de espera que indique el organismo. Para los libros e índices de Hacienda admite hasta cinco peticiones de lectura. Si el servidor pide más de un minuto, se aplazan las consultas a ese dominio y se sigue con el resto de fuentes.

Una **selección parcial** admite tanto fuentes principales como series del [catálogo](../analysis/portal/catalogo.py). Por ejemplo, `uv run python -m pipeline.actualizar --fuentes movimientos presidencia fisabio` vuelve a procesar esas tres series con el directorio del almacén. Admite la misma lista separada por espacios en el campo `fuentes` de **Actualizar datos**. Siguen vigentes los plazos de reutilización de las descargas.

El resto de series se reutiliza si tienen los ficheros y columnas necesarios. Si falta una de esas tablas o la última copia tiene un esquema incompatible, se vuelve a solicitar antes de recalcular los cruces. `--sin-construir` sirve para preparar la entrada de las fuentes principales. Las series del portal requieren la fase de construcción.

## Qué se valida antes de publicar

1. [La carga](../pipeline/actualizar.py) conserva los errores por fuente y sigue con las demás. Reconstruye DuckDB, los indicadores y los estudios.
2. [Los controles](../analysis/portal/control.py) revisan cobertura por año, series y entidades, coherencia entre totales y fichas, las filas anunciadas por cada fuente, las partes del buscador, la cobertura de portada y mapa, correspondencia entre expedientes y alertas, tamaño de las muestras y posibles identificadores personales. Son controles preventivos que complementan la selección de campos.
3. Una serie adicional se sustituye como grupo. Si falla, se utiliza la copia pública anterior con su fecha, su aviso y sus documentos. Si falta una copia válida, si se rompe un control de publicación o si no se completa la exportación, se bloquea la entrega.
4. Solo se puede enviar una actualización con `data/logs/portal.validado` generado en esa ejecución. Un resultado parcial válido se publica con aviso y detalle en **Estado**. El código de salida local es 1 cuando se ha conservado una fuente por un fallo. Conviene distinguir este caso de la ausencia de la marca.
5. Antes de enviar el directorio a GitHub Pages se [verifican los datos compilados](../pipeline/verificar_publicacion.py) contra la exportación del mismo commit. Se comprueba cada huella SHA-256 completa y se rechazan ficheros ausentes, cambiados o sobrantes. El control de publicación busca de nuevo posibles identificadores personales. Después se abre la compilación en Chrome y se simula un cambio de ejercicio en móvil y escritorio. Si falla la prueba, la web anterior sigue en línea. El control también se aplica a las actualizaciones programadas.
6. Para comprobar un cambio de ingestión antes de publicarlo se puede lanzar **Actualizar datos** en una rama de trabajo del propio repositorio. Hace un commit de los datos válidos en esa rama. La publicación y el guardado del siguiente histórico están limitados a `main`.

## Reproducción local

Se necesitan `uv`, Node 24, `mdbtools` para Access y Poppler para los informes de la Sindicatura. Los comandos de actualización requieren el histórico. Una instalación solo con el repositorio permite probar la web y ejecutar las pruebas sin descargar ese histórico.

```sh
uv sync --locked
uv run ruff check .
uv run pytest -q
node --test site/test/*.test.js
(cd site && npm ci && npm run build)
uv run --locked python -m pipeline.verificar_publicacion
```

```sh
uv run python -m pipeline.actualizar
uv run python -m pipeline.actualizar --fuentes bdns ted
uv run python -m pipeline.actualizar --completo
```

Para trabajar sin red en las series adicionales se necesita el almacén completo y una copia de las descargas previas. Usar un directorio de pruebas separado evita mezclar una muestra de desarrollo con los datos del portal.

```sh
salida=$(mktemp -d)
cp -R site/src/data/. "$salida"
uv run python -m analysis.portal.publicar --local --salida "$salida"
```

### Verificación desde otra conexión

Si el ejecutor de GitHub no llega a Hacienda, a la Sindicatura, a Fisabio, al Ayuntamiento de València o a la Diputación de Alicante, el portal conserva las series y el aviso. La siguiente prueba no requiere el almacén, no sustituye datos y guarda los originales en un directorio temporal que se elimina al terminar. En Fisabio solo se vuelven a consultar los índices de convenios y los libros anuales.

```sh
uv run python -m pipeline.verificar_series
uv run python -m pipeline.verificar_series --fuentes planifica campanas ligate encargos_alicante caja_dip dotaciones_DIP03
uv run python -m pipeline.verificar_series --fuentes saldo deuda deuda_provincial compensaciones
uv run python -m pipeline.verificar_series --fuentes vlc_ejecucion_gastos vlc_ejecucion_ingresos vlc_caja_fija vlc_nominativas vlc_pmp
uv run python -m pipeline.verificar_series --fuentes invens invente cuentas_locales impulsa --registrar
uv run python -m pipeline.verificar_series --fuentes fisabio --registrar
uv run python -m pipeline.verificar_series --registrar
```

La opción `--registrar` guarda una comprobación en [verificacion_fuentes.json](../data/semillas/verificacion_fuentes.json) únicamente si coinciden todas las URL y huellas con lo publicado. Cambiar una sola fuente invalida su fecha de comprobación en la próxima exportación. Si hay altas o cambios hay que renovar la fuente con el procedimiento normal para disponer de los nuevos datos, incluidos los cruces que dependen del histórico.

Para volver a contrastar los capítulos de gasto municipal de CONPREL se puede ejecutar `uv run python -m pipeline.verificar_conprel --registrar`. Es una verificación independiente y opcional. Descarga los ZIP nacionales de presupuestos y liquidaciones de todos los ejercicios que cubre el portal. Lee el inventario y los capítulos consolidados del Access de cada edición en un directorio temporal. Para la serie de 2019 a 2026 la transferencia es de unos 618 MB. Se recomienda tener instalado `mdbtools`.

El registro se guarda solo si el selector de ediciones, los municipios y las cifras coinciden. Al publicar se comprueba cada fase y ejercicio por separado. Una edición nueva o modificada pierde su cotejo anterior, sin afectar a las demás. La renovación normal de los presupuestos sigue siendo automática.

El libro de cuentas municipales de Tableau se vuelve a empaquetar en cada descarga. Se conserva el SHA-256 del ZIP original. Para verificar su contenido se ordenan los nombres de los ficheros internos con la huella de cada uno y se calcula una segunda huella sobre esa lista. Cualquier cambio de nombre o de bytes, una entrada repetida o una variación del directorio DIR3 impide certificar la copia. La tabla de documentos ofrece ambas huellas en la descarga CSV.

Las [ediciones de GVA Oberta](descarga_manual_gvaoberta.md) se preparan en el navegador. El proceso de publicación puede reconstruir los cruces desde las tablas revisadas que están en el repositorio. En cada ficha se distingue la fecha de consulta original del día en que se ha reconstruido la web.

El comando `uv run python -m pipeline.verificar_indices --registrar` vuelve a consultar el BOE y el DOGV con una caché temporal vacía. Compara los artículos y fragmentos de texto que se sirven en el índice de normativa. También consulta el BORME desde el último sumario con actos inscritos en la Comunitat Valenciana hasta el último día completo. Este segundo control solo certifica el corte, sin repetir la lectura de las inscripciones. Ambos cotejos conservan el aviso del ejecutor. Al cambiar el contenido del índice o la fecha del último boletín se retira la comprobación correspondiente.

## Dependencias de la web

CI y Pages usan Node 24 y `npm ci`. El [manifiesto](../site/package.json) fija la versión de Observable Framework y sustituye las versiones de cuatro herramientas de compilación con avisos en la auditoría de npm. Las sustituciones están acotadas al árbol de Framework. Antes de retirarlas al actualizarlo, comprobar `npm audit`, `npm run build` y `npm run test:portal`. El lector de Parquet comparte un módulo WebAssembly con la misma versión de JavaScript y binario.

## Cambio de año

La matriz de PLACSP se calcula con `python3 -m pipeline.periodos`, hasta el mes actual incluido.
Los límites superiores de las series anuales dependen del reloj de la carga. Los selectores y
las etiquetas de la web salen de los ejercicios y meses de los ficheros exportados. Publicar
la web sin actualizar los datos conserva la cobertura de la última exportación.

En Contratos se recalcula la clasificación de los 300 primeros adjudicatarios por fuente, ejercicio y ámbito. También se calcula para la serie completa y para cada combinación sin filtro de año o de ámbito. Los enlaces a las fichas de proveedor conservan los filtros. Cada publicación rehace esas clasificaciones desde las operaciones de las fichas, usando el ámbito que figura en la contratación. La ausencia de código municipal por sí sola no determina el ámbito. Se comprueban los expedientes, las operaciones sin importe y la suma atribuible, respetando los empates al céntimo en el último puesto.

En REGCON se validan también las [inscripciones con varias filas](fuentes/gva_oberta.md#contratos-lotes-y-adjudicatarios). Una diferencia de un céntimo basta para dejar sin distribuir una adjudicación a varias empresas. El control de publicación coteja fechas, importes, número de filas y criterio con las fichas de proveedor, incluidas las participaciones sin cuantía. La prueba de navegación simula otro ejercicio con un desglose exacto y otro incompleto. Comprueba los enlaces, la visibilidad del título y el cambio a PLACSP.

Al empezar el año pueden faltar catálogos y cierres. REGCON admite que aún no exista el
catálogo del año corriente si hay histórico y no se había descargado ese ejercicio. La
Cuenta General tiene prioridad para cada ejercicio cerrado. En su ausencia se muestra el
último acumulado NEFIS, con su mes, sin sumar las dos fuentes. Se reintentan los ejercicios
sin semilla.

CONPREL anuncia por separado las ediciones provisionales y definitivas. Se sigue la fecha del avance y se reemplaza el ejercicio entero al aparecer la versión definitiva. Un avance posterior nunca debe desplazar un definitivo. El presupuesto inicial, la liquidación y la población de referencia se comparan por año. La falta de liquidación deja la ejecución en blanco.

La carga mensual de `festivos` consulta el [índice de calendarios laborales](https://administracion.gob.es/informacion/calendarios/laborales)
en la franja de visita del portal (01:00–06:45 UTC). Incorpora las resoluciones nuevas
del BOE a [la tabla versionada](../config/festivos_cv.yaml) y conserva la copia anterior
si falla la validación. La serie de 2018, anterior al índice, procede de
[BOE-A-2017-11639](https://www.boe.es/diario_boe/txt.php?id=BOE-A-2017-11639).
El análisis funciona sin red. Estima los festivos de ejercicios sin tabla hasta el año
siguiente y excluye las fiestas locales del cálculo.

Las dotaciones a grupos se comprueban en el [índice de Les Corts](https://www.cortsvalencianes.es/es/parlament-obert/transparencia/economica/presupuesto/subvenciones) y en los portales municipales y provinciales identificados en el [catálogo](fuentes/series_portal.md#dotaciones-a-grupos-políticos). En la carga normal no hay que añadir números al inventario histórico del BOCV ni introducir la URL de cada nuevo certificado de reparto. Para adelantar solo estas consultas se puede usar `uv run python -m pipeline.actualizar --fuentes dotaciones` con el histórico disponible. La lectura no adelanta el ejercicio antes de que se publique el documento.

El [lector de retribuciones](fuentes/altos_cargos.md#retribuciones-ley-de-presupuestos) obtiene las leyes del DOGV desde el ejercicio de inicio. Comprueba el artículo por su rúbrica, las categorías y el régimen de pagas. El periodo contable se toma del título de la ley. El [índice de perceptores del MRR](fuentes/perceptores_mrr.md) se consulta por la fecha declarada de cada lista. Ambos controles se ejecutan sin añadir un año al código.

Se conservan los cortes que definen un estudio (elecciones de 2023, ventanas simétricas,
entrenamiento de modelos), las fechas de hechos como la DANA y los documentos concretos
de leyes, informes y revisiones manuales. Una nueva ley o elección requiere comprobar
su contenido antes de atribuir importes o gobiernos. Los cambios de ejercicio por sí solos
no requieren editar estos cortes. Las pruebas de regresión cubren la
[carga y exportación](../tests/test_cambio_anio.py), los [calendarios](../tests/test_festivos.py)
y las [etiquetas y listas de ejercicios](../site/test/periodos.test.js).

La [prueba de navegación](../site/test/navegacion.js) de CI abre el portal en Chrome a 390 y 1.430 píxeles. Simula enero de un [ejercicio dos años posterior al último disponible](../site/test/ejercicios.py) y deja el intermedio sin registros. Comprueba los filtros de Presupuestos, Indicadores, Contratos, Subvenciones, Fondo provincial, Tesorería, Partidos, Fondos europeos, Ayudas estatales por la DANA, Mapa y Estado. Incluye dos revisiones de la misma fecha y distingue la fecha de la actualización del ejercicio de los datos. El control de Contratos compara también los adjudicatarios y las grandes operaciones al cambiar de fuente y administración. La prueba de Partidos cambia de registro y comprueba que la URL descarta el año del contrato si deja de existir, sin afectar a los ejercicios de las dotaciones. Usa archivos temporales y un origen de prueba sin conexiones externas. Se puede repetir desde `site` con `npm ci && npm run build && npm run test:portal` teniendo instalado Google Chrome, Node y uv.
