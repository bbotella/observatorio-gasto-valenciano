# Gasto municipal antes de las elecciones locales de 2023

- **Código:** `analysis/ciclo_electoral.py`.
- **Tablas:** `ciclo_electoral_resumen`, `ciclo_electoral_municipios`, `ciclo_electoral_margen`.
- **Fecha:** diciembre de 2026.

## Pregunta
¿Concentran los ayuntamientos antes de las elecciones los contratos que dan visibilidad al gobierno municipal: publicidad institucional, fiestas y eventos, asfaltado y pequeñas obras? Es una de las vías de «campaña pagada con dinero público» de `docs/fuentes/financiacion_partidos.md`. Además, la LOREG (art. 50) prohíbe las campañas institucionales desde la convocatoria.

## Método
La publicación de los menores en PLACSP creció mucho entre 2019 y 2022. Por eso no se comparan importes entre años, sino la **cuota** del gasto anual de cada categoría que cae en una ventana. Las cuotas se calculan por ayuntamiento y «año electoral» (de junio a mayo):
- **ventana previa:** del 1 de diciembre al 27 de mayo;
- **ventana de campaña:** del 4 de abril (convocatoria) al 27 de mayo.

La cuota de 2023 se compara con la media de los mismos meses en 2022, 2024, 2025 y 2026, años sin elecciones locales. Se usan los ayuntamientos con al menos 20.000 € anuales en la categoría y al menos dos años de referencia, con una prueba de Wilcoxon emparejada.

Las categorías se asignan por CPV y por el texto del objeto:
- publicidad y comunicación;
- eventos y fiestas;
- obras visibles: asfaltado, aceras, alumbrado, parques y plazas;
- resto.

El ciclo de 2019 no se puede estudiar porque PLACSP apenas cubre la segunda mitad de 2018.

## Resultados

| Categoría | Ayuntamientos | Cuota dic.-may. en 2023 | Media de referencia | Mediana de la diferencia | Suben | p |
|---|---:|---:|---:|---:|---:|---:|
| **Obras visibles** | 330 | **53 %** | 43 % | **+13 pp** | 60 % | < 0,001 |
| Publicidad y comunicación | 87 | 60 % | 52 % | −3 pp | 46 % | 0,55 |
| Eventos y fiestas | 178 | 42 % | 40 % | +1 pp | 52 % | 0,59 |
| Resto | 392 | 60 % | 45 % | +1 pp | 52 % | 0,20 |
| Total | 428 | 59 % | 45 % | +5 pp | 55 % | < 0,001 |

- **Las obras visibles se adelantan a los meses previos a las elecciones.** La mediana de los ayuntamientos sube 13 puntos y el efecto se ve con cualquier margen de mayoría. Sobre la cuota habitual, son unos 46 M€ más en la ventana previa, aunque ese total lo dominan unos pocos contratos grandes: Cullera, Benidorm, València…
- **En la ventana de campaña la cuota baja** (−2 pp en obras, p = 0,004). Es coherente con que las obras se adjudiquen antes, para terminarlas o inaugurarlas a tiempo, y con la prohibición de campañas institucionales.
- **Publicidad y fiestas no cambian.** O no hay efecto, o pasa por otras vías que PLACSP no recoge: medios propios, subvenciones a comisiones de fiestas o gasto sin contrato.

## Cautelas
- Coinciden factores que no son electorales:
  - plazos de los fondos europeos (MRR) y de los planes provinciales de obras;
  - la ejecución del presupuesto de 2023 prorrogado o aprobado;
  - estacionalidad que no se repita igual cada año.
- Es un indicio **agregado**. Un ayuntamiento con exceso no indica irregularidad: puede haber concentrado obras programadas.
- Las obras se separan por financiación en la sección siguiente. Falta el cruce con los proveedores de campaña, que depende de la lista completa del art. 133 de la LOREG.

## ¿Lo explican los fondos europeos o los planes provinciales?

Cada obra visible se clasifica por su financiación (`ciclo_electoral_financiacion`):
- **fondos UE:** código `FundingProgramCode` de PLACSP (EU, PRTR, FEDER…; `ingest/placsp_financiacion.py`, informado sobre todo desde 2023) o mención en el objeto (PRTR, Next Generation, FEDER…);
- **planes y subvenciones:** mención de un plan provincial, Edificant, el fondo de cooperación, la Diputación, la Conselleria o «subvencionado» / «financiado»;
- **sin mención:** el resto.

