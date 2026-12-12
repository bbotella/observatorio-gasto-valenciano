# Revisión de los indicadores de contratos menores

- **Indicadores:** `fraccionamiento`, `menor_cerca_umbral` y `menor_supera_umbral` (`analysis/indicadores/contratos.py`), y la tabla `fraccionamiento_vinculadas` (`analysis/redes.py`).
- **Código:** `analysis/revision_menores.py`. Se ejecuta con `uv run python -m analysis.revision_menores`.
- **Salida:** `data/raw/revisiones/menores_muestra.csv`, fuera de git. Contiene los 180 casos revisados, con su estrato, peso, clase, causa, nota, rasgos y las reglas que los descartan.
- **Tests:** `tests/test_revision_menores.py`.

## Resumen

| Indicador | Alertas | Señal plausible | Legítimo | Artefacto | Tras las reglas básicas | Tras todas las reglas |
|---|---:|---:|---:|---:|---:|---:|
| `fraccionamiento` | 85.657 contratos (86.747 filas) | **32 %** (19–48) | 49 % | 12 % | 55.463 (51 % señal) | 15.872 (55 % señal) |
| `menor_cerca_umbral` | 23.724 | 65 % (48–79)* | 35 % | 0 % | 21.271 | 11.917 (100 % señal*) |
| `menor_supera_umbral` | 1.898 | 36 % (22–53) | 52 % | 6 %** | 788 (90 % señal) | 507 |
| `fraccionamiento_vinculadas` | 909 contratos (911 filas) | 40 % (25–57) | 57 % | 0 % | 549 (50 % señal) | 236 (93 % señal) |

Los intervalos son IC 95 % de Wilson sobre el tamaño efectivo de la muestra.

\* En `menor_cerca_umbral`, «señal» significa que el contrato tiene al lado otros menores del mismo órgano al mismo adjudicatario, o con el mismo objeto, que juntos superan el umbral. Un importe cercano al límite, por sí solo, es legal. Esas señales se solapan casi por completo con el indicador de fraccionamiento.

\*\* En `menor_supera_umbral` los artefactos son pocos en número, pero suman casi todo el importe. Hay 25 «menores» de más de 10 veces el umbral que no son emergencias: suman 105,5 M€ y casi todos son errores de magnitud. Las emergencias, por su parte, suman 112 M€ de los 252 M€ del indicador.

Hallazgos principales:

1. **Error del almacén: el órgano NULL.** Los 87.052 menores publicados hasta octubre de 2021 (17 % del total) no traen el id de plataforma del órgano.
   - **En `fraccionamiento`:** el indicador agrupa por `organo_id` y junta todos esos NULL en un único «órgano». Eso fabrica **11.075 alertas** (13 %).
   - **En `alertas_organos`:** el error es aún mayor. Una sola fila con `organo_id` NULL acumula 115.145 contratos de la línea base, el 39 % del periodo. Esa fila aparece con el nombre de un órgano cualquiera («Junta de Gobierno del Ajuntament de Calp»).
2. **La DA 54.ª de la LCSP explica una cuarta parte de las alertas de fraccionamiento y la mitad de las de `supera`.**
   - Para universidades, fundaciones de investigación biomédica, OPI y centros del SNS (departamentos de salud y hospitales), el umbral de suministros y servicios es de **50.000 €**, no de 15.000 €.
   - Rige desde el 9-2-2019, con la redacción del RDL 3/2019.
3. **El patrón «mismo adjudicatario y tipo en 12 meses» no distingue el fraccionamiento de la relación habitual con un proveedor.** En la muestra:
   - un tercio de las alertas son compras de objetos distintos (obras en emplazamientos distintos, actividades distintas, viajes);
   - un 20 % son necesidades recurrentes del mismo tipo (sonido para fiestas, uniformes, reparaciones). Son una señal débil: un fallo de planificación más que un fraccionamiento.

   Las señales fuertes son otra cosa:
   - el mismo proyecto o servicio partido en días o semanas;
   - series de contratos al 93–99 % del umbral.

   Una regla de **fraccionamiento concentrado** las conserva y deja el indicador en 15.872 alertas.
4. **Señales más claras (detalle más abajo):**
   - obras de los departamentos de salud de **Requena** y **Alcoy** repartidas entre empresas con administradores comunes, al borde de los 40.000 €;
   - **siete obras de 37.000–39.600 €** en un año a la misma constructora (Demarcación de Carreteras del Estado);
   - **equipamiento del Hospital Marina Baixa** comprado en lotes de 14.720–14.995 €.

## Método

### Universo y muestra

**Universo:** las alertas de `alertas_contratos` de cada indicador, una por contrato. En `fraccionamiento` hay una fila por contrato y adjudicatario; se conserva la de mayor acumulado. En las vinculadas, las filas de `fraccionamiento_vinculadas`, una por fuente (PLACSP o REGCON) y contrato.

**Muestra estratificada reproducible** (semilla `20261211` + nº de indicador; `numpy.random.default_rng`):

