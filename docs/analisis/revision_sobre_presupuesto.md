# Revisión del indicador «adjudicación sobre presupuesto»

- **Código:** `analysis/revision_sobre_presupuesto.py`. Se ejecuta con `uv run python -m analysis.revision_sobre_presupuesto`.
- **Salidas** (en `data/raw/revisiones/`, fuera de git):
  - `sobre_presupuesto_muestra.csv`: los 100 contratos de la muestra, con su causa, nota, evidencia y reglas que los descartan.
  - `sobre_presupuesto_restantes.csv`: las alertas que quedan tras aplicar las reglas.
- **Tests:** `tests/test_revision_sobre_presupuesto.py`.

## Resumen

**El 95 % de las 814 alertas son errores o artefactos de los datos, no infracciones** (IC 95 %: 88–98 %). Hay tres causas principales:

- **Licitaciones al alza (48 %):** patrimoniales, concesiones, bares, barras de fiesta, enajenaciones y aprovechamientos forestales. En ellas, el presupuesto es un precio mínimo: superarlo es lo esperado.
- **Resultados duplicados (23 % de los contratos, pero el 79 % del importe):** PLACSP repite el mismo resultado al pasar de adjudicado a formalizado, o al registrar la UTE y sus socias. `ingest/placsp.py` suma todos los resultados. Por eso, por ejemplo, la obra del TRAM de Alicante (81,5 M€) aparece como 163 M€.
- **IVA (18 %):** el importe «sin IVA» de la adjudicación lleva el IVA, o el presupuesto sin IVA está mal desglosado (por ejemplo, el IVA aplicado dos veces, ×1,44).

**Posibles infracciones reales:** se estiman en un 2,8 % (entre 7 y 74 contratos de los 814). Con las reglas propuestas, el indicador pasa de 814 a 44 alertas (de 940 a 14 M€). La revisión de esas 44 deja **16 candidatos para revisión humana**, que suman 5,4 M€; los 2 de la muestra están entre ellos.

## Método

### Muestreo

**Universo:** las 814 alertas `adjudicacion_sobre_presupuesto` de `alertas_contratos`, ordenadas por `id`.

**Estratos:**
- **Tramo del ratio adjudicación / presupuesto:** 1,01–1,2; 1,2–2; 2–5; 5–9,5.
- **Tipo de órgano:**
  - Generalitat y su sector público, con FGV;
  - ayuntamientos y sus organismos;
  - otros: diputaciones, órganos estatales, universidades y empresas.
- **Tamaño:** importe por encima o por debajo de la mediana.

**Selección:**
- Los **20 contratos de mayor importe** entran con certeza (peso 1).
- Los 80 restantes se reparten de forma proporcional entre los 22 estratos no vacíos. Cada estrato recibe al menos 1 contrato, o 2 si tiene 10 o más.
- Dentro de cada estrato, la selección es aleatoria con la semilla `20261211` (`numpy.random.default_rng`).

**Pesos de extrapolación:** cada contrato pesa lo que su estrato en el universo dividido entre los contratos muestreados de ese estrato. Los pesos suman 814.

**Intervalos de confianza:** intervalo de Wilson sobre el tamaño efectivo de Kish, que es n_ef = 79.

### Clasificación

Para cada contrato se examinó la **última versión de la entrada PLACSP**, ordenando las versiones por `updated` como instante y no como texto, porque las cadenas mezclan +01:00 y +02:00. Las entradas están en `data/raw/placsp/cv/licitaciones`.

Los campos revisados fueron:
- presupuesto con y sin IVA, valor estimado y su historial entre versiones;
- cada `TenderResult`: importe con y sin IVA, oferta mínima y máxima, nº de ofertas, adjudicatario, contrato y motivo;
- duración, tipo de contrato, procedimiento, tramitación, sistema de contratación (acuerdo marco o SDA), modificaciones y objeto.

La causa y la confianza de cada contrato están en el diccionario `ETIQUETAS` del módulo. La evidencia numérica sale de los campos.

