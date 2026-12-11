# Revisión de los indicadores de procedimiento: oferta única, negociado sin publicidad y emergencia

- **Código:** `analysis/revision_procedimientos.py`. Se ejecuta con `uv run python -m analysis.revision_procedimientos`.
- **Salida** (en `data/raw/revisiones/`, fuera de git): `procedimientos_muestra.csv`, con los 165 casos revisados (135 de las muestras principales y 30 de las alertas que sobreviven a las reglas), su clase, subcausa, nota, evidencia y reglas que los descartan.
- **Tests:** `tests/test_revision_procedimientos.py`.

## Resumen

| Indicador | Alertas | Señal plausible | Legítimo explicable | Artefacto de datos | Indeterminado |
|---|---:|---:|---:|---:|---:|
| `oferta_unica` | 26.180 (5.890 M€) | **80 %** (64–90 %) | 3 % (0,5–14 %) | 17 % (8–33 %) | — |
| `negociado_sin_publicidad` | 11.453 (3.875 M€) | **6 %** (2–19 %) | 92 % (78–97 %) | 0,1 % (0–10 %)¹ | 3 % (0,5–14 %) |
| `emergencia` | 4.117 (1.918 M€) | **20 %** (10–36 %) | 77 % (60–88 %) | 3 % (0,5–15 %) | — |

Proporciones ponderadas por estrato con IC 95 % de Wilson. ¹ Los 6 artefactos de la muestra de negociados son contratos grandes que entraron con certeza (peso 1): en número pesan poco, pero suman 984 M€ (ver «Errores de datos»).

- **Oferta única funciona.** 4 de cada 5 alertas son licitaciones reales con una sola oferta. El ruido viene de contratos que no se licitan en abierto aunque PLACSP los publique así: basados en acuerdos marco (12 %), prórrogas y continuidades (6 %), y concesiones o ventas al alza (3 %). Con 4 reglas se quitan 4.366 alertas (17 %), sin perder ninguna señal de la muestra.
- **Negociado sin publicidad mide sobre todo excepciones legales.** El 92 % son casos legítimos:
  - exclusividad artística (39 %);
  - exclusividad técnica: licencias, fabricante o derechos (25 %);
  - emergencias que ya cuenta su propio indicador (20 %);
  - negociados tras una licitación desierta (11 %).

  Con 5 reglas el indicador pasa de 11.453 a 2.717 alertas (de 3.875 a 436 M€). En esas 2.717, un tercio son señales plausibles (15–58 %).
- **En emergencia, la señal está en el uso impropio, no en la tramitación.** La tramitación `'3'` coincide con una emergencia real: REGCON la confirma en el 88 % de los casos. Las emergencias son sobre todo DANA, COVID-19 y daños concretos. Las señales son otras:
  - emergencias para dar continuidad a servicios ordinarios: limpieza mientras se licita, concesiones de autobús caducadas, reversiones de hospitales con fecha conocida, campañas publicitarias;
  - emergencias DANA adjudicadas más de 6 meses después;
  - compras sin causa aparente.

  Con 3 reglas el indicador pasa de 4.117 a 1.360 alertas, de las que un 27 % (11–52 %) son señales. Se proponen además dos subindicadores para priorizar: *emergencia impropia* (248 alertas, 181 M€) y *DANA tardía* (77 alertas, 87 M€).
- **Error del almacén:** `contratos` no guarda `sistema_contratacion_code`, aunque el parser lo extrae (`ContractingSystemCode`). Sin él no se distinguen:
  - los contratos basados en un acuerdo marco (2.770 alertas de oferta única, 499 M€), que PLACSP publica con el procedimiento «Abierto» del acuerdo;
  - los contratos específicos de un sistema dinámico de adquisición (SDA), que PLACSP publica como «Restringido». Son el 91 % de las alertas «restringidas» de oferta única.

  Además, Sanidad publica como «negociado sin publicidad» sus contratos basados en los acuerdos marco de medicamentos: 125 alertas, 984 M€.

## Método

### Muestreo

**Universo:** las alertas de cada indicador en `alertas_contratos`, ordenadas por `id`. **Importe** de cada alerta: el adjudicado sin IVA o, si falta, el presupuesto.