| Indicador | n | Con certeza | Estratos |
|---|---:|---|---|
| `fraccionamiento` | 50 | 5 de mayor acumulado | tipo de órgano × periodo (línea base / estudio desde 1-7-2023) × acumulado (sobre/bajo la mediana) |
| `menor_cerca_umbral` | 45 | 3 de mayor importe | tipo de órgano × obras / servicios y suministros × periodo |
| `menor_supera_umbral` | 45 | 8 de mayor importe | tipo de órgano × importe/umbral (< 1,21; 1,21–2; ≥ 2) |
| `fraccionamiento_vinculadas` | 40 | 4 de mayor acumulado | tipo de órgano × periodo × acumulado |

**Tipo de órgano.** Hay cuatro, según el nombre y la jerarquía del órgano: `ciencia_sanidad`, `ayuntamiento`, `generalitat` y `otros`. El patrón de `ciencia_sanidad` mete por error en ese estrato las direcciones territoriales de «Educación, Investigación, Cultura y Deporte». Esto no sesga las estimaciones, porque los pesos son los del estrato realmente usado. Las reglas usan un patrón más estricto (`RE_AGENTE_CIENCIA`).

**Pesos y estimación.** Cada caso pesa el tamaño de su estrato dividido por los casos muestreados en él. Las proporciones son ponderadas. Los intervalos son de Wilson sobre el tamaño efectivo de Kish: 37, 34, 31 y 32 según el indicador.

### Revisión de cada caso

Para cada caso se revisaron tres fuentes:
- **La entrada completa de PLACSP:** todas sus versiones en `data/raw/placsp/cv/menores`, con presupuesto e importe con y sin IVA, resultados, duración, tramitación y expediente.
- **En `fraccionamiento`, la ventana de 12 meses del indicador**, con los mismos criterios de agrupación (incluido el órgano NULL). Se miró la similitud de los objetos (Jaccard de palabras significativas).
- **En las vinculadas, los menores del grupo de empresas** en ese órgano, tipo y ventana. Se contaron los administradores compartidos y sus cargos, sin sacar sus nombres.

En `cerca` y `supera` se buscaron además los menores «hermanos»: los del mismo órgano en ±12 meses con objeto similar (Jaccard ≥ 0,5) o al mismo adjudicatario.

**Clases:**
- **`señal_plausible`:** el patrón es real y no tiene explicación normal: el mismo proyecto partido, una serie al borde del umbral o una necesidad recurrente sin contrato. En `supera`, un menor que supera de verdad el umbral.
- **`legitimo_explicable`:** el patrón es real pero explicable: DA 54.ª, emergencia, umbral del TRLCSP, objetos distintos, plan de medios o contrato aislado.
- **`artefacto_datos`:** error de la fuente o del almacén.
- **`indeterminado`.**

La clasificación de cada caso, con su causa y su nota, está en `ETIQUETAS` dentro del módulo.

### Marco legal usado

Los textos son los del corpus `data/raw/legal/BOE-A-2017-12902.jsonl`, consolidado a 4-12-2026.

- **Umbral (art. 118.1 LCSP):** valor estimado *inferior* a 40.000 € en obras y a 15.000 € en suministros y servicios, sin IVA (art. 101.1). Antes del 9-3-2018 regía el TRLCSP: 50.000 y 18.000 €.
- **Acumulado por contratista (art. 118.3, redacción original):** obligaba a comprobar que el contratista no había suscrito más menores que, individual o conjuntamente, superaran el umbral. El RDL 3/2020 (6-2-2020) suprimió esa comprobación. Desde entonces solo se exige justificar que no se altera el objeto (art. 118.2 y 99.2). **El indicador por adjudicatario es, por tanto, más estricto que la ley vigente.**
- **DA 54.ª:** suministros y servicios de hasta 50.000 € de los agentes públicos de ciencia, salvo servicios generales y de infraestructura.
  - **Agentes:** universidades públicas, OPI, fundaciones de investigación biomédica y centros, instituciones y consorcios del SNS.
  - **Vigencia:** la añadió la Ley 6/2018 (5-7-2018). La redacción vigente es del RDL 3/2019 (9-2-2019) y es la fecha que se usa.
- **Suministros periódicos (art. 101.10):** su valor estimado es el de los contratos sucesivos similares de 12 meses. Para energía, combustible o consumibles, el acumulado anual es la regla legal: si supera el umbral, es una **señal**, no una excepción. En la muestra solo aparecen dos casos: la energía de Millena, por 31.555 €, y la electricidad de la Conselleria de Economía, por 14.999 €. En el total hay 1.183 alertas de fraccionamiento con objeto de este tipo (energía, combustible, telefonía, correos).

## `fraccionamiento`

### Clases y causas (muestra de 50, extrapolada a 85.657)

