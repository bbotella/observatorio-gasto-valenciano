# Cambio de gobierno municipal en 2023: reparos de la Intervención y contratación

- **Código:** `analysis/politica.py`.
- **Tablas:** `efecto_cambio_gobierno`, `efecto_cambio_gobierno_eventos` y `control_interno_por_grupo`.
- **Fecha:** diciembre de 2026.

## Pregunta
¿Los ayuntamientos donde cambió el partido gobernante en 2023, y en particular aquellos donde pasó a gobernar el PP, empezaron a comunicar con más frecuencia a la Sindicatura dos tipos de incidencia?

- **ACO:** acuerdos contrarios a reparos de la Intervención.
- **OFP:** gastos tramitados con omisión de la fiscalización previa.

## Datos
- **Incidencias:** informes de control interno de la Sindicatura de Comptes, ejercicios 2019–2024. Solo ayuntamientos que rindieron la información: 2.749 observaciones de 534 municipios. La Sindicatura solo publica si hubo ACO u OFP, no cuántos.
- **Partido gobernante** al inicio de las legislaturas 2019 y 2023, según el ICV. Grupos:

| Grupo | Ayuntamientos |
|---|---|
| Cambia y pasa a gobernar el PP (`a_pp`) | 74 |
| El PP pierde la alcaldía (`desde_pp`) | 22 |
| Otro cambio (`otro_cambio`) | 49 |
| Sin cambio (`sin_cambio`) | 383 |

- **Controles:**
  - tramo de población, con un efecto de año distinto para cada tramo;
  - municipio afectado por la DANA, desde 2024.

## Método
Diferencias en diferencias con modelo lineal de probabilidad:
- efectos fijos de ayuntamiento y de año × tramo de población;
- control DANA × 2024;
- errores agrupados por ayuntamiento.

Dos especificaciones:
- `post_2023`: el periodo posterior incluye 2023 y 2024.
- `sin_2023`: se descarta 2023, un ejercicio mixto entre el gobierno saliente y el entrante.

También un estudio de eventos: un coeficiente por año y grupo, tomando 2022 como referencia, para comprobar si había tendencias previas.

## Resultados

**Descriptivo.** Proporción de ayuntamientos con ACO u OFP:

| Grupo | ACO 2019–22 | ACO 2023–24 | OFP 2019–22 | OFP 2023–24 |
|---|---|---|---|---|
| a_pp | 52,5 % | 58,7 % | 31,2 % | 46,4 % |
| desde_pp | 20,3 % | 31,4 % | 5,8 % | 20,0 % |
| otro_cambio | 47,1 % | 48,3 % | 24,5 % | 24,1 % |
| sin_cambio | 35,1 % | 40,7 % | 15,3 % | 22,5 % |

**Diferencias en diferencias.** Efecto respecto a los ayuntamientos sin cambio, en puntos porcentuales:

| | ACO (`post_2023`) | ACO (`sin_2023`) | OFP (`post_2023`) | OFP (`sin_2023`) |
|---|---|---|---|---|
| a_pp | +3,9 (p = 0,40) | +4,8 (p = 0,41) | +3,5 (p = 0,35) | +3,9 (p = 0,40) |
| desde_pp | +2,4 (p = 0,78) | +5,8 (p = 0,60) | +7,5 (p = 0,18) | +15,0 (p = 0,09) |
| otro_cambio | −2,3 (p = 0,63) | −4,0 (p = 0,50) | −8,1 (p = 0,12) | −9,9 (p = 0,09) |

**Ninguno de los efectos es estadísticamente significativo.**

**Tendencias previas.** El estudio de eventos muestra que en los ayuntamientos `a_pp` la OFP ya venía subiendo antes del cambio:
- coeficientes respecto a 2022: −18,8 puntos en 2019 (p = 0,004), −10,2 en 2020 y −8,8 en 2021;
- en 2023 y 2024 queda por debajo de 2022.

El aumento que se ve en el descriptivo, del 31 % al 46 %, es por tanto la continuación de una tendencia anterior al cambio de gobierno. No es un salto posterior a él.

## Conclusión
Con estos datos no hay evidencia de que el cambio de gobierno de 2023 alterara la frecuencia de reparos u omisiones de fiscalización. Corrige la impresión que daba la tabla descriptiva, que mezclaba diferencias de nivel y tendencias previas. Que un grupo de ayuntamientos tenga más reparos que otro (diferencia de nivel) puede deberse a su tamaño, a su estructura administrativa o a la Intervención, no a quién gobierna.