**Estratos:**
- **Tipo de órgano:** la función `tipo_organo` de la revisión de sobre presupuesto (Generalitat y su sector público, ayuntamientos u otros).
- **Periodo:** hasta junio de 2023 o desde julio de 2023, el cambio de gobierno autonómico.
- **Tamaño:** importe por encima o por debajo de la mediana del indicador.

**Selección:**
- Los **8 contratos de mayor importe** de cada indicador entran con certeza (peso 1).
- Los 37 restantes se reparten de forma proporcional entre los 12 estratos. Cada estrato recibe al menos 1, o 2 si tiene 20 o más alertas.
- La selección es aleatoria con la semilla `20261211`.

En total, **45 casos por indicador**. Cada uno pesa el tamaño de su estrato dividido entre los casos muestreados de ese estrato. Los IC son de Wilson sobre el tamaño efectivo de Kish.

**Revisión de lo que queda tras las reglas:** en negociado sin publicidad y en emergencia se tomó, además, una muestra aleatoria simple de **15 alertas** de las que no quita ninguna regla básica: las 15 con menor hash SHA-256 de `semilla:id`. Este orden fijo hace que, si las reglas cambian, la muestra solo cambie en los casos que entran o salen. En oferta única no hizo falta: los 34 casos de la muestra principal que sobreviven a las reglas son todos señales.

### Clasificación

Para cada caso se examinó la **última versión de la entrada PLACSP** (por instante de `updated`) en `data/raw/placsp/cv/{licitaciones,menores}`. Los campos revisados fueron:
- objeto y título;
- cada `TenderResult`: código de resultado, nº de ofertas, ofertas mínima y máxima, adjudicatarios y **motivo de adjudicación**, que suele explicar la exclusividad o la emergencia;
- lotes y lotes desiertos;
- sistema de contratación (acuerdo marco o SDA);
- procedimientos y tramitaciones de todas las versiones;
- CPV y fechas.

Se cruzaron además dos fuentes:
- **REGCON:** procedimiento, tramitación, nº de licitadores y marca DANA, enlazados por la URL de PLACSP. Cubre 551 de las 4.117 emergencias y 2.753 de las alertas de oferta única.
- **Licitaciones previas del mismo órgano:** las publicadas en los 15 meses anteriores con objeto parecido (3 palabras en común que cubran el 60 % del objeto más corto). Se marca si quedaron desiertas o sin adjudicar.

**Clases:** `señal_plausible`, `legitimo_explicable`, `artefacto_datos` e `indeterminado`, con una subcausa. La clasificación está en los diccionarios `ETIQUETAS` y `ETIQUETAS_RESIDUAL` del módulo.

## Oferta única (`oferta_unica`)

| Subcausa | Clase | n | % ponderado | IC 95 % | Estimado en 26.180 |
|---|---|---:|---:|---|---:|
| oferta única real | señal | 29 | 67,5 % | 51–81 % | 17.675 |
| oferta única en un SDA | señal | 5 | 12,4 % | 5–27 % | 3.244 |
| basado en acuerdo marco | artefacto | 5 | 11,6 % | 5–26 % | 3.036 |
| prórroga o continuidad | artefacto | 2 | 5,7 % | 2–18 % | 1.502 |
| al alza (ingreso) | legítimo | 2 | 2,8 % | 0,5–14 % | 721 |
| medicamento por principio activo | legítimo | 2 | 0 % (top 8) | — | 222 en el censo |

**Ejemplos.**
- **Basados en acuerdo marco:** un derivado del acuerdo TIC de la Generalitat de 60 M€ (PLACSP dice «Abierto»), la mediación de seguros mediante la central de la FEMP y equipos de radiología basados en un acuerdo de Sanidad. Son contratos con una sola empresa posible; la oferta única no indica nada.
- **Prórrogas:** la «prórroga de la autorización demanial» de soportes publicitarios en Gandía y una «resolución de continuidad del servicio» de la Universidad de Alicante, publicadas como licitaciones nuevas con la oferta del contratista saliente.
- **Medicamentos:** los acuerdos marco de antipsicóticos y anticuerpos monoclonales tienen un lote por medicamento. Cada lote solo lo puede ofertar el titular, así que la oferta única es estructural (art. 168.a.2 LCSP, aunque se licite en abierto).
- **SDA:** PLACSP codifica los contratos específicos de un SDA como «Restringido». Se dejan como señal porque todas las empresas admitidas en el SDA pueden ofertar y solo lo hizo una. Pesan menos que una oferta única en abierto.