Además de las categorías pedidas, se añadieron tres que resultaron necesarias:
- **`resultado_duplicado`:** un mismo resultado registrado varias veces y sumado en el agregado.
- **`licitacion_al_alza`:** el presupuesto es un mínimo, no un máximo.
- **`emergencia`:** sin licitación; el presupuesto es una estimación.

Las categorías `precios_unitarios`, `modificado_incluido` y `error_tecleo` no salieron en esta muestra. Sí aparecen en el resto de alertas (ver más abajo).

**Clasificador automático:** `causa_sugerida` aplica las mismas pistas en forma de reglas. Coincide con la clasificación manual en **96 de 100** casos. Las 4 discrepancias son:
- los 2 casos que la revisión manual considera `posible_infraccion` y las reglas dejan como `indeterminado`;
- un `indeterminado` que las reglas toman por error de registro;
- un acuerdo marco que las reglas toman por plurianual.

## Causas: muestra y extrapolación a las 814

| Causa | n muestra | % ponderado | IC 95 % | Estimado en 814 | Importe estimado |
|---|---:|---:|---|---:|---:|
| `licitacion_al_alza` | 39 | 47,7 % | 37,1–58,6 % | 388 (302–477) | 61 M€ |
| `resultado_duplicado` | 36 | 23,0 % | 15,1–33,4 % | 187 (123–272) | 742 M€ |
| `iva` | 15 | 18,0 % | 11,1–27,9 % | 147 (90–227) | 41 M€ |
| `plurianual` | 2 | 2,7 % | 0,8–9,1 % | 22 (6–74) | 0,8 M€ |
| `acuerdo_marco` | 2 | 1,9 % | 0,4–7,8 % | 16 (4–64) | 26 M€ |
| `lotes` | 1 | 1,0 % | 0,2–6,5 % | 9 (1–53) | 0,8 M€ |
| `emergencia` | 1 | 0,6 % | 0,1–5,8 % | 5 (1–47) | 0,04 M€ |
| **`posible_infraccion`** | 2 | **2,8 %** | 0,8–9,1 % | **22 (7–74)** | 1,0 M€ |
| `indeterminado` | 2 | 2,2 % | 0,5–8,2 % | 18 (4–67) | 1,7 M€ |

El censo automático de las 814 alertas, con `causa_sugerida`, confirma el orden:
- `licitacion_al_alza`: 438;
- `resultado_duplicado`: 150;
- `iva`: 146;
- `acuerdo_marco`: 18;
- `emergencia`: 13;
- `lotes`: 11;
- `plurianual`: 11;
- `error_tecleo`: 3;
- `precios_unitarios`: 2;
- `indeterminado`: 22.

## Ejemplos

