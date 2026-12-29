---
title: Estado y novedades
toc: false
---

<div class="antetitulo">Datos abiertos</div>

# Estado y novedades

El portal se actualiza los lunes y jueves. La fecha de ejecución indica cuándo se reconstruyó la web. Cada organismo publica sus datos con un calendario propio.

```js
import {leerParquet} from "./components/parquet.js";
import {resumenEstado, listado, documentos, derivados, ultimosCambios, calidad} from "./components/estado.js";
const estado = await FileAttachment("data/estado.json").json();
display(resumenEstado(estado));
```

## Qué ha cambiado

```js
display(ultimosCambios(estado));
```

## Cobertura por serie

El nombre lleva al análisis y el organismo enlaza con la fuente. En los grupos con varios documentos se indica la descarga más reciente.

La columna **Verificación adicional** muestra la fecha de una segunda comprobación. Su alcance depende de la serie.

- **Ficheros descargables.** Se vuelven a consultar los índices desde otra conexión y se comparan las direcciones y huellas SHA-256 de todos los documentos de la serie.
- **Hacienda local.** Se comparan los capítulos de gasto municipal consolidado con los archivos nacionales de CONPREL. Se verifican el presupuesto inicial, el crédito definitivo y las obligaciones reconocidas. Cuando falta la huella de la descarga inicial, se indica que el archivo se usó para el contraste. Puedes filtrar por CONPREL en [Documentos](#documentos).
- **Normativa.** Se reconstruye el índice de artículos y extractos del BOE y del DOGV y se compara con el publicado.
- **BORME.** Se comprueba hasta qué fecha hay sumarios con actos inscritos en Alicante, Castellón o Valencia. El cotejo cubre la fecha del último sumario, sin revisar cada asiento.
- **Les Corts.** Se contrastan las cuantías con las páginas del boletín que se indican en la [consulta de grupos parlamentarios](./partidos#grupos-parlamentarios-de-les-corts).

La fecha se retira si cambia la referencia comprobada. El aviso de la carga automática se mantiene visible.

```js
display(listado(estado));
```

Si falla un servidor, cambia el formato o se pierde cobertura, la serie puede mostrar la última copia válida. En una actualización parcial pueden convivir periodos nuevos y anteriores. Los grupos sin consulta conservan su fecha previa.

## Documentos

El [catálogo de series](https://github.com/bbotella/observatorio-gasto-valenciano/blob/main/docs/fuentes/series_portal.md) explica qué mide cada publicación y qué cruces admite. La [investigación de fuentes](https://github.com/bbotella/observatorio-gasto-valenciano/blob/main/docs/fuentes/ampliacion.md) recoge también las candidatas descartadas o pendientes y las razones.

En las series con documentos descargables se registra el enlace oficial y la huella SHA-256 del archivo leído. El CSV incluye la huella completa. Cuando la descarga necesita un formulario, se enlaza la página de consulta. Para el índice del DOGV busca «fondo de cooperación municipal» en el título. En el BOP de Valencia busca «Fons de Cooperació Municipal» en la sección Diputación.

```js
display(documentos(estado));
```

## Descargar las tablas del análisis

Estas tablas contienen los datos procesados de las series adicionales y los cruces. Para cada fichero Parquet puedes comprobar la cobertura y cuántas filas incluye. Los enlaces apuntan a la última versión de la rama principal. El [directorio completo](https://github.com/bbotella/observatorio-gasto-valenciano/tree/main/site/src/data) incluye también los resúmenes y los ficheros del buscador.

```js
display(derivados(estado));
```

## Calidad de la contratación

Estas comprobaciones señalan fechas, importes u otros campos de los anuncios que requieren revisión. Los recuentos se refieren a observaciones sobre los datos. Un expediente puede tener varias.

```js
import {filas} from "./components/fmt.js";
display(calidad(filas(await leerParquet(FileAttachment("data/calidad_datos.parquet")))));
```

[Metodología](./metodologia) · [Código y documentación](https://github.com/bbotella/observatorio-gasto-valenciano) · [Ejecuciones del proceso](https://github.com/bbotella/observatorio-gasto-valenciano/actions/workflows/actualizar.yml)
