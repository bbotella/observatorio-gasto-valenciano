# Re-evaluación de los indicadores de subvenciones tras la depuración

- **Código:** `analysis/reevaluacion_subvenciones.py`. Se ejecuta con `uv run python -m analysis.reevaluacion_subvenciones`.
- **Salida** (en `data/raw/revisiones/`, fuera de git): `reevaluacion_subvenciones.csv`, con las 192 concesiones de la muestra, su estrato y peso, la clase y la causa (sugerida y revisada), la nota de la lectura y los rasgos que usan las reglas. No hay personas físicas en las alertas actuales; si las hubiera, irían sin nombre ni NIF.
- **Referencia:** `docs/analisis/revision_subvenciones.md` (revisión antes de depurar) y su código, del que este módulo reutiliza la carga de rasgos, `clasificar` y el intervalo de Wilson.

## Resumen

**La depuración ha funcionado.** Las alertas de subvenciones han bajado de 147.331 a 14.874 (un 90 % menos) y la precisión ha subido en todos los indicadores, sin perder por el camino las señales que la revisión original estimaba:

| Indicador | Alertas antes → ahora | Precisión antes | Precisión ahora (IC 95 %) | n (n efectivo) | Peso actual → propuesto |
|---|---:|---:|---:|---:|---:|
| `directa_no_nominativa` | 67.191 → 10.003 | 6,0 % | **25,1 %** (11,1–47,4) | 30 (19,3) | 0,5 → **0,5** |
| `beneficiario_recurrente_directa` | 26.552 → 1.496 | 0 de 45 (0–11 %) | **21,8 %** (9,7–41,8) | 30 (23,3) | 0,6 → **0,4** (0,7 con N4) |
| `publicacion_tardia` | 43.898 → 1.423 | 0 de 45 (0–11 %) | **33,1 %** (16,9–54,8) | 30 (20,4) | 0,2 → **0,1** (anidado) |
| `beneficiario_tambien_contratista` | 6.651 → 1.536 | 23,8 % | **73,4 %** (53,5–86,9) | 30 (24,1) | 0,4 → **1,0** |
| `beneficiario_contratista_otro_organismo` | (nuevo) 12 | — | **4 de 12** (13,8–60,9) | 12 (censo) | 0,2 → **0,1** (0,3 con N7) |
| `empresa_reciente_subvencion` | 2.710 → 216 | 0,1 % | **5,3 %** (1,1–21,6) | 30 (24,6) | 0,3 → **0,1** |
| `entidad_reciente_subvencion` | 329 → 188 | 8,2 % | **14,1 %** (5,2–32,8) | 30 (24,3) | 0,3 → **0,3** |

«Precisión» es la proporción ponderada de `señal_plausible`; «antes» es la de la revisión original, con su mismo criterio. El IC es de Wilson sobre el n efectivo de Kish.

**Señales estimadas (precisión × alertas):** en `directa_no_nominativa`, unas 2.500 ahora frente a unas 4.000 antes (los intervalos se solapan); en el contratista, unas 1.130 frente a unas 1.580. En los dos casos, lo que han quitado las reglas era sobre todo ruido. Por ejemplo, la directa conserva 730 de sus 10.728 M€ y casi todas las concesiones singulares grandes.

**Quedan cuatro fuentes de falsos positivos con patrón común**, que siete reglas sencillas (N1–N7, sin aplicar) quitarían sin perder ninguna señal de la muestra:
- nominativas abreviadas («SUB. NOM.», «subv. nomin.»);
- entes del sector público que no se reconocen como tales (la FVMP, Fira València, fundaciones universitarias);
- varias nominativas del mismo ayuntamiento a la misma entidad en un año;
- convocatorias públicas que la BDNS registra como «directa canónica».

Con esas reglas, las alertas bajarían a unas 12.700 y la precisión subiría al 34 % en la directa, al 45 % en la recurrencia y al 46 % en la publicación tardía.

**Validación externa:** los informes de la Sindicatura disponibles localmente apenas fiscalizan subvenciones concretas. De las siete incidencias que se han podido casar con la BDNS:
- una confirma un acierto del indicador de contratista: los institutos tecnológicos del IVACE;
- dos revelan falsos negativos de diseño: la línea de centros especiales de empleo y las nominativas, que no se miden;
- una corrige una señal de la revisión original: ValgrAI es del sector público;
- en dos (Alanna y Xirivella) las concesiones no están en la BDNS.

No hay base para una validación estadística.