| Financiación | Ayuntamientos | Cuota dic.-may. en 2023 | Referencia | Mediana de la diferencia | Suben | p |
|---|---:|---:|---:|---:|---:|---:|
| Fondos UE | 19 | 48 % | 43 % | +24 pp | 68 % | 0,09 |
| Planes y subvenciones | 21 | 34 % | 35 % | −6 pp | 33 % | 0,53 |
| **Sin mención de financiación externa** | 321 | **56 %** | 42 % | **+16 pp** | 62 % | < 0,001 |

**El adelanto no se explica por los fondos europeos ni por los planes provinciales.** Se mantiene, igual de fuerte, en las obras sin financiación externa conocida, que suman unos 33 M€ por encima de lo habitual. Los fondos UE pesan en la ventana previa de 2023 (18 %) lo mismo que en 2024 (19 %).

Matiz: la financiación externa que no aparece ni en el código ni en el objeto queda en «sin mención». La conclusión es que el adelanto no se limita a las obras con fondos de plazo fijo.

## Acuerdos contrarios a reparos en años electorales

`control_interno_eell` recoge, por ayuntamiento y ejercicio, si la Intervención comunicó a la Sindicatura acuerdos contrarios a reparos (ACO). Un ACO es un gasto que se aprueba aunque la Intervención lo haya objetado. Comparando cada ayuntamiento consigo mismo:

| Año electoral | Ayuntamientos | Con ACO ese año | Con ACO en los años contiguos (media) |
|---|---:|---:|---:|
| 2019 | 333 | 45,9 % | 43,5 % (2018 y 2020) |
| 2023 | 384 | 44,3 % | 44,4 % (2022 y 2024) |

**No hay más acuerdos contrarios a reparos en los años electorales.** La proporción crece con los años (37 % en 2017 y 46 % en 2024) por igual. El importe de los ACO solo se conoce para los 10 a 15 ayuntamientos de la muestra que la Sindicatura revisa a fondo cada año. Su pico de 2023 (57,5 M€) lo explica un solo ayuntamiento, Alboraia, con 33,9 M€. Esta incidencia mide sobre todo prácticas persistentes de cada ayuntamiento (`docs/analisis/validacion_sindicatura.md`), no el ciclo electoral.

## ¿Quién se lleva las obras adelantadas?

Para las obras visibles de la ventana previa (diciembre a mayo), en `ciclo_electoral_adjudicatarios`, un adjudicatario es «nuevo» si no tuvo ningún contrato con ese ayuntamiento en los 12 meses anteriores.

| Año electoral | Contratos | Importe | Ayuntamientos | Importe a adjudicatarios nuevos | Contratos con adjudicatarios nuevos |
|---|---:|---:|---:|---:|---:|
| **2023** | **1.048** | **179,7 M€** | 314 | **50 %** | 53 % |
| 2024 | 638 | 74,4 M€ | 262 | 59 % | 53 % |
| 2025 | 750 | 115,6 M€ | 283 | 64 % | 49 % |
| 2026 | 765 | 154,9 M€ | 264 | 63 % | 48 % |

**El adelanto no va a empresas nuevas.** En 2023 hubo entre un 37 % y un 64 % más de contratos de obra visible en la ventana previa, y el reparto entre adjudicatarios nuevos y habituales fue el de siempre:
- el importe que fue a adjudicatarios nuevos fue algo menor que en otros años;
- comparando cada ayuntamiento consigo mismo (284 ayuntamientos) no hay diferencia: mediana 0, Wilcoxon p = 0,16.

Es coherente con un **adelanto del calendario de obras** encargado a los proveedores habituales, más que con la entrada de empresas afines.

## ¿Tienen más alertas las obras adelantadas?

Para las obras visibles de la ventana previa (diciembre a mayo), en `analysis/revision_pesos/17_ciclo_electoral_alertas.py`, se compara 2023 con la media de 2024 a 2026:

| Alerta | 2023 (1.054 contratos) | 2024-2026 (2.180) | p (Fisher) |
|---|---:|---:|---:|
| Alguna alerta (puntuación > 0) | 30,1 % | 30,0 % | 0,97 |
| Puntuación ≥ 1 | 11,0 % | 9,5 % | 0,19 |
| Menor cerca del umbral | 9,0 % | 7,1 % | 0,07 |
| Fraccionamiento | 11,2 % | 13,1 % | — |
| Oferta única | 10,9 % | 9,0 % | — |

**Las obras adelantadas no son más arriesgadas que las de otros años.**
- La proporción con alertas es la misma.
- Solo hay una ligera subida, no significativa, de menores justo por debajo del umbral. Es coherente con adjudicar deprisa obras pequeñas antes de las elecciones.

Junto con los adjudicatarios, que son los habituales, el patrón es un **adelanto del calendario** y no una vía de contratación irregular. Que la obra pública se concentre antes de votar puede tener efecto electoral, pero no aparece como irregularidad en estos indicadores.
