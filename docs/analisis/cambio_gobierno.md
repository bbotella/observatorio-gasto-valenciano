# Cambio de gobierno municipal en 2023 y reparos de la Intervención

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
- **Siguiente paso:** repetir el análisis con indicadores de contratación (PLACSP), cuando termine la descarga del histórico. Esos indicadores tienen cuantía y más observaciones.