## Método

### Muestra

Por indicador, se toman **30 alertas actuales** de `alertas_subvenciones` (semilla 20261212):
- las **5 de mayor importe** entran con certeza (peso 1);
- las otras 25 se reparten de forma proporcional entre los estratos ámbito (autonómica, local, otros) × importe (sobre o bajo la mediana del indicador) × periodo (concesión antes o después del 1-7-2023), con al menos una por estrato no vacío;
- cada concesión pesa lo que su estrato en el universo dividido entre las muestreadas.

`beneficiario_contratista_otro_organismo` tiene 12 alertas y se revisa entero. En total son 192 concesiones.

### Rasgos

Se calculan con `revision_subvenciones.cargar`, con tres ajustes a las definiciones actuales:
- **Contratista:** los contratos son los del **mismo organismo**, con las CTE del propio indicador (`_CONTRATISTAS` con REGCON). Para el subindicador de otro organismo, los de los demás organismos de la Generalitat.
- **Recurrencia:** se cuenta el número de concesiones del grupo (órgano, NIF) en el **año natural**.
- **Rasgos nuevos para las reglas:**
  - NIF del beneficiario que es órgano de contratación en PLACSP;
  - abreviaturas de «nominativa»;
  - pagos del déficit de un servicio concedido;
  - intermediarios de ayudas individuales;
  - grupo de recurrencia formado solo por nominativas;
  - contratos genéricos de otros organismos.

### Clasificación

El **criterio es el de la revisión original**, para que la comparación sea justa:
- se usa `clasificar` de `revision_subvenciones` con sus mismos umbrales;
- una directa a una entidad privada sin rastro de nominativa, ley o línea (≥ 20 concesiones) es señal desde 15.000 € e indeterminada por debajo;
- recurrencia: 3 o más directas en el año;
- contratista: 15.000 € o más en contratos;
- empresa nueva: directa ≥ 15.000 € o cualquier concesión ≥ 500.000 €.

Para el subindicador nuevo se aplica la regla del contratista sobre los contratos de otros organismos.

**Lectura de los casos:** se leyeron los 192 (título, bases, beneficiario, contratos y registro). Las 48 correcciones están en `MANUAL` y las observaciones en `NOTAS`; la clase revisada coincide con la sugerida en el 75 %. Los casos que la revisión original ya había corregido a mano reciben la misma clase: Cruz Roja por decreto (tardía), las productoras de rodaje y el SOM Festival.

### Comparabilidad

**La precisión «antes» se midió con 45 casos sobre el universo sin depurar; la de ahora, con 30 sobre el depurado.** Las dos se ponderan por estrato. Las 5 concesiones con certeza pesan 1 y apenas cuentan en la proporción, igual que las 8 de la revisión original.

**Los intervalos son anchos** (n efectivo de 19 a 25). Las diferencias en `directa_no_nominativa`, la recurrencia, la tardía y el contratista sí son significativas: los intervalos de antes y de ahora no se solapan, o se solapan muy poco. En `empresa_reciente_subvencion` y `entidad_reciente_subvencion` no lo son.

## Causas por indicador (muestra ponderada)

- **`directa_no_nominativa`:**
  - 25 % señal: Power Holdco, Stadler, AERTE, Event Motion, la Fundación Escola Valenciana en Castelló, la Fundación CEDAT en la UPV…;
  - 38 % indeterminado: convenios municipales de menos de 15.000 €;
  - 18 % líneas de 20 a 49 beneficiarios: seguros agrarios, gasóleo pesquero, crisis energética;
  - 9,5 % entes públicos no reconocidos: FVMP, Fira València;
  - 5 % nominativa abreviada;
  - 4 % convocatoria registrada como directa.

  Las tres mayores tras Power y Stadler son los decretos anuales a los colegios de farmacéuticos: compensan el copago de colectivos vulnerables, así que el colegio es solo intermediario.
- **`beneficiario_recurrente_directa`:**
  - 22 % señal: Ford, Obispado de Tortosa, Torrent CF, FEVECTA (programa LLAMP), clubes de Catral y Quart;
  - 35 % líneas de 20 a 49 concesiones;
  - **35 % varias nominativas del mismo ayuntamiento** a la misma entidad, o una nominativa pagada en partes (FACPYME en Elche, Círculo Católico de Torrent, sociedades musicales, AMPA). Es el falso positivo dominante: la integración decidió no excluir las nominativas de este indicador.