| Causa | Órgano | Objeto | Presupuesto | Adjudicado | Evidencia |
|---|---|---|---:|---:|---|
| `resultado_duplicado` | FGV | Obras del tramo Av. Salamanca – Estación Intermodal (TRAM d'Alacant) | 109,4 M€ | 163,0 M€ | Dos resultados de 81,5 M€ (UTE y empresa). Uno solo es 0,75 × el presupuesto. |
| `resultado_duplicado` | D. G. Gestión Económica (Sanidad) | Obra del Centro de Salud Campanar II | 21,4 M€ | 106,5 M€ | Cinco resultados idénticos de 21,3 M€. |
| `resultado_duplicado` | Universitat Jaume I | Servicio de limpieza | 7,9 M€ | 14,1 M€ | Resultado 8 (adjudicado) y 9 (formalizado), de 7,06 M€ cada uno. |
| `licitacion_al_alza` | Ayto. de Peñíscola | Estacionamiento regulado (concesión) | 9,0 M€ | 11,4 M€ | Adjudicado por «canon y mejoras». |
| `licitacion_al_alza` | Ayto. de Alicante | Concesión de un quiosco-bar en el paseo Gómiz | 0,46 M€ | 2,73 M€ | Seis ofertas de 0,82 a 3,55 M€: puja al alza. |
| `licitacion_al_alza` | EVHA | Enajenación de una parcela por permuta (Ciudad de la Luz) | 0,23 M€ | 1,16 M€ | Tipo patrimonial. |
| `iva` | Ayto. de Benicarló | Limpieza viaria y recogida de residuos | 10,06 M€ | 11,01 M€ | El IVA es del 10 %. El importe «sin IVA» es el importe con IVA y no supera el presupuesto con IVA (11,07 M€). |
| `iva` | Ayto. de Alboraya | Reforma y ampliación del CEIP Cervantes | 948.250 | 1.031.496 | El importe con IVA es igual al importe sin IVA. La oferta máxima (1.147.382) es exactamente el presupuesto con IVA. |
| `iva` | Ayto. de L'Alqueria de la Comtessa | Rehabilitación de un almacén de naranjas | 265.883 | 315.000 | Presupuesto con IVA = 1,44 × el presupuesto sin IVA: el IVA está aplicado dos veces. |
| `plurianual` | Ayto. de Tuéjar | Mantenimiento de la administración electrónica (negociado, 4 años) | 13.070 | 52.280 | Ratio de 4,000 exacto: presupuesto anual × 4. |
| `acuerdo_marco` | Aigües de l'Horta | Acuerdo marco de mantenimiento de redes | 1,32 M€ | 3,72 M€ | Tres adjudicatarios, cada uno con una oferta de unos 0,93 × el presupuesto. |
| `lotes` | Universidad de Alicante | Renting de dos vehículos | 65.455 | 98.799 | Un resultado por vehículo (50.799 y 48.000). |
| `emergencia` | VAERSA | Material para la limpieza tras la DANA | 8.400 | 8.499 | Tramitación de emergencia. |

## Posibles infracciones (revisión humana)

### En la muestra

| Órgano | Objeto | Presupuesto | Adjudicado | Nota | Enlace |
|---|---|---:|---:|---|---|
| Ayto. de Chiva | Refuerzo de la limpieza y desinfección de centros educativos (negociado sin publicidad) | 18.690,30 | 20.294,11 | Las dos ofertas (24.556 y 24.752 con IVA) superan el presupuesto con IVA (22.615). Exceso del 8,6 %. | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=G5gUQOxx4SABPRBxZ4nJ%2Fg%3D%3D) |
| Ayto. de Peñíscola | Gestión del centro de control de datos (Plan de Sostenibilidad Turística) | 33.000 | 66.000 | El presupuesto bajó de 66.000 a 33.000 durante la licitación y se adjudicó por 66.000 con una sola oferta. Confianza baja: puede ser un error de registro. | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=JhW3H%2FzBjvpVq4S9zvaQpQ%3D%3D) |

### En el total, tras aplicar las reglas básicas

Quedan 44 alertas. Se revisaron todas.

**28 tienen explicación**:
- 13 son contratos basados en acuerdo marco o SDA;
- 7 son plurianuales o prórrogas: Utiel, IVASS, Tuéjar, Canals, Calp, Villanueva de Castellón y Ondara;
- 2 son de precios por consumo: el propano de Monóvar y los combustibles de Genovés;
- 2 se licitan al alza: el Circuit y la estación de recarga de Beneixama;
- 1 es un acuerdo marco de energía con dos adjudicatarios: Consorci de la Ribera, 6,7 M€;
- 1 parece IVA en la oferta: el renting de Sagunt;
- 1 es un error de registro: en Andilla, el motivo de adjudicación corresponde a otra obra;
- 1 queda indeterminado: los talleres de Albatera.

**Las otras 16 son los candidatos a infracción** (5,4 M€):