| Clase | n | % ponderado | IC 95 % | Estimado |
|---|---:|---:|---|---:|
| `señal_plausible` | 16 | 31,6 % | 19,0–47,6 % | 27.000 (16.300–40.800) |
| `legitimo_explicable` | 19 | 49,2 % | 34,0–64,5 % | 42.100 (29.100–55.300) |
| `artefacto_datos` | 12 | 11,9 % | 4,9–25,9 % | 10.200 (4.200–22.200) |
| `indeterminado` | 3 | 7,4 % | 2,4–20,3 % | 6.300 |

| Causa | n | % ponderado |
|---|---:|---:|
| `objetos_distintos` (legítimo) | 13 | 32,5 % |
| `da54_ciencia` (legítimo) | 8 | 23,1 % |
| `recurrente_mismo_tipo` (señal débil) | 10 | 20,0 % |
| `organo_nulo` (artefacto) | 9 | 11,9 % |
| `mismo_proyecto` (señal) | 4 | 7,7 % |
| `compra_recurrente` (señal: sanidad > 50.000) | 1 | 3,2 % |
| `magnitud` (artefacto, estrato de los mayores) | 3 | 0 % |
| `serie_al_umbral` (señal) | 1 | 0,7 % |
| `sector_especial` (indeterminado: Aena) | 1 | 1,0 % |

### Ejemplos

| Causa | Órgano | Patrón |
|---|---|---|
| `organo_nulo` | DG de Calidad y Educación Ambiental | La ventana junta anuncios en Levante-EMV de **19 órganos** distintos. |
| `organo_nulo` | Ayto. de Mislata | Uniformidad policial de diez ayuntamientos. A Mislata solo le corresponden 4.060 €. |
| `magnitud` | Ayto. de Cullera | Un menor de pavimento de 28.876.873,55 € dispara las alertas de las obras siguientes de la misma empresa. |
| `da54_ciencia` | Dpto. de Salud de Alcoy | Pedidos de un mismo fármaco (1.094,04 € cada uno) que suman 38.179 €, por debajo de los 50.000 de la DA 54.ª. |
| `objetos_distintos` | Ayto. de Monóvar | Nueve obras pequeñas distintas (nichos, aula prefabricada, sifón, caseta, patio) a un constructor local. |
| `recurrente_mismo_tipo` | Diputación de Alicante | 31 reparaciones de electrodomésticos industriales del Hogar Provincial en un año: mantenimiento sin contrato. |
| `mismo_proyecto` | Ayto. de Aras de los Olmos | Dirección de obra (8.250 €) y dirección de ejecución + coordinación de seguridad (11.850 €) del mismo edificio, al mismo técnico, con 8 días de diferencia. |
| `serie_al_umbral` | Demarcación de Carreteras del Estado | Siete obras de firme en un año, entre 37.044 y 39.601 € cada una (267.197 € en total). |

### Reglas propuestas (aplicadas en orden; cada una recalcula el indicador)

| Regla | Qué hace | Quita en el total | Quedan | Muestra: señal / legít. / artef. / indet. quitados |
|---|---|---:|---:|---|
| F1_organo | `PARTITION BY coalesce(organo_id, 'dir3:'‖organo_dir3, 'nom:'‖lower(strip_accents(organo_nombre)))` | 11.075 | 74.582 | 0 / 0 / 9 / 0 |
| F2_grandes | Sacar de la ventana los contratos con `importe >= umbral`: ya los cubre `supera` y arrastran los errores de magnitud | 1.306 | 73.276 | 0 / 1 / 3 / 0 |
| F3_duplicados | Quitar republicaciones: mismo órgano, adjudicatario, importe y fecha, y expediente igual o con sufijo. Se conserva la versión más reciente | 75 | 73.201 | 0 / 0 / 0 / 0 |
| F4_emergencias | Quitar `tramitacion_code = '3'` y objetos de emergencia o DANA (sin planes de autoprotección ni alumbrado de emergencia) | 1.128 | 72.073 | 0 / 0 / 0 / 0 |
| F5_umbral_fecha | Umbral de 18.000 / 50.000 € si `fecha_ref < 2018-03-09` | 22 | 72.051 | 0 / 0 / 0 / 0 |
| F6_da54 | Umbral de 50.000 € para suministros y servicios de agentes de ciencia o SNS desde el 9-2-2019, salvo servicios generales (limpieza, mantenimiento, obras, proyectos…) | 16.588 | **55.463** | 0 / 8 / 0 / 0 |
| F7_concentrado (opcional) | Solo alerta si el contrato completa alguna de estas condiciones: (a) ≥ 2 menores en 30 días que suman el umbral; (b) ≥ 2 menores de al menos el 80 % del umbral en 12 meses; o (c) menores de objeto similar (Jaccard ≥ 0,5) que suman el umbral en 12 meses | 39.591 | **15.872** | 9 / 8 / 0 / 0 |

**Reglas básicas (F1–F6).**
- Quitan el 35 % de las alertas sin perder ninguna señal de la muestra.
- Quitan los 12 artefactos y 9 casos legítimos.
- Composición ponderada de lo que queda: 51 % señal, 37 % legítimo, 12 % indeterminado.

