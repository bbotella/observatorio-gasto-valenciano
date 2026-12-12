# Validación de los indicadores de contratación con las incidencias de la Sindicatura

- **Código:** `analysis/validacion.py`.
- **Tablas:** `validacion_univariante`, `validacion_modelo`, `validacion_prediccion`.
- **Fecha:** diciembre de 2026.

## Pregunta
¿Los ayuntamientos con más alertas en sus contratos son los que su Intervención señala ante la Sindicatura de Comptes? Si lo fueran, sería una prueba de que los indicadores miden algo más que ruido.

## Datos
- **Etiquetas:** informes de control interno de la Sindicatura, por ayuntamiento y ejercicio:
  - `ofp`: hubo gastos con omisión de la fiscalización previa;
  - `aco`: hubo acuerdos contrarios a reparos.
- **Indicadores:** proporción de contratos del ayuntamiento en PLACSP con cada alerta, calculada sobre los menores o sobre las licitaciones según el indicador.
- **Panel:** 2021–2024, ayuntamientos con al menos 10 contratos ese año. Son 1.114 observaciones; un 36 % tiene OFP y un 57 % ACO.

## Resultados

**1. Cada indicador por separado.** El AUC mide si un indicador separa los ayuntamientos con incidencia de los que no la tienen: 0,5 es azar y 1 sería separación perfecta. Todos quedan entre 0,45 y 0,62. Los más altos son negociado sin publicidad (0,61) y empresa de reciente creación (0,62) para OFP.

**2. Modelo con controles de tamaño** (regresión logística con log de población, log de nº de contratos y año; errores agrupados por ayuntamiento):
- Ningún indicador se asocia a OFP una vez controlado el tamaño (todos con p > 0,15).
- Para ACO, solo el fraccionamiento sale significativo, y con signo contrario al esperado (OR 0,84 por desviación típica, p = 0,04).
- El tamaño lo explica casi todo: cada desviación típica de log de población multiplica por 4 la probabilidad de OFP.

**3. Predicción fuera de muestra** (entrenando con 2021–2022 y evaluando en 2023–2024):

| Modelo | AUC OFP | AUC ACO |
|---|---|---|
| Solo tamaño | 0,84 | 0,76 |
| Tamaño e indicadores | 0,82 | 0,75 |
| Solo indicadores | 0,56 | 0,57 |
| Incidencia el año anterior | 0,85 | 0,87 |

**4. Intensidad.** El importe de OFP o ACO por habitante solo se publica para unos 50 ayuntamientos-año (los de la muestra que la Sindicatura revisa a fondo). Con ese importe, descontado el tamaño, el fraccionamiento (ρ = +0,21) y los menores cerca del umbral (ρ = +0,18) van en la dirección esperada, pero no son significativos.

## Conclusión
**Los indicadores de contratación no predicen las incidencias de control interno mejor que el tamaño del ayuntamiento.** Hay dos lecturas compatibles:

- **Las etiquetas son malas para esto.** Que haya «alguna» OFP o ACO en el año es casi seguro en un ayuntamiento grande, con miles de expedientes, y depende mucho del criterio de cada Intervención. Son, sobre todo, una medida del volumen de gestión y de la persistencia de las prácticas de cada ayuntamiento (la incidencia del año anterior es el mejor predictor).
- **Los indicadores de contratación miden otra cosa.** Las OFP suelen ser gasto sin expediente, que por definición no aparece en PLACSP.

Para lo que sirve hoy el observatorio, esto implica:
- Las alertas de contratación son **señales de revisión de contratos concretos**, no una medida de la gestión de un ayuntamiento.
- Las comparaciones entre ayuntamientos deben hacerse siempre **dentro del mismo tramo de población**, como ya hacen el portal y el estudio de cambio de gobierno.
- **Validar de verdad requiere etiquetas a nivel de contrato:** contratos concretos señalados en los informes de fiscalización de la Sindicatura, resoluciones de la Agència Antifrau o causas judiciales. Es el siguiente paso.

## Validación a nivel de contrato (informes de fiscalización)

- **Código:** `analysis/validacion_contratos.py`.
- **Tablas:** `validacion_contratos_resumen`, `validacion_contratos_indicadores`, `validacion_contratos_categorias`.

**Etiquetas.** Son los contratos revisados en 99 informes de fiscalización de la Sindicatura publicados entre 2020 y 2026 (`ingest/sindicatura_contratacion.py`, ver `docs/fuentes/sindicatura_contratacion.md`). Hay 832 contratos, 462 con alguna incidencia, cada una con su categoría (fraccionamiento, procedimiento inadecuado, emergencia injustificada, plazos…). Se emparejan con PLACSP por expediente normalizado y ejercicio (±1 año): **340 contratos**, 206 de ellos con incidencia.

**Resultados (actualizado el 12-12-2026).** Las cifras de la versión anterior (AUC 0,46; emergencia con OR 21) se calcularon con alertas y pesos anteriores. Además, cuando un expediente casa con varios lotes, se tomaba la puntuación máxima pero la unión de las alertas de todos los lotes. Ahora se toman la puntuación y las alertas del lote de mayor puntuación. Los intervalos remuestrean **informes**, no contratos, porque la Sindicatura elige los contratos de cada informe y su tasa de incidencia va del 0 % al 100 % (`docs/analisis/revision_pesos_fable.md`).

