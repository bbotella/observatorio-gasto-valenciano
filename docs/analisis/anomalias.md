# Indicadores de precio y anomalías estadísticas

- **Código:** `analysis/indicadores/contratos.py` (dos indicadores nuevos) y `analysis/anomalias.py`.
- **Tablas:** `alertas_contratos`, `benford_organos`, `anomalias_contratos`.
- **Portal:** Indicadores de riesgo → «Anomalías estadísticas».

## Indicadores de precio (en las alertas de cada contrato)

| Indicador | Qué detecta | Contratos | Peso |
|---|---|---|---|
| `adjudicacion_sobre_presupuesto` | Licitación adjudicada por encima de su presupuesto base. Las ofertas que lo superan deben rechazarse (RGLCAP art. 84). | 58 (antes 814) | 0,8 |
| `oferta_sin_baja` | Licitación abierta o restringida con varias ofertas adjudicada exactamente al presupuesto, sin ninguna rebaja: es una señal de colusión según la OCDE. | 2.308 (antes 5.370) | 0,2 |
| `oferta_sin_baja_ofertas_encima` | Adjudicada al presupuesto y las demás ofertas por encima (patrón de ofertas de acompañamiento). | 29 | 0,6 |
| `oferta_sin_baja_unica_admitida` | Única oferta admitida, por el importe del presupuesto. | 58 | 0,6 |

**Descartes en `adjudicacion_sobre_presupuesto`**, para no contar errores de la fuente:
- importes ×1,21 o ×1,10, porque probablemente incluyen el IVA (116 contratos);
- importes dentro del valor estimado, que incluye prórrogas y modificados (773);
- contratos con lotes;
- errores de un cero de más (×9,5 o más: un contrato de Enguera de 438 M€ con un presupuesto de 43,8 M€ se colaba con ×10 exacto).

Tras la revisión manual de 100 casos (`docs/analisis/revision_sobre_presupuesto.md`), unos 95 % eran artefactos: licitaciones «al alza» (bares, concesiones, enajenaciones), resultados duplicados (adjudicado y formalizado contados dos veces) e IVA mal registrado. Se añadieron reglas para descartarlos y quedan 58 contratos para revisión humana (56 antes de las correcciones del almacén de diciembre de 2026).

**`oferta_sin_baja` también ocurre** cuando el precio lo fija la Administración y se compite solo en calidad. La revisión de `docs/analisis/revision_ejecucion.md` lo confirmó: se descartan el precio fijado (todas las ofertas en el presupuesto), los contratos basados en acuerdos marco o SDA, los que registran ofertas más bajas (el importe registrado no es la oferta), los que quedan fuera de la LCSP y los adjudicados por mejoras. Lo que queda, sin datos de las ofertas en su mayoría, pesa 0,2; los dos patrones concretos tienen indicador propio.

## Ley de Benford por órgano (`benford_organos`)

**Método:**
- Se usan las dos primeras cifras de los importes de adjudicación de las licitaciones (sin menores), en órganos con al menos 300.
- La medida es la desviación media absoluta (MAD) respecto a Benford.
- Los umbrales de Nigrini están pensados para miles de datos: con unos cientos, el azar ya los supera, y los 55 órganos salían «no conformes». Por eso se calcula un **p-valor por simulación** (2.000 muestras de Benford del mismo tamaño) y se marca solo p < 0,001.

**Resultado:** 9 de 71 órganos se desvían más de lo explicable por azar (eran 8 de 55 antes de las correcciones del almacén de diciembre de 2026: al rellenar `organo_id` en los contratos sin id de plataforma, más órganos llegan a 300 licitaciones). Entre ellos están el Consorcio de Museos de la Comunitat, donde abundan los importes que empiezan por 30 y 40, PIMESA (Elche), el Departamento de Salud de Alicante y varios ayuntamientos.

**Es una señal débil.** Tarifas, precios unitarios o importes redondos rompen Benford sin que haya manipulación.

## Contratos atípicos (`anomalias_contratos`)

**Método:**
- Un bosque de aislamiento (scikit-learn) analiza por separado cada tipo de contrato (obras, servicios, suministros).
- Variables: log del importe, rebaja sobre el presupuesto, número de ofertas, plazo de presentación, modificaciones, lotes, negociado y urgente o emergencia.
- Se marca el 1 % más atípico de cada tipo.
- Se conservan solo los contratos con algún rasgo extremo en la **dirección de riesgo**, con puntuación z robusta > 3: importe muy alto, sin rebaja o por encima del presupuesto, plazo muy corto, muchas modificaciones, negociado o urgente. Un plazo largo o muchas ofertas son raros pero no preocupantes.

**Resultado:** 664 contratos (141 obras, 311 servicios y 212 suministros), con el motivo de cada uno. Eran 677 antes de las correcciones del almacén de diciembre de 2026 (modificaciones sin duplicados, fecha del primer anuncio de licitación).

Que un contrato sea atípico no lo hace irregular: las grandes infraestructuras y los suministros centralizados lo son por naturaleza.