**Regla F7 (opcional).** Deja 15.872 alertas, con un 55 % de señal. Las nueve señales que pierde en la muestra son de dos tipos:
- **Recurrentes débiles:** pedidos sucesivos de merchandising, sonido, cursos, repuestos o reparaciones.
- **Bicorp:** el reparto de caminos rurales sí lo detecta, pero en otra alerta. El contrato del 28-8-2024 completa los 53.174 € en dos días.

Propuesta: separar el indicador en dos.
- **`fraccionamiento`:** con F1–F7. Es la señal fuerte, contrato a contrato.
- **`menores_recurrentes`:** con F1–F6. Es una medida por órgano y proveedor, más útil para ver falta de planificación que para alertar contrato a contrato.

## `menor_cerca_umbral`

| Clase | n | % ponderado | IC 95 % | Estimado |
|---|---:|---:|---|---:|
| `señal_plausible` | 29 | 65,3 % | 48,4–79,1 % | 15.500 (11.500–18.800) |
| `legitimo_explicable` | 16 | 34,7 % | 20,9–51,6 % | 8.200 (5.000–12.200) |

**Causas:**
- `acompañado`: 48 %. El mismo adjudicatario suma el umbral en ±12 meses.
- `aislado`: 29 %.
- `fraccion_temporal`: 15 %. El objeto es un tramo de un servicio continuo: «durante 3 meses», «ejercicio 2022», un periodo de 40 días.
- `da54_ciencia`: 6 %.
- `recurrente_mismo_tipo`: 3 %.

No se encontraron artefactos.

**IVA.** En 1.064 alertas (4,5 %) el presupuesto con IVA es igual al presupuesto sin IVA. Si en ellas el importe llevara el IVA, el importe real sin IVA quedaría entre 11.200 y 12.400 € y no estaría cerca del umbral. En la muestra no apareció ningún caso así.

| Regla | Qué hace | Quita | Quedan | Muestra: señal / legít. quitados |
|---|---|---:|---:|---|
| C1_emergencia | Emergencias, con el mismo patrón que F4 | 467 | 23.257 | 0 / 0 |
| C2_pre_lcsp | `fecha_ref < 2018-03-09`: con el umbral de 18.000 / 50.000 € no están cerca | 16 | 23.241 | 0 / 0 |
| C3_da54 | Agentes de ciencia o SNS desde el 9-2-2019 (suministros y servicios no generales): el umbral es 50.000 € | 1.970 | **21.271** | 1 / 3 |
| C4_aislado (opcional) | Exigir compañía: el mismo adjudicatario o un objeto similar suman el umbral en ±12 meses, o el objeto indica un tramo temporal | 9.354 | **11.917** | 0 / 13 |

- **Coste de C3:** pierde una señal. Son ópticas del Departamento de Salud Arnau-Llíria, de 14.995 €, de un proveedor que suma 59.475 € en el año, por encima incluso de la DA 54.ª.
- **Efecto de C4:** convierte el indicador en «menor al borde del umbral con indicios de fraccionamiento». Lo que queda en la muestra es todo señal, pero se solapa con `fraccionamiento`. Si no se aplica C4, el indicador debería pesar poco: un importe a 1 € del umbral es legal.

### C4b: reparto entre empresas (diciembre de 2026)

Una revisión a fondo de 30 aislados (`analysis/revision_pesos/12_revision_c4_aislados.py`, `docs/analisis/revision_pesos_fable.md`) encontró 13 señales:
- reparto entre empresas: 5;
- puente hasta un contrato licitado: 2;
- encadenamiento anual: 2;
- otras: 4.

C4 no las ve porque solo mira al mismo adjudicatario y al mismo órgano, y compara palabras idénticas. Ampliar la ventana a la administración y a 24 meses no las separaba (4 de 9 frente a 9 de 21).

**Regla C4b** (`reparto` en `analysis/indicadores/contratos.py`; exploración en `analysis/revision_pesos/14_c4b_reparto.py`). Un aislado tiene reparto si cumple todo esto:
- hay menores de **otras empresas** en la misma administración y el mismo tipo de contrato, en ±12 meses;
- su objeto es parecido: coseno TF-IDF de n-gramas de 4 y 5 caracteres ≥ 0,3, que tolera plurales, flexiones y castellano o valenciano;
- juntos suman al menos el importe del aislado.

| Umbral de similitud | Importe que deben sumar los parecidos | Con reparto: señales | Sin reparto: señales |
|---|---|---|---|
| 0,25 | > 0 | 11 de 24 | 2 de 6 |
| 0,3 | > 0 | 11 de 23 | 2 de 7 |
| 0,3 | ≥ ½ del importe | 11 de 19 | 2 de 11 |
| **0,3** | **≥ el importe** | **11 de 17** | **2 de 13** |
| 0,35 | ≥ el importe | 9 de 14 | 4 de 16 |

La separación es estable alrededor del punto elegido, pero el umbral se eligió con la misma muestra.

