# Observatorio del gasto público de la Comunitat Valenciana

[Abrir el observatorio](https://bbotella.github.io/observatorio-gasto-valenciano/) · [Mapa municipal](https://bbotella.github.io/observatorio-gasto-valenciano/mapa) · [Buscador](https://bbotella.github.io/observatorio-gasto-valenciano/explorar) · [Estado de las fuentes](https://bbotella.github.io/observatorio-gasto-valenciano/estado)

Recopila, normaliza y analiza los datos públicos de presupuestos, contratos y subvenciones de la
Generalitat Valenciana, las diputaciones de Alicante, Castellón y Valencia y los 542 ayuntamientos
de la Comunitat, junto con la legislación aplicable, para calcular **indicadores de riesgo** en el
gasto público y publicarlos en un portal estático. Las fichas municipales permiten comparar costes, deuda, pagos y ejecución. El buscador permite seguir expedientes, entidades jurídicas y órganos de contratación.

> Los indicadores señalan patrones que merecen revisión. Una alerta o una diferencia entre registros no acredita una irregularidad.

## Recorridos de ejemplo

- En [Cuentas municipales](https://bbotella.github.io/observatorio-gasto-valenciano/cuentas) puedes consultar el presupuesto publicado, la liquidación y la fecha de rendición, y contrastar los capítulos de gasto entre Hacienda y la Sindicatura.
- [Servicios sociales](https://bbotella.github.io/observatorio-gasto-valenciano/sociales) permite seguir las anualidades del contrato programa y comprobar cómo afecta una adenda a la financiación de cada entidad.
- En [Convenios y ayudas](https://bbotella.github.io/observatorio-gasto-valenciano/subvenciones#ayudas-convenios) puedes ir del acuerdo a la convocatoria, la concesión y los pagos que constan en GVA. La [guía de GVA Oberta](docs/fuentes/gvaoberta_manual.md) explica el alcance de cada búsqueda.
- En [Contratos con entidades financieras](https://bbotella.github.io/observatorio-gasto-valenciano/partidos#bancos) puedes comprobar qué parte de las adjudicaciones se puede asociar a un banco y abrir el registro oficial desde su NIF.
- El [contraste de Planifica](https://bbotella.github.io/observatorio-gasto-valenciano/inversiones?plan=planifica&vistaPlan=bdns) compara las asignaciones de la Diputación de Alicante y las concesiones de la BDNS. Las [resoluciones y el método](docs/fuentes/subvenciones.md#planifica-de-alicante-y-las-modificaciones-de-obra) permiten revisar los cambios de obra.
- Las [operaciones FEDER de reconstrucción](https://bbotella.github.io/observatorio-gasto-valenciano/europa?vista=feder&ambitoFeder=CV&ejeFeder=P2E) muestran qué proyectos integran la prioridad RESTORE y cómo se ha cotejado su coste con la Comisión Europea.
- El [reparto de un contrato en 21 lotes](https://bbotella.github.io/observatorio-gasto-valenciano/contratos?fuente=gva&anio=2025&registro=2025-19986#reparto-regcon) permite comprobar qué importe corresponde a cada empresa y consultar su actividad en el mismo ejercicio.
- [Paterna](https://bbotella.github.io/observatorio-gasto-valenciano/entidad?ine=46190) permite pasar de los indicadores municipales al presupuesto, las inversiones y los servicios.
- [Fondo de Cooperación](https://bbotella.github.io/observatorio-gasto-valenciano/fondos) muestra el anexo de asignación, las concesiones y los movimientos de tesorería compatibles.
- Las [ayudas estatales por la DANA](https://bbotella.github.io/observatorio-gasto-valenciano/inversiones?plan=dana&fase=actos) permiten comprobar cuánto se concedió, si hubo un recurso o una renuncia y qué importe figura en la [BDNS](docs/fuentes/dana_estado.md).
- La [consulta de FEDER y FSE+](https://bbotella.github.io/observatorio-gasto-valenciano/europa?vista=programas) separa la planificación de cada corte, el coste seleccionado y el gasto declarado, con [contraste territorial](docs/fuentes/programas_ue.md).
- La [Generalitat en el Plan de Recuperación](https://bbotella.github.io/observatorio-gasto-valenciano/europa?vista=mrr&corte=2026-12-23&nif=S4611001A) muestra la [posición nacional y el desglose por componente](docs/fuentes/perceptores_mrr.md) de cada edición en que aparece.
- Los [convenios de investigación sanitaria](https://bbotella.github.io/observatorio-gasto-valenciano/subvenciones#fisabio) permiten cotejar las obligaciones de Fisabio con el registro y con los CSV históricos. Se distingue la aportación de la fundación del total de cada acuerdo.
- Las [alcaldías por legislatura](https://bbotella.github.io/observatorio-gasto-valenciano/cargos#alcaldias) muestran qué partido gobernaba al constituirse el ayuntamiento. Puedes consultar la página del acta del BOE y contrastar la participación y los concejales electos.
- [Retribuciones de altos cargos](https://bbotella.github.io/observatorio-gasto-valenciano/cargos?ejercicioLey=2025#retribuciones) permite comparar las leyes de cada ejercicio con las tablas disponibles de GVA Oberta.
- [Un perfil de contratación](https://bbotella.github.io/observatorio-gasto-valenciano/explorar?perfil=30395610074801) distingue el órgano, su entidad y los expedientes vinculados por año.
- [Investigaciones](https://bbotella.github.io/observatorio-gasto-valenciano/investigaciones), [fondos europeos](https://bbotella.github.io/observatorio-gasto-valenciano/europa) y [contraste estadístico](https://bbotella.github.io/observatorio-gasto-valenciano/contraste) reúnen los análisis y sus límites.

## Periodos
- Línea base: 2019-01-01 → 2023-06-30
- Estudio: desde 2023-07-01 (`config/periodos.yaml`)

La carga incorpora los nuevos ejercicios automáticamente. Los selectores de la web reflejan
los datos publicados. Véanse las [reglas de cambio de año](docs/despliegue.md#cambio-de-año).

La [evaluación de fuentes adicionales](docs/fuentes/ampliacion.md) recoge las prioridades,
los cruces con los 542 ayuntamientos y las instrucciones para reproducirlos. El [catálogo de series del portal](docs/fuentes/series_portal.md) detalla las incorporaciones y cómo se actualizan.

## Estructura
| Carpeta | Contenido |
|---|---|
| `ingest/` | Descarga de cada fuente (PLACSP, Hacienda EELL, GVA, BDNS, BORME…) |
| `normalize/` | Esquemas comunes y resolución de entidades |
| `legal/` | Corpus legislativo (BOE/DOGV) troceado por artículos |
| `warehouse/` | Construcción del almacén DuckDB |
| `analysis/` | Indicadores de riesgo, puntuación, anomalías, redes |
| `pipeline/` | Actualización de extremo a extremo (la usa GitHub Actions) |
| `site/` | Portal (Observable Framework) |
| `docs/fuentes/` | Documentación de cada fuente: URLs, campos, licencia, limitaciones |
| `docs/analisis/` | Análisis: cruces entre fuentes, cambio de gobierno, ayudas DANA… |

## Uso

El repositorio incluye los datos públicos necesarios para ejecutar la web. Para la web basta con Node 24 y npm. También se admite Node 22 desde la versión 22.12, y las versiones posteriores a la 24.

```sh
cd site
npm ci
npm run dev
```

Para probar el código desde la raíz del proyecto se necesitan también uv, Poppler y mdbtools.

```sh
uv sync --locked
uv run ruff check .
uv run pytest -q
node --test site/test/*.test.js
```

Para comprobar en Google Chrome los filtros de un ejercicio futuro, desde `site` y con las dependencias instaladas, ejecutar `npm run build && npm run test:portal`. La prueba simula el cambio de año en móvil y escritorio sin modificar los datos publicados.

La reconstrucción completa necesita el histórico de las fuentes. La [guía de despliegue](docs/despliegue.md) describe la carga inicial, la actualización incremental, las comprobaciones y la publicación en GitHub Pages.