| Órgano | Objeto | Presupuesto | Adjudicado | Ratio | Indicio | Enlace |
|---|---|---:|---:|---:|---|---|
| EMT València | Cafetería y comedor de los depósitos (3 años) | 962.689 | 2.406.724 | 2,50 | 4 ofertas. Valor estimado (675.000) inferior al presupuesto: datos incoherentes. | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=ROPqMF8nkUI%2FbjW6njtWLw%3D%3D) |
| Ayto. de Riba-roja de Túria | Mantenimiento de viales y zonas verdes industriales (4 años) | 1.160.688 | 1.234.273 | 1,06 | 7 ofertas. Supera también el presupuesto con IVA. | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=6IrJ3E4hheMuf4aBO%2BvQlQ%3D%3D) |
| Ayto. de Rojales | Mejora de las zonas Castillo, Rafael Aráez y Limonar (obras) | 413.120 | 556.883 | 1,35 | 13 ofertas. Supera también el presupuesto con IVA. | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=AKcFg6DkDsMSugstABGr5A%3D%3D) |
| Consorcio Mare (Plan Zonal de Residuos 6) | Educación ambiental | 181.760 | 236.740 | 1,30 | Las 5 ofertas (182.700–236.740) superan el presupuesto. | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=yq5%2BCEDun2MaF6cS8TCh%2FA%3D%3D) |
| FGV | Modificación del sistema FAP (negociado sin publicidad) | 115.200 | 228.160 | 1,98 | Oferta única de Siemens Rail Automation. | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=KV6bbkTzgiGXQV0WE7lYPw%3D%3D) |
| Ayto. de Rojales | Reasfaltado del polígono Los Barrios | 132.207 | 207.990 | 1,57 | 9 ofertas. Supera también el presupuesto con IVA. | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=i9qJADnq0gOmq21uxhbaVQ%3D%3D) |
| Ayto. de Onda | Producción del concierto de la Fira d'Onda 2023 (negociado) | 25.000 | 140.000 | 5,60 | El adjudicatario registrado no coincide con el del motivo. | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=THgmx%2Bo5ZsGcCF8sV%2BqtYA%3D%3D) |
| Ayto. de Catarroja | Limpieza y desbroce de bordes viales (20 meses) | 44.334 | 73.109 | 1,65 | 10 ofertas. | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=QQdJLoG5xxjnSoTX3z%2F7wA%3D%3D) |
| Ayto. de Peñíscola | Centro de control de datos (en la muestra) | 33.000 | 66.000 | 2,00 | Ver arriba. | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=JhW3H%2FzBjvpVq4S9zvaQpQ%3D%3D) |
| Ayto. de La Yesa | Mobiliario de albergue (negociado) | 55.182 | 59.111 | 1,07 | 2 ofertas. | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=ZKfaw%2F1k6cwuf4aBO%2BvQlQ%3D%3D) |
| Ayto. de Pedreguer | Redacción del Plan General Estructural | 24.333 | 58.500 | 2,40 | Una sola oferta. | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=ou2SxJPsaUUSugstABGr5A%3D%3D) |
| Universitat Politècnica de València | Equipo multifunción | 10.481 | 38.800 | 3,70 | Una sola oferta (38.800). | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=SSyh5RLHThkS7pcxhTeWOg%3D%3D) |
| Ayto. de Xàtiva | Actuación de Carlos Núñez (negociado por exclusividad) | 16.000 | 30.000 | 1,88 | Oferta única. | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=UbcfyQzs8k0mMOlAXxDEjw%3D%3D) |
| Ayto. de Chiva | Refuerzo de limpieza de centros educativos (en la muestra) | 18.690 | 20.294 | 1,09 | Ver arriba. | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=G5gUQOxx4SABPRBxZ4nJ%2Fg%3D%3D) |
| Ayto. de Ondara | Actuación de un grupo en la Nebulossa Europarty (negociado) | 5.000 | 10.000 | 2,00 | Oferta única. | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=Ef1O6hg1jI1SYrkJkLlFdw%3D%3D) |
| Ayto. de Ondara | Festejos taurinos (negociado) | 2.250 | 2.500 | 1,11 | Oferta única. | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=voygN57HX4%2B7JOCXkOhcDg%3D%3D) |

Los negociados sin publicidad por exclusividad (actuaciones artísticas, el sistema FAP de FGV) no tienen ofertas que rechazar. Aun así, adjudicar por encima del presupuesto exige un reajuste del gasto aprobado, y conviene comprobar si lo hubo.

## Reglas propuestas

Cada regla recibe los rasgos de la entrada completa y descarta la alerta si explica el exceso. Están en `REGLAS` del módulo.