**Reglas** (en orden; «nuevas» = las que no quitaba una regla anterior):

| Regla | Quita en la muestra | Quita en el total (nuevas) | Quedan |
|---|---|---:|---:|
| OU1 basado en acuerdo marco (no SDA) | 5 artefactos | 2.794 | 23.386 |
| OU2 al alza (patrimonial, especial, canon, bar…) | 2 legítimos, 1 artefacto | 1.179 (1.176) | 22.210 |
| OU3 prórroga o continuidad | 2 artefactos | 220 (183) | 22.027 |
| OU4 medicamentos (CPV 336) | 2 legítimos | 222 (213) | **21.814** (4.503 M€) |

Ninguna regla quita una señal de la muestra.

**Lo que queda está muy repartido por importe** (sobre las 26.180):

| Importe | Alertas |
|---|---:|
| < 15 k€ | 8.715 |
| 15–40 k€ | 5.579 |
| 40–100 k€ | 5.532 |
| 100 k€ – 1 M€ | 5.645 |
| > 1 M€ | 709 |

La oferta única en contratos pequeños de pueblos pequeños es casi la norma. Se propone usarla para ordenar por órgano (tasa de oferta única, ya en `alertas_organos`) y priorizar las alertas individuales de más de 100 k€.

## Negociado sin publicidad (`negociado_sin_publicidad`)

| Subcausa | Clase | n | % ponderado | IC 95 % | Estimado en 11.453 |
|---|---|---:|---:|---|---:|
| exclusividad artística (espectáculos, obras, ópera, incunables) | legítimo | 14 | 39,4 % | 25–56 % | 4.518 |
| exclusividad técnica (licencias, fabricante, derechos, patrocinios) | legítimo | 10 | 24,5 % | 13–41 % | 2.807 |
| emergencia (tramitación `'3'`) | legítimo | 8 | 19,5 % | 10–35 % | 2.237 |
| tras licitación desierta (art. 168.a.1) | legítimo | 4 | 10,8 % | 4–25 % | 1.232 |
| negociado sin causa aparente | señal | 1 | 3,2 % | 0,6–15 % | 370 |
| emergencia sin causa | señal | 1 | 2,5 % | 0,4–14 % | 283 |
| basado en acuerdo marco | artefacto | 6 | 0,1 % (top 8) | — | 125 en el censo, 984 M€ |
| licitación previa sin confirmar | indeterminado | 1 | — | — | — |

**Reglas:**

| Regla | Quita en la muestra | Quita en el total (nuevas) | Quedan |
|---|---|---:|---:|
| NSP1 tramitación de emergencia (ya la cuenta `emergencia`) | 8 legítimos, 1 señal¹ | 3.061 | 8.392 |
| NSP2 basado en acuerdo marco (objeto o REGCON) | 6 artefactos, 1 indet. | 125 (124) | 8.268 |
| NSP3 artístico (objeto o CPV 92311/92312/9236) | 13 legítimos | 3.026 (2.877) | 5.391 |
| NSP4 exclusividad (texto, CPV 336, licencias y mantenimiento de software) | 10 legítimos, 6 artefactos | 2.468 (1.698) | 3.693 |
| NSP5 tras licitación desierta o sin adjudicar | 4 legítimos, 2 artefactos, 1 indet. | 1.368 (976) | **2.717** (436 M€) |
| *Opcional* NSP6 patrimonial o arrendamiento | 1 legítimo | 368 (302) | 2.415 |
| *Opcional* NSP8 prórroga | — | 17 (8) | 2.407 |
| *Opcional* NSP7 motivo técnico en la adjudicación | 6 legítimos | 1.124 (13) | 2.394 (397 M€) |

¹ Es el equipamiento del TAU 2 de la Universitat de València, «por emergencia». No se pierde: sigue en el indicador `emergencia`.

**Residuo tras las reglas básicas** (15 de 2.717):

