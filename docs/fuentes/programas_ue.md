# Programas regionales europeos de 2021–2027

[Consultar el gasto declarado](https://bbotella.github.io/observatorio-gasto-valenciano/europa?vista=programas) · [Descarga](../../ingest/europa.py) · [Transformación](../../analysis/portal/programas.py) · [Pruebas](../../tests/test_programas.py)

Se incluyen los programas de la Comunitat Valenciana [FEDER 2021ES16RFPR012](https://www.fondoseuropeos.hacienda.gob.es/sitios/dgfc/es-ES/ipr/fcp2020/P2127/PF/Documents/Programa_C._Valenciana.pdf) y [FSE+ 2021ES05SFPR015](https://www.mites.gob.es/UAFSE/ficheros/FSE21_27/programas/regionales/cvalenciana/pro_valencia_2025.pdf). Los programas estatales y plurirregionales pueden financiar otras actuaciones en la Comunitat. El contraste con la Comisión se hace dentro de cada programa regional. En el listado de operaciones FEDER se pueden consultar también las actuaciones del programa plurirregional.

## Qué se puede comprobar

La [serie de ejecución de la Comisión Europea](https://cohesiondata.ec.europa.eu/d/3git-md5z) distingue el coste total previsto, la parte europea prevista, los costes subvencionables de las operaciones seleccionadas y el gasto declarado. Las dos últimas magnitudes corresponden al coste total. La parte europea figura dentro del presupuesto previsto. Para identificar una transferencia efectiva hay que acudir a los justificantes y movimientos de tesorería.

El primer contraste del 27 de diciembre de 2026 incluye ocho comunicaciones por programa desde junio de 2023. **Cada corte es acumulado** y puede revisarse a la baja. Sumar comunicaciones, prioridades de categorías alternativas o las mismas operaciones publicadas por otro organismo duplicaría el gasto.

| Programa en octubre de 2026 | Versión | Presupuesto total | Parte UE prevista | Seleccionado | Declarado |
|---|---|---:|---:|---:|---:|
| [FEDER](https://bbotella.github.io/observatorio-gasto-valenciano/europa?vista=programas&programa=FEDER&corte=2026-10) | 3.2 | 919.506.005,98 € | 738.822.116,00 € | 631.381.794,21 € | 156.254.944,24 € |
| [FSE+](https://bbotella.github.io/observatorio-gasto-valenciano/europa?vista=programas&programa=FSE%2B&corte=2026-10) | 3 | 456.799.443,97 € | 343.203.636,00 € | 360.817.753,78 € | 138.994.718,79 € |

La [planificación aprobada](https://cohesiondata.ec.europa.eu/d/hgyj-gyin) ya recoge la versión 4 del FEDER, de 10 de diciembre de 2026. La prioridad de transición verde P2A pasa de 6.727.500 € en el presupuesto de la comunicación de octubre a 90.474.621 € en la versión 4. El portal conserva el plan de cada corte y presenta por separado el último publicado. En un cambio de prioridades, los costes de operaciones seleccionadas con anterioridad pueden superar la planificación de una línea. Ese contraste requiere examinar la reprogramación.

Dos consultas permiten ver la respuesta a catástrofes sin atribuirles automáticamente una obra, una emergencia o un municipio. En el [FEDER, prioridad RESTORE P2E](https://bbotella.github.io/observatorio-gasto-valenciano/europa?vista=programas&programa=FEDER&corte=2026-10&prioridad=P2E) constan 91.078.268,45 € seleccionados y 22.987.921,78 € declarados. En el [FSE+, prioridad R](https://bbotella.github.io/observatorio-gasto-valenciano/europa?vista=programas&programa=FSE%2B&corte=2026-10&prioridad=R) constan 4.387.320 € y 0 €, respectivamente.

## Comprobación por territorio

La [tabla 2 de las comunicaciones originales](https://cohesiondata.ec.europa.eu/d/7twf-r3rc) incluye la localización. Hay cinco comunicaciones anuales comparables. Los 66 cruces con importe, identificados por programa, corte, revisión, prioridad, objetivo e intervención, reproducen al céntimo tanto el gasto declarado como el coste seleccionado. Si cambian las revisiones se suspende el cruce del periodo afectado. Una divergencia entre importes de la misma versión impide sustituir la última serie válida.

| FEDER en diciembre de 2025 | Coste seleccionado | Gasto declarado |
|---|---:|---:|
| ES521 · Alicante | 128.182.457,97 € | 21.892.729,32 € |
| ES522 · Castellón | 24.698.787,16 € | 7.540.231,70 € |
| ES523 · Valencia | 289.997.710,80 € | 41.289.211,41 € |
| ES52 · Sin reparto provincial | 12.053.208,12 € | 1.617.766,36 € |
| **Total** | **454.932.164,05 €** | **72.339.938,79 €** |

La ubicación corresponde a la clasificación del programa. Los importes con código ES52 se conservan a escala autonómica. La [lista de operaciones FSE+ del Ministerio de Trabajo](https://www.mites.gob.es/UAFSE/es/FSE21_27/listado_operaciones/index.htm) tiene su propia fecha y nivel de detalle.

## Qué operaciones componen la cifra de FEDER

El [portal de programas de Hacienda](https://fondoseuropeos.gob.es/es-es/fondosprogramas/feder/progfeder/Paginas/programasfeder.aspx) ofrece la lista de operaciones seleccionadas en su visor, en la sección del artículo 49. El [libro de datos](https://www.oficinavirtual.pap.hacienda.gob.es/sitios/oficinavirtual/es-ES/CatalogoSistemasInformacion/CoFFEE/ANALITGICA/Datos%20Art%2049.xlsx) descargado el 29 de diciembre de 2026 contiene 78.318 filas de España. Indica como límite la firma del documento que establece las condiciones de la ayuda antes del 1 de noviembre de 2026. El corte comparable es por tanto el 31 de octubre.

| Ámbito de la lista | Operaciones | Filas de origen | Coste seleccionado |
|---|---:|---:|---:|
| [Programa de la Comunitat Valenciana](https://bbotella.github.io/observatorio-gasto-valenciano/europa?vista=feder&ambitoFeder=CV) | 1.512 | 4.769 | 631.381.794,21 € |
| [Programa plurirregional, solo ES52](https://bbotella.github.io/observatorio-gasto-valenciano/europa?vista=feder&ambitoFeder=PE) | 2.157 | 4.753 | 539.243.998,43 € |
| [Programa plurirregional, ES52 con otras regiones](https://bbotella.github.io/observatorio-gasto-valenciano/europa?vista=feder&ambitoFeder=Compartido) | 127 | 859 | 34.780.772,82 € en toda la operación |

El primer ámbito permite conciliar las cuatro prioridades del programa valenciano con el envío de octubre a la Comisión Europea. Al descender a los diez objetivos activos, RSO2.1 tiene un céntimo más en Hacienda y RSO2.5 uno menos. Se conservan las cifras publicadas por cada organismo. El importe seleccionado incluye el coste total subvencionable. Las tasas pueden ser distintas entre filas de una misma operación y el libro contiene tasas fuera del rango entre 0 y 100 %. Por eso el portal no calcula una aportación europea a partir de la tasa.

| Prioridad del programa CV | Operaciones | Coste en ambas fuentes |
|---|---:|---:|
| P1A | 1.494 | 295.058.180,68 € |
| P2A | 6 | 131.368.345,28 € |
| [P2E · RESTORE](https://bbotella.github.io/observatorio-gasto-valenciano/europa?vista=feder&ambitoFeder=CV&ejeFeder=P2E) | 7 | 91.078.268,45 € |
| P4A | 5 | 113.876.999,80 € |

El [lector de operaciones](../../analysis/portal/feder.py) conserva el número de fila en el libro. Cada código puede tener varias entidades, indicadores y tramos. Para cada entidad se suman los tramos de un indicador en céntimos y se exige el mismo resultado con todos los demás indicadores. El coste de la entidad se cuenta una vez y el de cada operación incluye todas sus partes. Los [casos de prueba](../../tests/test_feder.py) cubren tanto la repetición de costes como la existencia de varios tramos de igual cuantía.

- [CV_OP001888](https://bbotella.github.io/observatorio-gasto-valenciano/europa?vista=feder&codigo=CV_OP001888) tiene cinco tramos por indicador por un total de 21.423.327,23 €.
- [PE_OP011410](https://bbotella.github.io/observatorio-gasto-valenciano/europa?vista=feder&codigo=PE_OP011410) reúne al Ayuntamiento de Castelló y a SEO/BirdLife. Se pueden consultar sus aportaciones al coste de 3.499.691,41 €.
- El directorio ofrece 3.781 participaciones de 1.334 personas jurídicas. En las 20 operaciones que incluyen personas físicas se omiten los identificadores y nombres personales, y también los títulos. El fichero de trabajo nacional queda fuera del repositorio. La fecha y la huella publicadas en [Estado](https://bbotella.github.io/observatorio-gasto-valenciano/estado) identifican la versión del Excel procesado.

## Reproducción del contraste europeo

Se consultan los dos códigos CCI, sin acotar el ejercicio de comunicación. Cada serie tiene una segunda consulta de control con el recuento y las sumas por corte o versión. Los [seis ficheros y sus huellas](https://bbotella.github.io/observatorio-gasto-valenciano/estado) permiten reproducir cada versión. Se comprueba el importe en céntimos antes de convertirlo a euros.

- `programas_ue` conserva 766 combinaciones de las 1.115 filas europeas de ejecución. La Comisión añade las fracciones de asistencia técnica a tanto alzado (código 999) al presupuesto, sin imputar sus valores calculados a la ejecución. Las fracciones iguales se conservan y suman solo para la misma prioridad y objetivo en el mismo envío.
- `programas_plan` recoge 106 entradas. Para el plan y la ejecución se elige únicamente la dimensión de intervención. El [sistema de categorías](https://cohesiondata.ec.europa.eu/stories/s/2021-2027-categorisation-information-system/hhu3-atyz) incluye otras perspectivas sobre el mismo coste.
- `programas_nuts` agrupa 104 filas en 94 desgloses por territorio. Los recuentos se refieren a esta primera verificación. El número de entradas en una tabla de categorías no representa un número de contratos ni de proyectos únicos.
