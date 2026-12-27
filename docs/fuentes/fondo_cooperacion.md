# Fondo de Cooperación Municipal de la Comunitat Valenciana

[Reparto por entidad](https://bbotella.github.io/observatorio-gasto-valenciano/fondos?vista=historico) · [Contraste con concesiones y tesorería](https://bbotella.github.io/observatorio-gasto-valenciano/fondos) · [Extracción del DOGV](../../analysis/portal/resoluciones.py) · [Cruce por convocatoria](../../analysis/portal/fondos.py)

**Contraste a 27 de diciembre de 2026.** En las once convocatorias con anexo y datos de concesión se han comparado 3.896 asignaciones. Hay **62 diferencias individuales**. En 53 falta la fila en BDNS, en tres falta en ambos registros y en seis el importe publicado en ambos difiere del anexo. Las 201 asignaciones de la convocatoria complementaria todavía sin cobertura en el extracto de GVA se comparan solo con BDNS.

La resolución de asignación, las concesiones publicadas por GVA y las que devuelve BDNS se pueden conciliar por entidad. En la línea general de 2026 hay **53 ayuntamientos sin fila en la consulta de BDNS** y **dos con importes distintos a los del anexo**. Los 496 importes disponibles en BDNS coinciden con GVA.

El [CSV de las 55 diferencias](fondo_cooperacion_2026.csv) facilita la comprobación individual. Es un resultado de contraste de fuentes. No acredita que falte un pago, que se haya pagado dos veces o que una entidad haya incumplido una obligación. La propia BDNS advierte que sus datos pueden revisarse. No he encontrado una rectificación publicada que explique estos dos importes en la búsqueda por título, fecha, referencia y municipios. Queda por contrastar la causa con el órgano concedente.

En la línea de despoblamiento de 2025, el [anexo que sustituyó al original](#anexo-corregido-de-2025) presenta [cuatro diferencias](despoblamiento_2025.csv) frente a los registros de concesiones. Las [instrucciones de reproducción](#reproducción-del-contraste) permiten repetir ambos contrastes con ficheros locales.

## Línea general

La [convocatoria 904475](https://www.infosubvenciones.es/bdnstrans/api/convocatorias?vpd=GE&numConv=904475) remite a la [resolución de 29 de abril de 2026](https://dogv.gva.es/datos/2026/05/05/pdf/2026_12806_es.pdf), publicada en el DOGV 10355 de 5 de mayo, CVE `DOGV-C-2026-12806`. Se leyeron los PDF que acompañan a la ficha de BDNS en [castellano](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=1451291) y [valenciano](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=1451292). Las dos versiones contienen la misma secuencia de 549 importes. Se incluyen 542 municipios y siete entidades locales menores.

| Publicación | Entidades distintas | Total de la magnitud publicada |
|---|---:|---:|
| [Asignación, anexos I y II](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=1451291) | 549 | 45.000.000 € |
| [Importe de concesiones, CSV GVA de abril](https://dadesobertes.gva.es/dataset/438f50aa-fd4e-4a25-8ba5-0d406558f5b0/resource/61c219a7-74d0-4ee8-b6ba-e41ddb95b52e/download/ayudas-y-subvenciones-concedidas-por-la-generalitat-valenciana_202604-20260430.csv) | 549 | 44.534.864 € |
| [Importe de concesiones, consulta BDNS](https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?vpd=GE&numeroConvocatoria=904475&pageSize=600&page=0) y [exportación CSV](https://www.infosubvenciones.es/bdnstrans/api/concesiones/exportar?tipoDoc=csv&vpd=GE&page=0&pageSize=600&numeroConvocatoria=904475) | 496 | 39.767.849 € |

Son tres observaciones del **mismo fondo**. La resolución distingue asignación y abono en su apartado segundo. Los registros de concesiones y el campo `pagado` del extracto de abril no bastan para establecer el estado de tesorería al cierre del año.

### Dos diferencias de naturaleza distinta

1. **Cobertura.** En 494 entidades coinciden las tres cifras. Otras 53 coinciden entre DOGV y GVA y no aparecen en la consulta BDNS. Suman **4.767.015 €**. Hay 15 de Alicante (1.453.383 €), 11 de Castellón (1.236.861 €) y 27 de Valencia (2.076.771 €). Las siete entidades menores figuran en las tres fuentes.
2. **Cuantía.** En los dos casos restantes, GVA y BDNS coinciden entre sí. Frente a la asignación del anexo, la diferencia neta es de **−465.136 €**. Los importes se cotejaron visualmente en las páginas 14 y 17 y se repitieron las búsquedas individuales en BDNS.

| Municipio | INE | Anexo | GVA y BDNS | Registros menos anexo | Evidencia |
|---|---|---:|---:|---:|---|
| Alacant/Alicante | `03014` | 774.853 € | 301.400 € | −473.453 € | [Anexo II, p. 17](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=1451291) y [SB151586560](https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?vpd=GE&numeroConvocatoria=904475&pageSize=15&page=0&nifCif=P0301400H) |
| Sempere | `46226` | 10.627 € | 18.944 € | +8.317 € | [Anexo I, p. 14](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=1451291) y [SB151590229](https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?vpd=GE&numeroConvocatoria=904475&pageSize=15&page=0&nifCif=P4622800C) |

De las 53 ausencias, **50 son consecutivas** en el orden de los anexos, posiciones 133 a 182, desde Beniparrell hasta Castelló. Las otras tres son Ademuz, Benimeli y Castelló de la Plana. El patrón permite revisar primero las páginas 7 y 8 o la entrega correspondiente. Se desconoce la causa. Para Benimeli se repitió la [consulta con NIF y convocatoria](https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?vpd=GE&numeroConvocatoria=904475&pageSize=15&page=0&nifCif=P0304000C), con cero resultados. La [búsqueda por NIF y texto](https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?vpd=GE&page=0&pageSize=25&nifCif=P0304000C&descripcion=Fondo%20de%20Cooperaci%C3%B3n%20Municipal) sí devuelve otras líneas y ejercicios de la misma entidad.

En conjunto, 45.000.000 − 39.767.849 = 5.232.151 €, que se descomponen en 4.767.015 € por diferencia de cobertura y 465.136 € de diferencia neta de cuantía. No asignar el total a uno solo de los fenómenos.

## Línea general de 2024

La [resolución de 26 de junio](https://dogv.gva.es/es/resultat-dogv?signatura=2024/6265) asigna 44.906.965 € en dos tramos. El [PDF de la convocatoria](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=1093753) contiene 549 filas. Las [concesiones de BDNS](https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?vpd=GE&page=0&pageSize=600&numeroConvocatoria=771398) y el extracto autonómico contienen 547 filas y 44.624.018 €. Se volvieron a consultar los tres NIF por separado.

| Entidad y consulta BDNS | Página del anexo | Asignación | Concesión en los dos registros |
|---|---:|---:|---:|
| [El Campello](https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?vpd=GE&page=0&pageSize=50&nifCif=P0305000B&numeroConvocatoria=771398) | 7 | 258.350 € | Sin fila |
| [Chera](https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?vpd=GE&page=0&pageSize=50&nifCif=P4611000C&numeroConvocatoria=771398) | 7 | 21.565 € | Sin fila |
| [L’Énova](https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?vpd=GE&page=0&pageSize=50&nifCif=P4612100J&numeroConvocatoria=771398) | 8 | 29.384 € | 26.352 € |

El [CSV de diferencias de 2024](fondo_cooperacion_2024.csv) contiene los identificadores. De los 282.947 € de diferencia total, 279.915 € corresponden a ausencias y 3.032 € a la diferencia de cuantía en SB112063396.

## Controles de comparación

- **Misma línea en 2025.** Para la [convocatoria 855289](https://www.infosubvenciones.es/bdnstrans/api/convocatorias?vpd=GE&numConv=855289), los [anexos de 2025](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=1317668) y las [concesiones de BDNS](https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?vpd=GE&numeroConvocatoria=855289&pageSize=600&page=0) arrojan 549 entidades y 45.000.000 €. Los 549 importes coinciden individualmente tras aplicar el mismo procedimiento de enlace.
- **Despoblación de 2026.** La [resolución de 31 de julio](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=1516456) es una línea diferente, con 222 concesiones por 6.000.000 €. El [CSV de julio de GVA](https://dadesobertes.gva.es/dataset/438f50aa-fd4e-4a25-8ba5-0d406558f5b0/resource/74fa1587-83af-48f3-ab3d-1889d61783ee/download/ayudas-y-subvenciones-concedidas-por-la-generalitat-valenciana_202607-20260731.csv) y [BDNS 927429](https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?vpd=GE&numeroConvocatoria=927429&pageSize=300&page=0) coinciden en los 222 NIF e importes.
- **Asignación complementaria.** La [resolución de 23 de noviembre](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=1571220) trae el código INE en su anexo. Coinciden los 201 importes con [BDNS 947146](https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?vpd=GE&numeroConvocatoria=947146&pageSize=300&page=0), por 1.049.997 €. Los 201 municipios están entre los 222 anteriores. Esta aportación tiene su propio identificador. En la [extracción de noviembre de GVA](https://dadesobertes.gva.es/dataset/438f50aa-fd4e-4a25-8ba5-0d406558f5b0/resource/096309bf-90e8-41e9-aea3-396f4d616d6c/download/ayudas-y-subvenciones-concedidas-por-la-generalitat-valenciana_202611-20261130.csv) no se localizó esa referencia con el filtro aplicado. Las fechas de alta de BDNS son de diciembre, por lo que conviene volver a comprobarlo con entregas posteriores.

## Despoblamiento y entorno municipal

El Institut Cartogràfic Valencià publica dos capas distintas, [riesgo de despoblamiento](https://dadesobertes.gva.es/dataset/e7ce6c34-2782-4517-9233-0efc330d8e75) y [beneficiarios del fondo](https://dadesobertes.gva.es/dataset/7d022b6c-1bb3-4369-b80d-ba11dd7922ae). En la consulta del [catálogo WFS](https://terramapas.icv.gva.es/17_RiesgoDespoblamiento?service=WFS&version=2.0.0&request=GetCapabilities) figuraban los ejercicios de 2023 a 2025. Leer la lista de capas disponibles en cada actualización, con independencia del año de la consulta.

Los dos CSV de [riesgo](https://terramapas.icv.gva.es/17_RiesgoDespoblamiento?request=GetFeature&service=WFS&version=2.0.0&typename=Despoblamiento.2023%2CDespoblamiento.2024%2CDespoblamiento.2025&outputformat=csv) y [beneficiarios](https://terramapas.icv.gva.es/17_RiesgoDespoblamiento?request=GetFeature&service=WFS&version=2.0.0&typename=Beneficiarios.2023%2CBeneficiarios.2024%2CBeneficiarios.2025&outputformat=csv) contienen exactamente los 542 códigos municipales del portal, una fila por código. Se compararon las columnas anuales de indicadores `S` y `N` por `cod_ine_mun`. Los datos de BDNS se cruzaron por NIF mediante DIR3. Las columnas de la tabla son recuentos de municipios.

| Ejercicio | En riesgo | Beneficiarios ICV | En ambas capas | Solo en riesgo | Solo beneficiarios | Concesiones BDNS |
|---|---:|---:|---:|---:|---:|---:|
| 2023 | 172 | 172 | 172 | 0 | 0 | [172](https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?vpd=GE&page=0&pageSize=600&numeroConvocatoria=724345) |
| 2024 | 229 | 190 | 176 | 53 | 14 | [190](https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?vpd=GE&page=0&pageSize=600&numeroConvocatoria=798537) |
| 2025 | 220 | 188 | 188 | 32 | 0 | [187](https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?vpd=GE&page=0&pageSize=600&numeroConvocatoria=855090) |

En 2023 y 2024 las listas de beneficiarios del ICV y de la BDNS coinciden municipio a municipio. En 2024 los dos indicadores territoriales difieren en 67 municipios. Para comparar ayuntamientos por características demográficas, elegir la capa y el ejercicio correspondientes. Antes de interpretar la elegibilidad de un municipio hay que revisar las reglas y fechas de la convocatoria.

### Anexo corregido de 2025

La [convocatoria 855090](https://www.infosubvenciones.es/bdnstrans/api/convocatorias?vpd=GE&numConv=855090) incluye en un [mismo PDF](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=1317225) la resolución de agosto y la [corrección publicada el 4 de septiembre](https://dogv.gva.es/es/resultat-dogv?signatura=2025/38462). El segundo anexo sustituye al primero. Sus 188 municipios coinciden con la capa de beneficiarios y suman **5.216.813 €**.

El [CSV GVA de agosto](https://dadesobertes.gva.es/dataset/c2674e32-b2bd-425e-9d14-35a74723661d/resource/77c94e38-a042-460d-b012-828f2ec62562/download/ayudas-y-subvenciones-concedidas-por-la-generalitat-valenciana_202508-20250831.csv), la [consulta de BDNS](https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?vpd=GE&page=0&pageSize=600&numeroConvocatoria=855090) y la [exportación CSV de BDNS](https://www.infosubvenciones.es/bdnstrans/api/concesiones/exportar?tipoDoc=csv&vpd=GE&page=0&pageSize=600&numeroConvocatoria=855090) coinciden entre sí en 187 municipios e importes, por **5.184.984 €**. Frente al anexo corregido hay 184 coincidencias completas y [cuatro diferencias](despoblamiento_2025.csv). Se comprobaron visualmente las páginas del PDF conjunto.

| Municipio | Página del PDF | Asignación corregida | GVA y BDNS | Diferencia de cuantía |
|---|---:|---:|---:|---:|
| Alcublas | 10 | 32.906 € | 32.053 € | −853 € |
| El Castell de Guadalest | 11 | 24.857 € | Sin fila | — |
| Famorca | 11 | 16.538 € | 16.536 € | −2 € |
| Penàguila | 12 | 25.242 € | 19.125 € | −6.117 € |

Los 31.829 € de diferencia se explican por 24.857 € de cobertura y 6.972 € de cuantías. La [consulta individual por NIF y convocatoria](https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?vpd=GE&page=0&pageSize=10&numeroConvocatoria=855090&nifCif=P0307500I) tampoco devuelve filas para El Castell de Guadalest. La [búsqueda por NIF y descripción](https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?vpd=GE&page=0&pageSize=20&nifCif=P0307500I&descripcion=despoblamiento) sí encuentra al municipio en otros ejercicios. Queda por determinar la causa de estas diferencias. No se pueden inferir importes efectivamente cobrados.

## Municipios turísticos

La [resolución de 6 de octubre de 2026](https://dogv.gva.es/es/resultat-dogv?signatura=2026/34628), publicada el 6 de noviembre, identifica una tercera línea. El [texto del DOGV](https://dogv.gva.es/dogv-portal/disposicion/495955?lang=es_es) fija un máximo de **3.500.000 €** del presupuesto de Turisme Comunitat Valenciana, línea `T0085`, capítulo IV, subprograma 332. El [Ayuntamiento de Torrevieja](https://torrevieja.es/es/noticias/2026-11-13-ayuntamiento-torrevieja-recibira-16402338-euros-fondo-cooperacion-municipal) identifica una asignación de 164.023,38 €. Para conciliar el conjunto hace falta el anexo completo.

Las búsquedas de convocatorias por [municipios turísticos](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/busqueda?vpd=GE&page=0&pageSize=80&descripcion=municipios%20tur%C3%ADsticos) y [municipis turístics](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/busqueda?vpd=GE&page=0&pageSize=30&descripcion=municipis%20tur%C3%ADstics) no identificaron esa asignación. Tampoco se encontró la línea en las filas municipales de los extractos GVA de [octubre](https://dadesobertes.gva.es/dataset/438f50aa-fd4e-4a25-8ba5-0d406558f5b0/resource/6c566b8f-cac3-4459-9d79-50fb79ef8d27/download/ayudas-y-subvenciones-concedidas-por-la-generalitat-valenciana_202610-20261031.csv), [noviembre](https://dadesobertes.gva.es/dataset/438f50aa-fd4e-4a25-8ba5-0d406558f5b0/resource/096309bf-90e8-41e9-aea3-396f4d616d6c/download/ayudas-y-subvenciones-concedidas-por-la-generalitat-valenciana_202611-20261130.csv) y [diciembre](https://dadesobertes.gva.es/dataset/438f50aa-fd4e-4a25-8ba5-0d406558f5b0/resource/a41ab241-130e-4760-9204-e03ee5aacaa0/download/ayudas-y-subvenciones-concedidas-por-la-generalitat-valenciana_202612-20261231.csv) por código o descripción. El fichero de diciembre solo contenía seis filas en total. El perímetro de Turisme y el momento de publicación limitan esta prueba. Seguir esta transferencia por separado.

## Serie anterior y rectificaciones

La búsqueda por título en el DOGV devuelve 24 líneas anuales de asignación desde 2019 y dos correcciones. La [corrección turística de 2020](https://dogv.gva.es/es/resultat-dogv?signatura=2020/10070) y la de despoblamiento de 2025 sustituyen los anexos previos. Se contrasta el ordinal primero de la resolución y se separan los importes globales, los límites máximos y los desgloses por población.

El texto del DOGV contiene siete tablas con 2.388 filas. En [la línea general de 2022](https://dogv.gva.es/es/resultat-dogv?signatura=2022/2313), las 549 se han contrastado con el anexo de la BDNS por DIR3, NIF e importe, con coincidencia completa. La [resolución general de 2021](https://dogv.gva.es/es/resultat-dogv?signatura=2021/3107) se completa con el [anexo escaneado de la BDNS](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento=543036). En las páginas 5 a 18 dos lecturas de los 549 importes coincidieron y suman 40.000.000 €. Se verificaron las 542 localidades, las siete entidades menores y sus provincias contra DIR3 y las denominaciones de 2022. El proceso comprueba la huella del PDF antes de usar la [transcripción](../../data/semillas/fcm/554997.csv). La consulta de concesiones de 2021 no devolvió filas. Al estar fuera de la ventana habitual del registro, no se computan ausencias ni se presupone el pago.

Las ediciones del DOGV de [2021, págs. 3–8](https://dogv.gva.es/datos/2021/11/09/pdf/2021_11317.pdf#page=3), [2023, págs. 3–4](https://dogv.gva.es/datos/2023/05/26/pdf/2023_5774.pdf#page=3) y [2024, págs. 3–4](https://dogv.gva.es/datos/2024/09/20/pdf/2024_9486_es.pdf#page=3) permiten reconstruir 381 asignaciones turísticas. A partir de esas tablas se ha preparado una [serie en céntimos](../../data/semillas/fcm/turismo.csv) con código INE, signatura y número de página. Para cada edición se comprueban la versión del DOGV, los municipios, su provincia y la suma de las filas por provincia. Una corrección posterior invalida el uso del reparto anterior. La actualización no rastrea los PDF del DOGV.

| Ejercicio de turismo | Municipios | Suma de importes individuales | Diferencia con el total publicado |
|---|---:|---:|---:|
| 2021 | 252 | 6.000.000,00 € | 0,00 € |
| 2023 | 59 | 4.500.000,00 € | 0,00 € |
| 2024 | 70 | 4.000.000,11 € | +0,11 € |

En 2024, las sumas provinciales de las filas superan en tres, cinco y tres céntimos los subtotales publicados para Alicante, Castellón y Valencia respectivamente. La diferencia es compatible con redondeos. Se mantienen los importes individuales sin modificar.

Tras retirar el solapamiento de 2022 quedan **6.665 asignaciones** con 21 repartos distintos. En las líneas turísticas de 2022, 2025 y 2026 se conserva la dotación global con su resolución. No se asigna a un municipio sin haber extraído el anexo.

El reparto turístico corregido en 2020 suma 4.499.997 € para 252 filas, tres euros por debajo de la [dotación inicial](https://dogv.gva.es/es/resultat-dogv?signatura=2020/9918). Una fila de 9.047 € indica Alicante y Torrent. Se conserva en la suma y se excluye del enlace municipal por incompatibilidad de provincia. Esta diferencia de total queda fuera de las 62 diferencias individuales.

## Qué aporta la tesorería

La [tabla de seguimiento](https://bbotella.github.io/observatorio-gasto-valenciano/fondos?ine=46190&bdns=904475) enlaza el centro gestor, subprograma y subconcepto con la [ejecución presupuestaria](https://bbotella.github.io/observatorio-gasto-valenciano/tesoreria?vista=contraste&anio=2026&ente=G001&centro=G01050403&eco=46001). La partida incluye otras transferencias. El [fichero de movimientos](https://dadesobertes.gva.es/es/dataset/5d3f7d94-2d72-41f0-8410-7c84ddf3e4bc) carece de código de concesión. Se exige un nombre normalizado correspondiente a un único NIF de entidad, sin endoso. Se cotejan fecha, centro y cuantía con el anexo. El algoritmo y los controles de ambigüedad están en [transferencias.py](../../analysis/portal/transferencias.py).

- **Paterna.** Dos importes de 241.112 € y 241.111 € de 20 de agosto y 19 de noviembre suman los 482.223 € asignados en 2026. En Alicante, 387.427 € y 387.426 € de esas mismas fechas suman 774.853 €. En Sempere aparece un único apunte de 10.627 €. En estos últimos dos casos los movimientos son compatibles con el anexo y difieren de las cuantías de las concesiones publicadas.
- **Despoblamiento de 2025.** La cronología posterior contiene apuntes por 16.538 € para [Famorca](https://bbotella.github.io/observatorio-gasto-valenciano/fondos?ine=03068&bdns=855090) el 29 de enero de 2026 y por 32.906 €, 25.242 € y 24.857 € para Alcublas, Penàguila y El Castell de Guadalest el 12 de febrero. Coinciden con el anexo corregido. Son de otro ejercicio y quedan fuera del indicador de compatibilidad.

La coincidencia no identifica el expediente de pago. No implica que las ausencias en los registros de concesiones estén resueltas.

## Reproducción del contraste

El [comprobador de anexos](../../analysis/conciliacion_fondo.py) lee ficheros locales y requiere `pdftotext` de Poppler. Usa la página física del PDF conjunto, empezando en 1. Los siguientes comandos reproducen las dos comparaciones con los nombres del [inventario](muestras.json). La suma y el número de filas se toman del documento correspondiente para evitar aceptar una tabla incompleta.

```sh
D=/ruta/a/las/muestras
uv run python -m analysis.conciliacion_fondo --dir3 "$D/dir3-eell.xlsx" \
  --pdf "$D/fondo-general-2026-es.pdf" --primera-pagina 4 --filas 549 --total 45000000 \
  --bdns "$D/fondo-general-2026-bdns.json" --convocatoria 904475 \
  --gva "$D/gva-concesiones-202604.csv"
uv run python -m analysis.conciliacion_fondo --dir3 "$D/dir3-eell.xlsx" \
  --pdf "$D/despoblacion-2025-corregida.pdf" --primera-pagina 10 --filas 188 --total 5216813 \
  --bdns "$D/despoblacion-2025-bdns.json" --convocatoria 855090 \
  --gva "$D/gva-concesiones-202508.csv"
```

La salida estándar contiene solo diferencias. El programa comprueba que la muestra JSON incluya todas las filas en una sola página, que el CSV corresponda a la convocatoria y que no haya identificadores duplicados o ajenos al anexo. Está probado con estos dos diseños. Otras líneas pueden requerir varias mensualidades, admitir varias concesiones por NIF o cambiar la estructura del anexo.

Para comprobar las rectificaciones se consultó también el [buscador del DOGV](https://dogv.gva.es/) mediante [el lector del proyecto](../../legal/dogv.py). La búsqueda por título «Fondo de Cooperación Municipal» entre enero y el 27 de diciembre de 2026 devuelve cuatro resoluciones. En las correcciones desde el 5 de mayo tampoco se localizaron resultados por el nombre del fondo ni por las referencias `2026/12806` y `DOGV-C-2026-12806`. El mismo control en 2025 sí localiza la corrección del anexo de despoblamiento.

### Procedimiento de enlace

1. Partir del [índice de convocatorias por descripción](https://www.infosubvenciones.es/bdnstrans/api/convocatorias/busqueda?vpd=GE&page=0&pageSize=50&descripcion=Fondo%20de%20Cooperaci%C3%B3n%20Municipal). Separar línea general, despoblación y complementos. Tomar las publicaciones de la resolución vinculadas al detalle de cada convocatoria. Consultar el [inventario de muestras](muestras.json) para identificar las versiones analizadas.
2. Extraer las tablas con `pdftotext -layout`. Unir topónimos que ocupan dos líneas y reconocer separadamente las filas marcadas `(*)`. Leer euros con punto de millares y, en 2025, coma decimal. Comprobar el total de cada anexo. En 2026 el primero contiene 541 filas y suma 40.093.035 €, el segundo contiene ocho y suma 4.906.965 €.
3. Para los municipios, resolver nombre y provincia con [`claves_desde_nombres` y `mapear_ine`](../../ingest/sindicatura_control.py) a partir de [las entidades del portal](../../site/src/data/eell_entidades.parquet). Vincular el código INE de cinco dígitos con la unidad `L01` de [DIR3 local](https://administracionelectronica.gob.es/ctt/resources/Soluciones/238/Descargas/Listado%20Unidades%20EELL.xlsx?idIniciativa=238&idElemento=2744). Buscar por separado las siete entidades menores `L04`. Verificar una correspondencia única con 549 NIF. El NIF municipal no se reconstruye concatenando el código INE.
4. Filtrar el [conjunto GVA](https://dadesobertes.gva.es/dataset/438f50aa-fd4e-4a25-8ba5-0d406558f5b0) por `cd_bdns`, usar `beneficiario` como NIF y `importe` como concesión. En BDNS consultar `concesiones/busqueda` con `vpd=GE` y `numeroConvocatoria`, sin acotar las fechas. Comprobar `last`, `totalElements`, la unicidad de NIF y la coincidencia del par NIF e importe con la exportación CSV. En la muestra de 2026, ambas distribuciones de BDNS dan el mismo resultado. No hay filas duplicadas por NIF en estas consultas.
5. Conservar todas las filas de los anexos. El CSV de diferencias usa UTF-8 y separador coma. Importar `codigo_ine` como texto para conservar el cero inicial. `orden_anexos` empieza en 1 y sigue el orden conjunto I–II. Una celda vacía en `importe_bdns_eur` señala que la consulta no devolvió esa fila. Procedencia de los datos: DOGV, Generalitat Valenciana, DIR3 y Sistema Nacional de Publicidad de Subvenciones y Ayudas Públicas ([aviso de reutilización](https://www.infosubvenciones.es/bdnstrans/GE/es/avisolegal)). Los códigos de concesión corresponden a entes públicos.

El [historial de diferencias](https://bbotella.github.io/observatorio-gasto-valenciano/fondos#revisiones) registra la primera comparación y los cambios de importes, identificador y cobertura por convocatoria y NIF. Cada versión se fecha por su observación en el portal. «Ahora coincide» indica que la diferencia ya no aparece al cotejar las fuentes. No determina qué organismo ha realizado un cambio.

Cuando la BDNS deja de servir el detalle íntegro de una convocatoria de hace cuatro años o más, solo se recupera su última lectura si el anexo coincide por DIR3, NIF e importe y la respuesta actual no incluye ninguna concesión. La fecha de archivo se muestra en el contraste. Una pérdida parcial de más del 20 % de las concesiones de una convocatoria, un anexo incompatible con la copia o la desaparición de una convocatoria anterior impiden sustituir el conjunto previo.

## Aportaciones de la Diputación de Valencia

[Consulta por municipio](https://bbotella.github.io/observatorio-gasto-valenciano/fondos?vista=provincial) · [Búsqueda en el BOP](../../ingest/bop_valencia.py) · [Lectura de anexos y rectificaciones](../../analysis/portal/fondo_provincial.py)

Se buscó «Fons de Cooperació Municipal» en la sección Diputación del [Boletín Oficial de la Provincia](https://bop.dival.es/bop/) desde el inicio de la cobertura del Observatorio. El buscador repite algunas referencias cruzadas. Se conservan una sola vez cuando coinciden número, fecha y sumario. En diciembre de 2026 se localizaron 25 anuncios, dos de ellos de adhesión sin desglose municipal. Para 2021, 2022 y 2023 solo se localizaron líneas específicas. Esa ausencia documental no permite inferir un reparto general de cero euros.

Una segunda lectura con pdfplumber permitió cotejar las 3.078 cifras impresas por documento y página con la extracción de Poppler. Se separan las dos columnas de los boletines antiguos y se resuelve la entidad por NIF público y DIR3 o por topónimo único en la provincia. Se conservan por separado las tres entidades locales menores. De las **2.947 asignaciones vigentes**, se pueden sumar 2.946.

- La [orden de pago de enero de 2024](https://bop.dival.es/bop/downloads?anuncioNumReg=2024%2F00242&lang=es) repite las 62 entidades y cuantías del [reparto de despoblamiento de 2023](https://bop.dival.es/bop/downloads?anuncioNumReg=2023%2F16769&lang=es). La orden se vincula al reparto. No acredita por sí sola el abono bancario.
- La [corrección de diciembre de 2024](https://bop.dival.es/bop/downloads?anuncioNumReg=2024%2F16939&lang=es#page=5) incorpora a Sellent con 26.627,72 € y cambia los 69 importes del [anexo original](https://bop.dival.es/bop/downloads?anuncioNumReg=2024%2F16280&lang=es). La suma revisada es 1.999.999,99 €.
- En la [página 7 del primer reparto de 2025](https://bop.dival.es/bop/downloads?anuncioNumReg=2025%2F03941&lang=es#page=7) aparece «4609.68» para Alboraia. La diferencia entre los otros 263 importes y el total impreso es de 460.968 €. Se deja el campo numérico vacío y se conserva la grafía en el CSV. Los demás tramos del municipio sí tienen importes legibles.
- En 2026, el [primer anexo general](https://bop.dival.es/bop/downloads?anuncioNumReg=2026%2F01962&lang=es) recoge 261 municipios y tres entidades menores. El [segundo anexo](https://bop.dival.es/bop/downloads?anuncioNumReg=2026%2F01963&lang=es#page=2) incluye cinco municipios. En conjunto suman 49.999.999,96 € frente a los 50 millones impresos. La [línea de despoblamiento](https://bop.dival.es/bop/downloads?anuncioNumReg=2026%2F14116&lang=es) distribuye 1.690.000 € entre 82 municipios.
- En el [suplemento de 2020](https://bop.dival.es/bop/downloads?anuncioNumReg=2020%2F05216&lang=es) y en [despoblamiento de 2022](https://bop.dival.es/bop/downloads?anuncioNumReg=2022%2F12380&lang=es) las sumas legibles quedan dos y tres euros por debajo del total impreso. Se mantienen las cifras de cada fila y ambos totales.

Se comprueban la unicidad por anuncio y entidad, el cuadre del anexo, el antecedente de cada rectificación y la presencia de todas las entidades del original en su sustituto. Las excepciones de lectura se vinculan a la huella del PDF. Si el boletín sustituye ese documento, se revisa antes de reemplazar los datos publicados.

[Volver a la evaluación general](ampliacion.md)