| Clase | n | Estimado en 2.717 |
|---|---:|---:|
| señal plausible | 5 | 33 %: 906 (412–1.584) |
| legítimo | 6 | 40 % |
| indeterminado | 3 | 20 % |
| artefacto (prórroga) | 1 | 7 % |

Las opcionales quitarían 3 de los 6 legítimos y ninguna señal.

## Emergencia (`emergencia`, `tramitacion_code = '3'`)

| Subcausa | Clase | n | % ponderado | IC 95 % | Estimado en 4.117 |
|---|---|---:|---:|---|---:|
| otra emergencia (rotura, derrumbe, agua no potable, ciberataque, salvamento) | legítimo | 12 | 31,5 % | 19–48 % | 1.298 |
| COVID-19 | legítimo | 11 | 26,3 % | 14–43 % | 1.081 |
| DANA 2024 | legítimo | 11 | 19,1 % | 9–35 % | 786 |
| **emergencia impropia** (continuidad, temporada, reversión, publicidad) | señal | 6 | 15,5 % | 7–31 % | 639 |
| emergencia sin causa | señal | 2 | 4,6 % | 1–17 % | 188 |
| tramitación mal codificada | artefacto | 2 | 3,0 % | 0,5–15 % | 124 |
| DANA tardía (> 6 meses) | señal | 1 | top 8 | — | 77 en el censo |

**¿`tramitacion_code = '3'` es de verdad emergencia?** Sí, en la gran mayoría de los casos:
- REGCON la marca «De Emergencia» en 487 de los 551 contratos enlazados. Casi todos los 64 «Ordinario» son errores de REGCON: compras COVID del IVASS que el propio objeto llama emergencia.
- En la muestra, solo 2 de 45 casos no eran emergencias:
  - un acuerdo marco «post-emergencia» COVID por procedimiento abierto, con 82 licitadores;
  - un contrato menor de material eléctrico sin motivo.

Las incoherencias se concentran en dos sitios:

| Dónde | Alertas | Mencionan la emergencia en objeto o motivo |
|---|---:|---:|
| Feed de menores | 632 | 60 % |
| Abierto (simplificado) | 49 | 41 % |
| Abierto | 265 | 67 % |
| Restringido | 97 | 94 % |
| Negociado sin publicidad | 3.061 | 84 % |

Hay 54 «emergencias» por procedimiento abierto o restringido con 3 o más ofertas: no lo son.

**Reglas:**

| Regla | Quita en la muestra | Quita en el total (nuevas) | Quedan |
|---|---|---:|---:|
| EM1 DANA: objeto/motivo, REGCON o municipio afectado, ≤ 180 días tras el 29-10-2024 | 11 legítimos | 1.144 | 2.973 |
| EM2 COVID: texto entre mar. 2020 y jun. 2022, o primer estado de alarma | 10 legítimos, 1 artefacto, 1 señal² | 1.435 | 1.538 |
| EM3 contrato menor sin ninguna mención de emergencia | 2 legítimos, 1 artefacto | 253 (178) | **1.360** (583 M€) |
| *Opcional* EM4 abierto o restringido con ≥ 3 ofertas | — | 54 (32) | 1.328 |

² Las mosquiteras de un centro del IVASS (1.344 €), justificadas por la COVID. EM1 y EM2 **no** descartan las alertas marcadas como emergencia impropia.

**Residuo tras las reglas básicas** (15 de 1.360):

| Clase | n | Estimado en 1.360 |
|---|---:|---:|
| señal plausible | 4 | 27 %: 363 (148–707) |
| legítimo | 10 | 67 % |
| indeterminado | 1 | 7 % |

De los 10 legítimos del residuo, 6 son DANA o COVID que las reglas no reconocen (el objeto no nombra la DANA, o el órgano es estatal sin municipio) y 4 son emergencias por otras causas. Las señales del residuo son:
- dos continuidades: una concesión de autobús y la valija de Torrevieja por la reversión del hospital;
- una obra planificada: la dirección de obra de la ampliación del Clínico;
- una DANA de 654 días.

**Subindicadores propuestos para priorizar, no para descartar:**
- **Emergencia impropia** (`emergencia_continuidad`, 248 alertas, 181 M€). Texto con «continuidad», «en trámite la adjudicación», «servicio esencial», «reversión», «actualmente presta», concesiones de servicios, transporte de viajeros, socorrismo, campañas o publicidad. En la muestra marca los 6 casos de esta subcausa y un falso positivo.
- **DANA tardía**: emergencias DANA adjudicadas más de 180 días después (77 alertas, 87 M€). La mediana es de 45 días; el percentil 90, de 133.