**Contraste externo con los contratos de la Sindicatura** (`analysis/validacion_contratos.py`). Un 7 de 11 aislados emparejados tienen reparto. Ninguno de ellos tiene una incidencia objetivo (fraccionamiento, procedimiento inadecuado, emergencia injustificada o concurrencia). Los 4 aislados sin reparto sí la tienen. Los números son pequeños y la Sindicatura no busca el reparto entre empresas, pero el contraste va en sentido contrario y no confirma la regla.

**Decisión.** `menor_cerca_umbral_reparto` se publica como subindicador **informativo** (peso 0). Los pesos del menor cerca del umbral no cambian:
- aislado: 0,4;
- acompañado: 0,75.

Se revisará cuando haya más etiquetas. Con todo el almacén, de los 21.422 menores cerca del umbral:
- 11.073 están acompañados;
- 3.577 son aislados con reparto;
- 6.309 son aislados sin reparto; estos llevan el matiz C4.

Los dos casos de puente hasta un contrato licitado no se detectan: la similitud con las licitaciones no separa (2 de 6).

## `menor_supera_umbral`

| Clase | n | % ponderado | IC 95 % | Estimado |
|---|---:|---:|---|---:|
| `señal_plausible` | 16 | 36,0 % | 21,6–53,4 % | 683 (410–1.014) |
| `legitimo_explicable` | 21 | 51,5 % | 34,9–67,9 % | 978 (662–1.288) |
| `artefacto_datos` | 6 | 6,1 % | 1,7–20,1 % | 116 |
| `indeterminado` | 2 | 6,4 % | 1,8–20,5 % | 121 |

**Causas:**
- `da54_ciencia`: 48 %, el estimado es de 906 alertas.
- `supera` (señal): 18 %.
- `igual_umbral` (señal mínima): 15 %. Son importes de 15.000,00 € justos.
- `iva`: 3 %.
- `pre_lcsp`: 3 %.
- `emergencia`, `magnitud`, `tipo_erroneo`, `tipo_dudoso`, `suministro_periodico`: el resto.

| Regla | SQL / condición | Quita | Quedan | Muestra quitados |
|---|---|---:|---:|---|
| S1_emergencia | `tramitacion_code = '3'` u objeto de emergencia o DANA | 147 | 1.751 | 5 legítimos |
| S2_magnitud | `importe >= 10 * umbral` y no es emergencia: a una lista de calidad de datos | 25 | 1.726 | 4 artefactos |
| S3_iva | `importe <= umbral * 1.21` y una de estas dos: (a) `importe > presupuesto_sin_iva * 1.05` y `importe <= presupuesto_con_iva * 1.005`; o (b) importe con IVA = importe sin IVA con presupuesto con IVA desglosado | 41 | 1.685 | 1 artefacto |
| S4_tipo_obra | No es obras, el objeto empieza por «obra(s)» y `importe < 40000` | 23 | 1.662 | 1 artefacto |
| S5_pre_lcsp | `fecha_ref < 2018-03-09` e importe bajo el umbral del TRLCSP | 50 | 1.612 | 2 legítimos |
| S6_da54 | Agente de ciencia o SNS, suministro o servicio no general, desde el 9-2-2019, `importe <= 50000` | 824 | **788** | 12 legítimos y 1 indeterminado |
| S7_igual_umbral (opcional) | `importe = umbral`: infracción formal de 0 €, mejor como alerta de peso mínimo | 281 | **507** | 5 señales mínimas |

**Reglas básicas (S1–S6).**
- Quitan el 58 % de las alertas sin perder ninguna señal.
- Lo que queda es en un 90 % señal.

**Cautela sobre el IVA.** Quedan 87 alertas (4,6 %) cuyo presupuesto no desglosa el IVA y cuyo importe es menor que umbral × 1,21. Si el importe llevara IVA, no superarían el umbral. Es la cota superior de este error.

**Consorcio Espacial Valenciano.** Sus dos casos se dejaron como legítimos con confianza baja: previsiblemente es un agente de ciencia. El patrón de las reglas no lo incluye.

## `fraccionamiento_vinculadas`

| Clase | n | % ponderado | IC 95 % | Estimado |
|---|---:|---:|---|---:|
| `señal_plausible` | 20 | 39,9 % | 24,9–57,1 % | 363 (227–519) |
| `legitimo_explicable` | 18 | 56,7 % | 39,7–72,2 % | 515 (361–656) |
| `indeterminado` | 2 | 3,4 % | 0,6–16,2 % | 31 |

**Causas:**
- `objetos_distintos`: 31 %.
- `da54_ciencia`: 18 %.
- `recurrente_mismo_tipo`: 14 %.
- `medios_distintos`: 11 %. Es publicidad en cabeceras distintas de un mismo grupo editorial (Prensa Ibérica, Mediterráneo y Prime TV), un plan de medios normal.
- `grupo_obras_umbral`: 8 %.
- `mismo_proyecto`: 6 %.
- `compra_recurrente`: 8 %.
- `serie_al_umbral`: 4 %.