- **`publicacion_tardia`:**
  - 33 % señal: Ford, Power Holdco, Federación de Sociedades Musicales (454 días), Fundación por la Justicia (731 días), Fundación Valencia CF, CEEI de Elche, Arzobispado de Valencia (720 días)…;
  - 22 % directas pequeñas indeterminadas;
  - 14 % convocatorias públicas municipales registradas como directa canónica;
  - 11 % nominativas abreviadas;
  - 10 % gratificaciones previstas en la ordenanza de los centros ocupacionales de València.
- **`beneficiario_tambien_contratista`:**
  - 73 % señal;
  - 27 % indeterminado: contratos de 5.000 a 15.000 €.

  **Cruz Roja aparece en 6 de los 30 casos**: Xàbia, Elche, Crevillent, Elda, Generalitat… Recibe nominativas y además contratos de teleasistencia o salvamento del mismo ayuntamiento o conselleria. Le siguen las bandas de música, con nominativas pequeñas y contratos de actuaciones de 100.000 a 180.000 € (Picassent, Almassora, Pobla de Vallbona), y los institutos tecnológicos del IVACE.
- **`beneficiario_contratista_otro_organismo`:** 4 señales de 12:
  - Stadler (3): decreto de Presidencia y ayudas de Industria, y 127 M€ en tranvías de FGV;
  - FEMEVAL.

  Las otras 8 son contratos sin relación con la ayuda:
  - Ford (5): vehículos a la SGISE por acuerdo marco;
  - Cruz Roja (2): teleasistencia licitada;
  - BP: concesión del combustible del aeropuerto de Castellón, en la que el contratista paga canon.
- **`empresa_reciente_subvencion`:** 4 señales, todas entre las de mayor importe:
  - Campofrío SB: 11 M€ por decreto, 5 meses después de constituirse;
  - Skyflare y Greene W2H2: 1,4 y 1,2 M€ en proyectos industriales estratégicos, de 10 y 9 meses;
  - Summer of Music Festival AIE.

  El 85 % son ayudas en concurrencia a empresas nuevas (Amunt Persianes, artes escénicas, valenciano), un caso normal. La regla E4 de la revisión (concurrencia de menos de 500.000 €), que la integración no aplicó, las quitaría.
- **`entidad_reciente_subvencion`:** 4 señales:
  - Comissió de Santa Cecília d'Alcoi: NIF de 2024 y 122.500 € por convenio;
  - Fundación Proyecto Puçol (Diputación de Alicante): 50.000 €;
  - Fundación Conciénciate (Ayuntamiento de Elche): 90.000 y 50.000 € en convenios a los 10-11 meses de inscribirse.

  El 59 % son asociaciones nuevas en convocatorias abiertas; el 19 %, nominativas pequeñas de fallas y asociaciones culturales. Las tres alertas de la Fundación Premios Rei Jaume I son una **refundación**: el NIF anterior, G96…, ya recibía subvenciones en 2022.

## Falsos positivos residuales y reglas propuestas (no aplicadas)

| Regla | Indicadores | Qué quita | Alertas que quita | Muestra: quita / señales perdidas |
|---|---|---|---:|---:|
| N1 | directa, tardía | Nominativa abreviada o con errata: `\bnom\.\|\bnomin\.\|\bnomina\.\|nomiativ` | 52 + 46 | 3 / 0 |
| N2 | todos | Beneficiario que es **órgano de contratación en PLACSP** (FVMP, Fira València, Mercados Centrales de Alicante, Aeropuerto de Castellón, fundaciones de la UMH y la UJI, Visit València, Inndromeda…) | 119 + 35 + 17 + 5 + 1 (46 M€) | 4 / 0 |
| N3 | todos | Pago del déficit o la tarifa de un servicio concedido (`deficit del transporte`…): autobuses de Alcoi | 5 (4,5 M€) | 2 / 0 |
| N4 | recurrente | Todas las concesiones del grupo en el año son nominativas | **472** (32 %) | 15 / 0 |
| N4b | recurrente | (variante) menos de 3 convocatorias distintas en el año | 874 | 16 / **1** |
| N5 | directa, tardía | Directa **canónica** con 10 o más beneficiarios: convocatoria pública con bases | **1.282** + 117 | 7 / 0 |
| N6 | directa, recurrente, tardía | Intermediario de una ayuda individual (copago farmacéutico «a colectivos de personas», becas de comedor, emergencia social) | 35 + 18 + 11 (49 M€) | 3 / 0 |
| N7 | otro organismo | Sin 500.000 € de contratos de otros organismos fuera de acuerdos marco, concesiones y vehículos | 6 | 6 / 0 |