## Señales plausibles destacadas

Sin personas físicas. Importes sin IVA.

**Oferta única**
- Conselleria de Sanidad: transporte sanitario terrestre de toda la Comunitat, 368,5 M€, una oferta (REGCON lo confirma). [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=DjLLBaGHPrCmq21uxhbaVQ%3D%3D)
- FGV: suministro de los tranvías de la serie 4500, 84,3 M€. [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=%2BeylK0sSWBvnSoTX3z%2F7wA%3D%3D)
- Ayuntamiento de El Campello: recogida de residuos y limpieza viaria y de playas a 10 años, 60,2 M€. [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=8V8hFYkpNa83vLk2DU2Ddg%3D%3D)
- Consorcio del Plan Zonal de residuos V5: concesión de 106,5 M€. Adjudicada en 2009 y publicada en PLACSP en 2026. [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=1ZcNS1g6WXBVkTabT%2FRM8A%3D%3D)

**Negociado sin publicidad** (del residuo)
- Ajuntament de València: pavimento y sistema de la pista de atletismo del Velòdrom, 538,8 k€, una oferta y sin causa en la entrada. [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=y3g%2BLmGzyMgBPRBxZ4nJ%2Fg%3D%3D)
- Ayuntamiento de Almassora: redacción del proyecto de un colegio, 211,3 k€. [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=fE0mb087aT5vYnTkQN0%2FZA%3D%3D)
- FGV: renovación del CCTV de València Sud, 166 k€. Negociado con 4 ofertas: había mercado. [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=hOaiLjx0%2Feirz3GQd5r6SQ%3D%3D)
- *Indeterminado:* Diputación de Alicante, acuerdo marco de electricidad de 146,2 M€ con «único candidato», tres meses después de un abierto con el mismo objeto. Probable art. 168.a.1 en la crisis de precios de 2022; conviene confirmarlo. [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=Rx2zHX%2BTh0suf4aBO%2BvQlQ%3D%3D)

**Emergencia**
- Conselleria de Sanidad: limpieza y DDD de sus edificios, 37,9 M€, por emergencia «por ser servicio esencial, estando en trámite la adjudicación del nuevo contrato». [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=WxPP3oR6lpESugstABGr5A%3D%3D)
- Conselleria de Medio Ambiente: recogida de residuos de la DANA, 40,8 M€, declarada y adjudicada en enero de 2026, 14 meses después. [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=lnCciSjm%2B5s7%2B9FIQYNjeQ%3D%3D)
- Transporte de viajeros por emergencia: 63 alertas que suman 74,1 M€, sobre todo concesiones caducadas (54 marcadas como emergencia impropia). Entre ellas:
  - CE-705 Alicante Metropolitano: 11,0 M€, 2024. [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=6G7%2Fa3mkLbHs%2BnLj3vAg5A%3D%3D)
  - CVV251 València Oest: 9,0 M€. [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=0pby8G88m70uf4aBO%2BvQlQ%3D%3D)
- Conselleria de Agricultura: fitosanitario contra el cotonet para «la campaña 2022», 3,6 M€. [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=DmXny9Yj5boSugstABGr5A%3D%3D)
- Conselleria de Agricultura: adecuación del río Magro en Utiel, 3,6 M€, con 6 ofertas, por emergencia 654 días después de la DANA. [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=%2Fnj1vPzP6NyHCIsjvJ3rhQ%3D%3D)
- Universitat de València: 54 contratos por emergencia (7,8 M€), casi todos de 2020-2021. Además de los de la COVID, hay sillas y mesas de aula, 1.764 ordenadores (804 k€), equipamiento de simulación (1,7 M€) y el TAU 2 (381 k€). A menudo el motivo es «única empresa licitadora (art. 168 LCSP)». [PLACSP (TAU 2)](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=m1zMSIS0eJlvYnTkQN0%2FZA%3D%3D)

## Errores y particularidades de los datos