**Calidad de los vínculos.** En los 40 casos el vínculo era un administrador o consejero compartido. Casi siempre las empresas eran de la misma actividad; la excepción es un grupo de medios y una empresa de mantenimiento en Vila-real. No se vio ningún vínculo por homónimo evidente.

| Regla | Qué hace | Quita | Quedan | Muestra quitados |
|---|---|---:|---:|---|
| V1_duplicado_fuentes | Quitar la alerta de REGCON si hay una de PLACSP con el mismo grupo, tipo, fecha e importe redondeado: es el mismo contrato en las dos fuentes | 125 | 784 | 3 señales, 1 legítimo y 1 indeterminado, todos con su alerta gemela de PLACSP |
| V2_da54 | Agente de ciencia o SNS desde el 9-2-2019, sin obras ni servicios generales, acumulado del grupo ≤ 50.000 € | 232 | 552 | 7 legítimos |
| V3_emergencia | Emergencias | 3 | **549** | — |
| V4_concentrado (opcional) | Mismo criterio que F7, sobre los contratos del grupo | 313 | **236** | 5 señales recurrentes débiles, 9 legítimos y 1 indeterminado |

## Señales plausibles más claras

Son para revisión humana: se nombran empresas, nunca personas físicas.

| Órgano | Objeto / patrón | Importe | Enlace |
|---|---|---:|---|
| Departamento de Salud de Requena | Obras en el hospital y en los centros de salud. Se reparten entre ACERTA SOLUCIONES, GLOVAL FACILITY SERVICES, PLENA INSTALSER y ESPAMAR FACILITY MANAGEMENT, que tienen administradores únicos comunes. Casi todas entre 32.000 y 39.800 € (umbral: 40.000) | 142.000–244.000 € por ventana de 12 meses (2022–2026) | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=vbv4sOBVY5u5HQrHoP3G5A%3D%3D), [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=Ner1inRLQfe5HQrHoP3G5A%3D%3D) |
| Departamento de Salud de Alcoy | Obras del hospital y de los centros de salud repartidas entre HUERTA MAYOR, CONSTRUCCIONES GASCO, ATASINC y ELADIO SILVESTRE (empresas vinculadas): 34.135, 39.295, 39.996, 39.776, 32.500… | 228.557 € (2021–2022) | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=oMEihFheVPPnSoTX3z%2F7wA%3D%3D) |
| Demarcación de Carreteras del Estado en la C. Valenciana | Siete obras de firme y contención a BECSA en un año, todas entre 37.044 y 39.601 €. En otra alerta de la misma Demarcación, el contratista suma 757.440 € en 19 obras en ±12 meses | 267.197 € | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=JB574qetRakkJPJS%2BPS9vg%3D%3D), [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=RlcdbxBrMl8uf4aBO%2BvQlQ%3D%3D) |
| Departamento de Salud de la Marina Baixa | Equipamiento del hospital (cama de partos, mesillas, ecógrafo, monitores) comprado en lotes de 14.720–14.995 € a MATCLINIC y SUMTECH HOSPITALARIA (vinculadas). Supera incluso los 50.000 € de la DA 54.ª | 102.055 € (2022) | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=9o2aa6kBJgymq21uxhbaVQ%3D%3D) |
| Societat Valenciana FIRA València | Limpieza en altura de la fachada (14.940 €) y del interior del foro (14.775 €), adjudicadas el mismo día a la misma empresa | 29.715 € | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=cJ5z7Zcp3GLmnwcj%2BxbdTg%3D%3D) |
| Corporació Valenciana de Mitjans de Comunicació | Asesoría fiscal de las inspecciones de IVA partida por ejercicios (14.500 € y 14.000 € en dos semanas) | 43.000 € en el año | [PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=wkY%2BFo0kAWb%2B3JAijKO%2Bkg%3D%3D) |

**Otros casos de la muestra:**
- **Diputación de Alicante:** mantenimiento de jardines de los parques arqueológicos repartido entre FORESMA y HERMISAN ([PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=Yk5yulbh3e9vYnTkQN0%2FZA%3D%3D)).
- **Ayto. de Bicorp:** caminos rurales partidos por parajes, 53.174 € en dos días ([PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=V8rftZWMEDI7%2B9FIQYNjeQ%3D%3D)).
- **Fundación Las Naves:** pantalla LED y escenario para la misma sala, a dos empresas con el mismo administrador ([PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=u4bgB8WfI9JJ8Trn0ZPzLw%3D%3D)). Además, menores de 20.000 a 65.800 € que superan el umbral, porque no es agente de ciencia ([PLACSP](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=m%2FQBrBNEKDgS7pcxhTeWOg%3D%3D)).
- **Ayto. de Vila-real:** diez «campañas» de publicidad de 3.000–6.000 € en seis semanas, repartidas entre un diario y una televisión del mismo grupo (66.845 €).