| Etiqueta | Positivos | AUC de la puntuación | IC 95 % (por informes) |
|---|---:|---:|---|
| Alguna incidencia | 206 de 340 | 0,539 | 0,48–0,61 |
| Incidencia objetivo: fraccionamiento, procedimiento inadecuado, emergencia injustificada o concurrencia | 51 de 340 | **0,645** | 0,54–0,72 |

La categoría objetivo se fijó antes de ver el resultado. La puntuación no predice «alguna incidencia», que son sobre todo defectos documentales, pero sí ordena mejor que el azar las incidencias que los indicadores dicen medir.

Las alertas concretas frente a su categoría (prueba exacta de Fisher, sin corregir por comparaciones múltiples):

| Alerta del observatorio | Categoría de la Sindicatura | Contratos con ambas | Odds ratio | p |
|---|---|---|---|---|
| Menor cerca del umbral | Fraccionamiento | 7 de 13 | 16 | < 0,001 |
| Fraccionamiento | Fraccionamiento | 5 de 13 | 8,7 | 0,002 |
| Negociado sin publicidad | Procedimiento inadecuado | 2 de 20 | 7,0 | 0,06 |
| Oferta única | Cualquier incidencia | 80 % frente a 57 % | 3,0 | 0,003 |
| Plazo corto | Plazos | 3 de 93 | 2,7 | 0,35 |
| Emergencia | Emergencia injustificada | 0 de 6 | — | 1 |

En el menor cerca del umbral, la coincidencia se concentra en los acompañados:

| Grupo | Con incidencia de fraccionamiento |
|---|---|
| Acompañados | 6 de 18 |
| Aislados (matiz C4) | 1 de 11 |
| Resto de contratos | 6 de 311 |

Esto apoya la separación de pesos: 0,75 para el acompañado frente a 0,4 para el aislado. El 0,4 sale de revisar a fondo 30 aislados: 13 eran señal (`docs/analisis/revision_menores.md`).

Lo que no funciona:
- La emergencia ya no coincide con la emergencia injustificada. Las cuatro emergencias emparejadas que quedan con alerta no tienen esa incidencia. Por eso se retiró su suplemento.
- La modificación excesiva no coincide con las incidencias de modificados y prórrogas.
- La oferta única no coincide con las incidencias de criterios de adjudicación ni con las de concurrencia.
- Los contratos con alerta de fraccionamiento tienen **menos** incidencias de otros tipos (41 % frente a 62 %). Probablemente son menores, en los que la Sindicatura revisa menos aspectos.

**¿Pesos ajustados a estas etiquetas?** Se probaron regresiones logísticas con validación cruzada agrupada por informe, calculando el AUC dentro de cada partición (`analysis/modelo_contratos.py`).
- Con los datos de lotes corregidos, la logística con L2 da 0,574 frente a 0,536 de la puntuación. La diferencia es de +0,04 y los percentiles entre repeticiones van de 0,01 a 0,07.
- La de coeficientes no negativos da 0,562.
- La diferencia es estable entre particiones, pero no tiene un intervalo muestral por informes y se ajusta a una etiqueta genérica de 340 casos. No se adoptan. Los pesos siguen saliendo de las revisiones manuales, que miden lo que cada indicador pretende detectar.

**Cautelas:**
- La muestra de la Sindicatura no es aleatoria: elige contratos por importe y riesgo.
- «Sin incidencia» quiere decir que no se le asoció ningún párrafo del informe, no que el contrato esté limpio.
- Las categorías se asignan por texto y tienen ruido.
- Los números son pequeños (6 a 93 contratos por categoría).

**Conclusión.** Combinada con la validación por ayuntamiento, la lectura es coherente: **las alertas funcionan como señales de contratos concretos**. El menor cerca del umbral acompañado y el fraccionamiento coinciden con el fraccionamiento que encuentra la Sindicatura, y la oferta única con más incidencias. No sirven para puntuar la gestión global de una administración, y por eso el portal las presenta contrato a contrato.

**Otras etiquetas (diciembre de 2026).** Se buscaron otras etiquetas a nivel de contrato (`docs/fuentes/etiquetas_externas.md`):
- **Agència Antifrau:** 121 casos de contratación, de los que solo 14 casan con PLACSP por expediente.
- **CENDOJ:** su aviso legal prohíbe crear bases de datos.
- **TACRC:** su buscador tiene captcha.

Ninguna fuente llega a una muestra de validación. Con los 14 casos de Antifrau solo cabe una comprobación cualitativa: 4 de 10 casos con irregularidades tienen alertas, frente al 16 % de todos los contratos.

Los informes de la Sindicatura no se pueden descargar desde GitHub Actions. Las incidencias se guardan en `data/semillas/sindicatura/incidencias_contratacion.jsonl` y se refrescan al ejecutar `ingest.sindicatura_contratacion` en local.