Notas sobre las reglas:

- **N2** es la más limpia. Sustituye con un dato la lista de nombres de `beneficiario_publico`, que no conoce estos entes (el propio documento de la revisión ya señalaba ISSLAFE). Conviene añadirla a `beneficiario_publico` en `warehouse/build.py`, no solo a los indicadores.
- **N4** contradice la decisión de la integración de «contar varias nominativas en un año». En la muestra, todos los grupos formados solo por nominativas eran nominativas del presupuesto pagadas por partes o por objetos distintos. Ninguno era fraccionamiento.
- **N4b** pierde el club de Catral: tres convenios en el año con la misma convocatoria. No se recomienda.
- **N5:** la BDNS usa «canónica» cuando la directa tiene bases reguladoras propias. Con 10 o más beneficiarios es, en la práctica, una convocatoria. Las «instrumentales» con pocos beneficiarios, que pueden ser repartos entre entidades elegidas, no se tocan.
- **Con N1–N7 (sin N4b)**, las alertas pasarían de 14.874 a unas 12.700, y la precisión, a:
  - 34 % (15–60) en la directa;
  - 45 % (21–72) en la recurrencia;
  - 46 % (24–70) en la tardía;
  - 4 de 6 en el contratista de otro organismo.

## Errores de datos y de diseño nuevos

1. **La marca `nominativa` no lee abreviaturas** («SUB. NOM.», «subv. nomin.», «conces. subv. nomina.») ni la errata «nomiativa». Afecta a 98 alertas. Arreglo: añadir `RE_NOMINATIVA_ABREV` a `RE_NOMINATIVA` en el almacén.
2. **`beneficiario_publico` no reconoce entes del sector público con forma privada:** fundaciones públicas y universitarias, la FVMP, sociedades de ferias y mercados, el aeropuerto de Castellón, consorcios de residuos… Son 177 alertas. Arreglo: regla N2.
3. **Dénia no marca nunca las nominativas en la BDNS:** 1 de 1.379 concesiones directas. El 81 % de sus directas a entidades privadas tienen la alerta `directa_no_nominativa`, frente al 35 % del resto de ayuntamientos. Sin embargo, la Sindicatura llama «nominativa» a la de Cruz Roja (48.000 € al año, con alerta todos los años). Es un sesgo por órgano: los ayuntamientos que no rellenan la marca reciben más alertas. Conviene vigilar la proporción de nominativas por concedente en `calidad_datos`.
4. **Xirivella no tiene ninguna concesión en la BDNS (2022-2026).** La Sindicatura confirma que no comunicó las nominativas de 2022. Ningún indicador mide la omisión. Se propone un indicador por órgano: ayuntamiento con presupuesto de transferencias (capítulos 4 y 7 de `presupuestos_eell`) y sin concesiones en la BDNS.
5. **Convocatorias públicas registradas como «concesión directa canónica»:** las ayudas municipales a pymes por la crisis energética y el «Plan Reactiva», o los clubes de Cullera. Tipo de convocatoria erróneo en la BDNS (regla N5).
6. **Liquidaciones de la concesionaria del transporte de Alcoi** («subvención déficit del transporte»), que `RE_CONTRATO` no recoge: 2,3 M€ en el indicador de recurrencia (regla N3).
7. **El contratista no limita los contratos en el tiempo.** Los institutos tecnológicos cuentan como contratistas del IVACE por los contratos de un acuerdo marco de preevaluación de 2019, de 350 a 4.300 € cada uno. Sus subvenciones son de 2023 a 2025. Se propone exigir contratos dentro de una ventana de ±3 años de la concesión.

## Validación con la Sindicatura

**No hay una validación externa de subvenciones comparable a la de contratos.**
- `incidencias_contratacion` (832 párrafos) es solo de contratos: solo dos mencionan una subvención, y son contratos.
- Los informes de control interno de las entidades locales solo dan cifras agregadas, sin concesiones identificables.

Se extrajo el texto de los 101 PDF de `data/raw/sindicatura` y se buscaron incidencias de subvenciones con concedente y beneficiario o línea identificables:
- **dos informes de LABORA** (2023 y 2024), con un capítulo de cumplimiento de la legalidad en subvenciones;
- el de **contratación de la Administración de la GV de 2022**, con un apartado de convenios;
- los de **control formal de las entidades de la GV** de 2023 y 2024 (IVACE);
- **seis informes de «diversos aspectos» de ayuntamientos** del periodo.