## Errores de datos encontrados

1. **`organo_id` NULL en todos los menores publicados hasta el 19-10-2021**, que son 87.052 (17 %).
   - **Causa:** el CODICE antiguo de PLACSP no trae `ID_PLATAFORMA` ni, a menudo, el NIF o la jerarquía. Sí trae el nombre y casi siempre el DIR3.
   - **Efectos en el almacén:**
     - `fraccionamiento` agrupa todos esos contratos en un solo órgano: 21.517 filas de alerta caen en esas particiones y 11.075 contratos tienen alertas espurias. La corrección es F1.
     - `alertas_organos` agrupa por `organo_id`: **una sola fila NULL reúne 115.145 contratos de la línea base** (el 39 % del periodo, con 87.052 menores) y aparece con el nombre de un órgano cualquiera. Todas las comparaciones por órgano entre la línea base y el estudio están afectadas.
     - `redes.py` ya lo corregía usando el nombre. Conviene usar `coalesce(organo_id, organo_dir3, nombre normalizado)` en `warehouse/build.py`, porque «Alcaldía» y «Alcaldia» del mismo ayuntamiento son el mismo órgano.
2. **El `ambito` de 82.817 contratos de ayuntamientos es `estatal_en_cv`:** 63.362 menores y 19.455 licitaciones. Las entradas sin jerarquía que se seleccionan por código postal (`cv_motivo = 'cp'`) se etiquetan como estatales aunque sean de un ayuntamiento. Otros 1.174 quedan como `autonomica`. Afecta a cualquier análisis por ámbito.
3. **Errores de magnitud.** 25 menores que no son de emergencia valen al menos 10 veces el umbral y suman 105,5 M€. Por ejemplo:
   - Cullera: 28,9 M€ en pavimento.
   - Catarroja: 28,6 M€ en mantenimiento informático.
   - Picanya: 12,1 M€ en riego.
   - Mislata: 11 M€ en bolsas.
   - Alginet: 1,5 M€ en 500 libretas.

   Inflan el importe de menores de esos órganos. Se proponen como lista de calidad de datos (S2) y fuera de las ventanas (F2).
4. **Republicaciones sin anular la original.** Son 106 menores (0,98 M€) publicados dos veces con ids distintos: mismo órgano, adjudicatario, importe y fecha, y el expediente con y sin sufijo, por ejemplo «CM 98/2022/521» y «CM 98/2022/521-2022-12597». A veces la primera publicación es la errónea y la segunda la corrige: en Catarroja, ×1.000 en la primera y el importe correcto en la segunda. El almacén deduplica por id, no por contrato.
5. **IVA.**
   - **Qué hay en la fuente:** el feed de menores trae los importes con y sin IVA, y los indicadores usan el importe sin IVA, como exige la ley. El cociente con/sin es 1,21 en el 78 %, 1,10 en el 7 % y 1,04 en el 3 %. En el 9,9 % es igual: exentos, o sin desglose.
   - **Error detectado:** hay adjudicaciones «sin IVA» que son el importe con IVA. En Alquerías del Niño Perdido, el presupuesto es de 12.710 € sin IVA y la adjudicación figura como 15.300 € «sin IVA». En `supera` hay unos 41 casos (S3).
   - **`valor_estimado`:** solo existe en el 41 % de los menores, y en el 5,7 % de ellos es igual al presupuesto *con* IVA. No sirve para aplicar el umbral.
6. **Filas duplicadas en `alertas_contratos`.**
   - `fraccionamiento` tiene una fila por contrato y adjudicatario: 86.747 filas para 85.657 contratos.
   - En 41 menores el mismo NIF aparece varias veces en `adjudicaciones`, y su importe se suma dos o más veces en la ventana.
   - Conviene una fila por contrato y `DISTINCT` en la unión con `adjudicaciones` (F3).
7. **Duplicados entre PLACSP y REGCON en `fraccionamiento_vinculadas`.** 125 alertas de REGCON (14 %) son el mismo contrato que una alerta de PLACSP. Las particiones por fuente evitan sumar dos veces, pero el portal muestra el contrato dos veces (V1).
8. **Emergencias en el feed de menores.** Las obras de emergencia de la DANA de la Demarcación de Carreteras (hasta 14,6 M€ cada una) y las de la COVID figuran con procedimiento «Contrato menor». Son 147 alertas de `supera` y 112 M€.

## Límites

- Las clases las asignó una sola persona a partir de la información publicada, sin acceso a los expedientes. Las fronteras son discutibles:
  - entre `recurrente_mismo_tipo` (señal débil) y `objetos_distintos` (legítimo);
  - en la aplicación de la DA 54.ª a compras asistenciales de los departamentos de salud. El texto vigente incluye los centros del SNS, pero el espíritu de la norma es la investigación.
- La similitud de objetos es léxica: con Jaccard ≥ 0,5, «mantenimiento de caminos» y «pistas forestales» no se reconocen como el mismo objeto.
- Aena y las autoridades portuarias contratan, en parte, con las reglas de los sectores especiales. Su umbral de menor puede venir de sus instrucciones internas, y no se ha verificado.

