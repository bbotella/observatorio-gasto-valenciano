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