| Hallazgo de la Sindicatura | Concesiones en la BDNS | Con alerta | Lectura |
|---|---:|---:|---|
| LABORA 2024: la línea S0456 (centros especiales de empleo, Decretos 44/2022, 227/2022 y 54/2024) **no debió concederse de forma directa**, porque se repite cada año (también lo dice la IGG) | 1.119 (142 M€; 119–128 beneficiarios por decreto) | **0** | **Falso negativo de diseño.** La regla de línea reglada (≥ 50 beneficiarios) la excluye. La revisión original la trató como legítima («Decreto 44/2022, 236 concesiones»). |
| LABORA 2023: convenio directo con la Asociación Alanna (línea S9014, mujeres, MRR) sin criterios de selección | 0 con LABORA | — | No está en la BDNS. Las otras directas a la entidad (Servicios Sociales, línea S1083) sí tienen alerta (2 de 3). |
| GV 2022: nominativa a las Hermanas de la Consolación para la residencia de Morella, objeto que en otros casos se presta por contrato | 5 (8,7 M€) | 0 | Nominativa: fuera del alcance de los indicadores. |
| Control formal 2023-2024 (IVACE): la línea nominativa a los institutos tecnológicos debería ir a concurrencia | 44 (149 M€) | **44** (contratista) | **Acierto**, aunque por la vía del contratista y con contratos de 2019 (error 7). |
| GV 2022: ValgrAI es **entidad del sector público** y su convenio, una nominativa de 2022 | 20 | 1 (`entidad_reciente`) | **Falso positivo.** La revisión original lo contaba como señal (la nº 4); aquí pasa a legítimo (regla N2). |
| Dénia 2021-2022: nominativa a Cruz Roja con justificación incompleta | 4 | 4 (directa y contratista) | La incidencia existe, pero es de justificación. La alerta de directa acierta por un motivo equivocado (error 3). |
| Xirivella 2022-2023: nominativas no comunicadas a la BDNS | 0 | — | Omisión no medible (error 4). |

**A nivel de ayuntamiento**, comparando las tasas de alerta de `directa_no_nominativa` entre las directas a entidades privadas:
- Alzira (2021-2022: no comunicaba a la BDNS): 48 %;
- Castelló (2024-2025: incumplimientos de la LGS y la ordenanza): 31 %;
- Sagunt (reparos en concurrencia): 5 %;
- Dénia: 81 %;
- resto de ayuntamientos: 35 %.

No hay relación interpretable: las incidencias son de procedimiento, de justificación o de comunicación, no de la elección del procedimiento.

**Conclusión:**
- La Sindicatura **no aporta una base estadística para los pesos de subvenciones**: los pesos se proponen solo con la precisión medida.
- Sí aporta tres lecciones de diseño:
  - **una línea de concesión directa que se repite cada año es irregular** a su juicio, aunque tenga más de 50 beneficiarios y bases publicadas. Se propone un indicador nuevo de peso bajo, `linea_directa_recurrente`: decreto de bases de concesión directa con la misma línea en dos o más ejercicios;
  - el sector público debe reconocerse por un dato (N2), no por el nombre;
  - las nominativas, que los indicadores excluyen por diseño, concentran varias incidencias: objeto propio de un contrato, reparto sin criterios publicados. Un indicador de «nominativa cuyo objeto se contrata en otros casos» complementaría al del contratista.

## Pesos propuestos

**Fórmula:** el peso es proporcional al log-odds de la precisión, reescalado y acotado.
- La precisión se suaviza con un prior Beta(1,1) sobre el n efectivo: p̃ = (k+1)/(n_eff+2), con k = p·n_eff.
- Se calcula x = (logit p̃ − logit 0,05) / (logit 0,75 − logit 0,05). Una precisión del 5 % (una alerta de cada veinte) da 0, y una del 75 % (tres de cada cuatro) da 1.
- El peso es x acotado a [0,1, 1], con suelo 0,1 (ninguna alerta que sobrevive a la depuración vale 0), y redondeado a una décima.

**Indicadores anidados:** `publicacion_tardia` (el 100 % de sus alertas también tiene `directa_no_nominativa`) y `beneficiario_contratista_otro_organismo` (el 92 %) solo añaden información a la directa. Como la puntuación compuesta suma pesos, su peso es el **incremento**: el de su precisión menos el de la directa, con suelo 0,1.