## Integración (diciembre de 2026)

**Almacén** (`warehouse/build.py`):
- **Órgano NULL (error 1).** `organo_id` se rellena en los 115.145 contratos sin id de plataforma (87.052 menores y 28.093 licitaciones) con el id del mismo órgano en otras entradas: por DIR3 y nombre normalizado (sin tildes ni mayúsculas); si no hay DIR3, por nombre; si el DIR3 es de un solo órgano, por DIR3. Así se rellenan 114.170; los 975 restantes reciben una clave sintética `dir3:…|nombre` o `nom:…`. El original queda en `organo_id_plataforma`. Todo lo que agrupa por órgano lo hereda: fraccionamiento (F1), `alertas_organos` (ya no hay una fila NULL con 115.145 contratos), la comparación línea base / estudio, Benford y redes.
- **Ámbito (error 2).** Las entradas atribuidas a la CV por código postal pasan a `local` si el NIF del órgano empieza por P, el DIR3 por L o el nombre es de entidad local, y a `autonomica` si son universidades. `estatal_en_cv` baja de 121.700 contratos (4.583 M€) a 17.421 (1.830 M€): quedan las autoridades portuarias, Aena, la Confederación del Júcar, la Seguridad Social, etc. `local` sube de 289.258 a 403.501.
- **Duplicados (error 6).** `adjudicaciones` tiene un adjudicatario por contrato y NIF (28 filas menos) y `alertas_contratos` una fila por contrato e indicador.

**Indicadores** (`analysis/indicadores/contratos.py`):
- El umbral de cada menor (`umbral_menor`) es el legal de su fecha y órgano: TRLCSP antes del 9-3-2018 (F5, S5, C2) y 50.000 € de la DA 54.ª para suministros y servicios no generales de los agentes de ciencia y del SNS desde el 9-2-2019 (F6, S6, C3, V2). Con el umbral legal, los menores DA 54.ª entre 45.000 y 50.000 € y los anteriores a la LCSP entre 16.200 y 18.000 € pasan a «cerca del umbral».
- `fraccionamiento`: F1–F6, con el SQL de la revisión; peso 0,5. F7 (opcional) se calcula como subindicador **`fraccionamiento_concentrado`** (peso 0,5: los contratos que cumplen ambos suman 1,0), con la misma función `concentrado` de la revisión. No se crea `menores_recurrentes`: el indicador básico cumple ese papel.
- `menor_cerca_umbral`: C1–C3; C4 (opcional) no se aplica y el peso baja de 0,4 a 0,3.
- `menor_supera_umbral`: S1–S6. S7 (importe igual al umbral) pasa al subindicador **`menor_igual_umbral`**, con peso 0,1.
- `fraccionamiento_vinculadas` (`analysis/redes.py`): V1–V3 (umbral legal, sin emergencias y sin la alerta de REGCON que repite una de PLACSP). V4 (opcional) no se aplica.

**Efecto real:**

| Indicador | Antes | Después | Importe antes | Importe después |
|---|---:|---:|---:|---:|
| `fraccionamiento` | 85.657 contratos (86.747 filas) | **59.760** | 564 M€ | 382 M€ |
| `fraccionamiento_concentrado` (nuevo) | — | 16.716 | — | 202 M€ |
| `menor_cerca_umbral` | 23.724 | **21.429** | 452 M€ | 420 M€ |
| `menor_supera_umbral` | 1.898 | **505** | 252 M€ | 16 M€ |
| `menor_igual_umbral` (nuevo, 0,1) | — | 287 | — | 4,6 M€ |
| `fraccionamiento_vinculadas` | 911 filas | **727** | | |

El fraccionamiento queda por encima de las 55.463 alertas previstas porque F1 no crea un «órgano» por cada DIR3 o nombre, sino que reúne los contratos antiguos con los recientes del mismo órgano: sus ventanas de 12 meses se llenan más. El SQL de la revisión, ejecutado sobre el almacén corregido, da exactamente las mismas 59.760 alertas. El concentrado (16.716 frente a 15.872) sube por la misma razón.

### Matices (diciembre de 2026)

C4 (menor aislado) y V4 (vinculadas concentradas) se muestran como matiz desde el 12-12-2026:

- **C4** (`contratos.aislados`): menor cerca del umbral sin compañía. El mismo adjudicatario no suma el umbral con otros menores del órgano y tipo en ±12 meses, ningún grupo de objetos parecidos (Jaccard ≥ 0,5) lo suma y el objeto no es un tramo temporal. Afecta a 9.886 de 21.422 alertas.
- **V4** (`redes.concentrado_vinculadas`, columna `concentrado` de `fraccionamiento_vinculadas`): el mismo criterio que F7 sobre los menores del grupo en la ventana. 303 de 485 alertas de PLACSP no están concentradas y llevan el matiz «patrón débil».