| Regla | Tipo | Qué descarta | Muestra: descarta | Muestra: infracción perdida | Total: descarta |
|---|---|---|---:|---:|---:|
| R1 resultados repetidos | básica | Hay más de un resultado con algún importe repetido y ninguno supera el presupuesto (×1,01). | 36 | 0 | 150 (801 M€) |
| R2 varios adjudicatarios | básica | Hay más de un resultado y ninguno supera el presupuesto: lotes no declarados, acuerdo marco o SDA. Incluye R1. | 38 | 0 | 167 (815 M€) |
| R3 al alza | básica | Tipo Patrimonial, Concesión de Servicios, Gestión de Servicios Públicos o Administrativo especial, o un objeto de explotación de bar o barra, enajenación, subasta, aprovechamiento, autorización o concesión demanial, uso privativo, dominio público o retirada de vehículos. | 40 | 0 | 443 (71 M€) |
| R4 emergencia | básica | `tramitacion = 'Emergencia'`. | 1 | 0 | 16 |
| R5 IVA | básica | Se cumple alguna de estas condiciones: importe ≤ presupuesto con IVA / 1,21; importe ≈ presupuesto con IVA; importe con IVA de la adjudicación ≤ presupuesto con IVA; ofertas registradas con IVA; ratio ≈ 1,04, 1,331 o 1,4641. | 20 | 0 | 195 |
| R6 ofertas en presupuesto | básica | La oferta máxima registrada no supera el presupuesto: el importe adjudicado está mal registrado. | 24 | 0 (1 indeterminado) | 113 |
| R7 valor estimado con IVA | básica | Valor estimado > presupuesto e importe ≤ valor estimado × 1,21. | 8 | 0 | 40 |
| R8 plurianual | opcional | Servicio o suministro de 2 años o más con ratio ≤ nº de años. | 19 | 0 (1 indeterminado) | 82 |
| R9 basado en acuerdo | opcional | `sistema_contratacion_code` 3 o 4 (basado en acuerdo marco o SDA). | 3 | 0 | 34 |
| **Todas las básicas** | | | **96** | **0** | **770 (926 M€)** |

**Aplicadas en orden**, las reglas dejan estas alertas en el total:

| Tras aplicar | Alertas | Importe |
|---|---:|---:|
| R1 | 664 | 139 M€ |
| R2 | 647 | 125 M€ |
| R3 | 208 | 54 M€ |
| R4 | 198 | 50 M€ |
| R5 | 52 | 15 M€ |
| R6 | 49 | 14,3 M€ |
| R7 | 44 | 14,0 M€ |
| R8 (opcional) | 34 | 9,0 M€ |
| R9 (opcional) | 21 | 8,9 M€ |

En la muestra quedan 4 contratos tras las reglas básicas:
- los 2 `posible_infraccion`;
- los talleres de Albatera (`indeterminado`); el otro `indeterminado`, la obra de arte del IVAM, lo descarta R6;
- el mantenimiento de Tuéjar (`plurianual`).

Tras las opcionales quedan solo los 2 `posible_infraccion`.

**R8 y R9 son especulativas**:
- R8 acierta en Utiel, Tuéjar y Canals, pero también descartaría la alerta de Riba-roja (4 años con ratio 1,06), que parece un exceso real.
- R9 supone que el precio de un contrato basado viene fijado por el acuerdo marco, lo que no siempre se cumple.

Es mejor no aplicarlas y, en su lugar, **rebajar el peso** de esas alertas.

### Integración en `analysis/indicadores/contratos.py`

**Ninguna regla puede escribirse solo con las columnas actuales de `contratos`.** R3 (tipo y objeto) y R4 sí, y la parte de R5 «importe ≤ presupuesto_con_iva / 1,21» también. Para el resto:

1. **Corregir el origen (R1 y R2).**
   - `parse_entry` suma todos los `TenderResult`. Debería sumar solo los distintos, quitando los repetidos con el mismo `(lote, importe)`.
   - Mejor aún: exponer `n_resultados` y `max_importe_resultado_sin_iva` en `contratos`.
   - En todo PLACSP-CV hay **437 licitaciones sin lotes con resultados repetidos, que inflan el importe adjudicado en unos 1.005 M€** (el 2,7 % de 37.570 M€). El error afecta también a totales, rankings y otros indicadores, no solo a este.