La Sindicatura no da una asociación utilizable para subvenciones (ver la sección anterior). La fórmula es la misma que puede aplicarse a contratos, para que las escalas sean comparables.

| Indicador | Precisión | Peso por fórmula | Peso actual | **Peso propuesto** | Con las reglas N1–N7 |
|---|---:|---:|---:|---:|---:|
| `directa_no_nominativa` | 25,1 % | 0,5 | 0,5 | **0,5** | 0,6 |
| `beneficiario_recurrente_directa` | 21,8 % | 0,4 | 0,6 | **0,4** | 0,7 |
| `publicacion_tardia` | 33,1 % | 0,6 | 0,2 | **0,1** (0,6 − 0,5) | 0,1 |
| `beneficiario_tambien_contratista` | 73,4 % | 1,0 | 0,4 | **1,0** | 1,0 |
| `beneficiario_contratista_otro_organismo` | 33,3 % | 0,6 | 0,2 | **0,1** (0,6 − 0,5) | 0,3 |
| `empresa_reciente_subvencion` | 5,3 % | 0,1 | 0,3 | **0,1** | 0,1 |
| `entidad_reciente_subvencion` | 14,1 % | 0,3 | 0,3 | **0,3** | 0,3 |

**Cautela con el contratista (1,0):** su criterio de señal (15.000 € en contratos del mismo organismo) es laxo, y el límite inferior del IC (53 %) da 0,8. Si se quiere prudencia, 0,8. Aplicar la ventana temporal del error 7 lo haría más robusto.

## Señales destacadas

Son indicios para revisar, no conclusiones. Los cuatro primeros proceden de la muestra; el quinto es un patrón de dos diputaciones.

| # | Órgano | Beneficiario | Indicio | Importe | Referencia |
|---|---|---|---|---:|---|
| 1 | Ayto. de Xàbia | Cruz Roja Española (asamblea local) | Nominativa de «socorros y emergencias» y, a la vez, adjudicataria del servicio de vigilancia, salvamento, socorrismo y transporte sanitario en las playas del municipio. Hay que descartar la doble financiación del mismo servicio. | 224.000 € de subvención (2024) y 660.718 € en contratos | BDNS conv. 811120 |
| 2 | Ayto. de Godella | Godella C.F. | Nominativa de 32.000 € (2022) y, además, contratos del ayuntamiento por 50.636 €, el mayor de ellos para pagar los arbitrajes y fichas federativas del propio club: gasto propio del beneficiario pagado como contrato. | 32.000 € y 50.636 € | BDNS conv. 658004 |
| 3 | LABORA (D. G. de Empleo y Formación, Decreto 137/2022) y Conselleria de Innovación e Industria (contrato) | FEMEVAL (patronal del metal) | Directa de formación de 1,04 M€ (diciembre de 2022) dada de alta en la BDNS casi tres años después (noviembre de 2025). Además, adjudicataria de 1,66 M€ por la reposición del suministro eléctrico en viviendas afectadas por la DANA. | 1,04 M€ y 1,66 M€ | BDNS conv. 654595 |
| 4 | Ayto. de Almassora, Ayto. de Picassent, Ayto. de la Pobla de Vallbona | U. I. M. La Esmeralda, S. A. M. de Picassent, Corporació Musical de la Pobla | Nominativas pequeñas (5.000–18.234 €) y contratos de «servicio de banda de música», actuaciones o seminarios del mismo ayuntamiento por 117.500, 182.300 y 163.597 €. El grueso de la financiación va por contrato; hay que comprobar el procedimiento de esos contratos. | ver texto | BDNS conv. 838635, 734375, 881431 |
| 5 | Diputación de Valencia y Diputación de Castellón | Arzobispado de Valencia; Obispado de Tortosa | Restauración de templos por concesión directa: 19 concesiones al Arzobispado en dos convocatorias (1,2 M€), una dada de alta en la BDNS 720 días tarde; tres convenios de unos 40.000 € en tres meses con el Obispado. No hay convocatoria de patrimonio religioso con concurrencia. | 1,2 M€; 120.000 € | BDNS conv. 944346, 879666, 652501 |

Siguen vigentes las señales de mayor importe de la revisión original: Stadler Rail Valencia (45,1 M€ por decreto y 127 M€ de contratos de FGV), Power Holdco (90 M€), Campofrío SB (11 M€ a una sociedad de 5 meses) y el SOM Festival AIE en Castelló. La de ValgrAI decae, porque es una entidad pública.
