# Encargos a medios propios y encomiendas de gestión (GVA Oberta)

El portal mantiene separadas ambas figuras. Los [encargos a medios propios](https://gvaoberta.gva.es/es/encarrecs-a-mitjans-propis) se consultan en PLACSP y las [encomiendas de gestión](https://gvaoberta.gva.es/es/comandes-de-gestio) se identifican en el Registro de Convenios. Cada fuente tiene su propio periodo de cobertura.

## Comprobación del 29 de diciembre de 2026

- El enlace de GVA a la plataforma estatal permite consultar encargos recientes. La tabla `emp` reúne 1.426 registros de 2021 a 2026. La Generalitat conserva documentos anteriores a abril de 2022.
- Para las [encomiendas del registro](https://bbotella.github.io/observatorio-gasto-valenciano/contratos#encomiendas), la consulta sin mínimo de importe encuentra 54 fichas entre febrero de 2023 y julio de 2026. Sus importes nominales suman 28.329.921,58 €. Las 49 positivas ya constan en la tabla de convenios. Las cinco de importe cero se conservan en el buscador de encomiendas. Los títulos que solo mencionan una encomienda se pueden consultar aparte.
- El archivo histórico enlazado desde GVA cubre varios departamentos y contiene documentos previos a abril de 2023. El inventario de PDF que sigue corresponde a la muestra inicial. Sumarlo a los resultados actuales puede repetir acuerdos, prórrogas o modificaciones.

## Muestra histórica de PDF

- Código: `ingest/encargos.py` (`uv run python -m ingest.encargos`).
- Entrada: `data/raw/manual/gvaoberta/encargos/<año>/*.pdf`, descargados a mano (ver `gvaoberta_manual.md`).
- Salida: `data/raw/gvaoberta_proc/encargos.parquet`, una fila por encargo (23 filas de 26 PDF).

## Qué hay

26 PDF de 2019-2023, 23 documentos distintos (tres pares idénticos por SHA-256: el mismo convenio con la Guardia Civil en las carpetas 2020 y 2021, el acuerdo de carnés de 2020 y el de Innovación-Vivienda de 2023; se anotan en `duplicados`).

| Tipo de documento | Nº | Contenido |
|---|---|---|
| Resolución de aprobación de encargo a TRAGSA (`EXP.: EG18/xx`), con o sin pliego técnico | 12 | AVSRE (11) y Presidència (1) |
| Texto publicado en el DOGV | 9 | convenios y acuerdos de encomienda, prórroga, tarifas |
| Adenda (texto sin cabecera del DOGV) | 1 | modificación del convenio con la Guardia Civil |
| Resolución escaneada | 1 | ISTEC (Sanidad), 2021 |

Los nombres de fichero hablan de «encomienda» o «encargo» según el año; en las filas se distingue así:
`encargo` (medio propio personificado, art. 32 LCSP), `encomienda` (art. 11 Ley 40/2015, entre órganos y entidades públicas), `prorroga`, `modificacion` y `tarifas`.

## Cobertura: es una muestra, no el universo

- Solo hay **26 documentos de 2019-2023**. La sección de encargos de GVA Oberta de 2023 en adelante probablemente no se descargó completa (solo hay un acuerdo de marzo de 2023 y nada de 2024-2026), de modo que no hay que leer estos totales como el gasto anual en encargos.
- Los expedientes de TRAGSA están numerados `EG18/01` a `EG18/15` y solo hay 11 (faltan `04`, `09`, `12` y `14`) más `EG19/02`. PLACSP publica otro, `EG22-01`, que no está en los PDF: la numeración sugiere que hay más.
- Casi todos los encargos descargados son del segundo semestre de 2018 de la Agència Valenciana de Seguretat i Resposta a les Emergències (AVSRE): no hay ninguno de TRAGSA para otras consellerias salvo `EG19/02`.
- No consta el NIF de TRAGSA en los textos; solo el de ISTEC (`A40573396`).

## Campos

| Campo | Significado |
|---|---|
| `codigo` | expediente (`EG18_15`; en el PDF, `EG18/15`). Solo consta en las resoluciones de la AVSRE y Presidència, y `EXP 290/2021` en ISTEC |
| `anio` | año de la resolución o del acto; si no hay fecha, el del código (`EG18` -> 2018) |
| `fecha_resolucion`, `fecha_fuente` | fecha de la firma electrónica de la resolución o del convenio/acuerdo. Vacía en 10 filas (ver limitaciones) |
| `fecha_ultimo_tramite` | última fecha de los trámites citados (informe de la Advocacia, fiscalización de la Intervención): cota inferior de la fecha del encargo cuando falta la firma |
| `organo_encargante` | conselleria o entidad que encarga |
| `medio_propio` | entidad encargada: TRAGSA, EPSAR, ISTEC, IVACE, Pla Cabanyal-Canyamelar, Guardia Civil, Colegio de Registradores, o la conselleria que presta el servicio en una encomienda interna |
| `nif_medio_propio` | solo cuando consta (ISTEC) |
| `objeto` | objeto del encargo, en sentido de frase (los títulos de las resoluciones vienen en mayúsculas y se pasan a minúsculas restituyendo nombres propios; sigue en valenciano en las resoluciones de la AVSRE) |
| `importe` | importe principal; `importe_base` dice cuál: `sin_iva` (no sujeto a IVA, art. 7.8 Ley 37/1992: coincide con el total), `anualidad`, `no_consta` o `sin_importe` |
| `importe_sin_iva`, `importe_total` | desglose cuando se conoce (en el convenio del Registro de Cooperativas, 954.000 sin IVA y 1.154.340 con IVA) |
| `importe_nota` | aclaraciones: anualidades, prórrogas, dietas |
| `plazo`, `vigencia` | plazo de ejecución del encargo y vigencia del convenio |
| `tipo` | `encargo`, `encomienda`, `prorroga`, `modificacion`, `tarifas` |
| `es_emergencia` | encargo para atender una emergencia o convalidado a posteriori (art. 120 LCSP) |
| `dogv_ref`, `dogv_fecha` | referencia y fecha de publicación en el DOGV, cuando hay |
| `fichero`, `carpeta_anio`, `pagina`, `duplicados` | origen: PDF, carpeta, página de la resolución (primera del documento en los DOGV) y copias idénticas |
| `metodo`, `fiabilidad`, `notas` | cómo se extrajo (`texto`, `curado_texto`, `curado_imagen`) y observaciones |

## Fiabilidad

- **Resoluciones de TRAGSA (12):** el código, el importe, el medio propio y el plazo se leen automáticamente del bloque `RESOLC` y se han contrastado a mano con el texto (los 12 importes coinciden con la resolución). Fiabilidad `alta`. Los PDF tienen una fuente que pierde letras (`fnalitza`, `iue` por «que»), lo que obliga a tolerarlas en las expresiones regulares, y las resoluciones de la AVSRE repiten el importe en los antecedentes y en la parte dispositiva, lo que sirve de comprobación.
- **Textos del DOGV (9) y adenda (1):** la referencia y la fecha de publicación se leen automáticamente, pero los textos son bilingües a dos columnas y los demás campos están **transcritos a mano** (`CURADOS` en el código). Fiabilidad `alta`; solo 2 de los 10 traen importe (Guardia Civil y Registradores).
- **ISTEC (escaneado):** transcrito leyendo la imagen; los 142.663 €/año, el total de tres años (427.989 €) y las dos tablas de anualidades suman lo mismo. Fiabilidad `alta`.
- La adenda de la Guardia Civil no tiene fecha legible; el año 2022 se infiere del Acuerdo del Consell de 15-7-2022 que la autoriza.

## Totales por medio propio y año

Importes en euros, sin IVA cuando aplica. Las filas sin importe son encomiendas internas, prórrogas y tarifas que no fijan cantidad.

| Medio propio | Año | Docs. | Importe |
|---|---|---|---|
| TRAGSA | 2018 | 11 | 17.584.289,64 |
| TRAGSA | 2019 | 1 | 127.138,15 |
| ISTEC | 2021 | 1 | 427.989,00 |
| Colegio de Registradores | 2021 | 1 | 954.000,00 (dos años; 1.154.340 con IVA) |
| Ministerio del Interior (Guardia Civil) | 2020 | 1 | 3.440.712,78 (solo la anualidad 2020 de un convenio de 4 años) |
| Ministerio del Interior (Guardia Civil) | 2022 | 1 | adenda, sin importe |
| Educación (carnés profesionales) | 2019 y 2020 | 2 | sin importe global (31,40 € por aspirante) |
| EPSAR | 2019 | 1 | sin importe |
| Pla Cabanyal-Canyamelar | 2020 | 1 | tarifas, sin importe |
| IVACE | 2022 | 1 | prórroga, sin importe |
| Vicepresidencia Segunda y Conselleria de Vivienda | 2022 y 2023 | 2 | sin contraprestación (dietas de 1.900 € y 965 €) |

Dentro de TRAGSA, 1,14 M€ (3 encargos) son de emergencia: `EG18_06` (300.000, actuaciones por catástrofes), `EG18_13` (427.482,34, operación Esperanza Mediterránea) y `EG18_15` (410.991,63, incendio de Llutxent). Los dos últimos son convalidaciones posteriores a la ejecución (los trabajos de `EG18_15` empezaron el 17-8-2018 y la convalidación es del 25-10-2018). Los mayores son el servicio de bomberos forestales de abril a junio de 2018 (`EG18_02`, 9,52 M€) y el apoyo logístico a las unidades de prevención de riesgos 2018-2019 (`EG18_08`, 5,46 M€).

## ¿Se publican los encargos como contratos?

Se buscaron en el almacén (`regcon`, 296.239 filas de 2019-2026, y `contratos` de PLACSP, 617.729) por importe exacto, código de expediente, adjudicatario (TRAGSA, ISTEC, EPSAR, IVACE, Registradores, Cabanyal, Guardia Civil) y objeto:

- **REGCON: no aparece ninguno.** Ninguno de los importes de los 23 documentos coincide con un contrato del registro; TRAGSA figura como adjudicataria en 12 contratos pequeños o de emergencia sanitaria que no corresponden a estos encargos. El REGCON además empieza en 2019, así que los 11 encargos de 2018 quedan fuera por fecha. En el REGCON, las encomiendas internas y los convenios tampoco entran.
- **PLACSP: uno de fuera de la muestra.** `EG22-01` (AVSRE, 919.261,17 €, «Encargo a TRAGSA para la puesta en marcha del teléfono de atención ... crisis humanitaria», procedimiento «negociado sin publicidad», adjudicado 11-3-2022) se publicó, pero no está en los PDF. No hay otros encargos de la Generalitat a medios propios (los demás «encargo» de PLACSP son encargos de obras artísticas del IVC o de ayuntamientos).
- **Caso con licitación previa:** el encargo `EG19_02` (127.138,15 €, iluminación de la Sala Nova del Palau) se hizo tras quedar desierta la licitación `CNMY19/SDGOC/05` (Presidencia, 106.475,89 € sin IVA, publicada 10-12-2018) y sale un 19 % más caro que el presupuesto desierto (la resolución habla de 128.835,83 € con IVA). La licitación está en PLACSP y en REGCON; el encargo no.

Conclusión: los encargos y encomiendas **no se publican de forma sistemática como contratos**. Solo se ve uno de manera excepcional y la fuente para estudiarlos es GVA Oberta (resoluciones) y el DOGV. Por eso el parquet es el único sitio donde el gasto en encargos puede cruzarse con proveedores y consellerias.

## Limitaciones

- Muestra pequeña y desigual (ver cobertura): no sirve para totales anuales ni comparar años.
- 10 de las 23 filas no tienen fecha de firma (las resoluciones de la AVSRE de 2018 salvo tres y la de Presidencia vienen sin la fecha en el texto extraíble); se da `fecha_ultimo_tramite` y el año se toma del código.
- Los importes de las encomiendas del DOGV no son comparables con los de los encargos: son anualidades, valores para dos años o ninguno. Mirar `importe_base` y `importe_nota`.
- El pliego técnico incluido en varios PDF no se explota: solo se lee la resolución. `EG19_02` y `EG18_06` traen proyectos de hasta 80 páginas con precios y partidas.
- `objeto` está en valenciano en las resoluciones de la AVSRE y en castellano en el resto.
- No se resuelve el NIF de los medios propios ni se normaliza el nombre de las consellerias a un código único.