2. **Añadir a `contratos`** las columnas `importe_adjudicacion_con_iva` (suma de `importe_con_iva` de los resultados) y `oferta_maxima` (máximo de `HigherTenderAmount`). Hacen falta para R5 y R6.
3. **Condiciones SQL** sobre la consulta actual, con esos campos añadidos:

```sql
AND NOT (n_resultados > 1 AND max_importe_resultado_sin_iva <= presupuesto_sin_iva * 1.01)   -- R1, R2
AND tipo_contrato NOT IN ('Patrimonial', 'Concesión de Servicios',
                          'Gestión de Servicios Públicos', 'Administrativo especial')        -- R3 (tipo)
AND NOT regexp_matches(objeto, '<RE_AL_ALZA del módulo>', 'i')                               -- R3 (objeto)
AND tramitacion_code IS DISTINCT FROM '3'                                                    -- R4
AND NOT (importe_adjudicacion_sin_iva <= presupuesto_con_iva / 1.21 * 1.005
         OR abs(importe_adjudicacion_sin_iva / presupuesto_con_iva - 1) < 0.001
         OR importe_adjudicacion_con_iva <= presupuesto_con_iva * 1.005)                     -- R5
AND NOT (oferta_maxima > 0 AND oferta_maxima <= presupuesto_sin_iva * 1.01)                  -- R6
AND NOT (valor_estimado > presupuesto_sin_iva * 1.01
         AND importe_adjudicacion_sin_iva <= valor_estimado * 1.21 * 1.005)                  -- R7
```

La expresión regular de R3 conviene copiarla de `RE_AL_ALZA`. Evita, por ejemplo, tratar como al alza los conciertos de tipo «Privado» o una obra de aparcamiento.

Si se integran las reglas básicas, el indicador pasaría de 814 a unas **44 alertas (14 M€)**, y en ellas abundarían las posibles infracciones. Convendría también subir su peso.

## Limitaciones

- **La clasificación es de una sola persona** y se basa en los datos de la sindicación. Las páginas de PLACSP no estaban accesibles, así que no se consultaron pliegos ni actas. Por eso las notas con confianza «media» o «baja» (9 de 100) deben verificarse.
- **Los intervalos de las causas raras son anchos.** Hay estratos con 1 o 2 contratos y n efectivo de 79.
- **La línea entre `error de registro` y `posible_infraccion` es difusa.** Un importe adjudicado por encima del presupuesto con una sola oferta puede ser un error al teclear. Por eso los candidatos se presentan para revisión, no como infracciones.
- **Las alertas se reconstruyen desde el almacén actual.** Si se reconstruye el almacén o cambian los datos, la muestra cambia (se ordena por `id`) y `preparar()` fallará si algún contrato de la muestra no tiene clasificación.


## Integración (11-12-2026)

- **Error de origen corregido.** `warehouse/build.py` calcula ahora el importe adjudicado tomando el máximo de cada lote y sumando los lotes; los resultados desiertos no cuentan. Se conserva el valor anterior en `importe_adjudicacion_sumado`. Afecta a 1.411 contratos: el total adjudicado de PLACSP en la CV baja de 39.570 a 37.172 M€.
- **Reglas en el indicador.** R1–R7 están en `analysis/indicadores/contratos.py`, con las columnas nuevas `n_resultados`, `max_importe_resultado_sin_iva`, `importe_adjudicacion_con_iva` y `oferta_maxima`. Las reglas opcionales R8 y R9 no se aplican. Con todas ellas el indicador baja de 814 a **56** contratos.
- **Segunda integración (diciembre de 2026).** Con las correcciones del almacén de las otras revisiones (resultados sin lote a adjudicatarios distintos que ahora se suman, primer anuncio de licitación, clave de órgano) el indicador queda en **58** contratos (15,5 M€). El total adjudicado de PLACSP en la CV sube 51 M€ (de 37.172 a 37.224 M€) por la suma de esos resultados sin lote.