1. **`sistema_contratacion_code` no llega a `contratos`.**
   - El parser lo guarda en las entradas (`ContractingSystemCode`: 1 = establece un acuerdo marco, 2 = establece un SDA, 3 = basado en acuerdo marco, 4 = basado en SDA), pero `warehouse/build.py` no lo copia.
   - En las alertas de oferta única hay 2.770 contratos basados en un acuerdo marco (499 M€) y 2.313 basados en un SDA (124 M€). PLACSP los publica con el procedimiento del acuerdo («Abierto») o como «Restringido».
   - El 91 % de las alertas «restringidas» (2.317 de 2.553) son contratos de un SDA.
   - Hay 2.638 entradas antiguas sin el código. En ellas solo queda el objeto («basado en», «AM 3/23CC», «central de compras»).
   - **Propuesta:** añadir la columna al almacén. Es el arreglo de mayor efecto y afecta también a las tasas de `alertas_organos`.
2. **Contratos basados en acuerdos marco de medicamentos publicados como negociado sin publicidad.**
   - Son 125 alertas y 984 M€: antivirales, esclerosis múltiple, enzimas y medicamentos huérfanos, anticuerpos…
   - Llevan el código de procedimiento 3 y el sistema 0. REGCON los registra como «basado en acuerdo marco».
   - Inflan el negociado sin publicidad de Sanidad.
3. **Doble cómputo.** 3.061 negociados (27 %) son emergencias y suman en los dos indicadores.
4. **Prórrogas y continuidades publicadas como licitaciones nuevas**, con la oferta única del contratista saliente: 220 en oferta única y 17 en negociado.
5. **El feed de menores lleva emergencias de todo tipo.**
   - Hay 632 contratos menores con tramitación de emergencia; el 40 % no menciona ninguna emergencia (tóner, cartelería, actuaciones).
   - A la vez, hay obras de emergencia de la DANA de la Demarcación de Carreteras del Estado de 14,6 M€ publicadas como «contrato menor».