## Límites
- La variable es binaria: hubo o no hubo reparos. No se sabe cuántos ni por qué importe.
- Solo hay dos años posteriores.
- Los grupos `desde_pp` y `otro_cambio` son pequeños, así que la potencia estadística es baja: un efecto de 5–10 puntos podría pasar inadvertido.
- El partido es el del inicio de la legislatura; las mociones de censura no se recogen.
- Los ayuntamientos que dejan de rendir salen de la muestra. Esa no rendición se analizará aparte, cuando se complete el anexo II de 2019–2022.

## Ampliación: indicadores de contratación (PLACSP)

Mismo diseño (efectos fijos de ayuntamiento y de año × tramo, control DANA, errores agrupados por ayuntamiento) sobre un panel ayuntamiento × año 2021–2026 construido con los contratos del propio ayuntamiento en PLACSP. Antes de 2021 la cobertura de PLACSP, sobre todo de menores, es mucho menor. Se excluyen los contratos basados en acuerdos marco.

Resultados (proporciones de 0 a 1):
- `oferta_unica`: licitaciones (no menores) con una sola oferta. Requiere ≥ 3 licitaciones ese año.
- `negociado`: licitaciones por negociado sin publicidad. Requiere ≥ 3 licitaciones.
- `peso_menores`: importe adjudicado en contratos menores sobre el total. Requiere ≥ 8 contratos.
- `fraccionamiento`: menores con alerta de posible fraccionamiento (art. 99 LCSP). Requiere ≥ 5 menores.

**Descriptivo** (media de los ayuntamientos; pre = 2021–2022, post = 2024–2026):

| Grupo | Oferta única pre → post | Negociado pre → post | Peso menores pre → post | Fraccionamiento pre → post |
|---|---|---|---|---|
| a_pp | 29,3 % → 38,4 % | 5,3 % → 7,4 % | 35,2 % → 37,7 % | 12,3 % → 14,5 % |
| desde_pp | 38,2 % → 37,7 % | 3,7 % → 10,2 % | 62,5 % → 55,3 % | 7,0 % → 10,4 % |
| otro_cambio | 33,2 % → 36,2 % | 4,8 % → 7,1 % | 47,2 % → 36,8 % | 11,6 % → 11,2 % |
| sin_cambio | 30,4 % → 38,6 % | 4,9 % → 5,6 % | 41,4 % → 43,5 % | 13,0 % → 13,3 % |

**Diferencias en diferencias** (puntos porcentuales respecto a `sin_cambio`; `post_2023` / `sin_2023`):

| | Oferta única | Negociado | Peso menores | Fraccionamiento |
|---|---|---|---|---|
| a_pp | −2,2 (p = 0,40) / −2,0 (p = 0,47) | +0,2 (p = 0,89) / +0,0 (p = 0,98) | −2,6 (p = 0,48) / −2,0 (p = 0,61) | +1,3 (p = 0,34) / +2,0 (p = 0,18) |
| desde_pp | −4,1 (p = 0,59) / −6,0 (p = 0,45) | +2,5 (p = 0,25) / +3,1 (p = 0,28) | −8,5 (p = 0,22) / −5,9 (p = 0,45) | −0,1 (p = 0,97) / +0,2 (p = 0,96) |
| otro_cambio | −7,3 (p = 0,11) / −7,8 (p = 0,13) | +0,3 (p = 0,85) / +1,0 (p = 0,63) | −10,4 (p = 0,014) / −10,9 (p = 0,021) | −1,9 (p = 0,27) / −2,5 (p = 0,18) |

- **Ningún efecto para los ayuntamientos que pasan al PP.** La subida de la oferta única (del 29 % al 38 %) es general: ocurre igual en los que no cambian de gobierno.
- La única diferencia significativa es la **bajada del peso de los menores en `otro_cambio`**. Pero el estudio de eventos ya muestra −8 puntos en 2021 y −11 en 2023 respecto a 2022: es en parte una tendencia previa. Además se han hecho 24 contrastes (4 resultados × 3 grupos × 2 especificaciones), así que uno con p ≈ 0,02 es esperable por azar.
- En el estudio de eventos, `a_pp` tiene +4,6 puntos de fraccionamiento en 2025 (p = 0,008), pero no en 2024 ni en 2026. No es un efecto sostenido; conviene vigilarlo cuando se publiquen más años.

**Control DANA.** Desde el 11-12-2026 se usa el listado oficial de municipios afectados (103, Decreto 164/2024 y ampliaciones), en lugar de la aproximación de la BDNS (144). Las conclusiones no cambian. El control DANA recoge un aumento del negociado sin publicidad de +2,4 puntos en los municipios afectados desde 2024 (p = 0,02), coherente con la reconstrucción.

**Conclusión de la ampliación:** los indicadores de contratación confirman lo que mostraban los reparos. No hay un cambio en la forma de contratar asociado al partido que llega al gobierno municipal en 2023. Los indicadores de riesgo sirven para señalar órganos y contratos concretos, no para atribuir patrones a un partido.