6. **Nº de ofertas.**
   - Hay 30 resultados con «1 oferta» y ofertas mínima y máxima distintas.
   - REGCON da más de 1 licitador en 329 de los 2.753 contratos de oferta única enlazados (183 sin acuerdo marco ni SDA). Pero REGCON a veces copia en `num_licitadores` las empresas invitadas (24 = 24, 10 = 10), así que no sirve para corregir.
   - Hay importes de oferta registrados ×100, por la pérdida del separador decimal (Aigües d'Elx), e importes adjudicados que son un porcentaje de descuento (carburantes de Suma).
7. **Entradas duplicadas**: mismo órgano, objeto, importe y fecha de adjudicación con distinto id. Hay 26 en oferta única, 18 en negociado y 31 en emergencia. Ejemplo: la recogida de animales de Gandía de 2020.
8. **Fechas.** Hay adjudicaciones con año «0022» y contratos de 2009 publicados en 2026 que caen en el periodo por la fecha de publicación.

## Integración propuesta en `analysis/indicadores/contratos.py`

Las expresiones regulares están en el módulo de revisión (`RE_BASADO_AM`, `RE_SDA`, `RE_PRORROGA`, `RE_ARTISTICO`, `RE_EXCLUSIVIDAD`, `RE_LICENCIA`, `RE_DANA`, `RE_COVID`, `RE_MENCIONA_EMERGENCIA`, `RE_EMERGENCIA_CONTINUIDAD`, `RE_SERVICIO_RECURRENTE`). Las columnas marcadas con * habría que añadirlas a `contratos`:
- `sistema_contratacion_code`;
- `motivo_resultado`: `TenderResult/Description`, concatenado;
- `dana`, desde REGCON o el texto.

```sql
-- oferta_unica
WHERE feed = 'licitaciones' AND n_ofertas_max = 1
  AND procedimiento IN ('Abierto', 'Abierto simplificado', 'Restringido')
  AND coalesce(sistema_contratacion_code*, '') <> '3'                       -- OU1
  AND NOT (regexp_matches(coalesce(objeto, ''), RE_BASADO_AM, 'i')
           AND NOT regexp_matches(coalesce(objeto, ''), RE_SDA, 'i'))
  AND coalesce(tipo_contrato, '') NOT IN ('Patrimonial', 'Administrativo especial')  -- OU2
  AND NOT regexp_matches(coalesce(objeto, ''), RE_AL_ALZA_SQL, 'i')
  AND NOT regexp_matches(coalesce(objeto, ''), RE_PRORROGA, 'i')            -- OU3
  AND coalesce(cpv_principal, '') NOT LIKE '336%'                           -- OU4

-- negociado_sin_publicidad
WHERE procedimiento = 'Negociado sin publicidad'
  AND tramitacion_code IS DISTINCT FROM '3'                                 -- NSP1
  AND NOT regexp_matches(coalesce(objeto, ''), RE_BASADO_AM, 'i')           -- NSP2
  AND NOT regexp_matches(coalesce(objeto, ''), RE_ARTISTICO, 'i')           -- NSP3
  AND NOT (cpv_principal LIKE '92311%' OR cpv_principal LIKE '92312%' OR cpv_principal LIKE '9236%')
  AND NOT regexp_matches(coalesce(objeto, '') || ' ' || coalesce(motivo_resultado*, ''),
                         RE_EXCLUSIVIDAD, 'i')                              -- NSP4
  AND NOT regexp_matches(coalesce(objeto, ''), RE_LICENCIA, 'i')
  AND coalesce(cpv_principal, '') NOT LIKE '336%'
  AND NOT EXISTS (SELECT 1 FROM contratos p                                 -- NSP5
                  WHERE p.organo_id = c.organo_id AND p.feed = 'licitaciones'
                    AND p.procedimiento IN ('Abierto', 'Abierto simplificado', 'Restringido')
                    AND p.fecha_publicacion BETWEEN c.fecha_ref - 455 AND c.fecha_ref
                    AND p.importe_adjudicacion_sin_iva IS NULL   -- o resultado desierto
                    AND similitud(p.objeto, c.objeto) >= 0.6)

-- emergencia (se descartan; las de emergencia_impropia se mantienen siempre)
WHERE tramitacion_code = '3'
  AND NOT (NOT emergencia_impropia AND fecha_ref BETWEEN '2024-10-29' AND DATE '2024-10-29' + 180
           AND (dana* OR regexp_matches(objeto || motivo_resultado*, RE_DANA, 'i')
                OR codigo_ine IN (SELECT codigo_ine FROM municipios_dana)))  -- EM1
  AND NOT (NOT emergencia_impropia AND (fecha_ref BETWEEN '2020-03-14' AND '2020-06-21'
           OR (fecha_ref BETWEEN '2020-03-01' AND '2022-06-30'
               AND regexp_matches(objeto || motivo_resultado*, RE_COVID, 'i'))))  -- EM2
  AND NOT (feed = 'menores'
           AND NOT regexp_matches(objeto || motivo_resultado*, RE_MENCIONA_EMERGENCIA, 'i'))  -- EM3
```

Nuevos indicadores sugeridos:
- `emergencia_impropia`: `tramitacion_code = '3'` y `RE_EMERGENCIA_CONTINUIDAD` o `RE_SERVICIO_RECURRENTE`, o concesión de servicios. Peso alto.
- `emergencia_dana_tardia`: DANA adjudicada más de 180 días después del 29-10-2024.
- Separar la oferta única en un SDA (peso menor) de la oferta única en abierto.

## Limitaciones

- **Tamaño de las muestras.** Son 45 casos por indicador y 15 en cada residuo: los intervalos son anchos. Los 8 contratos de mayor importe entran con peso 1, así que las subcausas que solo aparecen entre ellos (basados en acuerdos marco de medicamentos, DANA tardía) se cuantifican con el censo automático, no con la proporción ponderada.
- **Clase `señal_plausible`.** Quiere decir que el patrón es real y nada en la entrada lo explica. No supone irregularidad. Muchas ofertas únicas son contratos pequeños sin interés comercial.
- **Sin acceso a PLACSP.** No se pudieron leer los pliegos ni las resoluciones, solo la entrada CODICE. Las exclusividades se juzgan por el objeto y el motivo de adjudicación. Las licitaciones previas «desiertas» incluyen las que no tienen adjudicación registrada, que pueden estar simplemente incompletas.
- **Reglas de texto.** Fallan cuando el objeto no nombra la causa: una DANA sin la palabra «DANA», un mantenimiento de software sin la palabra «aplicación». En el residuo de emergencia, 6 de los 10 legítimos son DANA o COVID que las reglas no reconocen. Los otros 4 son emergencias por otras causas, que ninguna regla descarta a propósito: la causa concreta solo se ve leyendo el caso.
- **Clasificación de órganos.** `tipo_organo` clasifica algunas universidades como «otros» y otras como Generalitat. Solo afecta a la estratificación.

## Integración (diciembre de 2026)

**Almacén** (`warehouse/build.py`):
- `contratos` guarda `sistema_contratacion_code` (16.771 contratos basados en un acuerdo marco o en un SDA), `motivo_resultado` (el `TenderResult/Description` de los resultados, concatenado) y `resultado_desierto` (algún resultado con código 3, 6 o 7).
- `organo_id` se rellena cuando falta (ver la integración de `revision_menores.md`): NSP5 busca la licitación previa por órgano sin perder los contratos antiguos.

**Indicadores** (`analysis/indicadores/contratos.py`; las expresiones regulares, adaptadas a RE2, están en `analysis/indicadores/reglas.py`):
- `oferta_unica`: OU1–OU4. La regla de prórrogas reconoce también «Prórroga» con tilde aguda (el patrón de la revisión solo admitía «o» y «ò») y se aplica además al motivo de adjudicación; OU4 mira todos los CPV, no solo el principal. La oferta única en un SDA (`sistema_contratacion_code = '4'` o «sistema dinámico» en el objeto) pasa al subindicador **`oferta_unica_sda`**, con peso 0,5.
- `negociado_sin_publicidad`: NSP1–NSP5. NSP2 usa también REGCON (procedimiento «acuerdo marco» o «sistema dinámico», enlazado por la URL). NSP5 busca en SQL la licitación del mismo órgano de los 455 días anteriores, desierta o sin adjudicar, con 3 palabras de 4 o más letras en común que cubran el 60 % del objeto más corto. Las opcionales NSP6–NSP8 no se aplican.
- `emergencia`: EM1–EM3; EM1 y EM2 no descartan la emergencia impropia. EM4 (opcional) no se aplica. Subindicadores nuevos: **`emergencia_impropia`** (peso 1,0) y **`emergencia_dana_tardia`** (peso 0,8). La marca DANA combina el texto del objeto y del motivo, REGCON y la lista oficial de municipios afectados.
- `alertas_organos`, `analysis/comparacion.py` y `analysis/politica.py` excluyen los contratos basados en acuerdos marco o SDA de las tasas de oferta única.

**Efecto real** (almacén reconstruido el 11-12-2026):

| Indicador | Antes | Después | Importe antes | Importe después |
|---|---:|---:|---:|---:|
| `oferta_unica` | 26.180 | **18.534** | 5.890 M€ | 4.262 M€ |
| `oferta_unica_sda` (nuevo, 0,5) | — | 2.319 | — | 124 M€ |
| `negociado_sin_publicidad` | 11.453 | **2.640** | 3.875 M€ | 427 M€ |
| `emergencia` | 4.117 | **1.356** | 1.918 M€ | 584 M€ |
| `emergencia_impropia` (nuevo, 1,0) | — | 248 | — | 181 M€ |
| `emergencia_dana_tardia` (nuevo, 0,8) | — | 108 | — | 102 M€ |

Las cifras cuadran con las de la revisión: oferta única con y sin SDA suma 20.853 frente a 21.814 previstas (la diferencia es la prórroga con tilde y los CPV secundarios), negociado 2.640 frente a 2.717, emergencia 1.356 frente a 1.360 y emergencia impropia 248 frente a 248. La DANA tardía sube de 77 a 108 porque más contratos tienen ahora municipio (ver el ámbito corregido en `revision_menores.md`).

### Matices (diciembre de 2026)

NSP6–NSP8 y EM4 no excluyen alertas, pero el portal las muestra como matiz («A tener en cuenta») en el listado de contratos con alertas (tabla `matices_contratos`): NSP6 patrimonial, arrendamiento o al alza (306), NSP7 motivo técnico o exclusividad (18), NSP8 objeto que parece una prórroga (28) y EM4 emergencia con licitación de 3 o más ofertas (32).
